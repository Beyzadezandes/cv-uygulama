"""KPSS şartlarını adayın profili ve Referans Ana CV'si ile karşılaştırır.

Her şart için dört sonuçtan biri üretilir:

* ``uygun``        — şart karşılanıyor.
* ``uygun_degil``  — şart karşılanmıyor (ör. ilan yalnızca kadın adaylara açık, aday erkek).
* ``bilgi_eksik``  — profilde gereken bilgi yok (ör. doğum tarihi girilmemiş).
* ``kontrol``      — metin kesin bir karar için yeterli değil; adayın kadroyu kontrol etmesi gerekir.

İlanın KPSS uygunluk puanı (0–100) şöyle hesaplanır:

* Karşılanmayan bir şart varsa puan 0'dır ("Uygun değil").
* Puan şartı karşılanıyor ve asgari puan biliniyorsa: 60 + (puan − asgari) × 2 (en çok 100).
* Asgari puan bilinmiyorsa puanın kendisi (50–100 arasına sıkıştırılır).
* KPSS puanı girilmemişse 50.
* Bilgisi eksik her şart 8, kontrol gerektiren her şart 5 puan düşürür (en az 10).

Ana CV yalnızca okunur; değiştirilmez.
"""
from __future__ import annotations

import re
from datetime import date
from typing import Iterable, List, Optional, Tuple

from jobmatch.core.models import (
    BaseCV,
    KpssCheck,
    KpssCvFacts,
    KpssEvaluation,
    KpssProfile,
    KpssRequirements,
    KpssScore,
)
from jobmatch.kpss.requirements import (
    LEVEL_LABELS,
    LEVEL_RANK,
    describe_levels,
    field_tokens,
    fold,
    province_name,
)

GENDER_LABELS = {"kadin": "Kadın", "erkek": "Erkek"}
MILITARY_LABELS = {
    "yapildi": "Yapıldı",
    "muaf": "Muaf",
    "tecilli": "Tecilli",
    "yapilmadi": "Yapılmadı",
}

#: İngilizce CV'lerdeki bölüm adlarının Türkçe karşılıkları (bölüm eşleştirmesi için).
_FIELD_SYNONYMS = {
    "computer": "bilgisayar",
    "software": "yazilim",
    "electrical": "elektrik",
    "electronics": "elektronik",
    "electronic": "elektronik",
    "industrial": "endustri",
    "mechanical": "makine",
    "civil": "insaat",
    "mathematics": "matematik",
    "math": "matematik",
    "statistics": "istatistik",
    "economics": "iktisat",
    "ekonomi": "iktisat",
    "business": "isletme",
    "administration": "isletme",
    "law": "hukuk",
    "medicine": "tip",
    "nursing": "hemsirelik",
    "physics": "fizik",
    "chemistry": "kimya",
    "chemical": "kimya",
    "biology": "biyoloji",
    "architecture": "mimarlik",
    "accounting": "muhasebe",
    "finance": "finans",
    "psychology": "psikoloji",
    "sociology": "sosyoloji",
    "history": "tarih",
    "environmental": "cevre",
    "food": "gida",
    "agriculture": "ziraat",
    "geological": "jeoloji",
    "geology": "jeoloji",
    "mining": "maden",
    "textile": "tekstil",
    "public": "kamu",
    "international": "uluslararasi",
    "relations": "iliskiler",
    "information": "bilisim",
    "systems": "sistemleri",
    "management": "yonetim",
}


def _tr_number(value: float) -> str:
    text = f"{value:.3f}".rstrip("0").rstrip(".")
    return text.replace(".", ",")


def _canonical_tokens(text: str) -> set:
    return {_FIELD_SYNONYMS.get(token, token) for token in field_tokens(text)}


# --------------------------------------------------------------------------- #
# Ana CV’den okunan bilgiler
# --------------------------------------------------------------------------- #
_LEVEL_HINTS: Tuple[Tuple[str, re.Pattern], ...] = (
    ("doktora", re.compile(r"doktora|ph\.? ?d|doctor")),
    ("yuksek_lisans", re.compile(r"yuksek\s*lisans|master|m\.? ?sc|m\.? ?a\.?(?![a-z])|mba(?![a-z])|m\.? ?eng")),
    ("onlisans", re.compile(r"on\s?lisans|associate|meslek yuksekokul|(?<![a-z])myo(?![a-z])")),
    ("lisans", re.compile(r"(?<![a-z])lisans|bachelor|b\.? ?sc|b\.? ?a\.?(?![a-z])|b\.? ?eng|fakulte|faculty|muhendislig|engineering")),
    # Düzeyi yazmayan üniversite kaydı: önlisans (MYO) yukarıda ayrıldığı için lisans sayılır.
    ("lisans", re.compile(r"universite|university")),
    ("ortaogretim", re.compile(r"(?<![a-z])lise(?![a-z])|lisesi|high school|ortaogretim")),
)
_ONGOING = re.compile(r"devam|halen|present|current|ongoing|hala|sürüyor|suruyor|okuyor")
_LICENSE_IN_CV = re.compile(r"(?<![a-z0-9])(a1|a2|b1|be|c1e|c1|ce|d1e|d1|de|a|b|c|d|f|g|m)\s*(?:sinifi|class)?\s*(?:surucu belgesi|ehliyet|driving licen[cs]e|driver'?s licen[cs]e)")
_YDS_IN_CV = re.compile(r"(?<![a-z])(?:e-?yds|yds|yokdil)[^0-9]{0,20}(\d{2,3}(?:[.,]\d+)?)")


def _education_finished(end_date: str, today: date) -> bool:
    text = fold(end_date or "")
    if _ONGOING.search(text):
        return False
    years = [int(y) for y in re.findall(r"(?<!\d)(19\d{2}|20\d{2})(?!\d)", text)]
    if years and max(years) > today.year:
        return False
    return True


def cv_facts(cv: Optional[BaseCV], today: Optional[date] = None) -> KpssCvFacts:
    """Ana CV’den eğitim düzeyi, bölümler, sürücü belgesi ve YDS puanını okur."""
    facts = KpssCvFacts()
    if cv is None:
        return facts
    today = today or date.today()
    best = 0
    for item in cv.education:
        haystack = fold(" ".join([item.degree, item.field, item.institution, item.description]))
        level = next((name for name, pattern in _LEVEL_HINTS if pattern.search(haystack)), "")
        if not level:
            continue
        label = " · ".join(part for part in (item.institution, item.field or item.degree) if part)
        if not _education_finished(item.end_date, today):
            facts.notes.append(f"Devam eden öğrenim mezuniyet sayılmadı: {label}")
            continue
        if LEVEL_RANK[level] > best:
            best = LEVEL_RANK[level]
            facts.education_level = level  # type: ignore[assignment]
        if level != "ortaogretim":
            name = (item.field or item.degree).strip()
            if name and name not in facts.fields:
                facts.fields.append(name)

    texts = [c.name for c in cv.certifications] + list(cv.skills)
    for text in texts:
        folded = fold(text)
        for match in _LICENSE_IN_CV.finditer(folded):
            code = match.group(1).upper()
            if code not in facts.driving_licenses:
                facts.driving_licenses.append(code)
        yds = _YDS_IN_CV.search(folded)
        if yds and facts.yds_score is None:
            value = float(yds.group(1).replace(",", "."))
            if 0 <= value <= 100:
                facts.yds_score = value
    return facts


def effective_level(profile: KpssProfile, facts: KpssCvFacts) -> str:
    return profile.education_level or facts.education_level


def missing_profile_fields(profile: KpssProfile, facts: KpssCvFacts) -> List[str]:
    """Bazı ilanlarda gereken ama profilde boş olan bilgiler (kullanıcıya hatırlatma)."""
    missing: List[str] = []
    if not profile.scores:
        missing.append("KPSS puanı")
    if not profile.gender:
        missing.append("Cinsiyet")
    if not profile.birth_date:
        missing.append("Doğum tarihi")
    if not effective_level(profile, facts):
        missing.append("Eğitim düzeyi")
    if profile.gender == "erkek" and not profile.military_status:
        missing.append("Askerlik durumu")
    return missing


# --------------------------------------------------------------------------- #
# Tek tek şart kontrolleri
# --------------------------------------------------------------------------- #
def _age_on(birth: date, ref: date) -> int:
    return ref.year - birth.year - ((ref.month, ref.day) < (birth.month, birth.day))


def _birthday(birth: date, age: int) -> date:
    try:
        return birth.replace(year=birth.year + age)
    except ValueError:  # 29 Şubat
        return birth.replace(year=birth.year + age, day=28)


def _parse_date(value: str) -> Optional[date]:
    try:
        return date.fromisoformat((value or "")[:10])
    except ValueError:
        return None


def _scores_by_type(profile: KpssProfile) -> dict:
    result: dict = {}
    for score in profile.scores:
        result.setdefault(score.puan_turu, []).append(score)
    return result


def _check_scores(req: KpssRequirements, profile: KpssProfile, level: str, checks: List[KpssCheck]) -> Tuple[Optional[KpssScore], Optional[float]]:
    """Puan türü, asgari puan ve sınav yılı. Dönen değer: kullanılan puan ve ilgili asgari puan."""
    if not req.requires_kpss:
        return None, None
    rules = [rule for rule in req.score_rules if rule.puan_turu]
    general_min = next((rule.min_puan for rule in req.score_rules if not rule.puan_turu), None)
    evidence = req.evidence.get("puan") or req.evidence.get("puan_turu", "")
    by_type = _scores_by_type(profile)
    is_ekpss = req.exam == "ekpss"

    if rules:
        wanted = [(rule.puan_turu, rule.min_puan if rule.min_puan is not None else general_min) for rule in rules]
        explicit = True
    else:
        # Puan türü yazmıyor: eğitim düzeyine göre olağan tür (lisans P3, önlisans P93, ortaöğretim P94).
        inferred = {"lisans": "P3", "onlisans": "P93", "ortaogretim": "P94"}
        types = [inferred[lv] for lv in req.education_levels if lv in inferred]
        if not types and level in inferred:
            types = [inferred[level]]
        if not types:
            types = [code for code in by_type if code != "EKPSS"]
        wanted = [(code, general_min) for code in types]
        explicit = False

    label_of = lambda code: "EKPSS" if code == "EKPSS" else f"KPSS{code}"  # noqa: E731
    requirement = " veya ".join(
        f"{label_of(code)}{f' ≥ {_tr_number(minimum)}' if minimum is not None else ''}" for code, minimum in wanted
    ) or ("EKPSS puanı" if is_ekpss else "KPSS puanı")
    if not explicit and wanted:
        requirement += " (puan türü ilanda yazmıyor; eğitim düzeyine göre)"

    if not profile.scores:
        checks.append(
            KpssCheck(
                key="puan",
                label="EKPSS puanı" if is_ekpss else "KPSS puanı",
                requirement=requirement,
                status="bilgi_eksik",
                message=(
                    "KPSS puanınızı girmediniz; puan şartı değerlendirilemedi. "
                    "KPSS bilgilerim sayfasından puanınızı ekleyebilirsiniz (isteğe bağlı)."
                ),
                evidence=evidence,
            )
        )
        return None, None

    candidates: List[Tuple[KpssScore, Optional[float]]] = []
    for code, minimum in wanted:
        for score in by_type.get(code, []):
            candidates.append((score, minimum))
    if not candidates:
        have = ", ".join(sorted(by_type)) or "yok"
        if is_ekpss:
            message = "İlan EKPSS (engelli adaylar için) puanı istiyor; profilinizde EKPSS puanı yok."
        else:
            types_text = " veya ".join(label_of(code) for code, _minimum in wanted) or "KPSS"
            message = (
                f"İlan {types_text} puan türünde puan istiyor; profilinizde bu türde puan yok "
                f"(sizde: {have}). Bu türde puanınız varsa KPSS bilgilerinize ekleyin."
            )
        checks.append(
            KpssCheck(
                key="puan",
                label="Puan türü",
                requirement=requirement,
                status="uygun_degil" if explicit or is_ekpss else "kontrol",
                message=message,
                evidence=evidence,
            )
        )
        return None, None

    # Sınav yılı şartını karşılayan puanlar öncelikli.
    def year_ok(score: KpssScore) -> Optional[bool]:
        if not req.exam_years:
            return True
        if score.yil is None:
            return None
        return score.yil in req.exam_years

    passing = [(s, m) for s, m in candidates if (m is None or s.puan >= m)]
    best_pool = [item for item in passing if year_ok(item[0])] or passing or candidates
    score, minimum = max(best_pool, key=lambda item: (item[0].puan - (item[1] or 0), item[0].puan))
    code_label = label_of(score.puan_turu)

    if minimum is not None and score.puan < minimum:
        checks.append(
            KpssCheck(
                key="puan",
                label="Asgari puan",
                requirement=requirement,
                status="uygun_degil",
                message=(
                    f"İlan {code_label} puan türünden en az {_tr_number(minimum)} puan istiyor; "
                    f"puanınız {_tr_number(score.puan)} ({_tr_number(minimum - score.puan)} puan eksik)."
                ),
                evidence=evidence,
            )
        )
    else:
        detail = (
            f"{code_label} puanınız {_tr_number(score.puan)}; asgari şart {_tr_number(minimum)} "
            f"({_tr_number(score.puan - minimum)} puan üzerinde)."
            if minimum is not None
            else f"{code_label} puanınız {_tr_number(score.puan)}; ilanda asgari puan belirtilmemiş "
            "(sıralama puana göre yapılır)."
        )
        checks.append(
            KpssCheck(key="puan", label="KPSS puanı", requirement=requirement, status="uygun", message=detail, evidence=evidence)
        )

    if req.exam_years:
        years = " veya ".join(str(y) for y in req.exam_years)
        ok = year_ok(score)
        if ok is None:
            status, message = "bilgi_eksik", f"İlan {years} yılı sınav puanı istiyor; {code_label} puanınızın sınav yılını girin."
        elif ok:
            status, message = "uygun", f"{code_label} puanınız {score.yil} sınavına ait."
        else:
            status, message = (
                "uygun_degil",
                f"İlan {years} yılı KPSS puanı istiyor; {code_label} puanınız {score.yil} sınavına ait.",
            )
        checks.append(
            KpssCheck(
                key="sinav_yili",
                label="Sınav yılı",
                requirement=f"{years} KPSS",
                status=status,  # type: ignore[arg-type]
                message=message,
                evidence=req.evidence.get("sinav_yili", ""),
            )
        )
    return score, minimum


def _check_gender(req: KpssRequirements, profile: KpssProfile, checks: List[KpssCheck]) -> None:
    evidence = req.evidence.get("cinsiyet", "")
    if req.gender:
        wanted = GENDER_LABELS[req.gender]
        requirement = f"Yalnızca {wanted.lower()} adaylar"
        if not profile.gender:
            status, message = "bilgi_eksik", f"İlan yalnızca {wanted.lower()} adaylara açık; cinsiyet bilginizi girin."
        elif profile.gender == req.gender:
            status, message = "uygun", f"İlan {wanted.lower()} adaylara açık; profilinizle uyumlu."
        else:
            status, message = (
                "uygun_degil",
                f"İlan yalnızca {wanted.lower()} adaylara açık; profilinizdeki cinsiyet: {GENDER_LABELS[profile.gender]}.",
            )
        checks.append(KpssCheck(key="cinsiyet", label="Cinsiyet", requirement=requirement, status=status, message=message, evidence=evidence))  # type: ignore[arg-type]
    elif req.gender_mixed:
        if profile.gender:
            status = "kontrol"
            message = (
                "Kadrolar kadın ve erkek adaylar için ayrı ayrı belirlenmiş; "
                f"{GENDER_LABELS[profile.gender].lower()} adaylara ayrılan kadroya başvurduğunuzdan emin olun."
            )
        else:
            status, message = "bilgi_eksik", "Kadrolar cinsiyete göre ayrılmış; cinsiyet bilginizi girin."
        checks.append(
            KpssCheck(key="cinsiyet", label="Cinsiyet", requirement="Kadın / erkek kadroları ayrı", status=status, message=message, evidence=evidence)  # type: ignore[arg-type]
        )


def _check_age(req: KpssRequirements, profile: KpssProfile, reference: date, checks: List[KpssCheck]) -> None:
    if req.min_age is None and req.max_age is None:
        return
    parts = []
    if req.min_age is not None:
        parts.append(f"{req.min_age} yaşını doldurmuş")
    if req.max_age is not None:
        parts.append(f"{req.max_age} yaşından gün almamış" if req.max_age_inclusive else f"{req.max_age} yaşını doldurmamış")
    requirement = ", ".join(parts)
    evidence = req.evidence.get("yas", "")
    birth = _parse_date(profile.birth_date)
    if birth is None:
        checks.append(
            KpssCheck(key="yas", label="Yaş", requirement=requirement, status="bilgi_eksik",
                      message="İlanda yaş şartı var; doğum tarihinizi girerseniz kontrol edilir.", evidence=evidence)
        )
        return
    age = _age_on(birth, reference)
    when = reference.strftime("%d.%m.%Y")
    problems = []
    if req.min_age is not None and reference < _birthday(birth, req.min_age):
        problems.append(f"en az {req.min_age} yaşında olmanız gerekiyor")
    if req.max_age is not None:
        limit_day = _birthday(birth, req.max_age)
        too_old = reference > limit_day if req.max_age_inclusive else reference >= limit_day
        if too_old:
            problems.append(
                f"{req.max_age} yaşından gün almamış olmanız gerekiyor"
                if req.max_age_inclusive
                else f"{req.max_age} yaşını doldurmamış olmanız gerekiyor"
            )
    if problems:
        checks.append(
            KpssCheck(key="yas", label="Yaş", requirement=requirement, status="uygun_degil",
                      message=f"{when} itibarıyla {age} yaşındasınız; ilan için {' ve '.join(problems)}.", evidence=evidence)
        )
    else:
        checks.append(
            KpssCheck(key="yas", label="Yaş", requirement=requirement, status="uygun",
                      message=f"{when} itibarıyla {age} yaşındasınız; yaş şartını karşılıyorsunuz.", evidence=evidence)
        )


def _check_education(req: KpssRequirements, level: str, from_cv: bool, checks: List[KpssCheck]) -> None:
    if not req.education_levels:
        return
    levels = describe_levels(req.education_levels)
    requirement = f"{levels} mezunu" + (" (puan türünden çıkarıldı)" if req.education_inferred else "")
    if req.higher_education_excluded:
        requirement += "; üst öğrenim mezunları başvuramaz"
    evidence = req.evidence.get("egitim", "") or req.evidence.get("puan_turu", "")
    if req.higher_education_excluded and req.evidence.get("ust_ogrenim"):
        evidence = req.evidence["ust_ogrenim"]
    if not level:
        checks.append(KpssCheck(key="egitim", label="Eğitim düzeyi", requirement=requirement, status="bilgi_eksik",
                                message="Eğitim düzeyiniz bilinmiyor; KPSS bilgilerinize ekleyin veya Ana CV’nize öğrenim bilgisi girin.",
                                evidence=evidence))
        return
    mine = f"{LEVEL_LABELS[level]}{', Ana CV’den' if from_cv else ''}"
    rank = LEVEL_RANK[level]
    allowed = [LEVEL_RANK[lv] for lv in req.education_levels]
    if req.higher_education_excluded:
        ok = rank in allowed
        fail = f"İlan yalnızca {levels.lower()} mezunlarına açık, üst öğrenim mezunları başvuramıyor; eğitim düzeyiniz: {mine}."
    else:
        ok = rank >= min(allowed)
        fail = f"İlan en az {LEVEL_LABELS[req.education_levels[0]].lower()} mezuniyeti istiyor; eğitim düzeyiniz: {mine}."
    status = "uygun" if ok else ("uygun_degil" if not req.education_inferred else "kontrol")
    message = f"Eğitim düzeyiniz ({mine}) şartı karşılıyor." if ok else fail
    checks.append(KpssCheck(key="egitim", label="Eğitim düzeyi", requirement=requirement, status=status, message=message, evidence=evidence))  # type: ignore[arg-type]


def _check_field(req: KpssRequirements, user_fields: List[str], checks: List[KpssCheck]) -> None:
    if not req.fields:
        return
    listed = ", ".join(req.fields[:6]) + (" …" if len(req.fields) > 6 else "")
    evidence = req.evidence.get("bolum", "")
    if not user_fields:
        checks.append(KpssCheck(key="bolum", label="Mezun olunan bölüm", requirement=listed, status="bilgi_eksik",
                                message="İlan belirli bölümlerden mezuniyet istiyor; bölümünüzü KPSS bilgilerinize veya Ana CV’nize ekleyin.",
                                evidence=evidence))
        return
    user_sets = [(name, _canonical_tokens(name)) for name in user_fields]
    best = "uygun_degil"
    for posting_field in req.fields:
        wanted = _canonical_tokens(posting_field)
        if not wanted:
            continue
        for _name, have in user_sets:
            if have and wanted <= have:
                best = "uygun"
                break
            if wanted & have:
                best = "kontrol" if best == "uygun_degil" else best
        if best == "uygun":
            break
    mine = ", ".join(user_fields[:3])
    if best == "uygun":
        message = f"Bölümünüz ({mine}) ilanda sayılan bölümler arasında."
    elif best == "kontrol":
        message = f"Bölümünüz ({mine}) ilandaki bölümlere benziyor ama birebir eşleşmedi; kadro niteliklerini kontrol edin."
    else:
        message = f"İlan şu bölümlerden mezuniyet istiyor: {listed}. Bölümünüz ({mine}) bunlar arasında görünmüyor."
    checks.append(KpssCheck(key="bolum", label="Mezun olunan bölüm", requirement=listed, status=best, message=message, evidence=evidence))  # type: ignore[arg-type]


def _check_military(req: KpssRequirements, profile: KpssProfile, checks: List[KpssCheck]) -> None:
    if not req.military:
        return
    strict = req.military == "yapmis"
    requirement = (
        "Askerliğini yapmış" + (" veya muaf" if req.military_exempt_ok else "") + " olmak (erkek adaylar)"
        if strict
        else "Askerlikle ilişiği olmamak (erkek adaylar)"
    )
    evidence = req.evidence.get("askerlik", "")
    if profile.gender == "kadin":
        checks.append(KpssCheck(key="askerlik", label="Askerlik", requirement=requirement, status="uygun",
                                message="Askerlik şartı yalnızca erkek adaylar için geçerli.", evidence=evidence))
        return
    status_value = profile.military_status
    if not status_value:
        message = "İlanda askerlik şartı var; askerlik durumunuzu girin." if profile.gender == "erkek" else (
            "İlanda erkek adaylar için askerlik şartı var; cinsiyet ve askerlik durumunuzu girin."
        )
        checks.append(KpssCheck(key="askerlik", label="Askerlik", requirement=requirement, status="bilgi_eksik", message=message, evidence=evidence))
        return
    allowed = {"yapildi"} | ({"muaf"} if (not strict or req.military_exempt_ok) else set()) | (set() if strict else {"tecilli", "muaf"})
    label = MILITARY_LABELS[status_value]
    if status_value in allowed:
        checks.append(KpssCheck(key="askerlik", label="Askerlik", requirement=requirement, status="uygun",
                                message=f"Askerlik durumunuz ({label}) şartı karşılıyor.", evidence=evidence))
    else:
        checks.append(KpssCheck(key="askerlik", label="Askerlik", requirement=requirement, status="uygun_degil",
                                message=f"İlan '{requirement}' şartını arıyor; askerlik durumunuz: {label}.", evidence=evidence))


def _check_license(req: KpssRequirements, licenses: List[str], checks: List[KpssCheck]) -> None:
    if not req.driving_licenses:
        return
    anything = req.driving_licenses == ["*"]
    requirement = "Sürücü belgesi" if anything else " veya ".join(req.driving_licenses) + " sınıfı sürücü belgesi"
    wanted = "sürücü belgesi" if anything else requirement
    evidence = req.evidence.get("ehliyet", "")
    if not licenses:
        checks.append(KpssCheck(key="ehliyet", label="Sürücü belgesi", requirement=requirement, status="bilgi_eksik",
                                message=f"İlan {wanted} istiyor; sürücü belgesi bilginizi girin.", evidence=evidence))
        return
    if licenses == ["YOK"]:
        checks.append(KpssCheck(key="ehliyet", label="Sürücü belgesi", requirement=requirement, status="uygun_degil",
                                message=f"İlan {wanted} istiyor; profilinizde sürücü belgesi yok.", evidence=evidence))
        return
    if anything or set(licenses) & set(req.driving_licenses):
        checks.append(KpssCheck(key="ehliyet", label="Sürücü belgesi", requirement=requirement, status="uygun",
                                message=f"Sürücü belgeniz ({', '.join(licenses)}) şartı karşılıyor.", evidence=evidence))
    else:
        checks.append(KpssCheck(key="ehliyet", label="Sürücü belgesi", requirement=requirement, status="kontrol",
                                message=f"İlan {requirement} istiyor; sizdeki sınıf: {', '.join(licenses)}. Belgenizin bu sınıfı kapsayıp kapsamadığını kontrol edin.",
                                evidence=evidence))


def _check_height(req: KpssRequirements, profile: KpssProfile, checks: List[KpssCheck]) -> None:
    if not req.min_height_cm:
        return
    parts = [f"{GENDER_LABELS.get(key, 'herkes')}: {value} cm" if key else f"{value} cm" for key, value in req.min_height_cm.items()]
    requirement = "En az boy — " + ", ".join(parts)
    evidence = req.evidence.get("boy", "")
    if "" in req.min_height_cm:
        needed = req.min_height_cm[""]
    elif profile.gender:
        needed = req.min_height_cm.get(profile.gender)
        if needed is None:
            return  # Şart yalnızca diğer cinsiyet için yazılmış.
    else:
        checks.append(KpssCheck(key="boy", label="Boy", requirement=requirement, status="bilgi_eksik",
                                message="Boy şartı cinsiyete göre değişiyor; cinsiyet bilginizi girin.", evidence=evidence))
        return
    if profile.height_cm is None:
        checks.append(KpssCheck(key="boy", label="Boy", requirement=requirement, status="bilgi_eksik",
                                message=f"İlan en az {needed} cm boy istiyor; boyunuzu girin.", evidence=evidence))
    elif profile.height_cm >= needed:
        checks.append(KpssCheck(key="boy", label="Boy", requirement=requirement, status="uygun",
                                message=f"Boyunuz ({profile.height_cm} cm) şartı karşılıyor.", evidence=evidence))
    else:
        checks.append(KpssCheck(key="boy", label="Boy", requirement=requirement, status="uygun_degil",
                                message=f"İlan en az {needed} cm boy istiyor; boyunuz {profile.height_cm} cm.", evidence=evidence))


def _check_residence(req: KpssRequirements, profile: KpssProfile, checks: List[KpssCheck]) -> None:
    if not req.residence_cities:
        return
    cities = ", ".join(req.residence_cities)
    requirement = f"{cities} ilinde ikamet"
    evidence = req.evidence.get("ikamet", "")
    mine = province_name(profile.residence_city) or profile.residence_city.strip()
    if not mine:
        checks.append(KpssCheck(key="ikamet", label="İkamet", requirement=requirement, status="bilgi_eksik",
                                message=f"İlan {cities} ilinde ikamet şartı arıyor; ikamet ettiğiniz ili girin.", evidence=evidence))
    elif fold(mine) in {fold(city) for city in req.residence_cities}:
        checks.append(KpssCheck(key="ikamet", label="İkamet", requirement=requirement, status="uygun",
                                message=f"{mine} ilinde ikamet ediyorsunuz.", evidence=evidence))
    else:
        checks.append(KpssCheck(key="ikamet", label="İkamet", requirement=requirement, status="uygun_degil",
                                message=f"İlan {cities} ilinde ikamet şartı arıyor; ikamet iliniz: {mine}.", evidence=evidence))


def _check_yds(req: KpssRequirements, score: Optional[float], from_cv: bool, checks: List[KpssCheck]) -> None:
    if req.yds_min is None:
        return
    requirement = f"YDS / YÖKDİL ≥ {_tr_number(req.yds_min)}"
    evidence = req.evidence.get("yds", "")
    source = " (Ana CV’den)" if from_cv else ""
    if score is None:
        checks.append(KpssCheck(key="yds", label="Yabancı dil", requirement=requirement, status="bilgi_eksik",
                                message="İlan yabancı dil puanı istiyor; YDS / YÖKDİL puanınızı girin.", evidence=evidence))
    elif score >= req.yds_min:
        checks.append(KpssCheck(key="yds", label="Yabancı dil", requirement=requirement, status="uygun",
                                message=f"Dil puanınız {_tr_number(score)}{source}; şartı karşılıyor.", evidence=evidence))
    else:
        checks.append(KpssCheck(key="yds", label="Yabancı dil", requirement=requirement, status="uygun_degil",
                                message=f"İlan en az {_tr_number(req.yds_min)} dil puanı istiyor; puanınız {_tr_number(score)}{source}.",
                                evidence=evidence))


# --------------------------------------------------------------------------- #
# Değerlendirme
# --------------------------------------------------------------------------- #
def evaluate(
    req: KpssRequirements,
    profile: KpssProfile,
    cv: Optional[BaseCV] = None,
    *,
    deadline: str = "",
    today: Optional[date] = None,
    facts: Optional[KpssCvFacts] = None,
) -> KpssEvaluation:
    """İlan şartlarını profil + Ana CV ile karşılaştırır ve puanlar.

    ``deadline`` (son başvuru tarihi) verilirse yaş o tarihe göre hesaplanır.
    """
    today = today or date.today()
    facts = facts if facts is not None else cv_facts(cv, today)
    reference = _parse_date(deadline) or today
    level = effective_level(profile, facts)
    user_fields = [profile.graduation_field] if profile.graduation_field.strip() else list(facts.fields)
    licenses = profile.driving_licenses or facts.driving_licenses
    yds = profile.yds_score if profile.yds_score is not None else facts.yds_score

    checks: List[KpssCheck] = []
    used, minimum = _check_scores(req, profile, level, checks)
    _check_gender(req, profile, checks)
    _check_age(req, profile, reference, checks)
    _check_education(req, level, not profile.education_level, checks)
    _check_field(req, user_fields, checks)
    _check_military(req, profile, checks)
    _check_license(req, licenses, checks)
    _check_height(req, profile, checks)
    _check_residence(req, profile, checks)
    _check_yds(req, yds, profile.yds_score is None, checks)

    detailed = [
        check for check in checks
        if check.key not in ("puan", "sinav_yili") and not (check.key == "egitim" and req.education_inferred)
    ]
    if req.requires_kpss and checks and not detailed:
        # Yalnızca KPSS şartı biliniyor: ilanın genel şartları (yaş, öğrenim…) metinde yok.
        checks.append(
            KpssCheck(
                key="detay",
                label="İlan ayrıntıları",
                requirement="Diğer başvuru şartları",
                status="kontrol",
                message="İlan metninde KPSS dışındaki şartlar bulunamadı; ilanın tamamını kurumun sayfasından okuyun.",
            )
        )

    unmet = [check for check in checks if check.status == "uygun_degil"]
    missing = [check for check in checks if check.status == "bilgi_eksik"]
    unclear = [check for check in checks if check.status == "kontrol"]

    if unmet:
        verdict, score = "uygun_degil", 0
        labels = ", ".join(_unique(check.label.lower() for check in unmet))
        summary = f"{len(unmet)} şartı karşılamıyorsunuz: {labels}."
    else:
        if used is not None and minimum is not None:
            base = 60 + min(40.0, (used.puan - minimum) * 2)
        elif used is not None:
            base = max(50.0, min(100.0, used.puan))
        else:
            base = 50.0
        score = int(round(max(10.0, base - 8 * len(missing) - 5 * len(unclear))))
        score = max(0, min(100, score))
        if not checks:
            verdict = "kontrol"
            summary = "İlan metninde başvuru şartı bulunamadı; ilan detayını kurumun sayfasından kontrol edin."
        elif missing or unclear:
            verdict = "kontrol"
            parts = []
            if missing:
                parts.append(f"{len(missing)} şart için bilginiz eksik ({', '.join(_unique(c.label.lower() for c in missing))})")
            if unclear:
                parts.append(f"{len(unclear)} şartı kontrol etmeniz gerekiyor ({', '.join(_unique(c.label.lower() for c in unclear))})")
            summary = "Bilinen şartları karşılıyorsunuz; " + " ve ".join(parts) + "."
        else:
            verdict = "uygun"
            summary = "İlandaki tüm şartları karşılıyorsunuz."
            if used is not None and minimum is not None:
                summary += f" Puanınız asgari şartın {_tr_number(used.puan - minimum)} puan üzerinde."

    return KpssEvaluation(
        verdict=verdict,  # type: ignore[arg-type]
        score=score,
        summary=summary,
        checks=checks,
        unmet=[check.message for check in unmet],
        used_puan_turu=used.puan_turu if used else "",
        used_puan=used.puan if used else None,
        requirements=req,
    )


def _unique(values: Iterable[str]) -> List[str]:
    seen: List[str] = []
    for value in values:
        if value not in seen:
            seen.append(value)
    return seen
