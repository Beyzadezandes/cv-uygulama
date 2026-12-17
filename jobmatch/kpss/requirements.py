"""İlan / kadro metninden KPSS başvuru şartlarını çıkarır (kural tabanlı).

Kamu ilanlarında (Kariyer Kapısı, kurum duyuruları) ve ÖSYM merkezi atama tercih
kılavuzlarındaki nitelik açıklamalarında geçen kalıplar okunur:

* "KPSSP3 puan türünden en az 70 puan almış olmak", "2024 yılı KPSS (B) grubu"
* "Sadece kadın adaylar başvurabilir", "Erkek olmak"
* "35 yaşını doldurmamış olmak", "18 yaşını tamamlamış olmak"
* "Lisans / önlisans / ortaöğretim mezunu olmak", "üst öğrenim mezunu olmamak"
* "... bölümlerinden mezun olmak"
* "Askerlikle ilişiği olmamak", "B sınıfı sürücü belgesine sahip olmak"
* "Boyu erkeklerde 1.70 m'den kısa olmamak", "Konya ili sınırları içinde ikamet etmek"
* "YDS'den en az 60 puan"

Metin cümlelere bölünür; kalıplar Türkçe harfleri sadeleştirilmiş (ı→i, ş→s…) küçük harfli
metinde aranır, gerekçe olarak özgün cümle saklanır. Belirsiz kalan şartlar çıkarılmaz:
yanlış "uygun değilsiniz" demektense şartı göstermemek tercih edilir.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Dict, Iterable, List, Optional, Tuple

from jobmatch.core.models import KpssRequirements, KpssScoreRule

# --------------------------------------------------------------------------- #
# Metin hazırlığı
# --------------------------------------------------------------------------- #
_ASCII = str.maketrans({"ı": "i", "ş": "s", "ğ": "g", "ü": "u", "ö": "o", "ç": "c", "â": "a", "î": "i", "û": "u"})


def fold(text: str) -> str:
    """Uzunluğu koruyarak Türkçe harfleri sadeleştirir ve küçültür.

    Konumlar özgün metinle birebir aynı kalır; böylece eşleşen bölüm özgün metinden
    (Türkçe harfleriyle) alınabilir.
    """
    out: List[str] = []
    for ch in text or "":
        if ch in ("I", "İ"):
            out.append("i")
            continue
        low = ch.lower()
        if len(low) != 1:
            low = ch
        low = low.translate(_ASCII)
        base = [c for c in unicodedata.normalize("NFKD", low) if not unicodedata.combining(c)]
        out.append(base[0] if len(base) == 1 else low)
    return "".join(out)


#: Cümle sınırları: nokta (sayı içindeki "1.70" hariç), noktalı virgül, satır sonu, madde işaretleri.
_SPLIT = re.compile(r"(?<!\d)\.(?!\d)|\.(?=\s)|[;!?\n\r]+|[•·▪●]|\s[-–]\s(?=\S)")


def segments(text: str) -> List[Tuple[str, str]]:
    """Metni (özgün, sadeleştirilmiş) cümle çiftlerine böler."""
    text = text or ""
    folded = fold(text)
    parts: List[Tuple[str, str]] = []
    start = 0
    for match in _SPLIT.finditer(folded):
        if match.start() > start:
            parts.append((text[start : match.start()], folded[start : match.start()]))
        start = match.end()
    if start < len(text):
        parts.append((text[start:], folded[start:]))
    return [(" ".join(o.split()), " ".join(f.split())) for o, f in parts if f.strip()]


def _evidence(original: str) -> str:
    text = " ".join(original.split())
    return text if len(text) <= 220 else text[:217].rstrip() + "…"


def _number(value: str) -> float:
    return float(value.replace(",", "."))


# --------------------------------------------------------------------------- #
# KPSS gerekli mi?
# --------------------------------------------------------------------------- #
_KPSS = re.compile(r"(?<![a-z])kpss|kamu personel(?:i)? secme sinav")
_EKPSS = re.compile(r"(?<![a-z])ekpss|engelli kamu personel(?:i)? secme")
_MERKEZI = re.compile(r"merkezi (?:atama|yerlestirme)|tercih kilavuz|osym.{0,30}yerlestir")


def requires_kpss(text: str) -> bool:
    """Metin KPSS (veya EKPSS / merkezi atama) puanı gerektiren bir ilana mı ait?"""
    folded = fold(text)
    return bool(_KPSS.search(folded) or _EKPSS.search(folded) or _MERKEZI.search(folded))


# --------------------------------------------------------------------------- #
# Puan türü, asgari puan, sınav yılı
# --------------------------------------------------------------------------- #
_P = r"p\s*-?\s*(\d{1,3})(?!\d)"
#: "KPSSP3", "KPSS P3/P93/P94", "KPSS-P3 veya KPSSP94", "KPSS (B) grubu P3"
_KPSS_TYPES = re.compile(
    r"kpss\s*[-/(]?\s*(?:\(?\s*[ab]\s*\)?\s*(?:grubu\s*)?)?"
    + _P.replace("(\\d{1,3})", "\\d{1,3}")
    + r"(?:\s*(?:[/,]|\bve\b|\bveya\b|\bya da\b)\s*(?:kpss\s*-?\s*)?p\s*-?\s*\d{1,3}(?!\d))*"
)
#: "P3 puan türü", "P93 puanı", "puan türü: KPSSP3"
_BARE_TYPE = re.compile(r"(?<![a-z0-9])" + _P + r"\s*\)?\s*puan|puan turu\s*[:=]?\s*(?:kpss\s*-?\s*)?" + _P)
_TYPE_IN = re.compile(_P)

_NUM = r"(\d{2,3}(?:[.,]\d{1,5})?)"
_MIN_PATTERNS = (
    re.compile(r"(?:en az|asgari|minimum|en dusuk)\s*" + _NUM + r"\s*(?:\([^)]{0,30}\)\s*)?puan"),
    re.compile(_NUM + r"\s*(?:\([^)]{0,30}\)\s*)?(?:puan\s*)?(?:ve|veya)\s*(?:uzeri|uzerinde|daha fazla|daha yuksek)"),
    re.compile(r"puan(?:i|lari)?\s*(?:en az|asgari|minimum)\s*" + _NUM),
    re.compile(r"puan turu(?:nden|ndan)\s*(?:en az\s*)?" + _NUM + r"(?!\s*(?:yas|yil))"),
    re.compile(_NUM + r"\s*(?:\([^)]{0,30}\)\s*)?puan(?:dan|in)?\s*(?:az|asagi|dusuk)\s*olmamak"),
    re.compile(r"(?:taban|baraj)\s*puan(?:i)?\s*[:=]?\s*" + _NUM),
    re.compile(r"puan(?:i|lari)?\s*" + _NUM + r"\s*(?:ve|veya)\s*uzeri"),
)
_YDS = re.compile(r"(?<![a-z])(?:e-?)?yds|yokdil|yabanci dil (?:seviye|bilgisi seviye)")

#: Sınav yılı: "2024 KPSS", "2024 yılı KPSS", "KPSS 2024", "2022 veya 2024 yılında yapılan KPSS"
_YEAR = re.compile(r"(?<![\d./])(20\d{2})(?![\d])")
_PLACEMENT_ID = re.compile(r"kpss\s*-\s*20\d{2}\s*/\s*\d+")


def _puan_turu(number: str) -> str:
    value = int(number)
    return f"P{value}" if 1 <= value <= 130 else ""


def _types_with_pos(folded: str) -> List[Tuple[int, str]]:
    found: List[Tuple[int, str]] = []
    for match in _KPSS_TYPES.finditer(folded):
        for inner in _TYPE_IN.finditer(match.group(0)):
            code = _puan_turu(inner.group(1))
            if code:
                found.append((match.start() + inner.start(), code))
    for match in _BARE_TYPE.finditer(folded):
        number = match.group(1) or match.group(2)
        code = _puan_turu(number) if number else ""
        if code:
            found.append((match.start(), code))
    found.sort()
    return found


def _mins_with_pos(folded: str) -> List[Tuple[int, float]]:
    found: Dict[int, float] = {}
    for pattern in _MIN_PATTERNS:
        for match in pattern.finditer(folded):
            value = _number(match.group(1))
            if 20 <= value <= 120:
                found.setdefault(match.start(1), value)
    return sorted(found.items())


def _extract_scores(segs: List[Tuple[str, str]], req: KpssRequirements) -> None:
    rules: Dict[str, Optional[float]] = {}
    for original, folded in segs:
        is_kpss_segment = bool(_KPSS.search(folded) or _EKPSS.search(folded) or "puan turu" in folded)
        types = _types_with_pos(folded)
        for _pos, code in types:
            rules.setdefault(code, None)
        if types:
            req.evidence.setdefault("puan_turu", _evidence(original))
        # Asgari puan yalnızca KPSS'den söz eden cümlede okunur (YDS puanı karışmasın).
        if not is_kpss_segment or (_YDS.search(folded) and not _KPSS.search(folded)):
            continue
        mins = _mins_with_pos(folded)
        for pos, value in mins:
            before = [code for tpos, code in types if tpos < pos]
            if len(mins) == 1 and len(before) == len(types) and types:
                # "P3, P93 ve P94 puan türlerinden 60 ve üzeri": tek asgari puan hepsine uygulanır.
                targets = [code for _tpos, code in types]
            elif before:
                targets = [before[-1]]
            else:
                targets = [types[0][1]] if len(types) == 1 else [""]
            for code in targets:
                current = rules.get(code)
                rules[code] = value if current is None else min(current, value)
            req.evidence.setdefault("puan", _evidence(original))
    if "" in rules and rules[""] is not None and len(rules) > 1:
        # Puan türü belirtilmeyen asgari puan, türü belli kurallarda eksik olan asgariyi tamamlar.
        general = rules.pop("")
        for code, value in list(rules.items()):
            if value is None:
                rules[code] = general
    req.score_rules = [KpssScoreRule(puan_turu=code, min_puan=value) for code, value in rules.items()]

    years: List[int] = []
    for original, folded in segs:
        if not (_KPSS.search(folded) or _EKPSS.search(folded) or "kamu personel" in folded):
            continue
        cleaned = _PLACEMENT_ID.sub(" ", folded)
        for anchor in re.finditer(r"kpss|kamu personel", cleaned):
            window = cleaned[max(0, anchor.start() - 70) : anchor.end() + 12]
            for match in _YEAR.finditer(window):
                year = int(match.group(1))
                if 2000 <= year <= 2100 and year not in years:
                    years.append(year)
                    req.evidence.setdefault("sinav_yili", _evidence(original))
    req.exam_years = sorted(years)


# --------------------------------------------------------------------------- #
# Cinsiyet
# --------------------------------------------------------------------------- #
_BOTH = re.compile(
    r"(kadin|bayan|erkek)(?:lar)?\s*(?:ve|veya|ya da|/|-|,|&)\s*(kadin|bayan|erkek)"
)
_GENDER_PATTERNS = (
    re.compile(r"(?:sadece|yalnizca|yalniz)\s+(?:[a-z]+\s+){0,2}?(kadin|bayan|erkek)(?![a-z])"),
    re.compile(r"(?<![a-z])(kadin|bayan|erkek)\s+olmak"),
    re.compile(
        r"(?<![a-z])(kadin|bayan|erkek)\s+(?:aday|personel|eleman|memur|isci)(?:lar|ler)?(?:in|a|e|dan|den)?\s+"
        r"(?:basvur(?!amaz)|tercih ed|alin|istihdam|kabul edil(?!me))"
    ),
    re.compile(r"cinsiyet(?:i)?\s*[:=-]?\s*(kadin|bayan|erkek)(?![a-z])"),
)
_GENDER_EXCLUDE = re.compile(
    r"(?<![a-z])(kadin|bayan|erkek)\s+aday(?:lar)?(?:in)?\s+(?:basvuramaz|basvurulari (?:kabul edilmez|kabul edilmeyecek))"
)


def _gender_of(word: str) -> str:
    return "erkek" if word == "erkek" else "kadin"


def _extract_gender(segs: List[Tuple[str, str]], req: KpssRequirements) -> None:
    hits: Dict[str, str] = {}
    for original, folded in segs:
        cleaned = folded
        for match in _BOTH.finditer(folded):
            if _gender_of(match.group(1)) != _gender_of(match.group(2)):
                cleaned = cleaned.replace(match.group(0), " " * len(match.group(0)))
        for pattern in _GENDER_PATTERNS:
            for match in pattern.finditer(cleaned):
                hits.setdefault(_gender_of(match.group(1)), _evidence(original))
        for match in _GENDER_EXCLUDE.finditer(cleaned):
            other = "kadin" if _gender_of(match.group(1)) == "erkek" else "erkek"
            hits.setdefault(other, _evidence(original))
    if len(hits) == 1:
        gender, evidence = next(iter(hits.items()))
        req.gender = gender  # type: ignore[assignment]
        req.evidence["cinsiyet"] = evidence
    elif len(hits) > 1:
        req.gender_mixed = True
        req.evidence["cinsiyet"] = hits["kadin"] if hits["kadin"] == hits["erkek"] else f"{hits['kadin']} / {hits['erkek']}"


# --------------------------------------------------------------------------- #
# Yaş
# --------------------------------------------------------------------------- #
_AGE = r"(\d{2})\s*(?:\([^)]{0,20}\)\s*)?yas"
_MAX_AGE = (
    (re.compile(_AGE + r"(?:ini|indan|ina)?\s*(?:doldurmamis|bitirmemis|tamamlamamis)"), False),
    (re.compile(_AGE + r"(?:indan)?\s*gun almamis"), True),
    (re.compile(_AGE + r"(?:indan)?\s*(?:buyuk olmamak|gecmemis|ustunde olmamak|fazla olmamak)"), True),
    (re.compile(r"en fazla\s*" + _AGE), True),
)
_MIN_AGE = (
    re.compile(_AGE + r"(?:ini|ina)?\s*(?:doldurmus|tamamlamis|bitirmis)"),
    re.compile(_AGE + r"(?:indan)?\s*(?:kucuk olmamak|asagi olmamak)"),
    re.compile(r"en az\s*" + _AGE),
)
_AGE_RANGE = (
    re.compile(r"(\d{2})\s*[-–]\s*(\d{2})\s*yas"),
    re.compile(r"yas\s*(?:siniri|araligi)?\s*[:=]?\s*(\d{2})\s*[-–]\s*(\d{2})"),
)


def _extract_age(segs: List[Tuple[str, str]], req: KpssRequirements) -> None:
    for original, folded in segs:
        if "yas" not in folded:
            continue
        for pattern, inclusive in _MAX_AGE:
            for match in pattern.finditer(folded):
                value = int(match.group(1))
                if 18 <= value <= 70 and (req.max_age is None or value < req.max_age):
                    req.max_age, req.max_age_inclusive = value, inclusive
                    req.evidence["yas"] = _evidence(original)
        for pattern in _MIN_AGE:
            for match in pattern.finditer(folded):
                value = int(match.group(1))
                if 15 <= value <= 40 and (req.min_age is None or value > req.min_age):
                    req.min_age = value
                    req.evidence.setdefault("yas", _evidence(original))
        for pattern in _AGE_RANGE:
            for match in pattern.finditer(folded):
                low, high = int(match.group(1)), int(match.group(2))
                if 15 <= low < high <= 70:
                    if req.min_age is None or low > req.min_age:
                        req.min_age = low
                    if req.max_age is None or high < req.max_age:
                        req.max_age, req.max_age_inclusive = high, True
                    req.evidence.setdefault("yas", _evidence(original))


# --------------------------------------------------------------------------- #
# Eğitim düzeyi ve bölüm
# --------------------------------------------------------------------------- #
LEVEL_RANK = {"ortaogretim": 1, "onlisans": 2, "lisans": 3, "yuksek_lisans": 4, "doktora": 5}
LEVEL_LABELS = {
    "ortaogretim": "Ortaöğretim (lise)",
    "onlisans": "Önlisans",
    "lisans": "Lisans",
    "yuksek_lisans": "Yüksek lisans",
    "doktora": "Doktora",
}
_GRAD = r"(?=[^.]{0,70}?(?:mezun|diploma|derece|duzeyinde ogrenim))"
_LEVEL_PATTERNS = (
    ("doktora", re.compile(r"(?<![a-z])doktora" + _GRAD)),
    ("yuksek_lisans", re.compile(r"yuksek\s*lisans" + _GRAD)),
    ("onlisans", re.compile(r"(?<![a-z])on\s?lisans" + _GRAD)),
    ("onlisans", re.compile(r"(?:meslek yuksekokul\w*|(?<![a-z])myo(?![a-z])|(?:iki|2)\s*yillik)" + _GRAD)),
    ("lisans", re.compile(r"(?<![a-z])(?<!yuksek )(?<!yuksek)(?<!on )lisans" + _GRAD)),
    ("lisans", re.compile(r"fakulte\w*" + _GRAD + r"|(?:dort|4)\s*yillik" + _GRAD)),
    ("ortaogretim", re.compile(r"ortaogretim" + _GRAD + r"|(?<![a-z])lise(?![a-z])" + _GRAD)),
)
_HIGHER_EXCLUDED = re.compile(
    r"(?:bir\s*)?ust\s*(?:ogrenim|egitim)\w*[^.]{0,60}?(?:olmamak|kabul edilme|basvuramaz|gecersiz)"
)

_FIELD_RE = re.compile(
    r"([a-z0-9 ,/()'\-]{3,240}?)\s+(?:bolum|program|anabilim dal)[a-z]*\s+(?:(?:herhangi\s+)?birinden\s+)?mezun"
)
_FIELD_SPLIT = re.compile(r",|/|;|\bveya\b|\bya da\b|\bile\b")
_FIELD_PREFIX = re.compile(
    r"^(?:(?:yurt ?ici|yurt ?disi|veya|ve|ya da|universite\w*|yuksekogretim\s+kurum\w*|fakulte\w*|"
    r"lisans|on\s?lisans|onlisans|dort yillik|iki yillik|4 yillik|2 yillik|ilgili|en az|asagidaki|"
    r"duzeyinde|egitim veren|olmak uzere|mezunu|mezun|olmak)\s+)+"
)
_FIELD_SUFFIX = re.compile(r"(?:\s+(?:lisans|on\s?lisans|onlisans|egitim|ogretim|duzeyinde|duzeyindeki))+$")
#: Bölüm adında anlam taşımayan kelimeler (eşleştirmede yok sayılır).
GENERIC_FIELD_TOKENS = frozenset(
    {
        "muhendisligi", "muhendislik", "bolumu", "bolumleri", "bolum", "programi", "programlari",
        "program", "lisans", "onlisans", "on", "ve", "veya", "ile", "ya", "da", "fakultesi",
        "anabilim", "dali", "dallari", "alani", "alanlari", "department", "engineering", "of",
        "and", "the", "in", "bsc", "msc", "ba", "bs",
    }
)


def field_tokens(text: str) -> set:
    tokens = re.findall(r"[a-z0-9]+", fold(text))
    return {token for token in tokens if len(token) >= 2 and token not in GENERIC_FIELD_TOKENS}


def _extract_education(segs: List[Tuple[str, str]], req: KpssRequirements) -> None:
    levels: List[str] = []
    for original, folded in segs:
        for level, pattern in _LEVEL_PATTERNS:
            if pattern.search(folded) and level not in levels:
                levels.append(level)
                req.evidence.setdefault("egitim", _evidence(original))
        if _HIGHER_EXCLUDED.search(folded):
            req.higher_education_excluded = True
            req.evidence["ust_ogrenim"] = _evidence(original)
    req.education_levels = sorted(levels, key=LEVEL_RANK.get)  # type: ignore[arg-type]

    fields: List[str] = []
    for original, folded in segs:
        for match in _FIELD_RE.finditer(folded):
            start, end = match.span(1)
            phrase_original, phrase_folded = original[start:end], folded[start:end]
            if re.search(r"herhangi|\btum\b|butun|her hangi", phrase_folded):
                fields = []
                req.evidence.pop("bolum", None)
                req.fields = []
                return
            pieces: List[str] = []
            cursor = 0
            for sep in list(_FIELD_SPLIT.finditer(phrase_folded)) + [None]:
                stop = sep.start() if sep else len(phrase_folded)
                piece_folded = phrase_folded[cursor:stop].strip(" ()'-")
                offset = phrase_folded.index(piece_folded, cursor) if piece_folded else cursor
                piece_original = phrase_original[offset : offset + len(piece_folded)]
                prefix = _FIELD_PREFIX.match(piece_folded)
                if prefix:
                    piece_original = piece_original[prefix.end() :]
                    piece_folded = piece_folded[prefix.end() :]
                suffix = _FIELD_SUFFIX.search(piece_folded)
                if suffix:
                    piece_original = piece_original[: suffix.start()]
                    piece_folded = piece_folded[: suffix.start()]
                piece_original = piece_original.strip(" ()'-")
                if piece_folded and field_tokens(piece_folded):
                    if len(piece_folded.split()) > 8:
                        pieces = []
                        break
                    pieces.append(piece_original)
                cursor = sep.end() if sep else stop
            for piece in pieces:
                if piece and piece not in fields:
                    fields.append(piece)
            if pieces:
                req.evidence.setdefault("bolum", _evidence(original))
    req.fields = fields[:20]


# --------------------------------------------------------------------------- #
# Askerlik, sürücü belgesi, boy, ikamet, YDS
# --------------------------------------------------------------------------- #
_MIL_STRICT = re.compile(r"askerlig\w*\s*(?:hizmetini\s*)?(?:yapmis|tamamlamis)|askerlik hizmetini\s*(?:yapmis|tamamlamis)|terhis olmus")
_MIL_LOOSE = re.compile(r"askerlik\w*\s*(?:ile\s*)?(?:ilisig|iliskis|ilgis)\w*\s*(?:olmamak|bulunmamak)")

_LICENSE_CLASSES = r"a1|a2|b1|be|c1e|c1|ce|d1e|d1|de|a|b|c|d|f|g|m"
_LICENSE = re.compile(
    r"((?:(?<![a-z0-9])(?:" + _LICENSE_CLASSES + r")(?![a-z0-9])\s*(?:,|/|\bveya\b|\bya da\b|\bve\b)?\s*)+)"
    r"(?:\s*\(?\s*yeni\s*\)?)?\s*sinif\w*\s*(?:surucu belge|ehliyet)"
)
_LICENSE_ANY = re.compile(r"surucu belgesi\w*\s*(?:sahibi|sahip)|ehliyet\w*\s*(?:sahibi|sahip)")

_HEIGHT_WORD = re.compile(r"(?<![a-z])boy(?:u|lari|larinin|unun)?(?![a-z])")
_HEIGHT_VALUE = re.compile(r"(?<![\d.,])(1[.,]\d{2}|1\d{2})(?![\d])\s*(?:m(?![a-z])|metre|cm|santim)?")

PROVINCES = (
    "Adana", "Adıyaman", "Afyonkarahisar", "Ağrı", "Amasya", "Ankara", "Antalya", "Artvin", "Aydın",
    "Balıkesir", "Bilecik", "Bingöl", "Bitlis", "Bolu", "Burdur", "Bursa", "Çanakkale", "Çankırı",
    "Çorum", "Denizli", "Diyarbakır", "Edirne", "Elazığ", "Erzincan", "Erzurum", "Eskişehir",
    "Gaziantep", "Giresun", "Gümüşhane", "Hakkari", "Hatay", "Isparta", "Mersin", "İstanbul",
    "İzmir", "Kars", "Kastamonu", "Kayseri", "Kırklareli", "Kırşehir", "Kocaeli", "Konya",
    "Kütahya", "Malatya", "Manisa", "Kahramanmaraş", "Mardin", "Muğla", "Muş", "Nevşehir", "Niğde",
    "Ordu", "Rize", "Sakarya", "Samsun", "Siirt", "Sinop", "Sivas", "Tekirdağ", "Tokat", "Trabzon",
    "Tunceli", "Şanlıurfa", "Uşak", "Van", "Yozgat", "Zonguldak", "Aksaray", "Bayburt", "Karaman",
    "Kırıkkale", "Batman", "Şırnak", "Bartın", "Ardahan", "Iğdır", "Yalova", "Karabük", "Kilis",
    "Osmaniye", "Düzce",
)
_PROVINCE_BY_FOLD = {fold(name): name for name in PROVINCES}
_PROVINCE_RE = re.compile(
    r"(?<![a-z])(" + "|".join(sorted((re.escape(k) for k in _PROVINCE_BY_FOLD), key=len, reverse=True)) + r")(?![a-z])"
)
_RESIDENCE = re.compile(r"ikamet\w*\s*(?:ediyor|etmek|etmekte|eden|olmak|belgesi ile)|nufus(?:un)?a kayitli")

_YDS_LEVELS = {"a": 90.0, "b": 80.0, "c": 70.0, "d": 60.0, "e": 50.0}


def province_name(text: str) -> str:
    """Serbest metindeki il adını kanonik yazımıyla döndürür ("izmir" → "İzmir")."""
    match = _PROVINCE_RE.search(fold(text))
    return _PROVINCE_BY_FOLD[match.group(1)] if match else ""


def _extract_misc(segs: List[Tuple[str, str]], req: KpssRequirements) -> None:
    for original, folded in segs:
        # Askerlik
        if "askerl" in folded:
            if _MIL_STRICT.search(folded):
                req.military = "yapmis"
                req.military_exempt_ok = "muaf" in folded
                req.evidence["askerlik"] = _evidence(original)
            elif _MIL_LOOSE.search(folded) and req.military != "yapmis":
                req.military = "iliski_yok"
                req.evidence["askerlik"] = _evidence(original)

        # Sürücü belgesi
        if "surucu belge" in folded or "ehliyet" in folded:
            found = False
            for match in _LICENSE.finditer(folded):
                for code in re.findall(r"(?<![a-z0-9])(" + _LICENSE_CLASSES + r")(?![a-z0-9])", match.group(1)):
                    code = code.upper()
                    if code not in req.driving_licenses:
                        req.driving_licenses.append(code)
                        found = True
            if not found and _LICENSE_ANY.search(folded) and not req.driving_licenses:
                req.driving_licenses = ["*"]
                found = True
            if found:
                req.evidence.setdefault("ehliyet", _evidence(original))

        # Boy
        if _HEIGHT_WORD.search(folded):
            for match in _HEIGHT_VALUE.finditer(folded):
                raw = match.group(1).replace(",", ".")
                cm = int(round(float(raw) * 100)) if "." in raw else int(raw)
                if not 140 <= cm <= 210:
                    continue
                before = folded[max(0, match.start() - 40) : match.start()]
                gender_hits = [(m.start(), m.group(1)) for m in re.finditer(r"(erkek|kadin|bayan)", before)]
                key = _gender_of(gender_hits[-1][1]) if gender_hits else ""
                if key not in req.min_height_cm:
                    req.min_height_cm[key] = cm
                    req.evidence.setdefault("boy", _evidence(original))

        # İkamet
        if _RESIDENCE.search(folded):
            for match in _PROVINCE_RE.finditer(folded):
                name = _PROVINCE_BY_FOLD[match.group(1)]
                if name not in req.residence_cities:
                    req.residence_cities.append(name)
                    req.evidence.setdefault("ikamet", _evidence(original))

        # YDS
        if _YDS.search(folded):
            value: Optional[float] = None
            for pattern in _MIN_PATTERNS[:3]:
                match = pattern.search(folded)
                if match:
                    candidate = _number(match.group(1))
                    if 30 <= candidate <= 100:
                        value = candidate
                        break
            if value is None:
                level = re.search(r"\(?\s*([a-e])\s*\)?\s*(?:duzey|seviye)", folded)
                if level:
                    value = _YDS_LEVELS[level.group(1)]
            if value is not None and (req.yds_min is None or value < req.yds_min):
                req.yds_min = value
                req.evidence["yds"] = _evidence(original)


# --------------------------------------------------------------------------- #
# Dışa açık giriş noktası
# --------------------------------------------------------------------------- #
def _infer_level(code: str) -> str:
    if code == "P93":
        return "onlisans"
    if code == "P94":
        return "ortaogretim"
    return "lisans"


def extract_requirements(*parts: str) -> KpssRequirements:
    """Başlık, açıklama vb. metin parçalarından şartları çıkarır."""
    text = "\n".join(part for part in parts if part)
    segs = segments(text)
    folded_all = " ".join(f for _o, f in segs)
    req = KpssRequirements()
    if _EKPSS.search(folded_all):
        req.exam = "ekpss"
    elif _KPSS.search(folded_all):
        req.exam = "kpss"
    req.merkezi_atama = bool(_MERKEZI.search(folded_all))
    _extract_scores(segs, req)
    if req.exam == "ekpss":
        # EKPSS ilanında puan türü "EKPSS"tir; KPSS puan türleri (P3…) aynı ilanda geçse de kullanılmaz.
        mins = [rule.min_puan for rule in req.score_rules if rule.min_puan is not None]
        req.score_rules = [KpssScoreRule(puan_turu="EKPSS", min_puan=min(mins) if mins else None)]
    req.requires_kpss = bool(req.exam or req.merkezi_atama or req.score_rules)
    if req.requires_kpss and not req.exam:
        req.exam = "kpss"
    _extract_gender(segs, req)
    _extract_age(segs, req)
    _extract_education(segs, req)
    if not req.education_levels:
        inferred = sorted(
            {_infer_level(rule.puan_turu) for rule in req.score_rules if rule.puan_turu.startswith("P")},
            key=LEVEL_RANK.get,
        )
        if inferred:
            req.education_levels = inferred  # type: ignore[assignment]
            req.education_inferred = True
    _extract_misc(segs, req)
    return req


def describe_levels(levels: Iterable[str]) -> str:
    names = [LEVEL_LABELS.get(level, level) for level in levels]
    if len(names) <= 1:
        return names[0] if names else ""
    return ", ".join(names[:-1]) + " veya " + names[-1]
