from fastapi import APIRouter, Depends, HTTPException

from backend.deps import get_repo
from backend.schemas import DeleteAllDataRequest, DeleteAllDataResponse
from database.repository import Repository

router = APIRouter(prefix="/api/privacy", tags=["privacy"])


@router.delete("/data", response_model=DeleteAllDataResponse)
def delete_all_data(body: DeleteAllDataRequest, repo: Repository = Depends(get_repo)):
    """Permanently remove every locally stored report and interview record."""
    if body.confirm is not True:
        raise HTTPException(422, "Set confirm to true to delete all locally stored data.")
    return DeleteAllDataResponse(deleted=repo.clear_personal_data())
