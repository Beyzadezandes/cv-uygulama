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
from datetime import datetime, timedelta, timezone
from typing import Callable, Dict, List, Optional

from jobmatch.core.context import user_scope
from jobmatch.core.config import Settings, get_settings
from jobmatch.core.models import (
    AutoCollectConfig,
    AutoCollectStatus,
    JobAnalysis,
    JobPosting,
    ScrapeRunView,
)
from jobmatch.core.storage import Storage
from jobmatch.core.utils import job_fingerprint, new_id, utc_now

#: Otomatik toplama ayarlarının saklandığı anahtar.
AUTO_COLLECT_KEY = "auto_collect"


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
        #: Elle tetiklenen ve zamanlanmış turların üst üste binmesini engeller.
        self._run_lock = threading.RLock()
        self._busy = False
        #: Etkinleştirmeden sonra ilk turun başlama gecikmesi (saniye).
        self.initial_delay_seconds: float = 5.0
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
            self._schedule_next(first=True)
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

    def _schedule_next(self, first: bool = False) -> None:
        config = self.config()
        if first and self.settings.auto_collect_run_on_start:
            delay = timedelta(seconds=self.initial_delay_seconds)
        else:
            delay = timedelta(minutes=config.interval_minutes)
        next_time = datetime.now(timezone.utc) + delay
        self._next_run_at = next_time.replace(microsecond=0).isoformat()

    def _loop(self) -> None:
        # Etkinleştirildikten kısa süre sonra ilk döngü çalışır; sonrakiler periyoda göre.
        first = bool(self.settings.auto_collect_run_on_start)
        while not self._stop_event.is_set():
            config = self.config()
            if not config.enabled:
                break
            wait = self.initial_delay_seconds if first else max(1, config.interval_minutes) * 60
            first = False
            # Bekleme boyunca durdurma sinyaline duyarlı kal.
            if self._stop_event.wait(wait):
                break
            if not self.config().enabled:
                break
            try:
                self.run_once(trigger="auto")
            except Exception as exc:  # pragma: no cover - döngü kırılmamalı
                self._last_error = str(exc)
                self.storage.add_notification("error", "collector", "Otomatik toplama çöktü", str(exc))
            finally:
                self._schedule_next()

    # ------------------------------------------------------------------ #
    # Çalıştırma
    # ------------------------------------------------------------------ #
    def _scraper(self):
        if self._scraper_factory is not None:
            return self._scraper_factory()
        from jobmatch.api.dependencies import get_scraper

        return get_scraper()

    def _queries(self, config: AutoCollectConfig) -> List[str]:
        """Aranacak sorgular: Ana CV'den türetilenler + ayarlı ek sorgular.

        Boş sorgu her kaynağın "son ilanlar" akışını getirir ve CV ile ilgisiz
        sonuçlar doldurur. CV'deki son unvan ve ilk iki beceriyle aramak, otomatik
        toplamanın gerçekten ilgili ilanları getirmesini sağlar. Ayarlı sorgu
        (virgülle ayrılmış, ör. "bilişim") bunların yerine geçmez, yanlarına eklenir;
        kamu ilanları gibi genel başlıklı kaynakları da yakalamak içindir.
        """
        extra = [part.strip() for part in config.query.split(",") if part.strip()]
        candidates: List[str] = []
        # Her kullanıcının Ana CV'sinden sorgu türetilir (ilanlar herkes için ortaktır).
        for uid in self.storage.user_scopes():
            with user_scope(uid):
                cv = self.storage.get_base_cv("base")
            # Demo CV'den sorgu türetmek kullanıcıyla ilgisiz ilanlar getirir.
            if cv is not None and not cv.is_demo:
                titles = [item.title.strip() for item in cv.experience if item.title and item.title.strip()]
                if titles:
                    candidates.append(titles[0])
                candidates.extend(skill.strip() for skill in cv.skills[:2] if skill and skill.strip())
        unique: List[str] = []
        for item in candidates[:6] + extra:
            if item.lower() not in {u.lower() for u in unique}:
                unique.append(item)
        return unique[:6] or [""]

    @property
    def busy(self) -> bool:
        """Şu anda bir toplama turu çalışıyor mu?"""
        return self._busy

    #: Günlük temizliğin en son hangi gün yapıldığı (İstanbul günü başlangıcı, UTC ISO).
    DAILY_RESET_KEY = "daily_job_reset"

    @staticmethod
    def _day_start_utc(now: Optional[datetime] = None) -> str:
        """İstanbul saatine göre bugünün 00:00'ı (UTC ISO; ilanların created_at biçimiyle karşılaştırılır)."""
        from jobmatch.automation.digest import resolve_timezone

        zone = resolve_timezone("Europe/Istanbul")
        local = (now or datetime.now(timezone.utc)).astimezone(zone)
        start = local.replace(hour=0, minute=0, second=0, microsecond=0)
        return start.astimezone(timezone.utc).replace(microsecond=0).isoformat()

    def run_once(self, trigger: str = "auto") -> ScrapeRunView:
        """Tek bir toplama+analiz+seçim döngüsü çalıştırır (aynı anda yalnızca bir tane)."""
        with self._run_lock:
            self._busy = True
            try:
                return self._run_once_locked(trigger)
            finally:
                self._busy = False

    def _run_once_locked(self, trigger: str) -> ScrapeRunView:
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
        updated_ids: List[str] = []

        # Günlük düzen: yeni günde eski (seçilmemiş) ilanları temizle; aynı gün içinde
        # ilanların tamamı incelenmeden otomatik çekim yapma. Elle çekim bu kuralı atlar.
        hold_fetch = False
        if self.settings.daily_job_cycle:
            day_start = self._day_start_utc()
            if self.storage.get_setting(self.DAILY_RESET_KEY).get("day") != day_start:
                try:
                    purged = self.storage.purge_unkept_jobs(day_start)
                except Exception as exc:  # pragma: no cover
                    self._last_error = str(exc)
                    purged = 0
                self.storage.set_setting(self.DAILY_RESET_KEY, {"day": day_start})
                if purged:
                    run.notes.append(f"Yeni gün: seçilmemiş {purged} eski ilan temizlendi.")
            elif trigger == "auto":
                waiting = self.storage.undecided_jobs_since(day_start)
                if waiting > 0 and self.storage.count_jobs_since(day_start) > 0:
                    hold_fetch = True
                    run.notes.append(
                        f"Bugün çekilen {waiting} ilan henüz incelenmedi; yeni ilanlar hepsi incelenince "
                        "veya gece 00:00'dan sonra çekilecek (İlan seç › Yeni ilan çek ile hemen çekebilirsiniz)."
                    )

        # Canlı çekim için iki anahtarın da açık olması gerekir: ortam anahtarı
        # (SCRAPER_LIVE_ENABLED) ana anahtardır, paneldeki ayar yalnızca ek kapıdır.
        live_enabled = bool(config.live) and bool(self.settings.scraper_live_enabled)

        if config.live and not self.settings.scraper_live_enabled:
            run.mode = "seed"
            run.errors.append(
                "Canlı çekim isteği alındı ancak SCRAPER_LIVE_ENABLED=false; "
                "yalnızca kayıtlı ilanlar işlendi."
            )
        elif live_enabled and hold_fetch:
            pass
        elif live_enabled:
            queries = self._queries(config)
            run.query = ", ".join(q for q in queries if q) or config.query
            per_query = max(1, -(-config.limit // len(queries)))  # tavan bölme
            seen_ids: set[str] = set()
            for query in queries:
                try:
                    jobs, scrape_run = scraper.scrape(
                        sources=config.sources or None,
                        query=query,
                        limit=per_query,
                        live=True,
                        persist=True,
                    )
                except Exception as exc:
                    run.errors.append(f"Çekim hatası ({query or 'tümü'}): {exc}")
                    continue
                for job in jobs:
                    if job.id not in seen_ids:
                        seen_ids.add(job.id)
                        new_jobs.append(job)
                for job_id in getattr(scraper, "last_updated_job_ids", []) or []:
                    if job_id not in updated_ids:
                        updated_ids.append(job_id)
                run.mode = scrape_run.mode
                run.fetched += scrape_run.fetched
                run.inserted += scrape_run.inserted
                run.duplicates += scrape_run.duplicates
                run.updated += getattr(scrape_run, "updated", 0)
                for message in scrape_run.errors:
                    if message not in run.errors:
                        run.errors.append(message)
                for message in getattr(scrape_run, "notes", []) or []:
                    if message not in run.notes:
                        run.notes.append(message)

            # Gerçek ilanlar geldiyse demo ilanları temizle (başvurusu olanlara dokunma).
            if self.settings.auto_purge_demo and run.inserted > 0:
                try:
                    purged = self.storage.delete_demo_jobs(keep_with_applications=True)
                except Exception as exc:  # pragma: no cover
                    self._last_error = str(exc)
                    purged = 0
                if purged:
                    run.notes.append(f"{purged} demo ilan temizlendi (gerçek ilanlar geldi).")
        else:
            run.errors.append(
                "Canlı çekim kapalı (SCRAPER_LIVE_ENABLED=false); yalnızca kayıtlı ilanlar işlendi."
            )

        # Analiz ve seçim her kullanıcı için kendi Ana CV'sine göre ayrı yapılır.
        scopes = self.storage.user_scopes() or [""]
        for uid in scopes:
            with user_scope(uid):
                self._process_user(run, config, new_jobs, updated_ids, multi=len(scopes) > 1)

        run.finished_at = utc_now()
        # Yalnızca "canlı çekim kapalı" uyarısı varsa ve iş yapıldıysa kısmi başarı say.
        if run.errors and not (run.inserted or run.analyzed or run.selected):
            run.status = "failed"
        elif run.errors:
            run.status = "partial"
        else:
            run.status = "ok"

        self.storage.insert_scrape_run(run)
        return run

    def _process_user(
        self,
        run: ScrapeRunView,
        config: AutoCollectConfig,
        new_jobs: List[JobPosting],
        updated_ids: List[str],
        multi: bool = False,
    ) -> None:
        """Etkin kullanıcı (``user_scope``) için analiz ve seçim yapar; sayıları ``run``a ekler."""
        base_cv = self.storage.get_base_cv("base")
        if base_cv is None:
            if not multi:
                run.errors.append("Referans Ana CV tanımlı değil; analiz ve seçim yapılamadı.")
            return
        if base_cv.is_demo and (config.analyze or config.select) and not multi:
            run.errors.append(
                "Ana CV şu an demo veri; analiz ve seçim demo CV'ye göre yapıldı. "
                "Kendi CV'nizi yükleyin (POST /api/cv-dosya-yukle)."
            )

        # Bu turda gelenler + önceki turlardan analiz bekleyen (status=new) ilanlar.
        pending = self._pending_jobs(new_jobs, updated_ids)

        if config.analyze:
            run.analyzed += self._analyze_pending(pending, config.provider)

        if config.select:
            try:
                selection = self._select(pending, config)
                run.selected += selection.get("selected", 0)
            except Exception as exc:
                self._last_error = str(exc)
                message = f"Seçim hatası: {exc}"
                if message not in run.errors:
                    run.errors.append(message)

    def _pending_jobs(
        self, new_jobs: List[JobPosting], updated_ids: Optional[List[str]] = None, limit: int = 200
    ) -> List[JobPosting]:
        """Yeni, içeriği güncellenen ve analiz bekleyen kayıtlı ilanları birleştirir."""
        merged: Dict[str, JobPosting] = {job.id: job for job in new_jobs}
        for job_id in updated_ids or []:
            job = self.storage.get_job(job_id)
            if job is not None:
                merged.setdefault(job.id, job)
        # Kayıtlı ilanlardan yalnızca bu kullanıcı için henüz analiz/seçim yapılmamış olanlar.
        # (Önceden "new" durumundaki tüm ilanlar her turda yeniden dil modeline seçtiriliyordu;
        # tur dakikalarca sürüyor, "Yeni ilan çek" de onu bekliyordu.)
        stored = [job for job in self.storage.list_jobs(statuses=["new"], limit=limit) if job.id not in merged]
        if stored:
            decided = {s.job_id for s in self.storage.list_selections(job_ids=[job.id for job in stored], limit=len(stored))}
            for job in stored:
                analysis = self.storage.latest_analysis(job.id)
                if job.id in decided and analysis is not None and not self._analysis_stale(analysis, job):
                    continue
                merged.setdefault(job.id, job)
        return list(merged.values())[:limit]

    @staticmethod
    def _analysis_stale(analysis: JobAnalysis, job: JobPosting) -> bool:
        if analysis.job_hash:
            return analysis.job_hash != job_fingerprint(job.title, job.company, job.location, job.description)
        # Eski kayıtlarda özet yok: zaman damgasına göre karar ver.
        return bool(job.updated_at and analysis.created_at < job.updated_at)

    def _analyze_pending(self, jobs: List[JobPosting], provider: str) -> int:
        if not jobs:
            return 0
        from jobmatch.cv.analyzer import analyze_job

        cv = self.storage.get_base_cv("base")
        if cv is None:
            return 0
        count = 0
        for job in jobs:
            existing = self.storage.latest_analysis(job.id)
            # İlan içeriği analizden sonra değiştiyse (içerik özeti farklıysa) yeniden analiz edilir.
            if existing is not None and not self._analysis_stale(existing, job):
                self.storage.set_job_status_if(job.id, "analyzed", ["new"])
                continue
            try:
                analysis = analyze_job(cv, job, provider=provider)
                self.storage.insert_analysis(analysis)
            except Exception as exc:
                self._last_error = str(exc)
                continue
            self.storage.set_job_status_if(job.id, "analyzed", ["new"])
            count += 1
        return count

    def _select(self, jobs: List[JobPosting], config: AutoCollectConfig) -> Dict[str, int]:
        """Yeni ilanları (veya tüm kayıtlı ilanları) CV'ye göre seçer."""
        from jobmatch.cv.analyzer import analyze_job
        from jobmatch.automation.selection import select_jobs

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
                    self.storage.insert_analysis(analysis)
                except Exception as exc:
                    self._last_error = str(exc)
                    continue
            analyses[job.id] = analysis

        selections, _, _ = select_jobs(
            cv,
            candidates,
            analyses,  # type: ignore[arg-type]
            provider=config.provider,
            min_score=config.min_score,
            review_score=config.review_score,
        )

        selected_count = 0
        for selection in selections:
            self.storage.upsert_selection(selection)
            if selection.verdict == "selected":
                selected_count += 1
                # Daha önce "skipped" işaretlenen ilan yeniden uygun bulunduysa akışa alınır.
                self.storage.set_job_status_if(selection.job_id, "analyzed", ["skipped"])
            elif selection.verdict == "review":
                self.storage.set_job_status_if(selection.job_id, "analyzed", ["new"])
            elif selection.verdict == "rejected":
                # Kullanıcının ilerlettiği (tailored/approved/submitted) ilanlara dokunma.
                self.storage.set_job_status_if(selection.job_id, "skipped", ["new", "analyzed"])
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
