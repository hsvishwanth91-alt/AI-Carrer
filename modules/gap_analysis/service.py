"""Career gap analysis: rank the target's requirements the user does not yet demonstrate.

priority_score = severity x importance + 3 x share_of_saved_internships_requiring_it
  severity: missing 3, claimed 2, partial 1          importance: 3 core, 2 important, 1 useful (role profile)
  Critical: score >= 9, or missing and (core skill or required by >= half of saved internships)
  High: score >= 5          Medium: otherwise
"""
from __future__ import annotations

from modules.common.requirements import build_requirements, coverage, rank_gaps
from modules.gap_analysis.schemas import Gap, GapReport

ACTIONS = {
    "missing": "Learn the fundamentals, then build a small project that uses it and put it on GitHub.",
    "claimed": "You list this but show no proof. Use it in a project, link the repository, and practise explaining it.",
    "partial": "Strengthen it: add a second project or deepen the existing one, and practise interview questions on it.",
}


def analyze(target_role: str, statuses: dict[str, str], source: str, internship_reports: list[dict]) -> GapReport:
    reqs = build_requirements(target_role, internship_reports)
    ranked = rank_gaps(reqs, statuses)
    gaps = []
    for g in ranked:
        bits = [f"{g['status']} (needed at importance {g['importance']}/3 for {target_role})"]
        if g["total_internships"]:
            bits.append(f"required by {g['internship_count']} of {g['total_internships']} saved internship(s)")
        gaps.append(Gap(skill=g["skill"], status=g["status"], priority=g["priority"], priority_score=g["priority_score"],
                        importance=g["importance"], internship_share=g["internship_share"], reason="; ".join(bits), action=ACTIONS[g["status"]]))
    strengths = sorted(s for s in reqs if statuses.get(s) == "demonstrated")
    return GapReport(target_role=target_role, coverage_percent=coverage(reqs, statuses), gaps=gaps, strengths=strengths,
                     internships_considered=next(iter(reqs.values()))["total_internships"] if reqs else 0, status_source=source,
                     method=__doc__.strip())
