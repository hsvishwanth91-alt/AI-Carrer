from pydantic import BaseModel, Field, field_validator


class InternshipRequest(BaseModel):
    description: str = Field(..., max_length=20000)
    title: str = Field("", max_length=200)
    company: str = Field("", max_length=200)

    @field_validator("description")
    @classmethod
    def _d(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 40:
            raise ValueError("Paste the full internship description (at least a few sentences).")
        return v

    @field_validator("title", "company")
    @classmethod
    def _s(cls, v: str) -> str:
        return v.strip()


class SkillMatch(BaseModel):
    skill: str
    status: str       # demonstrated | partial | claimed | missing
    kind: str         # required | preferred


class InternshipReport(BaseModel):
    analysis_id: int | None = None
    title: str
    company: str
    required_skills: list[str]
    preferred_skills: list[str]
    likely_role: str | None
    experience_notes: list[str]
    match_percent: float | None
    match_source: str
    matches: list[SkillMatch]
    missing_required: list[str]
    method: str
    limitations: list[str]
