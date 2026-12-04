"""CV dosya biçimleri: TXT kodlamaları, Word şablon öğeleri, ODT, RTF ve şifreli PDF.

Tüm veriler sentetiktir.
"""
import io
import zipfile

import pytest

from jobmatch.cv.parser import CvFileError, extract_cv_text, parse_cv_text

CV = """Ayşe Yılmaz
ayse.yilmaz@ornek.com | +90 555 000 00 00 | İstanbul

ÖZET
Yazılım geliştirme deneyimi olan geliştirici.

DENEYİM
Yazılım Geliştirici - Örnek Teknoloji A.Ş.
01/2022 - Günümüz
- React ve Python (FastAPI) ile web uygulamaları geliştirdim.

EĞİTİM
Örnek Üniversitesi - Bilgisayar Mühendisliği
2017 - 2021

YETENEKLER
Python, React, SQL, Docker, Git
"""


@pytest.mark.parametrize(
    "raw",
    [
        CV.encode("utf-8"),
        b"\xef\xbb\xbf" + CV.encode("utf-8"),
        CV.encode("utf-16"),  # Not Defteri "Unicode"
        b"\xfe\xff" + CV.encode("utf-16-be"),
        CV.encode("utf-16-le"),  # BOM'suz
        CV.encode("cp1254"),  # Not Defteri ANSI (Türkçe Windows)
        CV.replace("\n", "\r\n").encode("utf-8"),
        CV.replace("\n", "\r").encode("utf-8"),
    ],
    ids=["utf8", "utf8-bom", "utf16le-bom", "utf16be-bom", "utf16le-nobom", "cp1254", "crlf", "cr"],
)
def test_txt_encodings(raw: bytes) -> None:
    text = extract_cv_text("cv.txt", raw)
    assert "\r" not in text and "﻿" not in text
    cv = parse_cv_text(text)
    assert cv.full_name == "Ayşe Yılmaz"
    assert cv.contact_info.email == "ayse.yilmaz@ornek.com"
    assert "Python" in cv.skills
    assert len(cv.experience) == 1
    assert len(cv.education) == 1


def test_markdown_and_json_use_same_decoding() -> None:
    assert "Ayşe" in extract_cv_text("cv.md", CV.encode("cp1254"))
    assert "Ayşe" in extract_cv_text("cv.json", '{"ad": "Ayşe"}'.encode("utf-16"))


def test_binary_file_with_txt_extension_is_rejected() -> None:
    with pytest.raises(CvFileError, match="düz metin değil"):
        extract_cv_text("cv.txt", b"%PDF-1.7 ...")


def _docx_with_template_parts() -> bytes:
    import docx
    from docx.oxml.ns import qn
    from lxml import etree

    d = docx.Document()
    d.sections[0].header.paragraphs[0].text = "Ayşe Yılmaz"
    d.sections[0].footer.paragraphs[0].text = "ayse.yilmaz@ornek.com"
    d.add_paragraph("DENEYİM")
    body = d.element.body
    sdt = etree.SubElement(body, qn("w:sdt"))
    p = etree.SubElement(etree.SubElement(sdt, qn("w:sdtContent")), qn("w:p"))
    etree.SubElement(etree.SubElement(p, qn("w:r")), qn("w:t")).text = "İçerik denetimi metni"
    # Metin kutusu: DrawingML (mc:Choice) + VML yedeği (mc:Fallback) — aynı metin iki kez saklanır.
    mc = "http://schemas.openxmlformats.org/markup-compatibility/2006"
    run = etree.SubElement(d.add_paragraph()._p, qn("w:r"))
    alt = etree.SubElement(run, f"{{{mc}}}AlternateContent")
    for branch in ("Choice", "Fallback"):
        part = etree.SubElement(alt, f"{{{mc}}}{branch}")
        box = etree.SubElement(etree.SubElement(part, "{urn:schemas-microsoft-com:vml}textbox"), qn("w:txbxContent"))
        bp = etree.SubElement(box, qn("w:p"))
        etree.SubElement(etree.SubElement(bp, qn("w:r")), qn("w:t")).text = "Metin kutusundaki beceriler"
    sect = body.find(qn("w:sectPr"))
    body.remove(sect)
    body.append(sect)
    buffer = io.BytesIO()
    d.save(buffer)
    return buffer.getvalue()


def test_docx_reads_header_footer_sdt_and_textbox_once() -> None:
    text = extract_cv_text("cv.docx", _docx_with_template_parts())
    lines = text.splitlines()
    assert lines[0] == "Ayşe Yılmaz"  # üstbilgi başta: ad satırı olarak bulunur
    assert "ayse.yilmaz@ornek.com" in text
    assert "İçerik denetimi metni" in lines
    assert lines.count("Metin kutusundaki beceriler") == 1
    cv = parse_cv_text(text)
    assert cv.full_name == "Ayşe Yılmaz"
    assert cv.contact_info.email == "ayse.yilmaz@ornek.com"  # alt bilgideki iletişim


def _odt_bytes() -> bytes:
    content = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
        'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0">'
        "<office:body><office:text>"
        "<text:h>Ayşe Yılmaz</text:h>"
        "<text:p>ayse.yilmaz@ornek.com<text:s text:c=\"2\"/>| İstanbul</text:p>"
        "<text:p>YETENEKLER</text:p><text:list><text:list-item><text:p>Python, React</text:p></text:list-item></text:list>"
        "</office:text></office:body></office:document-content>"
    )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("mimetype", "application/vnd.oasis.opendocument.text")
        archive.writestr("content.xml", content)
    return buffer.getvalue()


def test_odt() -> None:
    text = extract_cv_text("cv.odt", _odt_bytes())
    assert text.splitlines()[0] == "Ayşe Yılmaz"
    assert "ayse.yilmaz@ornek.com  | İstanbul" in text
    assert "Python, React" in text


def test_rtf_unicode_hex_and_skipped_groups() -> None:
    rtf = (
        rb"{\rtf1\ansi\ansicpg1254\deff0{\fonttbl{\f0 Calibri;}}{\colortbl;\red0\green0\blue0;}"
        rb"{\*\generator Test;}\uc1 Ay\u351?e Y\'fdlmaz\par "
        rb"ayse.yilmaz@ornek.com\par "
        rb"\b YETENEKLER\b0\par Python, React\par }"
    )
    text = extract_cv_text("cv.rtf", rtf)
    lines = [line for line in text.splitlines() if line.strip()]
    assert lines == ["Ayşe Yılmaz", "ayse.yilmaz@ornek.com", "YETENEKLER", "Python, React"]


def test_rtf_saved_with_doc_extension_is_accepted() -> None:
    assert "Python" in extract_cv_text("cv.doc", rb"{\rtf1\ansi Python\par }")


def _blank_pdf(user_password: str = "", owner_password: str = "sahip") -> bytes:
    from pypdf import PdfWriter

    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    writer.encrypt(user_password=user_password, owner_password=owner_password, algorithm="RC4-128")
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def test_password_protected_pdf_has_clear_message() -> None:
    with pytest.raises(CvFileError, match="parola"):
        extract_cv_text("cv.pdf", _blank_pdf(user_password="gizli"))


def test_owner_only_encrypted_pdf_is_opened() -> None:
    # Açma parolası yok: şifre çözülür, boş sayfa olduğu için "metin çıkarılamadı" hatası gelir.
    with pytest.raises(CvFileError, match="metin çıkarılamadı"):
        extract_cv_text("cv.pdf", _blank_pdf())
