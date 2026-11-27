"""Extracts required/preferred skills from an internship description and (when user data exists) measures the match."""
from __future__ import annotations

import re

from modules.common.requirements import STATUS_CREDIT
from modules.common.roles import ROLE_PROFILES
from modules.common.skills import find_skills
from modules.internship_intelligence.schemas import InternshipReport, InternshipRequest, SkillMatch

PREF_HEAD = re.compile(r"^\W*(preferred|nice[- ]to[- ]have|good[- ]to[- ]have|bonus|plus points?|desirable|optional)\b", re.I)
OTHER_HEAD = re.compile(r"^\W*(requirements?|qualifications?|responsibilities|what you.?ll do|about|eligibility|must[- ]have|skills required|who you are)\b", re.I)
PREF_INLINE = re.compile(r"\b(is a plus|are a plus|a plus|nice to have|good to have|bonus|preferred|desirable|added advantage|an advantage)\b", re.I)
LIMITATIONS = [
    "Skills come from a built-in vocabulary; unlisted tools are not detected.",
    "Required vs preferred is inferred from headings and phrases such as 'nice to have'. Unusual wording may be misclassified.",
    "Match percentage compares the posting's required skills with your saved evidence; it is not a prediction of selection.",
]


def extract(description: str) -> tuple[list[str], list[str]]:
    required: list[str] = []
    preferred: list[str] = []
    zone = "required"
    for line in description.splitlines():
        s = line.strip()
        if not s:
            continue
        if len(s) < 60 and PREF_HEAD.match(s):
            zone = "preferred"
        elif len(s) < 60 and OTHER_HEAD.match(s):
            zone = "required"
        target = preferred if (zone == "preferred" or PREF_INLINE.search(s)) else required
        for sk in find_skills(s):
            if sk not in target:
                target.append(sk)
    preferred = [p for p in preferred if p not in required]
    return required, preferred


def analyze(req: InternshipRequest, statuses: dict[str, str] | None, status_source: str) -> InternshipReport:
    required, preferred = extract(req.description)
    low = req.description.lower()
    notes = []
    m = re.search(r"(\d+)\s*\+?\s*(?:-|to)?\s*(\d+)?\s*years?", low)
    if m and int(m.group(1)) >= 2:
        notes.append(f"The posting mentions {m.group(0).strip()} of experience, which is above typical internship level.")
    if re.search(r"fresher|final[- ]year|pursuing|currently enrolled|students?|0\s*-\s*1 years?", low):
        notes.append("The posting is open to students or freshers.")
    if not re.search(r"intern", low + (req.title or "").lower()):
        notes.append("The word 'internship' does not appear; confirm this is an internship role.")
    if len(required) < 2:
        notes.append("Fewer than 2 recognised required skills were found; paste the full requirements section for a better analysis.")
    likely = None
    if required:
        best = max(ROLE_PROFILES, key=lambda r: sum(w for s, w in ROLE_PROFILES[r].items() if s in required))
        if sum(1 for s in required if s in ROLE_PROFILES[best]) >= 2:
            likely = best

    matches: list[SkillMatch] = []
    pct = None
    if statuses is not None and required:
        for s in required:
            matches.append(SkillMatch(skill=s, status=statuses.get(s, "missing"), kind="required"))
        pct = round(100 * sum(STATUS_CREDIT[m.status] for m in matches) / len(matches), 1)
        matches += [SkillMatch(skill=s, status=statuses.get(s, "missing"), kind="preferred") for s in preferred]
    return InternshipReport(
        title=req.title or "Untitled internship", company=req.company, required_skills=required, preferred_skills=preferred,
        likely_role=likely, experience_notes=notes, match_percent=pct,
        match_source=status_source if statuses is not None else "No resume or skill verification saved yet, so no match was computed.",
        matches=matches, missing_required=[m.skill for m in matches if m.kind == "required" and m.status == "missing"],
        method="Match % = average credit over required skills (demonstrated 1.0, partial 0.6, claimed 0.3, missing 0). "
               "Preferred skills are shown but not scored.", limitations=LIMITATIONS)
