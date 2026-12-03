"""Demo veri: örnek Referans Ana CV ve örnek ilan kayıtları.

`SEED_DEMO_DATA=true` olduğunda ve tablolar boşken yüklenir. Amaç, panelin ve
API'nin anahtar teslim çalışmasını sağlamak ve Swagger üzerinden uçtan uca
denemeye alan vermektir; canlı veri toplama kapalıyken de akış denenebilsin.
"""
from __future__ import annotations

from typing import List

from jobmatch.core.models import (
    BaseCV,
    CertificationItem,
    ContactInfo,
    EducationItem,
    ExperienceItem,
    JobPosting,
    LanguageItem,
    ProjectItem,
)
from jobmatch.core.storage import Storage
from jobmatch.core.utils import sha256_hex

DEMO_BASE_CV = BaseCV(
    id="base",
    full_name="Demo Aday",
    contact_info=ContactInfo(
        email="demo.aday@example.com",
        phone="+90 555 000 00 00",
        location="Konya, Türkiye",
        linkedin="https://linkedin.com/in/demo-aday",
        github="https://github.com/demo-aday",
    ),
    summary=(
        "Yazılım geliştirme alanında 2 yıllık staj ve proje deneyimine sahip, "
        "Python ve modern web teknolojileriyle çalışan aday."
    ),
    education=[
        EducationItem(
            institution="Konya Teknik Üniversitesi",
            degree="Bilgisayar Mühendisliği",
            field="Bilgisayar Mühendisliği",
            start_date="2021",
            end_date="2025",
            description="GPA: 3.45/4.00",
        )
    ],
    experience=[
        ExperienceItem(
            id="exp_1",
            company="ABC Yazılım A.Ş.",
            title="Stajyer Yazılım Geliştirici",
            start_date="2023-06",
            end_date="2023-12",
            location="Konya",
            bullets=[
                "Python ve FastAPI ile REST API servisleri geliştirildi.",
                "PostgreSQL veritabanı şemaları tasarlandı ve sorgular optimize edildi.",
                "Git ile sürüm kontrolü ve ekip içi code review süreçleri kullanıldı.",
            ],
        )
    ],
    projects=[
        ProjectItem(
            id="prj_1",
            name="İlan Takip Otomasyonu",
            role="Geliştirici",
            period="2024",
            link="https://github.com/demo-aday/ilan-takip",
            bullets=[
                "BeautifulSoup ve Playwright ile çoklu kaynaktan ilan toplayan Python scraper geliştirildi.",
                "Proxy havuzu, jitter ve retry mekanizmaları ile 429/403 hatalarının azaltılması sağlandı.",
                "FastAPI ve SQLite ile REST API ve kalıcı veri katmanı kuruldu.",
            ],
        ),
        ProjectItem(
            id="prj_2",
            name="Kişisel Finans Takip Uygulaması",
            role="Geliştirici",
            period="2023",
            link="https://github.com/demo-aday/finans-takip",
            bullets=[
                "React ve TypeScript ile arayüz, FastAPI ile backend geliştirildi.",
                "Docker ile konteyner ortamı kuruldu ve GitHub Actions ile otomatik dağıtım yapılandırıldı.",
            ],
        ),
    ],
    skills=[
        "Python",
        "FastAPI",
        "Django",
        "JavaScript",
        "TypeScript",
        "React",
        "HTML",
        "CSS",
        "SQL",
        "PostgreSQL",
        "SQLite",
        "REST API",
        "Git",
        "Docker",
        "Linux",
        "Web Scraping",
        "Selenium",
    ],
    certifications=[
        CertificationItem(name="Python ile Programlama", issuer="BTK Akademi", date="2023"),
        CertificationItem(name="Docker ve Kubernetes", issuer="Udemy", date="2024"),
    ],
    languages=[
        LanguageItem(name="Türkçe", level="Ana dil"),
        LanguageItem(name="İngilizce", level="B2"),
    ],
    is_demo=True,
)


def demo_jobs() -> List[JobPosting]:
    """Farklı kaynaklardan örnek ilan kayıtları."""
    raw = [
        {
            "source": "kariyer.net",
            "external_id": "demo-kariyer-1001",
            "title": "Backend Geliştirici (Python)",
            "company": "Nova Teknoloji A.Ş.",
            "location": "İstanbul / Hybrid",
            "employment_type": "Tam Zamanlı",
            "description": (
                "Python ve FastAPI ile mikroservis tabanlı backend servisleri geliştirecek "
                "Backend Geliştirici arıyoruz. PostgreSQL, Redis ve Docker deneyimi beklenir. "
                "REST API tasarımı, unit test yazımı ve CI/CD süreçlerine katkı beklenir. "
                "Kubernetes ortamlarında çalışma tecrübesi artı puan olacaktır."
            ),
            "apply_url": "https://www.kariyer.net/ilan/demo-kariyer-1001",
        },
        {
            "source": "iskur",
            "external_id": "demo-iskur-2002",
            "title": "Full Stack Yazılım Geliştirici",
            "company": "Ege Teknoloji",
            "location": "Konya",
            "employment_type": "Tam Zamanlı",
            "description": (
                "React ve TypeScript ile ön uygulama, Python ile backend geliştirecek "
                "yazılım geliştirici arıyoruz. REST API tasarımı, SQL sorguları ve "
                "Git ile ekip çalışması konusunda deneyim beklenir. Agile çalışma modeline uyum önemlidir."
            ),
            "apply_url": "https://esube.iskur.gov.tr/isara/demo-iskur-2002",
        },
        {
            "source": "kariyer_kapisi",
            "external_id": "demo-kk-3003",
            "title": "IT Destek Uzmanı",
            "company": "Anadolu Bölge Sağlık Kurumu",
            "location": "Konya",
            "employment_type": "Tam Zamanlı",
            "description": (
                "Kurum içi bilgisayar, yazıcı ve ağ altyapısı desteği verecek IT Destek Uzmanı "
                "aranmaktadır. Windows işletim sistemi, Active Directory yönetimi, ağ sorunlarının "
                "teshis edilmesi ve kullanıcı teknik desteği konusunda deneyim beklenir."
            ),
            "apply_url": "https://kariyerkapisi.gov.tr/is-ilanlari/demo-kk-3003",
        },
        {
            "source": "isin_olsun",
            "external_id": "demo-io-4004",
            "title": "Veri Analisti",
            "company": "Marmara Finans",
            "location": "İzmir / Uzaktan",
            "employment_type": "Tam Zamanlı",
            "description": (
                "SQL ve Python ile veri analizi, Power BI ile raporlama yapacak veri analisti "
                "aranmaktadır. Makine öğrenmesi projelerinde yer almak, Tableau ve Excel ileri düzeyde "
                "bilgi beklenir. Raporlama ve sunum becerisi değerlendirme kriteridir."
            ),
            "apply_url": "https://isinolsun.com/is-ilanlari/demo-io-4004",
        },
    ]

    jobs: List[JobPosting] = []
    for item in raw:
        content_hash = sha256_hex(f"{item['source']}|{item['external_id']}|{item['title']}|{item['company']}")
        jobs.append(
            JobPosting(
                source=item["source"],
                external_id=item["external_id"],
                title=item["title"],
                company=item["company"],
                location=item["location"],
                employment_type=item["employment_type"],
                description=item["description"],
                apply_url=item["apply_url"],
                content_hash=content_hash,
                status="new",
                query="demo",
                is_demo=True,
            )
        )
    return jobs


SEED_MARKER = "demo_seeded"


def seed_if_empty(storage: Storage, force: bool = False) -> dict:
    """Demo veriyi **yalnızca bir kez** yükler. Yüklenen kayıt sayılarını döndürür.

    Demo ilanlar silindikten (ör. `POST /jobs/clear-demo` veya ilk gerçek çekimden
    sonra otomatik temizlik) sonra uygulama yeniden başlatıldığında geri gelmez;
    önceki sürümde tablo boşalınca her açılışta yeniden yükleniyordu.
    `force=True` yalnızca elle `POST /seed` içindir.
    """
    summary = {"base_cv": 0, "jobs": 0}
    if not force and storage.get_setting(SEED_MARKER):
        return summary
    if storage.get_base_cv("base") is None:
        storage.save_base_cv(DEMO_BASE_CV.model_copy(deep=True))
        summary["base_cv"] = 1
    if storage.count_jobs() == 0:
        for job in demo_jobs():
            storage.insert_job(job)
            summary["jobs"] += 1
    storage.set_setting(SEED_MARKER, {"seeded": True})
    return summary
