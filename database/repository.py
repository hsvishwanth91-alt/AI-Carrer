import json
import sqlite3
from pathlib import Path
from typing import Any

from database.db import connection


class Repository:
    """All SQL lives here. Modules call these methods; they never write SQL themselves."""

    def __init__(self, db_path: Path | str):
        self.db_path = Path(db_path)

    def ping(self) -> bool:
        try:
            with connection(self.db_path) as conn:
                conn.execute("SELECT 1")
            return True
        except sqlite3.Error:
            return False

    # ---- analyses (generic result store used by every module) ----
    def save_analysis(self, module: str, title: str, payload: dict[str, Any],
                      score: float | None = None, document_id: int | None = None) -> int:
        if not module or not title:
            raise ValueError("module and title are required")
        with connection(self.db_path) as conn:
            cur = conn.execute(
                "INSERT INTO analyses (module, title, score, payload_json, document_id) VALUES (?,?,?,?,?)",
                (module, title, score, json.dumps(payload), document_id),
            )
            return int(cur.lastrowid)

    def list_analyses(self, module: str | None = None, limit: int = 50) -> list[dict]:
        sql = "SELECT id, module, title, score, created_at FROM analyses"
        args: list[Any] = []
        if module:
            sql += " WHERE module = ?"
            args.append(module)
        sql += " ORDER BY id DESC LIMIT ?"
        args.append(limit)
        with connection(self.db_path) as conn:
            return [dict(r) for r in conn.execute(sql, args)]

    def get_analysis(self, analysis_id: int) -> dict | None:
        with connection(self.db_path) as conn:
            row = conn.execute("SELECT * FROM analyses WHERE id = ?", (analysis_id,)).fetchone()
        if row is None:
            return None
        d = dict(row)
        d["payload"] = json.loads(d.pop("payload_json"))
        return d

    def delete_analysis(self, analysis_id: int) -> bool:
        with connection(self.db_path) as conn:
            return conn.execute("DELETE FROM analyses WHERE id = ?", (analysis_id,)).rowcount > 0

    def clear_personal_data(self) -> dict[str, int]:
        """Erase locally stored user reports, sessions, roadmaps and metadata.

        Uploaded PDFs are processed in memory only, so there are no source-file
        copies to delete. This is called only by an explicitly confirmed API
        request.
        """
        tables = ("analyses", "skill_evidence", "interview_sessions", "roadmap_tasks", "roadmaps", "documents", "twin_missions")
        with connection(self.db_path) as conn:
            counts = {table: int(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]) for table in tables}
            # Deleting sessions and roadmaps cascades their child records on
            # current databases; explicit child deletes also support older
            # upgraded databases safely.
            conn.execute("DELETE FROM analyses")
            conn.execute("DELETE FROM skill_evidence")
            conn.execute("DELETE FROM interview_sessions")
            conn.execute("DELETE FROM roadmap_tasks")
            conn.execute("DELETE FROM roadmaps")
            conn.execute("DELETE FROM documents")
            conn.execute("DELETE FROM twin_missions")
        return counts

    def module_stats(self) -> dict[str, dict]:
        """{module: {count, latest_score}} where latest_score is from the newest analysis with a score."""
        with connection(self.db_path) as conn:
            counts = {r["module"]: r["c"] for r in conn.execute(
                "SELECT module, COUNT(*) AS c FROM analyses GROUP BY module")}
            latest = {r["module"]: r["score"] for r in conn.execute(
                """SELECT a.module, a.score FROM analyses a
                   WHERE a.score IS NOT NULL AND a.id = (
                     SELECT MAX(b.id) FROM analyses b WHERE b.module = a.module AND b.score IS NOT NULL)""")}
        return {m: {"count": c, "latest_score": latest.get(m)} for m, c in counts.items()}

    # ---- latest / bulk reads used by readiness, roadmap and analytics ----
    def latest_analysis(self, module: str) -> dict | None:
        with connection(self.db_path) as conn:
            row = conn.execute("SELECT id FROM analyses WHERE module = ? ORDER BY id DESC LIMIT 1", (module,)).fetchone()
        return self.get_analysis(row["id"]) if row else None

    def analyses_full(self, module: str, limit: int = 200) -> list[dict]:
        """Full records (with payload), newest first."""
        with connection(self.db_path) as conn:
            rows = conn.execute("SELECT * FROM analyses WHERE module = ? ORDER BY id DESC LIMIT ?", (module, limit)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["payload"] = json.loads(d.pop("payload_json"))
            out.append(d)
        return out

    # ---- skill evidence (replaced wholesale on every verification run) ----
    def replace_skill_evidence(self, rows: list[dict]) -> None:
        with connection(self.db_path) as conn:
            conn.execute("DELETE FROM skill_evidence")
            conn.executemany(
                "INSERT INTO skill_evidence (skill, status, explanation, sources_json) VALUES (?,?,?,?)",
                [(r["skill"], r["status"], r["explanation"], json.dumps(r.get("sources", []))) for r in rows])

    def list_skill_evidence(self) -> list[dict]:
        with connection(self.db_path) as conn:
            rows = conn.execute("SELECT * FROM skill_evidence ORDER BY skill").fetchall()
        return [{**dict(r), "sources": json.loads(r["sources_json"])} for r in rows]

    # ---- interviews ----
    def create_session(self, role: str, difficulty: str, experience_level: str, topics: list[str],
                       mode: str = "practice", personalised: bool = False) -> int:
        with connection(self.db_path) as conn:
            cur = conn.execute(
                "INSERT INTO interview_sessions (role, difficulty, experience_level, topics_json, mode, current_difficulty, personalised)"
                " VALUES (?,?,?,?,?,?,?)",
                (role, difficulty, experience_level, json.dumps(topics), mode, difficulty, int(personalised)))
            return int(cur.lastrowid)

    @staticmethod
    def _session(row) -> dict:
        d = dict(row)
        d["topics"] = json.loads(d.pop("topics_json") or "[]")
        d["personalised"] = bool(d["personalised"])
        d.pop("transcript_json", None)  # legacy Stage 1 column; turns live in interview_turns
        return d

    def get_session(self, session_id: int) -> dict | None:
        with connection(self.db_path) as conn:
            row = conn.execute("SELECT * FROM interview_sessions WHERE id = ?", (session_id,)).fetchone()
        return self._session(row) if row else None

    def list_sessions(self, mode: str | None = None, limit: int = 50) -> list[dict]:
        sql, args = "SELECT * FROM interview_sessions", []
        if mode:
            sql += " WHERE mode = ?"
            args.append(mode)
        sql += " ORDER BY id DESC LIMIT ?"
        args.append(limit)
        with connection(self.db_path) as conn:
            sessions = [self._session(r) for r in conn.execute(sql, args)]
            for s in sessions:
                c = conn.execute("SELECT COUNT(*) c, SUM(answer IS NOT NULL) a FROM interview_turns WHERE session_id = ?", (s["id"],)).fetchone()
                s["turn_count"], s["answered_count"] = c["c"], int(c["a"] or 0)
        return sessions

    def update_session(self, session_id: int, **fields) -> None:
        allowed = {"current_difficulty", "status", "score", "ended_at"}
        bad = set(fields) - allowed
        if bad:
            raise ValueError(f"Cannot update session fields: {sorted(bad)}")
        if not fields:
            return
        sets = ", ".join(f"{k} = ?" for k in fields)
        with connection(self.db_path) as conn:
            conn.execute(f"UPDATE interview_sessions SET {sets} WHERE id = ?", (*fields.values(), session_id))

    def delete_session(self, session_id: int) -> bool:
        with connection(self.db_path) as conn:
            return conn.execute("DELETE FROM interview_sessions WHERE id = ?", (session_id,)).rowcount > 0

    def add_turn(self, session_id: int, topic: str, difficulty: str, question: str, kind: str = "new_topic",
                 source: str = "ai") -> int:
        with connection(self.db_path) as conn:
            idx = conn.execute("SELECT COALESCE(MAX(idx), 0) + 1 FROM interview_turns WHERE session_id = ?", (session_id,)).fetchone()[0]
            cur = conn.execute(
                "INSERT INTO interview_turns (session_id, idx, topic, difficulty, kind, question, question_source) VALUES (?,?,?,?,?,?,?)",
                (session_id, idx, topic, difficulty, kind, question, source))
            return int(cur.lastrowid)

    @staticmethod
    def _turn(row) -> dict:
        d = dict(row)
        d["evaluation"] = json.loads(d.pop("evaluation_json")) if d.get("evaluation_json") else None
        return d

    def get_turn(self, turn_id: int) -> dict | None:
        with connection(self.db_path) as conn:
            row = conn.execute("SELECT * FROM interview_turns WHERE id = ?", (turn_id,)).fetchone()
        return self._turn(row) if row else None

    def list_turns(self, session_id: int) -> list[dict]:
        with connection(self.db_path) as conn:
            return [self._turn(r) for r in conn.execute(
                "SELECT * FROM interview_turns WHERE session_id = ? ORDER BY idx", (session_id,))]

    def save_hint(self, turn_id: int, hint: str) -> None:
        with connection(self.db_path) as conn:
            conn.execute("UPDATE interview_turns SET hint = ?, hints_used = hints_used + 1 WHERE id = ?", (hint, turn_id))

    def save_answer(self, turn_id: int, answer: str, evaluation: dict, score: float) -> None:
        with connection(self.db_path) as conn:
            conn.execute(
                "UPDATE interview_turns SET answer = ?, evaluation_json = ?, score = ?, answered_at = datetime('now') WHERE id = ?",
                (answer, json.dumps(evaluation), score, turn_id))

    def session_average(self, session_id: int) -> float | None:
        with connection(self.db_path) as conn:
            v = conn.execute("SELECT AVG(score) FROM interview_turns WHERE session_id = ? AND score IS NOT NULL", (session_id,)).fetchone()[0]
        return None if v is None else round(v, 2)

    def scored_turns(self, mode: str | None = None) -> list[dict]:
        """All evaluated turns, oldest first (for topic stats and improvement over time)."""
        sql = ("SELECT t.id, t.session_id, t.topic, t.difficulty, t.score, t.evaluation_json, t.answered_at, s.mode, s.role "
               "FROM interview_turns t JOIN interview_sessions s ON s.id = t.session_id WHERE t.score IS NOT NULL")
        args: list[Any] = []
        if mode:
            sql += " AND s.mode = ?"
            args.append(mode)
        sql += " ORDER BY t.answered_at, t.id"
        with connection(self.db_path) as conn:
            return [self._turn(r) for r in conn.execute(sql, args)]

    # ---- roadmaps ----
    def create_roadmap(self, target_role: str, weeks: int, hours_per_week: int, difficulty: str, basis: dict) -> int:
        with connection(self.db_path) as conn:
            conn.execute("UPDATE roadmaps SET status = 'archived' WHERE status = 'active'")
            cur = conn.execute("INSERT INTO roadmaps (target_role, weeks, hours_per_week, difficulty, basis_json) VALUES (?,?,?,?,?)",
                               (target_role, weeks, hours_per_week, difficulty, json.dumps(basis)))
            return int(cur.lastrowid)

    @staticmethod
    def _roadmap(row) -> dict:
        d = dict(row)
        d["basis"] = json.loads(d.pop("basis_json"))
        return d

    def get_roadmap(self, roadmap_id: int) -> dict | None:
        with connection(self.db_path) as conn:
            row = conn.execute("SELECT * FROM roadmaps WHERE id = ?", (roadmap_id,)).fetchone()
        return self._roadmap(row) if row else None

    def active_roadmap(self) -> dict | None:
        with connection(self.db_path) as conn:
            row = conn.execute("SELECT * FROM roadmaps WHERE status = 'active' ORDER BY id DESC LIMIT 1").fetchone()
        return self._roadmap(row) if row else None

    def update_roadmap(self, roadmap_id: int, difficulty: str, basis: dict) -> None:
        with connection(self.db_path) as conn:
            conn.execute("UPDATE roadmaps SET difficulty = ?, basis_json = ?, updated_at = datetime('now') WHERE id = ?",
                         (difficulty, json.dumps(basis), roadmap_id))

    def delete_roadmap(self, roadmap_id: int) -> bool:
        with connection(self.db_path) as conn:
            return conn.execute("DELETE FROM roadmaps WHERE id = ?", (roadmap_id,)).rowcount > 0

    def add_tasks(self, roadmap_id: int, tasks: list[dict]) -> None:
        with connection(self.db_path) as conn:
            conn.executemany(
                "INSERT INTO roadmap_tasks (roadmap_id, week, priority, kind, skill, title, description, objective,"
                " expected_outcome, estimated_hours, difficulty) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                [(roadmap_id, t["week"], t.get("priority", 2), t["kind"], t["skill"], t["title"], t["description"],
                  t["objective"], t["expected_outcome"], t["estimated_hours"], t["difficulty"]) for t in tasks])

    def list_tasks(self, roadmap_id: int) -> list[dict]:
        with connection(self.db_path) as conn:
            return [dict(r) for r in conn.execute(
                "SELECT * FROM roadmap_tasks WHERE roadmap_id = ? ORDER BY week, CASE kind WHEN 'coding' THEN 0 ELSE 1 END, id", (roadmap_id,))]

    def get_task(self, task_id: int) -> dict | None:
        with connection(self.db_path) as conn:
            row = conn.execute("SELECT * FROM roadmap_tasks WHERE id = ?", (task_id,)).fetchone()
        return dict(row) if row else None

    def set_task_status(self, task_id: int, status: str) -> bool:
        if status not in ("todo", "in_progress", "done"):
            raise ValueError("status must be todo, in_progress or done")
        with connection(self.db_path) as conn:
            return conn.execute(
                "UPDATE roadmap_tasks SET status = ?, completed_at = CASE WHEN ? = 'done' THEN datetime('now') ELSE NULL END WHERE id = ?",
                (status, status, task_id)).rowcount > 0

    def delete_tasks(self, task_ids: list[int]) -> None:
        if task_ids:
            with connection(self.db_path) as conn:
                conn.executemany("DELETE FROM roadmap_tasks WHERE id = ?", [(i,) for i in task_ids])

    # ---- AI Career Twin weekly missions ----
    def add_missions(self, week_start: str, role: str, missions: list[dict]) -> None:
        with connection(self.db_path) as conn:
            conn.executemany(
                "INSERT INTO twin_missions (week_start, target_role, title, description, skill, kind, reason, estimated_hours) VALUES (?,?,?,?,?,?,?,?)",
                [(week_start, role, m["title"], m["description"], m["skill"], m["kind"], m["reason"], m["estimated_hours"]) for m in missions])

    def list_missions(self, week_start: str | None = None, limit: int = 500) -> list[dict]:
        sql, args = "SELECT * FROM twin_missions", []
        if week_start:
            sql += " WHERE week_start = ?"
            args.append(week_start)
        sql += " ORDER BY week_start DESC, id LIMIT ?"
        args.append(limit)
        with connection(self.db_path) as conn:
            return [dict(r) for r in conn.execute(sql, args)]

    def get_mission(self, mission_id: int) -> dict | None:
        with connection(self.db_path) as conn:
            row = conn.execute("SELECT * FROM twin_missions WHERE id = ?", (mission_id,)).fetchone()
        return dict(row) if row else None

    def set_mission_status(self, mission_id: int, status: str) -> bool:
        if status not in ("todo", "done"):
            raise ValueError("status must be todo or done")
        with connection(self.db_path) as conn:
            return conn.execute(
                "UPDATE twin_missions SET status = ?, completed_at = CASE WHEN ? = 'done' THEN datetime('now') ELSE NULL END WHERE id = ?",
                (status, status, mission_id)).rowcount > 0

    def delete_open_missions(self, week_start: str) -> int:
        """Remove only unfinished missions of a week; completed work is never deleted."""
        with connection(self.db_path) as conn:
            return conn.execute("DELETE FROM twin_missions WHERE week_start = ? AND status = 'todo'", (week_start,)).rowcount

    def completed_roadmap_tasks(self) -> list[dict]:
        with connection(self.db_path) as conn:
            return [dict(r) for r in conn.execute(
                "SELECT id, skill, kind, estimated_hours, completed_at FROM roadmap_tasks WHERE status = 'done' AND completed_at IS NOT NULL")]

    def open_roadmap_task_count(self) -> int:
        with connection(self.db_path) as conn:
            return int(conn.execute(
                "SELECT COUNT(*) FROM roadmap_tasks t JOIN roadmaps r ON r.id = t.roadmap_id WHERE r.status = 'active' AND t.status != 'done'").fetchone()[0])
