from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import ValidationError

from ai_engine import LLMProvider
from backend.config import Settings
from backend.deps import get_ai, get_repo, get_settings_dep
from backend.security import expensive_rate_limit
from backend.uploads import read_pdf_upload
from database.repository import Repository
from modules.linkedin_analyzer import parser, service
from modules.linkedin_analyzer.schemas import LinkedInReport, LinkedInRequest

router = APIRouter(prefix="/api/linkedin", tags=["linkedin-analyzer"])


def _run(req: LinkedInRequest, repo: Repository, ai: LLMProvider, source: str) -> LinkedInReport:
    report = service.analyze(req, ai if req.use_ai else None)
    title = (req.headline or req.target_role or "LinkedIn profile")[:60]
    report.analysis_id = repo.save_analysis(
        "linkedin", f"{title} ({report.score_label})",
        {"source": source, "input": req.model_dump(exclude={"use_ai"}), "report": report.model_dump(exclude={"analysis_id"})},
        score=report.quality_score)
    return report


@router.post("/analyze", response_model=LinkedInReport, dependencies=[Depends(expensive_rate_limit)])
def analyze(req: LinkedInRequest, repo: Repository = Depends(get_repo), ai: LLMProvider = Depends(get_ai)):
    return _run(req, repo, ai, "text")


@router.post("/analyze-pdf", response_model=LinkedInReport, dependencies=[Depends(expensive_rate_limit)])
async def analyze_pdf(file: UploadFile = File(...), target_role: str = Form(""), linkedin_url: str = Form(""),
                      use_ai: bool = Form(True), repo: Repository = Depends(get_repo), ai: LLMProvider = Depends(get_ai),
                      settings: Settings = Depends(get_settings_dep)):
    """Upload a LinkedIn 'Save to PDF' export. The text is extracted in memory; the PDF itself is not stored."""
    data = await read_pdf_upload(file, settings.max_upload_mb)
    try:
        text = parser.extract_pdf_text(data)
        req = LinkedInRequest(profile_text=text[:30000], target_role=target_role, linkedin_url=linkedin_url, use_ai=use_ai)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except ValidationError as exc:
        raise HTTPException(422, "; ".join(e["msg"] for e in exc.errors())) from exc
    return _run(req, repo, ai, "pdf")
