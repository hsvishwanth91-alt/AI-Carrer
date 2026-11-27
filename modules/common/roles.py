"""Target-role profiles: which skills matter for each role and how much (3 = core, 2 = important, 1 = useful).
These are curated heuristics for entry-level roles, not labour-market statistics."""
from __future__ import annotations

ROLE_PROFILES: dict[str, dict[str, int]] = {
    "AI Engineer": {"python": 3, "machine learning": 3, "llms": 3, "rest apis": 2, "fastapi": 2, "git": 2, "sql": 2, "docker": 2,
                    "deep learning": 2, "pytorch": 2, "nlp": 2, "model evaluation": 2, "testing": 1, "linux": 1, "data analysis": 1},
    "GenAI Engineer": {"python": 3, "llms": 3, "prompt engineering": 3, "rag": 3, "embeddings": 2, "vector databases": 2, "langchain": 2,
                       "fastapi": 2, "rest apis": 2, "git": 2, "ai agents": 2, "model evaluation": 2, "docker": 1, "fine-tuning": 1, "testing": 1},
    "Machine Learning Engineer": {"python": 3, "machine learning": 3, "pandas": 3, "numpy": 2, "deep learning": 2, "pytorch": 2,
                                  "model evaluation": 3, "sql": 2, "git": 2, "mlops": 2, "docker": 1, "data analysis": 2, "testing": 1},
    "Python Developer": {"python": 3, "git": 3, "rest apis": 3, "sql": 2, "fastapi": 2, "flask": 1, "django": 1, "testing": 2, "docker": 2,
                         "data structures": 2, "algorithms": 2, "linux": 1, "databases": 1},
    "Data Analyst": {"sql": 3, "python": 2, "pandas": 3, "excel": 2, "data analysis": 3, "data visualization": 3, "numpy": 1, "git": 1},
    "Backend Developer": {"python": 2, "rest apis": 3, "sql": 3, "git": 3, "docker": 2, "databases": 2, "testing": 2, "linux": 2,
                          "system design": 1, "aws": 1, "ci/cd": 1, "fastapi": 1, "node.js": 1},
    "Full Stack Developer": {"javascript": 3, "html/css": 3, "react": 3, "node.js": 2, "rest apis": 3, "sql": 2, "git": 3, "typescript": 1,
                             "docker": 1, "testing": 1},
}
DEFAULT_ROLES = list(ROLE_PROFILES)

# Interview topics offered per role (canonical skill names so interview results map straight to skill verification).
ROLE_TOPICS: dict[str, list[str]] = {
    r: [s for s, w in sorted(p.items(), key=lambda kv: -kv[1])][:10] for r, p in ROLE_PROFILES.items()
}

LEVELS = ["beginner", "intermediate", "advanced"]
EXPERIENCE_LEVELS = ["student / no experience", "internship experience", "0-1 year", "1-3 years"]


def profile_for(role: str) -> dict[str, int]:
    """Exact profile if known; otherwise the closest by keyword; otherwise AI Engineer (flagged by `is_known_role`)."""
    if role in ROLE_PROFILES:
        return ROLE_PROFILES[role]
    low = (role or "").lower()
    for key, words in (("GenAI Engineer", ("genai", "generative", "llm")), ("Machine Learning Engineer", ("machine learning", "ml ", "data scien")),
                       ("AI Engineer", ("ai ", "artificial")), ("Data Analyst", ("data analy", "analyst", "bi ")),
                       ("Full Stack Developer", ("full stack", "full-stack", "frontend", "web dev")),
                       ("Backend Developer", ("backend", "back-end", "software")), ("Python Developer", ("python",))):
        if any(w in low + " " for w in words):
            return ROLE_PROFILES[key]
    return ROLE_PROFILES["Python Developer"]


def is_known_role(role: str) -> bool:
    return role in ROLE_PROFILES


def topics_for(role: str) -> list[str]:
    return ROLE_TOPICS.get(role) or [s for s, _ in sorted(profile_for(role).items(), key=lambda kv: -kv[1])][:10]
