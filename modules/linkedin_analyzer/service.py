"""LinkedIn analysis orchestration. Scores are deterministic; AI (optional) only drafts a rewritten About
from facts the user supplied. LinkedIn itself is never contacted."""
from __future__ import annotations

import logging
import re

from ai_engine import AIError, LLMProvider
from modules.linkedin_analyzer import parser, scoring
from modules.linkedin_analyzer.schemas import CriterionResult, LinkedInReport, LinkedInRequest

logger = logging.getLogger(__name__)

LIMITATIONS = [
    "Only the text you provided was analysed. LinkedIn was not accessed or scraped, so photo, connections, activity, recommendations and endorsements are not assessed.",
    "The score reflects completeness and clarity against a fixed rubric. It does not predict recruiter interest or hiring outcomes.",
    "Skill detection uses a built-in vocabulary of common technologies and may miss niche or non-technical skills.",
    "The rewritten About uses only details found in your text. Check it for accuracy before publishing.",
]
SECTION_ORDER = ["headline", "about", "skills", "experience", "projects", "education", "certifications"]


def headline_suggestions(current: str, sections: dict[str, str], skills: list[str], role: str) -> list[str]:
    techs = [s for s in skills if scoring.tech_found(s)][:3] or scoring.tech_found(" ".join(sections.values()))[:3]
    tech_str = " | ".join((t if not t.islower() else t.upper() if len(t) <= 3 else t.title()) for t in techs)
    edu = re.search(r"(b\.?tech|b\.?e\b|bca|b\.?sc|m\.?tech|mca)[^\n,]{0,40}", sections.get("education", ""), re.I)
    stage = f"{edu.group(0).strip()} Student" if edu else "Computer Science Student"
    r = role or "Software Developer"
    out = []
    if tech_str:
        out.append(f"{stage} | Aspiring {r} Intern | {tech_str}")
        out.append(f"{r} Intern Candidate | {tech_str} | Building projects on GitHub")
    else:
        out.append(f"{stage} | Aspiring {r} Intern | Add your top 3 skills here")
    out.append(f"{stage} seeking {r} internship | Open to opportunities")
    out.append("Formula: [Current stage] | [Target role] | [2-3 key skills] | [Proof, e.g. 'projects on GitHub']")
    if current:
        low = current.lower()
        if len(current.split()) < 6:
            out.append("Your current headline is short; add your target role and two or three skills.")
        if "intern" not in low and "seeking" not in low and "student" not in low:
            out.append("Your current headline does not say you are a student or open to internships; add that.")
    return out


def _fallback_about(sections: dict[str, str], skills: list[str], role: str) -> str:
    """Template-based draft using only supplied facts. Placeholders are marked in [brackets]."""
    edu = sections.get("education", "").splitlines()[0] if sections.get("education") else ""
    techs = [s for s in skills if scoring.tech_found(s)][:6] or [t for t in scoring.tech_found(" ".join(sections.values()))][:6]
    projects = [p for p in parser.split_items(sections.get("projects", ""))][:2]
    parts = [f"I am {('a ' + edu) if edu else 'a [degree] student at [university]'}, aiming for a {role or '[target role]'} internship."]
    if techs:
        parts.append("I work with " + ", ".join(techs) + ".")
    else:
        parts.append("My main tools are [list 3-5 skills].")
    if projects:
        parts.append("Recent work includes: " + "; ".join(p.split("\n")[0][:110] for p in projects) + ".")
    else:
        parts.append("I have built [project] using [tools], which [result].")
    parts.append("I am looking for an internship where I can contribute to real projects and learn from an engineering team. "
                 "You can reach me at [email/portfolio link].")
    return " ".join(parts)


def project_improvements(projects_text: str) -> list[dict]:
    out = []
    for item in parser.split_items(projects_text)[:8]:
        low = item.lower()
        issues, fixes = [], []
        if not scoring.tech_found(item):
            issues.append("No technologies named")
            fixes.append("Add the stack, e.g. 'Built with Python, FastAPI and SQLite'.")
        if not any(re.search(r"\b" + v + r"\b", low) for v in scoring.ACTION_VERBS):
            issues.append("Does not say what you did")
            fixes.append("Start with a verb: 'Built...', 'Designed...', 'Implemented...'.")
        if not scoring.METRIC_RE.search(item):
            issues.append("No result or measurable detail")
            fixes.append("Add a result or scale: users, accuracy, time saved, number of features or tests.")
        if not re.search(r"https?://|github\.com", low):
            issues.append("No link")
            fixes.append("Link the GitHub repo or live demo.")
        if len(item.split()) < 12:
            issues.append("Very short description")
            fixes.append("Use 2-3 lines: problem, what you built, outcome.")
        out.append({"project": item.split("\n")[0][:100], "issues": issues or ["No major issues found"], "suggestions": fixes,
                    "template": "Built [what] using [tech] to solve [problem], resulting in [outcome/number]. [Link]"})
    return out


def _ai_about(ai: LLMProvider, sections: dict[str, str], role: str) -> str | None:
    facts = "\n".join(f"{k.upper()}: {v[:800]}" for k, v in sections.items() if v)
    prompt = ("Rewrite this student's LinkedIn About section in first person, 90-140 words, professional and specific. "
              "STRICT: use only facts given below; do not invent employers, numbers, degrees, skills or achievements; "
              "where a needed fact is missing use a [bracketed placeholder]. No buzzwords like 'passionate'. "
              f"Target role: {role or 'internship'}.\n{facts}")
    try:
        return ai.generate(prompt, temperature=0.4).text.strip()[:1800]
    except AIError as exc:
        logger.warning("LinkedIn AI rewrite failed: %s", exc)
        return None


def analyze(req: LinkedInRequest, ai: LLMProvider | None = None) -> LinkedInReport:
    sections, notes = parser.build_sections(req)
    if req.linkedin_url:
        notes.append("The LinkedIn URL was saved as a reference only. It was not opened or scraped.")
    score, criteria, kw_found, kw_missing = scoring.total_score(sections)
    skills = parser.parse_skills(sections["skills"])
    inferred = scoring.tech_found(" ".join(v for k, v in sections.items() if k != "skills"))
    detected = skills + [t for t in inferred if t.lower() not in {s.lower() for s in skills}]
    # Highlight: listed technical skills first, then technologies evidenced elsewhere but not listed
    highlight = [s for s in skills if scoring.tech_found(s)][:8]
    highlight += [t for t in inferred if t.lower() not in {h.lower() for h in highlight}][:max(0, 10 - len(highlight))]
    missing_sections = [s.title() for s in SECTION_ORDER if not sections[s]]

    ai_status = "AI not used"
    about, about_src = None, "template"
    if req.use_ai and ai is not None:
        if not ai.is_configured:
            ai_status = "skipped: no AI key configured (all scores and suggestions above are rule-based)"
        else:
            about = _ai_about(ai, sections, req.target_role)
            if about:
                about_src, ai_status = "AI draft from your text", "AI used only for the rewritten About; scores are rule-based"
            else:
                ai_status = "AI rewrite failed; showing the template draft instead"
    if not about:
        about = _fallback_about(sections, skills, req.target_role)

    recs = []
    low_kw = [c for c in criteria if c["section"] == "Internship keywords"][0]
    if low_kw["points"] < 5:
        recs.append("Say explicitly that you are looking for an internship, and name the role and field, in your headline and About.")
    if not sections["projects"]:
        recs.append("Add 2-3 projects with tech stack, what you did and a link. Projects carry the most weight for students.")
    if len(skills) < 10:
        recs.append("List at least 10 relevant skills and pin the top 3 you want to be found for.")
    if not sections["certifications"]:
        recs.append("Add any relevant courses or certificates (e.g. NPTEL, Coursera) that back up your listed skills.")
    if not re.search(r"https?://|github", "\n".join(sections.values()).lower()):
        recs.append("Link your GitHub or portfolio so reviewers can see your work.")
    recs.append("Ask a professor, teammate or manager for a recommendation and request skill endorsements (not assessed here).")

    return LinkedInReport(
        quality_score=score, score_label=scoring.label(score), criteria=[CriterionResult(**c) for c in criteria],
        scoring_method="100-point rubric: Headline 15, About 20, Skills 15, Experience 15, Projects 15, Education 10, "
                       "Certifications 5, Internship keywords 5. Each criterion shows the checks met and missed.",
        missing_sections=missing_sections,
        headline_suggestions=headline_suggestions(sections["headline"], sections, skills, req.target_role),
        rewritten_about=about, rewritten_about_source=about_src, skills_to_highlight=highlight, skills_detected=detected,
        project_improvements=project_improvements(sections["projects"]), internship_keywords_found=kw_found,
        internship_keywords_missing=kw_missing, internship_recommendations=recs, input_notes=notes,
        limitations=LIMITATIONS, ai_status=ai_status)
