"""Yetenlik taksonomisi ve metin yardımcıları testleri."""
from __future__ import annotations

from skills import canonicalize, extract_skills, extra_tech_terms, skill_names, unsupported_skills
from utils import ascii_fold, jaccard, sha256_hex, token_set, tr_lower


def test_tr_lower_handles_dotted_i():
    assert tr_lower("İSTANBUL") == "istanbul"
    assert tr_lower("IŞKUR") == "ışkur"


def test_ascii_fold_removes_turkish_chars():
    assert ascii_fold("Şişli Güzel Çiçek") == "sisli guzel cicek"


def test_sha256_is_stable():
    assert sha256_hex("abc") == sha256_hex("abc")
    assert sha256_hex("abc") != sha256_hex("abd")


def test_jaccard():
    assert jaccard(["a", "b"], ["b", "c"]) == 1 / 3
    assert jaccard([], ["a"]) == 0.0


def test_token_set_drops_stopwords():
    tokens = token_set("Python ile FastAPI geliştirme")
    assert "python" in tokens
    assert "ile" not in tokens


def test_extract_skills_finds_canonical_names():
    text = "FastAPI ve PostgreSQL ile REST API geliştirdim, Docker kullandım."
    found = set(extract_skills(text))
    assert {"FastAPI", "PostgreSQL", "REST API", "Docker"} <= found


def test_extract_skills_ignores_substring_matches():
    # "java" kelimesi "javascript" içinde geçmemeli
    found = set(extract_skills("JavaScript öğreniyorum"))
    assert "JavaScript" in found
    assert "Java" not in found


def test_canonicalize_maps_aliases():
    assert canonicalize("fastapi") == "FastAPI"
    assert canonicalize("postgres") == "PostgreSQL"
    assert canonicalize("Bilinmeyen Yetenlik") == "Bilinmeyen Yetenlik"


def test_unsupported_skills_detects_hallucination():
    base = "Python ve FastAPI ile backend geliştirdim."
    produced = "Python, FastAPI ve Kubernetes deneyimim var."
    assert unsupported_skills(produced, base) == ["Kubernetes"]


def test_extra_tech_terms():
    terms = extra_tech_terms("NoSQL ve OAuth kullanıyoruz")
    assert "NoSQL" in terms
    assert "OAuth" in terms


def test_skill_names_unique():
    names = skill_names("Python python PYTHON FastAPI")
    assert names.count("Python") == 1
