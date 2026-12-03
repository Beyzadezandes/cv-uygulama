"""İlana özel içerik üretimi testleri (Ana CV bütünlüğü ve şeffaflık)."""
from __future__ import annotations

import httpx
import json

from matcher_cv import build_tailored_cv, content_fingerprint, ilan_puanla
from models import BaseCV, JobPosting
from seed_data import DEMO_BASE_CV


def make_job(**overrides) -> JobPosting:
    data = {
        "source": "kariyer.net",
        "external_id": "t1",
        "title": "Backend Geliştirici (Python)",
        "company": "Nova Teknoloji",
        "location": "İstanbul",
        "employment_type": "Tam Zamanlı",
        "description": (
            "Python ve FastAPI ile backend servisleri geliştirecek mühendis arıyoruz. "
            "PostgreSQL ve Docker deneyimi beklenir."
        ),
    }
    data.update(overrides)
    return JobPosting(**data)


def test_tailored_cv_preserves_base_facts():
    job = make_job()
    application = build_tailored_cv(DEMO_BASE_CV, job, provider="local")
    text = application.tailored_cv_text

    assert "Konya Teknik Üniversitesi" in text
    assert "Bilgisayar Mühendisliği" in text
    assert "2021 - 2025" in text
    assert "ABC Yazılım A.Ş." in text
    assert "Stajyer Yazılım Geliştirici" in text
    assert "2023-06 - 2023-12" in text
    assert "İlan Takip Otomasyonu" in text


def test_tailored_cv_integrity_is_verified():
    application = build_tailored_cv(DEMO_BASE_CV, make_job(), provider="local")
    assert application.integrity.verified is True
    assert application.integrity.dropped_claims == []


def test_tailored_cv_does_not_add_missing_skill():
    job = make_job(description="Kubernetes ve Azure deneyimi beklenir. Python ve FastAPI biliniyor.")
    application = build_tailored_cv(DEMO_BASE_CV, job, provider="local")
    text = application.tailored_cv_text

    # Kubernetes yalnızca sertifikada geçiyor; CV metnine eklenmemeli.
    assert "Kubernetes deneyimi" not in text
    assert application.integrity.verified is True


def test_grounding_audit_links_every_emphasis():
    application = build_tailored_cv(DEMO_BASE_CV, make_job(), provider="local")
    assert application.grounding_audit
    sections = {note.source_section for note in application.grounding_audit}
    assert {"experience", "projects", "skills"} <= sections
    for note in application.grounding_audit:
        assert note.source_ref
        assert note.method in {"verbatim", "reordered", "rephrased", "derived_from_base_cv"}


def test_skills_are_reordered_by_relevance():
    job = make_job()
    application = build_tailored_cv(DEMO_BASE_CV, job, provider="local")
    ordered = application.tailored_cv_structured.skills
    assert set(ordered) == set(DEMO_BASE_CV.skills)
    assert ordered.index("Python") < ordered.index("Selenium")


def test_cover_letter_uses_only_real_skills():
    application = build_tailored_cv(DEMO_BASE_CV, make_job(), provider="local")
    letter = application.cover_letter
    assert "Sayın Yetkili" in letter
    assert "Python" in letter
    assert "Kubernetes" not in letter


def test_content_fingerprint_changes_with_content():
    a = content_fingerprint("cv", "kapak")
    b = content_fingerprint("cv", "kapak")
    c = content_fingerprint("cv2", "kapak")
    assert a == b
    assert a != c


def test_legacy_ilan_puanla_shape():
    result = ilan_puanla("Python FastAPI", {"baslik": "Backend", "aciklama": "Python"})
    assert 0 <= result["puan"] <= 100
    assert "eslesen_yetenekler" in result
    assert "eksik_yetenekler" in result


def test_crowdai_output_with_hallucination_is_rejected(monkeypatch):
    """CrowdAI uydurma yetkinlik üretirse yerel üretime düşülür."""
    from config import load_settings
    from crowdai_client import CrowdAIClient

    monkeypatch.setenv("CROWDAI_API_KEY", "test-key")
    monkeypatch.setenv("CROWDAI_BASE_URL", "https://crowdai.test.local/v1")
    settings = load_settings()

    def handler(request: httpx.Request) -> httpx.Response:
        payload = {
            "tailored_cv_text": "DENEYİM\nAzure ve Kafka yöneticisi olarak çalıştım.",
            "cover_letter": "Sayın Yetkili, Azure deneyimimle başvuruyorum.",
            "headline": "Backend",
            "summary": "Azure uzmanı",
            "skills_order": ["Python", "Azure"],
            "grounding_notes": [],
        }
        return httpx.Response(
            200,
            json={
                "model": "crowdai-test",
                "choices": [{"message": {"content": json.dumps(payload, ensure_ascii=False)}}],
            },
        )

    client = CrowdAIClient(settings=settings, transport=httpx.MockTransport(handler))
    application = build_tailored_cv(DEMO_BASE_CV, make_job(), provider="auto", client=client)

    assert application.provider == "local"
    assert "Azure deneyimimle" not in application.cover_letter
    assert application.integrity.verified is True


def test_headline_and_letter_do_not_claim_job_title():
    job = make_job()
    job.title = "Senior Full Stack Python Developer Python, FastAPI, React & Docker"
    application = build_tailored_cv(DEMO_BASE_CV, job, provider="local")
    headline = application.tailored_cv_structured.headline
    assert "Senior" not in headline  # ilanın unvanı adaya mal edilmez
    letter = application.cover_letter
    assert "Senior Full Stack Python Developer pozisyonuna başvurmak istiyorum" in letter
    assert letter.count("Senior Full Stack") == 1
    assert ".." not in letter and "başvurduğumuza" not in letter
