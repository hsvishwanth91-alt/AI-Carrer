from fastapi import APIRouter, Depends, HTTPException

from backend.deps import get_repo
from database.repository import Repository
from modules.common.context import load_context
from modules.skill_verification import service
from modules.skill_verification.schemas import VerificationReport, VerifyRequest

router = APIRouter(prefix="/api/skills", tags=["skill-verification"])


def selected_internships(ctx: dict, ids: list[int]) -> list[dict]:
    if not ids:
        return ctx["internships"]
    chosen = [i for i in ctx["internships"] if i["id"] in ids]
    if len(chosen) != len(set(ids)):
        raise HTTPException(404, "One or more internship analyses were not found.")
    return chosen


@router.post("/verify", response_model=VerificationReport)
def verify(req: VerifyRequest, repo: Repository = Depends(get_repo)):
    ctx = load_context(repo)
    internships = selected_internships(ctx, req.internship_ids)
    try:
        report = service.verify(req.target_role, ctx, internships)
    except service.NoEvidenceError as exc:
        raise HTTPException(409, str(exc)) from exc
    report.analysis_id = repo.save_analysis("skills", f"Skill verification for {req.target_role}",
                                            {"input": req.model_dump(), "report": report.model_dump(exclude={"analysis_id"})}, score=report.coverage_percent)
    repo.replace_skill_evidence([{"skill": i.skill, "status": i.status, "explanation": i.explanation,
                                  "sources": [e.model_dump() for e in i.evidence]} for i in report.items])
    return report
