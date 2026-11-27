import re
from urllib.parse import urlparse

from pydantic import BaseModel, Field, field_validator, model_validator


class LinkedInRequest(BaseModel):
    headline: str = Field("", max_length=300)
    about: str = Field("", max_length=6000)
    skills: str = Field("", max_length=4000, description="Comma or line separated")
    education: str = Field("", max_length=4000)
    experience: str = Field("", max_length=10000)
    projects: str = Field("", max_length=10000)
    certifications: str = Field("", max_length=4000)
    profile_text: str = Field("", max_length=30000, description="Whole profile pasted or extracted from a PDF export")
    linkedin_url: str = Field("", max_length=300, description="Reference only. Never fetched.")
    target_role: str = Field("", max_length=120)
    use_ai: bool = True

    @field_validator("*", mode="before")
    @classmethod
    def _strip(cls, v):
        return v.strip() if isinstance(v, str) else v

    @field_validator("linkedin_url")
    @classmethod
    def _url(cls, v: str) -> str:
        if not v:
            return v
        raw = v if re.match(r"^https?://", v, re.I) else "https://" + v
        host = (urlparse(raw).hostname or "").lower()
        if host != "linkedin.com" and not host.endswith(".linkedin.com"):
            raise ValueError("That does not look like a linkedin.com address.")
        return raw

    @model_validator(mode="after")
    def _some_content(self):
        fields = (self.headline, self.about, self.skills, self.education, self.experience, self.projects,
                  self.certifications, self.profile_text)
        if not any(f for f in fields):
            raise ValueError("Provide at least one profile section (headline, about, skills, ...) or paste/upload the whole profile.")
        return self


class CriterionResult(BaseModel):
    section: str
    points: int
    max_points: int
    status: str            # "Strong" | "Partial" | "Weak" | "Missing"
    met: list[str]
    missing: list[str]
    reason: str


class LinkedInReport(BaseModel):
    analysis_id: int | None = None
    quality_score: int
    score_label: str
    criteria: list[CriterionResult]
    scoring_method: str
    missing_sections: list[str]
    headline_suggestions: list[str]
    rewritten_about: str | None
    rewritten_about_source: str
    skills_to_highlight: list[str]
    skills_detected: list[str]
    project_improvements: list[dict]
    internship_keywords_found: list[str]
    internship_keywords_missing: list[str]
    internship_recommendations: list[str]
    input_notes: list[str]
    limitations: list[str]
    ai_status: str
