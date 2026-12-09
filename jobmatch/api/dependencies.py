"""FastAPI bağımlılıkları: paylaşılan depo, scraper servisi ve ayarlar."""
from __future__ import annotations

import threading
from typing import Optional

from jobmatch.core.config import get_settings
from jobmatch.automation.collector import AutoCollector
from jobmatch.automation.digest import DigestScheduler
from jobmatch.automation.inbox import InboxWatcher
from jobmatch.sources.scraper import ScraperService
from jobmatch.demo_data import seed_if_empty
from jobmatch.core.storage import Storage

#: Yeniden girişe izin veren kilit: `get_scraper()` -> `get_storage()` çağrısı
#: iç içe geçtiği için `Lock` kilitlenme (deadlock) yaratırdı.
_lock = threading.RLock()
_storage: Optional[Storage] = None
_scraper: Optional[ScraperService] = None
_collector: Optional[AutoCollector] = None
_digest: Optional[DigestScheduler] = None
_inbox: Optional[InboxWatcher] = None
_seeded = False


def get_storage() -> Storage:
    """Paylaşılan SQLite deposu (ilk çağrıda demo veri yüklenir)."""
    global _storage, _seeded
    with _lock:
        if _storage is None:
            settings = get_settings()
            _storage = Storage(settings.database_path)
        if not _seeded and get_settings().seed_demo_data:
            seed_if_empty(_storage)
            _seeded = True
        return _storage


def get_scraper() -> ScraperService:
    """Paylaşılan scraper servisi (proxy havuzu ve logları korunur)."""
    global _scraper
    with _lock:
        if _scraper is None:
            _scraper = ScraperService(storage=get_storage())
        return _scraper


def get_collector() -> AutoCollector:
    """Paylaşılan otomatik ilan toplayıcı."""
    global _collector
    with _lock:
        if _collector is None:
            _collector = AutoCollector(storage=get_storage())
        return _collector


def get_digest() -> DigestScheduler:
    """Paylaşılan günlük ilan özeti zamanlayıcısı."""
    global _digest
    with _lock:
        if _digest is None:
            _digest = DigestScheduler(storage=get_storage())
        return _digest


def get_inbox() -> InboxWatcher:
    """Paylaşılan IMAP gelen kutusu izleyicisi."""
    global _inbox
    with _lock:
        if _inbox is None:
            _inbox = InboxWatcher(storage=get_storage())
        return _inbox


def reset_dependencies() -> None:
    """Testler için bağımlılıkları sıfırlar."""
    global _storage, _scraper, _collector, _digest, _inbox, _seeded
    with _lock:
        if _inbox is not None:
            _inbox.stop()
        if _collector is not None:
            _collector.stop()
        if _digest is not None:
            _digest.stop()
        if _storage is not None:
            _storage.close()
        _storage = None
        _scraper = None
        _collector = None
        _digest = None
        _inbox = None
        _seeded = False
