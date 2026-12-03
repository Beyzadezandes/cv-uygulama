"""PDF / Word CV yükleme uçları."""
from __future__ import annotations

import io

CV_TEXT = """Ayşe Yılmaz
ayse@example.com

ÖZET
Beş yıllık deneyime sahip yazılım geliştirici.

YETKİNLİKLER
Python, SQL, Docker
"""


def _docx_bytes(with_table: bool = True) -> bytes:
    import docx

    document = docx.Document()
    for line in CV_TEXT.splitlines():
        document.add_paragraph(line)
    if with_table:
        table = document.add_table(rows=1, cols=2)
        table.cell(0, 0).text = "Tablodaki Şirket A.Ş."
        table.cell(0, 1).text = "Kıdemli Geliştirici"
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def test_extract_docx_includes_tables():
    from jobmatch.cv.parser import extract_cv_text

    text = extract_cv_text("cv.docx", _docx_bytes())
    assert "Ayşe Yılmaz" in text
    assert "Tablodaki Şirket A.Ş." in text
    assert "Kıdemli Geliştirici" in text


def test_extract_rejects_old_doc_and_unknown():
    import pytest

    from jobmatch.cv.parser import CvFileError, extract_cv_text

    with pytest.raises(CvFileError, match=".docx"):
        extract_cv_text("cv.doc", b"abc")
    with pytest.raises(CvFileError):
        extract_cv_text("cv.png", b"abc")
    with pytest.raises(CvFileError, match="boş"):
        extract_cv_text("cv.pdf", b"")


def test_upload_parses_without_saving(client, storage):
    before = storage.get_base_cv("base")
    response = client.post(
        "/base-cv/upload",
        files={"file": ("cv.docx", _docx_bytes(), "application/octet-stream")},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert "Python" in body["skills"]
    assert "Ayşe Yılmaz" in body["raw_text"]
    assert body["is_demo"] is False
    # Referans Ana CV kullanıcı kaydetmeden değişmemeli.
    after = storage.get_base_cv("base")
    assert (before.model_dump() if before else None) == (after.model_dump() if after else None)


def test_upload_txt_and_bad_file(client):
    ok = client.post("/base-cv/upload", files={"file": ("cv.txt", CV_TEXT.encode("utf-8"), "text/plain")})
    assert ok.status_code == 200
    bad = client.post("/base-cv/upload", files={"file": ("cv.pdf", b"not a pdf", "application/pdf")})
    assert bad.status_code == 400
    assert "PDF" in bad.json()["detail"]


def test_put_creates_base_cv_on_fresh_install(client, storage):
    from jobmatch.core.storage import Storage  # noqa: F401  (tip ipucu için)

    with storage._cursor() as cursor:
        cursor.execute("DELETE FROM base_cv")
    assert client.get("/base-cv").status_code == 404

    response = client.put("/base-cv", json={"full_name": "Ayşe Yılmaz", "skills": ["Python"]})
    assert response.status_code == 200, response.text
    saved = client.get("/base-cv").json()
    assert saved["full_name"] == "Ayşe Yılmaz"
    assert saved["skills"] == ["Python"]


def test_activities_round_trip_and_tailored_text(client, storage):
    payload = {
        "full_name": "Ayşe Yılmaz",
        "skills": ["Python"],
        "activities": [{"name": "AFAD Gönüllüsü", "organization": "AFAD", "date": "2025", "description": ""}],
    }
    assert client.put("/base-cv", json=payload).status_code == 200
    saved = client.get("/base-cv").json()
    assert saved["activities"][0]["name"] == "AFAD Gönüllüsü"

    from jobmatch.cv.tailoring import build_tailored_cv
    from jobmatch.core.models import JobPosting

    cv = storage.get_base_cv("base")
    job = JobPosting(id="job_x", source="manuel", title="Python Geliştirici", description="Python")
    app = build_tailored_cv(cv, job, provider="local")
    assert "GÖNÜLLÜLÜK & ETKİNLİKLER" in app.tailored_cv_text
    assert "AFAD Gönüllüsü — AFAD (2025)" in app.tailored_cv_text
    assert app.tailored_cv_structured.activities[0].name == "AFAD Gönüllüsü"
