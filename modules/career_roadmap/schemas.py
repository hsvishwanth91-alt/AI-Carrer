from pydantic import BaseModel, Field, field_validator


class RoadmapCreate(BaseModel):
    target_role: str = Field(..., min_length=2, max_length=120)
    weeks: int = Field(6, ge=2, le=12)
    hours_per_week: int = Field(10, ge=3, le=40)
    use_ai: bool = True

    @field_validator("target_role")
    @classmethod
    def _r(cls, v: str) -> str:
        return v.strip()


class TaskStatusIn(BaseModel):
    status: str

    @field_validator("status")
    @classmethod
    def _s(cls, v: str) -> str:
        if v not in ("todo", "in_progress", "done"):
            raise ValueError("status must be todo, in_progress or done")
        return v


class AIWeekPersonalisation(BaseModel):
    week: int = Field(ge=1, le=12)
    coding_task: str = Field(min_length=1, max_length=600)
    mini_project: str = Field(min_length=1, max_length=600)


class AIRoadmapPersonalisation(BaseModel):
    weeks: list[AIWeekPersonalisation] = Field(default_factory=list, max_length=12)
