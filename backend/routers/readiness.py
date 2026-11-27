from fastapi import APIRouter, Depends, HTTPException

from backend.deps import get_repo
from database.repository import Repository
from modules.common.context import load_context
from modules.readiness_simulator import service
from modules.readiness_simulator.schemas import ReadinessReport, ReadinessRequest

router = APIRouter(prefix="/api/readiness", tags=["readiness-simulator"])


@router.post("/simulate", response_model=ReadinessReport)
def simulate(req: ReadinessRequest, repo: Repository = Depends(get_repo)):
    ctx = load_context(repo)
    posting = None
    if req.internship_id is not None:
        posting = next((i for i in ctx["internships"] if i["id"] == req.internship_id), None)
        if posting is None:
            raise HTTPException(404, "That internship analysis was not found. Analyse the posting in Internship Intelligence first.")
    sessions = []
    for s in repo.list_sessions("assessment"):
        sessions.append({**s, "turns": repo.list_turns(s["id"])})
    report = service.simulate(req.target_role, ctx, posting, sessions)
    report.analysis_id = repo.save_analysis(
        "readiness", f"Readiness for {req.target_role}" + (f" - {report.overall_score:g}" if report.overall_score is not None else " - not enough data"),
        {"input": req.model_dump(), "report": report.model_dump(exclude={"analysis_id"})}, score=report.overall_score)
    return report
