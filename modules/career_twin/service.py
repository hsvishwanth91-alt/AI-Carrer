"""AI Career Twin: scenario simulation, skill priorities, match explanation, project ideas, weekly missions and progress forecast.

Honesty rules
  * Every number is computed from the user's saved records with the platform's own scoring helpers (common.requirements).
  * A what-if is a SCENARIO under stated rules, never a prediction. The rules mirror Skill Verification's status rules.
  * The forecast uses only completed activity with timestamps; with too little activity it says so instead of guessing.
  * AI (optional) only words explanations or proposes project ideas. Its output is validated and never changes a score.
Modules never import each other: all cross-module data arrives through `ctx` (common.context.load_context).
"""
from __future__ import annotations

import logging
import math
from datetime import date, datetime, timedelta
from typing import Any

from pydantic import ValidationError

from ai_engine import AIError, LLMProvider, extract_json
from modules.career_twin import seeds
from modules.career_twin.schemas import AIIdeas, AINarrative
from modules.common.requirements import STATUS_CREDIT, build_requirements, coverage, rank_gaps, user_statuses
from modules.common.skills import canonical

logger = logging.getLogger(__name__)

ACTION_LABELS = {
    "learn_skill": "Learn a skill (course or tutorial, no project yet)",
    "complete_project": "Complete a project that applies the skill",
    "gain_experience": "Gain experience (internship or work using the skill)",
    "pass_assessment": "Pass an interview/assessment on the skill (score of 60 or more)",
}
# {action: {from_status: to_status}}. Statuses not listed stay unchanged. Mirrors skill_verification's rules:
# listed = claimed; one applied source = partial; two applied sources, or applied + assessed >= 60 = demonstrated.
TRANSITIONS: dict[str, dict[str, str]] = {
    "learn_skill": {"missing": "claimed"},
    "complete_project": {"missing": "partial", "claimed": "partial", "partial": "demonstrated"},
    "gain_experience": {"missing": "partial", "claimed": "partial", "partial": "demonstrated"},
    "pass_assessment": {"missing": "partial", "claimed": "partial", "partial": "demonstrated"},
}
ACTION_RULES = {
    "learn_skill": "A skill you only studied becomes 'claimed' (credit 0.3). Studying alone is not evidence, so claimed skills do not move further.",
    "complete_project": "One applied project adds one applied evidence source: missing/claimed -> partial (0.6); partial -> demonstrated (1.0).",
    "gain_experience": "Work or internship use counts as one applied evidence source, exactly like a project: missing/claimed -> partial; partial -> demonstrated.",
    "pass_assessment": "An assessed score of 60+ counts like Skill Verification: with no applied evidence -> partial; with applied evidence -> demonstrated.",
}
WHATIF_DISCLAIMER = ("This is a scenario under the stated rules, not a prediction. Real skill statuses change only when evidence is saved "
                     "(resume, GitHub, interview results) and Skill Verification is re-run. Other readiness stages (assessment, interview) are not modelled here.")
BAND = [(75, "Strong match"), (50, "Partial match"), (0, "Weak match")]


# ---------------------------------------------------------------- shared helpers
def context_summary(ctx: dict) -> dict:
    statuses, src = user_statuses(ctx)
    return {"has_skill_data": statuses is not None, "status_source": src,
            "internships": [{"id": i["id"], "title": i["report"].get("title", "Untitled"), "company": i["report"].get("company", "")} for i in ctx["internships"]],
            "actions": [{"key": k, "label": ACTION_LABELS[k], "rule": ACTION_RULES[k]} for k in ACTION_LABELS]}


def _need_statuses(ctx: dict) -> tuple[dict[str, str], str]:
    statuses, src = user_statuses(ctx)
    if statuses is None:
        raise ValueError("No skill data yet. Analyse your resume (Resume Intelligence) and ideally run Skill Verification first.")
    return statuses, src


def _band(pct: float | None) -> str:
    return "Not enough data" if pct is None else next(label for floor, label in BAND if pct >= floor)


def _match(report: dict, statuses: dict[str, str]) -> float | None:
    req = report.get("required_skills", [])
    return round(100 * sum(STATUS_CREDIT.get(statuses.get(s, "missing"), 0) for s in req) / len(req), 1) if req else None


def apply_action(statuses: dict[str, str], action: str, skills: list[str]) -> dict[str, str]:
    out = dict(statuses)
    rule = TRANSITIONS[action]
    for s in skills:
        out[s] = rule.get(out.get(s, "missing"), out.get(s, "missing"))
    return out


# ---------------------------------------------------------------- A. what-if simulator
def what_if(role: str, actions: list[dict], ctx: dict) -> dict:
    statuses, src = _need_statuses(ctx)
    reqs = build_requirements(role, ctx["internships"])
    before_cov = coverage(reqs, statuses)
    cur, prev_cov, steps = dict(statuses), before_cov, []
    for a in actions:
        cur = apply_action(cur, a["action"], a["skills"])
        c = coverage(reqs, cur)
        steps.append({"action": a["action"], "label": ACTION_LABELS[a["action"]], "skills": a["skills"], "coverage_after": c,
                      "gain": None if c is None or prev_cov is None else round(c - prev_cov, 1),
                      "outside_requirements": [s for s in a["skills"] if s not in reqs]})
        prev_cov = c
    after_cov = coverage(reqs, cur)
    changed = [{"skill": s, "before": statuses.get(s, "missing"), "after": cur.get(s, "missing"), "required": s in reqs}
               for s in sorted(set(cur) | set(statuses)) if statuses.get(s, "missing") != cur.get(s, "missing")]
    gaps_b, gaps_a = rank_gaps(reqs, statuses), rank_gaps(reqs, cur)
    crit = lambda g: sum(1 for x in g if x["priority"] == "Critical")  # noqa: E731
    internships = [{"id": i["id"], "title": i["report"].get("title", "Untitled"), "company": i["report"].get("company", ""),
                    "before": _match(i["report"], statuses), "after": _match(i["report"], cur)} for i in ctx["internships"][:10]]
    for i in internships:
        i["gain"] = None if i["before"] is None or i["after"] is None else round(i["after"] - i["before"], 1)
    return {"target_role": role, "status_source": src,
            "coverage": {"before": before_cov, "after": after_cov, "gain": None if before_cov is None or after_cov is None else round(after_cov - before_cov, 1)},
            "gaps": {"before": len(gaps_b), "after": len(gaps_a), "critical_before": crit(gaps_b), "critical_after": crit(gaps_a)},
            "steps": steps, "skill_changes": changed, "internships": internships,
            "assumptions": [f"{ACTION_LABELS[k]}: {v}" for k, v in ACTION_RULES.items()] + [
                "Coverage = importance-weighted credit over the role profile plus skills required by your saved internships (demonstrated 1.0, partial 0.6, claimed 0.3, missing 0).",
                "Actions are applied in the order listed, so repeating an action on the same skill can raise its status twice."],
            "disclaimer": WHATIF_DISCLAIMER}


# ---------------------------------------------------------------- B. skill priority predictor
def _coverage_gain(reqs: dict, statuses: dict[str, str], skill: str, action: str) -> float:
    base = coverage(reqs, statuses) or 0.0
    return round((coverage(reqs, apply_action(statuses, action, [skill])) or 0.0) - base, 2)


def priorities(role: str, ctx: dict, limit: int = 8) -> dict:
    statuses, src = _need_statuses(ctx)
    reqs = build_requirements(role, ctx["internships"])
    total_importance = max(1, sum(x["importance"] for x in reqs.values()))
    out = []
    for g in rank_gaps(reqs, statuses):
        r = reqs[g["skill"]]
        gain_project = _coverage_gain(reqs, statuses, g["skill"], "complete_project")
        evidence = []
        evidence.append(f"Role profile weight {r['importance']}/3 for {role}" if r["from_role"] else "Not in the role profile; included because a saved internship requires it")
        if r["total_internships"]:
            evidence.append(f"Required by {r['internship_count']} of {r['total_internships']} saved internship(s)")
        evidence.append(f"Your current evidence level: {g['status']}")
        out.append({**g, "coverage_gain_if_project": gain_project,
                    "coverage_gain_if_demonstrated": round(100 * r["importance"] * (1 - STATUS_CREDIT[g["status"]]) / total_importance, 2),
                    "evidence": evidence})
    out.sort(key=lambda x: (-x["coverage_gain_if_project"], -x["priority_score"], x["skill"]))
    return {"target_role": role, "status_source": src, "coverage": coverage(reqs, statuses), "total_gaps": len(out), "skills": out[:limit],
            "method": ("Ranked by how many coverage points one applied project on the skill would add (importance-weighted), then by gap priority score. "
                       "Importance comes from curated role profiles and from what your saved internships require; it is a heuristic, not labour-market statistics.")}


# ---------------------------------------------------------------- C. job match explanation
def _skill_evidence_map(ctx: dict) -> dict[str, dict]:
    if not ctx.get("skills"):
        return {}
    return {i["skill"]: i for i in ctx["skills"]["report"].get("items", [])}


def explain_match(posting: dict, ctx: dict, ai: LLMProvider | None = None) -> dict:
    statuses, src = _need_statuses(ctx)
    rep = posting["report"]
    ev = _skill_evidence_map(ctx)
    resume_projects = ctx["resume"]["report"].get("projects", []) if ctx.get("resume") else []

    def row(skill: str, kind: str) -> dict:
        st = statuses.get(skill, "missing")
        lines = [f"{e['type']}: {e['source']} - {e['detail']}" for e in ev.get(skill, {}).get("evidence", [])][:4]
        if not lines and st == "claimed":
            lines = ["Listed on your profile; no project or interview evidence found"]
        if not lines and st == "partial":
            used = [p["summary"][:60] for p in resume_projects if skill in p.get("technologies", [])][:2]
            lines = [f"Used in project: {u}" for u in used] or ["Some applied use found in your resume"]
        if not lines:
            lines = ["No evidence found in any analysed source"]
        return {"skill": skill, "kind": kind, "status": st, "credit": STATUS_CREDIT.get(st, 0), "evidence": lines}

    req_rows = [row(s, "required") for s in rep.get("required_skills", [])]
    pref_rows = [row(s, "preferred") for s in rep.get("preferred_skills", [])]
    pct = _match(rep, statuses)
    strong = [r["skill"] for r in req_rows if r["status"] in ("demonstrated", "partial")]
    weak = [r["skill"] for r in req_rows if r["status"] in ("claimed", "missing")]
    parts = [f"{len(strong)} of {len(req_rows)} required skills have applied evidence ({', '.join(strong) or 'none'})."]
    if weak:
        parts.append(f"Weak or unproven: {', '.join(weak)}.")
    summary = " ".join(parts)
    out = {"internship_id": posting["id"], "title": rep.get("title", "Untitled"), "company": rep.get("company", ""), "match_percent": pct,
           "verdict": _band(pct), "status_source": src, "required": req_rows, "preferred": pref_rows, "strengths": strong, "gaps": weak,
           "saved_match_percent": rep.get("match_percent"), "saved_match_source": rep.get("match_source"),
           "match_note": (f"Internship Intelligence saved {rep['match_percent']:g}% when this posting was analysed (using: {rep.get('match_source')}). "
                          f"Your evidence has changed since, so this explanation recomputes it from the current data ({src}).")
           if rep.get("match_percent") is not None and rep.get("match_percent") != pct else None,
           "posting_notes": rep.get("experience_notes", []), "summary": summary, "summary_source": "rules", "ai_note": None,
           "method": "Match % = average credit over the posting's required skills (demonstrated 1.0, partial 0.6, claimed 0.3, missing 0). Verdict: 75+ strong, 50-74 partial, below 50 weak.",
           "limitations": ["Skills come from a fixed vocabulary; requirements outside it are not evaluated.",
                           "A match score describes evidence in your saved data. It does not predict whether you would be selected."]}
    if ai is not None:
        out["ai_note"] = _narrate(ai, out)
        if out["ai_note"] and not out["ai_note"].startswith("AI wording unavailable"):
            out["summary"], out["summary_source"], out["ai_note"] = out.pop("_ai_summary"), "ai", "AI rewrote the summary from the evidence above; scores are unchanged."
        out.pop("_ai_summary", None)
    return out


def _narrate(ai: LLMProvider, result: dict) -> str:
    if not ai.is_configured:
        return "AI wording unavailable: no OpenRouter key is configured. The rule-based summary is shown."
    facts = {"title": result["title"], "match_percent": result["match_percent"], "verdict": result["verdict"],
             "required": [{"skill": r["skill"], "status": r["status"], "evidence": r["evidence"][:2]} for r in result["required"]]}
    prompt = ("TASK: match_narrative\nExplain in 3-4 plain sentences why this candidate does or does not match this internship. "
              "Use ONLY the facts below. Do not invent skills, projects, employers, numbers or advice not supported by them. "
              f"Facts: {facts}\nReply as JSON: {{\"summary\": \"...\"}}")
    try:
        parsed = AINarrative.model_validate(extract_json(ai.generate(prompt, temperature=0.2, json_mode=True).text))
    except (AIError, ValidationError, TypeError, ValueError) as exc:
        logger.warning("Match narrative failed (%s)", type(exc).__name__)
        return "AI wording unavailable right now. The rule-based summary is shown."
    result["_ai_summary"] = parsed.summary.strip()
    return "ok"


# ---------------------------------------------------------------- D. project idea generator
def _idea_from_seed(seed: dict, gap_skills: list[str], projects: list[dict]) -> dict:
    covered = [s for s in seed["skills"] if s in gap_skills]
    base = next((p for p in projects if set(p.get("technologies", [])) & set(seed["skills"])), None)
    return {"title": seed["title"], "pitch": seed["pitch"], "skills": covered, "also_uses": [s for s in seed["skills"] if s not in covered],
            "deliverables": seed["deliverables"], "evidence_to_show": seed["evidence"], "estimated_hours": seed["hours"], "difficulty": seed["difficulty"],
            "builds_on": base["summary"][:80] if base else None, "source": "template"}


def project_ideas(role: str, ctx: dict, count: int = 3, ai: LLMProvider | None = None) -> dict:
    statuses, src = _need_statuses(ctx)
    reqs = build_requirements(role, ctx["internships"])
    gaps = rank_gaps(reqs, statuses)
    if not gaps:
        return {"target_role": role, "status_source": src, "gap_skills": [], "ideas": [], "ai_note": None,
                "message": "No skill gaps found for this role: every required skill is already demonstrated."}
    gap_skills = [g["skill"] for g in gaps[:10]]
    weight = {g["skill"]: g["priority_score"] for g in gaps}
    projects = ctx["resume"]["report"].get("projects", []) if ctx.get("resume") else []
    ideas: list[dict] = []
    ai_note = None
    if ai is not None:
        ideas, ai_note = _ai_ideas(ai, role, gap_skills[:6], projects, count)
    # Template ideas fill the remainder, greedy by uncovered gap weight so ideas do not all target the same skill.
    covered = {s for i in ideas for s in i["skills"]}
    pool = [s for s in seeds.SEEDS if set(s["skills"]) & set(gap_skills)]
    used = {i["title"] for i in ideas}
    while len(ideas) < count and pool:
        best = max(pool, key=lambda s: (sum(weight.get(k, 0) for k in s["skills"] if k in gap_skills and k not in covered), -len(s["skills"]), s["title"]))
        pool.remove(best)
        if best["title"] in used:
            continue
        idea = _idea_from_seed(best, gap_skills, projects)
        ideas.append(idea)
        covered |= set(idea["skills"])
        used.add(best["title"])
    while len(ideas) < count:  # no seed covers the remaining gaps: generic, still gap-specific
        s = next((g for g in gap_skills if g not in covered), gap_skills[len(ideas) % len(gap_skills)])
        ideas.append(seeds.generic_idea(s))
        covered.add(s)
    return {"target_role": role, "status_source": src, "gap_skills": gap_skills, "ideas": ideas[:count], "ai_note": ai_note, "message": None}


def _ai_ideas(ai: LLMProvider, role: str, gap_skills: list[str], projects: list[dict], count: int) -> tuple[list[dict], str]:
    if not ai.is_configured:
        return [], "AI ideas skipped: no OpenRouter key is configured. Template ideas were used."
    prompt = (f"TASK: project_ideas\nRole: {role}. Skill gaps to close: {gap_skills}. Candidate's existing projects: {[p['summary'][:80] for p in projects[:3]] or 'none'}.\n"
              f"Propose {count} distinct, realistic student projects (10-30 hours each), each targeting 1-3 of the gap skills and different from the existing projects. "
              "Use only skills from the gap list in 'skills'. Reply as JSON: {\"ideas\": [{\"title\": \"...\", \"pitch\": \"...\", \"skills\": [\"...\"], \"deliverables\": [\"...\", \"...\"]}]}")
    try:
        parsed = AIIdeas.model_validate(extract_json(ai.generate(prompt, temperature=0.7, json_mode=True).text))
    except (AIError, ValidationError, TypeError, ValueError) as exc:
        logger.warning("AI project ideas failed (%s)", type(exc).__name__)
        return [], "AI ideas unavailable right now; template ideas were used."
    out = []
    for i in parsed.ideas:
        skills = [c for c in (canonical(s) for s in i.skills) if c in gap_skills]
        if not skills:
            continue
        out.append({"title": i.title.strip(), "pitch": i.pitch.strip(), "skills": list(dict.fromkeys(skills)), "also_uses": [],
                    "deliverables": [d.strip() for d in i.deliverables][:5],
                    "evidence_to_show": ["Public repository with a README", "At least one automated test", "A measurable result in the README"],
                    "estimated_hours": None, "difficulty": "applied", "builds_on": None, "source": "ai"})
    return out[:count], (f"{len(out[:count])} idea(s) written by the AI model and restricted to your gap skills; effort is not estimated for AI ideas." if out
                         else "The AI reply contained no usable ideas; template ideas were used.")


# ---------------------------------------------------------------- E. weekly missions
KIND_HOURS = {"learn": 2.5, "build": 3.5, "verify": 1.0, "evidence": 1.5}


def week_start(today: date | None = None) -> str:
    d = today or date.today()
    return (d - timedelta(days=d.weekday())).isoformat()


def plan_missions(role: str, ctx: dict, hours_per_week: int) -> dict:
    statuses, src = _need_statuses(ctx)
    reqs = build_requirements(role, ctx["internships"])
    gaps = rank_gaps(reqs, statuses)
    missions: list[dict] = []
    budget = float(hours_per_week)

    def add(kind: str, skill: str, title: str, desc: str, reason: str):
        nonlocal budget
        h = min(KIND_HOURS[kind], budget)
        if h < 1.0:
            return
        budget -= h
        missions.append({"title": title, "description": desc, "skill": skill, "kind": kind, "estimated_hours": round(h * 2) / 2, "reason": reason})

    for g in gaps[:3]:
        s = g["skill"]
        why = f"{g['priority']} gap: status '{g['status']}', priority score {g['priority_score']}."
        if g["status"] == "missing":
            add("learn", s, f"Learn the core of {s}", seeds.learn_text(s), why)
        add("build", s, f"Apply {s} in a small build", seeds.build_text(s), why)
    if gaps:
        t = gaps[0]["skill"]
        add("verify", t, f"Practise an interview on {t}", f"Open the Adaptive Interviewer, choose the topic '{t}', and answer 3 questions in your own words. Aim to explain why, not just what.",
            "Interview answers become 'assessed' evidence in Skill Verification.")
    proj = ctx["resume"]["report"].get("projects", []) if ctx.get("resume") else []
    nolink = [p for p in proj if not p.get("has_link")]
    if nolink:
        add("evidence", "", "Add public evidence to a project", f"Publish '{nolink[0]['summary'][:50]}' on GitHub with a README (purpose, setup, usage) and add the link to your resume.",
            f"{len(nolink)} resume project(s) have no link, so recruiters cannot verify them.")
    if not missions:
        return {"target_role": role, "status_source": src, "missions": [], "message": "No gaps found for this role, so there is nothing to plan.", "hours_budget": hours_per_week}
    return {"target_role": role, "status_source": src, "missions": missions, "hours_budget": hours_per_week,
            "hours_planned": round(sum(m["estimated_hours"] for m in missions), 1), "message": None}


# ---------------------------------------------------------------- F. progress forecast
def _day(ts: str | None) -> date | None:
    try:
        return datetime.fromisoformat(ts.replace("Z", "")[:19]).date() if ts else None
    except ValueError:
        return None


def _monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


def forecast(role: str | None, ctx: dict, missions: list[dict], roadmap_done: list[dict], open_roadmap: int,
             readiness_history: list[dict], today: date | None = None) -> dict:
    today = today or date.today()
    done_m = [m for m in missions if m["status"] == "done" and _day(m.get("completed_at"))]
    events = [(_day(m["completed_at"]), "mission", m["estimated_hours"]) for m in done_m] + \
             [(_day(t["completed_at"]), "roadmap", t["estimated_hours"]) for t in roadmap_done if _day(t.get("completed_at"))]
    open_m = sum(1 for m in missions if m["status"] == "todo")
    result: dict[str, Any] = {"available": bool(events or readiness_history or missions), "target_role": role, "history": readiness_history,
                              "totals": {"missions_done": len(done_m), "roadmap_tasks_done": len(roadmap_done), "hours_done": round(sum(e[2] for e in events), 1)},
                              "open_items": {"missions": open_m, "roadmap_tasks": open_roadmap}}
    weeks = []
    for k in range(7, -1, -1):
        ws = _monday(today) - timedelta(weeks=k)
        sel = [e for e in events if ws <= e[0] < ws + timedelta(days=7)]
        weeks.append({"week_start": ws.isoformat(), "missions_done": sum(e[1] == "mission" for e in sel), "roadmap_done": sum(e[1] == "roadmap" for e in sel),
                      "hours_done": round(sum(e[2] for e in sel), 1)})
    result["weekly_activity"] = weeks
    assumptions = ["Only activities you marked as done are counted (weekly missions and roadmap tasks, by their completion date).",
                   "Pace = completed items per week, from your first completed week up to the current week. At least 2 weeks of history are required.",
                   "The completion estimate assumes your pace stays the same and counts every open mission and roadmap task as one item. It is arithmetic, not a prediction of results."]
    pace = eta = None
    if events:
        first = _monday(min(e[0] for e in events))
        span = (_monday(today) - first).days // 7 + 1
        if span >= 2:
            raw_pace = len(events) / span  # unrounded, so the estimate is not skewed by display rounding
            pace = round(raw_pace, 2)
            open_total = open_m + open_roadmap
            eta = 0 if not open_total else math.ceil(open_total / raw_pace - 1e-9)
        result["activity_span_weeks"] = span
    result["pace_per_week"] = pace
    result["eta_weeks_to_finish_open_items"] = eta
    result["pace_note"] = (None if pace is not None else
                           "Not enough activity to estimate a pace yet: complete missions or roadmap tasks across at least 2 different weeks.")
    # Scenario: credit completed learn/build missions as evidence, if (and only if) they are later verified.
    scenario = None
    statuses, _ = user_statuses(ctx)
    if statuses is not None and role and done_m:
        reqs = build_requirements(role, ctx["internships"])
        cur = dict(statuses)
        for m in sorted(done_m, key=lambda x: x["completed_at"]):
            sk = canonical(m["skill"]) if m["skill"] else None
            if sk and m["kind"] in ("learn", "build"):
                cur = apply_action(cur, "learn_skill" if m["kind"] == "learn" else "complete_project", [sk])
        scenario = {"coverage_now": coverage(reqs, statuses), "coverage_if_completed_work_is_verified": coverage(reqs, cur),
                    "note": "Scenario only: 'learn' missions are credited as claimed and 'build' missions as one applied project. "
                            "Your real statuses will not change until the work is visible in your resume or GitHub and Skill Verification is re-run."}
    result["scenario"] = scenario
    result["assumptions"] = assumptions
    return result
