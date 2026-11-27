"""Skill verification: classify each skill by the kind of evidence found, never by claims alone.

Evidence types
  listed   - named in a skills list (resume, LinkedIn). A claim, not proof.
  applied  - used in a project, job or GitHub repository.
  assessed - answered interview/assessment questions on the topic (average score 0-100).

Status rules (applied in order)
  demonstrated : (>= 2 applied sources) or (>= 1 applied and assessed >= 60); downgraded to partial if assessed < 40
  partial      : >= 1 applied source, or assessed >= 60 without applied evidence
  claimed      : only listed (or assessed 40-59 with no applied evidence)
  missing      : required for the target but no evidence at all
"""
from __future__ import annotations

from modules.common.requirements import build_requirements, coverage
from modules.common.skills import find_skills
from modules.skill_verification.schemas import Evidence, SkillItem, VerificationReport

LIMITATIONS = [
    "Evidence is matched against a built-in skill vocabulary; a skill outside it can never be verified here.",
    "Mentioning a skill in a project is treated as applied use. The tool cannot read your code to confirm depth.",
    "Interview evidence is only as strong as the number of questions answered on that topic.",
]


class NoEvidenceError(ValueError):
    """Raised when no evidence source has been analysed yet."""


def collect_evidence(ctx: dict) -> tuple[dict[str, list[Evidence]], list[str], list[str]]:
    ev: dict[str, list[Evidence]] = {}
    used: list[str] = []

    def add(skill: str, typ: str, source: str, detail: str):
        ev.setdefault(skill, []).append(Evidence(type=typ, source=source, detail=detail))

    if ctx.get("resume"):
        used.append("Resume analysis")
        rep = ctx["resume"]["report"]
        for s in rep.get("skills_listed", []):
            add(s, "listed", "resume", "Listed in the Skills section")
        for p in rep.get("projects", []):
            for s in p.get("technologies", []):
                add(s, "applied", "resume project", p["summary"][:70])
        for s in find_skills(" ".join(rep.get("experience", []))):
            add(s, "applied", "resume experience", "Mentioned in experience/internships")
    if ctx.get("github"):
        used.append("GitHub analysis")
        for r in ctx["github"]["report"].get("all_repositories", []):
            for s in find_skills(" ".join(filter(None, [r.get("name"), r.get("description"), r.get("language")]))):
                add(s, "applied", "GitHub", f"Repository '{r['name']}'")
    if ctx.get("linkedin"):
        used.append("LinkedIn analysis")
        rep, inp = ctx["linkedin"]["report"], ctx["linkedin"].get("input", {})
        for s in rep.get("skills_detected", []):
            add(s, "listed", "LinkedIn", "Listed on profile")
        for s in find_skills(" ".join([inp.get("projects", ""), inp.get("experience", "")])):
            add(s, "applied", "LinkedIn", "Mentioned in projects/experience")
    topics: dict[str, list[float]] = {}
    for key in ("practice", "assessment"):
        for topic, v in ctx.get(key, {}).get("topics", {}).items():
            topics.setdefault(topic, []).extend([v["avg"]] * v["count"])
    if topics:
        used.append("Interview / assessment results")
        for topic, scores in topics.items():
            avg = sum(scores) / len(scores)
            add(topic, "assessed", "interview", f"Average {avg:.0f}/100 over {len(scores)} answer(s)")
    all_sources = ["Resume analysis", "GitHub analysis", "LinkedIn analysis", "Interview / assessment results"]
    return ev, used, [s for s in all_sources if s not in used]


def classify(evidence: list[Evidence]) -> tuple[str, str]:
    applied = {(e.source, e.detail) for e in evidence if e.type == "applied"}
    listed = [e for e in evidence if e.type == "listed"]
    assessed = [float(e.detail.split("Average ")[1].split("/")[0]) for e in evidence if e.type == "assessed"]
    a = assessed[0] if assessed else None
    n_app = len(applied)
    if n_app >= 2 or (n_app >= 1 and a is not None and a >= 60):
        if a is not None and a < 40:
            return "partial", f"Used in {n_app} place(s), but interview answers on this topic were weak ({a:.0f}/100)."
        return "demonstrated", f"Used in {n_app} place(s)" + (f" and interview answers scored {a:.0f}/100." if a is not None else " (independent sources).")
    if n_app >= 1:
        return "partial", "Used in one project/repository only" + (f"; interview score {a:.0f}/100." if a is not None else "; no interview evidence yet.")
    if a is not None and a >= 60:
        return "partial", f"Understanding shown in interviews ({a:.0f}/100) but no project or repository evidence found."
    if listed or a is not None:
        return "claimed", "Listed on a profile or weakly assessed, with no project evidence." if listed else f"Weak interview performance ({a:.0f}/100) and no project evidence."
    return "missing", "Required for the target but no evidence found anywhere."


def verify(target_role: str, ctx: dict, internship_reports: list[dict]) -> VerificationReport:
    evidence, used, unused = collect_evidence(ctx)
    if not used:
        raise NoEvidenceError("No evidence found yet. Analyse a resume, GitHub profile or LinkedIn profile, or answer interview questions first.")
    reqs = build_requirements(target_role, internship_reports)
    items: list[SkillItem] = []
    for skill in sorted(set(evidence) | set(reqs)):
        ev = evidence.get(skill, [])
        status, why = classify(ev) if ev else ("missing", "Required for the target but no evidence found anywhere.")
        if not ev and skill not in reqs:
            continue
        items.append(SkillItem(skill=skill, status=status, required=skill in reqs, explanation=why, evidence=ev))
    order = {"demonstrated": 0, "partial": 1, "claimed": 2, "missing": 3}
    items.sort(key=lambda i: (order[i.status], not i.required, i.skill))
    counts = {k: sum(1 for i in items if i.status == k) for k in order}
    return VerificationReport(
        target_role=target_role, items=items, counts=counts,
        coverage_percent=coverage(reqs, {i.skill: i.status for i in items}),
        sources_used=used, sources_missing=unused,
        method=__doc__.split("Evidence types")[0].strip() + " See status rules in the module documentation: demonstrated = 2+ independent applied sources, "
               "or applied + assessed >= 60; partial = one applied source; claimed = listed only; missing = required but no evidence. "
               "Coverage = importance-weighted credit (1.0 / 0.6 / 0.3 / 0) over required skills.",
        limitations=LIMITATIONS)
