"""SQLite depolama katmanı.

Şemadaki beş varlık için CRUD sağlar:
``base_cv``, ``job_postings``, ``job_analyses``, ``tailored_applications``,
``dispatch_logs``. Alan adları `models.py` içindeki Pydantic modelleriyle birebir
eşlenir; karmaşık alanlar JSON metni olarak saklanır.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Iterable, Iterator, List, Optional, Sequence

from jobmatch.core.models import (
    ApplicationView,
    BaseCV,
    DispatchLog,
    DispatchLogView,
    GeneratedCV,
    JobAnalysis,
    JobPosting,
    JobSelection,
    ScrapeRunView,
    TailoredApplication,
)
from jobmatch.core.context import current_user_id
from jobmatch.core.utils import job_fingerprint, utc_now

SCHEMA = """
CREATE TABLE IF NOT EXISTS base_cv (
    id                TEXT PRIMARY KEY,
    full_name         TEXT NOT NULL DEFAULT '',
    contact_info      TEXT NOT NULL DEFAULT '{}',
    summary           TEXT NOT NULL DEFAULT '',
    education         TEXT NOT NULL DEFAULT '[]',
    experience        TEXT NOT NULL DEFAULT '[]',
    projects          TEXT NOT NULL DEFAULT '[]',
    skills            TEXT NOT NULL DEFAULT '[]',
    certifications    TEXT NOT NULL DEFAULT '[]',
    languages         TEXT NOT NULL DEFAULT '[]',
    activities        TEXT NOT NULL DEFAULT '[]',
    raw_text          TEXT NOT NULL DEFAULT '',
    is_reference      INTEGER NOT NULL DEFAULT 1,
    is_demo           INTEGER NOT NULL DEFAULT 0,
    updated_at        TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS job_postings (
    id             TEXT PRIMARY KEY,
    source         TEXT NOT NULL,
    external_id    TEXT NOT NULL DEFAULT '',
    title          TEXT NOT NULL DEFAULT '',
    company        TEXT NOT NULL DEFAULT '',
    location       TEXT NOT NULL DEFAULT '',
    employment_type TEXT NOT NULL DEFAULT '',
    description    TEXT NOT NULL DEFAULT '',
    apply_url      TEXT NOT NULL DEFAULT '',
    content_hash   TEXT NOT NULL DEFAULT '',
    status         TEXT NOT NULL DEFAULT 'new',
    query          TEXT NOT NULL DEFAULT '',
    is_demo        INTEGER NOT NULL DEFAULT 0,
    created_at     TEXT NOT NULL DEFAULT '',
    last_seen_at   TEXT NOT NULL DEFAULT '',
    updated_at     TEXT NOT NULL DEFAULT '',
    expires_at     TEXT NOT NULL DEFAULT '',
    title_tr       TEXT NOT NULL DEFAULT '',
    description_tr TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_job_postings_hash ON job_postings(content_hash);
CREATE INDEX IF NOT EXISTS idx_job_postings_status ON job_postings(status);
CREATE INDEX IF NOT EXISTS idx_job_postings_source ON job_postings(source);
CREATE INDEX IF NOT EXISTS idx_job_postings_external ON job_postings(source, external_id);

CREATE TABLE IF NOT EXISTS job_analyses (
    id                 TEXT PRIMARY KEY,
    job_id             TEXT NOT NULL,
    match_score        INTEGER NOT NULL DEFAULT 0,
    matched_skills     TEXT NOT NULL DEFAULT '[]',
    gap_skills         TEXT NOT NULL DEFAULT '[]',
    fit_summary        TEXT NOT NULL DEFAULT '',
    recommended_action TEXT NOT NULL DEFAULT 'tailor_and_review',
    created_at         TEXT NOT NULL DEFAULT '',
    provider           TEXT NOT NULL DEFAULT 'local',
    model              TEXT NOT NULL DEFAULT '',
    evidence           TEXT NOT NULL DEFAULT '[]',
    unverified_claims  TEXT NOT NULL DEFAULT '[]',
    integrity_notes    TEXT NOT NULL DEFAULT '[]',
    job_hash           TEXT NOT NULL DEFAULT '',
    FOREIGN KEY (job_id) REFERENCES job_postings(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_job_analyses_job ON job_analyses(job_id);

CREATE TABLE IF NOT EXISTS tailored_applications (
    id                  TEXT PRIMARY KEY,
    job_id              TEXT NOT NULL,
    tailored_cv_text    TEXT NOT NULL DEFAULT '',
    tailored_cv_structured TEXT NOT NULL DEFAULT '{}',
    cover_letter        TEXT NOT NULL DEFAULT '',
    grounding_audit     TEXT NOT NULL DEFAULT '[]',
    approval_status     TEXT NOT NULL DEFAULT 'pending',
    approved_at         TEXT,
    content_fingerprint TEXT,
    provider            TEXT NOT NULL DEFAULT 'local',
    model               TEXT NOT NULL DEFAULT '',
    integrity           TEXT NOT NULL DEFAULT '{}',
    created_at          TEXT NOT NULL DEFAULT '',
    updated_at          TEXT NOT NULL DEFAULT '',
    FOREIGN KEY (job_id) REFERENCES job_postings(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_tailored_job ON tailored_applications(job_id);

CREATE TABLE IF NOT EXISTS dispatch_logs (
    id                     TEXT PRIMARY KEY,
    application_id         TEXT NOT NULL,
    channel                TEXT NOT NULL,
    recipient_or_endpoint  TEXT NOT NULL DEFAULT '',
    delivery_status        TEXT NOT NULL DEFAULT 'queued',
    response_payload       TEXT NOT NULL DEFAULT '{}',
    message_id             TEXT NOT NULL DEFAULT '',
    dispatched_at          TEXT NOT NULL DEFAULT '',
    FOREIGN KEY (application_id) REFERENCES tailored_applications(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_dispatch_app ON dispatch_logs(application_id);

-- Panelden yönetilen çalışma zamanı ayarları (proxy havuzu vb.).
CREATE TABLE IF NOT EXISTS app_settings (
    key        TEXT PRIMARY KEY,
    value      TEXT NOT NULL DEFAULT '{}',
    updated_at TEXT NOT NULL DEFAULT ''
);

-- 6) Yapay zekâ destekli CV uygunluğu seçimi.
CREATE TABLE IF NOT EXISTS job_selections (
    id             TEXT PRIMARY KEY,
    job_id         TEXT NOT NULL,
    verdict        TEXT NOT NULL DEFAULT 'review',
    match_score    INTEGER NOT NULL DEFAULT 0,
    rank           INTEGER NOT NULL DEFAULT 0,
    reasons        TEXT NOT NULL DEFAULT '[]',
    matched_skills TEXT NOT NULL DEFAULT '[]',
    gap_skills     TEXT NOT NULL DEFAULT '[]',
    provider       TEXT NOT NULL DEFAULT 'local',
    model          TEXT NOT NULL DEFAULT '',
    created_at     TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_job_selections_job ON job_selections(job_id);

-- Otomatik ilan toplama çalışma geçmişi.
CREATE TABLE IF NOT EXISTS scrape_runs (
    id         TEXT PRIMARY KEY,
    trigger    TEXT NOT NULL DEFAULT 'manual',
    started_at TEXT NOT NULL DEFAULT '',
    finished_at TEXT NOT NULL DEFAULT '',
    mode       TEXT NOT NULL DEFAULT 'seed',
    sources    TEXT NOT NULL DEFAULT '[]',
    query      TEXT NOT NULL DEFAULT '',
    fetched    INTEGER NOT NULL DEFAULT 0,
    inserted   INTEGER NOT NULL DEFAULT 0,
    duplicates INTEGER NOT NULL DEFAULT 0,
    updated    INTEGER NOT NULL DEFAULT 0,
    notes      TEXT NOT NULL DEFAULT '[]',
    analyzed   INTEGER NOT NULL DEFAULT 0,
    selected   INTEGER NOT NULL DEFAULT 0,
    errors     TEXT NOT NULL DEFAULT '[]',
    status     TEXT NOT NULL DEFAULT 'ok'
);
CREATE INDEX IF NOT EXISTS idx_scrape_runs_started ON scrape_runs(started_at);

-- İlana özel CV'lerin PDF kayıtları. İlan silinse de kayıt (ve PDF) kalır.
CREATE TABLE IF NOT EXISTS generated_cvs (
    id                 TEXT PRIMARY KEY,
    user_id            TEXT NOT NULL DEFAULT 'local',
    job_id             TEXT NOT NULL,
    application_id     TEXT NOT NULL DEFAULT '',
    company            TEXT NOT NULL DEFAULT '',
    job_title          TEXT NOT NULL DEFAULT '',
    language           TEXT NOT NULL DEFAULT 'tr',
    status             TEXT NOT NULL DEFAULT 'generated',
    pdf_path           TEXT NOT NULL DEFAULT '',
    error              TEXT NOT NULL DEFAULT '',
    source_fingerprint TEXT NOT NULL DEFAULT '',
    base_cv_updated_at TEXT NOT NULL DEFAULT '',
    base_cv_fingerprint TEXT NOT NULL DEFAULT '',
    created_at         TEXT NOT NULL DEFAULT '',
    updated_at         TEXT NOT NULL DEFAULT ''
);
-- Aynı ilan + dil için tek kayıt: yeniden üretim kaydı günceller, çoğaltmaz.
CREATE UNIQUE INDEX IF NOT EXISTS idx_generated_cvs_job_lang ON generated_cvs(user_id, job_id, language);

-- Kullanıcı hesapları. Parolalar yalnızca scrypt özeti olarak saklanır.
CREATE TABLE IF NOT EXISTS users (
    id             TEXT PRIMARY KEY,
    email          TEXT NOT NULL UNIQUE COLLATE NOCASE,
    display_name   TEXT NOT NULL DEFAULT '',
    password_hash  TEXT NOT NULL,
    role           TEXT NOT NULL DEFAULT 'user',
    is_active      INTEGER NOT NULL DEFAULT 1,
    created_at     TEXT NOT NULL DEFAULT '',
    last_login_at  TEXT NOT NULL DEFAULT ''
);

-- Oturumlar. Tarayıcıdaki çerez değerinin kendisi değil, SHA-256 özeti saklanır.
CREATE TABLE IF NOT EXISTS sessions (
    id          TEXT PRIMARY KEY,
    user_id     TEXT NOT NULL,
    created_at  TEXT NOT NULL DEFAULT '',
    expires_at  TEXT NOT NULL DEFAULT '',
    user_agent  TEXT NOT NULL DEFAULT '',
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);

-- İlanlar ortaktır; her kullanıcının ilan üzerindeki ilerlemesi (analiz edildi,
-- başvuruldu...) ayrı tutulur.
CREATE TABLE IF NOT EXISTS job_user_status (
    user_id    TEXT NOT NULL,
    job_id     TEXT NOT NULL,
    status     TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (user_id, job_id),
    FOREIGN KEY (job_id) REFERENCES job_postings(id) ON DELETE CASCADE
);

-- Geliştiricilere (admin) giden sistem bildirimleri: hatalar, güvenlik olayları vb.
-- Aynı bildirim kısa sürede tekrarlanırsa yeni satır yerine sayaç artar.
CREATE TABLE IF NOT EXISTS notifications (
    id          TEXT PRIMARY KEY,
    level       TEXT NOT NULL DEFAULT 'info',
    category    TEXT NOT NULL DEFAULT 'system',
    title       TEXT NOT NULL DEFAULT '',
    message     TEXT NOT NULL DEFAULT '',
    count       INTEGER NOT NULL DEFAULT 1,
    created_at  TEXT NOT NULL DEFAULT '',
    last_at     TEXT NOT NULL DEFAULT '',
    read_at     TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_notifications_last ON notifications(last_at);

-- IMAP gelen kutusundan eşleşen iletiler (kişiye özel). Yalnızca başvuru yanıtları ve
-- ilan bildirimi e-postaları saklanır; diğer kişisel e-postalar kaydedilmez.
CREATE TABLE IF NOT EXISTS inbox_messages (
    id              TEXT PRIMARY KEY,
    user_id         TEXT NOT NULL DEFAULT '',
    message_id      TEXT NOT NULL DEFAULT '',
    kind            TEXT NOT NULL DEFAULT 'reply',
    category        TEXT NOT NULL DEFAULT 'other',
    from_name       TEXT NOT NULL DEFAULT '',
    from_addr       TEXT NOT NULL DEFAULT '',
    subject         TEXT NOT NULL DEFAULT '',
    snippet         TEXT NOT NULL DEFAULT '',
    received_at     TEXT NOT NULL DEFAULT '',
    application_id  TEXT NOT NULL DEFAULT '',
    job_id          TEXT NOT NULL DEFAULT '',
    jobs_added      INTEGER NOT NULL DEFAULT 0,
    created_at      TEXT NOT NULL DEFAULT ''
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_inbox_user_msg ON inbox_messages(user_id, message_id);

-- Kullanıcının ilanları tek tek incelerken verdiği karar: picked (seçtim) / passed (geçtim).
CREATE TABLE IF NOT EXISTS job_picks (
    user_id     TEXT NOT NULL,
    job_id      TEXT NOT NULL,
    decision    TEXT NOT NULL,
    updated_at  TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (user_id, job_id),
    FOREIGN KEY (job_id) REFERENCES job_postings(id) ON DELETE CASCADE
);

-- Google / LinkedIn ile giriş: sağlayıcıdaki kimlik (sub) bir hesaba bağlanır.
-- Sağlayıcının erişim anahtarı saklanmaz; yalnızca kimlik eşleşmesi tutulur.
CREATE TABLE IF NOT EXISTS user_identities (
    provider    TEXT NOT NULL,
    subject     TEXT NOT NULL,
    user_id     TEXT NOT NULL,
    email       TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (provider, subject)
);
CREATE INDEX IF NOT EXISTS idx_identities_user ON user_identities(user_id);
"""

#: Kullanıcıya özel tablolar ("" = henüz bir hesaba bağlanmamış eski veri).
USER_SCOPED_TABLES = ("base_cv", "job_analyses", "job_selections", "tailored_applications", "dispatch_logs")

#: Kullanıcıya özel ayar anahtarları (``anahtar@kullanıcı`` olarak saklanır).
USER_SCOPED_SETTINGS = frozenset(
    {"email_digest", "email_digest_state", "imap", "imap_state", "kpss_profile", "smtp_sender"}
)

#: KPSS sayfasının topladığı ilanların `query` değeri. Bu ilanlar günlük düzende
#: "incelenmeyi bekleyen" sayılmaz: KPSS sayfasını açmak otomatik çekimi durdurmaz.
KPSS_JOB_QUERY = "kpss"

#: Eski veritabanlarına sonradan eklenen sütunlar: (tablo, sütun, tanım).
#: `CREATE TABLE IF NOT EXISTS` var olan tabloya sütun eklemez; bu liste eksikleri tamamlar.
_MIGRATIONS = (
    ("job_postings", "last_seen_at", "TEXT NOT NULL DEFAULT ''"),
    ("job_postings", "updated_at", "TEXT NOT NULL DEFAULT ''"),
    ("job_postings", "expires_at", "TEXT NOT NULL DEFAULT ''"),
    ("job_postings", "title_tr", "TEXT NOT NULL DEFAULT ''"),
    ("job_postings", "description_tr", "TEXT NOT NULL DEFAULT ''"),
    ("scrape_runs", "updated", "INTEGER NOT NULL DEFAULT 0"),
    ("scrape_runs", "notes", "TEXT NOT NULL DEFAULT '[]'"),
    ("job_analyses", "job_hash", "TEXT NOT NULL DEFAULT ''"),
    ("base_cv", "activities", "TEXT NOT NULL DEFAULT '[]'"),
    ("generated_cvs", "base_cv_fingerprint", "TEXT NOT NULL DEFAULT ''"),
    ("base_cv", "user_id", "TEXT NOT NULL DEFAULT ''"),
    ("job_analyses", "user_id", "TEXT NOT NULL DEFAULT ''"),
    ("job_selections", "user_id", "TEXT NOT NULL DEFAULT ''"),
    ("tailored_applications", "user_id", "TEXT NOT NULL DEFAULT ''"),
    ("dispatch_logs", "user_id", "TEXT NOT NULL DEFAULT ''"),
    ("sessions", "admin_until", "TEXT NOT NULL DEFAULT ''"),
    # Uygulama sahibi: yönetici başvurularını yalnızca o onaylar.
    ("users", "is_owner", "INTEGER NOT NULL DEFAULT 0"),
    # Yönetici başvurusu: '' (yok) | 'pending' (onay bekliyor) | 'rejected' (reddedildi).
    ("users", "admin_request", "TEXT NOT NULL DEFAULT ''"),
    ("users", "admin_request_at", "TEXT NOT NULL DEFAULT ''"),
    ("users", "admin_request_note", "TEXT NOT NULL DEFAULT ''"),
)

#: Sık kullanılan sorgular için indeksler. Sütunlar `_MIGRATIONS` ile eklendikten sonra
#: kurulur; eski veritabanlarında da veri kaybı olmadan tamamlanır.
_INDEXES = (
    "CREATE INDEX IF NOT EXISTS idx_job_postings_created ON job_postings(is_demo, created_at)",
    "CREATE INDEX IF NOT EXISTS idx_job_postings_query ON job_postings(query)",
    "CREATE INDEX IF NOT EXISTS idx_sessions_expires ON sessions(expires_at)",
    "CREATE INDEX IF NOT EXISTS idx_notifications_unread ON notifications(read_at, level)",
    "CREATE INDEX IF NOT EXISTS idx_notifications_dedupe ON notifications(title, category, read_at)",
    "CREATE INDEX IF NOT EXISTS idx_users_role ON users(role)",
    "CREATE INDEX IF NOT EXISTS idx_users_admin_request ON users(admin_request, admin_request_at)",
    "CREATE INDEX IF NOT EXISTS idx_job_picks_job ON job_picks(job_id, decision)",
    "CREATE INDEX IF NOT EXISTS idx_job_user_status_job ON job_user_status(job_id)",
    "CREATE INDEX IF NOT EXISTS idx_generated_cvs_job ON generated_cvs(job_id)",
)

#: Yabancı anahtarı olmayan tablolarda yetim kayıt bırakmayan tetikleyiciler (veri bütünlüğü).
#: Uygulama bu kayıtları zaten siler; tetikleyiciler doğrudan SQL silmelerinde de tutarlılığı korur.
_TRIGGERS = (
    """CREATE TRIGGER IF NOT EXISTS trg_users_delete_children AFTER DELETE ON users
    BEGIN
        DELETE FROM user_identities WHERE user_id = OLD.id;
        DELETE FROM job_picks WHERE user_id = OLD.id;
        DELETE FROM job_user_status WHERE user_id = OLD.id;
        DELETE FROM inbox_messages WHERE user_id = OLD.id;
    END""",
    """CREATE TRIGGER IF NOT EXISTS trg_job_postings_delete_selections AFTER DELETE ON job_postings
    BEGIN
        DELETE FROM job_selections WHERE job_id = OLD.id;
    END""",
)

_JSON_FIELDS = {
    "notes",
    "contact_info",
    "education",
    "experience",
    "projects",
    "skills",
    "certifications",
    "languages",
    "activities",
    "matched_skills",
    "gap_skills",
    "evidence",
    "unverified_claims",
    "integrity_notes",
    "tailored_cv_structured",
    "grounding_audit",
    "integrity",
    "response_payload",
    "reasons",
    "sources",
    "errors",
}

_BOOL_FIELDS = {"is_reference", "is_demo"}


class Storage:
    """SQLite bağlantı yöneticisi ve varlık CRUD işlemleri."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        if str(self.db_path) != ":memory:":
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.execute("PRAGMA journal_mode = WAL")
        # Eşzamanlı istekte "database is locked" yerine kısa süre bekle; WAL ile NORMAL güvenli ve hızlı.
        self._conn.execute("PRAGMA busy_timeout = 5000")
        self._conn.execute("PRAGMA synchronous = NORMAL")
        self.init_schema()

    # ------------------------------------------------------------------ #
    # Bağlantı / şema
    # ------------------------------------------------------------------ #
    def init_schema(self) -> None:
        with self._lock:
            self._conn.executescript(SCHEMA)
            self._migrate()
            self._conn.commit()

    def _migrate(self) -> None:
        """Eski şemalı veritabanlarına eksik sütunları ekler (veri kaybı olmaz)."""
        for table, column, definition in _MIGRATIONS:
            existing = {row[1] for row in self._conn.execute(f"PRAGMA table_info({table})").fetchall()}
            if column not in existing:
                self._conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
        for table in USER_SCOPED_TABLES:
            self._conn.execute(f"CREATE INDEX IF NOT EXISTS idx_{table}_user ON {table}(user_id)")
        for statement in _INDEXES + _TRIGGERS:
            try:
                self._conn.execute(statement)
            except sqlite3.OperationalError:
                # Çok eski bir şemada sütun/tablo yoksa bu indeks atlanır; uygulama yine çalışır.
                continue
        # Sahip özelliği sonradan eklendi: sahibi olmayan veritabanında en eski
        # geliştirici hesabı sahip olur.
        if not self._conn.execute("SELECT 1 FROM users WHERE is_owner = 1 LIMIT 1").fetchone():
            self._conn.execute(
                "UPDATE users SET is_owner = 1 WHERE id = ("
                "SELECT id FROM users WHERE role = 'admin' ORDER BY created_at ASC, rowid ASC LIMIT 1)"
            )
        # Mevcut ilanlar için görülme tarihini oluşturma tarihiyle doldur.
        self._conn.execute(
            "UPDATE job_postings SET last_seen_at = created_at WHERE last_seen_at = '' AND created_at != ''"
        )

    @contextmanager
    def _cursor(self) -> Iterator[sqlite3.Cursor]:
        with self._lock:
            cursor = self._conn.cursor()
            try:
                yield cursor
                self._conn.commit()
            except Exception:
                self._conn.rollback()
                raise
            finally:
                cursor.close()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # ------------------------------------------------------------------ #
    # Yönetim / bakım
    # ------------------------------------------------------------------ #
    #: Yönetim panelinde satır sayısı gösterilen tablolar (sabit liste: SQL'e
    #: kullanıcı girdisi karışmaz).
    ADMIN_TABLES: Sequence[str] = (
        "job_postings",
        "job_analyses",
        "job_selections",
        "tailored_applications",
        "generated_cvs",
        "dispatch_logs",
        "scrape_runs",
        "base_cv",
        "users",
        "sessions",
        "app_settings",
    )

    def table_counts(self) -> Dict[str, int]:
        """Yönetim paneli için tablo başına satır sayısı."""
        with self._lock:
            return {
                table: int(self._conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
                for table in self.ADMIN_TABLES
            }

    def demo_job_count(self) -> int:
        with self._lock:
            return int(self._conn.execute("SELECT COUNT(*) FROM job_postings WHERE is_demo = 1").fetchone()[0])

    def backup_to(self, target: Path) -> Path:
        """Veritabanının tutarlı bir kopyasını ``target`` dosyasına yazar.

        SQLite'ın çevrimiçi yedekleme API'si kullanılır: uygulama çalışırken de
        tutarlı bir anlık görüntü alınır, ana dosyaya dokunulmaz.
        """
        target = Path(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        with self._lock:
            dest = sqlite3.connect(str(target))
            try:
                self._conn.backup(dest)
            finally:
                dest.close()
        return target

    def vacuum(self) -> None:
        """Silinen kayıtlardan kalan boş alanı geri kazanır (veri değişmez)."""
        with self._lock:
            self._conn.commit()
            self._conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            self._conn.execute("VACUUM")

    # ------------------------------------------------------------------ #
    # Satır <-> model dönüşümleri
    # ------------------------------------------------------------------ #
    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> Dict[str, Any]:
        data: Dict[str, Any] = {}
        for key in row.keys():
            value = row[key]
            if key in _JSON_FIELDS:
                try:
                    data[key] = json.loads(value) if value else ({} if key in {"contact_info", "tailored_cv_structured", "integrity", "response_payload"} else [])
                except (TypeError, ValueError):
                    data[key] = {}
            elif key in _BOOL_FIELDS:
                data[key] = bool(value)
            else:
                data[key] = value
        return data

    @staticmethod
    def _model_to_row(model: Dict[str, Any]) -> Dict[str, Any]:
        row: Dict[str, Any] = {}
        for key, value in model.items():
            if key in _JSON_FIELDS:
                row[key] = json.dumps(value, ensure_ascii=False)
            elif key in _BOOL_FIELDS:
                row[key] = 1 if value else 0
            elif key is None:
                row[key] = None
            else:
                row[key] = value
        return row

    def _table_columns(self, table: str) -> List[str]:
        """Tablonun gerçek sütun listesi (hesaplanan alanları elemek için)."""
        with self._cursor() as cursor:
            rows = cursor.execute(f"PRAGMA table_info({table})").fetchall()
        return [row["name"] for row in rows]

    def _insert(self, table: str, model: Dict[str, Any]) -> None:
        allowed = set(self._table_columns(table))
        row = {key: value for key, value in self._model_to_row(model).items() if key in allowed}
        columns = ", ".join(row.keys())
        placeholders = ", ".join(f":{key}" for key in row)
        with self._cursor() as cursor:
            cursor.execute(f"INSERT INTO {table} ({columns}) VALUES ({placeholders})", row)

    def _update(self, table: str, model: Dict[str, Any], key: str = "id") -> None:
        allowed = set(self._table_columns(table))
        row = {key_: value for key_, value in self._model_to_row(model).items() if key_ in allowed}
        row.pop(key, None)
        if not row:
            return
        assignments = ", ".join(f"{col} = :{col}" for col in row)
        with self._cursor() as cursor:
            cursor.execute(f"UPDATE {table} SET {assignments} WHERE {key} = :__key", {**row, "__key": model[key]})

    def _select(self, table: str, where: str = "", params: Sequence[Any] = (), order: str = "") -> List[Dict[str, Any]]:
        sql = f"SELECT * FROM {table}"
        if where:
            sql += f" WHERE {where}"
        if order:
            sql += f" ORDER BY {order}"
        with self._cursor() as cursor:
            rows = cursor.execute(sql, tuple(params)).fetchall()
        return [self._row_to_dict(row) for row in rows]

    # ------------------------------------------------------------------ #
    # base_cv
    # ------------------------------------------------------------------ #
    def _base_cv_row(self, user_id: str) -> Optional[Dict[str, Any]]:
        rows = self._select("base_cv", "user_id = ?", (user_id,), order="rowid ASC")
        return rows[0] if rows else None

    def get_base_cv(self, cv_id: str = "base") -> Optional[BaseCV]:
        """Etkin kullanıcının Referans Ana CV'si.

        Her kullanıcının tek bir Ana CV'si vardır; dışarıya her zaman ``id="base"``
        olarak döner (veritabanındaki satır kimliği kullanıcıya göre farklı olabilir).
        """
        row = self._base_cv_row(current_user_id())
        if row is None:
            return None
        row["id"] = cv_id
        return BaseCV(**row)

    def save_base_cv(self, cv: BaseCV) -> BaseCV:
        uid = current_user_id()
        payload = cv.model_dump()
        payload["updated_at"] = utc_now()
        existing = self._base_cv_row(uid)
        if existing is not None:
            payload["id"] = existing["id"]
            self._update("base_cv", payload)
        else:
            with self._cursor() as cursor:
                taken = cursor.execute("SELECT 1 FROM base_cv WHERE id = 'base'").fetchone() is not None
            payload["id"] = f"base_{uid}" if (taken or uid) else "base"
            payload["user_id"] = uid
            self._insert("base_cv", payload)
        return self.get_base_cv(cv.id or "base") or cv

    # ------------------------------------------------------------------ #
    # job_postings
    # ------------------------------------------------------------------ #
    def insert_job(self, job: JobPosting) -> JobPosting:
        if not job.last_seen_at:
            job.last_seen_at = job.created_at or utc_now()
        self._insert("job_postings", job.model_dump())
        return job

    def update_job(self, job: JobPosting) -> JobPosting:
        """İlan bilgisini günceller; durum (status) etkin kullanıcıya özel yazılır."""
        payload = job.model_dump()
        status = payload.pop("status", None)
        self._update("job_postings", payload)
        if status:
            self.set_job_status(job.id, status)
        return self.get_job(job.id) or job

    #: İlanın etkin kullanıcıya göre durumu (kişisel kayıt yoksa ilanın genel durumu).
    _JOB_SELECT = (
        "SELECT j.*, COALESCE(us.status, j.status) AS effective_status FROM job_postings j "
        "LEFT JOIN job_user_status us ON us.job_id = j.id AND us.user_id = ?"
    )

    def _job_rows(self, sql: str, params: Sequence[Any]) -> List[JobPosting]:
        with self._cursor() as cursor:
            rows = cursor.execute(sql, tuple(params)).fetchall()
        jobs: List[JobPosting] = []
        for row in rows:
            data = self._row_to_dict(row)
            data["status"] = data.pop("effective_status", data.get("status"))
            jobs.append(JobPosting(**data))
        return jobs

    def get_job(self, job_id: str) -> Optional[JobPosting]:
        jobs = self._job_rows(f"{self._JOB_SELECT} WHERE j.id = ?", (current_user_id(), job_id))
        return jobs[0] if jobs else None

    def list_jobs(
        self,
        *,
        sources: Optional[Iterable[str]] = None,
        statuses: Optional[Iterable[str]] = None,
        min_score: Optional[int] = None,
        query: str = "",
        limit: int = 200,
        offset: int = 0,
    ) -> List[JobPosting]:
        uid = current_user_id()
        clauses: List[str] = []
        params: List[Any] = [uid]
        if sources:
            source_list = list(sources)
            if source_list:
                clauses.append("j.source IN (" + ",".join("?" for _ in source_list) + ")")
                params.extend(source_list)
        if statuses:
            status_list = list(statuses)
            if status_list:
                clauses.append("COALESCE(us.status, j.status) IN (" + ",".join("?" for _ in status_list) + ")")
                params.extend(status_list)
        if query:
            clauses.append("(lower(j.title) LIKE ? OR lower(j.company) LIKE ? OR lower(j.description) LIKE ?)")
            like = f"%{query.lower()}%"
            params.extend([like, like, like])

        if min_score is not None:
            sql = (
                "SELECT j.*, COALESCE(us.status, j.status) AS effective_status FROM job_postings j "
                "LEFT JOIN job_user_status us ON us.job_id = j.id AND us.user_id = ? "
                "LEFT JOIN job_analyses a ON a.id = ("
                "SELECT id FROM job_analyses WHERE job_id = j.id AND user_id = ? "
                "ORDER BY created_at DESC LIMIT 1)"
            )
            clauses.append("a.match_score >= ?")
            sql += " WHERE " + " AND ".join(clauses)
            sql += " ORDER BY COALESCE(a.match_score, 0) DESC, j.created_at DESC LIMIT ? OFFSET ?"
            return self._job_rows(sql, [uid, uid, *params[1:], min_score, limit, offset])

        sql = self._JOB_SELECT
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY j.created_at DESC, j.rowid DESC LIMIT ? OFFSET ?"
        return self._job_rows(sql, [*params, limit, offset])

    def source_job_stats(self) -> Dict[str, Dict[str, Any]]:
        """Gerçek (demo olmayan) ilanlar için kaynak başına adet ve son görülme zamanı."""
        with self._cursor() as cursor:
            rows = cursor.execute(
                "SELECT source, COUNT(*) AS c, MAX(last_seen_at) AS seen FROM job_postings "
                "WHERE is_demo = 0 GROUP BY source"
            ).fetchall()
        return {row["source"]: {"count": int(row["c"]), "last_seen_at": row["seen"] or ""} for row in rows}

    def count_jobs(self, statuses: Optional[Iterable[str]] = None) -> int:
        if statuses:
            status_list = list(statuses)
            placeholders = ",".join("?" for _ in status_list)
            with self._cursor() as cursor:
                row = cursor.execute(
                    "SELECT COUNT(*) AS c FROM job_postings j "
                    "LEFT JOIN job_user_status us ON us.job_id = j.id AND us.user_id = ? "
                    f"WHERE COALESCE(us.status, j.status) IN ({placeholders})",
                    (current_user_id(), *status_list),
                ).fetchone()
        else:
            with self._cursor() as cursor:
                row = cursor.execute("SELECT COUNT(*) AS c FROM job_postings").fetchone()
        return int(row["c"]) if row else 0

    def job_exists_by_hash(self, content_hash: str) -> bool:
        if not content_hash:
            return False
        with self._cursor() as cursor:
            row = cursor.execute(
                "SELECT 1 FROM job_postings WHERE content_hash = ? LIMIT 1", (content_hash,)
            ).fetchone()
        return row is not None

    def job_known(self, source: str, external_id: str = "", content_hash: str = "") -> bool:
        """İlan daha önce kaydedildi mi? (kaynak+dış kimlik veya içerik özeti ile)."""
        with self._cursor() as cursor:
            if external_id:
                row = cursor.execute(
                    "SELECT 1 FROM job_postings WHERE source = ? AND external_id = ? LIMIT 1",
                    (source, external_id),
                ).fetchone()
                if row is not None:
                    return True
            if content_hash:
                row = cursor.execute(
                    "SELECT 1 FROM job_postings WHERE content_hash = ? LIMIT 1", (content_hash,)
                ).fetchone()
                if row is not None:
                    return True
        return False

    def find_job_by_external(self, source: str, external_id: str) -> Optional[JobPosting]:
        jobs = self._job_rows(
            f"{self._JOB_SELECT} WHERE j.source = ? AND j.external_id = ?", (current_user_id(), source, external_id)
        )
        return jobs[0] if jobs else None

    def set_job_status(self, job_id: str, status: str) -> None:
        """Etkin kullanıcının ilan üzerindeki durumunu yazar (ilanın kendisi ortaktır)."""
        with self._cursor() as cursor:
            if cursor.execute("SELECT 1 FROM job_postings WHERE id = ?", (job_id,)).fetchone() is None:
                return
            cursor.execute(
                "INSERT INTO job_user_status (user_id, job_id, status, updated_at) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(user_id, job_id) DO UPDATE SET status = excluded.status, updated_at = excluded.updated_at",
                (current_user_id(), job_id, status, utc_now()),
            )

    def set_job_status_if(self, job_id: str, status: str, allowed_from: Iterable[str]) -> bool:
        """Durumu yalnızca mevcut durum `allowed_from` içindeyse değiştirir.

        Otomatik seçim, kullanıcının zaten ilerlettiği (tailored/approved/submitted)
        bir ilanı yanlışlıkla `skipped` yapmasın diye kullanılır.
        """
        states = list(allowed_from)
        if not states:
            return False
        with self._lock:
            job = self.get_job(job_id)
            if job is None or job.status not in states:
                return False
            self.set_job_status(job_id, status)
            return True

    def refresh_job_from_source(
        self, source: str, external_id: str, fields: Dict[str, str], *, update_description: bool
    ) -> Optional[tuple[JobPosting, bool]]:
        """Kayıtlı ilanı kaynaktaki güncel bilgiyle yerinde günceller.

        Dönüş: `(ilan, değişti_mi)`; ilan kayıtlı değilse `None`. Her çağrıda
        `last_seen_at` yenilenir; yalnızca içerik gerçekten değiştiyse `updated_at`
        da yenilenir. Boş değerler mevcut bilgiyi silmez.
        """
        if not external_id:
            return None
        rows = self._select("job_postings", "source = ? AND external_id = ?", (source, external_id))
        if not rows:
            return None
        job = JobPosting(**rows[0])
        now = utc_now()
        changes: Dict[str, str] = {}
        # apply_url kayıt sırasında normalize edildiği (deep_links) için kaynaktaki ham
        # adresle karşılaştırılırsa her çekimde "değişti" görünür; yalnızca boşsa doldurulur.
        editable = ["title", "company", "location", "employment_type"]
        if not job.apply_url:
            editable.append("apply_url")
        if update_description:
            editable.append("description")
        for name in editable:
            value = (fields.get(name) or "").strip()
            if value and value != getattr(job, name):
                # Detayla zenginleştirilmiş açıklama (liste metni + ilan ayrıntısı), aynı liste
                # metniyle yeniden çekildiğinde kısa haline dönmez.
                if name == "description" and getattr(job, name).startswith(value + "\n"):
                    continue
                changes[name] = value
        expires = (fields.get("expires_at") or "").strip()
        if expires and expires != job.expires_at:
            changes["expires_at"] = expires
        if "description" in changes or "title" in changes:
            changes["title_tr"] = ""
            changes["description_tr"] = ""
        if changes and fields.get("content_hash"):
            changes["content_hash"] = fields["content_hash"]
        job_changed = bool(changes)
        assignments = dict(changes)
        assignments["last_seen_at"] = now
        if job_changed:
            assignments["updated_at"] = now
        columns = ", ".join(f"{name} = ?" for name in assignments)
        with self._cursor() as cursor:
            cursor.execute(
                f"UPDATE job_postings SET {columns} WHERE id = ?", (*assignments.values(), job.id)
            )
        refreshed = self.get_job(job.id) or job
        return refreshed, job_changed

    def touch_jobs_seen(self, job_ids: Iterable[str]) -> None:
        ids = list(job_ids)
        if not ids:
            return
        now = utc_now()
        with self._cursor() as cursor:
            cursor.executemany(
                "UPDATE job_postings SET last_seen_at = ? WHERE id = ?", [(now, job_id) for job_id in ids]
            )

    def delete_demo_jobs(self, keep_with_applications: bool = False) -> int:
        """Demo ilanları ve bağlı analiz/seçim kayıtlarını siler.

        `keep_with_applications=True` ise kullanıcının üzerinde başvuru hazırladığı
        demo ilanlara dokunulmaz (otomatik temizlik için güvenli mod).
        """
        with self._cursor() as cursor:
            rows = cursor.execute("SELECT id FROM job_postings WHERE is_demo = 1").fetchall()
            ids = [row[0] for row in rows]
            if keep_with_applications and ids:
                marks = ",".join("?" for _ in ids)
                busy = {
                    row[0]
                    for row in cursor.execute(
                        f"SELECT DISTINCT job_id FROM tailored_applications WHERE job_id IN ({marks})", ids
                    ).fetchall()
                }
                ids = [job_id for job_id in ids if job_id not in busy]
            for job_id in ids:
                cursor.execute("DELETE FROM job_selections WHERE job_id = ?", (job_id,))
                cursor.execute("DELETE FROM job_postings WHERE id = ?", (job_id,))  # analizler CASCADE
        return len(ids)

    #: Silinmeyecek ilanlar: herhangi bir kullanıcının seçtiği, başvuru/CV hazırlanmış olanlar.
    _KEPT_JOB_SQL = (
        "j.id IN (SELECT job_id FROM job_picks WHERE decision = 'picked') "
        "OR j.id IN (SELECT job_id FROM tailored_applications) "
        "OR j.id IN (SELECT job_id FROM generated_cvs)"
    )

    #: "Geç" denen ilanlar bu kadar gün saklanır: silinirse kaynakta hâlâ yayında olan
    #: ilan ertesi çekimde "yeni" diye geri gelirdi.
    PASSED_KEEP_DAYS = 30

    def purge_unkept_jobs(self, created_before: str) -> int:
        """Günlük yenileme: `created_before` öncesinde eklenmiş, kimsenin seçmediği ve
        üzerinde başvuru/CV olmayan incelenmemiş ilanları siler. Geçilen ilanlar
        `PASSED_KEEP_DAYS` gün tutulur (geri gelmesinler diye). Demo ilanlara dokunmaz."""
        passed_cutoff = (
            datetime.fromisoformat(created_before) - timedelta(days=self.PASSED_KEEP_DAYS)
        ).isoformat()
        with self._cursor() as cursor:
            rows = cursor.execute(
                f"SELECT j.id FROM job_postings j WHERE j.is_demo = 0 AND j.created_at < ? "
                f"AND NOT ({self._KEPT_JOB_SQL}) "
                "AND NOT (j.created_at >= ? AND j.id IN (SELECT job_id FROM job_picks WHERE decision = 'passed'))",
                (created_before, passed_cutoff),
            ).fetchall()
            ids = [row[0] for row in rows]
            for job_id in ids:
                cursor.execute("DELETE FROM job_selections WHERE job_id = ?", (job_id,))
                cursor.execute("DELETE FROM job_postings WHERE id = ?", (job_id,))  # bağlı kayıtlar CASCADE
        return len(ids)

    def count_jobs_since(self, created_since: str) -> int:
        with self._cursor() as cursor:
            row = cursor.execute(
                "SELECT COUNT(*) FROM job_postings WHERE is_demo = 0 AND created_at >= ?", (created_since,)
            ).fetchone()
        return int(row[0] if row else 0)

    def undecided_jobs_since(self, created_since: str) -> int:
        """`created_since` sonrası eklenen ve henüz hiçbir kullanıcının seç/geç demediği ilan sayısı."""
        with self._cursor() as cursor:
            row = cursor.execute(
                "SELECT COUNT(*) FROM job_postings j WHERE j.is_demo = 0 AND j.created_at >= ? AND j.query != ? "
                "AND j.id NOT IN (SELECT job_id FROM job_picks WHERE decision IN ('picked', 'passed'))",
                (created_since, KPSS_JOB_QUERY),
            ).fetchone()
        return int(row[0] if row else 0)

    def save_job_translation(self, job_id: str, title_tr: str, description_tr: str) -> None:
        with self._cursor() as cursor:
            cursor.execute(
                "UPDATE job_postings SET title_tr = ?, description_tr = ? WHERE id = ?",
                (title_tr, description_tr, job_id),
            )

    def delete_job(self, job_id: str) -> None:
        with self._cursor() as cursor:
            cursor.execute("DELETE FROM job_postings WHERE id = ?", (job_id,))

    # ------------------------------------------------------------------ #
    # job_analyses
    # ------------------------------------------------------------------ #
    def insert_analysis(self, analysis: JobAnalysis) -> JobAnalysis:
        if not analysis.job_hash:
            job = self.get_job(analysis.job_id)
            if job is not None:
                analysis.job_hash = job_fingerprint(job.title, job.company, job.location, job.description)
        self._insert("job_analyses", {**analysis.model_dump(), "user_id": current_user_id()})
        return analysis

    def latest_analysis(self, job_id: str) -> Optional[JobAnalysis]:
        rows = self._select(
            "job_analyses", "job_id = ? AND user_id = ?", (job_id, current_user_id()), order="created_at DESC, rowid DESC"
        )
        return JobAnalysis(**rows[0]) if rows else None

    def list_analyses(self, job_ids: Optional[Iterable[str]] = None) -> List[JobAnalysis]:
        if job_ids:
            ids = list(job_ids)
            placeholders = ",".join("?" for _ in ids)
            rows = self._select(
                "job_analyses", f"user_id = ? AND job_id IN ({placeholders})", [current_user_id(), *ids], order="created_at DESC"
            )
        else:
            rows = self._select("job_analyses", "user_id = ?", (current_user_id(),), order="created_at DESC")
        return [JobAnalysis(**row) for row in rows]

    def latest_analyses_map(self) -> Dict[str, JobAnalysis]:
        rows = self._select("job_analyses", "user_id = ?", (current_user_id(),), order="created_at DESC, rowid DESC")
        result: Dict[str, JobAnalysis] = {}
        for row in rows:
            analysis = JobAnalysis(**row)
            result.setdefault(analysis.job_id, analysis)
        return result

    # ------------------------------------------------------------------ #
    # tailored_applications
    # ------------------------------------------------------------------ #
    def insert_application(self, application: TailoredApplication) -> TailoredApplication:
        self._insert("tailored_applications", {**application.model_dump(), "user_id": current_user_id()})
        return application

    def update_application(self, application: TailoredApplication) -> TailoredApplication:
        payload = application.model_dump()
        payload["updated_at"] = utc_now()
        self._update("tailored_applications", payload)
        return application

    def get_application(self, application_id: str) -> Optional[TailoredApplication]:
        rows = self._select("tailored_applications", "id = ? AND user_id = ?", (application_id, current_user_id()))
        return TailoredApplication(**rows[0]) if rows else None

    def application_for_job(self, job_id: str) -> Optional[TailoredApplication]:
        rows = self._select(
            "tailored_applications",
            "job_id = ? AND user_id = ?",
            (job_id, current_user_id()),
            order="created_at DESC, rowid DESC",
        )
        return TailoredApplication(**rows[0]) if rows else None

    def list_applications(self, approval_status: Optional[str] = None) -> List[TailoredApplication]:
        if approval_status:
            rows = self._select(
                "tailored_applications",
                "approval_status = ? AND user_id = ?",
                (approval_status, current_user_id()),
                order="updated_at DESC, rowid DESC",
            )
        else:
            rows = self._select(
                "tailored_applications", "user_id = ?", (current_user_id(),), order="updated_at DESC, rowid DESC"
            )
        return [TailoredApplication(**row) for row in rows]

    # ------------------------------------------------------------------- #
    # generated_cvs
    # ------------------------------------------------------------------- #
    def upsert_generated_cv(self, record: GeneratedCV) -> GeneratedCV:
        record.user_id = current_user_id()
        if record.status == "failed":
            self.add_notification(
                "error", "pdf", "CV PDF'i üretilemedi", f"{record.company} – {record.job_title}: {record.error}"
            )
        if self._select("generated_cvs", "id = ?", (record.id,)):
            payload = record.model_dump()
            payload["updated_at"] = record.updated_at or utc_now()
            self._update("generated_cvs", payload)
        else:
            self._insert("generated_cvs", record.model_dump())
        return record

    def get_generated_cv(self, record_id: str) -> Optional[GeneratedCV]:
        rows = self._select("generated_cvs", "id = ? AND user_id = ?", (record_id, current_user_id()))
        return GeneratedCV(**rows[0]) if rows else None

    def find_generated_cv(self, job_id: str, language: str, user_id: Optional[str] = None) -> Optional[GeneratedCV]:
        user_id = current_user_id() if user_id is None else user_id
        rows = self._select(
            "generated_cvs", "user_id = ? AND job_id = ? AND language = ?", (user_id, job_id, language)
        )
        return GeneratedCV(**rows[0]) if rows else None

    def list_generated_cvs(self, user_id: Optional[str] = None) -> List[GeneratedCV]:
        user_id = current_user_id() if user_id is None else user_id
        rows = self._select("generated_cvs", "user_id = ?", (user_id,), order="updated_at DESC, rowid DESC")
        return [GeneratedCV(**row) for row in rows]

    def delete_generated_cv(self, record_id: str) -> None:
        with self._cursor() as cursor:
            cursor.execute("DELETE FROM generated_cvs WHERE id = ? AND user_id = ?", (record_id, current_user_id()))

    # ------------------------------------------------------------------- #
    # dispatch_logs
    # ------------------------------------------------------------------- #
    def insert_dispatch_log(self, log: DispatchLog) -> DispatchLog:
        self._insert("dispatch_logs", {**log.model_dump(), "user_id": current_user_id()})
        if log.delivery_status == "failed":
            self._notify_dispatch_failure(log)
        return log

    def update_dispatch_log(self, log: DispatchLog) -> DispatchLog:
        self._update("dispatch_logs", log.model_dump())
        if log.delivery_status == "failed":
            self._notify_dispatch_failure(log)
        return log

    def _notify_dispatch_failure(self, log: DispatchLog) -> None:
        detail = log.response_payload.get("error") or log.response_payload.get("detail") or ""
        self.add_notification(
            "error",
            "dispatch",
            "Başvuru aktarımı başarısız",
            f"Kanal: {log.channel}. Hedef: {log.recipient_or_endpoint or '—'}. {detail}".strip(),
        )

    def list_dispatch_logs(
        self,
        *,
        application_id: Optional[str] = None,
        channel: Optional[str] = None,
        delivery_status: Optional[str] = None,
        limit: int = 200,
    ) -> List[DispatchLog]:
        clauses: List[str] = ["user_id = ?"]
        params: List[Any] = [current_user_id()]
        if application_id:
            clauses.append("application_id = ?")
            params.append(application_id)
        if channel:
            clauses.append("channel = ?")
            params.append(channel)
        if delivery_status:
            clauses.append("delivery_status = ?")
            params.append(delivery_status)
        where = " AND ".join(clauses) if clauses else ""
        rows = self._select("dispatch_logs", where, params, order="dispatched_at DESC, rowid DESC")
        return [DispatchLog(**row) for row in rows[:limit]]

    def get_dispatch_log(self, log_id: str) -> Optional[DispatchLog]:
        rows = self._select("dispatch_logs", "id = ? AND user_id = ?", (log_id, current_user_id()))
        return DispatchLog(**rows[0]) if rows else None

    # ------------------------------------------------------------------ #
    # job_selections
    # ------------------------------------------------------------------ #
    def insert_selection(self, selection: JobSelection) -> JobSelection:
        self._insert("job_selections", {**selection.model_dump(), "user_id": current_user_id()})
        return selection

    def upsert_selection(self, selection: JobSelection) -> JobSelection:
        """Aynı ilan için yeni seçimi yazar (önceki kayıt silinir)."""
        with self._cursor() as cursor:
            cursor.execute(
                "DELETE FROM job_selections WHERE job_id = ? AND user_id = ?", (selection.job_id, current_user_id())
            )
        self._insert("job_selections", {**selection.model_dump(), "user_id": current_user_id()})
        return selection

    def latest_selection(self, job_id: str) -> Optional[JobSelection]:
        rows = self._select(
            "job_selections", "job_id = ? AND user_id = ?", (job_id, current_user_id()), order="created_at DESC, rowid DESC"
        )
        return JobSelection(**rows[0]) if rows else None

    def list_selections(
        self,
        *,
        verdicts: Optional[Iterable[str]] = None,
        job_ids: Optional[Iterable[str]] = None,
        limit: int = 200,
    ) -> List[JobSelection]:
        clauses: List[str] = ["user_id = ?"]
        params: List[Any] = [current_user_id()]
        if verdicts:
            verdict_list = list(verdicts)
            clauses.append("verdict IN (" + ",".join("?" for _ in verdict_list) + ")")
            params.extend(verdict_list)
        if job_ids:
            id_list = list(job_ids)
            clauses.append("job_id IN (" + ",".join("?" for _ in id_list) + ")")
            params.extend(id_list)
        where = " AND ".join(clauses) if clauses else ""
        rows = self._select(
            "job_selections", where, params, order="rank ASC, match_score DESC, created_at DESC"
        )
        return [JobSelection(**row) for row in rows[:limit]]

    def selected_job_ids(self) -> List[str]:
        rows = self._select("job_selections", "user_id = ? AND verdict IN ('selected','review')", (current_user_id(),))
        return [row["job_id"] for row in rows]

    def selection_views(self, selections: List[JobSelection]) -> List[JobSelection]:
        """Seçimlere ilan bilgilerini ekler."""
        views: List[JobSelection] = []
        for selection in selections:
            job = self.get_job(selection.job_id)
            payload = selection.model_dump()
            payload.update(
                {
                    "job_title": job.title if job else "",
                    "job_company": job.company if job else "",
                    "job_source": job.source if job else "",
                    "apply_url": job.apply_url if job else "",
                }
            )
            views.append(JobSelection(**payload))
        return views

    # ------------------------------------------------------------------ #
    # scrape_runs (otomatik toplama geçmişi)
    # ------------------------------------------------------------------ #
    def insert_scrape_run(self, run: "ScrapeRunView") -> "ScrapeRunView":
        self._insert("scrape_runs", run.model_dump())
        if run.status in {"failed", "partial"} and run.errors:
            self.add_notification(
                "error" if run.status == "failed" else "warning",
                "collector",
                "İlan toplama turu başarısız" if run.status == "failed" else "İlan toplama turunda hata",
                "; ".join(run.errors[:3]),
            )
        return run

    def list_scrape_runs(self, limit: int = 50) -> List["ScrapeRunView"]:
        rows = self._select("scrape_runs", order="started_at DESC, rowid DESC")
        return [ScrapeRunView(**row) for row in rows[:limit]]

    def latest_scrape_run(self) -> Optional["ScrapeRunView"]:
        rows = self._select("scrape_runs", order="started_at DESC, rowid DESC")
        return ScrapeRunView(**rows[0]) if rows else None

    # ------------------------------------------------------------------ #
    # app_settings (panelden yönetilen çalışma zamanı ayarları)
    # ------------------------------------------------------------------ #
    @staticmethod
    def _setting_key(key: str) -> str:
        """Kullanıcıya özel ayarlar ``anahtar@kullanıcı`` olarak saklanır."""
        uid = current_user_id()
        return f"{key}@{uid}" if uid and key in USER_SCOPED_SETTINGS else key

    def get_setting(self, key: str, default: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        key = self._setting_key(key)
        rows = self._select("app_settings", "key = ?", (key,))
        if not rows:
            return dict(default or {})
        raw = rows[0].get("value")
        try:
            payload = json.loads(raw) if raw else {}
        except (TypeError, ValueError):
            payload = {}
        return payload if isinstance(payload, dict) else dict(default or {})

    def set_setting(self, key: str, value: Dict[str, Any]) -> Dict[str, Any]:
        key = self._setting_key(key)
        payload = json.dumps(value, ensure_ascii=False)
        with self._cursor() as cursor:
            cursor.execute("SELECT 1 FROM app_settings WHERE key = ?", (key,))
            exists = cursor.fetchone() is not None
        if exists:
            with self._cursor() as cursor:
                cursor.execute(
                    "UPDATE app_settings SET value = ?, updated_at = ? WHERE key = ?",
                    (payload, utc_now(), key),
                )
        else:
            with self._cursor() as cursor:
                cursor.execute(
                    "INSERT INTO app_settings (key, value, updated_at) VALUES (?, ?, ?)",
                    (key, payload, utc_now()),
                )
        return value

    def delete_setting(self, key: str) -> None:
        key = self._setting_key(key)
        with self._cursor() as cursor:
            cursor.execute("DELETE FROM app_settings WHERE key = ?", (key,))

    # ------------------------------------------------------------------ #
    # Birleşik görünümler
    # ------------------------------------------------------------------ #
    def application_views(self, applications: List[TailoredApplication]) -> List[ApplicationView]:
        views: List[ApplicationView] = []
        for application in applications:
            job = self.get_job(application.job_id)
            analysis = self.latest_analysis(application.job_id)
            views.append(
                ApplicationView(
                    **application.model_dump(),
                    job_title=job.title if job else "",
                    job_company=job.company if job else "",
                    job_source=job.source if job else "",
                    apply_url=job.apply_url if job else "",
                    match_score=analysis.match_score if analysis else None,
                )
            )
        return views

    def dispatch_log_views(self, logs: List[DispatchLog]) -> List[DispatchLogView]:
        views: List[DispatchLogView] = []
        for log in logs:
            application = self.get_application(log.application_id)
            job = self.get_job(application.job_id) if application else None
            views.append(
                DispatchLogView(
                    **log.model_dump(),
                    job_title=job.title if job else "",
                    job_company=job.company if job else "",
                    application_approval_status=application.approval_status if application else None,
                )
            )
        return views

    # ------------------------------------------------------------------ #
    # Kullanıcılar ve oturumlar
    # ------------------------------------------------------------------ #
    def create_user(self, user: Dict[str, Any]) -> Dict[str, Any]:
        with self._cursor() as cursor:
            cursor.execute(
                "INSERT INTO users (id, email, display_name, password_hash, role, is_active, created_at) "
                "VALUES (:id, :email, :display_name, :password_hash, :role, :is_active, :created_at)",
                user,
            )
        return self.get_user(user["id"]) or user

    def get_user(self, user_id: str) -> Optional[Dict[str, Any]]:
        with self._cursor() as cursor:
            row = cursor.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return dict(row) if row else None

    def get_user_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        with self._cursor() as cursor:
            row = cursor.execute("SELECT * FROM users WHERE email = ? COLLATE NOCASE", (email,)).fetchone()
        return dict(row) if row else None

    def list_users(self) -> List[Dict[str, Any]]:
        with self._cursor() as cursor:
            rows = cursor.execute("SELECT * FROM users ORDER BY created_at ASC, rowid ASC").fetchall()
        return [dict(row) for row in rows]

    def count_admins(self, active_only: bool = True) -> int:
        sql = "SELECT COUNT(*) FROM users WHERE role = 'admin'" + (" AND is_active = 1" if active_only else "")
        with self._cursor() as cursor:
            return int(cursor.execute(sql).fetchone()[0])

    # ------------------------------------------------------------------ #
    # İlan seçimi (kullanıcının kendi kararı)
    # ------------------------------------------------------------------ #
    def set_job_pick(self, job_id: str, decision: str) -> bool:
        """Etkin kullanıcının ilan kararını yazar; boş karar kaydı siler. İlan yoksa False."""
        with self._cursor() as cursor:
            if cursor.execute("SELECT 1 FROM job_postings WHERE id = ?", (job_id,)).fetchone() is None:
                return False
            if not decision:
                cursor.execute(
                    "DELETE FROM job_picks WHERE user_id = ? AND job_id = ?", (current_user_id(), job_id)
                )
            else:
                cursor.execute(
                    "INSERT INTO job_picks (user_id, job_id, decision, updated_at) VALUES (?, ?, ?, ?) "
                    "ON CONFLICT(user_id, job_id) DO UPDATE SET decision = excluded.decision, "
                    "updated_at = excluded.updated_at",
                    (current_user_id(), job_id, decision, utc_now()),
                )
        return True

    def job_picks_map(self) -> Dict[str, Dict[str, str]]:
        """Etkin kullanıcının kararları: {ilan_id: {"decision": ..., "updated_at": ...}}."""
        with self._cursor() as cursor:
            rows = cursor.execute(
                "SELECT job_id, decision, updated_at FROM job_picks WHERE user_id = ?", (current_user_id(),)
            ).fetchall()
        return {row[0]: {"decision": row[1], "updated_at": row[2]} for row in rows}

    # ------------------------------------------------------------------ #
    # Dış sağlayıcı kimlikleri (Google / LinkedIn ile giriş)
    # ------------------------------------------------------------------ #
    def get_identity(self, provider: str, subject: str) -> Optional[Dict[str, Any]]:
        with self._cursor() as cursor:
            row = cursor.execute(
                "SELECT * FROM user_identities WHERE provider = ? AND subject = ?", (provider, subject)
            ).fetchone()
        return dict(row) if row else None

    def link_identity(self, provider: str, subject: str, user_id: str, email: str, created_at: str) -> None:
        with self._cursor() as cursor:
            cursor.execute(
                "INSERT OR REPLACE INTO user_identities (provider, subject, user_id, email, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (provider, subject, user_id, email, created_at),
            )

    def list_identities(self, user_id: str) -> List[Dict[str, Any]]:
        with self._cursor() as cursor:
            rows = cursor.execute(
                "SELECT provider, email, created_at FROM user_identities WHERE user_id = ? ORDER BY created_at",
                (user_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    # ------------------------------------------------------------------ #
    # Gelen kutusu (IMAP)
    # ------------------------------------------------------------------ #
    def insert_inbox_message(self, row: Dict[str, Any]) -> bool:
        """İletiyi etkin kullanıcıya kaydeder; aynı ileti daha önce kaydedildiyse False."""
        data = {**row, "user_id": current_user_id()}
        columns = ", ".join(data)
        marks = ", ".join(f":{key}" for key in data)
        with self._cursor() as cursor:
            cursor.execute(f"INSERT OR IGNORE INTO inbox_messages ({columns}) VALUES ({marks})", data)
            return cursor.rowcount > 0

    def list_inbox_messages(self, limit: int = 50, kind: str = "") -> List[Dict[str, Any]]:
        sql = "SELECT * FROM inbox_messages WHERE user_id = ?"
        params: List[Any] = [current_user_id()]
        if kind:
            sql += " AND kind = ?"
            params.append(kind)
        sql += " ORDER BY received_at DESC, created_at DESC LIMIT ?"
        params.append(max(1, min(limit, 500)))
        with self._cursor() as cursor:
            return [dict(row) for row in cursor.execute(sql, params).fetchall()]

    def count_inbox_messages(self) -> Dict[str, int]:
        with self._cursor() as cursor:
            rows = cursor.execute(
                "SELECT kind, COUNT(*) FROM inbox_messages WHERE user_id = ? GROUP BY kind", (current_user_id(),)
            ).fetchall()
        return {row[0]: int(row[1]) for row in rows}

    def count_owners(self) -> int:
        with self._cursor() as cursor:
            return int(cursor.execute("SELECT COUNT(*) FROM users WHERE is_owner = 1").fetchone()[0])

    def list_admin_requests(self) -> List[Dict[str, Any]]:
        with self._cursor() as cursor:
            rows = cursor.execute(
                "SELECT * FROM users WHERE admin_request = 'pending' ORDER BY admin_request_at ASC"
            ).fetchall()
        return [dict(row) for row in rows]

    def update_user(self, user_id: str, **fields: Any) -> Optional[Dict[str, Any]]:
        allowed = {
            "display_name",
            "password_hash",
            "role",
            "is_active",
            "last_login_at",
            "email",
            "is_owner",
            "admin_request",
            "admin_request_at",
            "admin_request_note",
        }
        values = {key: value for key, value in fields.items() if key in allowed}
        if values:
            assignments = ", ".join(f"{key} = :{key}" for key in values)
            with self._cursor() as cursor:
                cursor.execute(f"UPDATE users SET {assignments} WHERE id = :__id", {**values, "__id": user_id})
        return self.get_user(user_id)

    def delete_user(self, user_id: str) -> None:
        """Kullanıcıyı ve ona ait tüm kişisel verileri siler (ilanlar ortaktır, kalır)."""
        with self._cursor() as cursor:
            for table in ("dispatch_logs", "tailored_applications", "job_selections", "job_analyses", "base_cv"):
                cursor.execute(f"DELETE FROM {table} WHERE user_id = ?", (user_id,))
            cursor.execute("DELETE FROM generated_cvs WHERE user_id = ?", (user_id,))
            cursor.execute("DELETE FROM job_user_status WHERE user_id = ?", (user_id,))
            cursor.execute("DELETE FROM inbox_messages WHERE user_id = ?", (user_id,))
            cursor.execute("DELETE FROM user_identities WHERE user_id = ?", (user_id,))
            cursor.execute("DELETE FROM job_picks WHERE user_id = ?", (user_id,))
            for key in USER_SCOPED_SETTINGS:
                cursor.execute("DELETE FROM app_settings WHERE key = ?", (f"{key}@{user_id}",))
            cursor.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
            cursor.execute("DELETE FROM users WHERE id = ?", (user_id,))

    def user_scopes(self) -> List[str]:
        """Arka plan işlerinin dolaşacağı kullanıcılar: etkin hesaplar; hiç hesap yoksa sahipsiz eski veri.

        Hesap varken sahipsiz (giriş sistemi öncesi) veriyi kimse göremez; onun için de analiz
        yapmak her turu boşuna iki katına çıkarıyordu.
        """
        with self._cursor() as cursor:
            ids = [row[0] for row in cursor.execute("SELECT id FROM users WHERE is_active = 1 ORDER BY rowid")]
            legacy = cursor.execute("SELECT 1 FROM base_cv WHERE user_id = '' LIMIT 1").fetchone()
        if ids:
            return ids
        return [""] if legacy else []

    def claim_unowned_data(self, user_id: str) -> Dict[str, int]:
        """Hesaba bağlı olmayan (giriş sistemi öncesi) verileri bu kullanıcıya aktarır.

        İlk geliştirici hesabı oluşturulurken çağrılır; böylece mevcut Ana CV,
        başvurular ve üretilen CV'ler kaybolmaz.
        """
        moved: Dict[str, int] = {}
        with self._cursor() as cursor:
            has_cv = cursor.execute("SELECT 1 FROM base_cv WHERE user_id = ?", (user_id,)).fetchone()
            for table in USER_SCOPED_TABLES:
                if table == "base_cv" and has_cv:
                    continue
                cursor.execute(f"UPDATE {table} SET user_id = ? WHERE user_id = ''", (user_id,))
                moved[table] = cursor.rowcount
            cursor.execute("UPDATE generated_cvs SET user_id = ? WHERE user_id IN ('', 'local')", (user_id,))
            moved["generated_cvs"] = cursor.rowcount
            # Eski genel ilan durumları bu kullanıcının kişisel durumu olur.
            cursor.execute(
                "INSERT OR IGNORE INTO job_user_status (user_id, job_id, status, updated_at) "
                "SELECT ?, id, status, ? FROM job_postings WHERE status != 'new'",
                (user_id, utc_now()),
            )
            moved["job_status"] = cursor.rowcount
            cursor.execute("UPDATE job_postings SET status = 'new' WHERE status != 'new'")
            cursor.execute(
                "UPDATE OR IGNORE job_user_status SET user_id = ? WHERE user_id = ''", (user_id,)
            )
            for key in USER_SCOPED_SETTINGS:
                cursor.execute(
                    "UPDATE OR IGNORE app_settings SET key = ? WHERE key = ?", (f"{key}@{user_id}", key)
                )
        return moved

    def create_session(self, session_id: str, user_id: str, expires_at: str, user_agent: str = "") -> None:
        with self._cursor() as cursor:
            cursor.execute(
                "INSERT INTO sessions (id, user_id, created_at, expires_at, user_agent) VALUES (?, ?, ?, ?, ?)",
                (session_id, user_id, utc_now(), expires_at, user_agent[:200]),
            )

    def get_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        with self._cursor() as cursor:
            row = cursor.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
        return dict(row) if row else None

    def delete_session(self, session_id: str) -> None:
        with self._cursor() as cursor:
            cursor.execute("DELETE FROM sessions WHERE id = ?", (session_id,))

    def delete_user_sessions(self, user_id: str, except_id: str = "") -> int:
        with self._cursor() as cursor:
            cursor.execute("DELETE FROM sessions WHERE user_id = ? AND id != ?", (user_id, except_id))
            return cursor.rowcount

    def count_user_sessions(self, user_id: str) -> int:
        with self._cursor() as cursor:
            return int(
                cursor.execute(
                    "SELECT COUNT(*) FROM sessions WHERE user_id = ? AND expires_at > ?", (user_id, utc_now())
                ).fetchone()[0]
            )

    def purge_expired_sessions(self) -> int:
        with self._cursor() as cursor:
            cursor.execute("DELETE FROM sessions WHERE expires_at <= ?", (utc_now(),))
            return cursor.rowcount

    def set_session_admin_until(self, session_id: str, until: str) -> None:
        with self._cursor() as cursor:
            cursor.execute("UPDATE sessions SET admin_until = ? WHERE id = ?", (until, session_id))

    # ------------------------------------------------------------------ #
    # Geliştirici bildirimleri
    # ------------------------------------------------------------------ #
    #: Aynı başlıklı okunmamış bildirim bu süre içinde tekrarlanırsa sayaç artar.
    NOTIFICATION_DEDUPE_SECONDS = 600
    NOTIFICATION_KEEP = 500

    def add_notification(self, level: str, category: str, title: str, message: str = "") -> None:
        """Geliştiricilere bildirim ekler. Hiçbir zaman hata fırlatmaz (bildirim, asıl işi bozmamalı)."""
        try:
            now = utc_now()
            message = (message or "")[:2000]
            from datetime import datetime, timedelta

            cutoff = (
                datetime.fromisoformat(now) - timedelta(seconds=self.NOTIFICATION_DEDUPE_SECONDS)
            ).isoformat()
            with self._cursor() as cursor:
                row = cursor.execute(
                    "SELECT id FROM notifications WHERE title = ? AND category = ? AND read_at = '' "
                    "AND last_at >= ? ORDER BY last_at DESC LIMIT 1",
                    (title, category, cutoff),
                ).fetchone()
                if row is not None:
                    cursor.execute(
                        "UPDATE notifications SET count = count + 1, last_at = ?, message = ?, level = ? WHERE id = ?",
                        (now, message, level, row[0]),
                    )
                    return
                from jobmatch.core.utils import new_id

                cursor.execute(
                    "INSERT INTO notifications (id, level, category, title, message, created_at, last_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (new_id("ntf_"), level, category, title[:200], message, now, now),
                )
                cursor.execute(
                    "DELETE FROM notifications WHERE id NOT IN "
                    "(SELECT id FROM notifications ORDER BY last_at DESC LIMIT ?)",
                    (self.NOTIFICATION_KEEP,),
                )
        except Exception:  # pragma: no cover - bildirim yazılamazsa asıl iş sürer
            pass

    def list_notifications(self, limit: int = 50, unread_only: bool = False) -> List[Dict[str, Any]]:
        where = "WHERE read_at = ''" if unread_only else ""
        with self._cursor() as cursor:
            rows = cursor.execute(
                f"SELECT * FROM notifications {where} ORDER BY last_at DESC, rowid DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(row) for row in rows]

    def unread_notification_counts(self) -> Dict[str, int]:
        with self._cursor() as cursor:
            rows = cursor.execute(
                "SELECT level, COUNT(*) FROM notifications WHERE read_at = '' GROUP BY level"
            ).fetchall()
        return {row[0]: int(row[1]) for row in rows}

    def mark_notifications_read(self, notification_id: Optional[str] = None) -> int:
        with self._cursor() as cursor:
            if notification_id:
                cursor.execute(
                    "UPDATE notifications SET read_at = ? WHERE id = ? AND read_at = ''", (utc_now(), notification_id)
                )
            else:
                cursor.execute("UPDATE notifications SET read_at = ? WHERE read_at = ''", (utc_now(),))
            return cursor.rowcount

    def clear_read_notifications(self) -> int:
        with self._cursor() as cursor:
            cursor.execute("DELETE FROM notifications WHERE read_at != ''")
            return cursor.rowcount

    # ------------------------------------------------------------------ #
    # Geliştirici görünümü: tüm kullanıcıların etkinlikleri
    # ------------------------------------------------------------------ #
    def global_activity(self, limit: int = 30) -> List[Dict[str, Any]]:
        """Bütün kullanıcıların son başvuru, CV PDF ve aktarım kayıtları (yalnızca özet bilgi)."""
        sql = """
            SELECT * FROM (
                SELECT 'application' AS kind, a.updated_at AS at, a.user_id, a.approval_status AS status,
                       j.title AS job_title, j.company AS company, '' AS detail
                FROM tailored_applications a LEFT JOIN job_postings j ON j.id = a.job_id
                UNION ALL
                SELECT 'generated_cv', g.updated_at, g.user_id, g.status, g.job_title, g.company, g.error
                FROM generated_cvs g
                UNION ALL
                SELECT 'dispatch', d.dispatched_at, d.user_id, d.delivery_status, j.title, j.company, d.channel
                FROM dispatch_logs d
                LEFT JOIN tailored_applications a ON a.id = d.application_id
                LEFT JOIN job_postings j ON j.id = a.job_id
            ) AS events
            ORDER BY at DESC LIMIT ?
        """
        with self._cursor() as cursor:
            rows = [dict(row) for row in cursor.execute(sql, (limit,)).fetchall()]
            emails = {row[0]: row[1] for row in cursor.execute("SELECT id, email FROM users").fetchall()}
        for row in rows:
            row["user_email"] = emails.get(row["user_id"], "(hesaba bağlı değil)")
        return rows
