"""İlana özel CV'lerin PDF olarak üretilmesi, saklanması ve listelenmesi.

İçerik mevcut ilana özel üretimden (`build_tailored_cv`) gelir: yalnızca Referans
Ana CV'deki gerçek bilgiler ilana göre sıralanır/vurgulanır, hiçbir şey uydurulmaz.
PDF'ler veritabanının yanındaki ``generated_cvs/`` klasöründe kalıcı olarak tutulur.
Kayıt silmek yalnızca PDF'i ve kaydı siler; Ana CV ve başvuru kaydı korunur.
"""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Optional

from jobmatch.core.models import (
    BaseCV,
    GeneratedCV,
    GeneratedCVView,
    JobPosting,
    TailoredApplication,
)
from jobmatch.core.storage import Storage
from jobmatch.core.utils import sha256_hex, utc_now
from jobmatch.cv.pdf_export import PdfRenderError, render_cv_pdf
from jobmatch.cv.tailoring import build_tailored_cv

GENERATED_DIR_NAME = "generated_cvs"
_SAFE_STORED_NAME = re.compile(r"^gcv_[A-Za-z0-9_-]{4,64}\.pdf$")
_EN_HINTS = {
    "the", "and", "with", "for", "you", "our", "will", "experience", "requirements", "skills",
    "team", "responsibilities", "we", "are", "of", "to", "in", "work", "years",
}
_TR_HINTS = {"ve", "ile", "için", "bir", "olan", "deneyim", "aranan", "nitelikler", "iş", "tercihen"}


class GeneratedCvError(RuntimeError):
    """Kullanıcıya gösterilecek üretim hatası (HTTP 400/404 karşılığı)."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


def generated_dir(storage: Storage) -> Path:
    """PDF klasörü: veritabanı dosyasının yanında (``data/generated_cvs``)."""
    base = storage.db_path.parent if str(storage.db_path) != ":memory:" else Path.cwd() / "data"
    directory = (base / GENERATED_DIR_NAME).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def resolve_pdf(storage: Storage, record: GeneratedCV) -> Optional[Path]:
    """Kayıttaki yolu güvenle çözer; klasör dışına çıkan veya beklenmeyen adları reddeder."""
    if not record.pdf_path:
        return None
    name = Path(record.pdf_path).name
    if not _SAFE_STORED_NAME.match(name) or record.pdf_path.replace("\\", "/") != f"{GENERATED_DIR_NAME}/{name}":
        return None
    directory = generated_dir(storage)
    path = (directory / name).resolve()
    if path.parent != directory:
        return None
    return path


def detect_language(job: JobPosting) -> str:
    """İlan metninin dilini kabaca tahmin eder (tr/en)."""
    words = re.findall(r"[a-zçğıöşü]+", f"{job.title} {job.description}".lower())
    en = sum(1 for w in words if w in _EN_HINTS)
    tr = sum(1 for w in words if w in _TR_HINTS) + 2 * sum(1 for w in words if re.search(r"[çğışöü]", w))
    return "en" if en > max(3, tr) else "tr"


def _ascii(value: str) -> str:
    value = value.translate(str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU"))
    return unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")


def _slug(value: str, limit: int) -> str:
    slug = re.sub(r"[^A-Za-z0-9]+", "-", _ascii(value)).strip("-")
    return slug[:limit].rstrip("-") or "Ilan"


def download_name(record: GeneratedCV) -> str:
    """``CV_SirketAdi_IlanBasligi_YYYY-AA-GG.pdf`` — Windows/macOS/Linux için güvenli ad."""
    try:
        day = datetime.fromisoformat(record.updated_at.replace("Z", "+00:00")).astimezone().date().isoformat()
    except ValueError:
        day = datetime.now().date().isoformat()
    company = _slug(record.company or "Sirket", 40)
    title = _slug(record.job_title or "Ilan", 60)
    return f"CV_{company}_{title}_{day}.pdf"


def base_cv_fingerprint(cv: Optional[BaseCV]) -> str:
    """Ana CV içeriğinin özeti (tarih ve ham metin hariç)."""
    if cv is None:
        return ""
    payload = cv.model_dump(exclude={"updated_at", "raw_text", "is_reference", "is_demo"})
    return sha256_hex(json.dumps(payload, ensure_ascii=False, sort_keys=True))


def to_view(storage: Storage, record: GeneratedCV) -> GeneratedCVView:
    path = resolve_pdf(storage, record)
    available = bool(path and path.is_file())
    base = storage.get_base_cv("base")
    application = storage.application_for_job(record.job_id)
    return GeneratedCVView(
        **record.model_dump(),
        file_name=download_name(record),
        file_size=path.stat().st_size if available and path else 0,
        file_available=available,
        profile_changed=bool(
            base and record.base_cv_fingerprint and base_cv_fingerprint(base) != record.base_cv_fingerprint
        ),
        content_changed=bool(
            application
            and record.source_fingerprint
            and application.content_fingerprint
            and application.content_fingerprint != record.source_fingerprint
        ),
        job_exists=storage.get_job(record.job_id) is not None,
    )


def _ensure_application(storage: Storage, job: JobPosting, retailor: bool) -> TailoredApplication:
    """İlan için başvuru içeriğini döndürür; yoksa (veya istenirse) Ana CV'den üretir."""
    existing = storage.application_for_job(job.id)
    if existing and not retailor:
        return existing
    cv = storage.get_base_cv("base")
    if cv is None:
        raise GeneratedCvError("Referans Ana CV tanımlı değil. Önce Referans Ana CV sayfasından CV'nizi kaydedin.")
    analysis = storage.latest_analysis(job.id)
    application = build_tailored_cv(cv, job, analysis=analysis, provider="auto")
    if existing:
        application.id = existing.id
        application.created_at = existing.created_at
        storage.update_application(application)
    else:
        storage.insert_application(application)
    storage.set_job_status_if(job.id, "tailored", ["new", "analyzed", "skipped", "tailored"])
    return application


def generate(storage: Storage, job_id: str, language: str = "auto", retailor: bool = False) -> GeneratedCVView:
    """İlana özel CV'yi PDF olarak üretir/yeniler; aynı ilan+dil için tek kayıt tutar."""
    job = storage.get_job(job_id)
    if job is None:
        raise GeneratedCvError("İlan bulunamadı.", status_code=404)
    lang = detect_language(job) if language == "auto" else language
    if lang not in ("tr", "en"):
        raise GeneratedCvError("Dil 'tr' veya 'en' olmalı.")

    application = _ensure_application(storage, job, retailor)
    base = storage.get_base_cv("base")
    record = storage.find_generated_cv(job.id, lang)
    had_pdf = bool(record and record.pdf_path)
    if record is None:
        record = GeneratedCV(job_id=job.id, language=lang)
    record.application_id = application.id
    record.company = job.company or record.company
    record.job_title = job.title or record.job_title
    record.updated_at = utc_now()
    record.base_cv_updated_at = base.updated_at if base else ""
    record.base_cv_fingerprint = base_cv_fingerprint(base)
    record.source_fingerprint = application.content_fingerprint or ""

    try:
        pdf = render_cv_pdf(
            application.tailored_cv_text,
            language=lang,
            title=f"CV - {job.title} - {job.company}".strip(" -"),
            author=(base.full_name if base else ""),
        )
        directory = generated_dir(storage)
        name = f"{record.id}.pdf"
        tmp = directory / f"{record.id}.tmp"
        tmp.write_bytes(pdf)
        tmp.replace(directory / name)  # yarım dosya kalmasın
        record.pdf_path = f"{GENERATED_DIR_NAME}/{name}"
        # İlk başarılı üretim "generated", var olan PDF'in yenilenmesi "updated".
        record.status = "updated" if had_pdf else "generated"
        record.error = ""
    except (PdfRenderError, OSError) as exc:
        record.status = "failed"
        record.error = str(exc)
    storage.upsert_generated_cv(record)
    return to_view(storage, record)


def regenerate(storage: Storage, record_id: str, retailor: bool = True) -> GeneratedCVView:
    record = storage.get_generated_cv(record_id)
    if record is None:
        raise GeneratedCvError("Üretilen CV bulunamadı.", status_code=404)
    if storage.get_job(record.job_id) is None:
        raise GeneratedCvError("Bu CV'nin ilanı artık kayıtlı değil; yeniden üretilemez.", status_code=404)
    return generate(storage, record.job_id, language=record.language, retailor=retailor)


def pdf_for_download(storage: Storage, record_id: str) -> tuple[Path, GeneratedCV]:
    """PDF dosyasını döndürür; dosya kaybolmuşsa mevcut içerikten yeniden oluşturur."""
    record = storage.get_generated_cv(record_id)
    if record is None:
        raise GeneratedCvError("Üretilen CV bulunamadı.", status_code=404)
    path = resolve_pdf(storage, record)
    if path and path.is_file():
        return path, record
    if storage.get_job(record.job_id) is not None and storage.application_for_job(record.job_id):
        view = generate(storage, record.job_id, language=record.language, retailor=False)
        record = storage.get_generated_cv(view.id) or record
        path = resolve_pdf(storage, record)
        if path and path.is_file():
            return path, record
    raise GeneratedCvError(record.error or "PDF dosyası bulunamadı. CV'yi yeniden üretin.", status_code=404)


def delete(storage: Storage, record_id: str) -> None:
    """Yalnızca üretilen PDF'i ve kaydını siler (Ana CV ve başvuru korunur)."""
    record = storage.get_generated_cv(record_id)
    if record is None:
        raise GeneratedCvError("Üretilen CV bulunamadı.", status_code=404)
    path = resolve_pdf(storage, record)
    if path and path.is_file():
        path.unlink()
    storage.delete_generated_cv(record_id)
