from fastapi import APIRouter, Depends

from ai_engine import LLMProvider
from backend.deps import get_ai, get_repo
from backend.security import expensive_rate_limit
from database.repository import Repository
from modules.job_scam_detector import service
from modules.job_scam_detector.schemas import ScamReport, ScamRequest

router = APIRouter(prefix="/api/scam", tags=["job-scam-detector"])


@router.post("/analyze", response_model=ScamReport, dependencies=[Depends(expensive_rate_limit)])
def analyze(req: ScamRequest, repo: Repository = Depends(get_repo), ai: LLMProvider = Depends(get_ai)):
    """Rule-based risk assessment. The AI (if configured) only adds a plain-language summary."""
    report = service.assess(req, ai if req.use_ai_summary else None)
    title = (req.company_name or req.job_description[:50]).strip()
    report.analysis_id = repo.save_analysis(
        "scam", f"{title} - {report.risk_category} risk", {
            "input": req.model_dump(exclude={"use_ai_summary"}),
            "report": report.model_dump(exclude={"analysis_id"}),
        }, score=report.risk_score)
    return report
