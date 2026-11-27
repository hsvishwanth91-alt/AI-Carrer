from fastapi import APIRouter, Depends, HTTPException, Query

from backend.deps import get_repo
from backend.module_registry import MODULE_KEYS
from backend.schemas import AnalysisDetail, AnalysisOut
from database.repository import Repository

router = APIRouter(prefix="/api/analyses", tags=["analyses"])


@router.get("", response_model=list[AnalysisOut])
def list_analyses(module: str | None = None, limit: int = Query(50, ge=1, le=200),
                  repo: Repository = Depends(get_repo)):
    if module is not None and module not in MODULE_KEYS:
        raise HTTPException(422, f"Unknown module '{module}'. Valid: {sorted(MODULE_KEYS)}")
    return repo.list_analyses(module=module, limit=limit)


@router.get("/{analysis_id}", response_model=AnalysisDetail)
def get_analysis(analysis_id: int, repo: Repository = Depends(get_repo)):
    row = repo.get_analysis(analysis_id)
    if row is None:
        raise HTTPException(404, "Analysis not found.")
    return row


@router.delete("/{analysis_id}", status_code=204)
def delete_analysis(analysis_id: int, repo: Repository = Depends(get_repo)):
    if not repo.delete_analysis(analysis_id):
        raise HTTPException(404, "Analysis not found.")
