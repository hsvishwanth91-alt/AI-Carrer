from typing import Literal

from pydantic import BaseModel, Field, field_validator

from modules.common.skills import canonical

ActionType = Literal["learn_skill", "complete_project", "gain_experience", "pass_assessment"]


class _RoleModel(BaseModel):
    target_role: str = Field(..., min_length=2, max_length=120)

    @field_validator("target_role")
    @classmethod
    def _strip_role(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 2:
            raise ValueError("Enter a target role.")
        return v


class WhatIfAction(BaseModel):
    action: ActionType
    skills: list[str] = Field(..., min_length=1, max_length=6)

    @field_validator("skills")
    @classmethod
    def _skills(cls, v: list[str]) -> list[str]:
        out: list[str] = []
        for raw in v:
            c = canonical(raw)
            if c is None:
                raise ValueError(f"'{raw[:40]}' is not in the platform's skill vocabulary (for example: python, fastapi, rag, docker, sql).")
            if c not in out:
                out.append(c)
        return out


class WhatIfRequest(_RoleModel):
    actions: list[WhatIfAction] = Field(..., min_length=1, max_length=8)


class RoleRequest(_RoleModel):
    limit: int = Field(8, ge=1, le=15)


class MatchRequest(BaseModel):
    internship_id: int
    use_ai: bool = False


class IdeasRequest(_RoleModel):
    count: int = Field(3, ge=1, le=5)
    use_ai: bool = False


class MissionGenerate(_RoleModel):
    hours_per_week: int = Field(8, ge=2, le=40)
    replace_open: bool = False


class MissionStatus(BaseModel):
    status: Literal["todo", "done"]


class AIIdea(BaseModel):
    title: str = Field(..., min_length=5, max_length=120)
    pitch: str = Field(..., min_length=20, max_length=600)
    skills: list[str] = Field(..., min_length=1, max_length=6)
    deliverables: list[str] = Field(..., min_length=2, max_length=6)


class AIIdeas(BaseModel):
    ideas: list[AIIdea] = Field(..., min_length=1, max_length=6)


class AINarrative(BaseModel):
    summary: str = Field(..., min_length=30, max_length=900)
