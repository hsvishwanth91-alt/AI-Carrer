"""Career analytics: every figure is computed from saved records. Nothing is hardcoded or estimated.
Each section has `available: False` when its module has not been used, so the UI can show an empty state."""
from __future__ import annotations

from modules.career_roadmap.service import progress
from modules.common.context import all_reports, interview_summary


def _history(reports: list[dict]) -> list[dict]:
    """Oldest first: [{id, created_at, score}] for reports with a score."""
    return [{"id": r["id"], "created_at": r["created_at"], "score": r["score"]} for r in reversed(reports) if r["score"] is not None]


def _change(hist: list[dict]) -> float | None:
    return round(hist[-1]["score"] - hist[0]["score"], 1) if len(hist) >= 2 else None


def resume_section(repo) -> dict:
    reps = all_reports(repo, "resume", 50)
    if not reps:
        return {"available": False}
    r = reps[0]["report"]
    hist = _history(reps)
    return {"available": True, "analysis_id": reps[0]["id"], "score": reps[0]["score"], "label": r.get("score_label"), "skills": r.get("skills", []),
            "missing_sections": r.get("missing_sections", []), "project_count": len(r.get("projects", [])), "history": hist, "change": _change(hist),
            "criteria": [{"section": c["section"], "points": c["points"], "max_points": c["max_points"]} for c in r.get("criteria", [])]}


def skills_section(repo) -> dict:
    reps = all_reports(repo, "skills", 20)
    if not reps:
        return {"available": False}
    r = reps[0]["report"]
    groups = {k: [i["skill"] for i in r["items"] if i["status"] == k] for k in ("demonstrated", "partial", "claimed", "missing")}
    return {"available": True, "analysis_id": reps[0]["id"], "target_role": r["target_role"], "coverage_percent": r.get("coverage_percent"),
            "counts": r["counts"], "groups": groups, "sources_missing": r.get("sources_missing", []), "history": _history(reps)}


def internship_section(repo) -> dict:
    reps = all_reports(repo, "internship", 200)
    if not reps:
        return {"available": False}
    freq: dict[str, int] = {}
    for r in reps:
        for s in r["report"].get("required_skills", []):
            freq[s] = freq.get(s, 0) + 1
    matches = [r["report"]["match_percent"] for r in reps if r["report"].get("match_percent") is not None]
    return {"available": True, "count": len(reps),
            "top_skills": sorted(({"skill": k, "count": v, "share_percent": round(100 * v / len(reps))} for k, v in freq.items()), key=lambda x: (-x["count"], x["skill"]))[:12],
            "postings": [{"id": r["id"], "title": r["report"]["title"], "company": r["report"].get("company", ""), "match_percent": r["report"].get("match_percent"),
                          "required": len(r["report"].get("required_skills", [])), "missing": r["report"].get("missing_required", [])} for r in reps[:20]],
            "average_match": round(sum(matches) / len(matches), 1) if matches else None}


def scam_section(repo) -> dict:
    reps = all_reports(repo, "scam", 500)
    if not reps:
        return {"available": False}
    cats = {"Low": 0, "Medium": 0, "High": 0}
    for r in reps:
        c = r["report"].get("risk_category")
        if c in cats:
            cats[c] += 1
    return {"available": True, "count": len(reps), "by_category": cats,
            "reports": [{"id": r["id"], "title": r["title"], "score": r["score"], "category": r["report"].get("risk_category"), "created_at": r["created_at"]} for r in reps[:15]]}


def github_section(repo) -> dict:
    reps = all_reports(repo, "github", 20)
    if not reps:
        return {"available": False}
    r = reps[0]["report"]
    return {"available": True, "analysis_id": reps[0]["id"], "username": r.get("username"), "summary": r.get("summary", {}), "indicator_scores": r.get("indicator_scores", {}),
            "strengths": r.get("strengths", []), "weaknesses": r.get("weaknesses", []), "recommendations": r.get("recommendations", []),
            "documentation_assessment": r.get("documentation_assessment", ""), "history": _history(reps)}


def linkedin_section(repo) -> dict:
    reps = all_reports(repo, "linkedin", 50)
    if not reps:
        return {"available": False}
    r = reps[0]["report"]
    hist = _history(reps)
    return {"available": True, "analysis_id": reps[0]["id"], "score": reps[0]["score"], "label": r.get("score_label"), "missing_sections": r.get("missing_sections", []),
            "history": hist, "change": _change(hist),
            "sections": [{"section": c["section"], "points": c["points"], "max_points": c["max_points"]} for c in r.get("criteria", [])]}


def interview_section(repo) -> dict:
    s = interview_summary(repo)
    if not s["count"]:
        return {"available": False, "sessions": len(repo.list_sessions())}
    turns = s["turns"]
    series = [{"n": i + 1, "score": t["score"], "topic": t["topic"], "difficulty": t["difficulty"], "mode": t["mode"], "answered_at": t["answered_at"]} for i, t in enumerate(turns)]
    half = len(turns) // 2
    change = None
    if len(turns) >= 4:
        change = round(sum(t["score"] for t in turns[half:]) / len(turns[half:]) - sum(t["score"] for t in turns[:half]) / half, 1)
    return {"available": True, "answers": s["count"], "average": s["avg"], "sessions": len(repo.list_sessions()), "series": series,
            "topics": sorted(({"topic": k, "average": v["avg"], "count": v["count"]} for k, v in s["topics"].items()), key=lambda x: x["average"]),
            "change": change}


def readiness_section(repo) -> dict:
    reps = all_reports(repo, "readiness", 50)
    if not reps:
        return {"available": False}
    r = reps[0]["report"]
    return {"available": True, "analysis_id": reps[0]["id"], "overall": r.get("overall_score"), "band": r.get("overall_band"), "target_role": r.get("target_role"),
            "stages": [{"key": s["key"], "name": s["name"], "score": s["score"], "available": s["available"], "confidence": s["confidence"]} for s in r.get("stages", [])],
            "improvement_areas": (r.get("weak_areas", []) + r.get("next_steps", []))[:6], "critical_gaps": r.get("critical_gaps", []), "history": _history(reps)}


def roadmap_section(repo) -> dict:
    rm = repo.active_roadmap()
    if not rm:
        return {"available": False}
    tasks = repo.list_tasks(rm["id"])
    return {"available": True, "roadmap_id": rm["id"], "target_role": rm["target_role"], "difficulty": rm["difficulty"], **progress(tasks),
            "pending_tasks": [{"id": t["id"], "week": t["week"], "title": t["title"], "status": t["status"]} for t in tasks if t["status"] != "done"][:10],
            "completed_tasks": [{"id": t["id"], "week": t["week"], "title": t["title"], "completed_at": t["completed_at"]} for t in tasks if t["status"] == "done"]}


def build_overview(repo) -> dict:
    sections = {"resume": resume_section(repo), "skills": skills_section(repo), "internship": internship_section(repo), "scam": scam_section(repo),
                "github": github_section(repo), "linkedin": linkedin_section(repo), "interview": interview_section(repo),
                "readiness": readiness_section(repo), "roadmap": roadmap_section(repo)}
    used = [k for k, v in sections.items() if v.get("available")]
    return {"modules_with_data": len(used), "modules_total": len(sections), "modules_used": used, **sections}
