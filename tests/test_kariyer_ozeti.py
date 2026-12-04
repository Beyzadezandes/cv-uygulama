"""Kariyer Kapısı "Kariyer Özeti" dökümü (sentetik veri)."""
from jobmatch.cv.parser import extract_cv_text, parse_cv_text

KARIYER_OZETI = "\n".join(
    [
        "KARİYER ÖZETİ",
        "ÖĞRENİM BİLGİLERİ",
        "Lisans Programı",
        "ÖRNEK ÜNİVERSİTESİ / MÜHENDİSLİK FAKÜLTESİ",
        "BİLGİSAYAR MÜHENDİSLİĞİ / 3.10",
        "01/09/2020 – 30/06/2024",
        "DENEYİM BİLGİLERİ",
        "Deneyim Bilgisi\tÇalışma Bilgisi\tBaşlangıç / Bitiş Tarihi\tKaynak",
        "ÖRNEK YAZILIM A.Ş.",
        "Stajyer (Öğrenci)",
        "Deneyim Türü", "4a", "Hizmet Gün Sayısı", "40 gün",
        "Bordro Başlangıç", "2023/07", "Bordro Bitiş", "2023/08", "SGK",
        "-", "-",
        "Deneyim Türü", "4b", "Hizmet Gün Sayısı", "0 gün",
        "Bordro Başlangıç", "2024/01", "Bordro Bitiş", "2024/01", "SGK",
        "ÖRNEK TEKNOLOJİ LTD.",
        "Yazılım Geliştirici",
        "Deneyim Türü", "4a", "Hizmet Gün Sayısı", "60 gün",
        "Bordro Başlangıç", "2024/02", "Bordro Bitiş", "2024/03", "SGK",
        "ÖRNEK TEKNOLOJİ LTD.",
        "Yazılım Geliştirici",
        "Deneyim Türü", "4a", "Hizmet Gün Sayısı", "30 gün",
        "Bordro Başlangıç", "2024/04", "Bordro Bitiş", "2024/06", "SGK",
        "SINAV BİLGİLERİ",
        "Sınav Türü\tPuan -Puan Türü\tBaşarı Sırası",
        "2019 YKS\t300.0 (TYT)\t100000",
        "YABANCI DİL BİLGİLERİ",
        "Kayıt bulunmamaktadır.",
        "PROGRAM BİLGİLERİ",
        "Python", "Orta Seviye / 1 Yıl",
        "JavaScript & TypeScript", "Orta Seviye / 4 Ay",
        "C / C++", "Giriş Seviye / 6 Ay",
        "PROJE BİLGİLERİ",
        "Proje Adı\tKurum/Tür\tGörev\tKonu\tBaşlangıç/Bitiş Tarihi\tAçıklama",
        "Örnek Proje\tÖrnek Üniversitesi/Akademik\tGeliştirici\tWeb tabanlı takip sistemi\t01/01/2024 - 01/05/2024\tReact ve FastAPI ile geliştirildi.",
        "ONUR/ÖDÜL BİLGİLERİ",
        "Kayıt bulunmamaktadır",
        "SEMİNER/EĞİTİM BİLGİLERİ",
        "Eğitim Adı\tBaşlangıç Tarihi\tBitiş Tarihi\tKurum",
        "Siber Güvenliğe Giriş\t16/07/2025\t17/07/2025\tÖrnek Akademi",
        "DİĞER BİLGİLER",
        "Talep Ettiğiniz Ücret",
        "10.000",
        "REFERANS BİLGİLERİ",
        "Kayıt bulunmamaktadır.",
    ]
)


def test_kariyer_ozeti_fields_go_to_right_places() -> None:
    cv = parse_cv_text(extract_cv_text("KARİYER ÖZETİ.txt", KARIYER_OZETI.encode("utf-8")))

    assert len(cv.education) == 1
    edu = cv.education[0]
    assert edu.degree == "Lisans Programı"
    assert edu.institution == "ÖRNEK ÜNİVERSİTESİ / MÜHENDİSLİK FAKÜLTESİ"
    assert edu.field == "BİLGİSAYAR MÜHENDİSLİĞİ"
    assert (edu.start_date, edu.end_date) == ("09/2020", "06/2024")
    assert "3.10" in edu.description

    # "-" satırları atlanır; aynı işyerindeki ardışık bordro dönemleri birleşir.
    assert [(e.company, e.title, e.start_date, e.end_date) for e in cv.experience] == [
        ("ÖRNEK YAZILIM A.Ş.", "Stajyer (Öğrenci)", "07/2023", "08/2023"),
        ("ÖRNEK TEKNOLOJİ LTD.", "Yazılım Geliştirici", "02/2024", "06/2024"),
    ]
    assert all(not e.bullets for e in cv.experience)

    assert cv.skills == ["Python", "JavaScript", "TypeScript", "C", "C++"]
    assert cv.languages == []
    assert len(cv.projects) == 1
    project = cv.projects[0]
    assert (project.name, project.role, project.period) == ("Örnek Proje", "Geliştirici", "01/2024 – 05/2024")
    assert project.bullets == ["Web tabanlı takip sistemi", "React ve FastAPI ile geliştirildi."]
    assert [(c.name, c.issuer, c.date) for c in cv.certifications] == [
        ("Siber Güvenliğe Giriş", "Örnek Akademi", "07/2025")
    ]
    assert cv.activities == []
    # Kişisel/özel bilgiler (ücret talebi vb.) hiçbir alana taşınmaz.
    assert "10.000" not in cv.model_dump_json(exclude={"raw_text"})


def test_kariyer_ozeti_with_personal_section_and_other_encodings() -> None:
    text = "KİŞİSEL BİLGİLER\nAd Soyad\nAyşe Yılmaz\nE-posta\nayse@ornek.com\n" + KARIYER_OZETI
    cv = parse_cv_text(extract_cv_text("cv.txt", text.encode("cp1254")))
    assert cv.full_name == "Ayşe Yılmaz"
    assert cv.contact_info.email == "ayse@ornek.com"
    assert len(cv.experience) == 2


def test_regular_cv_is_not_treated_as_kariyer_ozeti() -> None:
    cv = parse_cv_text("Ayşe Yılmaz\nayse@ornek.com\n\nDENEYİM\nGeliştirici - Örnek A.Ş.\n2022 - 2024\n")
    assert cv.full_name == "Ayşe Yılmaz"
    assert len(cv.experience) == 1
