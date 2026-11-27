"""Career roadmap generation, task completion, progress and adaptation."""
from database.repository import Repository
from modules.career_roadmap import service
from tests.ai_fakes import WEAK_SCORES
from tests.data import RESUME


def gen(api, **kw):
    r = api.post("/api/roadmap/generate", json={"target_role": "GenAI Engineer", "weeks": 6, "hours_per_week": 10, "use_ai": False, **kw})
    assert r.status_code == 201, r.text
    return r.json()


def test_generates_two_tasks_per_week_with_all_fields(ai_api):
    d = gen(ai_api)
    assert len(d["tasks"]) == 12 and d["progress"]["percent"] == 0 and d["progress"]["pending"] == 12
    t = d["tasks"][0]
    for f in ("skill", "objective", "description", "expected_outcome", "estimated_hours", "difficulty", "status", "week", "kind"):
        assert t[f] not in (None, "")
    assert {x["kind"] for x in d["tasks"]} == {"coding", "project"}
    assert sorted({x["week"] for x in d["tasks"]}) == [1, 2, 3, 4, 5, 6]


def test_priority_skills_come_first_and_follow_role(ai_api):
    d = gen(ai_api)
    first = [x["skill"] for x in d["tasks"] if x["week"] == 1][0]
    assert first in ("llms", "prompt engineering", "rag", "python")  # core GenAI skills (importance 3)
    ai_api.post("/api/resume/analyze", json={"resume_text": RESUME, "use_ai": False})
    d2 = gen(ai_api)
    assert d2["roadmap"]["basis"]["top_gaps"]
    assert d2["roadmap"]["basis"]["status_source"].startswith("resume")


def test_only_one_active_roadmap(ai_api):
    gen(ai_api)
    second = gen(ai_api)
    assert ai_api.get("/api/roadmap").json()["roadmap"]["id"] == second["roadmap"]["id"]


def test_weekly_hours_never_exceed_budget(ai_api):
    d = gen(ai_api, hours_per_week=4)
    by_week = {}
    for t in d["tasks"]:
        by_week[t["week"]] = by_week.get(t["week"], 0) + t["estimated_hours"]
    assert all(v <= 4.5 for v in by_week.values()), by_week  # rounding to half-hours may add at most 0.5


def test_difficulty_follows_assessment_performance(ai_api, ai):
    assert gen(ai_api)["roadmap"]["difficulty"] == "applied"
    ai.scores = WEAK_SCORES
    a = ai_api.post("/api/interview/assessments", json={"role": "GenAI Engineer", "topics": ["rag"], "difficulty": "beginner", "num_questions": 3}).json()
    ai_api.post(f"/api/interview/assessments/{a['session']['id']}/submit", json={"answers": [{"turn_id": t["id"], "answer": "weak answer"} for t in a["turns"]]})
    d = gen(ai_api)
    assert d["roadmap"]["difficulty"] == "foundation" and "foundation" in d["roadmap"]["basis"]["difficulty_reason"]
    assert "Scope: keep it small" in d["tasks"][0]["description"]
    assert any(t["skill"] == "interview practice" for t in d["tasks"])  # weak topic -> interview practice week


def test_mark_complete_and_progress(ai_api):
    d = gen(ai_api)
    ids = [t["id"] for t in d["tasks"] if t["week"] == 1]
    r = ai_api.patch(f"/api/roadmap/tasks/{ids[0]}", json={"status": "done"}).json()
    assert r["progress"]["done"] == 1 and r["progress"]["percent"] == round(100 / 12)
    assert r["progress"]["weekly"][0] == {"week": 1, "skill": d["tasks"][0]["skill"], "total": 2, "done": 1, "percent": 50}
    done = next(t for t in r["tasks"] if t["id"] == ids[0])
    assert done["status"] == "done" and done["completed_at"]
    back = ai_api.patch(f"/api/roadmap/tasks/{ids[0]}", json={"status": "todo"}).json()
    assert back["progress"]["done"] == 0 and next(t for t in back["tasks"] if t["id"] == ids[0])["completed_at"] is None
    assert ai_api.patch(f"/api/roadmap/tasks/{ids[0]}", json={"status": "finished"}).status_code == 422
    assert ai_api.patch("/api/roadmap/tasks/9999", json={"status": "done"}).status_code == 404


def test_adapt_keeps_started_work_and_never_repeats_completed(ai_api, ai, settings):
    d = gen(ai_api)
    w1 = [t for t in d["tasks"] if t["week"] == 1]
    w2 = [t for t in d["tasks"] if t["week"] == 2]
    for t in w1:
        ai_api.patch(f"/api/roadmap/tasks/{t['id']}", json={"status": "done"})
    ai_api.patch(f"/api/roadmap/tasks/{w2[0]['id']}", json={"status": "in_progress"})
    ai_api.post("/api/resume/analyze", json={"resume_text": RESUME, "use_ai": False})  # new data changes priorities
    r = ai_api.post(f"/api/roadmap/{d['roadmap']['id']}/adapt")
    assert r.status_code == 200
    out = r.json()
    assert out["adaptation"]["changed"] and w1[0]["skill"] in out["adaptation"]["completed_skills"]
    tasks = out["tasks"]
    assert {t["id"] for t in w1 + w2} <= {t["id"] for t in tasks}            # started weeks untouched
    skills_by_week = {}
    for t in tasks:
        skills_by_week.setdefault(t["week"], set()).add(t["skill"])
    assert all(len(s) == 1 for s in skills_by_week.values())                  # one priority skill per week
    later = [t["skill"] for t in tasks if t["week"] > 2]
    assert w1[0]["skill"] not in later and w2[0]["skill"] not in later        # no repeats of done/in-progress skills
    assert len(tasks) == 12 and out["progress"]["done"] == 2


def test_adapt_with_nothing_unstarted(ai_api):
    d = gen(ai_api, weeks=2)
    for t in d["tasks"]:
        ai_api.patch(f"/api/roadmap/tasks/{t['id']}", json={"status": "in_progress"})
    out = ai_api.post(f"/api/roadmap/{d['roadmap']['id']}/adapt").json()
    assert out["adaptation"]["changed"] is False
    assert ai_api.post("/api/roadmap/9999/adapt").status_code == 404


def test_ai_personalisation_and_soft_failure(ai_api, ai, settings):
    d = ai_api.post("/api/roadmap/generate", json={"target_role": "GenAI Engineer", "weeks": 4, "hours_per_week": 10, "use_ai": True}).json()
    assert "AI personalised" in d["roadmap"]["basis"]["ai_note"]
    assert any(t["description"].startswith("AI rewritten") for t in d["tasks"] if t["week"] == 1)
    ai.bad_json_tasks = {"other"}
    d2 = ai_api.post("/api/roadmap/generate", json={"target_role": "GenAI Engineer", "weeks": 4, "hours_per_week": 10, "use_ai": True}).json()
    assert "unavailable" in d2["roadmap"]["basis"]["ai_note"] and len(d2["tasks"]) == 8


def test_no_ai_key_still_generates(noai_api):
    d = noai_api.post("/api/roadmap/generate", json={"target_role": "Python Developer", "weeks": 3, "hours_per_week": 8}).json()
    assert "skipped" in d["roadmap"]["basis"]["ai_note"] and len(d["tasks"]) == 6


def test_input_validation_and_empty_state(ai_api):
    assert ai_api.get("/api/roadmap").json() == {"roadmap": None, "tasks": [], "progress": None}
    for bad in ({"weeks": 1}, {"weeks": 20}, {"hours_per_week": 1}, {"hours_per_week": 80}, {"target_role": " "}):
        assert ai_api.post("/api/roadmap/generate", json={"target_role": "AI Engineer", **bad}).status_code == 422


def test_delete_roadmap_cascades(ai_api, settings):
    d = gen(ai_api)
    assert ai_api.delete(f"/api/roadmap/{d['roadmap']['id']}").status_code == 204
    assert Repository(settings.database_path).list_tasks(d["roadmap"]["id"]) == []
    assert ai_api.delete(f"/api/roadmap/{d['roadmap']['id']}").status_code == 404


def test_progress_function_empty():
    assert service.progress([])["percent"] == 0
