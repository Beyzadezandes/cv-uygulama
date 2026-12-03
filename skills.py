"""Yetkinlik taksonomisi ve metinden yetkinlik çıkarımı.

CrowdAI anahtarı olmadığında analiz/puanlama bu modülle deterministik olarak
yapılır. Aynı zamanda CrowdAI çıktısının doğrulanmasında da kullanılır:
modelin "eşleşti" dediği bir yetkinlik Ana CV metninde gerçekten yoksa
`cv_analyzer` tarafından reddedilir.
"""
from __future__ import annotations

import re
from typing import Dict, List, Tuple

from utils import ascii_fold, snippet_around

#: Kanonik yetkinlik → ASCII'ye indirgenmiş takma adlar.
SKILL_TAXONOMY: Dict[str, List[str]] = {
    # Backend / diller
    "Python": ["python", "python3", "py"],
    "FastAPI": ["fastapi", "fast api"],
    "Django": ["django"],
    "Flask": ["flask"],
    "Java": ["java"],
    "Spring": ["spring boot", "spring framework", "spring"],
    "C#": ["c#", "c sharp", "csharp"],
    ".NET": [".net", "dotnet", "asp.net", "asp net"],
    "PHP": ["php"],
    "Laravel": ["laravel"],
    "C/C++": ["c/c++", "c++", "cpp"],
    "Go": ["golang"],
    "Rust": ["rust"],
    # Ön yüz
    "JavaScript": ["javascript", "ecmascript", "js"],
    "TypeScript": ["typescript"],
    "React": ["react", "reactjs", "react.js"],
    "Vue": ["vue", "vuejs", "vue.js"],
    "Angular": ["angular"],
    "Next.js": ["next.js", "nextjs"],
    "Node.js": ["node.js", "nodejs"],
    "Express": ["express", "express.js"],
    "HTML": ["html", "html5"],
    "CSS": ["css", "css3"],
    "Tailwind CSS": ["tailwind", "tailwindcss"],
    "Bootstrap": ["bootstrap"],
    "UI/UX": ["ui/ux", "ui ux", "figma", "kullanici deneyimi"],
    # Veri
    "SQL": ["sql", "veritabani", "veri tabani", "database", "veri tabani yonetimi"],
    "PostgreSQL": ["postgresql", "postgres"],
    "MySQL": ["mysql"],
    "SQLite": ["sqlite"],
    "MongoDB": ["mongodb", "mongo"],
    "Redis": ["redis"],
    "REST API": ["rest api", "restful", "rest", "web servis", "web service", "api"],
    "GraphQL": ["graphql"],
    "Kafka": ["kafka", "apache kafka"],
    "RabbitMQ": ["rabbitmq", "rabbit mq"],
    "Elasticsearch": ["elasticsearch", "elastic search"],
    "Celery": ["celery"],
    "Nginx": ["nginx"],
    "Prometheus": ["prometheus"],
    "Grafana": ["grafana"],
    "Ansible": ["ansible"],
    "Terraform": ["terraform"],
    "Logstash": ["logstash"],
    "Kibana": ["kibana"],
    "Azure DevOps": ["azure devops"],
    "Message Queue": ["message queue", "kuyruk", "kuyruk sistemi"],
    "Microservices": ["mikroservis", "microservice", "microservices"],
    "NumPy": ["numpy"],
    "Pandas": ["pandas"],
    "Scikit-learn": ["scikit-learn", "sklearn"],
    "TensorFlow": ["tensorflow"],
    "PyTorch": ["pytorch"],
    "Machine Learning": ["makine ogrenmesi", "machine learning"],
    "Deep Learning": ["derin ogrenme", "deep learning"],
    "NLP": ["nlp", "dogal dil isleme", "natural language processing"],
    "Data Analysis": ["veri analizi", "data analysis", "data analytics", "veri analitigi"],
    "Power BI": ["power bi", "powerbi"],
    "Excel": ["excel", "ms excel", "microsoft excel"],
    # DevOps / altyapı
    "Docker": ["docker", "konteyner"],
    "Kubernetes": ["kubernetes", "k8s"],
    "Linux": ["linux", "unix"],
    "Windows": ["windows"],
    "Windows Server": ["windows server"],
    "Active Directory": ["active directory"],
    "Git": ["git", "github", "gitlab"],
    "CI/CD": ["ci/cd", "cicd", "surekli entegrasyon", "continuous integration"],
    "Jenkins": ["jenkins"],
    "GitHub Actions": ["github actions"],
    "AWS": ["aws", "amazon web services"],
    "Azure": ["azure"],
    "GCP": ["gcp", "google cloud"],
    # Test / otomasyon
    "Selenium": ["selenium"],
    "Playwright": ["playwright"],
    "Web Scraping": ["web scraping", "veri kazima", "scraping", "crawler"],
    "Otomasyon": ["otomasyon", "automation", "otomatiklestirme"],
    "Test / QA": ["test", "qa", "kalite guvence", "unit test", "birim test", "pytest"],
    # BT destek / ağ
    # Yalın "network" İngilizce ilanlarda "müşteri ağı" anlamında da geçer; teknik kalıplar kullanılır.
    "Ağ Yönetimi": [
        "ag yonetimi", "network administration", "network management", "network engineer", "network engineering",
        "network infrastructure", "network ve sistem", "ag yapilandirma", "yerel ag", "tcp/ip", "tcp ip", "lan", "wan",
    ],
    "Switch / Router": ["switch", "router", "anahtar", "yonlendirici"],
    "Firewall": ["firewall", "guvenlik duvari"],
    "Donanım": ["donanim", "hardware", "pc bakim", "bilgisayar bakim"],
    "Teknik Destek": ["teknik destek", "technical support", "it support", "help desk", "masaustu destek"],
    "Sistem Yönetimi": ["sistem yonetimi", "sysadmin", "sistem administrator", "sunucu yonetimi"],
    "Siber Güvenlik": ["siber guvenlik", "cyber security", "cybersecurity", "bilgi guvenligi"],
    # Süreç / iş
    "Agile / Scrum": ["agile", "scrum", "kanban", "civik"],
    "Jira": ["jira"],
    "Proje Yönetimi": ["proje yonetimi", "project management"],
    "Raporlama": ["raporlama", "reporting"],
    "İletişim": ["iletisim", "communication"],
    "Takım Çalışması": ["takim calismasi", "teamwork", "ekip calismasi"],
    "Problem Çözme": ["problem cozme", "problem solving"],
    "Müşteri İlişkileri": ["musteri iliskileri", "customer relations", "musteri temsilcisi"],
    "Satış": ["satis", "sales"],
    "Muhasebe": ["muhasebe", "accounting"],
    "Finans": ["finans", "finance"],
    "İnsan Kaynakları": ["insan kaynaklari", "human resources"],
    "Lojistik": ["lojistik", "logistics", "tedarik zinciri"],
    "Üretim": ["uretim", "production", "imalat"],
    "Kalite Kontrol": ["kalite kontrol", "quality control"],
    "İş Güvenliği": ["is guvenligi", "is sagligi ve guvenligi"],
    "ERP": ["erp", "sap"],
    "CRM": ["crm"],
    "Veri Girişi": ["veri girisi", "data entry"],
    "Sosyal Medya": ["sosyal medya", "social media"],
    "Grafik Tasarım": ["grafik tasarim", "graphic design", "photoshop", "illustrator"],
    "AutoCAD": ["autocad"],
    "SolidWorks": ["solidworks"],
    "MATLAB": ["matlab"],
    "Word": ["ms word", "microsoft word", "word"],
    "PowerPoint": ["powerpoint"],
}


def _compile(alias: str) -> re.Pattern[str]:
    return re.compile(r"(?<![a-z0-9])" + re.escape(alias) + r"(?![a-z0-9])")


#: Kanonik yetkinlik → derlenmiş takma ad desenleri (modül yüklenirken bir kez).
SKILL_PATTERNS: Dict[str, List[re.Pattern[str]]] = {
    skill: [_compile(alias) for alias in aliases] for skill, aliases in SKILL_TAXONOMY.items()
}


def extract_skills(text: str, max_excerpts: int = 2) -> Dict[str, List[str]]:
    """Metindeki kanonik yetkinlikleri ve kanıt alıntılarını döndürür.

    Dönen sözlük: ``{"Python": ["…python ile geliştirilen…", …], ...}``
    """
    if not text or not text.strip():
        return {}

    folded = ascii_fold(text)
    same_length = len(folded) == len(text)
    found: Dict[str, List[str]] = {}

    for skill, patterns in SKILL_PATTERNS.items():
        excerpts: List[str] = []
        for pattern in patterns:
            for match in pattern.finditer(folded):
                if same_length:
                    excerpt = snippet_around(text, match.start(), match.end())
                else:  # normalizasyon uzunluğu değiştirdiyse katlanmış metinden al
                    excerpt = snippet_around(folded, match.start(), match.end())
                if excerpt not in excerpts:
                    excerpts.append(excerpt)
                if len(excerpts) >= max_excerpts:
                    break
            if len(excerpts) >= max_excerpts:
                break
        if excerpts:
            found[skill] = excerpts
    return found


def skill_names(text: str) -> List[str]:
    return list(extract_skills(text, max_excerpts=1).keys())


def canonicalize(raw: str) -> str:
    """Serbest metin yetkinlik adını kanonik taksonomi adına eşler (bulunamazsa kendisi)."""
    cleaned = (raw or "").strip()
    if not cleaned:
        return ""
    folded = ascii_fold(cleaned)
    for skill, patterns in SKILL_PATTERNS.items():
        for pattern in patterns:
            if pattern.search(folded):
                return skill
    return cleaned


def unsupported_skills(text: str, allowed_text: str) -> List[str]:
    """`text` içinde geçen ama `allowed_text` içinde bulunmayan kanonik yetkinlikler.

    Halüsinasyon denetiminde kullanılır: üretilen içerik Ana CV'de olmayan bir
    yetkinlikten söz ediyorsa o yetkinlik burada yakalanır.
    """
    produced = set(extract_skills(text, max_excerpts=1))
    allowed = set(extract_skills(allowed_text, max_excerpts=1))
    return sorted(produced - allowed)


def new_numbers(text: str, allowed_text: str) -> List[str]:
    """`text` içindeki, `allowed_text` ile desteklenmeyen sayısal ifadeler."""
    pattern = re.compile(r"(?<![a-z0-9])\d+(?:[.,]\d+)?\s*%?")
    produced = {m.group(0).strip() for m in pattern.finditer(text or "")}
    allowed = {m.group(0).strip() for m in pattern.finditer(allowed_text or "")}
    return sorted(produced - allowed)


def split_skill_list(raw: str) -> List[str]:
    """Virgül/noktalı virgül/madde işaretleriyle ayrılmış yetkinlik satırını böler.

    "CI/CD", "C/C++" ve "UI/UX" gibi eğik çizgi içeren adlar korunur.
    """
    if not raw:
        return []
    parts = re.split(r"[,;•·|\n]+|\s+-\s+", raw)
    result: List[str] = []
    for part in parts:
        item = part.strip(" \t-–—•·*")
        if item and item not in result:
            result.append(item)
    return result


def skill_overlap(a: str, b: str) -> Tuple[List[str], List[str]]:
    """İki metin arasındaki (ortak, yalnızca_b) kanonik yetkinlikler."""
    sa, sb = set(skill_names(a)), set(skill_names(b))
    return sorted(sa & sb), sorted(sb - sa)


#: Taksonomide bulunmayan ama ilan metinlerinde sık geçen ek teknik terimler.
EXTRA_TECH_TERMS: List[str] = [
    "NoSQL", "SaaS", "ETL", "WebSocket", "OAuth", "JWT", "SSO", "Microservice",
    "Scrum", "Kanban", "Jenkins", "Ansible", "Terraform", "Prometheus", "Grafana",
    "OpenCV", "ROS", "PLC", "SCADA", "SAP", "ERP", "CRM", "SaaS", "mobil",
    "Android", "iOS", "Flutter", "React Native", "Swift", "Kotlin", "Objective-C",
    "Vue.js", "Sass", "Webpack", "Vite", "GraphQL", "Microservices", "OAuth2",
    "Laravel", "CodeIgniter", "WordPress", "Shopify", "SAP MM", "AutoCAD",
    "Catia", "Solidworks", "AutoCAD", "EPLAN", "Proteus", "Matlab", "PLC",
]


def extra_tech_terms(text: str) -> List[str]:
    """Metindeki ek teknik terimleri (taksonomi dışı) bulur."""
    if not text:
        return []
    folded = ascii_fold(text)
    found: List[str] = []
    for term in EXTRA_TECH_TERMS:
        pattern = _compile(ascii_fold(term))
        if pattern.search(folded) and term not in found:
            found.append(term)
    return found
