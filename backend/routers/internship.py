from fastapi import APIRouter, Depends

from backend.deps import get_repo
from database.repository import Repository
from modules.common.context import load_context
from modules.common.requirements import user_statuses
from modules.internship_intelligence import service
from modules.internship_intelligence.schemas import InternshipReport, InternshipRequest

router = APIRouter(prefix="/api/internship", tags=["internship-intelligence"])


@router.post("/analyze", response_model=InternshipReport)
def analyze(req: InternshipRequest, repo: Repository = Depends(get_repo)):
    statuses, src = user_statuses(load_context(repo))
    report = service.analyze(req, statuses, src)
    title = f"{report.title}" + (f" @ {report.company}" if report.company else "")
    report.analysis_id = repo.save_analysis(
        "internship", title[:100],
        {"input": {"title": req.title, "company": req.company, "description_chars": len(req.description)}, "report": report.model_dump(exclude={"analysis_id"})},
        score=report.match_percent)
    return report
