from typing import Any

from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str
    version: str
    database_ok: bool


class AIStatus(BaseModel):
    provider: str
    model: str | None
    configured: bool
    github_token_configured: bool


class AIPingResponse(BaseModel):
    ok: bool
    provider: str
    model: str
    latency_ms: int
    reply: str


class ModuleSummary(BaseModel):
    key: str
    label: str
    stage: int
    implemented: bool
    analyses_count: int
    latest_score: float | None


class DashboardSummary(BaseModel):
    total_analyses: int
    modules: list[ModuleSummary]
    readiness_score: float | None  # None until the Stage 4 simulator has run
    readiness_note: str
    ai: AIStatus


class AnalysisOut(BaseModel):
    id: int
    module: str
    title: str
    score: float | None
    created_at: str


class AnalysisDetail(AnalysisOut):
    payload: dict[str, Any]


class DeleteAllDataRequest(BaseModel):
    """Explicit acknowledgement prevents accidental local-data deletion."""
    confirm: bool = False


class DeleteAllDataResponse(BaseModel):
    deleted: dict[str, int]
