from pydantic import BaseModel, Field, field_validator


class GapRequest(BaseModel):
    target_role: str = Field(..., min_length=2, max_length=120)

    @field_validator("target_role")
    @classmethod
    def _r(cls, v: str) -> str:
        return v.strip()


class Gap(BaseModel):
    skill: str
    status: str
    priority: str           # Critical | High | Medium
    priority_score: float
    importance: int
    internship_share: float
    reason: str
    action: str


class GapReport(BaseModel):
    analysis_id: int | None = None
    target_role: str
    coverage_percent: float | None
    gaps: list[Gap]
    strengths: list[str]
    internships_considered: int
    status_source: str
    method: str
