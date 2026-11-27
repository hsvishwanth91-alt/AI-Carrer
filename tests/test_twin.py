"""AI Career Twin: scenario rules, priorities, match explanation, ideas, missions, forecast, validation."""
from datetime import date, timedelta
from pathlib import Path

import pytest

from ai_engine.errors import AIRequestError
from database.repository import Repository
from modules.career_twin import service
from tests.ai_fakes import ScriptedAI

SAMPLES = Path(__file__).resolve().parent.parent / "sample_data"
ROLE = "GenAI Engineer"


def read(name):
    return (SAMPLES / name).read_text(encoding="utf-8")


@pytest.fixture
def seeded(client):
    """A backend with the real sample resume + two internships analysed and skills verified (no AI involved)."""
    assert client.post("/api/resume/analyze", json={"resume_text": read("resume.txt"), "use_ai": False}).status_code == 200
    for t, f in (("GenAI Intern", "internship_genai.txt"), ("Python Developer Intern", "internship_python.txt")):
        assert client.post("/api/internship/analyze", json={"title": t, "company": "Sample Co", "description": read(f)}).status_code == 200
    assert client.post("/api/skills/verify", json={"target_role": ROLE}).status_code == 200
    return client


def whatif(c, actions, role=ROLE):
    return c.post("/api/twin/what-if", json={"target_role": role, "actions": actions})


# ---- empty state is honest, never fabricated ----
@pytest.mark.parametrize("path,body", [("/api/twin/what-if", {"target_role": ROLE, "actions": [{"action": "learn_skill", "skills": ["rag"]}]}),
                                       ("/api/twin/priorities", {"target_role": ROLE}),
                                       ("/api/twin/project-ideas", {"target_role": ROLE}),
                                       ("/api/twin/missions/generate", {"target_role": ROLE})])
def test_no_data_gives_409_with_fix_hint(client, path, body):
    r = client.post(path, json=body)
    assert r.status_code == 409 and "resume" in r.json()["detail"].lower()


def test_forecast_and_missions_empty_state(client):
    f = client.get("/api/twin/forecast").json()
    assert f["available"] is False and f["pace_per_week"] is None and f["scenario"] is None
    assert client.get("/api/twin/missions").json()["total"] == 0


# ---- A. what-if ----
def test_what_if_before_after_and_rules(seeded):
    ctx = seeded.get("/api/twin/context").json()
    assert ctx["has_skill_data"] and len(ctx["internships"]) == 2 and len(ctx["actions"]) == 4
    r = whatif(seeded, [{"action": "complete_project", "skills": ["embeddings", "vector databases"]}]).json()
    assert r["coverage"]["after"] > r["coverage"]["before"] and r["coverage"]["gain"] == round(r["coverage"]["after"] - r["coverage"]["before"], 1)
    assert {c["skill"] for c in r["skill_changes"]} >= {"embeddings"}
    assert all(c["before"] != c["after"] for c in r["skill_changes"])
    assert "scenario" in r["disclaimer"] and r["assumptions"]
    assert r["analysis_id"]


def test_what_if_learning_only_gives_claimed_credit_not_more(seeded):
    r = whatif(seeded, [{"action": "learn_skill", "skills": ["embeddings"]}]).json()
    ch = {c["skill"]: c for c in r["skill_changes"]}
    assert ch["embeddings"]["after"] == "claimed"
    lesser = r["coverage"]["gain"]
    bigger = whatif(seeded, [{"action": "complete_project", "skills": ["embeddings"]}]).json()["coverage"]["gain"]
    assert 0 < lesser < bigger


def test_what_if_repeated_project_reaches_demonstrated_and_is_sequential(seeded):
    r = whatif(seeded, [{"action": "complete_project", "skills": ["embeddings"]}, {"action": "gain_experience", "skills": ["embeddings"]}]).json()
    assert {c["skill"]: c["after"] for c in r["skill_changes"]}["embeddings"] == "demonstrated"
    assert r["steps"][1]["coverage_after"] >= r["steps"][0]["coverage_after"]


def test_what_if_noop_gives_zero_gain_and_unknown_skill_rejected(seeded):
    noop = whatif(seeded, [{"action": "learn_skill", "skills": ["python"]}]).json()  # python already demonstrated
    assert noop["coverage"]["gain"] == 0 and noop["skill_changes"] == []
    bad = whatif(seeded, [{"action": "learn_skill", "skills": ["underwater basket weaving"]}])
    assert bad.status_code == 422
    assert whatif(seeded, [{"action": "hack", "skills": ["rag"]}]).status_code == 422
    assert whatif(seeded, []).status_code == 422


def test_what_if_internship_match_before_after(seeded):
    r = whatif(seeded, [{"action": "complete_project", "skills": ["llms", "prompt engineering", "rag"]}]).json()
    genai = next(i for i in r["internships"] if i["title"] == "GenAI Intern")
    assert genai["after"] >= genai["before"] and genai["gain"] == round(genai["after"] - genai["before"], 1)


# ---- B. priorities ----
def test_priorities_ranked_with_evidence(seeded):
    r = seeded.post("/api/twin/priorities", json={"target_role": ROLE, "limit": 5}).json()
    gains = [s["coverage_gain_if_project"] for s in r["skills"]]
    assert gains == sorted(gains, reverse=True) and len(r["skills"]) <= 5
    top = r["skills"][0]
    assert top["status"] != "demonstrated" and top["evidence"] and "heuristic" in r["method"]
    assert all(s["coverage_gain_if_demonstrated"] >= s["coverage_gain_if_project"] - 0.01 for s in r["skills"])


# ---- C. match explanation ----
def test_match_explanation_uses_evidence_and_matches_internship_report(seeded):
    ctx = seeded.get("/api/twin/context").json()
    iid = next(i["id"] for i in ctx["internships"] if i["title"] == "GenAI Intern")
    saved = seeded.get(f"/api/analyses/{iid}").json()["payload"]["report"]["match_percent"]
    r = seeded.post("/api/twin/match-explanation", json={"internship_id": iid}).json()
    # Recomputed from CURRENT evidence (skill verification ran after the posting was analysed), and the difference is disclosed.
    assert r["saved_match_percent"] == saved
    assert (r["match_percent"] == saved and r["match_note"] is None) or (r["match_percent"] != saved and f"{saved:g}%" in r["match_note"])
    assert r["verdict"] in {"Strong match", "Partial match", "Weak match"}
    py = next(x for x in r["required"] if x["skill"] == "python")
    assert py["status"] in ("demonstrated", "partial") and not py["evidence"][0].startswith("No evidence")
    assert r["summary_source"] == "rules" and r["ai_note"] is None
    assert seeded.post("/api/twin/match-explanation", json={"internship_id": 99999}).status_code == 404


def test_match_explanation_ai_wording_is_validated_and_scores_unchanged(settings):
    from fastapi.testclient import TestClient
    from backend.main import create_app

    class Narrator(ScriptedAI):
        def generate(self, prompt, **kw):
            if "match_narrative" in prompt:
                import json
                from ai_engine.base import AIResponse
                return AIResponse(json.dumps({"summary": "You have working evidence for Python and REST APIs, but RAG is not yet shown in any project."}), "s", "m", 1)
            return super().generate(prompt, **kw)

    app = create_app(settings)
    app.state.ai_provider = Narrator()
    with TestClient(app) as c:
        c.post("/api/resume/analyze", json={"resume_text": read("resume.txt"), "use_ai": False})
        iid = c.post("/api/internship/analyze", json={"title": "GenAI Intern", "company": "S", "description": read("internship_genai.txt")}).json()["analysis_id"]
        plain = c.post("/api/twin/match-explanation", json={"internship_id": iid}).json()
        ai = c.post("/api/twin/match-explanation", json={"internship_id": iid, "use_ai": True}).json()
    assert ai["summary_source"] == "ai" and "RAG" in ai["summary"] and ai["match_percent"] == plain["match_percent"]


def test_match_explanation_ai_failure_falls_back_to_rules(settings):
    from fastapi.testclient import TestClient
    from backend.main import create_app
    app = create_app(settings)
    app.state.ai_provider = ScriptedAI(fail_tasks={"other"})  # unknown tasks fail
    with TestClient(app) as c:
        c.post("/api/resume/analyze", json={"resume_text": read("resume.txt"), "use_ai": False})
        iid = c.post("/api/internship/analyze", json={"title": "GenAI Intern", "company": "S", "description": read("internship_genai.txt")}).json()["analysis_id"]
        r = c.post("/api/twin/match-explanation", json={"internship_id": iid, "use_ai": True})
    assert r.status_code == 200 and r.json()["summary_source"] == "rules" and "unavailable" in r.json()["ai_note"]


def test_match_explanation_ai_without_key_is_rules_with_note(seeded):
    # default test app has no key and no injected provider -> provider is unconfigured
    iid = seeded.get("/api/twin/context").json()["internships"][0]["id"]
    r = seeded.post("/api/twin/match-explanation", json={"internship_id": iid, "use_ai": True}).json()
    assert r["summary_source"] == "rules" and "OpenRouter" in r["ai_note"]


# ---- D. project ideas ----
def test_template_ideas_target_real_gaps_and_are_distinct(seeded):
    r = seeded.post("/api/twin/project-ideas", json={"target_role": ROLE, "count": 3}).json()
    assert len(r["ideas"]) == 3 and len({i["title"] for i in r["ideas"]}) == 3
    gaps = set(r["gap_skills"])
    assert all(set(i["skills"]) <= gaps and i["skills"] for i in r["ideas"])
    assert all(i["deliverables"] and i["evidence_to_show"] and i["source"] == "template" for i in r["ideas"])


def test_ai_ideas_are_restricted_to_gap_skills(settings):
    import json
    from fastapi.testclient import TestClient
    from ai_engine.base import AIResponse
    from backend.main import create_app

    class Ideas(ScriptedAI):
        def generate(self, prompt, **kw):
            if "TASK: project_ideas" in prompt:
                return AIResponse(json.dumps({"ideas": [
                    {"title": "Campus FAQ retrieval bot", "pitch": "Answer campus questions using retrieval over official PDFs with citations.", "skills": ["embeddings", "kotlin"], "deliverables": ["Index", "Demo"]},
                    {"title": "Unrelated thing", "pitch": "An idea that only uses skills the candidate already has, so it must be dropped.", "skills": ["python"], "deliverables": ["a", "b"]}]}), "s", "m", 1)
            return super().generate(prompt, **kw)

    app = create_app(settings)
    app.state.ai_provider = Ideas()
    with TestClient(app) as c:
        c.post("/api/resume/analyze", json={"resume_text": read("resume.txt"), "use_ai": False})
        r = c.post("/api/twin/project-ideas", json={"target_role": ROLE, "count": 2, "use_ai": True}).json()
    ai = [i for i in r["ideas"] if i["source"] == "ai"]
    assert len(ai) == 1 and ai[0]["skills"] == ["embeddings"] and ai[0]["estimated_hours"] is None
    assert len(r["ideas"]) == 2 and "1 idea" in r["ai_note"]


def test_bad_ai_ideas_fall_back_to_templates(settings):
    from fastapi.testclient import TestClient
    from backend.main import create_app
    app = create_app(settings)
    app.state.ai_provider = ScriptedAI(bad_json_tasks={"project_ideas"})
    with TestClient(app) as c:
        c.post("/api/resume/analyze", json={"resume_text": read("resume.txt"), "use_ai": False})
        r = c.post("/api/twin/project-ideas", json={"target_role": ROLE, "count": 2, "use_ai": True}).json()
    assert len(r["ideas"]) == 2 and all(i["source"] == "template" for i in r["ideas"]) and "template" in r["ai_note"]


def test_no_gaps_returns_message_not_ideas(seeded, monkeypatch):
    from modules.career_twin import service as s
    monkeypatch.setattr(s, "rank_gaps", lambda *a, **k: [])
    r = seeded.post("/api/twin/project-ideas", json={"target_role": ROLE}).json()
    assert r["ideas"] == [] and "demonstrated" in r["message"]


# ---- E. missions ----
def test_missions_generate_track_and_protect_finished_work(seeded):
    g = seeded.post("/api/twin/missions/generate", json={"target_role": ROLE, "hours_per_week": 8})
    assert g.status_code == 201
    d = g.json()
    assert 2 <= d["total"] <= 8 and d["hours_total"] <= 8 and d["done"] == 0
    assert {m["kind"] for m in d["missions"]} <= {"learn", "build", "verify", "evidence"}
    assert seeded.post("/api/twin/missions/generate", json={"target_role": ROLE}).status_code == 409  # no silent duplicates
    first = d["missions"][0]["id"]
    done = seeded.patch(f"/api/twin/missions/{first}", json={"status": "done"}).json()
    assert done["done"] == 1 and done["percent"] > 0
    regen = seeded.post("/api/twin/missions/generate", json={"target_role": ROLE, "hours_per_week": 8, "replace_open": True}).json()
    assert any(m["id"] == first and m["status"] == "done" for m in regen["missions"])
    undone = seeded.patch(f"/api/twin/missions/{first}", json={"status": "todo"}).json()
    assert all(m["completed_at"] is None for m in undone["missions"] if m["id"] == first)
    assert seeded.patch("/api/twin/missions/99999", json={"status": "done"}).status_code == 404
    assert seeded.patch(f"/api/twin/missions/{first}", json={"status": "bogus"}).status_code == 422


def test_missions_respect_small_hour_budget(seeded):
    d = seeded.post("/api/twin/missions/generate", json={"target_role": ROLE, "hours_per_week": 2}).json()
    assert d["hours_total"] <= 2 and d["total"] >= 1


@pytest.mark.parametrize("hours", [0, 1, 41])
def test_mission_hours_validated(seeded, hours):
    assert seeded.post("/api/twin/missions/generate", json={"target_role": ROLE, "hours_per_week": hours}).status_code == 422


# ---- F. forecast ----
def test_forecast_needs_two_weeks_before_giving_a_pace(seeded, settings):
    seeded.post("/api/twin/missions/generate", json={"target_role": ROLE, "hours_per_week": 10})
    ids = [m["id"] for m in seeded.get("/api/twin/missions").json()["missions"]]
    for i in ids[:2]:
        seeded.patch(f"/api/twin/missions/{i}", json={"status": "done"})
    f = seeded.get("/api/twin/forecast").json()
    assert f["totals"]["missions_done"] == 2 and f["pace_per_week"] is None and "at least 2 different weeks" in f["pace_note"]
    assert f["eta_weeks_to_finish_open_items"] is None
    assert f["scenario"]["coverage_if_completed_work_is_verified"] >= f["scenario"]["coverage_now"]
    assert "Scenario only" in f["scenario"]["note"] and f["assumptions"]


def test_forecast_pace_and_eta_are_plain_arithmetic():
    ctx = {"internships": [], "resume": None, "skills": None, "gap": None}
    today = date(2026, 11, 28)
    d = lambda n: (today - timedelta(days=n)).isoformat() + " 10:00:00"  # noqa: E731
    missions = [{"status": "done", "completed_at": d(15), "estimated_hours": 2, "skill": "", "kind": "learn"},
                {"status": "done", "completed_at": d(8), "estimated_hours": 3, "skill": "", "kind": "build"},
                {"status": "done", "completed_at": d(1), "estimated_hours": 1, "skill": "", "kind": "verify"},
                {"status": "todo", "completed_at": None, "estimated_hours": 2, "skill": "", "kind": "learn"}]
    f = service.forecast("AI Engineer", ctx, missions, [{"completed_at": d(3), "estimated_hours": 1.5}], open_roadmap=3, readiness_history=[], today=today)
    assert f["activity_span_weeks"] == 3 and f["totals"]["missions_done"] == 3 and f["totals"]["roadmap_tasks_done"] == 1
    assert f["pace_per_week"] == round(4 / 3, 2)
    assert f["eta_weeks_to_finish_open_items"] == 3  # ceil(4 open / 1.33)
    assert sum(w["missions_done"] + w["roadmap_done"] for w in f["weekly_activity"]) == 4
    assert f["scenario"] is None  # no skill data: nothing invented


def test_forecast_history_uses_real_saved_readiness_scores(seeded):
    seeded.post("/api/readiness/simulate", json={"target_role": ROLE})
    f = seeded.get("/api/twin/forecast").json()
    assert f["history"] == [] or all(isinstance(h["score"], float) for h in f["history"])


# ---- integration with the platform ----
def test_twin_results_are_saved_and_counted_on_dashboard(seeded):
    whatif(seeded, [{"action": "learn_skill", "skills": ["embeddings"]}])
    seeded.post("/api/twin/priorities", json={"target_role": ROLE})
    dash = seeded.get("/api/dashboard/summary").json()
    twin = next(m for m in dash["modules"] if m["key"] == "twin")
    assert twin["analyses_count"] == 2 and twin["implemented"] is True
    assert len(seeded.get("/api/analyses", params={"module": "twin"}).json()) == 2


def test_delete_all_data_clears_missions(seeded):
    seeded.post("/api/twin/missions/generate", json={"target_role": ROLE})
    r = seeded.request("DELETE", "/api/privacy/data", json={"confirm": True}).json()
    assert r["deleted"]["twin_missions"] >= 2
    assert seeded.get("/api/twin/missions").json()["total"] == 0


def test_role_input_is_validated(seeded):
    assert seeded.post("/api/twin/priorities", json={"target_role": " "}).status_code == 422
    assert seeded.post("/api/twin/priorities", json={"target_role": "x" * 500}).status_code == 422
    assert seeded.post("/api/twin/priorities", json={"target_role": ROLE, "limit": 99}).status_code == 422
