"""Readiness simulator: transparent scoring and missing-data handling."""
import pytest

from database.repository import Repository
from tests.ai_fakes import GOOD_SCORES, WEAK_SCORES
from tests.data import INTERNSHIP, RESUME


def sim(api, **kw):
    r = api.post("/api/readiness/simulate", json={"target_role": "GenAI Engineer", **kw})
    assert r.status_code == 200, r.text
    return r.json()


def stage(rep, key):
    return next(s for s in rep["stages"] if s["key"] == key)


def test_empty_state_invents_nothing(ai_api):
    rep = sim(ai_api)
    assert rep["overall_score"] is None and rep["overall_band"] == "Not enough data"
    assert all(s["available"] is False and s["score"] is None for s in rep["stages"])
    assert "Unavailable" in rep["overall_calculation"] and rep["next_steps"]
    assert "guarantee" in rep["disclaimer"].lower()
    assert not any(d["available"] for d in rep["data_sources"])


def test_resume_only_is_below_overall_threshold(ai_api):
    ai_api.post("/api/resume/analyze", json={"resume_text": RESUME, "use_ai": False})
    rep = sim(ai_api)
    assert stage(rep, "A")["available"] and stage(rep, "C")["available"]   # A=30 + C=20 = 50 -> exactly the minimum
    assert not stage(rep, "B")["available"] and not stage(rep, "D")["available"]
    assert rep["overall_score"] is not None and "excluded" in rep["overall_calculation"]


def test_single_stage_not_enough(ai_api):
    # Only practice interview answers -> stage D (20 weight) alone is < 50: no overall score
    s = ai_api.post("/api/interview/sessions", json={"role": "GenAI Engineer", "topics": ["rag"], "difficulty": "beginner"}).json()
    sid, t = s["session"]["id"], s["pending_turn"]
    for i in range(3):
        r = ai_api.post(f"/api/interview/sessions/{sid}/answer", json={"turn_id": t["id"], "answer": f"answer {i} text"}).json()
        t = r["next_turn"]
    rep = sim(ai_api)
    assert stage(rep, "D")["available"] and rep["overall_score"] is None


def test_stage_d_needs_minimum_answers(ai_api):
    s = ai_api.post("/api/interview/sessions", json={"role": "GenAI Engineer", "topics": ["rag"], "difficulty": "beginner"}).json()
    ai_api.post(f"/api/interview/sessions/{s['session']['id']}/answer", json={"turn_id": s["pending_turn"]["id"], "answer": "one answer"})
    d = stage(sim(ai_api), "D")
    assert d["available"] is False and "at least 3" in d["calculation"]


def full_data(api, ai, scores=GOOD_SCORES):
    ai.scores = scores
    api.post("/api/resume/analyze", json={"resume_text": RESUME, "use_ai": False})
    a = api.post("/api/interview/assessments", json={"role": "GenAI Engineer", "topics": ["rag", "llms"], "difficulty": "beginner", "num_questions": 3}).json()
    api.post(f"/api/interview/assessments/{a['session']['id']}/submit", json={"answers": [{"turn_id": t["id"], "answer": "my answer here"} for t in a["turns"]]})


def test_scores_are_reproducible_from_components(ai_api, ai):
    full_data(ai_api, ai)
    rep = sim(ai_api)
    for s in rep["stages"]:
        if s["available"]:
            comps = [c for c in s["components"] if c["score"] is not None]
            expected = sum(c["weight"] * c["score"] for c in comps) / sum(c["weight"] for c in comps)
            assert s["score"] == pytest.approx(expected, abs=0.1)
            assert s["calculation"].count("x") >= len(comps)
    avail = [s for s in rep["stages"] if s["available"]]
    expected = sum(s["weight"] * s["score"] for s in avail) / sum(s["weight"] for s in avail)
    assert rep["overall_score"] == pytest.approx(expected, abs=0.1)
    from modules.interview_engine.rubric import overall
    assert stage(rep, "B")["score"] == overall(GOOD_SCORES)


def test_unanswered_assessment_questions_count_as_zero(ai_api, ai):
    a = ai_api.post("/api/interview/assessments", json={"role": "GenAI Engineer", "topics": ["rag"], "difficulty": "beginner", "num_questions": 4}).json()
    ai_api.post(f"/api/interview/assessments/{a['session']['id']}/submit", json={"answers": [{"turn_id": a["turns"][0]["id"], "answer": "one answer"}]})
    from modules.interview_engine.rubric import overall
    b = stage(sim(ai_api), "B")
    assert b["score"] == pytest.approx(overall(GOOD_SCORES) / 4, abs=0.1)
    assert "3 unanswered" in b["components"][0]["explanation"]


def test_weak_performance_surfaces_weak_areas_and_steps(ai_api, ai):
    full_data(ai_api, ai, WEAK_SCORES)
    rep = sim(ai_api)
    assert any("Technical assessment" in w for w in rep["weak_areas"])
    assert any("assessment" in s.lower() for s in rep["next_steps"])
    assert rep["improvement_plan"][0]["timeframe"] == "This week"


def test_selected_internship_changes_requirements(ai_api, ai):
    ai_api.post("/api/resume/analyze", json={"resume_text": RESUME, "use_ai": False})
    iid = ai_api.post("/api/internship/analyze", json={"description": INTERNSHIP, "title": "GenAI Intern"}).json()["analysis_id"]
    rep = sim(ai_api, internship_id=iid)
    assert rep["internship_title"] == "GenAI Intern" and "Selected internship" in rep["requirement_source"]
    assert ai_api.post("/api/readiness/simulate", json={"target_role": "GenAI Engineer", "internship_id": 999}).status_code == 404


def test_report_saved_with_score(ai_api, ai, settings):
    full_data(ai_api, ai)
    rep = sim(ai_api)
    saved = Repository(settings.database_path).get_analysis(rep["analysis_id"])
    assert saved["module"] == "readiness" and saved["score"] == rep["overall_score"]
    assert ai_api.get("/api/dashboard/summary").json()["readiness_score"] == rep["overall_score"]


def test_critical_gaps_only_for_missing_or_claimed_important_skills(ai_api):
    ai_api.post("/api/resume/analyze", json={"resume_text": RESUME, "use_ai": False})
    rep = sim(ai_api)
    assert all(g["status"] in ("missing", "claimed") and g["importance"] >= 2 for g in rep["critical_gaps"])
    assert "validation" not in str(rep["strong_areas"]).lower()


def test_validation(ai_api):
    assert ai_api.post("/api/readiness/simulate", json={"target_role": ""}).status_code == 422
