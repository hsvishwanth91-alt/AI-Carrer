from pydantic import BaseModel, Field, field_validator


class ReadinessRequest(BaseModel):
    target_role: str = Field(..., min_length=2, max_length=120)
    internship_id: int | None = Field(None, description="Saved internship analysis to simulate against (optional)")

    @field_validator("target_role")
    @classmethod
    def _r(cls, v: str) -> str:
        return v.strip()


class Component(BaseModel):
    key: str
    name: str
    weight: float
    score: float | None
    explanation: str


class StageResult(BaseModel):
    key: str
    name: str
    weight: float
    available: bool
    score: float | None
    coverage_percent: float          # share of this stage's component weight that had data
    confidence: str                  # High | Medium | Low | n/a
    calculation: str
    components: list[Component]
    missing_evidence: list[str]
    notes: list[str]


class ReadinessReport(BaseModel):
    analysis_id: int | None = None
    target_role: str
    internship_title: str | None
    overall_score: float | None
    overall_band: str
    overall_calculation: str
    stages: list[StageResult]
    strong_areas: list[str]
    weak_areas: list[str]
    critical_gaps: list[dict]
    next_steps: list[str]
    improvement_plan: list[dict]
    data_sources: list[dict]
    requirement_source: str
    disclaimer: str
