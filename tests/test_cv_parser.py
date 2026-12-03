"""PDF'ten çıkmış (kırık satırlı) ve klasik düz metin CV'lerin ayrıştırılması."""
from __future__ import annotations

from jobmatch.cv.parser import parse_cv_text

# PDF metin çıkarımına benzer: satır sonlarında boşluk, kırık satırlar, boş satır yok.
PDF_STYLE_CV = """AYŞE ÖRNEK
FULL-STACK GELİŞTİRİCİ | GÜVENLİK ÖĞRENCİSİ
______________________________________________

PROFESYONEL ÖZET
Web geliştirme alanında yoğunlaşan, sonuç
odaklı teknoloji meraklısı.
İŞ DENEYİMİ
Bilgi İşlem Personeli | 2025 - Devam Ediyor
Örnek Üniversitesi (Gençlik Programı)
• Bilişim operasyonlarının
kesintisiz yürütülmesi.
• Donanım kurulumları ve günlük
arıza tespiti.
Kurucu Ortak | 2024
Örnek Limited Şirketi, Ankara
• Uçtan uca mimari tasarımı.
AKADEMİK GEÇMİŞ
Örnek Üniversitesi | 2022 - 2024
Meslek Yüksekokulu - Bilgisayar Programcılığı Ön
Lisans
İLETİŞİM
Telefon: +90 500 000 00 00
E-posta: ornek@example.com
Adres: Örnek Mah. Deneme Sokak
Merkez / Ankara / Türkiye
PROJELER & GİRİŞİMLER
• ProjeBir: Afet koşulları için gönüllü sevk
sistemi.
• ProjeIki: Oyunlaştırma tabanlı platform.
YETKİNLİKLER & ARAÇLAR
Yazılım: React, Python (FastAPI), C#
Siber Güvenlik: Linux, OSINT, Hydra, Burp
Suite
GÖNÜLLÜLÜK & ETKİNLİKLER
• Fikir Maratonu (2026)
HOBİLER & YABANCI DİL
Hobiler: Kitap, seyahat
Diller: İngilizce (B2), Almanca (A1)
"""


def test_pdf_style_sections_and_contact():
    cv = parse_cv_text(PDF_STYLE_CV)
    assert cv.full_name == "AYŞE ÖRNEK"
    assert cv.contact_info.email == "ornek@example.com"
    assert cv.contact_info.phone == "+90 500 000 00 00"
    assert cv.contact_info.location == "Örnek Mah. Deneme Sokak, Merkez / Ankara / Türkiye"
    assert cv.summary == "Web geliştirme alanında yoğunlaşan, sonuç odaklı teknoloji meraklısı."


def test_pdf_style_experience_entries():
    cv = parse_cv_text(PDF_STYLE_CV)
    assert [e.title for e in cv.experience] == ["Bilgi İşlem Personeli", "Kurucu Ortak"]
    first, second = cv.experience
    assert first.company == "Örnek Üniversitesi (Gençlik Programı)"
    assert (first.start_date, first.end_date) == ("2025", "Devam Ediyor")
    assert first.bullets == [
        "Bilişim operasyonlarının kesintisiz yürütülmesi.",
        "Donanım kurulumları ve günlük arıza tespiti.",
    ]
    assert second.company == "Örnek Limited Şirketi"
    assert second.location == "Ankara"


def test_pdf_style_education_projects_skills_languages():
    cv = parse_cv_text(PDF_STYLE_CV)
    assert len(cv.education) == 1
    edu = cv.education[0]
    assert edu.institution == "Örnek Üniversitesi"
    assert edu.degree == "Meslek Yüksekokulu - Bilgisayar Programcılığı Ön Lisans"
    assert (edu.start_date, edu.end_date) == ("2022", "2024")

    assert [p.name for p in cv.projects] == ["ProjeBir", "ProjeIki"]
    assert cv.projects[0].bullets == ["Afet koşulları için gönüllü sevk sistemi."]

    assert cv.skills == ["React", "Python (FastAPI)", "C#", "Linux", "OSINT", "Hydra", "Burp Suite"]
    # Gönüllülük / hobi satırları yetkinliklere karışmamalı.
    assert not any("Maratonu" in s or "Kitap" in s for s in cv.skills)

    assert [(l.name, l.level) for l in cv.languages] == [("İngilizce", "B2"), ("Almanca", "A1")]


def test_classic_blank_line_format_still_parses():
    text = """Ali Veli
ali@example.com
Telefon: 0532 000 00 00

Özet
Backend geliştirici.

Deneyim
Örnek A.Ş. - Yazılım Geliştirici
2021 - 2024
- REST API geliştirdi

Başka Şirket - Stajyer
2020
- Testler yazdı

Eğitim
Örnek Üniversitesi
Bilgisayar Mühendisliği
2020

Yetkinlikler
Python, SQL, Docker

Sertifikalar
AWS Cloud Practitioner
Amazon
2023

Scrum Master
Scrum.org
2022

Diller
İngilizce
İleri
"""
    cv = parse_cv_text(text)
    assert cv.full_name == "Ali Veli"
    assert cv.contact_info.email == "ali@example.com"
    assert cv.summary == "Backend geliştirici."
    assert [(e.company, e.title) for e in cv.experience] == [
        ("Örnek A.Ş.", "Yazılım Geliştirici"),
        ("Başka Şirket", "Stajyer"),
    ]
    assert cv.experience[0].start_date == "2021"
    assert cv.experience[0].bullets == ["REST API geliştirdi"]
    assert cv.education[0].institution == "Örnek Üniversitesi"
    assert cv.education[0].degree == "Bilgisayar Mühendisliği"
    assert cv.skills == ["Python", "SQL", "Docker"]
    assert [c.name for c in cv.certifications] == ["AWS Cloud Practitioner", "Scrum Master"]
    assert cv.certifications[0].issuer == "Amazon"
    assert [(l.name, l.level) for l in cv.languages] == [("İngilizce", "İleri")]


def test_uppercase_turkish_headings():
    cv = parse_cv_text("Ad Soyad\n\nYETKİNLİKLER\nPython, SQL\n\nEĞİTİMLER\nİlk Yardım Kursu\n")
    assert cv.skills == ["Python", "SQL"]
    # "EĞİTİMLER" (kurslar) eğitim değil sertifika bölümüdür.
    assert cv.education == []
    assert [c.name for c in cv.certifications] == ["İlk Yardım Kursu"]


def test_activities_section_is_parsed():
    cv = parse_cv_text(PDF_STYLE_CV)
    assert [(a.name, a.date) for a in cv.activities] == [("Fikir Maratonu", "2026")]
    # Etkinlikler yetkinlik ya da proje sayılmamalı.
    assert not any("Maratonu" in p.name for p in cv.projects)


def test_activities_formats():
    cv = parse_cv_text(
        "Ad Soyad\n\nGÖNÜLLÜLÜK\n"
        "• Gıda Bankası Gönüllüsü | Örnek Derneği | 2023 - 2024\n"
        "• Kod Kampı Mentoru: 20 öğrenciye eğitim\n"
    )
    first, second = cv.activities
    assert (first.name, first.organization, first.date) == ("Gıda Bankası Gönüllüsü", "Örnek Derneği", "2023 - 2024")
    assert (second.name, second.description) == ("Kod Kampı Mentoru", "20 öğrenciye eğitim")
