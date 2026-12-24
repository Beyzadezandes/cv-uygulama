"""Onaylı başvuru aktarımı: e-posta, ATS API ve manuel portal.

Kurallar:
* Onay alınmadan hiçbir gönderim yapılmaz (`approval_status` + içerik parmak izi
  doğrulanır).
* `EMAIL_MODE=outbox` (varsayılan) iken e-posta gerçekten gönderilmez; mesaj
  `data/outbox` altına kaydedilir. Gerçek gönderim için SMTP ayarları gerekir.
* ATS uç noktaları varsayılan olarak yalnızca genel (public) adreslere
  gider; özel ağ adresleri `ATS_ALLOW_PRIVATE_ENDPOINTS=true` ile açılır.
"""
from __future__ import annotations

import ipaddress
import socket
import smtplib
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import httpx

from jobmatch.core.config import BASE_DIR, Settings, get_settings
from jobmatch.core.models import DispatchLog, TailoredApplication
from jobmatch.core.utils import display_path, new_id, utc_now

#: Manuel portal akışında kullanıcıya gösterilen metin başlıkları.
PORTAL_SECTIONS = (
    ("Kapak Yazısı", "cover_letter"),
    ("İlana Özel CV", "tailored_cv_text"),
)


class DispatchError(RuntimeError):
    """Aktarım sırasında oluşan, kullanıcıya gösterilebilir hata."""


# --------------------------------------------------------------------------- #
# E-posta
# --------------------------------------------------------------------------- #
def build_email(
    application: TailoredApplication,
    *,
    recipient: str,
    subject: str = "",
    body: str = "",
    sender: str = "",
    attach_cv: bool = True,
    reply_to: str = "",
) -> EmailMessage:
    """Onaylı başvuru paketinden e-posta mesajı oluşturur."""
    message = EmailMessage()
    message["Subject"] = subject or "Başvuru"
    message["From"] = sender or "jobmatch@example.com"
    message["To"] = recipient
    if reply_to:
        # Uygulama göndericisiyle giden başvurularda işverenin yanıtı adaya gider.
        message["Reply-To"] = reply_to
    message["Date"] = formatdate(localtime=False, usegmt=True)  # RFC 5322
    message["Message-ID"] = make_msgid(domain="jobmatch.local")
    message.set_content(body or application.cover_letter or "")
    if attach_cv and application.tailored_cv_text:
        message.add_attachment(
            application.tailored_cv_text.encode("utf-8"),
            maintype="text",
            subtype="plain",
            filename="ozgecmis.txt",
        )
    return message


def check_smtp(settings: Optional[Settings] = None) -> Tuple[bool, str]:
    """SMTP sunucusuna bağlanıp oturum açmayı dener; **e-posta göndermez**.

    Dönen mesaj kullanıcıya gösterilir; parola veya kullanıcı adı içermez.
    """
    settings = settings or get_settings()
    if settings.email_mode != "smtp":
        return False, "Uygulama göndericisi ayarlı değil: e-postalar gönderilmez, data/outbox klasörüne kaydedilir. Yönetim Paneli › E-posta göndericisi bölümünden bir hesap bağlayın."
    if not settings.smtp_host:
        return False, "SMTP_HOST boş."
    if not settings.smtp_user or not settings.smtp_password:
        return False, "SMTP_USER veya SMTP_PASSWORD boş. Gmail için uygulama parolası gerekir."
    try:
        if settings.smtp_port == 465:
            server_cm = smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=20)
        else:
            server_cm = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20)
        with server_cm as server:
            if settings.smtp_port != 465 and settings.smtp_use_tls:
                server.starttls()
            server.login(settings.smtp_user, settings.smtp_password)
    except smtplib.SMTPAuthenticationError:
        return False, "SMTP girişi reddedildi: kullanıcı adı veya uygulama parolası hatalı."
    except Exception as exc:  # ağ, TLS, zaman aşımı
        return False, f"SMTP sunucusuna bağlanılamadı ({type(exc).__name__})."
    return True, f"SMTP bağlantısı çalışıyor: {settings.smtp_host}:{settings.smtp_port}"


def send_email(
    application: TailoredApplication,
    *,
    recipient: str,
    subject: str = "",
    body: str = "",
    attach_cv: bool = True,
    settings: Optional[Settings] = None,
    reply_to: str = "",
) -> DispatchLog:
    """E-posta gönderir (outbox modunda kaydeder) ve `dispatch_logs` kaydı üretir."""
    settings = settings or get_settings()
    if not recipient or "@" not in recipient:
        raise DispatchError("Geçerli bir alıcı e-posta adresi gerekli.")

    message = build_email(
        application,
        recipient=recipient,
        subject=subject,
        body=body,
        sender=settings.smtp_from or settings.smtp_user,
        attach_cv=attach_cv,
        reply_to=reply_to,
    )
    raw = message.as_bytes()

    if settings.email_mode == "smtp" and settings.smtp_host:
        try:
            # 465 numaralı port örtük SSL kullanır; diğerlerinde STARTTLS.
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
            message_id = message.get("Message-ID") or f"<{new_id('msg_')}@jobmatch>"
            status = "sent"
            payload: Dict[str, Any] = {
                "mode": "smtp",
                "host": settings.smtp_host,
                "port": settings.smtp_port,
                "subject": subject,
            }
        except Exception as exc:
            log = DispatchLog(
                id=new_id("dsp_"),
                application_id=application.id,
                channel="email",
                recipient_or_endpoint=recipient,
                delivery_status="failed",
                response_payload={"error": str(exc), "mode": "smtp"},
                dispatched_at=utc_now(),
            )
            return log
    else:
        outbox_dir = get_settings().data_dir / "outbox"
        outbox_dir.mkdir(parents=True, exist_ok=True)
        stamp = utc_now().replace(":", "-")
        target = outbox_dir / f"{stamp}_{application.id}.eml"
        target.write_bytes(raw)
        message_id = message.get("Message-ID") or f"<{new_id('msg_')}@jobmatch>"
        status = "queued"
        payload = {
            "mode": "outbox",
            "outbox_path": display_path(target),
            "subject": subject,
            "note": "SMTP yapılandırılmadığı için mesaj outbox klasörüne kaydedildi.",
        }

    return DispatchLog(
        id=new_id("dsp_"),
        application_id=application.id,
        channel="email",
        recipient_or_endpoint=recipient,
        delivery_status=status,
        response_payload=payload,
        message_id=message_id,
        dispatched_at=utc_now(),
    )


# --------------------------------------------------------------------------- #
# ATS
# --------------------------------------------------------------------------- #
def _is_private_host(host: str) -> bool:
    """Adres özel ağ (localhost, 10.x, 192.168.x, 172.16-31.x, link-local) içinde mi?"""
    if not host:
        return True
    lowered = host.lower()
    if lowered in {"localhost", "localhost.localdomain"} or lowered.endswith(".local"):
        return True
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror:
        return True
    for info in infos:
        address = info[4][0]
        try:
            ip = ipaddress.ip_address(address)
        except ValueError:
            continue
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_unspecified:
            return True
    return False


def validate_endpoint(endpoint: str, allow_private: bool = False) -> str:
    """ATS uç noktasını doğrular; geçersizse `DispatchError` yükseltir."""
    if not endpoint:
        raise DispatchError("ATS hedef adresi boş.")
    parsed = urlparse(endpoint)
    if parsed.scheme not in {"http", "https"}:
        raise DispatchError("ATS hedefi yalnızca http/https olabilir.")
    if not parsed.netloc:
        raise DispatchError("ATS hedefi geçerli bir URL değil.")
    if not allow_private and _is_private_host(parsed.hostname or ""):
        raise DispatchError(
            "ATS hedefi özel ağ adresine işaret ediyor. "
            "ATS_ALLOW_PRIVATE_ENDPOINTS=true ile açılabilir."
        )
    return endpoint


def build_ats_payload(application: TailoredApplication, job_title: str = "", job_company: str = "") -> Dict[str, Any]:
    """ATS'e gönderilecek yapılandırılmış başvuru yükü."""
    return {
        "application_id": application.id,
        "job_title": job_title,
        "job_company": job_company,
        "candidate": {
            "tailored_cv_text": application.tailored_cv_text,
            "cover_letter": application.cover_letter,
            "structured_cv": application.tailored_cv_structured.model_dump(),
        },
        "grounding_audit": [note.model_dump() for note in application.grounding_audit],
        "integrity": application.integrity.model_dump(),
        "submitted_at": utc_now(),
    }


def send_ats(
    application: TailoredApplication,
    *,
    endpoint: str,
    job_title: str = "",
    job_company: str = "",
    settings: Optional[Settings] = None,
    transport: Optional[httpx.BaseTransport] = None,
) -> DispatchLog:
    """ATS webhook/API'ye başvuru yükünü gönderir."""
    settings = settings or get_settings()
    endpoint = validate_endpoint(endpoint, settings.ats_allow_private_endpoints)
    payload = build_ats_payload(application, job_title, job_company)

    try:
        with httpx.Client(timeout=settings.ats_timeout_seconds, transport=transport) as client:
            response = client.post(endpoint, json=payload)
    except httpx.HTTPError as exc:
        return DispatchLog(
            id=new_id("dsp_"),
            application_id=application.id,
            channel="ats_api",
            recipient_or_endpoint=endpoint,
            delivery_status="failed",
            response_payload={"error": str(exc)},
            dispatched_at=utc_now(),
        )

    body: Any
    try:
        body = response.json()
    except ValueError:
        body = {"raw": response.text[:2000]}

    status = "sent" if response.status_code < 400 else "failed"
    return DispatchLog(
        id=new_id("dsp_"),
        application_id=application.id,
        channel="ats_api",
        recipient_or_endpoint=endpoint,
        delivery_status=status,
        response_payload={
            "status_code": response.status_code,
            "response": body,
            "payload_summary": {
                "cv_chars": len(application.tailored_cv_text),
                "cover_letter_chars": len(application.cover_letter),
            },
        },
        message_id=str(body.get("id") or body.get("message_id") or "") if isinstance(body, dict) else "",
        dispatched_at=utc_now(),
    )


# --------------------------------------------------------------------------- #
# Manuel portal
# --------------------------------------------------------------------------- #
def manual_portal_package(
    application: TailoredApplication,
    *,
    apply_url: str = "",
    source: str = "",
    instructions: str = "",
) -> Dict[str, Any]:
    """Manuel portal akışı için kopyalanabilir/indirilebilir paket."""
    sections: List[Dict[str, str]] = []
    for label, attribute in PORTAL_SECTIONS:
        sections.append({"label": label, "key": attribute, "content": getattr(application, attribute, "")})
    return {
        "apply_url": apply_url,
        "source": source,
        "instructions": instructions
        or "Başvuru bağlantısını açın, aşağıdaki metinleri forma yapıştırın ve başvuruyu gönderin.",
        "sections": sections,
        "files": [
            {
                "name": "ozgecmis.txt",
                "content": application.tailored_cv_text,
                "mime": "text/plain",
            },
            {
                "name": "kapak-yazisi.txt",
                "content": application.cover_letter,
                "mime": "text/plain",
            },
        ],
    }


def manual_portal_log(application: TailoredApplication, *, apply_url: str, source: str = "") -> DispatchLog:
    """Manuel portal başvurusu için aktarım kaydı (gönderim yok, yalnızca takip)."""
    return DispatchLog(
        id=new_id("dsp_"),
        application_id=application.id,
        channel="manual_portal",
        recipient_or_endpoint=apply_url,
        delivery_status="queued",
        response_payload={
            "source": source,
            "note": "Manuel portal başvurusu: metinler panelden kopyalanıp forma yapıştırılmalıdır.",
            "cv_chars": len(application.tailored_cv_text),
            "cover_letter_chars": len(application.cover_letter),
        },
        dispatched_at=utc_now(),
    )


def outbox_listing(limit: int = 50) -> List[Dict[str, Any]]:
    """Outbox klasöründeki mesajları listeler (panelde "bekleyen gönderimler")."""
    outbox_dir = get_settings().data_dir / "outbox"
    if not outbox_dir.exists():
        return []
    items: List[Dict[str, Any]] = []
    for path in sorted(outbox_dir.glob("*.eml"), reverse=True)[:limit]:
        try:
            size = path.stat().st_size
        except OSError:
            size = 0
        items.append({"name": path.name, "path": display_path(path), "size": size})
    return items


def dump_outbox(name: str) -> Optional[str]:
    """Outbox mesajının içeriğini döndürür."""
    safe = Path(name).name
    path = get_settings().data_dir / "outbox" / safe
    if not path.exists():
        return None
    return path.read_text(encoding="utf-8", errors="replace")
