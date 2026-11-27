"""Transparent LinkedIn quality rubric (100 points). Pure functions; no AI, no network.

Section weights: headline 15, about 20, skills 15, experience 15, projects 15, education 10,
certifications 5, internship keywords 5.  Each criterion lists what was met and what was missing.
"""
from __future__ import annotations

import re

from modules.linkedin_analyzer.parser import parse_skills, split_items

ACTION_VERBS = {"built", "developed", "designed", "implemented", "created", "led", "improved", "analyzed", "analysed",
                "deployed", "automated", "optimized", "optimised", "launched", "managed", "wrote", "trained", "tested",
                "integrated", "researched", "collaborated", "delivered", "migrated", "reduced", "increased", "engineered"}
TECH_VOCAB = [
    "python", "java", "javascript", "typescript", "c++", "c#", "golang", "rust", "sql", "mysql", "postgresql", "mongodb",
    "react", "node.js", "django", "flask", "fastapi", "spring", "html", "css", "git", "github", "docker", "kubernetes",
    "aws", "azure", "gcp", "linux", "rest api", "machine learning", "deep learning", "nlp", "data analysis",
    "pandas", "numpy", "tensorflow", "pytorch", "scikit-learn", "power bi", "tableau", "excel", "streamlit",
    "android", "kotlin", "flutter", "ci/cd", "agile", "data structures", "algorithms", "tailwind", "figma", "selenium",
]
INTERNSHIP_KEYWORDS = ["intern", "internship", "student", "undergraduate", "b.tech", "btech", "bachelor", "fresher",
                       "aspiring", "seeking", "looking for", "open to", "opportunities", "final year", "pursuing", "graduate",
                       "projects", "hackathon", "team"]
ROLE_WORDS = ["developer", "engineer", "analyst", "data", "software", "web", "full stack", "backend", "frontend", "machine learning",
              "ai", "cloud", "cyber", "designer", "researcher", "scientist", "student", "intern"]
METRIC_RE = re.compile(r"\b\d+[\d,.]*\s*(%|x|k|\+|users|requests|records|rows|students|ms|seconds|hours|days|models|apis?|tests?)|\b\d{2,}\b", re.I)
FLUFF = re.compile(r"\b(hard[- ]?working|team player|passionate|go[- ]getter|results[- ]driven|self[- ]motivated|dynamic|detail[- ]oriented)\b", re.I)


def _status(points: int, mx: int) -> str:
    r = points / mx if mx else 0
    return "Missing" if points == 0 else "Strong" if r >= 0.75 else "Partial" if r >= 0.4 else "Weak"


def _result(section: str, mx: int, checks: list[tuple[str, int, bool]], missing_reason: str) -> dict:
    pts = sum(w for _, w, ok in checks if ok)
    met = [n for n, _, ok in checks if ok]
    miss = [n for n, _, ok in checks if not ok]
    status = _status(pts, mx)
    if status == "Missing":
        reason = missing_reason
    else:
        reason = f"{pts}/{mx} points. " + (f"Met: {len(met)} of {len(checks)} checks." if met else "")
    return {"section": section, "points": pts, "max_points": mx, "status": status, "met": met, "missing": miss, "reason": reason}


def tech_found(text: str) -> list[str]:
    low = text.lower()
    out = []
    for t in TECH_VOCAB:
        pat = r"(?<![a-z0-9+#])" + re.escape(t) + r"(?![a-z0-9+#])" if re.search(r"[+#.]", t) else r"\b" + re.escape(t) + r"\b"
        if re.search(pat, low):
            out.append(t)
    return out


def score_headline(h: str) -> dict:
    if not h:
        return _result("Headline", 15, [], "No headline provided. The headline is shown beside your name in search results and messages.")
    low = h.lower()
    words = len(h.split())
    checks = [
        ("Present", 3, True),
        ("Reasonable length (6-30 words / under 220 characters)", 3, 6 <= words <= 30 and len(h) <= 220),
        ("Names a role or field", 3, any(re.search(r"\b" + re.escape(w) + r"\b", low) for w in ROLE_WORDS)),
        ("Mentions skills or technologies", 3, bool(tech_found(h))),
        ("Signals career stage / goal (student, intern, seeking...)", 3, any(k in low for k in ("student", "intern", "seeking", "aspiring", "pursuing", "looking", "open to", "b.tech", "fresher"))),
    ]
    r = _result("Headline", 15, checks, "")
    if FLUFF.search(h):
        r["missing"].append("Avoid vague buzzwords; name concrete skills instead")
    return r


def score_about(a: str) -> dict:
    if not a:
        return _result("About", 20, [], "No About section provided. It is the main place to explain who you are and what you are looking for.")
    words = len(a.split())
    low = a.lower()
    checks = [
        ("Present", 3, True),
        ("Adequate length (60+ words)", 5, words >= 60),
        ("Not overly long (under 300 words)", 2, words <= 300),
        ("Mentions specific skills or tools", 4, len(tech_found(a)) >= 2),
        ("States goals or what you are seeking", 3, bool(re.search(r"\b(seeking|looking|aim|goal|interested in|open to|eager|want to)\b", low))),
        ("Includes concrete evidence (projects, numbers, results)", 3, bool(METRIC_RE.search(a)) or "project" in low),
    ]
    r = _result("About", 20, checks, "")
    if FLUFF.search(a):
        r["missing"].append("Replace generic phrases (e.g. 'passionate', 'team player') with specific examples")
    return r


def score_skills(raw: str) -> dict:
    skills = parse_skills(raw)
    if not skills:
        return _result("Skills", 15, [], "No skills provided. Skills drive recruiter keyword searches.")
    techs = [s for s in skills if tech_found(s)]
    checks = [
        ("Present", 3, True),
        ("At least 5 skills", 4, len(skills) >= 5),
        ("At least 10 skills", 2, len(skills) >= 10),
        ("Includes technical skills recruiters search for", 4, len(techs) >= 3),
        ("Not excessively long (under 50)", 2, len(skills) <= 50),
    ]
    return _result("Skills", 15, checks, "")


def score_experience(e: str) -> dict:
    if not e:
        return _result("Experience", 15, [], "No experience provided. For students, internships, volunteering, club roles and freelance work all count.")
    low = e.lower()
    words = len(e.split())
    verbs = {v for v in ACTION_VERBS if re.search(r"\b" + v + r"\b", low)}
    checks = [
        ("Present", 3, True),
        ("Enough detail (40+ words)", 3, words >= 40),
        ("Uses action verbs (built, developed, led...)", 3, len(verbs) >= 2),
        ("Includes measurable results or numbers", 3, bool(METRIC_RE.search(e))),
        ("Names tools or technologies used", 3, bool(tech_found(e))),
    ]
    return _result("Experience", 15, checks, "")


def score_projects(p: str) -> dict:
    if not p:
        return _result("Projects", 15, [], "No projects provided. For students, projects are the strongest evidence of skill.")
    low = p.lower()
    items = split_items(p)
    verbs = {v for v in ACTION_VERBS if re.search(r"\b" + v + r"\b", low)}
    checks = [
        ("Present", 3, True),
        ("At least 2 projects described", 3, len(items) >= 2),
        ("Technologies named", 3, len(tech_found(p)) >= 2),
        ("Explains what you did (action verbs)", 3, len(verbs) >= 2),
        ("Shows outcomes or numbers", 2, bool(METRIC_RE.search(p))),
        ("Includes links (GitHub/demo)", 1, bool(re.search(r"https?://|github\.com", low))),
    ]
    return _result("Projects", 15, checks, "")


def score_education(ed: str) -> dict:
    if not ed:
        return _result("Education", 10, [], "No education provided. Recruiters for internships filter on degree and graduation year.")
    low = ed.lower()
    checks = [
        ("Present", 3, True),
        ("Institution named", 2, bool(re.search(r"\b(university|college|institute|school|iit|nit|iiit|academy)\b", low)) or len(ed.split()) >= 4),
        ("Degree or field named", 3, bool(re.search(r"\b(b\.?tech|b\.?e\b|bachelor|b\.?sc|bca|m\.?tech|master|mca|mba|diploma|computer|engineering|science)\b", low))),
        ("Dates or expected graduation", 2, bool(re.search(r"\b(19|20)\d{2}\b", ed))),
    ]
    return _result("Education", 10, checks, "")


def score_certs(c: str) -> dict:
    if not c:
        return _result("Certifications", 5, [], "No certifications provided. Optional, but relevant ones can support claimed skills.")
    checks = [
        ("Present", 2, True),
        ("Issuer named", 2, bool(re.search(r"\b(coursera|udemy|google|microsoft|aws|amazon|ibm|oracle|nptel|meta|cisco|linkedin|infosys|edx|hackerrank|issued)\b", c.lower())) or len(c.split()) >= 5),
        ("Year or credential given", 1, bool(re.search(r"\b(19|20)\d{2}\b|credential", c.lower()))),
    ]
    return _result("Certifications", 5, checks, "")


def internship_keywords(all_text: str) -> tuple[list[str], list[str]]:
    low = all_text.lower()
    found = [k for k in INTERNSHIP_KEYWORDS if re.search(r"(?<![a-z])" + re.escape(k), low)]
    return found, [k for k in ("internship", "seeking", "open to", "student", "projects") if k not in found]


def score_keywords(all_text: str) -> tuple[dict, list[str], list[str]]:
    found, missing = internship_keywords(all_text)
    n = len(found)
    checks = [("At least 2 internship-related keywords", 2, n >= 2), ("At least 4 internship-related keywords", 2, n >= 4),
              ("States openness to internships/opportunities", 1, any(k in found for k in ("seeking", "looking for", "open to", "opportunities", "internship")))]
    return _result("Internship keywords", 5, checks, "No internship-related wording found anywhere in the profile."), found, missing


def total_score(sections: dict[str, str]) -> tuple[int, list[dict], list[str], list[str]]:
    all_text = "\n".join(sections.values())
    kw, found, missing = score_keywords(all_text)
    criteria = [score_headline(sections["headline"]), score_about(sections["about"]), score_skills(sections["skills"]),
                score_experience(sections["experience"]), score_projects(sections["projects"]),
                score_education(sections["education"]), score_certs(sections["certifications"]), kw]
    return sum(c["points"] for c in criteria), criteria, found, missing


def label(score: int) -> str:
    return "Strong" if score >= 75 else "Good foundation" if score >= 55 else "Needs work" if score >= 35 else "Early draft"
