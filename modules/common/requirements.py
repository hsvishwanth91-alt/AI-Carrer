"""Builds the set of skills a target needs: role profile weights plus what saved internship postings require."""
from __future__ import annotations

from modules.common.roles import profile_for

# How much credit a skill status earns when measuring coverage of requirements.
STATUS_CREDIT = {"demonstrated": 1.0, "partial": 0.6, "claimed": 0.3, "missing": 0.0}


def build_requirements(role: str, internship_reports: list[dict] | None = None) -> dict[str, dict]:
    """{skill: {importance 1-3, internship_count, total_internships, from_role, from_internships}}.

    `internship_reports` are saved internship analyses ({'report': {'required_skills': [...], ...}}).
    A skill required by a posting but absent from the role profile gets importance 2 (an employer asked for it)."""
    prof = profile_for(role) if role else {}
    postings = [r["report"] for r in (internship_reports or []) if r.get("report")]
    counts: dict[str, int] = {}
    for rep in postings:
        for s in rep.get("required_skills", []):
            counts[s] = counts.get(s, 0) + 1
    out: dict[str, dict] = {}
    for s in set(prof) | set(counts):
        out[s] = {"importance": prof.get(s, 2), "internship_count": counts.get(s, 0), "total_internships": len(postings),
                  "from_role": s in prof, "from_internships": s in counts}
    return out


def coverage(requirements: dict[str, dict], statuses: dict[str, str]) -> float | None:
    """Importance-weighted credit (0-100). Skills with no recorded status count as missing."""
    total = sum(r["importance"] for r in requirements.values())
    if not total:
        return None
    got = sum(r["importance"] * STATUS_CREDIT.get(statuses.get(s, "missing"), 0.0) for s, r in requirements.items())
    return round(100 * got / total, 1)


def resume_statuses(resume_report: dict) -> dict[str, str]:
    """Resume-only fallback statuses: used in a project/experience -> partial; only listed -> claimed."""
    applied = set()
    for p in resume_report.get("projects", []):
        applied.update(p.get("technologies", []))
    from modules.common.skills import find_skills
    applied.update(find_skills(" ".join(resume_report.get("experience", []))))
    out = {s: "claimed" for s in resume_report.get("skills", [])}
    out.update({s: "partial" for s in applied})
    return out


def user_statuses(ctx: dict) -> tuple[dict[str, str] | None, str]:
    """Best available {skill: status} and where it came from: skill verification, else resume, else none."""
    if ctx.get("skills"):
        items = ctx["skills"]["report"].get("items", [])
        return {i["skill"]: i["status"] for i in items}, "skill verification"
    if ctx.get("resume"):
        return resume_statuses(ctx["resume"]["report"]), "resume (not yet verified)"
    return None, "none"


SEVERITY = {"missing": 3, "claimed": 2, "partial": 1}


def rank_gaps(requirements: dict[str, dict], statuses: dict[str, str]) -> list[dict]:
    """Requirements the user does not yet demonstrate, highest priority first.

    priority_score = severity x importance + 3 x share_of_saved_internships_requiring_it
      severity: missing 3, claimed 2, partial 1; importance 1-3.
    Critical: score >= 9, or missing and (core skill or required by >= half of saved internships). High: score >= 5. Medium otherwise."""
    out = []
    for skill, r in requirements.items():
        st = statuses.get(skill, "missing")
        if st == "demonstrated":
            continue
        share = r["internship_count"] / r["total_internships"] if r["total_internships"] else 0.0
        score = SEVERITY[st] * r["importance"] + 3 * share
        prio = "Critical" if score >= 9 or (st == "missing" and (r["importance"] == 3 or share >= 0.5)) else "High" if score >= 5 else "Medium"
        out.append({"skill": skill, "status": st, "importance": r["importance"], "internship_share": round(share, 2),
                    "priority_score": round(score, 2), "priority": prio, "internship_count": r["internship_count"],
                    "total_internships": r["total_internships"]})
    return sorted(out, key=lambda g: (-g["priority_score"], g["skill"]))
