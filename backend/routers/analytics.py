from fastapi import APIRouter, Depends

from backend.deps import get_repo
from database.repository import Repository
from modules.analytics import service

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


@router.get("/overview")
def overview(repo: Repository = Depends(get_repo)):
    """Everything on the analytics dashboard, computed from saved records."""
    return service.build_overview(repo)
