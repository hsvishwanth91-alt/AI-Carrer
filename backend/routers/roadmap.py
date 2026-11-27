from fastapi import APIRouter, Depends, HTTPException

from ai_engine import LLMProvider
from backend.deps import get_ai, get_repo
from backend.security import expensive_rate_limit
from database.repository import Repository
from modules.career_roadmap import service
from modules.career_roadmap.schemas import RoadmapCreate, TaskStatusIn
from modules.common.context import load_context

router = APIRouter(prefix="/api/roadmap", tags=["career-roadmap"])


def _payload(repo: Repository, rm: dict | None) -> dict:
    if rm is None:
        return {"roadmap": None, "tasks": [], "progress": None}
    tasks = repo.list_tasks(rm["id"])
    return {"roadmap": rm, "tasks": tasks, "progress": service.progress(tasks)}


@router.post("/generate", status_code=201, dependencies=[Depends(expensive_rate_limit)])
def generate(req: RoadmapCreate, repo: Repository = Depends(get_repo), ai: LLMProvider = Depends(get_ai)):
    ctx = load_context(repo)
    rid = service.generate(repo, req.target_role, req.weeks, req.hours_per_week, ctx, ctx["internships"], ai if req.use_ai else None)
    return _payload(repo, repo.get_roadmap(rid))


@router.get("")
def active(repo: Repository = Depends(get_repo)):
    return _payload(repo, repo.active_roadmap())


@router.patch("/tasks/{task_id}")
def set_status(task_id: int, body: TaskStatusIn, repo: Repository = Depends(get_repo)):
    task = repo.get_task(task_id)
    if task is None:
        raise HTTPException(404, "Task not found.")
    repo.set_task_status(task_id, body.status)
    return _payload(repo, repo.get_roadmap(task["roadmap_id"]))


@router.post("/{roadmap_id}/adapt")
def adapt(roadmap_id: int, repo: Repository = Depends(get_repo)):
    rm = repo.get_roadmap(roadmap_id)
    if rm is None:
        raise HTTPException(404, "Roadmap not found.")
    ctx = load_context(repo)
    result = service.adapt(repo, rm, ctx, ctx["internships"])
    return {**_payload(repo, repo.get_roadmap(roadmap_id)), "adaptation": result}


@router.delete("/{roadmap_id}", status_code=204)
def delete(roadmap_id: int, repo: Repository = Depends(get_repo)):
    if not repo.delete_roadmap(roadmap_id):
        raise HTTPException(404, "Roadmap not found.")
