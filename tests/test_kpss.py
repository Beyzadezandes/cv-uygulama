"""KPSS atama bölümü: şart çıkarma, uygunluk değerlendirmesi ve API uçları.

Tüm ilan metinleri ve kişi bilgileri sentetiktir.
"""
from __future__ import annotations

from datetime import date

import httpx
import pytest

from jobmatch.core.models import BaseCV, CertificationItem, EducationItem, JobPosting, KpssProfile
from jobmatch.core.utils import sha256_hex
from jobmatch.kpss.eligibility import cv_facts, evaluate
from jobmatch.kpss.requirements import extract_requirements, requires_kpss

TODAY = date(2026, 12, 17)

ILAN = (
    "ÖRNEK BAKANLIĞI SÖZLEŞMELİ BİLİŞİM PERSONELİ ALIMI. "
    "2024 yılı KPSS (B) grubu KPSSP3 puan türünden en az 70 puan almış olmak. "
    "Sadece kadın adaylar başvurabilir. 35 yaşını doldurmamış olmak. "
    "Bilgisayar Mühendisliği veya Yazılım Mühendisliği bölümlerinden mezun olmak. "
    "Erkek adaylar için askerlik ile ilişiği olmamak. B sınıfı sürücü belgesine sahip olmak."
)


def _cv(field: str = "Bilgisayar Mühendisliği", degree: str = "Lisans", end: str = "2021") -> BaseCV:
    return BaseCV(
        full_name="Demo Aday",
        education=[EducationItem(institution="Örnek Üniversitesi", degree=degree, field=field, end_date=end)],
    )


def _check(evaluation, key):
    return next(check for check in evaluation.checks if check.key == key)


# --------------------------------------------------------------------------- #
# Şart çıkarma
# --------------------------------------------------------------------------- #
def test_extracts_core_requirements():
    req = extract_requirements(ILAN)
    assert req.requires_kpss and req.exam == "kpss"
    assert [(r.puan_turu, r.min_puan) for r in req.score_rules] == [("P3", 70.0)]
    assert req.exam_years == [2024]
    assert req.gender == "kadin" and not req.gender_mixed
    assert req.max_age == 35 and not req.max_age_inclusive
    assert req.education_levels == ["lisans"] and req.education_inferred
    assert req.fields == ["Bilgisayar Mühendisliği", "Yazılım Mühendisliği"]
    assert req.military == "iliski_yok"
    assert req.driving_licenses == ["B"]
    assert "Sadece kadın adaylar" in req.evidence["cinsiyet"]


def test_requires_kpss_detection():
    assert requires_kpss("2024 KPSS P3 puanı ile alım")
    assert requires_kpss("Kamu Personel Seçme Sınavı sonuçlarına göre")
    assert requires_kpss("EKPSS sonucuna göre engelli memur alımı")
    assert requires_kpss("ÖSYM merkezi yerleştirme")
    assert not requires_kpss("Python geliştirici arıyoruz, FastAPI deneyimi")


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Yalnızca erkek adaylar başvurabilir.", "erkek"),
        ("Erkek olmak.", "erkek"),
        ("Bayan personel alınacaktır.", "kadin"),
        ("Cinsiyet: Kadın", "kadin"),
        ("Kadın adaylar başvuramaz.", "erkek"),
        ("Kadın ve erkek adaylar başvurabilir.", ""),
        ("Erkek adaylar için askerlik ile ilişiği olmamak.", ""),
        ("Kadın/Erkek adaylar başvurabilir.", ""),
    ],
)
def test_gender_patterns(text, expected):
    assert extract_requirements(text).gender == expected


def test_gender_split_positions_are_mixed():
    req = extract_requirements("2 kadrolu pozisyon: sadece kadın adaylar. 3 kadrolu pozisyon: sadece erkek adaylar.")
    assert req.gender == "" and req.gender_mixed


def test_multiple_types_share_one_minimum_and_levels():
    req = extract_requirements(
        "Lisans mezunları için KPSSP3, önlisans mezunları için KPSSP93, ortaöğretim mezunları için "
        "KPSSP94 puan türünden 60 ve üzeri puan almış olmak."
    )
    assert {r.puan_turu: r.min_puan for r in req.score_rules} == {"P3": 60.0, "P93": 60.0, "P94": 60.0}
    assert req.education_levels == ["ortaogretim", "onlisans", "lisans"]
    assert not req.education_inferred


def test_separate_minimums_per_type():
    req = extract_requirements("KPSSP3 puan türünden 70, KPSSP93 puan türünden 60 puan ve üzeri almış olmak.")
    assert {r.puan_turu: r.min_puan for r in req.score_rules} == {"P3": 70.0, "P93": 60.0}


def test_age_range_higher_education_military_height_residence_yds():
    req = extract_requirements(
        "2022 veya 2024 KPSS P94 puanı. Ortaöğretim mezunu olmak, üst öğrenim mezunu olmamak. "
        "18 yaşını tamamlamış, 30 yaşından gün almamış olmak. Askerliğini yapmış olmak. "
        "Boyu erkeklerde 1.70 m, kadınlarda 1.60 m'den kısa olmamak. "
        "Konya ili sınırları içinde ikamet ediyor olmak. YDS'den en az 60 puan almış olmak."
    )
    assert req.exam_years == [2022, 2024]
    assert req.higher_education_excluded and req.education_levels == ["ortaogretim"]
    assert (req.min_age, req.max_age, req.max_age_inclusive) == (18, 30, True)
    assert req.military == "yapmis" and not req.military_exempt_ok
    assert req.min_height_cm == {"erkek": 170, "kadin": 160}
    assert req.residence_cities == ["Konya"]
    assert req.yds_min == 60.0
    # YDS'deki "60 puan" KPSS asgari puanı sayılmaz.
    assert [r.min_puan for r in req.score_rules] == [None]


def test_ekpss_and_placement_id_is_not_exam_year():
    ekpss = extract_requirements("EKPSS sonucuna göre engelli memur alımı. Ortaöğretim mezunu olmak.")
    assert ekpss.exam == "ekpss" and [r.puan_turu for r in ekpss.score_rules] == ["EKPSS"]
    placement = extract_requirements("KPSS-2024/5 tercih kılavuzu, merkezi yerleştirme.")
    assert placement.merkezi_atama and placement.exam_years == []


def test_any_department_is_not_a_field_requirement():
    req = extract_requirements("Üniversitelerin herhangi bir bölümünden mezun olmak. KPSS P3.")
    assert req.fields == []


# --------------------------------------------------------------------------- #
# Değerlendirme
# --------------------------------------------------------------------------- #
def test_female_only_posting_rejects_male_candidate_with_reason():
    profile = KpssProfile(
        scores=[{"puan_turu": "KPSSP3", "puan": 78.4, "yil": 2024}],
        gender="erkek",
        birth_date="1995-05-01",
        military_status="yapildi",
        driving_licenses=["B"],
    )
    result = evaluate(extract_requirements(ILAN), profile, _cv(), deadline="2026-12-20", today=TODAY)
    assert result.verdict == "uygun_degil" and result.score == 0
    gender = _check(result, "cinsiyet")
    assert gender.status == "uygun_degil"
    assert "yalnızca kadın adaylara açık" in gender.message and "Erkek" in gender.message
    assert result.unmet == [gender.message]
    assert _check(result, "puan").status == "uygun"


def test_eligible_candidate_is_scored_by_margin():
    profile = KpssProfile(
        scores=[{"puan_turu": "P3", "puan": 82, "yil": 2024}],
        gender="kadin",
        birth_date="1998-01-01",
        driving_licenses=["B"],
    )
    result = evaluate(extract_requirements(ILAN), profile, _cv(), deadline="2026-12-20", today=TODAY)
    assert result.verdict == "uygun"
    assert result.score == 84  # 60 + (82 - 70) × 2
    assert result.used_puan_turu == "P3" and result.used_puan == 82
    assert _check(result, "askerlik").status == "uygun"  # kadın adaya uygulanmaz


def test_low_score_wrong_year_and_age_are_reported():
    profile = KpssProfile(
        scores=[{"puan_turu": "P3", "puan": 66, "yil": 2022}], gender="kadin", birth_date="1988-01-01"
    )
    result = evaluate(extract_requirements(ILAN), profile, _cv(), deadline="2026-12-20", today=TODAY)
    assert result.verdict == "uygun_degil"
    assert "4 puan eksik" in _check(result, "puan").message
    assert _check(result, "sinav_yili").status == "uygun_degil"
    assert "38 yaşındasınız" in _check(result, "yas").message


def test_empty_profile_asks_for_missing_info_not_rejects():
    result = evaluate(extract_requirements(ILAN), KpssProfile(), _cv(), today=TODAY)
    assert result.verdict == "kontrol"
    assert {c.key for c in result.checks if c.status == "bilgi_eksik"} >= {"puan", "cinsiyet", "yas"}
    assert _check(result, "egitim").status == "uygun"  # Ana CV'den okundu


def test_missing_score_type_and_ekpss():
    profile = KpssProfile(scores=[{"puan_turu": "P93", "puan": 80}])
    result = evaluate(extract_requirements("KPSSP3 puanı ile alım."), profile, _cv(), today=TODAY)
    assert _check(result, "puan").status == "uygun_degil"
    assert "P93" in _check(result, "puan").message
    ekpss = evaluate(extract_requirements("EKPSS ile engelli memur alımı."), profile, _cv(), today=TODAY)
    assert "EKPSS" in _check(ekpss, "puan").message and ekpss.verdict == "uygun_degil"


def test_higher_education_excluded_and_field_mismatch():
    profile = KpssProfile(scores=[{"puan_turu": "P94", "puan": 75}])
    only_high_school = extract_requirements("KPSSP94. Ortaöğretim mezunu olmak, üst öğrenim mezunu olmamak.")
    result = evaluate(only_high_school, profile, _cv(), today=TODAY)
    assert _check(result, "egitim").status == "uygun_degil"
    assert "üst öğrenim" in _check(result, "egitim").message

    nursing = extract_requirements("KPSSP3. Hemşirelik lisans programından mezun olmak.")
    mismatch = evaluate(nursing, KpssProfile(scores=[{"puan_turu": "P3", "puan": 75}]), _cv(), today=TODAY)
    assert _check(mismatch, "bolum").status == "uygun_degil"
    assert "Hemşirelik" in _check(mismatch, "bolum").message


def test_english_cv_field_matches_turkish_department():
    req = extract_requirements("KPSSP3. Bilgisayar Mühendisliği bölümünden mezun olmak.")
    result = evaluate(req, KpssProfile(), _cv(field="Computer Engineering", degree="B.Sc."), today=TODAY)
    assert _check(result, "bolum").status == "uygun"


def test_residence_height_and_license_checks():
    req = extract_requirements(
        "KPSSP94. Boyu erkeklerde 1.70 m'den kısa olmamak. Konya ili sınırları içinde ikamet etmek. "
        "B sınıfı sürücü belgesine sahip olmak."
    )
    profile = KpssProfile(
        scores=[{"puan_turu": "P94", "puan": 70}], gender="erkek", height_cm=165, residence_city="izmir",
        driving_licenses=["YOK"], military_status="yapildi",
    )
    result = evaluate(req, profile, _cv(), today=TODAY)
    assert _check(result, "boy").status == "uygun_degil"
    assert _check(result, "ikamet").status == "uygun_degil" and "İzmir" in _check(result, "ikamet").message
    assert _check(result, "ehliyet").status == "uygun_degil"
    woman = evaluate(req, profile.model_copy(update={"gender": "kadin"}), _cv(), today=TODAY)
    assert all(check.key != "boy" for check in woman.checks)  # şart yalnızca erkekler için


def test_cv_facts_reads_education_license_and_yds_without_changing_cv():
    cv = BaseCV(
        education=[
            EducationItem(institution="Örnek Lisesi", degree="Lise", end_date="2014"),
            EducationItem(institution="Örnek Üniversitesi", degree="Lisans", field="İşletme", end_date="2019"),
            EducationItem(institution="Örnek Üniversitesi", degree="Yüksek Lisans", field="Finans", end_date="Devam ediyor"),
        ],
        certifications=[CertificationItem(name="B Sınıfı Sürücü Belgesi"), CertificationItem(name="YDS 72,5")],
    )
    before = cv.model_dump()
    facts = cv_facts(cv, TODAY)
    assert facts.education_level == "lisans"
    assert facts.fields == ["İşletme"]
    assert facts.driving_licenses == ["B"]
    assert facts.yds_score == 72.5
    assert any("Devam eden" in note for note in facts.notes)
    assert cv.model_dump() == before


def test_only_kpss_known_asks_to_read_full_posting():
    profile = KpssProfile(scores=[{"puan_turu": "P3", "puan": 80}])
    result = evaluate(extract_requirements("SÖZLEŞMELİ PERSONEL · 2024 KPSS P3"), profile, _cv(), today=TODAY)
    assert result.verdict == "kontrol"
    assert _check(result, "detay").status == "kontrol"


# --------------------------------------------------------------------------- #
# API
# --------------------------------------------------------------------------- #
def _kpss_job(storage, title="SÖZLEŞMELİ PERSONEL ALIMI", description=ILAN, external_id="kk-kpss-1"):
    job = JobPosting(
        source="kariyer_kapisi",
        external_id=external_id,
        title=title,
        company="ÖRNEK BAKANLIĞI",
        description=description,
        apply_url=f"https://kariyerkapisi.gov.tr/IlanDetay?i={external_id}",
        content_hash=sha256_hex(external_id),
        expires_at="2026-12-31",
    )
    storage.insert_job(job)
    return job


def test_profile_roundtrip_and_validation(client):
    initial = client.get("/kpss/profile").json()
    assert initial["profile"]["scores"] == []
    assert "KPSS puanı" in initial["missing"]
    assert initial["cv"]["education_level"]  # demo Ana CV'den

    saved = client.put(
        "/kpss/profile",
        json={"scores": [{"puan_turu": "kpss p3", "puan": 74.25, "yil": 2024}], "gender": "kadin", "birth_date": "1997-03-04"},
    )
    assert saved.status_code == 200, saved.text
    body = saved.json()
    assert body["profile"]["scores"][0]["puan_turu"] == "P3"
    assert body["profile"]["updated_at"]
    assert client.get("/kpss/profile").json()["profile"]["gender"] == "kadin"

    assert client.put("/kpss/profile", json={"birth_date": "04.03.1997"}).status_code == 422
    assert client.put("/kpss/profile", json={"gender": "diger"}).status_code == 422


def test_profile_is_private_per_user(client, admin_user):
    from tests.test_auth_users import _register

    client.put("/kpss/profile", json={"gender": "erkek", "scores": [{"puan_turu": "P3", "puan": 80}]})
    other = _register()
    assert other.get("/kpss/profile").json()["profile"]["scores"] == []


def test_jobs_lists_only_kpss_postings_with_reasons(client, storage):
    kpss_job = _kpss_job(storage)
    client.put(
        "/kpss/profile",
        json={"gender": "erkek", "birth_date": "1995-05-01", "military_status": "yapildi",
              "driving_licenses": ["B"], "scores": [{"puan_turu": "P3", "puan": 80, "yil": 2024}]},
    )
    response = client.get("/kpss/jobs")
    assert response.status_code == 200, response.text
    body = response.json()
    ids = [item["job"]["id"] for item in body["jobs"]]
    assert ids == [kpss_job.id]  # demo ilanlarında KPSS geçmiyor
    item = body["jobs"][0]
    assert item["evaluation"]["verdict"] == "uygun_degil"
    assert any("kadın" in reason for reason in item["evaluation"]["unmet"])
    assert body["counts"]["uygun_degil"] == 1 and body["has_scores"] is True
    assert client.get("/kpss/jobs", params={"verdict": "uygun"}).json()["jobs"] == []


def test_check_endpoint_evaluates_pasted_text(client):
    client.put("/kpss/profile", json={"gender": "erkek"})
    response = client.post(
        "/kpss/check",
        json={"text": "KPSS-2024/5 merkezi yerleştirme. Sadece kadın adaylar tercih edebilecektir. KPSSP3."},
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["requirements"]["merkezi_atama"] is True
    assert result["verdict"] == "uygun_degil"
    assert client.post("/kpss/check", json={"text": "kısa"}).status_code == 422


KK_PAYLOAD = [
    {"guid": "kpss-1", "kurumAdi": "ÖRNEK BAKANLIĞI", "birimAdi": "PERSONEL DAİRESİ",
     "ilanBaslik": "2024 KPSS P3 PUAN SIRALAMASIYLA SÖZLEŞMELİ PERSONEL ALIMI", "ilanTipi": "1",
     "ilanTuru": "Sözleşmeli Personel İlanları", "sonDurumu": "Aktif",
     "basTarih": "2026-12-01T08:00:00", "bitTarih": "2027-01-10T23:59:00", "basvuruLinki": ""},
    {"guid": "genel-2", "kurumAdi": "ÖRNEK BELEDİYESİ", "birimAdi": "",
     "ilanBaslik": "MÜHENDİS ALIM DUYURUSU", "ilanTipi": "2", "ilanTuru": "Duyuru",
     "sonDurumu": "Aktif", "basTarih": "2026-12-01T08:00:00", "bitTarih": "2027-01-20T23:59:00",
     "basvuruLinki": "https://ornek.bel.tr/ilan"},
    {"guid": "gizli-3", "kurumAdi": "ÖRNEK KURUMU", "birimAdi": "",
     "ilanBaslik": "SÖZLEŞMELİ PERSONEL ALIM İLANI", "ilanTipi": "1",
     "ilanTuru": "Sözleşmeli Personel İlanları", "sonDurumu": "Aktif",
     "basTarih": "2026-12-01T08:00:00", "bitTarih": "2027-01-15T23:59:00", "basvuruLinki": ""},
]

#: Kariyer Kapısı ilan detay uçlarının (GetIlanPreviewPublic, GetAltIlanInfoByIlanIdPublic) sentetik yanıtları.
KK_PREVIEW = {
    "kpss-1": {"ilanBaslik": "SÖZLEŞMELİ PERSONEL", "ilanMetni": "[b]Genel şartlar[/b]\n[list][*]Sadece kadın adaylar başvurabilir.[/list]"},
    "genel-2": {"ilanBaslik": "MÜHENDİS", "ilanMetni": "Mülakat ile mühendis alınacaktır."},
    "gizli-3": {"ilanBaslik": "SÖZLEŞMELİ PERSONEL", "ilanMetni": "Başvuru şartları alt ilanlarda belirtilmiştir."},
}
KK_SUBS = {
    "kpss-1": [],
    "genel-2": [{"ilanBaslik": "Mühendis", "unvan": "Mühendis", "ilanMetni": "Lisans mezunu olmak.",
                 "kontenjanList": [{"il": "Konya", "kontenjan": 1}], "degerlemeAsamaList": [{"asamaAdi": "Sözlü sınav", "agirlik": 100}]}],
    "gizli-3": [{"ilanBaslik": "Bilişim Personeli", "unvan": "Programcı",
                 "ilanMetni": "2024 KPSS (B) grubu KPSSP93 puan türünden en az 60 puan almış olmak. Önlisans mezunu olmak.",
                 "kontenjanList": [{"il": "Ankara", "kontenjan": 2}],
                 "degerlemeAsamaList": [{"asamaAdi": "KPSS", "agirlik": 100}]}],
}


def _kk_handler(calls: list):
    import json

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        path = request.url.path
        calls.append((path.rsplit("/", 1)[-1], body.get("searchText", body.get("ilanGuid"))))
        if path.endswith("/SearchIlanPublic"):
            # "KPSS" araması yalnızca başlığında KPSS geçen ilanı, genel arama hepsini döndürür.
            return httpx.Response(200, json=KK_PAYLOAD[:1] if body["searchText"] == "KPSS" else KK_PAYLOAD)
        if path.endswith("/GetIlanPreviewPublic"):
            return httpx.Response(200, json=KK_PREVIEW[body["ilanGuid"]])
        if path.endswith("/GetAltIlanInfoByIlanIdPublic"):
            return httpx.Response(200, json=KK_SUBS[body["ilanGuid"]])
        return httpx.Response(404)

    return handler


def test_collect_reads_details_and_stores_only_kpss_postings(client, storage, monkeypatch):
    from jobmatch.api.dependencies import get_scraper
    from jobmatch.main import app
    from tests.test_scraper import _service

    calls: list = []
    service = _service(storage, monkeypatch, _kk_handler(calls), sources="kariyer_kapisi")
    app.dependency_overrides[get_scraper] = lambda: service
    try:
        before = {job.external_id for job in storage.list_jobs(limit=500)}
        response = client.post("/kpss/collect")
        assert response.status_code == 200, response.text
        result = response.json()
        assert [c for c in calls if c[0] == "SearchIlanPublic"] == [("SearchIlanPublic", "KPSS"), ("SearchIlanPublic", "")]
        assert {c[1] for c in calls if c[0] == "GetIlanPreviewPublic"} == {"kpss-1", "genel-2", "gizli-3"}
        assert result["detailed"] == 3 and result["kpss_found"] == 2 and result["inserted"] == 2
        added = {job.external_id for job in storage.list_jobs(limit=500)} - before
        # KPSS istemeyen belediye ilanı kaydedilmez; listede KPSS geçmeyen ilan detayından bulunur.
        assert added == {"kariyer_kapisi:kpss-1", "kariyer_kapisi:gizli-3"}
        hidden = storage.find_job_by_external("kariyer_kapisi", "kariyer_kapisi:gizli-3")
        assert hidden.query == "kpss"
        assert "Kadro: Bilişim Personeli — Unvan: Programcı" in hidden.description
        assert "Değerleme puanı: KPSS (%100)" in hidden.description

        listed = client.get("/kpss/jobs").json()
        by_id = {item["job"]["external_id"]: item["evaluation"] for item in listed["jobs"]}
        assert set(by_id) == {"kariyer_kapisi:kpss-1", "kariyer_kapisi:gizli-3"}
        assert by_id["kariyer_kapisi:kpss-1"]["requirements"]["gender"] == "kadin"  # detaydaki şart
        assert by_id["kariyer_kapisi:gizli-3"]["requirements"]["score_rules"] == [{"puan_turu": "P93", "min_puan": 60.0}]
        assert listed["last_collect_at"]

        # İkinci çekim: ayrıntısı okunmuş ya da KPSS istemediği görülmüş ilanlar yeniden istenmez.
        calls.clear()
        second = client.post("/kpss/collect").json()
        assert second["detailed"] == 0 and second["inserted"] == 0 and second["already_known"] == 2
        assert all(c[0] == "SearchIlanPublic" for c in calls)
    finally:
        app.dependency_overrides.pop(get_scraper, None)


def test_list_refresh_keeps_detail_enriched_description(storage):
    from jobmatch.sources.api_sources import DETAIL_MARKER

    job = _kpss_job(storage, description="Sözleşmeli Personel İlanları", external_id="kariyer_kapisi:zengin")
    enriched = f"Sözleşmeli Personel İlanları\n{DETAIL_MARKER}\nKPSSP3"
    storage.refresh_job_from_source("kariyer_kapisi", job.external_id, {"description": enriched}, update_description=True)
    _stored, changed = storage.refresh_job_from_source(
        "kariyer_kapisi", job.external_id, {"description": "Sözleşmeli Personel İlanları"}, update_description=True
    )
    assert not changed
    assert storage.get_job(job.id).description == enriched


def test_bbcode_detail_text():
    from jobmatch.sources.api_sources import bbcode_to_text

    text = bbcode_to_text("[b]Genel Şartlar[/b]\r\n[list][*]2024 KPSS P3[*]Sadece kadın adaylar[/list]<br>35 yaşını doldurmamış")
    assert text == "Genel Şartlar\n• 2024 KPSS P3\n• Sadece kadın adaylar\n35 yaşını doldurmamış"


def test_collect_is_safe_when_live_disabled(client, storage):
    before = len(storage.list_jobs(limit=500))
    result = client.post("/kpss/collect").json()
    assert result["live"] is False
    assert result["errors"] and result["inserted"] == 0
    assert len(storage.list_jobs(limit=500)) == before


def test_kpss_jobs_do_not_block_daily_cycle(storage):
    before = storage.undecided_jobs_since("2000-01-01")
    job = _kpss_job(storage, external_id="kk-kpss-gunluk")
    assert storage.undecided_jobs_since("2000-01-01") == before + 1
    with storage._cursor() as cursor:
        cursor.execute("UPDATE job_postings SET query = ? WHERE id = ?", ("kpss", job.id))
    # KPSS sayfasının topladığı ilan "incelenmeyi bekleyen" sayılmaz.
    assert storage.undecided_jobs_since("2000-01-01") == before
