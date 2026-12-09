"""Salt okunur IMAP istemcisi.

* Klasör ``readonly`` açılır ve iletiler ``BODY.PEEK[]`` ile alınır: e-postalar
  okunmuş olarak işaretlenmez, silinmez, taşınmaz.
* Yalnızca son kontrolden sonra gelen iletiler (UID) indirilir; ilk kontrolde
  son birkaç günün iletilerine bakılır.
* Bağlantı katmanı enjekte edilebilir (testlerde sahte sunucu kullanılır).
"""
from __future__ import annotations

import email
import imaplib
import re
import ssl
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from email.header import decode_header, make_header
from email.message import Message
from email.utils import parseaddr, parsedate_to_datetime
from typing import Callable, List, Optional, Tuple

from bs4 import BeautifulSoup

ALLOWED_PORTS = (993, 143)
FIRST_RUN_DAYS = 14
MAX_MESSAGES_PER_CHECK = 150
MAX_BODY_CHARS = 20_000


class ImapError(RuntimeError):
    """Bağlantı, oturum açma veya okuma hatası (kullanıcıya gösterilebilir metin)."""


@dataclass
class ImapAccount:
    host: str
    port: int
    username: str
    password: str
    use_ssl: bool = True
    folder: str = "INBOX"


@dataclass
class MailLink:
    url: str
    text: str


@dataclass
class MailMessage:
    uid: int
    message_id: str
    from_name: str
    from_addr: str
    subject: str
    received_at: str
    text: str
    links: List[MailLink] = field(default_factory=list)

    @property
    def from_domain(self) -> str:
        return self.from_addr.rsplit("@", 1)[-1].lower() if "@" in self.from_addr else ""


@dataclass
class FetchResult:
    messages: List[MailMessage]
    uidvalidity: str
    last_uid: int
    total_in_folder: int


Connector = Callable[[ImapAccount, float], imaplib.IMAP4]


def default_connect(account: ImapAccount, timeout: float = 30.0) -> imaplib.IMAP4:
    if account.port not in ALLOWED_PORTS:
        raise ImapError("IMAP bağlantı noktası 993 (SSL) veya 143 (STARTTLS) olmalı.")
    try:
        if account.use_ssl:
            return imaplib.IMAP4_SSL(account.host, account.port, ssl_context=ssl.create_default_context(), timeout=timeout)
        conn = imaplib.IMAP4(account.host, account.port, timeout=timeout)
        conn.starttls(ssl_context=ssl.create_default_context())  # parola asla düz metin gitmez
        return conn
    except (OSError, imaplib.IMAP4.error, ssl.SSLError) as exc:
        raise ImapError(f"IMAP sunucusuna bağlanılamadı ({account.host}:{account.port}): {exc}") from exc


def _decode(value: Optional[str]) -> str:
    if not value:
        return ""
    try:
        return str(make_header(decode_header(value))).strip()
    except Exception:
        return str(value).strip()


def _quote_folder(folder: str) -> str:
    folder = (folder or "INBOX").strip() or "INBOX"
    return '"' + folder.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _html_to_text_and_links(html: str) -> Tuple[str, List[MailLink]]:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "head"]):
        tag.decompose()
    links: List[MailLink] = []
    for anchor in soup.find_all("a", href=True):
        href = anchor["href"].strip()
        if href.lower().startswith(("http://", "https://")):
            links.append(MailLink(url=href, text=" ".join(anchor.get_text(" ").split())))
    return " ".join(soup.get_text(" ").split()), links


_URL_RE = re.compile(r"https?://[^\s<>\"')]+")


def parse_message(uid: int, raw: bytes) -> MailMessage:
    msg: Message = email.message_from_bytes(raw)
    name, addr = parseaddr(_decode(msg.get("From")))
    received = ""
    try:
        parsed = parsedate_to_datetime(msg.get("Date")) if msg.get("Date") else None
        if parsed is not None:
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            received = parsed.astimezone(timezone.utc).replace(microsecond=0).isoformat()
    except (TypeError, ValueError):
        received = ""

    plain, html = "", ""
    for part in msg.walk() if msg.is_multipart() else [msg]:
        if part.get_content_maintype() == "multipart" or part.get_filename():
            continue  # ekler okunmaz
        ctype = part.get_content_type()
        if ctype not in ("text/plain", "text/html"):
            continue
        try:
            payload = part.get_payload(decode=True) or b""
            text = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
        except (LookupError, AttributeError):
            continue
        if ctype == "text/plain" and not plain:
            plain = text
        elif ctype == "text/html" and not html:
            html = text

    links: List[MailLink] = []
    if html:
        html_text, links = _html_to_text_and_links(html)
        body = plain or html_text
    else:
        body = plain
        links = [MailLink(url=url, text="") for url in _URL_RE.findall(plain)]
    body = " ".join(body.split())[:MAX_BODY_CHARS]
    return MailMessage(
        uid=uid,
        message_id=(msg.get("Message-ID") or "").strip() or f"uid-{uid}",
        from_name=name.strip(),
        from_addr=addr.strip().lower(),
        subject=_decode(msg.get("Subject")),
        received_at=received,
        text=body,
        links=links,
    )


class ImapReader:
    def __init__(self, account: ImapAccount, connect: Optional[Connector] = None, timeout: float = 30.0) -> None:
        self.account = account
        self._connect = connect or default_connect
        self._timeout = timeout

    def _open(self) -> imaplib.IMAP4:
        conn = self._connect(self.account, self._timeout)
        try:
            conn.login(self.account.username, self.account.password)
        except imaplib.IMAP4.error as exc:
            self._close(conn)
            raise ImapError(
                "IMAP oturumu açılamadı: kullanıcı adı veya parola hatalı. Gmail/Outlook için "
                "hesap parolası yerine uygulama parolası gerekir."
            ) from exc
        status, data = conn.select(_quote_folder(self.account.folder), readonly=True)
        if status != "OK":
            self._close(conn)
            raise ImapError(f"'{self.account.folder}' klasörü açılamadı.")
        return conn

    @staticmethod
    def _close(conn: imaplib.IMAP4) -> None:
        try:
            conn.logout()
        except Exception:
            pass

    @staticmethod
    def _uidvalidity(conn: imaplib.IMAP4) -> str:
        try:
            _, data = conn.response("UIDVALIDITY")
            return (data[0].decode() if isinstance(data[0], bytes) else str(data[0])) if data and data[0] else ""
        except Exception:
            return ""

    def test(self) -> int:
        """Bağlanır, oturum açar ve klasördeki ileti sayısını döndürür."""
        conn = self._open()
        try:
            status, data = conn.uid("SEARCH", None, "ALL")
            return len(data[0].split()) if status == "OK" and data and data[0] else 0
        finally:
            self._close(conn)

    def fetch_since(self, last_uid: int, uidvalidity: str, now: Optional[datetime] = None) -> FetchResult:
        conn = self._open()
        try:
            current_validity = self._uidvalidity(conn)
            if uidvalidity and current_validity and uidvalidity != current_validity:
                last_uid = 0  # klasör yeniden oluşturulmuş: UID'ler geçersiz
            if last_uid > 0:
                status, data = conn.uid("SEARCH", None, f"UID {last_uid + 1}:*")
            else:
                since = (now or datetime.now(timezone.utc)) - timedelta(days=FIRST_RUN_DAYS)
                status, data = conn.uid("SEARCH", None, "SINCE", since.strftime("%d-%b-%Y"))
            if status != "OK":
                raise ImapError("İletiler listelenemedi.")
            uids = sorted({int(x) for x in (data[0].split() if data and data[0] else [])})
            uids = [uid for uid in uids if uid > last_uid][-MAX_MESSAGES_PER_CHECK:]
            status_all, all_data = conn.uid("SEARCH", None, "ALL")
            total = len(all_data[0].split()) if status_all == "OK" and all_data and all_data[0] else 0
            messages: List[MailMessage] = []
            for uid in uids:
                status, parts = conn.uid("FETCH", str(uid), "(BODY.PEEK[])")
                if status != "OK" or not parts:
                    continue
                raw = next((p[1] for p in parts if isinstance(p, tuple) and len(p) > 1), None)
                if raw:
                    try:
                        messages.append(parse_message(uid, raw))
                    except Exception:  # pragma: no cover - bozuk ileti diğerlerini engellemesin
                        continue
            new_last = max([last_uid, *uids]) if uids else last_uid
            return FetchResult(messages=messages, uidvalidity=current_validity, last_uid=new_last, total_in_folder=total)
        except imaplib.IMAP4.error as exc:
            raise ImapError(f"IMAP okuma hatası: {exc}") from exc
        finally:
            self._close(conn)
