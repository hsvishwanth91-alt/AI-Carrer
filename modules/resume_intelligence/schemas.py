from pydantic import BaseModel, Field, field_validator


class ResumeRequest(BaseModel):
    resume_text: str = Field(..., max_length=30000)
    target_role: str = Field("", max_length=120)
    use_ai: bool = True

    @field_validator("resume_text")
    @classmethod
    def _text(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 80:
            raise ValueError("The resume text is too short to analyse (at least ~80 characters, ideally the full resume).")
        return v

    @field_validator("target_role")
    @classmethod
    def _role(cls, v: str) -> str:
        return v.strip()


class ResumeCriterion(BaseModel):
    section: str
    points: int
    max_points: int
    status: str
    met: list[str]
    missing: list[str]


class ResumeProject(BaseModel):
    summary: str
    technologies: list[str]
    has_action_verb: bool
    has_metric: bool
    has_link: bool
    quality: int          # 0-10
    text: str


class AISuggestions(BaseModel):
    suggestions: list[str] = Field(default_factory=list, max_length=5)


class ResumeReport(BaseModel):
    analysis_id: int | None = None
    resume_score: int
    score_label: str
    scoring_method: str
    criteria: list[ResumeCriterion]
    sections_found: list[str]
    missing_sections: list[str]
    skills: list[str]
    skills_listed: list[str]
    projects: list[ResumeProject]
    education: list[str]
    experience: list[str]
    contact: dict
    improvements: list[str]
    ai_suggestions: list[str]
    ai_status: str
    input_notes: list[str]
    limitations: list[str]
    sections: dict[str, str]
