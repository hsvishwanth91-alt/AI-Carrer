from pydantic import BaseModel, Field, field_validator


class VerifyRequest(BaseModel):
    target_role: str = Field(..., min_length=2, max_length=120)
    internship_ids: list[int] = Field(default_factory=list, max_length=20, description="Saved internship analyses to include; empty = all saved")

    @field_validator("target_role")
    @classmethod
    def _r(cls, v: str) -> str:
        return v.strip()


class Evidence(BaseModel):
    type: str      # listed | applied | assessed
    source: str
    detail: str


class SkillItem(BaseModel):
    skill: str
    status: str
    required: bool
    explanation: str
    evidence: list[Evidence]


class VerificationReport(BaseModel):
    analysis_id: int | None = None
    target_role: str
    items: list[SkillItem]
    counts: dict[str, int]
    coverage_percent: float | None
    sources_used: list[str]
    sources_missing: list[str]
    method: str
    limitations: list[str]
