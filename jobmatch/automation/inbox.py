"""E-posta gelen kutusu izleme (IMAP, salt okunur).

İki iş yapar:

1. **Başvuru yanıtları:** İşverenlerden gelen e-postaları kullanıcının başvurularıyla
   eşleştirir (şirket adı, gönderen alan adı, ilan başlığı) ve türünü belirler:
   mülakat daveti, olumsuz yanıt, başvuru alındı, diğer.
2. **İlan bildirimleri:** Kariyer sitelerinin gönderdiği "size uygun ilanlar"
   e-postalarındaki ilan bağlantılarını ilan listesine ekler. İlan sayfası çekilmez
   (robots.txt kurallarına takılacak bir istek yapılmaz); yalnızca e-postadaki başlık
   ve bağlantı kaydedilir.

Gizlilik: bu iki türe girmeyen kişisel e-postalar saklanmaz; kutuda hiçbir şey
değiştirilmez (okunmadı işareti korunur, silme/taşıma yok). Parola Fernet ile
şifrelenmiş olarak saklanır ve yanıtlarda dönmez.
"""
from __future__ import annotations

import ipaddress
import re
import socket
import threading
from datetime import datetime, timedelta, timezone
from typing import Callable, Dict, Iterable, List, Optional, Tuple
from urllib.parse import urlparse, urlunparse

from jobmatch.core import secret_box
from jobmatch.core.config import Settings, get_settings
from jobmatch.core.context import user_scope
from jobmatch.core.models import InboxCheckResult, InboxMessage, InboxSettings, InboxSettingsUpdate, InboxStatus, JobPosting
from jobmatch.core.storage import Storage
from jobmatch.core.utils import new_id, sha256_hex, utc_now
from jobmatch.integrations.imap_client import ALLOWED_PORTS, Connector, ImapAccount, ImapError, ImapReader, MailMessage

CONFIG_KEY = "imap"
STATE_KEY = "imap_state"
#: Elle "şimdi kontrol et" için asgari aralık: dolmadan sunucuya yeniden bağlanılmaz.
MIN_MANUAL_GAP_SECONDS = 60
LOOP_SECONDS = 60
MAX_JOBS_PER_EMAIL = 30

#: Kariyer siteleri ve iş platformları (ilan bildirimi gönderenler).
JOB_SITE_DOMAINS = (
    "kariyer.net",
    "linkedin.com",
    "indeed.com",
    "isinolsun.com",
    "eleman.net",
    "secretcv.com",
    "yenibiris.com",
    "glassdoor.com",
    "monster.com",
    "jooble.org",
    "remoteok.com",
    "weworkremotely.com",
    "arbeitnow.com",
    "iskur.gov.tr",
    "kariyerkapisi.cbiko.gov.tr",
    "toptalent.co",
    "youthall.com",
    "anbean.com",
)

FREE_MAIL_DOMAINS = {
    "gmail.com",
    "googlemail.com",
    "hotmail.com",
    "outlook.com",
    "live.com",
    "yahoo.com",
    "icloud.com",
    "yandex.com",
    "yandex.com.tr",
    "proton.me",
    "protonmail.com",
    "mail.com",
}

ALERT_SUBJECT_WORDS = (
    "iş ilan",
    "ilanlar",
    "yeni ilan",
    "size uygun",
    "sizin için seçtik",
    "job alert",
    "jobs for you",
    "new jobs",
    "recommended jobs",
    "jobs matching",
)

CATEGORY_WORDS: Tuple[Tuple[str, Tuple[str, ...]], ...] = (
    (
        "rejection",
        (
            "maalesef",
            "olumsuz",
            "devam etmeme",
            "başka bir aday",
            "başka adaylar",
            "değerlendirmeye alamıyoruz",
            "unfortunately",
            "not to move forward",
            "not be moving forward",
            "won't be moving forward",
            "regret to inform",
            "other candidates",
            "position has been filled",
        ),
    ),
    (
        "interview",
        (
            "mülakat",
            "görüşme",
            "davet",
            "randevu",
            "tanışmak",
            "teknik değerlendirme",
            "interview",
            "schedule a call",
            "availability",
            "assessment",
            "case study",
        ),
    ),
    (
        "received",
        (
            "başvurunuz alındı",
            "başvurunuzu aldık",
            "başvurunuz için teşekkür",
            "başvurunuz görüntülendi",
            "received your application",
            "thank you for applying",
            "thanks for applying",
            "application received",
            "application was viewed",
        ),
    ),
)

_SKIP_LINK_WORDS = (
    "abonelik",
    "aboneliğ",
    "unsubscribe",
    "ayarlar",
    "settings",
    "preferences",
    "gizlilik",
    "privacy",
    "yardım",
    "help",
    "giriş yap",
    "sign in",
    "log in",
    "profil",
    "profile",
    "tümünü gör",
    "view all",
    "see all",
    "uygulamayı indir",
    "app store",
    "google play",
    "facebook",
    "twitter",
    "instagram",
    "youtube",
)

_COMPANY_NOISE = re.compile(
    r"\b(a\.?ş\.?|aş|ltd\.?|şti\.?|limited|şirketi|sanayi|ticaret|tic\.?|san\.?|inc\.?|llc|gmbh|corp\.?|co\.?|holding|teknoloji|technologies|technology)\b"
)


def _norm(text: str) -> str:
    text = (text or "").casefold().replace("ı", "i").replace("İ".casefold(), "i")
    return " ".join(re.sub(r"[^\w\s]", " ", text).split())


def _company_key(company: str) -> str:
    return " ".join(_COMPANY_NOISE.sub(" ", _norm(company)).split())


def _root_label(domain: str) -> str:
    """hr.techcorp.com.tr → techcorp"""
    parts = [p for p in domain.lower().split(".") if p]
    while len(parts) > 1 and parts[-1] in {"com", "net", "org", "tr", "io", "co", "gov", "edu", "uk", "de", "eu", "biz"}:
        parts.pop()
    return parts[-1] if parts else ""


def _domain_matches(domain: str, candidates: Iterable[str]) -> bool:
    domain = domain.lower()
    return any(domain == c or domain.endswith("." + c) for c in candidates)


def classify_category(subject: str, text: str) -> str:
    haystack = f"{subject} {text[:4000]}".casefold()
    for category, words in CATEGORY_WORDS:
        if any(word in haystack for word in words):
            return category
    return "other"


def is_job_alert(message: MailMessage) -> bool:
    if _domain_matches(message.from_domain, JOB_SITE_DOMAINS):
        subject = message.subject.casefold()
        # Kariyer sitesinden gelen her ileti ilan bildirimi değildir (ör. "başvurunuz görüntülendi").
        return any(word in subject for word in ALERT_SUBJECT_WORDS) or len(job_links(message)) >= 2
    return False


def _normalize_url(url: str) -> str:
    parsed = urlparse(url)
    return urlunparse((parsed.scheme.lower(), parsed.netloc.lower(), parsed.path.rstrip("/"), "", "", ""))


def job_links(message: MailMessage) -> List[Tuple[str, str]]:
    """İleti içindeki ilan bağlantıları: (url, başlık)."""
    sender_root = _root_label(message.from_domain)
    seen = set()
    found: List[Tuple[str, str]] = []
    for link in message.links:
        text = " ".join(link.text.split())
        if not (6 <= len(text) <= 140):
            continue
        lowered = text.casefold()
        if any(word in lowered for word in _SKIP_LINK_WORDS):
            continue
        host = (urlparse(link.url).hostname or "").lower()
        if not (_domain_matches(host, JOB_SITE_DOMAINS) or (sender_root and _root_label(host) == sender_root)):
            continue
        key = _normalize_url(link.url)
        if key in seen:
            continue
        seen.add(key)
        found.append((link.url, text))
        if len(found) >= MAX_JOBS_PER_EMAIL:
            break
    return found


def match_application(message: MailMessage, candidates: List[Dict[str, str]]) -> Optional[Dict[str, str]]:
    """İletiyi kullanıcının başvurularından biriyle eşleştirir (en güçlü işaret kazanır)."""
    subject_n = _norm(message.subject)
    haystack = _norm(f"{message.subject} {message.from_name} {message.text[:3000]}")
    sender_root = "" if message.from_domain in FREE_MAIL_DOMAINS else _root_label(message.from_domain)
    from_job_site = _domain_matches(message.from_domain, JOB_SITE_DOMAINS)
    best: Optional[Dict[str, str]] = None
    best_score = 0
    for item in candidates:
        score = 0
        company = _company_key(item.get("company", ""))
        title = _norm(item.get("title", ""))
        apply_host = (urlparse(item.get("apply_url", "")).hostname or "").lower()
        if sender_root and not from_job_site:
            company_compact = company.replace(" ", "")
            if len(sender_root) >= 4 and company_compact and (
                sender_root in company_compact or company_compact.startswith(sender_root)
            ):
                score += 3
            if apply_host and _root_label(apply_host) == sender_root:
                score += 3
        if len(company) >= 4 and company in haystack:
            score += 2
        if len(title) >= 6 and title in subject_n:
            score += 2
        if score > best_score:
            best, best_score = item, score
    return best if best_score >= 2 else None


def _private_host(host: str) -> bool:
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return False
    for info in infos:
        try:
            addr = ipaddress.ip_address(info[4][0])
        except ValueError:
            continue
        if addr.is_private or addr.is_loopback or addr.is_link_local or addr.is_reserved:
            return True
    return False


class InboxWatcher:
    """Kullanıcıların IMAP kutularını aralıklarla kontrol eden arka plan döngüsü."""

    def __init__(
        self,
        storage: Storage,
        settings: Optional[Settings] = None,
        connect: Optional[Connector] = None,
        clock: Optional[Callable[[], datetime]] = None,
    ) -> None:
        self.storage = storage
        self.settings = settings or get_settings()
        self._connect = connect
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._lock = threading.RLock()
        self._check_lock = threading.Lock()

    # --- ayarlar (etkin kullanıcıya göre) ---------------------------------- #
    def settings_for_user(self) -> Tuple[InboxSettings, bool]:
        stored = self.storage.get_setting(CONFIG_KEY)
        try:
            config = InboxSettings(**{k: v for k, v in stored.items() if k != "password_enc"})
        except Exception:
            config = InboxSettings()
        return config, bool(stored.get("password_enc"))

    def _state(self) -> Dict:
        return self.storage.get_setting(STATE_KEY)

    def _save_state(self, state: Dict) -> None:
        self.storage.set_setting(STATE_KEY, state)

    def _validate(self, config: InboxSettings) -> None:
        host = config.host.strip()
        if config.enabled or host:
            if not re.fullmatch(r"[A-Za-z0-9.-]{3,253}", host) or "." not in host:
                raise ValueError("Geçerli bir IMAP sunucu adresi girin (ör. imap.gmail.com).")
            if config.port not in ALLOWED_PORTS:
                raise ValueError("IMAP bağlantı noktası 993 (SSL) veya 143 (STARTTLS) olmalı.")
            if self.settings.app_env == "production" and _private_host(host):
                raise ValueError("Yayındaki sunucuda yerel ağ adreslerine IMAP bağlantısı yapılamaz.")
        if config.enabled and not config.username.strip():
            raise ValueError("IMAP kullanıcı adını (genellikle e-posta adresiniz) girin.")

    def update_settings(self, update: InboxSettingsUpdate) -> InboxStatus:
        config = InboxSettings(**update.model_dump(exclude={"password"}))
        config.host = config.host.strip().lower()
        config.username = config.username.strip()
        self._validate(config)
        stored = self.storage.get_setting(CONFIG_KEY)
        password_enc = stored.get("password_enc", "")
        if update.password:
            password_enc = secret_box.encrypt(update.password)
        if (stored.get("host"), stored.get("username")) != (config.host, config.username):
            # Başka hesaba geçildi: önceki kutunun UID'leri geçersiz.
            if not update.password:
                password_enc = ""
            self._save_state({})
        if config.enabled and not password_enc:
            raise ValueError("IMAP parolasını girin (Gmail/Outlook için uygulama parolası).")
        self.storage.set_setting(CONFIG_KEY, {**config.model_dump(), "password_enc": password_enc})
        if config.enabled:
            self.start()
        return self.status()

    def forget(self) -> InboxStatus:
        self.storage.delete_setting(CONFIG_KEY)
        self.storage.delete_setting(STATE_KEY)
        return self.status()

    def status(self) -> InboxStatus:
        config, has_password = self.settings_for_user()
        state = self._state()
        counts = self.storage.count_inbox_messages()
        next_at = ""
        if config.enabled and has_password:
            last = state.get("last_check_at", "")
            next_at = (
                (datetime.fromisoformat(last) + timedelta(minutes=config.interval_minutes)).isoformat() if last else utc_now()
            )
        return InboxStatus(
            settings=config,
            has_password=has_password,
            last_check_at=state.get("last_check_at", ""),
            last_result=state.get("last_result", ""),
            last_error=state.get("last_error", ""),
            next_check_at=next_at,
            replies=counts.get("reply", 0),
            job_alerts=counts.get("job_alert", 0),
        )

    def _account(self, config: InboxSettings) -> ImapAccount:
        stored = self.storage.get_setting(CONFIG_KEY)
        if not stored.get("password_enc"):
            raise ImapError("IMAP parolası kayıtlı değil.")
        return ImapAccount(
            host=config.host,
            port=config.port,
            username=config.username,
            password=secret_box.decrypt(stored["password_enc"]),
            use_ssl=config.use_ssl,
            folder=config.folder or "INBOX",
        )

    def _reader(self, config: InboxSettings) -> ImapReader:
        return ImapReader(self._account(config), connect=self._connect)

    # --- işlemler ---------------------------------------------------------- #
    def test_connection(self) -> InboxCheckResult:
        config, _ = self.settings_for_user()
        if not config.host or not config.username:
            return InboxCheckResult(ok=False, message="Önce IMAP sunucusunu ve kullanıcı adını kaydedin.")
        try:
            count = self._reader(config).test()
        except (ImapError, secret_box.SecretError) as exc:
            return InboxCheckResult(ok=False, message=str(exc))
        return InboxCheckResult(ok=True, message=f"Bağlantı başarılı: '{config.folder}' klasöründe {count} ileti var.")

    def check_now(self, manual: bool = True) -> InboxCheckResult:
        config, has_password = self.settings_for_user()
        if not config.host or not has_password:
            return InboxCheckResult(ok=False, message="Önce IMAP hesabınızı kaydedin.")
        state = self._state()
        last = state.get("last_check_at", "")
        if manual and last:
            elapsed = (self._clock() - datetime.fromisoformat(last)).total_seconds()
            if elapsed < MIN_MANUAL_GAP_SECONDS:
                # Asgari aralık dolmadı: sunucuya yeniden bağlanmadan önceki sonuç döner.
                return InboxCheckResult(
                    ok=not state.get("last_error"),
                    message=f"Az önce kontrol edildi ({int(elapsed)} sn önce). {state.get('last_result', '')}".strip(),
                )
        with self._check_lock:
            return self._run(config, state)

    def _candidates(self) -> List[Dict[str, str]]:
        items = []
        for application in self.storage.list_applications():
            job = self.storage.get_job(application.job_id)
            if job is None:
                continue
            items.append(
                {
                    "application_id": application.id,
                    "job_id": job.id,
                    "title": job.title,
                    "company": job.company,
                    "apply_url": job.apply_url,
                }
            )
        return items

    def _run(self, config: InboxSettings, state: Dict) -> InboxCheckResult:
        now_iso = self._clock().replace(microsecond=0).isoformat()
        try:
            result = self._reader(config).fetch_since(
                int(state.get("last_uid", 0) or 0), state.get("uidvalidity", ""), now=self._clock()
            )
        except (ImapError, secret_box.SecretError) as exc:
            state.update(last_check_at=now_iso, last_error=str(exc), last_result="")
            self._save_state(state)
            return InboxCheckResult(ok=False, message=str(exc))

        candidates = self._candidates() if config.track_replies else []
        replies = alerts = jobs_added = 0
        for message in result.messages:
            if config.track_replies and candidates:
                matched = match_application(message, candidates)
                if matched:
                    if self._save(message, "reply", classify_category(message.subject, message.text), matched):
                        replies += 1
                    continue
            if config.import_job_alerts and is_job_alert(message):
                added = self._import_jobs(message)
                if self._save(message, "job_alert", "alert", None, jobs_added=added):
                    alerts += 1
                    jobs_added += added
        summary = (
            f"{len(result.messages)} yeni ileti tarandı · {replies} başvuru yanıtı · "
            f"{alerts} ilan e-postası · {jobs_added} yeni ilan"
        )
        state.update(
            last_check_at=now_iso,
            last_uid=result.last_uid,
            uidvalidity=result.uidvalidity,
            last_result=summary,
            last_error="",
        )
        self._save_state(state)
        return InboxCheckResult(
            ok=True,
            message=summary,
            scanned=len(result.messages),
            replies=replies,
            job_alerts=alerts,
            jobs_added=jobs_added,
        )

    def _save(
        self, message: MailMessage, kind: str, category: str, matched: Optional[Dict[str, str]], jobs_added: int = 0
    ) -> bool:
        return self.storage.insert_inbox_message(
            {
                "id": new_id("mail_"),
                "message_id": message.message_id[:300],
                "kind": kind,
                "category": category,
                "from_name": message.from_name[:200],
                "from_addr": message.from_addr[:254],
                "subject": message.subject[:300],
                "snippet": message.text[:400],
                "received_at": message.received_at or utc_now(),
                "application_id": (matched or {}).get("application_id", ""),
                "job_id": (matched or {}).get("job_id", ""),
                "jobs_added": jobs_added,
                "created_at": utc_now(),
            }
        )

    def _import_jobs(self, message: MailMessage) -> int:
        added = 0
        for url, title in job_links(message):
            external_id = sha256_hex(_normalize_url(url))[:24]
            if self.storage.find_job_by_external("email", external_id):
                continue
            content_hash = sha256_hex(f"email|{external_id}")
            if self.storage.job_exists_by_hash(content_hash):
                continue
            site = _root_label(urlparse(url).hostname or "") or "e-posta"
            self.storage.insert_job(
                JobPosting(
                    source="email",
                    external_id=external_id,
                    title=title,
                    company="",
                    description=(
                        f"{site} ilan bildirimi e-postasından alındı (konu: {message.subject}). "
                        "Ayrıntılar için ilanı kaynağında açın."
                    ),
                    apply_url=url,
                    content_hash=content_hash,
                    query="e-posta",
                )
            )
            added += 1
        return added

    def messages(self, limit: int = 50, kind: str = "") -> List[InboxMessage]:
        views = []
        for row in self.storage.list_inbox_messages(limit=limit, kind=kind):
            job = self.storage.get_job(row["job_id"]) if row.get("job_id") else None
            views.append(
                InboxMessage(
                    **{k: row[k] for k in InboxMessage.model_fields if k in row},
                    job_title=job.title if job else "",
                    job_company=job.company if job else "",
                )
            )
        return views

    # --- arka plan döngüsü -------------------------------------------------- #
    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> bool:
        with self._lock:
            if self.running:
                return True
            self._stop_event.clear()
            self._thread = threading.Thread(target=self._loop, name="imap-inbox", daemon=True)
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
            if self._stop_event.wait(LOOP_SECONDS):
                break

    def tick_all(self) -> None:
        for uid in self.storage.user_scopes():
            if not uid:
                continue
            with user_scope(uid):
                try:
                    self.tick()
                except Exception as exc:  # pragma: no cover - döngü kırılmamalı
                    state = self._state()
                    state["last_error"] = f"Hata: {exc}"
                    self._save_state(state)

    def tick(self) -> Optional[InboxCheckResult]:
        config, has_password = self.settings_for_user()
        if not (config.enabled and has_password):
            return None
        last = self._state().get("last_check_at", "")
        if last and self._clock() < datetime.fromisoformat(last) + timedelta(minutes=config.interval_minutes):
            return None
        return self.check_now(manual=False)

    def any_enabled(self) -> bool:
        for uid in self.storage.user_scopes():
            if not uid:
                continue
            with user_scope(uid):
                config, has_password = self.settings_for_user()
                if config.enabled and has_password:
                    return True
        return False
