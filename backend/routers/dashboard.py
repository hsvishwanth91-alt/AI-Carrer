from fastapi import APIRouter, Depends

from backend.config import Settings
from backend.deps import get_repo, get_settings_dep
from backend.module_registry import MODULES
from backend.routers.system import ai_status
from backend.schemas import DashboardSummary, ModuleSummary
from database.repository import Repository

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/summary", response_model=DashboardSummary)
def summary(settings: Settings = Depends(get_settings_dep), repo: Repository = Depends(get_repo)):
    stats = repo.module_stats()
    sessions = repo.list_sessions()
    scored = [s["score"] for s in sessions if s["score"] is not None]
    stats["interview"] = {"count": len(sessions), "latest_score": scored[0] if scored else None}
    rm = repo.active_roadmap()
    if rm:
        from modules.career_roadmap.service import progress
        stats["roadmap"] = {"count": 1, "latest_score": float(progress(repo.list_tasks(rm["id"]))["percent"])}
    modules = [
        ModuleSummary(
            key=m.key, label=m.label, stage=m.stage, implemented=m.implemented,
            analyses_count=stats.get(m.key, {}).get("count", 0),
            latest_score=stats.get(m.key, {}).get("latest_score"),
        )
        for m in MODULES
    ]
    return DashboardSummary(
        total_analyses=sum(m.analyses_count for m in modules),
        modules=modules,
        readiness_score=stats.get("readiness", {}).get("latest_score"),
        readiness_note="Run the Readiness Simulator to compute this from your saved analyses. No demo values are shown.",
        ai=ai_status(settings),
    )
