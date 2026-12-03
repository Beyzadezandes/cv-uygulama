"""API tabanlı ilan kaynaklarının ayrıştırıcıları (ağ çağrısı yok)."""
from __future__ import annotations

import pytest

from jobmatch.sources.api_sources import API_SOURCES, get_api_source, html_to_text, matches_query


def test_remotive_parse_maps_fields_and_strips_html():
    payload = {
        "jobs": [
            {
                "id": 1234,
                "url": "https://remotive.com/remote-jobs/software-dev/x-1234",
                "title": "Python Backend Engineer",
                "company_name": "Acme",
                "job_type": "full_time",
                "candidate_required_location": "Worldwide",
                "description": "<p>Build <b>FastAPI</b> services</p>",
            },
            {"id": 2, "title": "", "company_name": "Başlıksız"},
        ]
    }
    jobs = get_api_source("remotive").parse(payload, "python", 10)

    assert len(jobs) == 1  # başlığı olmayan kayıt elenir
    job = jobs[0]
    assert job["external_id"] == "remotive:1234"
    assert job["company"] == "Acme"
    assert job["employment_type"] == "Full Time"
    assert job["description"] == "Build FastAPI services"
    assert job["apply_url"].startswith("https://remotive.com/")
    assert job["content_hash"]


def test_arbeitnow_filters_locally_by_query():
    payload = {
        "data": [
            {"slug": "dev-1", "title": "Backend Developer", "company_name": "Nova", "url": "https://a/1",
             "tags": ["python"], "job_types": ["full time"], "location": "Berlin", "remote": True,
             "description": "<p>Python</p>"},
            {"slug": "cook-2", "title": "Koch", "company_name": "Resto", "url": "https://a/2",
             "tags": [], "job_types": [], "location": "Wien", "remote": False, "description": "Kochen"},
        ]
    }
    source = get_api_source("arbeitnow")
    assert [j["title"] for j in source.parse(payload, "python developer", 10)] == ["Backend Developer"]
    assert len(source.parse(payload, "", 10)) == 2  # boş sorgu hepsini getirir
    assert "Uzaktan" in source.parse(payload, "python", 10)[0]["location"]


def test_remoteok_skips_legal_notice_and_links_to_source_page():
    payload = [
        {"legal": "Lütfen RemoteOK'a bağlantı verin"},
        {"id": "99", "position": "Data Engineer", "company": "Z", "tags": ["python", "sql"],
         "description": "<p>ETL</p>", "url": "https://remoteok.com/remote-jobs/99"},
    ]
    jobs = get_api_source("remoteok").parse(payload, "python", 5)
    assert len(jobs) == 1
    assert jobs[0]["apply_url"] == "https://remoteok.com/remote-jobs/99"


def test_jooble_request_hides_key_and_parse_requires_link():
    source = get_api_source("jooble")
    request = source.build_request("python", "İstanbul", 10, "SECRET")
    assert request["method"] == "POST"
    assert request["json_body"]["location"] == "İstanbul"
    assert "SECRET" not in request["display_url"]
    assert request["secrets"] == ["SECRET"]
    assert source.is_configured("") is False
    assert source.is_configured("SECRET") is True

    payload = {"jobs": [
        {"title": "Yazılım Geliştirici", "link": "https://tr.jooble.org/d/1", "company": "A",
         "location": "İstanbul", "snippet": "<b>Python</b> deneyimi", "id": 1},
        {"title": "Bağlantısız ilan", "link": ""},
    ]}
    jobs = source.parse(payload, "", 10)
    assert [j["title"] for j in jobs] == ["Yazılım Geliştirici"]
    assert jobs[0]["description"] == "Python deneyimi"


@pytest.mark.parametrize("key", sorted(API_SOURCES))
@pytest.mark.parametrize("garbage", [None, "metin", [], {}, 42])
def test_parsers_tolerate_garbage_payloads(key, garbage):
    assert API_SOURCES[key].parse(garbage, "python", 5) == []


def test_content_hash_is_stable_when_description_changes():
    base = {"jobs": [{"id": 7, "url": "https://r/7", "title": "Dev", "company_name": "C", "description": "bir"}]}
    changed = {"jobs": [{"id": 7, "url": "https://r/7", "title": "Dev", "company_name": "C", "description": "iki"}]}
    source = get_api_source("remotive")
    assert source.parse(base, "", 5)[0]["content_hash"] == source.parse(changed, "", 5)[0]["content_hash"]


def test_matches_query_handles_turkish_characters():
    raw = {"title": "Yazılım Geliştirici", "company": "Ağ Çözümleri", "description": ""}
    assert matches_query(raw, "", "yazilim")
    assert not matches_query(raw, "", "muhasebe")
    assert html_to_text("<p>a</p>  <p>b</p>") == "a b"
