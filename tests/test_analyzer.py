"""Analiz katmanı testleri: yerel motor, CrowdAI doğrulama ve halüsinasyon denetimi."""
from __future__ import annotations

import json

import httpx
import pytest

from jobmatch.integrations.crowdai import CrowdAIClient, extract_json_object
from jobmatch.cv.analyzer import analyze_job, local_analyze
from jobmatch.core.models import BaseCV, JobPosting
from jobmatch.demo_data import DEMO_BASE_CV


def make_job(**overrides) -> JobPosting:
    data = {
        "source": "kariyer.net",
        "external_id": "t1",
        "title": "Backend Geliştirici (Python)",
        "company": "Nova",
        "location": "İstanbul",
        "employment_type": "Tam Zamanlı",
        "description": (
            "Python ve FastAPI ile backend servisleri geliştirecek mühendis arıyoruz. "
            "PostgreSQL ve Docker deneyimi beklenir, Azure ve Kafka deneyimi tercih sebebidir."
        ),
    }
    data.update(overrides)
    return JobPosting(**data)


def test_local_analysis_detects_matched_and_gaps():
    job = make_job()
    analysis = local_analyze(DEMO_BASE_CV, job)

    assert 0 <= analysis.match_score <= 100
    assert "Python" in analysis.matched_skills
    assert "FastAPI" in analysis.matched_skills
    assert "Azure" in analysis.gap_skills
    assert "Kafka" in analysis.gap_skills
    assert analysis.recommended_action in {"strong_apply", "tailor_and_review", "skip"}
    assert analysis.provider == "local"


def test_local_analysis_never_invents_skills():
    """Eşleşen yetkinliklerin tamamı Ana CV metninde gerçekten yer almalı."""
    from jobmatch.cv.tailoring import _integrity_check
    from jobmatch.cv.skills import unsupported_skills

    job = make_job()
    analysis = local_analyze(DEMO_BASE_CV, job)

    cv_text = " ".join(
        [DEMO_BASE_CV.summary, " ".join(DEMO_BASE_CV.skills)]
        + [" ".join(item.bullets) for item in DEMO_BASE_CV.experience]
        + [" ".join(item.bullets) for item in DEMO_BASE_CV.projects]
        + [item.name for item in DEMO_BASE_CV.projects]
        + [f"{c.name} {c.issuer}" for c in DEMO_BASE_CV.certifications]
    )
    unsupported = unsupported_skills(" ".join(analysis.matched_skills), cv_text)
    assert unsupported == []
    assert _integrity_check(" ".join(analysis.matched_skills), DEMO_BASE_CV).verified is True


def test_unrelated_job_yields_no_fabricated_matches():
    """Eşleşme yokken yetkinlik uydurulmaz; puan yükselmez."""
    job = make_job(
        title="IT Destek Uzmanı",
        description=(
            "Kurum içi bilgisayar, yazıcı ve ağ altyapısı desteği verecek IT Destek Uzmanı "
            "aranmaktadır. Windows işletim sistemi, Active Directory yönetimi ve kullanıcı "
            "teknik desteği konusunda deneyim beklenir."
        ),
    )
    analysis = local_analyze(DEMO_BASE_CV, job)

    assert analysis.matched_skills == []
    assert analysis.match_score < 35
    assert analysis.recommended_action == "skip"
    assert "Active Directory" in analysis.gap_skills


def test_company_name_is_not_treated_as_skill():
    """Şirket adındaki terim (ör. "Marmara Finans") yetkinlik sayılmaz."""
    job = make_job(
        title="Veri Analisti",
        company="Marmara Finans",
        description="SQL ve Python ile veri analizi yapan analist aranmaktadır. Power BI deneyimi beklenir.",
    )
    analysis = local_analyze(DEMO_BASE_CV, job)

    assert "Finans" not in analysis.matched_skills
    assert "Python" in analysis.matched_skills


def test_match_score_tracks_coverage():
    """Puan, ilan gereksinimlerinin Ana CV'de karşılanma oranıyla artar."""
    strong = make_job(
        description="Python ve FastAPI ile REST API geliştirecek mühendis arıyoruz. PostgreSQL ve Docker deneyimi beklenir."
    )
    weak = make_job(
        description="Kafka, Azure ve RabbitMQ deneyimi olan mühendis arıyoruz. Yalnızca bu üç teknolojiyi bilenler başvursun."
    )

    strong_score = local_analyze(DEMO_BASE_CV, strong).match_score
    weak_score = local_analyze(DEMO_BASE_CV, weak).match_score
    assert strong_score > weak_score


def test_gap_list_is_clean():
    """Eşleşmeyen gereksinim listesi ilan jargonuyla dolmamalı."""
    job = make_job()
    analysis = local_analyze(DEMO_BASE_CV, job)
    for gap in analysis.gap_skills:
        assert len(gap) > 2
        assert gap not in {"ve", "ile", "için", "aranmaktadır"}


def test_extract_json_object_handles_code_fence():
    payload = extract_json_object('```json\n{"match_score": 80}\n```')
    assert payload["match_score"] == 80


def test_extract_json_object_raises_on_garbage():
    with pytest.raises(ValueError):
        extract_json_object("hiç json değil")


def _mock_transport(payload: dict, status: int = 200) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/chat/completions")
        assert request.headers["authorization"].startswith("Bearer ")
        body = json.loads(request.content.decode())
        assert body["messages"][0]["role"] == "system"
        return httpx.Response(
            status,
            json={
                "model": "crowdai-test",
                "choices": [{"message": {"content": json.dumps(payload, ensure_ascii=False)}}],
                "usage": {"total_tokens": 120},
            },
        )

    return httpx.MockTransport(handler)


def _settings(monkeypatch, **overrides):
    from jobmatch.core.config import load_settings

    monkeypatch.setenv("CROWDAI_API_KEY", "test-key")
    monkeypatch.setenv("CROWDAI_BASE_URL", "https://crowdai.test.local/v1")
    monkeypatch.setenv("CROWDAI_MODEL", "crowdai-test")
    for key, value in overrides.items():
        monkeypatch.setenv(key, str(value))
    return load_settings()


def test_crowdai_analysis_used_when_configured(monkeypatch):
    settings = _settings(monkeypatch)
    transport = _mock_transport(
        {
            "match_score": 88,
            "matched_skills": ["Python", "FastAPI"],
            "gap_skills": ["Kubernetes"],
            "fit_summary": "Güçlü eşleşme.",
            "recommended_action": "strong_apply",
        }
    )
    client = CrowdAIClient(settings=settings, transport=transport)
    analysis = analyze_job(DEMO_BASE_CV, make_job(), provider="crowdai", client=client)

    assert analysis.provider == "crowdai"
    assert analysis.match_score == 88
    assert analysis.recommended_action == "strong_apply"


def test_crowdai_hallucinated_match_is_moved_to_gap(monkeypatch):
    """Model "Kubernetes" eşleşiyor dese bile Ana CV'de yoksa boşluğa taşınır."""
    settings = _settings(monkeypatch)
    transport = _mock_transport(
        {
            "match_score": 90,
            "matched_skills": ["Python", "Azure"],
            "gap_skills": [],
            "fit_summary": "…",
            "recommended_action": "strong_apply",
        }
    )
    client = CrowdAIClient(settings=settings, transport=transport)
    analysis = analyze_job(DEMO_BASE_CV, make_job(), provider="crowdai", client=client)

    assert "Azure" not in analysis.matched_skills
    assert "Azure" in analysis.gap_skills
    assert "Azure" in analysis.unverified_claims
    assert analysis.integrity_notes


def test_auto_provider_falls_back_to_local_on_error(monkeypatch):
    settings = _settings(monkeypatch)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"error": "boom"})

    client = CrowdAIClient(settings=settings, transport=httpx.MockTransport(handler))
    analysis = analyze_job(DEMO_BASE_CV, make_job(), provider="auto", client=client)

    assert analysis.provider == "local"
    assert any("CrowdAI hatası" in note for note in analysis.integrity_notes)


def test_crowdai_not_configured_raises():
    from jobmatch.integrations.crowdai import CrowdAINotConfigured

    client = CrowdAIClient(settings=None)
    with pytest.raises(CrowdAINotConfigured):
        client.chat_json("s", "u")


def test_empty_base_cv_yields_low_score():
    analysis = local_analyze(BaseCV(id="base"), make_job())
    assert analysis.match_score < 50
    assert analysis.recommended_action in {"tailor_and_review", "skip"}
