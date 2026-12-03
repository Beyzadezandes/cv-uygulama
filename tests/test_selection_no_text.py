"""İlan metni olmayan kaynaklar (Kariyer.net kartı, İŞKUR listesi) için seçim kuralı."""
from __future__ import annotations

from jobmatch.core.models import BaseCV, ExperienceItem, JobPosting
from jobmatch.automation.selection import local_select, title_matches_cv


def _cv() -> BaseCV:
    return BaseCV(
        id="base",
        full_name="Test Kişi",
        summary="Web geliştirme ve bilgi işlem destek deneyimi.",
        skills=["React", "Python", "FastAPI"],
        experience=[ExperienceItem(id="e1", title="Full-stack Geliştirici", company="Örnek A.Ş.")],
    )


def _job(job_id: str, title: str, description: str = "") -> JobPosting:
    return JobPosting(
        id=job_id, source="kariyer.net", external_id=job_id, title=title, company="Firma",
        description=description, apply_url=f"https://www.kariyer.net/is-ilani/{job_id}",
    )


def test_title_field_matching():
    cv = _cv()
    assert title_matches_cv(cv, _job("a", "Yazılım Mühendisi"))
    assert title_matches_cv(cv, _job("b", "Bilişim Teknik Destek Uzmanı"))
    assert title_matches_cv(cv, _job("c", "Junior React Developer"))
    assert not title_matches_cv(cv, _job("d", "Makam Şoförü"))
    assert not title_matches_cv(cv, _job("e", "Bağımsız Denetçi"))  # "ağ" kelime içinde eşleşmez


def test_jobs_without_text_go_to_review_or_rejected_never_selected():
    cv = _cv()
    jobs = [_job("a", "Yazılım Mühendisi"), _job("d", "Makam Şoförü")]
    selections = {s.job_id: s for s in local_select(cv, jobs, {}, min_score=60, review_score=40)}
    assert selections["a"].verdict == "review"
    assert "ilan sayfasından kontrol edin" in selections["a"].reasons[0]
    assert selections["d"].verdict == "rejected"
    assert "metnini vermiyor" in selections["d"].reasons[0]


def test_jobs_with_text_still_scored_normally():
    cv = _cv()
    text = "Aranan nitelikler: React, Python ve FastAPI ile REST API geliştirme deneyimi. " * 4
    selection = local_select(cv, [_job("x", "Yazılım Geliştirici", text)], {}, min_score=60, review_score=40)[0]
    assert "metnini vermiyor" not in " ".join(selection.reasons)
    assert "React" in selection.matched_skills


def test_single_soft_skill_does_not_make_strong_match():
    from jobmatch.cv.analyzer import local_analyze

    cv = _cv()
    cv.skills.append("İletişim")
    text = ("Resepsiyon görevlisi aranıyor. Güler yüzlü, iletişim becerileri yüksek, "
            "düzenli çalışma alışkanlığı olan, misafir karşılama ve telefon trafiğini yönetecek. ") * 3
    analysis = local_analyze(cv, _job("r", "Resepsiyonist", text))
    assert analysis.matched_skills == ["İletişim"]
    assert analysis.match_score < 40  # tek yumuşak beceri "seçildi"/"inceleme" yapmamalı
