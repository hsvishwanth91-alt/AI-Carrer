"""Stage 2 modules: resume, internship, skill verification, gap analysis (rules, endpoints, persistence)."""
import pytest

from database.repository import Repository
from modules.common import requirements as req
from modules.common.skills import canonical, find_skills
from modules.internship_intelligence.service import extract
from modules.resume_intelligence import service as resume_service
from modules.resume_intelligence.schemas import ResumeRequest
from modules.skill_verification.service import classify
from modules.skill_verification.schemas import Evidence
from tests.data import INTERNSHIP, RESUME


# ---------- shared vocabulary ----------
def test_find_skills_whole_word_and_aliases():
    assert find_skills("I know Java and JavaScript") == ["java", "javascript"]
    assert "java" not in find_skills("Expert in JavaScript only")
    assert {"llms", "rag", "vector databases"} <= set(find_skills("LLM apps with retrieval augmented generation and FAISS"))
    assert canonical("LLM") == "llms" and canonical("unknown thing") is None


# ---------- resume ----------
def test_resume_rubric_adds_up_and_explains():
    r = resume_service.analyze(ResumeRequest(resume_text=RESUME, use_ai=False))
    assert r.resume_score == sum(c.points for c in r.criteria)
    assert sum(c.max_points for c in r.criteria) == 100
    assert r.resume_score >= 70
    assert {"python", "fastapi", "docker"} <= set(r.skills)
    assert len(r.projects) == 2 and r.projects[0].has_link and r.projects[1].has_metric
    assert r.contact == {"email": True, "phone": False, "github": True, "linkedin": True, "portfolio_or_other_link": True}
    assert r.ai_status.startswith("AI suggestions were not requested")


def test_resume_missing_sections_reported():
    r = resume_service.analyze(ResumeRequest(resume_text="Just a name\n" + "I like computers and many other things. " * 5, use_ai=False))
    assert "projects" in r.missing_sections and "skills" in r.missing_sections
    assert r.resume_score < 35 and any("Projects" in i for i in r.improvements)


def test_resume_ai_suggestions_optional_and_fail_soft(ai):
    r = resume_service.analyze(ResumeRequest(resume_text=RESUME, use_ai=True), ai)
    assert r.ai_suggestions == ["Add metrics to project one."]
    from tests.ai_fakes import ScriptedAI
    r2 = resume_service.analyze(ResumeRequest(resume_text=RESUME, use_ai=True), ScriptedAI(bad_json_tasks=("other",)))
    assert r2.ai_suggestions == [] and "unavailable" in r2.ai_status


def test_resume_validation(noai_api):
    assert noai_api.post("/api/resume/analyze", json={"resume_text": "short"}).status_code == 422


def test_resume_endpoint_saves_without_raw_text_or_contact(noai_api, settings):
    r = noai_api.post("/api/resume/analyze", json={"resume_text": RESUME, "use_ai": False})
    assert r.status_code == 200
    body = r.json()
    saved = Repository(settings.database_path).get_analysis(body["analysis_id"])
    assert saved["score"] == body["resume_score"] and saved["module"] == "resume"
    blob = str(saved["payload"])
    assert "asha@example.com" not in blob and "sections" not in saved["payload"]["report"]


from tests.helpers import make_text_pdf


def _pdf(text: str) -> bytes:
    return make_text_pdf(text)


def test_resume_pdf_upload_and_errors(noai_api):
    ok = noai_api.post("/api/resume/analyze-pdf", files={"file": ("r.pdf", _pdf(RESUME), "application/pdf")}, data={"use_ai": "false"})
    assert ok.status_code == 200 and ok.json()["resume_score"] > 30
    assert noai_api.post("/api/resume/analyze-pdf", files={"file": ("r.pdf", b"not a pdf", "application/pdf")}).status_code == 422


# ---------- internship ----------
def test_internship_required_vs_preferred_split():
    required, preferred = extract(INTERNSHIP)
    assert {"python", "rest apis", "llms", "prompt engineering", "rag", "git"} <= set(required)
    assert set(preferred) == {"docker", "aws"}


def test_internship_endpoint_match_unavailable_then_available(noai_api):
    first = noai_api.post("/api/internship/analyze", json={"description": INTERNSHIP, "title": "GenAI Intern"}).json()
    assert first["match_percent"] is None and "No resume" in first["match_source"]
    noai_api.post("/api/resume/analyze", json={"resume_text": RESUME, "use_ai": False})
    second = noai_api.post("/api/internship/analyze", json={"description": INTERNSHIP, "title": "GenAI Intern"}).json()
    assert second["match_percent"] is not None and 0 < second["match_percent"] <= 100
    assert second["likely_role"] == "GenAI Engineer"
    assert noai_api.post("/api/internship/analyze", json={"description": "too short"}).status_code == 422


# ---------- skill verification rules ----------
def E(t, s, d="x"):
    return Evidence(type=t, source=s, detail=d)


def test_status_rules():
    assert classify([E("listed", "resume")])[0] == "claimed"
    assert classify([E("applied", "resume project", "p1")])[0] == "partial"
    assert classify([E("applied", "resume project", "p1"), E("applied", "GitHub", "repo")])[0] == "demonstrated"
    assert classify([E("applied", "GitHub", "repo"), E("assessed", "interview", "Average 70/100 over 2 answer(s)")])[0] == "demonstrated"
    assert classify([E("applied", "GitHub", "repo"), E("assessed", "interview", "Average 30/100 over 2 answer(s)")])[0] == "partial"
    assert classify([E("assessed", "interview", "Average 80/100 over 2 answer(s)")])[0] == "partial"


def test_verify_requires_evidence(noai_api):
    r = noai_api.post("/api/skills/verify", json={"target_role": "AI Engineer"})
    assert r.status_code == 409 and "evidence" in r.json()["detail"].lower()


def test_verify_end_to_end_and_evidence_table(noai_api, settings):
    noai_api.post("/api/resume/analyze", json={"resume_text": RESUME, "use_ai": False})
    r = noai_api.post("/api/skills/verify", json={"target_role": "GenAI Engineer"})
    assert r.status_code == 200
    body = r.json()
    status = {i["skill"]: i["status"] for i in body["items"]}
    assert status["python"] in ("demonstrated", "partial") and status["ai agents"] == "missing"
    assert "GitHub analysis" in body["sources_missing"]
    rows = Repository(settings.database_path).list_skill_evidence()
    assert {r["skill"]: r["status"] for r in rows} == status
    # re-running replaces rather than duplicates
    noai_api.post("/api/skills/verify", json={"target_role": "GenAI Engineer"})
    assert len(Repository(settings.database_path).list_skill_evidence()) == len(rows)


# ---------- gap analysis ----------
def test_rank_gaps_and_coverage():
    reqs = req.build_requirements("AI Engineer", [])
    gaps = req.rank_gaps(reqs, {"python": "demonstrated", "llms": "claimed"})
    assert all(g["skill"] != "python" for g in gaps)
    assert gaps == sorted(gaps, key=lambda g: (-g["priority_score"], g["skill"]))
    assert next(g for g in gaps if g["skill"] == "machine learning")["priority"] == "Critical"
    assert req.coverage(reqs, {s: "demonstrated" for s in reqs}) == 100.0
    assert req.coverage(reqs, {}) == 0.0


def test_internship_frequency_raises_priority():
    postings = [{"report": {"required_skills": ["docker"]}}, {"report": {"required_skills": ["docker", "aws"]}}]
    reqs = req.build_requirements("Python Developer", postings)
    g = {x["skill"]: x for x in req.rank_gaps(reqs, {})}
    assert g["docker"]["internship_share"] == 1.0 and g["aws"]["importance"] == 2


def test_gap_endpoint(noai_api):
    assert noai_api.post("/api/gap/analyze", json={"target_role": "AI Engineer"}).status_code == 409
    noai_api.post("/api/resume/analyze", json={"resume_text": RESUME, "use_ai": False})
    r = noai_api.post("/api/gap/analyze", json={"target_role": "AI Engineer"})
    assert r.status_code == 200 and r.json()["gaps"] and r.json()["status_source"].startswith("resume")
    noai_api.post("/api/skills/verify", json={"target_role": "AI Engineer"})
    assert noai_api.post("/api/gap/analyze", json={"target_role": "AI Engineer"}).json()["status_source"] == "skill verification"
