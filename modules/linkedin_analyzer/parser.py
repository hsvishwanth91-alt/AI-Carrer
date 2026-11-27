"""Turns pasted LinkedIn text or an exported PDF into labelled sections. Never contacts LinkedIn."""
from __future__ import annotations

import re

from modules.common.pdf_text import extract_pdf_text  # noqa: F401  (re-exported for existing callers)

SECTION_ALIASES = {
    "about": ("about", "summary", "about me"),
    "experience": ("experience", "work experience", "professional experience"),
    "education": ("education",),
    "skills": ("skills", "top skills"),
    "projects": ("projects", "featured"),
    "certifications": ("licenses & certifications", "licenses and certifications", "certifications", "certificates"),
}
_HEADING_LOOKUP = {a: k for k, v in SECTION_ALIASES.items() for a in v}
IGNORED_HEADINGS = {"contact", "languages", "honors-awards", "honors & awards", "publications", "volunteering",
                    "courses", "recommendations", "interests", "page"}


def split_sections(text: str) -> dict[str, str]:
    """Split a whole-profile text by recognised headings. Unrecognised leading lines become 'header'."""
    out: dict[str, list[str]] = {"header": []}
    current = "header"
    for line in text.splitlines():
        key = re.sub(r"[:\s]+$", "", line.strip().lower())
        if key in _HEADING_LOOKUP:
            current = _HEADING_LOOKUP[key]
            out.setdefault(current, [])
            continue
        if key in IGNORED_HEADINGS:
            current = "_ignored"
            out.setdefault(current, [])
            continue
        out.setdefault(current, []).append(line)
    return {k: "\n".join(v).strip() for k, v in out.items() if k != "_ignored" and "\n".join(v).strip()}


def guess_headline(header_block: str) -> str:
    lines = [l.strip() for l in header_block.splitlines() if l.strip()]
    # In LinkedIn exports the name comes first, then the headline.
    return lines[1] if len(lines) >= 2 else ""


def split_items(text: str) -> list[str]:
    """Split a section into items on blank lines, bullets or commas (for skills)."""
    if not text:
        return []
    if "\n\n" in text:
        parts = re.split(r"\n\s*\n", text)
    else:
        parts = re.split(r"\n|•|;|\u00b7", text)
    return [p.strip(" -*•\t") for p in parts if len(p.strip(" -*•\t")) > 1]


def parse_skills(text: str) -> list[str]:
    seen: dict[str, str] = {}
    for part in re.split(r"[,\n;•|·]", text or ""):
        s = part.strip(" -*\t")
        if 1 < len(s) <= 40:
            seen.setdefault(s.lower(), s)
    return list(seen.values())


def build_sections(req) -> tuple[dict[str, str], list[str]]:
    """Merge explicit fields with sections found in profile_text. Explicit fields win. Returns (sections, notes)."""
    notes: list[str] = []
    sections = {k: getattr(req, k) for k in ("headline", "about", "skills", "education", "experience", "projects", "certifications")}
    if req.profile_text:
        found = split_sections(req.profile_text)
        used = []
        for key in ("about", "experience", "education", "skills", "projects", "certifications"):
            if not sections[key] and found.get(key):
                sections[key] = found[key]
                used.append(key)
        if not sections["headline"] and found.get("header"):
            h = guess_headline(found["header"])
            if h:
                sections["headline"] = h
                used.append("headline (guessed from the first lines)")
        if used:
            notes.append("Sections read from the pasted/uploaded text: " + ", ".join(used) + ".")
        if not found or set(found) == {"header"}:
            notes.append("No section headings (About, Experience, Education, Skills...) were recognised in the text, "
                         "so sections could not be separated. Use the individual fields for a more accurate score.")
    return {k: v.strip() for k, v in sections.items()}, notes
