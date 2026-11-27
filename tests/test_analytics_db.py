"""Analytics (computed only from stored records) and database behaviour/migrations."""
import sqlite3

import pytest

from database.db import init_db
from database.repository import Repository
from tests.ai_fakes import GOOD_SCORES
from tests.data import INTERNSHIP, RESUME

SCAM_TEXT = "Pay a registration fee of Rs 5000 to start. Send your Aadhaar and bank details on WhatsApp. Guaranteed job, no interview, earn 80000 per week."


def test_empty_overview_is_all_unavailable(noai_api):
    o = noai_api.get("/api/analytics/overview").json()
    assert o["modules_with_data"] == 0 and o["modules_total"] == 9
    for k in ("resume", "skills", "internship", "scam", "github", "linkedin", "interview", "readiness", "roadmap"):
        assert o[k]["available"] is False, k


def populate(api, ai):
    api.post("/api/resume/analyze", json={"resume_text": RESUME, "use_ai": False})
    api.post("/api/resume/analyze", json={"resume_text": RESUME + "\nAchievements\nWon a hackathon", "use_ai": False})
    api.post("/api/internship/analyze", json={"description": INTERNSHIP, "title": "A"})
    api.post("/api/internship/analyze", json={"description": "Python Developer Intern\nRequirements\n- Python\n- SQL\n- Git and Docker", "title": "B"})
    api.post("/api/skills/verify", json={"target_role": "GenAI Engineer"})
    api.post("/api/scam/analyze", json={"job_description": SCAM_TEXT})
    api.post("/api/scam/analyze", json={"job_description": "Software Intern. Requirements: Python, Git. Stipend paid monthly. Apply via company careers page after a technical interview."})
    api.post("/api/linkedin/analyze", json={"headline": "B.Tech student | Python", "about": "I build Python projects. " * 10, "skills": "Python, SQL, Git"})
    s = api.post("/api/interview/sessions", json={"role": "GenAI Engineer", "topics": ["rag", "llms"], "difficulty": "beginner"}).json()
    t = s["pending_turn"]
    for i in range(4):
        t = api.post(f"/api/interview/sessions/{s['session']['id']}/answer", json={"turn_id": t["id"], "answer": f"answer {i} text"}).json()["next_turn"]
    api.post("/api/readiness/simulate", json={"target_role": "GenAI Engineer"})
    rm = api.post("/api/roadmap/generate", json={"target_role": "GenAI Engineer", "weeks": 4, "hours_per_week": 8, "use_ai": False}).json()
    api.patch(f"/api/roadmap/tasks/{rm['tasks'][0]['id']}", json={"status": "done"})
    return rm


def test_overview_matches_stored_records(ai_api, ai, settings):
    populate(ai_api, ai)
    o = ai_api.get("/api/analytics/overview").json()
    repo = Repository(settings.database_path)
    assert o["modules_with_data"] == 8  # everything except GitHub (not run in this test)
    assert o["github"]["available"] is False
    # resume
    r = o["resume"]
    assert len(r["history"]) == 2 and r["score"] == repo.latest_analysis("resume")["score"] and r["change"] == r["history"][-1]["score"] - r["history"][0]["score"]
    assert "python" in r["skills"]
    # internship frequency counted from the two postings
    top = {x["skill"]: x["count"] for x in o["internship"]["top_skills"]}
    assert o["internship"]["count"] == 2 and top["python"] == 2 and top["rag"] == 1
    # skills groups consistent with counts
    s = o["skills"]
    assert {k: len(v) for k, v in s["groups"].items()} == s["counts"]
    # scam classification counts
    assert o["scam"]["count"] == 2 and sum(o["scam"]["by_category"].values()) == 2 and o["scam"]["by_category"]["High"] >= 1
    # linkedin
    assert o["linkedin"]["score"] is not None and isinstance(o["linkedin"]["missing_sections"], list)
    # interview: 4 answers, all GOOD_SCORES
    from modules.interview_engine.rubric import overall
    i = o["interview"]
    assert i["answers"] == 4 and i["average"] == overall(GOOD_SCORES) and len(i["series"]) == 4 and i["change"] == 0.0
    assert {t["topic"] for t in i["topics"]} <= {"rag", "llms"}
    # readiness section mirrors the saved report
    assert o["readiness"]["available"] and len(o["readiness"]["stages"]) == 4
    # roadmap numbers
    p = o["roadmap"]
    assert p["total"] == 8 and p["done"] == 1 and p["pending"] == 7 and p["percent"] == round(100 / 8)
    assert len(p["completed_tasks"]) == 1 and len(p["pending_tasks"]) == 7 and p["weekly"][0]["done"] == 1


def test_overview_changes_when_data_changes(ai_api, ai):
    populate(ai_api, ai)
    before = ai_api.get("/api/analytics/overview").json()["scam"]["count"]
    ai_api.post("/api/scam/analyze", json={"job_description": SCAM_TEXT})
    assert ai_api.get("/api/analytics/overview").json()["scam"]["count"] == before + 1


def test_dashboard_summary_counts_interview_and_roadmap(ai_api, ai):
    populate(ai_api, ai)
    mods = {m["key"]: m for m in ai_api.get("/api/dashboard/summary").json()["modules"]}
    from modules.interview_engine.rubric import overall
    assert mods["interview"]["analyses_count"] == 1 and mods["interview"]["latest_score"] == overall(GOOD_SCORES)  # running session average
    assert mods["roadmap"]["latest_score"] == float(round(100 / 8))  # 1 of 8 tasks done
    assert mods["resume"]["analyses_count"] == 2


# ---------- database ----------
OLD_SCHEMA = """
CREATE TABLE interview_sessions (id INTEGER PRIMARY KEY AUTOINCREMENT, role TEXT NOT NULL, difficulty TEXT NOT NULL,
  transcript_json TEXT NOT NULL DEFAULT '[]', score REAL, created_at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE roadmap_tasks (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
  week INTEGER NOT NULL DEFAULT 1, priority INTEGER NOT NULL DEFAULT 2, status TEXT NOT NULL DEFAULT 'todo',
  created_at TEXT NOT NULL DEFAULT (datetime('now')), completed_at TEXT);
INSERT INTO interview_sessions (role, difficulty) VALUES ('Old Role', 'beginner');
"""


def test_migration_upgrades_existing_stage1_database_without_losing_rows(tmp_path):
    path = tmp_path / "old.db"
    c = sqlite3.connect(path)
    c.executescript(OLD_SCHEMA)
    c.commit()
    c.close()
    init_db(path)
    init_db(path)  # idempotent
    repo = Repository(path)
    s = repo.get_session(1)
    assert s["role"] == "Old Role" and s["mode"] == "practice" and s["topics"] == [] and s["status"] == "active"
    rid = repo.create_roadmap("AI Engineer", 2, 5, "applied", {})
    repo.add_tasks(rid, [{"week": 1, "kind": "coding", "skill": "python", "title": "t", "description": "d", "objective": "o", "expected_outcome": "e", "estimated_hours": 2, "difficulty": "applied"}])
    assert repo.list_tasks(rid)[0]["skill"] == "python"


@pytest.fixture
def repo(tmp_path):
    init_db(tmp_path / "r.db")
    return Repository(tmp_path / "r.db")


def test_foreign_keys_enforced(repo):
    with pytest.raises(sqlite3.IntegrityError):
        repo.add_turn(999, "t", "beginner", "q")


def test_task_status_validation_and_completed_at(repo):
    rid = repo.create_roadmap("r", 2, 5, "applied", {})
    repo.add_tasks(rid, [{"week": 1, "kind": "coding", "skill": "s", "title": "t", "description": "d", "objective": "o", "expected_outcome": "e", "estimated_hours": 1, "difficulty": "applied"}])
    tid = repo.list_tasks(rid)[0]["id"]
    with pytest.raises(ValueError):
        repo.set_task_status(tid, "bogus")
    assert repo.set_task_status(tid, "done") and repo.get_task(tid)["completed_at"]
    assert repo.set_task_status(9999, "done") is False


def test_session_update_rejects_unknown_fields(repo):
    sid = repo.create_session("r", "beginner", "student", ["python"])
    with pytest.raises(ValueError):
        repo.update_session(sid, role="hacked")
    repo.update_session(sid, status="completed")
    assert repo.get_session(sid)["status"] == "completed"


def test_sql_injection_text_is_stored_literally(repo):
    sid = repo.create_session("r'; DROP TABLE interview_sessions;--", "beginner", "student", ["x"])
    tid = repo.add_turn(sid, "t", "beginner", "q")
    repo.save_answer(tid, "'); DELETE FROM analyses;--", {"scores": {}}, 10)
    assert repo.get_session(sid)["role"].startswith("r';") and repo.get_turn(tid)["answer"].startswith("')")


def test_only_one_active_roadmap(repo):
    a = repo.create_roadmap("r", 2, 5, "applied", {})
    b = repo.create_roadmap("r", 2, 5, "applied", {})
    assert repo.active_roadmap()["id"] == b and repo.get_roadmap(a)["status"] == "archived"
