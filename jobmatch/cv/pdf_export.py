"""İlana özel CV metnini ATS uyumlu PDF'e çevirir (fpdf2, gömülü TrueType yazı tipi).

Kaynak, başvurunun ``tailored_cv_text`` alanıdır: Stüdyo'da yapılan düzenlemeler
PDF'e aynen yansır. Düzen tek sütunludur; tablo, görsel ve metin kutusu
kullanılmaz, böylece ATS sistemleri metni sırasıyla okuyabilir. Türkçe karakterler
için sistemdeki Unicode bir TrueType yazı tipi gömülür (Arial / DejaVu / Liberation...).
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple


class PdfRenderError(RuntimeError):
    """PDF üretilemedi (yazı tipi yok, boş içerik vb.)."""


# Bölüm başlıkları: tailoring._render_cv_text çıktısı (TR) ve olası İngilizce karşılıklar.
_SECTIONS: Dict[str, Tuple[str, str]] = {
    "ÖZET": ("PROFESYONEL ÖZET", "PROFESSIONAL SUMMARY"),
    "PROFESYONEL ÖZET": ("PROFESYONEL ÖZET", "PROFESSIONAL SUMMARY"),
    "SUMMARY": ("PROFESYONEL ÖZET", "PROFESSIONAL SUMMARY"),
    "PROFESSIONAL SUMMARY": ("PROFESYONEL ÖZET", "PROFESSIONAL SUMMARY"),
    "DENEYİM": ("İŞ DENEYİMİ", "WORK EXPERIENCE"),
    "İŞ DENEYİMİ": ("İŞ DENEYİMİ", "WORK EXPERIENCE"),
    "EXPERIENCE": ("İŞ DENEYİMİ", "WORK EXPERIENCE"),
    "WORK EXPERIENCE": ("İŞ DENEYİMİ", "WORK EXPERIENCE"),
    "PROJELER": ("PROJELER", "PROJECTS"),
    "PROJECTS": ("PROJELER", "PROJECTS"),
    "EĞİTİM": ("EĞİTİM", "EDUCATION"),
    "EDUCATION": ("EĞİTİM", "EDUCATION"),
    "YETKİNLİKLER": ("TEKNİK YETKİNLİKLER", "TECHNICAL SKILLS"),
    "TEKNİK YETKİNLİKLER": ("TEKNİK YETKİNLİKLER", "TECHNICAL SKILLS"),
    "BECERİLER": ("TEKNİK YETKİNLİKLER", "TECHNICAL SKILLS"),
    "SKILLS": ("TEKNİK YETKİNLİKLER", "TECHNICAL SKILLS"),
    "TECHNICAL SKILLS": ("TEKNİK YETKİNLİKLER", "TECHNICAL SKILLS"),
    "SERTİFİKALAR": ("SERTİFİKALAR", "CERTIFICATES"),
    "CERTIFICATES": ("SERTİFİKALAR", "CERTIFICATES"),
    "CERTIFICATIONS": ("SERTİFİKALAR", "CERTIFICATES"),
    "DİLLER": ("DİLLER", "LANGUAGES"),
    "LANGUAGES": ("DİLLER", "LANGUAGES"),
    "GÖNÜLLÜLÜK & ETKİNLİKLER": ("GÖNÜLLÜLÜK & ETKİNLİKLER", "VOLUNTEERING & ACTIVITIES"),
    "VOLUNTEERING & ACTIVITIES": ("GÖNÜLLÜLÜK & ETKİNLİKLER", "VOLUNTEERING & ACTIVITIES"),
}
_ENTRY_SECTIONS = {"İŞ DENEYİMİ", "PROJELER", "EĞİTİM", "WORK EXPERIENCE", "PROJECTS", "EDUCATION"}
_PERIOD_RE = re.compile(r"^(?P<head>.*?)\s*\((?P<period>[^()]*\d[^()]*)\)\s*$")
_EN_WORDS = {"Günümüz": "Present", "Halen": "Present", "Devam ediyor": "Present"}

# Unicode TrueType adayları: (normal, kalın, italik). İlk bulunan kullanılır.
_FONT_CANDIDATES: List[Tuple[str, str, str]] = [
    ("arial.ttf", "arialbd.ttf", "ariali.ttf"),
    ("calibri.ttf", "calibrib.ttf", "calibrii.ttf"),
    ("segoeui.ttf", "segoeuib.ttf", "segoeuii.ttf"),
    ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf", "DejaVuSans-Oblique.ttf"),
    ("LiberationSans-Regular.ttf", "LiberationSans-Bold.ttf", "LiberationSans-Italic.ttf"),
    ("NotoSans-Regular.ttf", "NotoSans-Bold.ttf", "NotoSans-Italic.ttf"),
    ("Arial.ttf", "Arial Bold.ttf", "Arial Italic.ttf"),
]

ACCENT = (76, 29, 149)  # koyu mor — yazdırmada da okunur
TEXT = (20, 20, 28)
MUTED = (90, 90, 105)


def _font_dirs() -> List[Path]:
    dirs: List[Path] = []
    custom = os.getenv("CV_PDF_FONT_DIR")
    if custom:
        dirs.append(Path(custom))
    if sys.platform.startswith("win"):
        dirs.append(Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts")
        local = os.environ.get("LOCALAPPDATA")
        if local:
            dirs.append(Path(local) / "Microsoft" / "Windows" / "Fonts")
    elif sys.platform == "darwin":
        dirs += [Path("/System/Library/Fonts/Supplemental"), Path("/Library/Fonts"), Path.home() / "Library/Fonts"]
    dirs += [
        Path("/usr/share/fonts/truetype/dejavu"),
        Path("/usr/share/fonts/dejavu"),
        Path("/usr/share/fonts/TTF"),
        Path("/usr/share/fonts/truetype/liberation"),
        Path("/usr/share/fonts/liberation"),
        Path("/usr/share/fonts/truetype/noto"),
        Path("/usr/share/fonts/noto"),
    ]
    return dirs


def find_fonts() -> Dict[str, Path]:
    """Türkçe karakterleri içeren bir TrueType ailesi bulur: {"": normal, "B": kalın, "I": italik}."""
    explicit = os.getenv("CV_PDF_FONT")
    if explicit and Path(explicit).is_file():
        regular = Path(explicit)
        bold = Path(os.getenv("CV_PDF_FONT_BOLD", "")) if os.getenv("CV_PDF_FONT_BOLD") else regular
        return {"": regular, "B": bold if bold.is_file() else regular, "I": regular}
    dirs = [d for d in _font_dirs() if d.is_dir()]
    for regular_name, bold_name, italic_name in _FONT_CANDIDATES:
        for directory in dirs:
            regular = directory / regular_name
            if regular.is_file():
                bold, italic = directory / bold_name, directory / italic_name
                return {
                    "": regular,
                    "B": bold if bold.is_file() else regular,
                    "I": italic if italic.is_file() else regular,
                }
    raise PdfRenderError(
        "Türkçe karakter destekli yazı tipi bulunamadı (Arial, Calibri, DejaVu Sans...). "
        "CV_PDF_FONT ortam değişkeniyle bir .ttf dosyası belirtin."
    )


def _clean(text: str) -> str:
    text = text.replace("\t", "    ").replace("\u00a0", " ")
    # Yazı tipinde bulunmayan emoji vb. BMP dışı ve kontrol karakterleri atılır.
    return "".join(ch for ch in text if (ch >= " " or ch == "\n") and ord(ch) <= 0xFFFF)


def _section_key(line: str) -> Optional[Tuple[str, str]]:
    plain = re.sub(r"\s+", " ", line.strip().rstrip(":"))
    if len(plain) > 30:
        return None
    turkish_upper = plain.replace("i", "İ").replace("ı", "I").upper()
    return _SECTIONS.get(turkish_upper) or _SECTIONS.get(plain.upper())


def _parse(text: str) -> Tuple[List[str], List[Tuple[Tuple[str, str], List[str]]]]:
    """Metni üst bilgi satırları ve (başlık, satırlar) bölümlerine ayırır."""
    header: List[str] = []
    sections: List[Tuple[Tuple[str, str], List[str]]] = []
    for raw in text.splitlines():
        line = raw.rstrip()
        key = _section_key(line) if line.strip() else None
        if key:
            sections.append((key, []))
        elif sections:
            sections[-1][1].append(line)
        elif line.strip():
            header.append(line.strip())
    return header, sections


def render_cv_pdf(text: str, language: str = "tr", title: str = "", author: str = "") -> bytes:
    """ATS uyumlu tek sütunlu PDF üretir ve baytlarını döndürür."""
    from fpdf import FPDF
    from fpdf.enums import XPos, YPos

    text = _clean(text or "").strip()
    if not text:
        raise PdfRenderError("CV metni boş; PDF üretilemez.")
    english = language == "en"
    if english:
        for tr_word, en_word in _EN_WORDS.items():
            text = text.replace(tr_word, en_word)
    header, sections = _parse(text)
    fonts = find_fonts()

    class _Pdf(FPDF):
        def footer(self) -> None:  # noqa: D401 - fpdf kancası
            if self.pages_count > 1 or self.page_no() > 1:
                self.set_y(-12)
                self.set_font("Body", "", 8)
                self.set_text_color(*MUTED)
                self.cell(0, 5, f"{self.page_no()} / {{nb}}", align="R")

    pdf = _Pdf(orientation="P", unit="mm", format="A4")
    for style, path in fonts.items():
        pdf.add_font("Body", style, str(path))
    pdf.alias_nb_pages()
    pdf.set_margins(18, 16, 18)
    pdf.set_auto_page_break(auto=True, margin=16)
    pdf.set_title(title or "CV")
    if author:
        pdf.set_author(author)
    pdf.set_creator("JobMatch")
    pdf.set_lang("en-US" if english else "tr-TR")
    pdf.add_page()
    width = pdf.w - pdf.l_margin - pdf.r_margin

    def para(value: str, size: float = 10, style: str = "", color=TEXT, height: float = 5.0, indent: float = 0) -> None:
        pdf.set_font("Body", style, size)
        pdf.set_text_color(*color)
        pdf.set_x(pdf.l_margin + indent)
        pdf.multi_cell(width - indent, height, value, new_x=XPos.LMARGIN, new_y=YPos.NEXT, align="L")

    # --- Kişisel bilgiler: ad, iletişim, başlık ---------------------------- #
    if header:
        para(header[0], size=19, style="B", color=TEXT, height=8.5)
        for line in header[1:]:
            is_contact = "@" in line or "|" in line or re.search(r"\+?\d[\d ()-]{8,}", line)
            if is_contact:
                para(line, size=9.5, color=MUTED, height=4.8)
            else:
                pdf.ln(0.8)
                para(line, size=11, style="I", color=ACCENT, height=5.5)
        pdf.ln(1.5)

    # --- Bölümler ---------------------------------------------------------- #
    for (tr_title, en_title), lines in sections:
        heading = en_title if english else tr_title
        if pdf.get_y() > pdf.h - 40:
            pdf.add_page()
        pdf.ln(3)
        pdf.set_font("Body", "B", 11)
        pdf.set_text_color(*ACCENT)
        pdf.cell(width, 6, heading, new_x=XPos.LMARGIN, new_y=YPos.NEXT, align="L")
        y = pdf.get_y()
        pdf.set_draw_color(*ACCENT)
        pdf.set_line_width(0.35)
        pdf.line(pdf.l_margin, y, pdf.l_margin + width, y)
        pdf.ln(2)
        entries = heading in _ENTRY_SECTIONS
        for raw in lines:
            line = raw.strip()
            if not line:
                continue
            if line.startswith(("- ", "• ", "* ", "– ")):
                pdf.set_font("Body", "", 10)
                pdf.set_text_color(*TEXT)
                y0 = pdf.get_y()
                pdf.set_xy(pdf.l_margin + 2, y0)
                pdf.cell(4, 5, "•")
                pdf.set_xy(pdf.l_margin + 6, y0)
                pdf.multi_cell(width - 6, 5, line[2:].strip(), new_x=XPos.LMARGIN, new_y=YPos.NEXT, align="L")
                continue
            if entries:
                match = _PERIOD_RE.match(line)
                head, period = (match.group("head"), match.group("period")) if match else (line, "")
                head = head.replace(" @ ", " — ")
                pdf.ln(1.2)
                y0 = pdf.get_y()
                period_w = 0.0
                if period:
                    pdf.set_font("Body", "", 9.5)
                    period_w = pdf.get_string_width(period) + 2
                    pdf.set_text_color(*MUTED)
                    pdf.set_xy(pdf.l_margin + width - period_w, y0)
                    pdf.cell(period_w, 5.5, period, align="R")
                pdf.set_xy(pdf.l_margin, y0)
                pdf.set_font("Body", "B", 10.5)
                pdf.set_text_color(*TEXT)
                pdf.multi_cell(width - period_w - 3, 5.5, head, new_x=XPos.LMARGIN, new_y=YPos.NEXT, align="L")
                continue
            para(line, size=10, height=5)

    try:
        return bytes(pdf.output())
    except Exception as exc:  # pragma: no cover - fpdf iç hataları
        raise PdfRenderError(f"PDF oluşturulamadı: {exc}") from exc
