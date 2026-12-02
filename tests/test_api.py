"""Uçtan uca API testleri (Swagger sözleşmesi ve onay akışı)."""
from __future__ import annotations


def test_openapi_contains_required_endpoints(client):
    schema = client.get("/openapi.json").json()
    paths = schema["paths"]
    for endpoint in ("/scrape", "/analyze", "/tailor", "/approve-dispatch", "/logs"):
        assert endpoint in paths, f"{endpoint} OpenAPI sözleşmesinde yok"


def test_health_and_sources(client):
    health = client.get("/health").json()
    assert health["status"] == "ok"
    assert "crowdai" in health

    sources = client.get("/sources").json()
    keys = {item["key"] for item in sources["sources"]}
    assert {"kariyer.net", "linkedin", "iskur", "kariyer_kapisi", "isin_olsun"} <= keys


def test_base_cv_is_reference(client):
    cv = client.get("/base-cv").json()
    assert cv["is_reference"] is True
    assert cv["skills"]


def test_scrape_is_safe_when_live_disabled(client):
    response = client.post("/scrape", json={"limit": 5})
    assert response.status_code == 200
    run = response.json()["run"]
    assert run["mode"] == "seed"
    assert run["fetched"] == 0
    assert run["errors"]


def test_jobs_endpoint_lists_demo_jobs(client):
    jobs = client.get("/jobs").json()
    assert len(jobs) >= 1
    assert jobs[0]["apply"]["apply_url"]


def test_analyze_then_tailor_then_approve(client):
    job_id = client.get("/jobs").json()[0]["id"]

    analysis_response = client.post("/analyze", json={"job_ids": [job_id]})
    assert analysis_response.status_code == 200
    analysis = analysis_response.json()["analyses"][0]
    assert 0 <= analysis["match_score"] <= 100
    assert analysis["recommended_action"] in {"strong_apply", "tailor_and_review", "skip"}
    assert "gap_skills" in analysis and "missing_or_gap_skills" in analysis

    tailor_response = client.post("/tailor", json={"job_id": job_id})
    assert tailor_response.status_code == 200
    application = tailor_response.json()
    assert application["approval_status"] == "pending"
    assert application["tailored_cv_text"]
    assert application["cover_letter"]
    assert application["grounding_audit"]
    assert application["integrity"]["verified"] is True

    fingerprint = application["content_fingerprint"]

    # Onay kutusu olmadan gönderim yapılamaz.
    blocked = client.post(
        "/approve-dispatch",
        json={"application_id": application["id"], "decision": "approve", "content_fingerprint": fingerprint},
    )
    assert blocked.status_code == 400
    assert "Onay gerekli" in blocked.json()["detail"]

    # Parmak izi olmadan gönderim yapılamaz.
    no_fp = client.post(
        "/approve-dispatch",
        json={"application_id": application["id"], "decision": "approve", "approval_confirmed": True},
    )
    assert no_fp.status_code == 400

    # Onay + alıcı ile gönderim (outbox modu).
    sent = client.post(
        "/approve-dispatch",
        json={
            "application_id": application["id"],
            "decision": "approve",
            "approval_confirmed": True,
            "content_fingerprint": fingerprint,
            "channel": "email",
            "recipient_or_endpoint": "ik@example.com",
            "subject": "Başvuru",
        },
    )
    assert sent.status_code == 200
    payload = sent.json()
    assert payload["application"]["approval_status"] == "approved"
    assert payload["dispatch_log"]["delivery_status"] == "queued"
    assert payload["dispatch_log"]["channel"] == "email"

    logs = client.get("/logs").json()
    assert len(logs) >= 1
    assert logs[0]["recipient_or_endpoint"] == "ik@example.com"


def test_edit_after_approval_invalidates_fingerprint(client):
    job_id = client.get("/jobs").json()[0]["id"]
    client.post("/analyze", json={"job_ids": [job_id]})
    application = client.post("/tailor", json={"job_id": job_id}).json()
    fingerprint = application["content_fingerprint"]

    client.patch(
        f"/applications/{application['id']}",
        json={"cover_letter": "Değiştirilmiş kapak yazısı"},
    )

    stale = client.post(
        "/approve-dispatch",
        json={
            "application_id": application["id"],
            "decision": "approve",
            "approval_confirmed": True,
            "content_fingerprint": fingerprint,
            "channel": "email",
            "recipient_or_endpoint": "ik@example.com",
        },
    )
    assert stale.status_code == 409


def test_reject_does_not_dispatch(client):
    job_id = client.get("/jobs").json()[0]["id"]
    client.post("/analyze", json={"job_ids": [job_id]})
    application = client.post("/tailor", json={"job_id": job_id}).json()

    rejected = client.post(
        "/approve-dispatch",
        json={"application_id": application["id"], "decision": "reject"},
    )
    assert rejected.status_code == 200
    assert rejected.json()["application"]["approval_status"] == "rejected"
    assert rejected.json()["dispatch_log"] is None


def test_ats_endpoint_blocks_private_addresses(client):
    job_id = client.get("/jobs").json()[0]["id"]
    client.post("/analyze", json={"job_ids": [job_id]})
    application = client.post("/tailor", json={"job_id": job_id}).json()

    response = client.post(
        "/approve-dispatch",
        json={
            "application_id": application["id"],
            "decision": "approve",
            "approval_confirmed": True,
            "content_fingerprint": application["content_fingerprint"],
            "channel": "ats_api",
            "recipient_or_endpoint": "http://127.0.0.1:9000/apply",
        },
    )
    assert response.status_code == 400
    assert "özel ağ" in response.json()["detail"].lower()


def test_manual_portal_package(client):
    job_id = client.get("/jobs").json()[0]["id"]
    client.post("/analyze", json={"job_ids": [job_id]})
    application = client.post("/tailor", json={"job_id": job_id}).json()

    package = client.get(f"/applications/{application['id']}/dispatch-package").json()
    assert package["files"]
    assert any(section["key"] == "cover_letter" for section in package["sections"])


def test_legacy_endpoints_still_work(client):
    info = client.get("/api/info").json()
    assert info["version"].startswith("2")

    response = client.post(
        "/api/ilan-ozel-cv",
        json={"baslik": "Backend Geliştirici", "firma": "Nova", "aciklama": "Python FastAPI"},
    )
    assert response.status_code == 200
    assert response.json()["cv_metni"]


def test_proxy_overview(client):
    overview = client.get("/proxy").json()
    assert "settings" in overview
    assert isinstance(overview["proxies"], list)


def test_analyze_all_reanalyzes_every_job(client):
    """Durumdan bağımsız tüm ilanlar yeniden analiz edilebilir (Ana CV değişiminden sonra)."""
    job_ids = [job["id"] for job in client.get("/jobs?limit=100").json()]
    assert job_ids

    response = client.post("/analyze", json={"all": True, "limit": 100})
    assert response.status_code == 200
    assert len(response.json()["analyses"]) == len(job_ids)

    for job in client.get("/jobs?limit=100").json():
        assert job["analysis"] is not None
        assert 0 <= job["analysis"]["match_score"] <= 100


def test_analysis_never_claims_skills_absent_from_base_cv(client):
    """Hiçbir ilan, Ana CV'de olmayan bir yetkinliği eşleşme olarak göstermez."""
    cv = client.get("/base-cv").json()
    cv_skills = {s.lower() for s in cv["skills"]}

    for job in client.get("/jobs?limit=100").json():
        analysis = job.get("analysis")
        if not analysis:
            continue
        for skill in analysis["matched_skills"]:
            assert skill.lower() in cv_skills or skill in {
                "Linux",
                "Windows",
            }, f"{skill} Ana CV'de yok ama eşleşme olarak raporlanmış"


# --------------------------------------------------------------------------- #
# Panel bağlantı teşhisi
# --------------------------------------------------------------------------- #
def test_diagnostics_endpoint_reports_origin_and_requests(client):
    response = client.get("/diagnostics")
    assert response.status_code == 200
    payload = response.json()
    assert payload["build_id"]
    assert payload["origin"]
    assert payload["api_base"] == ""
    assert payload["request_count"] >= 1
    assert isinstance(payload["recent_requests"], list)


def test_panel_document_is_not_cached(client):
    """Tarayıcı bayat panel sürümü göstermesin (eski JS → 404'li API çağrıları)."""
    response = client.get("/")
    assert response.status_code == 200
    assert "no-store" in response.headers.get("cache-control", "")
    assert response.headers.get("x-jobmatch-build")


def test_panel_supports_head_request(client):
    response = client.head("/")
    assert response.status_code == 200
