from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import ValidationError

from ai_engine import LLMProvider
from backend.config import Settings
from backend.deps import get_ai, get_repo, get_settings_dep
from backend.security import expensive_rate_limit
from backend.uploads import read_pdf_upload
from database.repository import Repository
from modules.common.pdf_text import extract_pdf_text
from modules.resume_intelligence import service
from modules.resume_intelligence.schemas import ResumeReport, ResumeRequest

router = APIRouter(prefix="/api/resume", tags=["resume-intelligence"])


def _run(req: ResumeRequest, repo: Repository, ai: LLMProvider, source: str) -> ResumeReport:
    report = service.analyze(req, ai if req.use_ai else None)
    # Privacy: the raw text and contact details are not stored; only the parsed report (without the sections copy) is saved.
    report.analysis_id = repo.save_analysis(
        "resume", f"Resume ({report.score_label})",
        {"input": {"target_role": req.target_role, "source": source}, "report": report.model_dump(exclude={"analysis_id", "sections"})},
        score=report.resume_score)
    return report


@router.post("/analyze", response_model=ResumeReport, dependencies=[Depends(expensive_rate_limit)])
def analyze(req: ResumeRequest, repo: Repository = Depends(get_repo), ai: LLMProvider = Depends(get_ai)):
    return _run(req, repo, ai, "text")


@router.post("/analyze-pdf", response_model=ResumeReport, dependencies=[Depends(expensive_rate_limit)])
async def analyze_pdf(file: UploadFile = File(...), target_role: str = Form(""), use_ai: bool = Form(True),
                      repo: Repository = Depends(get_repo), ai: LLMProvider = Depends(get_ai),
                      settings: Settings = Depends(get_settings_dep)):
    """Upload a PDF resume. Text is extracted in memory; the PDF is not stored."""
    data = await read_pdf_upload(file, settings.max_upload_mb)
    try:
        req = ResumeRequest(resume_text=extract_pdf_text(data)[:30000], target_role=target_role, use_ai=use_ai)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except ValidationError as exc:
        raise HTTPException(422, "; ".join(e["msg"] for e in exc.errors())) from exc
    return _run(req, repo, ai, "pdf")
