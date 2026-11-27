import pytest
from pydantic import ValidationError

from modules.linkedin_analyzer import parser, scoring, service
from modules.linkedin_analyzer.schemas import LinkedInRequest

FULL = dict(
    headline="B.Tech CSE Student | Aspiring Backend Intern | Python, FastAPI, SQL",
    about=("I am a final year B.Tech student seeking a backend internship. I build REST APIs with Python and FastAPI and "
           "store data in SQL databases. My capstone project served 200 users and I am open to opportunities where I can learn "
           "from an engineering team and ship features that matter to real users every week."),
    skills="Python, FastAPI, SQL, Git, Docker, REST API, Linux, HTML, CSS, JavaScript",
    experience="Developed a billing API for a campus club using Python and SQL, reduced manual work by 40%. Led a team of 4 students.",
    projects="Built a task manager with FastAPI and SQLite, 120 tests https://github.com/x/tasks\n\nDesigned an expense tracker with Streamlit and pandas, used by 50 students",
    education="B.Tech Computer Science, Example Institute of Technology, 2022-2026",
    certifications="Python for Everybody, Coursera, 2024")


def run(**kw):
    return service.analyze(LinkedInRequest(**kw))


def test_complete_profile_scores_high_and_is_explained():
    r = run(**FULL)
    assert r.quality_score >= 80 and r.score_label == "Strong"
    assert sum(c.max_points for c in r.criteria) == 100
    assert sum(c.points for c in r.criteria) == r.quality_score
    assert r.missing_sections == []
    assert all(c.reason for c in r.criteria)


def test_missing_sections_are_listed_and_score_low():
    r = run(headline="Student", about="Hi")
    assert {"Skills", "Experience", "Projects", "Education", "Certifications"} <= set(r.missing_sections)
    assert r.quality_score < 35 and r.score_label == "Early draft"
    missing = {c.section: c for c in r.criteria}["Projects"]
    assert missing.status == "Missing" and "No projects" in missing.reason


def test_single_field_is_enough_and_empty_is_rejected():
    assert run(skills="Python, SQL").quality_score > 0
    with pytest.raises(ValidationError):
        LinkedInRequest()
    with pytest.raises(ValidationError):
        LinkedInRequest(headline="   ")


def test_url_validation_and_never_fetched(monkeypatch):
    import requests
    monkeypatch.setattr(requests, "get", lambda *a, **k: (_ for _ in ()).throw(AssertionError("network used")))
    r = run(headline="Student dev", linkedin_url="https://www.linkedin.com/in/jane")
    assert any("not opened or scraped" in n for n in r.input_notes)
    with pytest.raises(ValidationError):
        LinkedInRequest(headline="x", linkedin_url="https://evil.com/in/jane")
    with pytest.raises(ValidationError):
        LinkedInRequest(headline="x", linkedin_url="https://notlinkedin.com/in/jane")


def test_profile_text_is_split_into_sections():
    text = "Jane Doe\nB.Tech Student | Python\n\nAbout\nI build APIs with FastAPI.\n\nExperience\nIntern at X\n\nSkills\nPython, FastAPI\n\nEducation\nExample College 2026"
    r = run(profile_text=text)
    assert "Experience" not in r.missing_sections and "Skills" not in r.missing_sections
    assert any("Sections read" in n for n in r.input_notes)


def test_unstructured_text_warns_user():
    r = run(profile_text="just some random words about me and nothing else that has headings in it at all")
    assert any("No section headings" in n for n in r.input_notes)


def test_explicit_fields_override_profile_text():
    r = run(headline="Explicit headline Python student", profile_text="Jane\nOther headline\n\nSkills\nRust")
    sections, _ = parser.build_sections(LinkedInRequest(headline="Explicit headline Python student", profile_text="Jane\nOther headline\n\nSkills\nRust"))
    assert sections["headline"] == "Explicit headline Python student" and sections["skills"] == "Rust"
    assert r.quality_score > 0


def test_headline_scoring():
    assert scoring.score_headline("")["status"] == "Missing"
    good = scoring.score_headline("CS Student | Aspiring Data Analyst Intern | Python, SQL, Excel")
    assert good["points"] >= 12
    assert scoring.score_headline("Hardworking team player")["points"] < good["points"]


def test_about_flags_buzzwords():
    r = scoring.score_about("I am a passionate hard-working team player who loves learning new things every day " * 3)
    assert any("generic phrases" in m for m in r["missing"])


def test_tech_detection_avoids_false_positives():
    assert "go" not in scoring.tech_found("Let's go to the market and go home")
    assert "java" not in scoring.tech_found("I use JavaScript daily")
    assert {"c++", "python"} <= set(scoring.tech_found("C++ and Python"))


def test_project_improvements_are_specific():
    imp = service.project_improvements("My website")
    assert "No technologies named" in imp[0]["issues"] and imp[0]["suggestions"]
    clean = service.project_improvements("Built a tracker with Python and Flask serving 100 users https://github.com/a/b and more text here")
    assert clean[0]["issues"] == ["No major issues found"]


def test_rewritten_about_uses_only_supplied_facts_and_placeholders():
    r = run(headline="Student", skills="Python, SQL")
    assert "[" in r.rewritten_about and r.rewritten_about_source == "template"
    assert "Google" not in r.rewritten_about


def test_ai_rewrite_used_when_configured_and_falls_back_on_failure():
    from ai_engine import AIRequestError
    from ai_engine.base import AIResponse, LLMProvider

    class Good(LLMProvider):
        is_configured = True
        def generate(self, prompt, **kw):
            assert "do not invent" in prompt.lower()
            return AIResponse("AI about text", "f", "m", 1)

    class Bad(Good):
        def generate(self, prompt, **kw):
            raise AIRequestError("x")

    class NoKey(Good):
        is_configured = False

    req = LinkedInRequest(**FULL)
    assert service.analyze(req, Good()).rewritten_about == "AI about text"
    failed = service.analyze(req, Bad())
    assert failed.rewritten_about and "failed" in failed.ai_status
    assert "skipped" in service.analyze(req, NoKey()).ai_status
    assert service.analyze(req, Good()).quality_score == service.analyze(req, None).quality_score


def test_pdf_extraction_errors():
    with pytest.raises(ValueError, match="not a PDF"):
        parser.extract_pdf_text(b"hello world")
    with pytest.raises(ValueError):
        parser.extract_pdf_text(b"%PDF-1.4 garbage")


def test_pdf_extraction_roundtrip():
    from tests.helpers import make_text_pdf

    text = parser.extract_pdf_text(make_text_pdf(
        "Jane Doe\nStudent | Python\nAbout\nI build APIs with FastAPI and SQL every day.\nSkills\nPython, SQL"
    ))
    assert "FastAPI" in text and "Skills" in text
