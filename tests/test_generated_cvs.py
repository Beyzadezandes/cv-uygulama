"""Üretilen CV'lerim: PDF üretimi, önizleme, indirme, yeniden üretim, silme (demo/sentetik veri)."""
import io
import re

from pypdf import PdfReader

from jobmatch.core.models import GeneratedCV, JobPosting


def _generate(client, job_id: str, **extra):
    response = client.post("/generated-cvs", json={"job_id": job_id, **extra})
    assert response.status_code == 200, response.text
    return response.json()


def test_full_workflow_generate_preview_download(client, storage, demo_job, base_cv):
    record = _generate(client, demo_job.id, language="tr")
    assert record["status"] == "generated"
    assert record["file_available"] and record["file_size"] > 1000
    assert record["job_title"] == demo_job.title and record["company"] == demo_job.company
    assert record["pdf_path"] == f"generated_cvs/{record['id']}.pdf"
    assert record["application_id"]  # mevcut ilana özel üretim kullanıldı

    preview = client.get(f"/generated-cvs/{record['id']}/pdf")
    assert preview.status_code == 200
    assert preview.headers["content-type"] == "application/pdf"
    assert preview.headers["content-disposition"].startswith("inline")
    assert preview.content.startswith(b"%PDF-")

    download = client.get(f"/generated-cvs/{record['id']}/pdf", params={"download": "true"})
    disposition = download.headers["content-disposition"]
    assert disposition.startswith("attachment")
    name = re.search(r'filename="([^"]+)"', disposition).group(1)
    assert name == record["file_name"]
    assert re.fullmatch(r"CV_[A-Za-z0-9-]+_[A-Za-z0-9-]+_\d{4}-\d{2}-\d{2}\.pdf", name)

    # PDF gerçekten açılır ve metin ATS için okunabilir.
    reader = PdfReader(io.BytesIO(download.content))
    text = "".join(page.extract_text() for page in reader.pages)
    assert base_cv.full_name.split()[0].upper() in text
    assert "İŞ DENEYİMİ" in text or "TEKNİK YETKİNLİKLER" in text

    # Aynı ilan + dil tekrar üretilince kayıt çoğalmaz, "updated" olur.
    again = _generate(client, demo_job.id, language="tr")
    assert again["id"] == record["id"] and again["status"] == "updated"
    assert len(client.get("/generated-cvs").json()) == 1


def test_turkish_characters_and_english_headings(client, storage, demo_job):
    application = client.post("/tailor", json={"job_id": demo_job.id}).json()
    client.patch(
        f"/applications/{application['id']}",
        json={"tailored_cv_text": "AYŞE YILMAZ\nayse@ornek.com | İstanbul\n\nÖZET\nçğıİöşü ÇĞIÖŞÜ geliştirici\n\nDENEYİM\nGeliştirici @ Örnek A.Ş. (01/2022 - Günümüz)\n- Python ile servis yazdım.\n"},
    )
    tr = _generate(client, demo_job.id, language="tr")
    en = _generate(client, demo_job.id, language="en")
    assert tr["id"] != en["id"]
    tr_text = PdfReader(io.BytesIO(client.get(f"/generated-cvs/{tr['id']}/pdf").content)).pages[0].extract_text()
    en_text = PdfReader(io.BytesIO(client.get(f"/generated-cvs/{en['id']}/pdf").content)).pages[0].extract_text()
    assert "çğıİöşü ÇĞIÖŞÜ" in tr_text and "PROFESYONEL ÖZET" in tr_text
    assert "WORK EXPERIENCE" in en_text and "Present" in en_text


def test_pdfs_survive_restart(client, storage, demo_job):
    from fastapi.testclient import TestClient

    from jobmatch.api.dependencies import reset_dependencies
    from jobmatch.main import app

    record = _generate(client, demo_job.id)
    reset_dependencies()  # uygulama yeniden başlatılmış gibi: bağlantılar kapanır
    fresh = TestClient(app, cookies=dict(client.cookies))  # oturum yeniden başlatmada da geçerli
    listed = fresh.get("/generated-cvs").json()
    assert [item["id"] for item in listed] == [record["id"]]
    assert listed[0]["file_available"]
    assert fresh.get(f"/generated-cvs/{record['id']}/pdf").content.startswith(b"%PDF-")


def test_delete_keeps_reference_cv_and_application(client, storage, demo_job, base_cv):
    record = _generate(client, demo_job.id)
    from jobmatch.cv.generated_cvs import resolve_pdf

    path = resolve_pdf(storage, storage.get_generated_cv(record["id"]))
    assert path.is_file()
    assert client.delete(f"/generated-cvs/{record['id']}").status_code == 200
    assert not path.exists()
    assert client.get("/generated-cvs").json() == []
    assert storage.get_base_cv("base").model_dump() == base_cv.model_dump()
    assert storage.application_for_job(demo_job.id) is not None
    assert client.get(f"/generated-cvs/{record['id']}/pdf").status_code == 404


def test_regenerate_after_profile_change(client, storage, demo_job):
    record = _generate(client, demo_job.id)
    cv = client.get("/base-cv").json()
    cv["summary"] = (cv.get("summary") or "") + " Güncellendi."
    assert client.put("/base-cv", json=cv).status_code == 200
    listed = client.get("/generated-cvs").json()[0]
    assert listed["profile_changed"] is True
    regenerated = client.post(f"/generated-cvs/{record['id']}/regenerate", json={"retailor": True}).json()
    assert regenerated["status"] == "updated" and regenerated["profile_changed"] is False


def test_missing_file_is_rebuilt_on_download(client, storage, demo_job):
    from jobmatch.cv.generated_cvs import resolve_pdf

    record = _generate(client, demo_job.id)
    resolve_pdf(storage, storage.get_generated_cv(record["id"])).unlink()
    response = client.get(f"/generated-cvs/{record['id']}/pdf")
    assert response.status_code == 200 and response.content.startswith(b"%PDF-")


def test_path_traversal_is_rejected(client, storage, demo_job):
    for bad in ("../jobmatch.db", "generated_cvs/../../.env", "C:/Windows/win.ini", "generated_cvs/evil.pdf"):
        record = GeneratedCV(job_id="yok", pdf_path=bad, language="tr")
        storage.upsert_generated_cv(record)
        assert client.get(f"/generated-cvs/{record.id}/pdf").status_code == 404
        storage.delete_generated_cv(record.id)


def test_font_failure_is_recorded_as_failed(client, storage, demo_job, monkeypatch):
    from jobmatch.cv import pdf_export

    def no_font():
        raise pdf_export.PdfRenderError("yazı tipi bulunamadı")

    monkeypatch.setattr(pdf_export, "find_fonts", no_font)
    record = _generate(client, demo_job.id)
    assert record["status"] == "failed" and "yazı tipi" in record["error"]
    assert record["file_available"] is False
    assert client.get(f"/generated-cvs/{record['id']}/pdf").status_code == 404


def test_unknown_job_and_safe_filenames(client, storage):
    from jobmatch.cv.generated_cvs import detect_language, download_name

    assert client.post("/generated-cvs", json={"job_id": "yok"}).status_code == 404
    name = download_name(
        GeneratedCV(job_id="x", company='Şirket: "A/B" <Ltd>?', job_title="Kıdemli  Geliştirici*|\\", updated_at="2026-12-04T10:00:00+00:00")
    )
    assert name == "CV_Sirket-A-B-Ltd_Kidemli-Gelistirici_2026-12-04.pdf"
    english = JobPosting(source="t", title="Senior Developer", description="We are looking for a developer with experience in Python and the skills to work with our team.")
    assert detect_language(english) == "en"
    assert detect_language(JobPosting(source="t", title="Yazılım Geliştirici", description="Python deneyimi olan, takım çalışmasına yatkın")) == "tr"
