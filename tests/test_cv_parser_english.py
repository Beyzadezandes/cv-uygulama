"""İngilizce CV'lerin (PDF'ten çıkmış metin) ayrıştırılması — sentetik veriyle."""
from __future__ import annotations

import io

from jobmatch.cv.parser import _with_links, extract_cv_text, parse_cv_text

# pypdf çıkarımına benzer: ayırıcılar "�", tarih satır sonunda bölünmüş,
# madde imleri kaybolmuş, ad soyad metinde yok.
ENGLISH_PDF_CV = """jane.example@example.com � +90 555 000 00 00 � Izmir
Summary
Data analyst with experience in SQL and Python. Builds dashboards for
business teams.
Education
Master's Degree, Data Science � Example University Italy (2022-09 � 2024-06)
Thesis: Topic Modeling for Reviews
Bachelor's Degree, Industrial Engineering � Sample University (2014-09 � 2019-02)
Work Experience
Data Analyst Intern � Analytics Department, ACME, Turkey (2018-07 �
2018-08)
Business Analyst � Payments, Card Systems, Examplebank, Turkey (2020-03 � 2022-08)
Analyzed transaction data using SQL to find anomalies and recurring
patterns.
Designed test scenarios in Jira and performed UAT.
Projects
Local Search Assistant
Personal Project
Developing a retrieval application over local documents.
Web Chatbot | Personal Project | GitHub
Built a chatbot using Python and Flask. (MSc. Thesis) Topic
Modeling for Reviews | Example University
Trained and evaluated NLP models.
Traffic Forecasting for Urban Planning
Example University
Built Random Forest models for traffic forecasting.
Languages
Turkish: Native
English: Fluent
Certifications
Probability & Statistics, Simulation Modeling, Database Systems
Skills
SQL, Python, Pandas, LLM API
Integration, Flask, REST API
Volunteering
Animal Shelter Volunteer | Folk Dance | Painting
Awards
Example Hackathon | Rome, Italy | July 2024
Prompt Course | Example Academy | 11/2025 - 12/2025 (In Progress)
30-hour training covering prompt design and
evaluation.
"""


def test_english_contact_line_and_missing_name():
    cv = parse_cv_text(ENGLISH_PDF_CV)
    # Ad PDF metninde yoksa iletişim satırı ad olarak yazılmaz.
    assert cv.full_name == ""
    assert cv.contact_info.email == "jane.example@example.com"
    assert cv.contact_info.phone == "+90 555 000 00 00"
    assert cv.contact_info.location == "Izmir"
    assert cv.summary.startswith("Data analyst")


def test_english_education_title_first_and_iso_dates():
    cv = parse_cv_text(ENGLISH_PDF_CV)
    master, bachelor = cv.education
    assert master.institution == "Example University Italy"
    assert (master.degree, master.field) == ("Master's Degree", "Data Science")
    assert (master.start_date, master.end_date) == ("2022-09", "2024-06")
    assert bachelor.institution == "Sample University"


def test_english_experience_title_company_and_wrapped_date():
    cv = parse_cv_text(ENGLISH_PDF_CV)
    intern, analyst = cv.experience
    assert intern.company == "ACME"
    assert intern.title.startswith("Data Analyst Intern")
    assert (intern.start_date, intern.end_date, intern.location) == ("2018-07", "2018-08", "Turkey")
    assert analyst.company == "Examplebank"
    assert analyst.title.startswith("Business Analyst")
    assert len(analyst.bullets) == 2


def test_english_projects_without_bullets():
    cv = parse_cv_text(ENGLISH_PDF_CV)
    names = [p.name for p in cv.projects]
    assert names == [
        "Local Search Assistant",
        "Web Chatbot",
        "(MSc. Thesis) Topic Modeling for Reviews",
        "Traffic Forecasting for Urban Planning",
    ]
    assert cv.projects[0].role == "Personal Project"
    assert cv.projects[3].role == "Example University"
    assert cv.projects[1].bullets == ["Built a chatbot using Python and Flask."]


def test_english_languages_skills_certifications_activities():
    cv = parse_cv_text(ENGLISH_PDF_CV)
    assert [(lang.name, lang.level) for lang in cv.languages] == [("Turkish", "Native"), ("English", "Fluent")]
    assert "LLM API Integration" in cv.skills
    assert [c.name for c in cv.certifications] == ["Probability & Statistics", "Simulation Modeling", "Database Systems"]
    names = [a.name for a in cv.activities]
    assert names[:3] == ["Animal Shelter Volunteer", "Folk Dance", "Painting"]
    course = cv.activities[-1]
    assert course.organization == "Example Academy"
    assert course.description.startswith("30-hour training")


def test_hidden_links_are_added_for_contact_parsing():
    text = _with_links(
        "Jane Example\njane@example.com | LinkedIn | GitHub\nSummary\nAnalyst.",
        ["https://www.linkedin.com/in/jane-example", "https://github.com/jane-example", "mailto:jane@example.com"],
    )
    cv = parse_cv_text(text)
    assert cv.full_name == "Jane Example"
    assert cv.contact_info.linkedin == "https://www.linkedin.com/in/jane-example"
    assert cv.contact_info.github == "https://github.com/jane-example"
    assert cv.contact_info.email == "jane@example.com"


def test_docx_hyperlinks_are_extracted():
    import docx
    from docx.opc.constants import RELATIONSHIP_TYPE

    document = docx.Document()
    paragraph = document.add_paragraph("Jane Example")
    document.add_paragraph("LinkedIn")
    document.part.relate_to("https://www.linkedin.com/in/jane-example", RELATIONSHIP_TYPE.HYPERLINK, is_external=True)
    buffer = io.BytesIO()
    document.save(buffer)
    assert paragraph.text == "Jane Example"
    text = extract_cv_text("cv.docx", buffer.getvalue())
    assert "https://www.linkedin.com/in/jane-example" in text
    assert parse_cv_text(text).contact_info.linkedin == "https://www.linkedin.com/in/jane-example"
