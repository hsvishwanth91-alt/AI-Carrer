"""Resume analysis. The score is a transparent 100-point rubric computed in code; AI (optional) only adds wording
suggestions grounded in the report and never changes the score. Contact details are reduced to yes/no flags
and are not stored."""
from __future__ import annotations

import logging
import re

from pydantic import ValidationError

from ai_engine import AIError, LLMProvider, extract_json
from modules.common.skills import find_skills
from modules.common.text import LINK_RE, METRIC_RE, split_blocks, verbs_in
from modules.resume_intelligence.schemas import AISuggestions, ResumeCriterion, ResumeProject, ResumeReport, ResumeRequest

logger = logging.getLogger(__name__)

ALIASES = {
    "summary": ("summary", "professional summary", "objective", "career objective", "profile", "about me", "about"),
    "education": ("education", "academic background", "academics", "qualifications", "educational qualification"),
    "skills": ("skills", "technical skills", "key skills", "core competencies", "technologies", "tech stack", "skills & tools"),
    "projects": ("projects", "academic projects", "personal projects", "key projects", "project work", "selected projects"),
    "experience": ("experience", "work experience", "professional experience", "internships", "internship experience",
                   "internship", "employment", "work history"),
    "certifications": ("certifications", "certificates", "courses", "licenses & certifications", "certifications & courses"),
    "achievements": ("achievements", "awards", "honors", "honours", "accomplishments", "extracurricular", "activities",
                     "achievements & awards", "honors & awards", "positions of responsibility"),
}
_LOOKUP = {a: k for k, v in ALIASES.items() for a in v}
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE_RE = re.compile(r"(\+?\d[\d\s().-]{8,}\d)")
DEGREE_RE = re.compile(r"\b(b\.?\s?tech|b\.?e\b|b\.?sc|bca|bachelor|m\.?tech|m\.?sc|mca|master|diploma|b\.?com|bba)\b", re.I)
YEAR_RE = re.compile(r"\b(19|20)\d{2}\b|\bcgpa\b|\bgpa\b|\b\d(\.\d+)?\s*/\s*(10|4)\b", re.I)
LIMITATIONS = [
    "Only the text you provided was analysed; layout, design and fonts are not assessed.",
    "Sections are found by heading names (English). Unusual headings may cause a section to be reported missing.",
    "Skills are detected from a built-in vocabulary of common technologies; niche tools may not be recognised.",
    "Project detection splits text on blank lines or bullet groups; check the 'projects detected' count against your resume.",
    "The score measures completeness and clarity against a fixed rubric. It does not predict hiring outcomes.",
]


def split_sections(text: str) -> dict[str, str]:
    out: dict[str, list[str]] = {"header": []}
    cur = "header"
    for line in text.splitlines():
        key = re.sub(r"[:\s]+$", "", line.strip().lower())
        key = re.sub(r"^[\W_]+", "", key)
        if key in _LOOKUP and len(line.strip()) < 45:
            cur = _LOOKUP[key]
            out.setdefault(cur, [])
            continue
        out.setdefault(cur, []).append(line)
    return {k: "\n".join(v).strip() for k, v in out.items() if "\n".join(v).strip()}


def project_quality(block: str) -> tuple[int, dict]:
    techs, verbs = find_skills(block), verbs_in(block)
    flags = {"tech": bool(techs), "verb": bool(verbs), "metric": bool(METRIC_RE.search(block)), "link": bool(LINK_RE.search(block))}
    return (3 * flags["tech"] + 2 * flags["verb"] + 3 * flags["metric"] + 2 * flags["link"]), flags


def _status(pts: int, mx: int) -> str:
    return "Missing" if pts == 0 else "Strong" if pts / mx >= 0.75 else "Partial" if pts / mx >= 0.4 else "Weak"


def _crit(name: str, mx: int, checks: list[tuple[str, int, bool]]) -> ResumeCriterion:
    pts = sum(w for _, w, ok in checks if ok)
    return ResumeCriterion(section=name, points=pts, max_points=mx, status=_status(pts, mx),
                           met=[n for n, _, ok in checks if ok], missing=[n for n, _, ok in checks if not ok])


def analyze(req: ResumeRequest, ai: LLMProvider | None = None) -> ResumeReport:
    text = req.resume_text
    sec = split_sections(text)
    notes: list[str] = []
    contact = {"email": bool(EMAIL_RE.search(text)), "phone": bool(PHONE_RE.search(text)),
               "github": bool(re.search(r"github\.com/\S+", text, re.I)), "linkedin": bool(re.search(r"linkedin\.com/\S+", text, re.I)),
               "portfolio_or_other_link": bool(LINK_RE.search(text))}
    skills_block = sec.get("skills", "")
    all_skills = find_skills(text)
    listed_canon = find_skills(skills_block)
    proj_blocks = split_blocks(sec.get("projects", ""))
    projects: list[ResumeProject] = []
    for b in proj_blocks[:8]:
        q, f = project_quality(b)
        first = next((l.strip(" -*•▪◦●") for l in b.splitlines() if l.strip()), b)
        projects.append(ResumeProject(summary=first[:120], technologies=find_skills(b), has_action_verb=f["verb"],
                                      has_metric=f["metric"], has_link=f["link"], quality=q, text=b[:1500]))
    exp_text, edu_text = sec.get("experience", ""), sec.get("education", "")
    summary_words = len(sec.get("summary", "").split())

    c_contact = _crit("Contact & links", 10, [("Email address present", 5, contact["email"]),
                      ("Profile/portfolio link (GitHub, LinkedIn or similar)", 5, contact["portfolio_or_other_link"])])
    c_sum = _crit("Summary / objective", 5, [("Summary section with at least 15 words", 5, summary_words >= 15)])
    c_edu = _crit("Education", 15, [("Education section present", 8, bool(edu_text)), ("Degree named", 4, bool(DEGREE_RE.search(edu_text))),
                  ("Year or CGPA given", 3, bool(YEAR_RE.search(edu_text)))])
    n_sk = len(all_skills)
    c_skills = _crit("Skills", 20, [("Skills section present", 6, bool(skills_block)), ("Recognised skills (1 point each, max 8)", min(8, n_sk), True),
                     ("Skills grouped by category (e.g. 'Languages: ...')", 6, bool(re.search(r"^[A-Za-z /&]{2,30}:", skills_block, re.M)))])
    if c_skills.met and n_sk < 8:
        c_skills.missing.append(f"Only {n_sk} recognised skills; 8 or more earns full points")
    proj_pts = round(sum(p.quality for p in projects[:3]) * 22 / 30) if projects else 0
    c_proj = ResumeCriterion(section="Projects", points=(8 if proj_blocks else 0) + proj_pts, max_points=30, status="", met=[], missing=[])
    c_proj.status = _status(c_proj.points, 30)
    c_proj.met = ([f"Projects section with {len(proj_blocks)} project(s) detected"] if proj_blocks else []) + \
        [f"Project quality counted for up to 3 projects: {sum(p.quality for p in projects[:3])}/30 quality points -> {proj_pts}/22"] * bool(projects)
    if not proj_blocks:
        c_proj.missing.append("No Projects section found")
    elif len(proj_blocks) < 3:
        c_proj.missing.append("Fewer than 3 projects; each of up to 3 projects can earn points")
    for p in projects[:3]:
        gaps = [n for n, ok in (("technologies", bool(p.technologies)), ("action verb", p.has_action_verb), ("measurable result", p.has_metric),
                                ("link", p.has_link)) if not ok]
        if gaps:
            c_proj.missing.append(f"'{p.summary[:40]}': no {', no '.join(gaps)}")
    ex_verbs = verbs_in(exp_text)
    c_exp = _crit("Experience / internships", 10, [("Experience or internship section present", 5, bool(exp_text)),
                  ("Uses action verbs and results", 5, bool(exp_text) and bool(ex_verbs) and bool(METRIC_RE.search(exp_text)))])
    c_ach = _crit("Certifications / achievements", 5, [("Certifications or achievements listed", 5, bool(sec.get("certifications") or sec.get("achievements")))])
    doc_verbs = verbs_in(text)
    c_clar = _crit("Clarity", 5, [("At least 4 different action verbs", 3, len(doc_verbs) >= 4), ("Contains measurable numbers", 2, bool(METRIC_RE.search(text)))])
    crits = [c_contact, c_sum, c_edu, c_skills, c_proj, c_exp, c_ach, c_clar]
    score = sum(c.points for c in crits)
    label = "Strong" if score >= 75 else "Good" if score >= 55 else "Needs work" if score >= 35 else "Weak"

    found = [k for k in ("summary", "education", "skills", "projects", "experience", "certifications", "achievements") if k in sec]
    missing = [k for k in ("summary", "education", "skills", "projects", "experience") if k not in sec]
    if "certifications" not in sec and "achievements" not in sec:
        missing.append("certifications or achievements")
    if len(text) < 400:
        notes.append("The text is short; if this is only part of your resume, paste the whole thing for a fair score.")
    if not sec.get("skills") and all_skills:
        notes.append("Skills were found in the body text but there is no Skills section.")
    improvements = []
    if "projects" not in sec:
        improvements.append("Add a Projects section: 2-3 projects, each with the technologies used, what you built and a result.")
    for p in projects[:3]:
        if not p.has_metric:
            improvements.append(f"Project '{p.summary[:40]}': add a measurable result (users, accuracy, speed, tests).")
        if not p.has_link:
            improvements.append(f"Project '{p.summary[:40]}': add a GitHub or demo link.")
    if "skills" not in sec:
        improvements.append("Add a Skills section grouped by category (Languages, Frameworks, Tools).")
    if n_sk < 8:
        improvements.append("List more of the tools you have actually used, as long as you can discuss them in an interview.")
    if "summary" not in sec:
        improvements.append("Add a 2-3 line summary naming your target role and strongest skills.")
    if not contact["portfolio_or_other_link"]:
        improvements.append("Add your GitHub or LinkedIn link in the header.")
    if "experience" not in sec:
        improvements.append("Add internships, hackathons, open-source work or freelance work if you have any.")

    ai_suggestions, ai_status = [], "AI suggestions were not requested."
    if req.use_ai:
        ai_suggestions, ai_status = _ai_suggestions(ai, req.target_role, score, missing, projects, all_skills)
    return ResumeReport(
        resume_score=score, score_label=label,
        scoring_method="Fixed 100-point rubric: Contact 10, Summary 5, Education 15, Skills 20, Projects 30, Experience 10, Certifications/Achievements 5, Clarity 5. "
                       "Each criterion lists what was met and missed. AI never changes the score.",
        criteria=crits, sections_found=found, missing_sections=missing, skills=all_skills, skills_listed=sorted(set(listed_canon)),
        projects=projects, education=[l.strip() for l in edu_text.splitlines() if l.strip()][:6],
        experience=[l.strip() for l in exp_text.splitlines() if l.strip()][:10], contact=contact, improvements=improvements,
        ai_suggestions=ai_suggestions, ai_status=ai_status, input_notes=notes, limitations=LIMITATIONS, sections=sec)


def _ai_suggestions(ai, role, score, missing, projects, skills) -> tuple[list[str], str]:
    if ai is None or not ai.is_configured:
        return [], "AI suggestions skipped: no AI key configured (the score and checklist above are complete without it)."
    prompt = (f"A student resume was scored {score}/100 by a fixed rubric. Target role: {role or 'not stated'}.\n"
              f"Missing sections: {missing}. Skills detected: {skills[:20]}.\n"
              f"Projects: {[{'summary': p.summary, 'techs': p.technologies, 'metric': p.has_metric, 'link': p.has_link} for p in projects[:4]]}\n"
              'Give 3-5 specific, honest suggestions to improve this resume. Do not invent experience or skills. '
              'Reply as JSON: {"suggestions": ["..."]}')
    try:
        data = extract_json(ai.generate(prompt, temperature=0.3, json_mode=True).text)
        items = [s.strip()[:300] for s in AISuggestions.model_validate(data).suggestions if s.strip()][:5]
        return items, "AI suggestions generated (wording only; score unchanged)."
    except (AIError, AttributeError, TypeError, ValidationError) as exc:
        logger.warning("Resume AI suggestions failed: %s", exc)
        return [], f"AI suggestions unavailable: {exc}"
