"""Weekly roadmap generation and adaptation.

Planning is deterministic: skills are ranked by gap priority (common.requirements.rank_gaps), one priority skill per week, each week
with a coding task and a mini-project task. AI (optional) only rewrites the task wording to fit the candidate's existing projects.
Adaptation keeps weeks where work has started, never regenerates a skill whose tasks are all done, and re-ranks the rest from current data.
"""
from __future__ import annotations

import logging
from typing import Any

from pydantic import ValidationError

from ai_engine import AIError, LLMProvider, extract_json
from modules.career_roadmap import templates as tpl
from modules.career_roadmap.schemas import AIRoadmapPersonalisation
from modules.common.requirements import build_requirements, rank_gaps, user_statuses

logger = logging.getLogger(__name__)


def pick_difficulty(ctx: dict) -> tuple[str, str]:
    """(difficulty, reason) from average evaluated interview/assessment score."""
    scores = [t["score"] for k in ("practice", "assessment") for t in ctx.get(k, {}).get("turns", [])]
    if not scores:
        return "applied", "No interview or assessment results yet, so the default 'applied' difficulty is used."
    avg = sum(scores) / len(scores)
    d = "foundation" if avg < 50 else "applied" if avg < 75 else "advanced"
    return d, f"Average evaluated answer score is {avg:.0f}/100 over {len(scores)} answer(s) -> {d}."


def ranked_skills(role: str, ctx: dict, internships: list[dict]) -> tuple[list[dict], str]:
    reqs = build_requirements(role, internships)
    statuses, src = user_statuses(ctx)
    if statuses is None:
        statuses, src = {}, "role profile only (no resume or verification data saved)"
    return rank_gaps(reqs, statuses), src


def _hours(base: float, difficulty: str) -> float:
    return round(base * tpl.LEVEL_HOURS[difficulty] * 2) / 2


def _week_tasks(week: int, skill: str, priority: str, difficulty: str, hours_cap: int, kind_override: str | None = None) -> list[dict]:
    if kind_override == "interview":
        obj, code, proj, outcome, hc, hp = tpl.INTERVIEW
        label = "interview practice"
    elif kind_override == "portfolio":
        obj, code, proj, outcome, hc, hp = tpl.PORTFOLIO
        label = "portfolio polish"
    else:
        obj, code, proj, outcome, hc, hp = tpl.T.get(skill) or tuple(x.format(skill=skill) if isinstance(x, str) else x for x in tpl.GENERIC)
        label = skill
    hc, hp = _hours(hc, difficulty), _hours(hp, difficulty)
    if hc + hp > hours_cap:  # scale down proportionally to the weekly time budget
        f = hours_cap / (hc + hp)
        hc, hp = max(1.0, round(hc * f * 2) / 2), max(1.0, round(hp * f * 2) / 2)
    prio = {"Critical": 1, "High": 2, "Medium": 3}.get(priority, 3)
    base = {"week": week, "skill": label, "objective": obj, "expected_outcome": outcome, "difficulty": difficulty, "priority": prio}
    return [{**base, "kind": "coding", "title": f"Week {week}: {label} - coding task", "description": f"{code} {tpl.LEVEL_NOTES[difficulty]}", "estimated_hours": hc},
            {**base, "kind": "project", "title": f"Week {week}: {label} - mini-project", "description": f"{proj} {tpl.LEVEL_NOTES[difficulty]}", "estimated_hours": hp}]


def _plan(skill_queue: list[dict], weeks: list[int], difficulty: str, hours_cap: int, ctx: dict) -> list[dict]:
    """Fill `weeks` (week numbers) from the ranked skills, then interview practice and portfolio weeks if weeks remain."""
    tasks: list[dict] = []
    extras: list[tuple[str, str, str | None]] = []
    weak_topics = [k for k, v in {**ctx.get("practice", {}).get("topics", {}), **ctx.get("assessment", {}).get("topics", {})}.items() if v["avg"] < 60]
    if weak_topics:
        extras.append(("interview practice", "High", "interview"))
    extras.append(("portfolio polish", "Medium", "portfolio"))
    slots = list(weeks)
    reserve = min(len(extras), max(0, len(slots) - 1))  # keep at least one week for skill work
    skill_slots = slots[: len(slots) - reserve] if reserve else slots
    for wk, g in zip(skill_slots, skill_queue):
        tasks += _week_tasks(wk, g["skill"], g["priority"], difficulty, hours_cap)
    free = skill_slots[len(skill_queue):] + slots[len(skill_slots):]
    for wk, (label, prio, kind) in zip(free, extras):
        tasks += _week_tasks(wk, label, prio, difficulty, hours_cap, kind)
    return tasks


def enrich(ai: LLMProvider | None, role: str, tasks: list[dict], projects: list[str]) -> tuple[list[dict], str]:
    """Optionally rewrite coding/project wording to build on the candidate's own projects. Fails soft."""
    if ai is None or not ai.is_configured:
        return tasks, "AI personalisation skipped: no AI key configured. Template tasks were used."
    weeks = sorted({t["week"] for t in tasks if t["kind"] == "coding" and t["skill"] not in ("interview practice", "portfolio polish")})
    if not weeks:
        return tasks, "No skill weeks to personalise."
    items = [{"week": t["week"], "skill": t["skill"], "coding_task": t["description"], "mini_project": next(x["description"] for x in tasks if x["week"] == t["week"] and x["kind"] == "project")}
             for t in tasks if t["kind"] == "coding" and t["week"] in weeks]
    prompt = (f"Role: {role}. Candidate's existing projects: {projects[:3] or 'none listed'}.\nRewrite each week's coding task and mini-project so they are concrete, "
              "realistic for a student and, where sensible, extend one of the candidate's existing projects. Keep each under 60 words, keep the same skill and scope note.\n"
              f"Weeks: {items}\nReply as JSON: {{\"weeks\": [{{\"week\": n, \"coding_task\": \"...\", \"mini_project\": \"...\"}}]}}")
    try:
        data = extract_json(ai.generate(prompt, temperature=0.4, json_mode=True).text)
        parsed = AIRoadmapPersonalisation.model_validate(data)
        by_week = {w.week: w.model_dump() for w in parsed.weeks}
    except (AIError, AttributeError, TypeError, ValueError, ValidationError) as exc:
        logger.warning("Roadmap AI personalisation failed: %s", exc)
        return tasks, f"AI personalisation unavailable ({exc}); template tasks were used."
    changed = 0
    for t in tasks:
        w = by_week.get(t["week"])
        txt = w.get("coding_task" if t["kind"] == "coding" else "mini_project") if w else None
        if isinstance(txt, str) and 15 < len(txt) < 700:
            t["description"] = txt.strip()
            changed += 1
    return tasks, f"AI personalised the wording of {changed} task(s); skills, order and time estimates are unchanged."


def generate(repo, role: str, weeks: int, hours: int, ctx: dict, internships: list[dict], ai: LLMProvider | None) -> int:
    queue, src = ranked_skills(role, ctx, internships)
    difficulty, why = pick_difficulty(ctx)
    tasks = _plan(queue, list(range(1, weeks + 1)), difficulty, hours, ctx)
    projects = [p["summary"] for p in ctx["resume"]["report"].get("projects", [])] if ctx.get("resume") else []
    tasks, ai_note = enrich(ai, role, tasks, projects)
    basis = {"status_source": src, "difficulty_reason": why, "ai_note": ai_note, "gap_count": len(queue),
             "top_gaps": [g["skill"] for g in queue[:6]], "internships_considered": len(internships)}
    rid = repo.create_roadmap(role, weeks, hours, difficulty, basis)
    repo.add_tasks(rid, tasks)
    return rid


def progress(tasks: list[dict]) -> dict[str, Any]:
    total = len(tasks)
    done = sum(t["status"] == "done" for t in tasks)
    wk: dict[int, list[dict]] = {}
    for t in tasks:
        wk.setdefault(t["week"], []).append(t)
    weekly = [{"week": w, "skill": ts[0]["skill"], "total": len(ts), "done": sum(t["status"] == "done" for t in ts),
               "percent": round(100 * sum(t["status"] == "done" for t in ts) / len(ts))} for w, ts in sorted(wk.items())]
    return {"total": total, "done": done, "in_progress": sum(t["status"] == "in_progress" for t in tasks),
            "pending": sum(t["status"] == "todo" for t in tasks), "percent": round(100 * done / total) if total else 0,
            "hours_total": sum(t["estimated_hours"] for t in tasks), "hours_done": sum(t["estimated_hours"] for t in tasks if t["status"] == "done"),
            "weekly": weekly}


def adapt(repo, roadmap: dict, ctx: dict, internships: list[dict]) -> dict:
    """Regenerate pending weeks from current data. Returns a summary of what changed."""
    tasks = repo.list_tasks(roadmap["id"])
    by_week: dict[int, list[dict]] = {}
    for t in tasks:
        by_week.setdefault(t["week"], []).append(t)
    locked = {w for w, ts in by_week.items() if any(t["status"] != "todo" for t in ts)}
    unlocked = [w for w in range(1, roadmap["weeks"] + 1) if w not in locked]
    kept_skills = {t["skill"] for w in locked for t in by_week[w]}
    completed = sorted({t["skill"] for t in tasks if all(x["status"] == "done" for x in tasks if x["skill"] == t["skill"])})
    difficulty, why = pick_difficulty(ctx)
    if not unlocked:
        return {"changed": False, "message": "Every week already has started or completed work, so there is nothing to re-plan.", "completed_skills": completed,
                "difficulty": roadmap["difficulty"], "removed": 0, "added": 0}
    queue, src = ranked_skills(roadmap["target_role"], ctx, internships)
    queue = [g for g in queue if g["skill"] not in kept_skills]
    old_pending = [t["id"] for w in unlocked for t in by_week.get(w, [])]
    new = [t for t in _plan(queue, unlocked, difficulty, roadmap["hours_per_week"], ctx) if t["skill"] not in kept_skills]
    repo.delete_tasks(old_pending)
    repo.add_tasks(roadmap["id"], new)
    basis = {**roadmap["basis"], "status_source": src, "difficulty_reason": why, "top_gaps": [g["skill"] for g in queue[:6]], "gap_count": len(queue),
             "ai_note": "Adaptation uses template wording (AI personalisation is applied only when a roadmap is first generated)."}
    repo.update_roadmap(roadmap["id"], difficulty, basis)
    msg = (f"Re-planned {len(unlocked)} unstarted week(s). Kept {len(locked)} week(s) with started or finished work. "
           f"Completed skills are never repeated ({', '.join(completed) or 'none yet'}). Difficulty: {roadmap['difficulty']} -> {difficulty}. {why}")
    return {"changed": True, "message": msg, "completed_skills": completed, "difficulty": difficulty, "removed": len(old_pending), "added": len(new)}
