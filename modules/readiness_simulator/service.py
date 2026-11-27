"""Internship readiness simulation. Everything here is deterministic and explainable.

Stage weights: A Resume screening 30, B Technical assessment 30, C Project evaluation 20, D Interview evaluation 20.
Each stage score = weighted mean of its AVAILABLE components (components without data are listed as unavailable and
excluded, never scored). Overall = weighted mean of available stages, and is only reported when stages worth at least
50 of the 100 weight points are available. This is an estimate of preparation, not a prediction of selection.
"""
from __future__ import annotations

from modules.common.requirements import STATUS_CREDIT, build_requirements, user_statuses
from modules.common.text import PROBLEM_RE
from modules.readiness_simulator.schemas import Component, ReadinessReport, StageResult

STAGE_WEIGHTS = {"A": 30, "B": 30, "C": 20, "D": 20}
MIN_OVERALL_WEIGHT = 50
MIN_INTERVIEW_ANSWERS = 3
DISCLAIMER = ("This is an explainable estimate of preparation based on the data you have saved. It does not predict or guarantee "
              "selection, interviews or employment, and real selection processes differ by company.")
ACTIONS = {
    "coverage": "Close the highest-priority skill gaps (see critical gaps) with one small project per skill.",
    "resume_quality": "Raise the resume score: add missing sections, measurable results and links (see Resume Intelligence).",
    "project_relevance": "Make projects relevant: build or rewrite projects that use the skills this role requires.",
    "linkedin": "Improve the LinkedIn profile using its missing-section list.",
    "assessment": "Practise the topics you answered weakly in the assessment, then retake it.",
    "tech_relevance": "Use more of the role's core technologies inside your projects and name them in the description.",
    "problem_solving": "For each project state the problem, what you did, and a measurable result.",
    "documentation": "Improve README files: purpose, setup, usage, screenshots (see GitHub Analyzer recommendations).",
    "evidence_links": "Add a GitHub or demo link to every project on your resume.",
    "interview_score": "Do more interview practice on weak topics and study the model answers.",
    "interview_reasoning": "Explain why and compare trade-offs in answers, not only what.",
    "interview_clarity": "Structure answers: definition, how it works, example, trade-off.",
}


def _comp(key, name, weight, score, expl) -> Component:
    return Component(key=key, name=name, weight=weight, score=None if score is None else round(float(score), 1), explanation=expl)


def _stage(key: str, name: str, comps: list[Component], missing: list[str], notes: list[str] | None = None, unavailable_msg: str = "") -> StageResult:
    avail = [c for c in comps if c.score is not None]
    total_w = sum(c.weight for c in comps)
    avail_w = sum(c.weight for c in avail)
    if not avail:
        return StageResult(key=key, name=name, weight=STAGE_WEIGHTS[key], available=False, score=None, coverage_percent=0, confidence="n/a",
                           calculation=unavailable_msg or "Unavailable: no data for any component of this stage.", components=comps,
                           missing_evidence=missing, notes=notes or [])
    score = round(sum(c.weight * c.score for c in avail) / avail_w, 1)
    cov = round(100 * avail_w / total_w, 0)
    parts = " + ".join(f"{c.weight:g}x{c.score:g}" for c in avail)
    calc = f"({parts}) / {avail_w:g} = {score}" + ("" if avail_w == total_w else f"  [{total_w - avail_w:g} of {total_w:g} weight points unavailable and excluded]")
    return StageResult(key=key, name=name, weight=STAGE_WEIGHTS[key], available=True, score=score, coverage_percent=cov,
                       confidence="High" if cov >= 90 else "Medium" if cov >= 60 else "Low", calculation=calc, components=comps,
                       missing_evidence=missing, notes=notes or [])


def _requirements(role: str, posting: dict | None) -> tuple[dict[str, dict], str]:
    if posting:
        rep = posting["report"]
        reqs = {s: {"importance": 3, "internship_count": 1, "total_internships": 1} for s in rep.get("required_skills", [])}
        for s in rep.get("preferred_skills", []):
            reqs.setdefault(s, {"importance": 1, "internship_count": 0, "total_internships": 1})
        if reqs:
            return reqs, f"Selected internship '{rep.get('title')}' (required skills weight 3, preferred weight 1)"
    return build_requirements(role, []), f"Role profile for {role} (no internship selected or no skills extracted from it)"


def stage_a(role: str, ctx: dict, reqs: dict[str, dict]) -> StageResult:
    resume = ctx.get("resume")
    if not resume:
        return _stage("A", "Resume screening", [], ["Resume analysis"], unavailable_msg="Unavailable: no resume has been analysed.")
    rep = resume["report"]
    statuses, src = user_statuses(ctx)
    total = sum(r["importance"] for r in reqs.values())
    cov = 100 * sum(r["importance"] * STATUS_CREDIT.get(statuses.get(s, "missing"), 0) for s, r in reqs.items()) / total if total else None
    missing_kw = [s for s in reqs if s not in set(rep.get("skills", []))]
    c1 = _comp("coverage", "Required-skill coverage", 45, cov,
               f"Importance-weighted credit (demonstrated 1.0, partial 0.6, claimed 0.3, missing 0) over {len(reqs)} required skills, using {src}."
               + (f" Not found on resume: {', '.join(missing_kw[:8])}." if missing_kw else ""))
    c2 = _comp("resume_quality", "Resume quality score", 20, resume["score"], "The 100-point resume rubric score from Resume Intelligence.")
    projects = rep.get("projects", [])[:3]
    if projects:
        rel = [1 if set(p.get("technologies", [])) & set(reqs) else 0 for p in projects]
        c3 = _comp("project_relevance", "Project relevance", 25, 100 * sum(rel) / len(rel),
                   f"{sum(rel)} of {len(rel)} projects use at least one required skill.")
    else:
        c3 = _comp("project_relevance", "Project relevance", 25, None, "Unavailable: no projects were detected in the resume.")
    li = ctx.get("linkedin")
    c4 = _comp("linkedin", "Profile presentation (LinkedIn)", 10, li["score"] if li else None,
               "LinkedIn quality score." if li else "Unavailable: no LinkedIn analysis saved.")
    notes = [f"Skills data source: {src}."]
    return _stage("A", "Resume screening", [c1, c2, c3, c4], [m for m in ["LinkedIn analysis" if not li else "", "Skill verification (using resume-only statuses)" if not ctx.get("skills") else ""] if m], notes)


def stage_b(role: str, ctx: dict, repo_sessions: list[dict]) -> StageResult:
    done = [s for s in repo_sessions if s["answered_count"] > 0]
    if not done:
        return _stage("B", "Technical assessment", [], ["Technical assessment answers"],
                      unavailable_msg="Unavailable: no technical assessment has been taken. Start one in the Adaptive Interviewer page (Assessment tab).")
    s = next((x for x in done if x["role"] == role), done[0])
    t = s["turns"]
    answered = [x for x in t if x["score"] is not None]
    total = sum(x["score"] for x in answered)
    score = total / len(t)
    unanswered = len(t) - len(answered)
    c = _comp("assessment", "Assessment answers", 100, score,
              f"Mean of {len(t)} question scores ({len(answered)} answered; each unanswered question counts as 0)."
              + (f" {unanswered} unanswered." if unanswered else ""))
    by_topic: dict[str, list[float]] = {}
    for x in t:
        by_topic.setdefault(x["topic"], []).append(x["score"] or 0)
    notes = [f"Assessment #{s['id']} for {s['role']}."] + ([f"Taken for a different role ({s['role']}); no assessment for {role} exists."] if s["role"] != role else [])
    notes += [f"{k}: {sum(v) / len(v):.0f}/100" for k, v in by_topic.items()]
    return _stage("B", "Technical assessment", [c], [], notes)


def stage_c(role: str, ctx: dict, reqs: dict[str, dict]) -> StageResult:
    projects = (ctx["resume"]["report"].get("projects", []) if ctx.get("resume") else [])[:3]
    gh = ctx.get("github")
    missing: list[str] = []
    if projects:
        rel = [min(1.0, len(set(p.get("technologies", [])) & set(reqs)) / 3) for p in projects]
        c1 = _comp("tech_relevance", "Technical relevance", 40, 100 * sum(rel) / 3,
                   "Per project: share of 3 required technologies it uses (capped at 1). Averaged over 3 project slots; an empty slot counts as 0.")
        ps = []
        for p in projects:
            txt = p.get("text", "")
            ps.append((40 if PROBLEM_RE.search(txt) else 0) + (20 if p.get("has_action_verb") else 0) + (40 if p.get("has_metric") else 0))
        c2 = _comp("problem_solving", "Problem solving and outcomes", 30, sum(ps) / 3,
                   "Per project: states a problem/goal 40, describes actions 20, reports a measurable result 40. Averaged over 3 slots.")
        linked = sum(1 for p in projects if p.get("has_link"))
        c4 = _comp("evidence_links", "Public evidence links", 15, 100 * linked / len(projects), f"{linked} of {len(projects)} projects include a link.")
        missing += [f"Project '{p['summary'][:40]}': no link" for p in projects if not p.get("has_link")]
        missing += [f"Project '{p['summary'][:40]}': no measurable result" for p in projects if not p.get("has_metric")]
        if len(projects) < 3:
            missing.append(f"Only {len(projects)} project(s) detected; 3 are counted")
    else:
        c1 = _comp("tech_relevance", "Technical relevance", 40, None, "Unavailable: no projects in the analysed resume.")
        c2 = _comp("problem_solving", "Problem solving and outcomes", 30, None, "Unavailable: no projects in the analysed resume.")
        c4 = _comp("evidence_links", "Public evidence links", 15, None, "Unavailable: no projects in the analysed resume.")
        missing.append("Resume projects")
    doc = gh["report"].get("indicator_scores", {}).get("documentation") if gh else None
    c3 = _comp("documentation", "Documentation (GitHub READMEs)", 15, doc,
               "GitHub documentation indicator from the GitHub Analyzer." if doc is not None else
               ("Unavailable: GitHub analysis has no documentation indicator." if gh else "Unavailable: no GitHub analysis saved."))
    if gh is None:
        missing.append("GitHub analysis")
    return _stage("C", "Project evaluation", [c1, c2, c3, c4], missing, unavailable_msg="Unavailable: no resume projects and no GitHub analysis.")


def stage_d(ctx: dict) -> StageResult:
    turns = ctx["practice"]["turns"]
    n = len(turns)
    if n < MIN_INTERVIEW_ANSWERS:
        return _stage("D", "Interview evaluation", [], [f"At least {MIN_INTERVIEW_ANSWERS} answered practice questions (have {n})"],
                      unavailable_msg=f"Unavailable: {n} answered practice question(s); at least {MIN_INTERVIEW_ANSWERS} are needed for a meaningful score.")
    def avg(k):
        v = [t["evaluation"]["scores"][k] for t in turns if t.get("evaluation") and k in t["evaluation"].get("scores", {})]
        return 10 * sum(v) / len(v) if v else None
    c1 = _comp("interview_score", "Average answer score", 50, ctx["practice"]["avg"], f"Mean overall score of {n} practice answers.")
    c2 = _comp("interview_reasoning", "Reasoning and problem solving", 30, avg("reasoning_problem_solving"), "Mean reasoning criterion (0-10) x 10.")
    c3 = _comp("interview_clarity", "Clarity of explanation", 20, avg("clarity_explanation"), "Mean clarity criterion (0-10) x 10.")
    first, last = turns[: n // 2], turns[n // 2:]
    notes = []
    if n >= 4:
        a, b = sum(t["score"] for t in first) / len(first), sum(t["score"] for t in last) / len(last)
        notes.append(f"Trend: first half {a:.0f}, second half {b:.0f} ({'improving' if b > a + 3 else 'declining' if b < a - 3 else 'stable'}).")
    weak = sorted(ctx["practice"]["topics"].items(), key=lambda kv: kv[1]["avg"])[:2]
    notes += [f"Weakest topic: {k} ({v['avg']:.0f}/100)" for k, v in weak]
    return _stage("D", "Interview evaluation", [c1, c2, c3], [], notes)


def _gaps(reqs: dict[str, dict], statuses: dict[str, str] | None) -> list[dict]:
    if statuses is None:
        return []
    out = []
    for s, r in reqs.items():
        st = statuses.get(s, "missing")
        if st in ("missing", "claimed") and r["importance"] >= 2:
            out.append({"skill": s, "status": st, "importance": r["importance"]})
    return sorted(out, key=lambda g: (-g["importance"], g["status"] != "missing", g["skill"]))[:8]


def simulate(role: str, ctx: dict, posting: dict | None, sessions: list[dict]) -> ReadinessReport:
    """`sessions` = assessment sessions newest first, each with a 'turns' list (see router)."""
    reqs, req_src = _requirements(role, posting)
    stages = [stage_a(role, ctx, reqs), stage_b(role, ctx, sessions), stage_c(role, ctx, reqs), stage_d(ctx)]
    avail = [s for s in stages if s.available]
    avail_w = sum(s.weight for s in avail)
    if avail_w >= MIN_OVERALL_WEIGHT:
        overall = round(sum(s.weight * s.score for s in avail) / avail_w, 1)
        calc = "(" + " + ".join(f"{s.weight}x{s.score:g} [{s.key}]" for s in avail) + f") / {avail_w} = {overall}"
        if avail_w < 100:
            calc += f". Stages without data ({', '.join(s.key for s in stages if not s.available)}) are excluded, so this estimate has lower confidence."
        band = "Strong readiness indicators" if overall >= 75 else "Developing" if overall >= 55 else "Early stage"
    else:
        overall, band = None, "Not enough data"
        calc = (f"Unavailable: only {avail_w} of 100 stage weight points have data; at least {MIN_OVERALL_WEIGHT} are needed "
                "(for example Resume screening + Technical assessment).")
    strong, weak = [], []
    for s in avail:
        for c in s.components:
            if c.score is not None:
                (strong if c.score >= 75 else weak if c.score < 50 else []).append(f"{s.name}: {c.name} ({c.score:g}/100)")
    statuses, _ = user_statuses(ctx)
    gaps = _gaps(reqs, statuses)
    steps: list[str] = []
    for s in stages:
        if not s.available:
            steps.append({"A": "Analyse your resume (Resume Intelligence) to unlock resume screening.",
                          "B": "Take a technical assessment in the Adaptive Interviewer (Assessment tab).",
                          "C": "Analyse your resume projects and GitHub profile to unlock project evaluation.",
                          "D": f"Answer at least {MIN_INTERVIEW_ANSWERS} practice interview questions."}[s.key])
    weak_keys = sorted([(c.score, c.key) for s in avail for c in s.components if c.score is not None and c.score < 60])
    steps += [ACTIONS[k] for _, k in weak_keys if k in ACTIONS][:4]
    if gaps:
        steps.append("Prioritise these skills first: " + ", ".join(g["skill"] for g in gaps[:4]) + ".")
    plan = []
    if steps:
        plan.append({"timeframe": "This week", "focus": "Unlock missing data and fix the weakest area", "actions": steps[:2]})
    if len(steps) > 2:
        plan.append({"timeframe": "Next 2 weeks", "focus": "Strengthen weak components", "actions": steps[2:4]})
    if len(steps) > 4 or gaps:
        plan.append({"timeframe": "Weeks 3-4", "focus": "Close skill gaps with evidence", "actions": steps[4:] or [f"Build a small project that demonstrates {gaps[0]['skill']}."] if gaps else steps[4:]})
    plan.append({"timeframe": "After that", "focus": "Re-run this simulation", "actions": ["Re-run the readiness simulation to see which scores changed, and generate or adapt your roadmap."]})
    sources = [{"source": name, "available": bool(ctx.get(key)), "latest_id": (ctx[key]["id"] if ctx.get(key) else None)}
               for name, key in (("Resume analysis", "resume"), ("Skill verification", "skills"), ("Gap analysis", "gap"),
                                 ("GitHub analysis", "github"), ("LinkedIn analysis", "linkedin"), ("Readiness history", "readiness"))]
    sources.append({"source": "Practice interview answers", "available": ctx["practice"]["count"] > 0, "latest_id": None, "count": ctx["practice"]["count"]})
    sources.append({"source": "Technical assessments", "available": bool(sessions and any(s["answered_count"] for s in sessions)), "latest_id": None})
    return ReadinessReport(target_role=role, internship_title=posting["report"].get("title") if posting else None, overall_score=overall,
                           overall_band=band, overall_calculation=calc, stages=stages, strong_areas=strong, weak_areas=weak, critical_gaps=gaps,
                           next_steps=steps, improvement_plan=plan, data_sources=sources, requirement_source=req_src, disclaimer=DISCLAIMER)
