"""Otomatik ilan toplama (zamanlayıcı).

Arka planda, yapılandırılmış aralıklarla:

1. Seçili kaynaklardan ilanlar çekilir (canlı çekim kapalıysa atlanır).
2. Yeni ilanlar CrowdAI (yoksa yerel motor) ile analiz edilir.
3. Toplanan ilanlar **CV'ye uygunluğa göre seçilir** — uygun olmayanlar
   `skipped` olarak işaretlenir.
4. Çalışma `scrape_runs` tablosuna yazılır.

Zamanlayıcı FastAPI uygulamasının yaşam döngüsüne bağlanır (`lifespan`);
panelden açılıp kapatılabilir ve "Şimdi çalıştır" ile elle tetiklenebilir.
"""
from __future__ import annotations

import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Callable, Dict, List, Optional

from config import Settings, get_settings
from models import (
    AutoCollectConfig,
    AutoCollectStatus,
    JobPosting,
    ScrapeRunView,
    SelectionRequest,
)
from storage import Storage
from utils import new_id, utc_now

#: Otomatik toplama ayarlarının saklandığı anahtar.
AUTO_COLLECT_KEY = "auto_collect"


def _parse_dt(value: str) -> Optional[datetime]:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


class AutoCollector:
    """Periyodik ilan toplama, analiz ve seçim döngüsü."""

    def __init__(
        self,
        storage: Storage,
        settings: Optional[Settings] = None,
        scraper_factory: Optional[Callable[[], object]] = None,
    ) -> None:
        self.storage = storage
        self.settings = settings or get_settings()
        self._scraper_factory = scraper_factory
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._lock = threading.RLock()
        self._next_run_at: str = ""
        self._last_error: str = ""

    # ------------------------------------------------------------------ #
    # Yapılandırma
    # ------------------------------------------------------------------ #
    def config(self) -> AutoCollectConfig:
        """Kayıtlı ayarları döndürür; yoksa ortam değişkeni varsayılanları kullanılır."""
        stored = self.storage.get_setting(AUTO_COLLECT_KEY)
        if not stored:
            return self._default_config()
        try:
            return AutoCollectConfig(**stored)
        except Exception:
            return self._default_config()

    def _default_config(self) -> AutoCollectConfig:
        """Ortam değişkenlerinden türetilen başlangıç ayarları."""
        settings = self.settings
        try:
            return AutoCollectConfig(
                enabled=settings.auto_collect_enabled,
                interval_minutes=settings.auto_collect_interval_minutes,
                sources=list(settings.auto_collect_sources),
                query=settings.auto_collect_query,
                limit=settings.auto_collect_limit,
                live=settings.auto_collect_live,
                analyze=settings.auto_collect_analyze,
                select=settings.auto_collect_select,
                provider=settings.auto_collect_provider,  # type: ignore[arg-type]
                min_score=settings.auto_collect_min_score,
                review_score=settings.auto_collect_review_score,
            )
        except Exception:
            return AutoCollectConfig()

    def update_config(self, config: AutoCollectConfig) -> AutoCollectConfig:
        self.storage.set_setting(AUTO_COLLECT_KEY, config.model_dump())
        if config.enabled and not self.running:
            self.start()
        elif not config.enabled and self.running:
            self.stop()
        return config

    # ------------------------------------------------------------------ #
    # Yaşam döngüsü
    # ------------------------------------------------------------------ #
    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> bool:
        """Zamanlayıcıyı başlatır (etkin değilse başlatmaz)."""
        with self._lock:
            if self.running:
                return True
            config = self.config()
            if not config.enabled:
                return False
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._loop, name="auto-collector", daemon=True
            )
            self._thread.start()
            self._schedule_next()
            return True

    def stop(self, timeout: float = 5.0) -> None:
        """Zamanlayıcıyı durdurur."""
        with self._lock:
            self._stop_event.set()
            thread = self._thread
            self._thread = None
            self._next_run_at = ""
        if thread is not None and thread.is_alive():
            thread.join(timeout=timeout)

    def _schedule_next(self) -> None:
        config = self.config()
        next_time = datetime.now(timezone.utc) + timedelta(minutes=config.interval_minutes)
        self._next_run_at = next_time.replace(microsecond=0).isoformat()

    def _loop(self) -> None:
        while not self._stop_event.is_set():
            config = self.config()
            if not config.enabled:
                break
            # Bekleme aralığı boyunca durdurma sinyaline duyarlı kal.
            interval = max(1, config.interval_minutes) * 60
            if self._stop_event.wait(interval):
                break
            try:
                self.run_once(trigger="auto")
            except Exception as exc:  # pragma: no cover - döngü kırılmamalı
                self._last_error = str(exc)
            finally:
                self._schedule_next()

    # ------------------------------------------------------------------ #
    # Çalıştırma
    # ------------------------------------------------------------------ #
    def _scraper(self):
        if self._scraper_factory is not None:
            return self._scraper_factory()
        from api.dependencies import get_scraper

        return get_scraper()

    def run_once(self, trigger: str = "auto") -> ScrapeRunView:
        """Tek bir toplama+analiz+seçim döngüsü çalıştırır."""
        config = self.config()
        run = ScrapeRunView(
            id=new_id("run_"),
            trigger=trigger if trigger in {"manual", "auto", "selection"} else "auto",
            started_at=utc_now(),
            mode="live" if config.live else "seed",
            sources=list(config.sources),
            query=config.query,
            requested=config.limit,
        )

        scraper = self._scraper()
        new_jobs: List[JobPosting] = []

        # Canlı çekim için iki anahtarın da açık olması gerekir: ortam anahtarı
        # (SCRAPER_LIVE_ENABLED) ana anahtardır, paneldeki ayar yalnızca ek kapıdır.
        live_enabled = bool(config.live) and bool(self.settings.scraper_live_enabled)

        if config.live and not self.settings.scraper_live_enabled:
            run.mode = "seed"
            run.errors.append(
                "Canlı çekim isteği alındı ancak SCRAPER_LIVE_ENABLED=false; "
                "yalnızca kayıtlı ilanlar işlendi."
            )
        elif live_enabled:
            try:
                jobs, scrape_run = scraper.scrape(
                    sources=config.sources or None,
                    query=config.query,
                    limit=config.limit,
                    live=True,
                    persist=True,
                )
                new_jobs = list(jobs)
                run.mode = scrape_run.mode
                run.fetched = scrape_run.fetched
                run.inserted = scrape_run.inserted
                run.duplicates = scrape_run.duplicates
                run.errors.extend(scrape_run.errors)
            except Exception as exc:
                run.errors.append(f"Çekim hatası: {exc}")
        else:
            run.errors.append(
                "Canlı çekim kapalı (SCRAPER_LIVE_ENABLED=false); yalnızca kayıtlı ilanlar işlendi."
            )

        # Analiz: yalnızca henüz analiz edilmemiş ilanlar.
        if config.analyze:
            run.analyzed = self._analyze_pending(new_jobs, config.provider)

        # Seçim: toplanan ilanlar CV'ye uygunluğa göre sıralanır.
        if config.select:
            selection = self._select(new_jobs, config)
            run.selected = selection.get("selected", 0)

        run.finished_at = utc_now()
        if run.errors and not (run.inserted or run.analyzed or run.selected):
            run.status = "failed"
        elif run.errors:
            run.status = "partial"
        else:
            run.status = "ok"

        self.storage.insert_scrape_run(run)
        self._schedule_next()
        return run

    def _analyze_pending(self, jobs: List[JobPosting], provider: str) -> int:
        if not jobs:
            return 0
        from cv_analyzer import analyze_job

        cv = self.storage.get_base_cv("base")
        if cv is None:
            return 0
        count = 0
        for job in jobs:
            try:
                analysis = analyze_job(cv, job, provider=provider)
            except Exception:
                continue
            self.storage.insert_analysis(analysis)
            self.storage.set_job_status(job.id, "analyzed")
            count += 1
        return count

    def _select(self, jobs: List[JobPosting], config: AutoCollectConfig) -> Dict[str, int]:
        """Yeni ilanları (veya tüm kayıtlı ilanları) CV'ye göre seçer."""
        from cv_analyzer import analyze_job
        from selection import select_jobs

        cv = self.storage.get_base_cv("base")
        if cv is None:
            return {"selected": 0}

        candidates = jobs or self.storage.list_jobs(limit=config.limit)
        if not candidates:
            return {"selected": 0}

        analyses: Dict[str, object] = {}
        for job in candidates:
            analysis = self.storage.latest_analysis(job.id)
            if analysis is None:
                try:
                    analysis = analyze_job(cv, job, provider=config.provider)
                except Exception:
                    continue
                self.storage.insert_analysis(analysis)
            analyses[job.id] = analysis

        try:
            selections, _, _ = select_jobs(
                cv,
                candidates,
                analyses,  # type: ignore[arg-type]
                provider=config.provider,
                min_score=config.min_score,
                review_score=config.review_score,
            )
        except Exception:
            return {"selected": 0}

        selected_count = 0
        for selection in selections:
            self.storage.upsert_selection(selection)
            if selection.verdict == "selected":
                selected_count += 1
                # Daha önce "skipped" işaretlenen ilan yeniden uygun bulunduysa
                # yeniden akışa alınır.
                job = self.storage.get_job(selection.job_id)
                if job is not None and job.status == "skipped":
                    self.storage.set_job_status(selection.job_id, "analyzed")
            elif selection.verdict == "rejected":
                self.storage.set_job_status(selection.job_id, "skipped")
        return {"selected": selected_count}

    # ------------------------------------------------------------------ #
    # Durum
    # ------------------------------------------------------------------ #
    def status(self) -> AutoCollectStatus:
        runs = self.storage.list_scrape_runs(limit=25)
        return AutoCollectStatus(
            config=self.config(),
            running=self.running,
            last_run=runs[0] if runs else None,
            next_run_at=self._next_run_at,
            runs=runs,
        )
