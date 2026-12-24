"""Günlük ilan özeti e-postası.

CV'ye uygun bulunan ilanları ("Seçildi", isteğe bağlı "İnceleme") kullanıcının
ayarladığı saatlerde — varsayılan **Europe/Istanbul** saat dilimiyle —
**kullanıcının kendi e-posta adresine** gönderir. Her ilanın yanında başvuru
bağlantısı bulunur; başvuru ilan sayfasından kullanıcı tarafından yapılır.

İşverenlere hiçbir şey gönderilmez. Özet, yalnızca kullanıcı panelden özeti
açıp alıcı adresini kendisi girdiğinde gönderilir (bu ayar kullanıcı onayıdır).
`EMAIL_MODE=outbox` iken mesaj gönderilmez, `data/outbox` klasörüne yazılır.
"""
from __future__ import annotations

import html
import smtplib
import threading
from datetime import date, datetime, time, timedelta, timezone, tzinfo
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from typing import Callable, Dict, List, Optional, Tuple

from jobmatch.automation import mail_sender
from jobmatch.core.context import user_scope
from jobmatch.core.config import BASE_DIR, Settings, get_settings
from jobmatch.core.models import (
    EmailDigestConfig,
    EmailDigestItem,
    EmailDigestPreview,
    EmailDigestSendResult,
    EmailDigestStatus,
)
from jobmatch.core.storage import Storage
from jobmatch.core.utils import display_path, utc_now

DIGEST_CONFIG_KEY = "email_digest"
DIGEST_STATE_KEY = "email_digest_state"
#: Tekrar gönderimi önlemek için hatırlanan en fazla ilan kimliği.
MAX_REMEMBERED_IDS = 5000
#: Zamanlayıcının saati kontrol etme aralığı (saniye).
CHECK_INTERVAL_SECONDS = 30.0

#: Türkiye 2016'dan beri yaz saati uygulamıyor: sabit UTC+3.
_TURKEY_FIXED = timezone(timedelta(hours=3), "TRT")
_TURKEY_NAMES = {"europe/istanbul", "asia/istanbul", "turkey"}


def resolve_timezone(name: str) -> tzinfo:
    """IANA saat dilimini döndürür.

    Windows'ta saat dilimi veritabanı `tzdata` paketiyle gelir; paket yoksa
    İstanbul için sabit UTC+3, diğerleri için UTC kullanılır.
    """
    key = (name or "Europe/Istanbul").strip()
    try:
        from zoneinfo import ZoneInfo

        return ZoneInfo(key)
    except Exception:
        if key.lower() in _TURKEY_NAMES:
            return _TURKEY_FIXED
        return timezone.utc


def _slot_key(day: date, hhmm: str) -> str:
    return f"{day.isoformat()} {hhmm}"


def _slot_datetime(day: date, hhmm: str, tz: tzinfo) -> datetime:
    hour, minute = (int(part) for part in hhmm.split(":"))
    return datetime.combine(day, time(hour, minute), tzinfo=tz)


def due_slot(config: EmailDigestConfig, now_local: datetime, last_slot: str) -> Optional[str]:
    """Bugün saati gelmiş ama henüz işlenmemiş en son gönderim dilimi."""
    due: Optional[str] = None
    for hhmm in config.send_times:
        slot_at = _slot_datetime(now_local.date(), hhmm, now_local.tzinfo or timezone.utc)
        key = _slot_key(now_local.date(), hhmm)
        if now_local >= slot_at and key > (last_slot or ""):
            due = key
    return due


def latest_passed_slot(config: EmailDigestConfig, now_local: datetime) -> str:
    """Bugün saati geçmiş en son dilim (yoksa boş)."""
    passed = ""
    for hhmm in config.send_times:
        if now_local >= _slot_datetime(now_local.date(), hhmm, now_local.tzinfo or timezone.utc):
            passed = _slot_key(now_local.date(), hhmm)
    return passed


def next_slot(config: EmailDigestConfig, now_local: datetime, last_slot: str) -> Optional[datetime]:
    """Sıradaki gönderim zamanı (yerel saat)."""
    tz = now_local.tzinfo or timezone.utc
    due = due_slot(config, now_local, last_slot)
    if due:  # saati geçmiş, henüz işlenmemiş dilim: bir sonraki kontrolde gönderilir
        day_text, hhmm = due.split(" ")
        return _slot_datetime(date.fromisoformat(day_text), hhmm, tz)
    for offset in (0, 1):
        day = now_local.date() + timedelta(days=offset)
        for hhmm in config.send_times:
            slot_at = _slot_datetime(day, hhmm, tz)
            if slot_at > now_local:
                return slot_at
    return None


# --------------------------------------------------------------------------- #
# İçerik
# --------------------------------------------------------------------------- #
def collect_items(
    storage: Storage, config: EmailDigestConfig, exclude_ids: Optional[set] = None
) -> List[EmailDigestItem]:
    """Özete girecek ilanlar: CV'ye uygun, başvurulmamış, (isteğe bağlı) yeni olanlar."""
    from jobmatch.sources.deep_links import prepare_apply_link

    verdicts = ["selected", "review"] if config.include_review else ["selected"]
    seen: set = set()
    items: List[EmailDigestItem] = []
    for selection in storage.list_selections(verdicts=verdicts, limit=2000):
        if selection.job_id in seen:
            continue
        seen.add(selection.job_id)
        if exclude_ids and selection.job_id in exclude_ids:
            continue
        job = storage.get_job(selection.job_id)
        if job is None or job.status in {"skipped", "submitted"} or job.is_demo:
            continue
        link = prepare_apply_link(
            job.apply_url,
            title=job.title,
            company=job.company,
            source=job.source,
            external_id=job.external_id,
            job_id=job.id,
            description=job.description,
        )
        items.append(
            EmailDigestItem(
                job_id=job.id,
                title=job.title,
                company=job.company,
                location=job.location,
                source=job.source,
                verdict=selection.verdict,
                match_score=selection.match_score,
                matched_skills=list(selection.matched_skills)[:8],
                gap_skills=list(selection.gap_skills)[:5],
                apply_url=link.apply_url,
                apply_note=link.instructions,
            )
        )
    items.sort(key=lambda item: (item.verdict != "selected", -item.match_score))
    return items[: config.max_jobs]


def render_digest(items: List[EmailDigestItem], now_local: datetime, tz_label: str) -> Tuple[str, str, str]:
    """(konu, düz metin, HTML) üretir."""
    stamp = now_local.strftime("%d.%m.%Y %H:%M")
    if items:
        subject = f"JobMatch · CV'nize uygun {len(items)} ilan · {stamp}"
    else:
        subject = f"JobMatch · Bugün yeni uygun ilan yok · {stamp}"

    lines = [f"CV'nize uygun ilanlar — {stamp} ({tz_label})", ""]
    if not items:
        lines.append("Son özetten bu yana CV'nize uygun yeni ilan bulunamadı.")
    for index, item in enumerate(items, start=1):
        head = " — ".join(p for p in (item.title, item.company) if p)
        meta = " · ".join(p for p in (item.location, item.source, f"Uyum %{item.match_score}") if p)
        lines.append(f"{index}. {head}")
        lines.append(f"   {meta}")
        if item.matched_skills:
            lines.append(f"   Eşleşen: {', '.join(item.matched_skills)}")
        if item.gap_skills:
            lines.append(f"   Eksik: {', '.join(item.gap_skills)}")
        lines.append(f"   Başvur: {item.apply_url or '—'}")
        lines.append("")
    lines.append("Başvurular ilan bağlantısından yapılır. Bu e-posta JobMatch tarafından otomatik gönderildi.")
    text = "\n".join(lines).strip() + "\n"

    esc = html.escape
    rows: List[str] = []
    for item in items:
        badge_color = "#15803d" if item.verdict == "selected" else "#b45309"
        badge_text = "Uygun" if item.verdict == "selected" else "İncele"
        meta = " · ".join(esc(p) for p in (item.company, item.location, item.source) if p)
        skills = ""
        if item.matched_skills:
            skills += f'<div style="font-size:13px;color:#334155">Eşleşen: {esc(", ".join(item.matched_skills))}</div>'
        if item.gap_skills:
            skills += f'<div style="font-size:13px;color:#64748b">Eksik: {esc(", ".join(item.gap_skills))}</div>'
        button = (
            f'<a href="{esc(item.apply_url, quote=True)}" '
            'style="display:inline-block;margin-top:8px;padding:8px 14px;background:#2563eb;color:#fff;'
            'text-decoration:none;border-radius:6px;font-size:14px">İlana git ve başvur</a>'
            if item.apply_url
            else ""
        )
        rows.append(
            '<tr><td style="padding:14px 0;border-bottom:1px solid #e2e8f0">'
            f'<div style="font-size:16px;font-weight:600;color:#0f172a">{esc(item.title or "İlan")}'
            f' <span style="font-size:12px;font-weight:600;color:#fff;background:{badge_color};'
            f'border-radius:4px;padding:2px 6px;vertical-align:middle">{badge_text} · %{item.match_score}</span></div>'
            f'<div style="font-size:14px;color:#475569;margin:2px 0 6px">{meta}</div>'
            f"{skills}{button}</td></tr>"
        )
    body = "".join(rows) or (
        '<tr><td style="padding:14px 0;color:#475569">Son özetten bu yana CV\'nize uygun yeni ilan bulunamadı.</td></tr>'
    )
    html_doc = (
        '<!doctype html><html lang="tr"><body style="margin:0;padding:24px;background:#f8fafc;'
        'font-family:Segoe UI,Arial,sans-serif">'
        '<table role="presentation" width="100%" style="max-width:640px;margin:0 auto;background:#fff;'
        'border:1px solid #e2e8f0;border-radius:10px;padding:8px 24px">'
        f'<tr><td style="padding:16px 0 8px"><div style="font-size:20px;font-weight:700;color:#0f172a">'
        f"CV'nize uygun ilanlar</div><div style=\"font-size:13px;color:#64748b\">{esc(stamp)} ({esc(tz_label)})"
        f"</div></td></tr>{body}"
        '<tr><td style="padding:14px 0;font-size:12px;color:#94a3b8">Başvurular ilan bağlantısından yapılır. '
        "Bu e-posta JobMatch tarafından otomatik gönderildi.</td></tr></table></body></html>"
    )
    return subject, text, html_doc


def build_message(subject: str, text: str, html_doc: str, *, sender: str, recipient: str) -> EmailMessage:
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = sender or recipient
    message["To"] = recipient
    message["Date"] = formatdate(localtime=False, usegmt=True)
    message["Message-ID"] = make_msgid(domain="jobmatch.local")
    message.set_content(text)
    message.add_alternative(html_doc, subtype="html")
    return message


def deliver(message: EmailMessage, settings: Settings) -> Tuple[str, str]:
    """Mesajı SMTP ile gönderir ya da outbox'a yazar. (durum, outbox_yolu) döndürür."""
    if settings.email_mode == "smtp" and settings.smtp_host:
        if settings.smtp_port == 465:
            server_cm = smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=30)
        else:
            server_cm = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=30)
        with server_cm as server:
            if settings.smtp_port != 465 and settings.smtp_use_tls:
                server.starttls()
            if settings.smtp_user:
                server.login(settings.smtp_user, settings.smtp_password)
            server.send_message(message)
        return "sent", ""
    outbox_dir = get_settings().data_dir / "outbox"
    outbox_dir.mkdir(parents=True, exist_ok=True)
    target = outbox_dir / f"{utc_now().replace(':', '-')}_ilan-ozeti.eml"
    target.write_bytes(message.as_bytes())
    return "queued", display_path(target)


# --------------------------------------------------------------------------- #
# Zamanlayıcı
# --------------------------------------------------------------------------- #
class DigestScheduler:
    """Ayarlanan saatlerde özet e-postasını gönderen arka plan döngüsü."""

    def __init__(
        self,
        storage: Storage,
        settings: Optional[Settings] = None,
        clock: Optional[Callable[[], datetime]] = None,
        sender: Optional[Callable[[EmailMessage, Settings], Tuple[str, str]]] = None,
    ) -> None:
        self.storage = storage
        self.settings = settings or get_settings()
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._sender = sender or deliver
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._lock = threading.RLock()
        self._send_lock = threading.RLock()

    # --- ayarlar ------------------------------------------------------- #
    def config(self) -> EmailDigestConfig:
        stored = self.storage.get_setting(DIGEST_CONFIG_KEY)
        if not stored:
            return EmailDigestConfig()
        try:
            return EmailDigestConfig(**stored)
        except Exception:
            return EmailDigestConfig()

    def _state(self) -> Dict:
        return self.storage.get_setting(DIGEST_STATE_KEY)

    def _save_state(self, state: Dict) -> None:
        self.storage.set_setting(DIGEST_STATE_KEY, state)

    def update_config(self, config: EmailDigestConfig) -> EmailDigestConfig:
        if config.enabled and "@" not in config.recipient:
            raise ValueError("Özeti açmak için geçerli bir alıcı e-posta adresi girin.")
        previous = self.config()
        self.storage.set_setting(DIGEST_CONFIG_KEY, config.model_dump())
        # Yeni açıldıysa ya da saatler değiştiyse bugünün geçmiş dilimleri hemen
        # gönderilmesin: ilk gönderim bir sonraki saatte olur.
        if config.enabled and (not previous.enabled or previous.send_times != config.send_times
                               or previous.timezone != config.timezone):
            state = self._state()
            state["last_slot"] = max(state.get("last_slot", ""), latest_passed_slot(config, self.now_local(config)))
            self._save_state(state)
        if config.enabled and not self.running:
            self.start()
        elif not config.enabled and self.running:
            self.stop()
        return config

    def now_local(self, config: Optional[EmailDigestConfig] = None) -> datetime:
        config = config or self.config()
        return self._clock().astimezone(resolve_timezone(config.timezone))

    # --- yaşam döngüsü ------------------------------------------------- #
    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> bool:
        with self._lock:
            if self.running:
                return True
            if not self.config().enabled:
                return False
            self._stop_event.clear()
            self._thread = threading.Thread(target=self._loop, name="email-digest", daemon=True)
            self._thread.start()
            return True

    def stop(self, timeout: float = 5.0) -> None:
        with self._lock:
            self._stop_event.set()
            thread = self._thread
            self._thread = None
        if thread is not None and thread.is_alive():
            thread.join(timeout=timeout)

    def _loop(self) -> None:
        while not self._stop_event.is_set():
            self.tick_all()
            if self._stop_event.wait(CHECK_INTERVAL_SECONDS):
                break

    def tick_all(self) -> None:
        """Her kullanıcının kendi özet ayarına göre saati gelmiş özetini gönderir."""
        for uid in self.storage.user_scopes():
            with user_scope(uid):
                try:
                    self.tick()
                except Exception as exc:  # pragma: no cover - döngü kırılmamalı
                    state = self._state()
                    state["last_result"] = f"Hata: {exc}"
                    self._save_state(state)

    def tick(self) -> Optional[EmailDigestSendResult]:
        """Saati gelmiş dilim varsa özeti gönderir."""
        config = self.config()
        if not config.enabled:
            return None
        state = self._state()
        slot = due_slot(config, self.now_local(config), state.get("last_slot", ""))
        if not slot:
            return None
        return self.send(config=config, slot=slot)

    # --- gönderim ------------------------------------------------------ #
    def preview(self, config: Optional[EmailDigestConfig] = None) -> EmailDigestPreview:
        config = config or self.config()
        exclude = set(self._state().get("sent_job_ids", [])) if config.only_new else None
        items = collect_items(self.storage, config, exclude)
        subject, text, html_doc = render_digest(items, self.now_local(config), self._tz_label(config))
        return EmailDigestPreview(subject=subject, text=text, html=html_doc, items=items)

    def send(self, config: Optional[EmailDigestConfig] = None, slot: str = "") -> EmailDigestSendResult:
        config = config or self.config()
        with self._send_lock:
            state = self._state()
            if slot and slot <= state.get("last_slot", ""):
                return EmailDigestSendResult(status="skipped", message="Bu dilim zaten işlendi.")
            if "@" not in config.recipient:
                return EmailDigestSendResult(status="failed", message="Alıcı e-posta adresi tanımlı değil.")

            preview = self.preview(config)
            result: EmailDigestSendResult
            if not preview.items and not config.send_when_empty:
                result = EmailDigestSendResult(
                    status="skipped",
                    recipient=config.recipient,
                    message="Gönderilecek yeni uygun ilan yok; e-posta gönderilmedi.",
                )
            else:
                settings, _source = mail_sender.effective(self.storage, self.settings)
                message = build_message(
                    preview.subject,
                    preview.text,
                    preview.html,
                    sender=settings.smtp_from or settings.smtp_user,
                    recipient=config.recipient,
                )
                try:
                    status, outbox_path = self._sender(message, settings)
                except Exception as exc:
                    result = EmailDigestSendResult(
                        status="failed",
                        count=len(preview.items),
                        recipient=config.recipient,
                        subject=preview.subject,
                        message=f"Gönderim başarısız: {exc}",
                    )
                else:
                    result = EmailDigestSendResult(
                        status="sent" if status == "sent" else "queued",
                        count=len(preview.items),
                        recipient=config.recipient,
                        subject=preview.subject,
                        outbox_path=outbox_path,
                        message=(
                            f"{len(preview.items)} ilan {config.recipient} adresine gönderildi."
                            if status == "sent"
                            else "E-posta gönderici hesabı ayarlı değil: e-posta gönderilmedi, "
                            f"{outbox_path} dosyasına kaydedildi. Hesabım › E-posta gönderimi bölümünden "
                            "hesabınızı bağlayın."
                        ),
                    )
                    if status == "sent":
                        remembered = list(state.get("sent_job_ids", []))
                        remembered.extend(item.job_id for item in preview.items if item.job_id not in remembered)
                        state["sent_job_ids"] = remembered[-MAX_REMEMBERED_IDS:]
                        state["last_sent_at"] = self.now_local(config).replace(microsecond=0).isoformat()

            if result.status == "failed":
                self.storage.add_notification("error", "email", "E-posta özeti gönderilemedi", result.message)
            if slot:
                state["last_slot"] = slot
            state["last_result"] = result.message
            state["last_count"] = result.count
            self._save_state(state)
            return result

    # --- durum --------------------------------------------------------- #
    def _tz_label(self, config: EmailDigestConfig) -> str:
        offset = self.now_local(config).strftime("%z")
        offset = f"UTC{offset[:3]}:{offset[3:]}" if offset else "UTC"
        return f"{config.timezone}, {offset}"

    def status(self) -> EmailDigestStatus:
        config = self.config()
        state = self._state()
        now_local = self.now_local(config)
        upcoming = next_slot(config, now_local, state.get("last_slot", "")) if config.enabled else None
        settings, source = mail_sender.effective(self.storage, self.settings)
        try:
            pending = len(self.preview(config).items)
        except Exception:
            pending = 0
        return EmailDigestStatus(
            config=config,
            running=self.running,
            email_mode=settings.email_mode,
            smtp_configured=source != "none",
            sender=settings.smtp_from or settings.smtp_user,
            timezone_label=self._tz_label(config),
            now_local=now_local.replace(microsecond=0).isoformat(),
            next_send_at=upcoming.isoformat() if upcoming else "",
            last_sent_at=state.get("last_sent_at", ""),
            last_result=state.get("last_result", ""),
            last_count=int(state.get("last_count", 0) or 0),
            pending_count=pending,
        )
