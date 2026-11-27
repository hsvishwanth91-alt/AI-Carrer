"""Cross-module read access. Modules never import each other; they read each other's saved results
through the Repository using these helpers (architecture rule 3)."""
from __future__ import annotations

from database.repository import Repository


def latest_report(repo: Repository, module: str) -> dict | None:
    """Newest saved analysis of a module as {id, score, created_at, input, report}, or None."""
    rec = repo.latest_analysis(module)
    return _flatten(rec) if rec else None


def all_reports(repo: Repository, module: str, limit: int = 200) -> list[dict]:
    return [_flatten(r) for r in repo.analyses_full(module, limit)]


def _flatten(rec: dict) -> dict:
    p = rec.get("payload") or {}
    return {"id": rec["id"], "score": rec["score"], "created_at": rec["created_at"], "title": rec["title"],
            "input": p.get("input", {}), "report": p.get("report", p)}


def topic_scores(turns: list[dict]) -> dict[str, dict]:
    """{topic: {avg (0-100), count}} from evaluated interview turns."""
    acc: dict[str, list[float]] = {}
    for t in turns:
        acc.setdefault(t["topic"], []).append(t["score"])
    return {k: {"avg": round(sum(v) / len(v), 1), "count": len(v)} for k, v in acc.items()}


def interview_summary(repo: Repository, mode: str | None = None) -> dict:
    turns = repo.scored_turns(mode)
    scores = [t["score"] for t in turns]
    return {"count": len(turns), "avg": round(sum(scores) / len(scores), 1) if scores else None,
            "topics": topic_scores(turns), "turns": turns}


def load_context(repo: Repository) -> dict:
    """Latest result of every module (None where the user has not run it) plus interview stats."""
    return {
        "resume": latest_report(repo, "resume"), "internships": all_reports(repo, "internship", 50),
        "skills": latest_report(repo, "skills"), "gap": latest_report(repo, "gap"),
        "github": latest_report(repo, "github"), "linkedin": latest_report(repo, "linkedin"),
        "scams": all_reports(repo, "scam", 200), "readiness": latest_report(repo, "readiness"),
        "practice": interview_summary(repo, "practice"), "assessment": interview_summary(repo, "assessment"),
    }
