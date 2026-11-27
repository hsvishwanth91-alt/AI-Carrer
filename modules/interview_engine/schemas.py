from pydantic import BaseModel, Field, field_validator

from modules.interview_engine.rubric import LEVELS


class SessionCreate(BaseModel):
    role: str = Field(..., min_length=2, max_length=120)
    experience_level: str = Field("student / no experience", max_length=60)
    topics: list[str] = Field(default_factory=list, max_length=8)
    difficulty: str = "intermediate"
    personalise: bool = True

    @field_validator("role", "experience_level")
    @classmethod
    def _s(cls, v: str) -> str:
        return v.strip()

    @field_validator("difficulty")
    @classmethod
    def _d(cls, v: str) -> str:
        if v not in LEVELS:
            raise ValueError(f"difficulty must be one of {LEVELS}")
        return v

    @field_validator("topics")
    @classmethod
    def _t(cls, v: list[str]) -> list[str]:
        seen, out = set(), []
        for t in v:
            t = t.strip()[:60]
            if t and t.lower() not in seen:
                seen.add(t.lower())
                out.append(t)
        return out


class AssessmentCreate(SessionCreate):
    num_questions: int = Field(4, ge=3, le=8)


class AnswerIn(BaseModel):
    turn_id: int
    answer: str = Field(..., max_length=6000)

    @field_validator("answer")
    @classmethod
    def _a(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 3:
            raise ValueError("Write an answer first (at least a few words). If you do not know, say what you would try.")
        return v


class HintIn(BaseModel):
    turn_id: int


class AssessmentSubmit(BaseModel):
    answers: list[AnswerIn] = Field(..., min_length=1, max_length=8)


# These schemas validate untrusted structured model output before it is saved
# or shown in the UI. Numeric rubric bounds are applied afterwards so outlying
# model values can be safely clamped and reported instead of trusted.
class AIQuestion(BaseModel):
    topic: str = Field(min_length=1, max_length=60)
    question: str = Field(min_length=11, max_length=1200)


class AIInterviewEvaluation(BaseModel):
    scores: dict[str, float]
    rationale: dict[str, str] = Field(default_factory=dict)
    strengths: list[str] = Field(default_factory=list)
    weaknesses: list[str] = Field(default_factory=list)
    improvements: list[str] = Field(default_factory=list)
    model_answer: str = ""
    summary: str = ""


class AIHint(BaseModel):
    hint: str = Field(min_length=1, max_length=500)


class AIFollowup(BaseModel):
    question: str = Field(min_length=11, max_length=1200)
