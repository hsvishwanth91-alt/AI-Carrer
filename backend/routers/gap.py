from fastapi import APIRouter, Depends, HTTPException

from backend.deps import get_repo
from database.repository import Repository
from modules.common.context import load_context
from modules.common.requirements import user_statuses
from modules.gap_analysis import service
from modules.gap_analysis.schemas import GapReport, GapRequest

router = APIRouter(prefix="/api/gap", tags=["gap-analysis"])


@router.post("/analyze", response_model=GapReport)
def analyze(req: GapRequest, repo: Repository = Depends(get_repo)):
    ctx = load_context(repo)
    statuses, src = user_statuses(ctx)
    if statuses is None:
        raise HTTPException(409, "No skill data yet. Analyse your resume and run Skill Verification first.")
    report = service.analyze(req.target_role, statuses, src, ctx["internships"])
    report.analysis_id = repo.save_analysis("gap", f"Gap analysis for {req.target_role}",
                                            {"input": req.model_dump(), "report": report.model_dump(exclude={"analysis_id"})}, score=report.coverage_percent)
    return report
