from fastapi import APIRouter, Depends, HTTPException

from ai_engine import LLMProvider
from backend.deps import get_ai, get_repo
from backend.security import expensive_rate_limit
from database.repository import Repository
from modules.career_twin import service
from modules.career_twin.schemas import IdeasRequest, MatchRequest, MissionGenerate, MissionStatus, RoleRequest, WhatIfRequest
from modules.common.context import all_reports, load_context

router = APIRouter(prefix="/api/twin", tags=["ai-career-twin"])


def _need(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except ValueError as exc:  # "no skill data yet" -> 409 with a fix hint
        raise HTTPException(409, str(exc)) from exc


def _save(repo: Repository, kind: str, title: str, report: dict, score: float | None) -> int:
    return repo.save_analysis("twin", f"{kind}: {title}"[:100], {"input": {"kind": kind}, "report": report}, score=score)


@router.get("/context")
def context(repo: Repository = Depends(get_repo)):
    from modules.common.roles import DEFAULT_ROLES
    return {**service.context_summary(load_context(repo)), "roles": DEFAULT_ROLES, "week_start": service.week_start()}


@router.post("/what-if")
def what_if(req: WhatIfRequest, repo: Repository = Depends(get_repo)):
    result = _need(service.what_if, req.target_role, [a.model_dump() for a in req.actions], load_context(repo))
    result["analysis_id"] = _save(repo, "What-if", req.target_role, result, result["coverage"]["after"])
    return result


@router.post("/priorities")
def priorities(req: RoleRequest, repo: Repository = Depends(get_repo)):
    result = _need(service.priorities, req.target_role, load_context(repo), req.limit)
    result["analysis_id"] = _save(repo, "Skill priorities", req.target_role, result, result["coverage"])
    return result


@router.post("/match-explanation", dependencies=[Depends(expensive_rate_limit)])
def match_explanation(req: MatchRequest, repo: Repository = Depends(get_repo), ai: LLMProvider = Depends(get_ai)):
    ctx = load_context(repo)
    posting = next((i for i in ctx["internships"] if i["id"] == req.internship_id), None)
    if posting is None:
        raise HTTPException(404, "That internship analysis was not found. Analyse the posting in Internship Intelligence first.")
    result = _need(service.explain_match, posting, ctx, ai if req.use_ai else None)
    result["analysis_id"] = _save(repo, "Match explanation", result["title"], result, result["match_percent"])
    return result


@router.post("/project-ideas", dependencies=[Depends(expensive_rate_limit)])
def project_ideas(req: IdeasRequest, repo: Repository = Depends(get_repo), ai: LLMProvider = Depends(get_ai)):
    result = _need(service.project_ideas, req.target_role, load_context(repo), req.count, ai if req.use_ai else None)
    result["analysis_id"] = _save(repo, "Project ideas", req.target_role, result, None)
    return result


def _missions_payload(repo: Repository, week: str) -> dict:
    items = repo.list_missions(week)
    done = sum(m["status"] == "done" for m in items)
    return {"week_start": week, "missions": items, "done": done, "total": len(items),
            "percent": round(100 * done / len(items)) if items else 0,
            "hours_total": round(sum(m["estimated_hours"] for m in items), 1),
            "hours_done": round(sum(m["estimated_hours"] for m in items if m["status"] == "done"), 1)}


@router.get("/missions")
def missions(week_start: str | None = None, repo: Repository = Depends(get_repo)):
    return _missions_payload(repo, week_start or service.week_start())


@router.post("/missions/generate", status_code=201)
def generate_missions(req: MissionGenerate, repo: Repository = Depends(get_repo)):
    week = service.week_start()
    existing = repo.list_missions(week)
    if existing and not req.replace_open:
        raise HTTPException(409, "This week already has missions. Finish them, or regenerate the unfinished ones.")
    plan = _need(service.plan_missions, req.target_role, load_context(repo), req.hours_per_week)
    if req.replace_open and existing:
        repo.delete_open_missions(week)
        kept = {(m["skill"], m["kind"]) for m in existing if m["status"] == "done"}  # finished work is never duplicated
        plan["missions"] = [m for m in plan["missions"] if (m["skill"], m["kind"]) not in kept]
    repo.add_missions(week, req.target_role, plan["missions"])
    return {**_missions_payload(repo, week), "plan_message": plan["message"], "status_source": plan["status_source"]}


@router.patch("/missions/{mission_id}")
def set_mission(mission_id: int, body: MissionStatus, repo: Repository = Depends(get_repo)):
    m = repo.get_mission(mission_id)
    if m is None:
        raise HTTPException(404, "Mission not found.")
    repo.set_mission_status(mission_id, body.status)
    return _missions_payload(repo, m["week_start"])


@router.get("/forecast")
def forecast(target_role: str | None = None, repo: Repository = Depends(get_repo)):
    ctx = load_context(repo)
    missions_all = repo.list_missions()
    role = (target_role or "").strip() or (missions_all[0]["target_role"] if missions_all else None) or (ctx["skills"]["report"].get("target_role") if ctx.get("skills") else None)
    history = [{"id": r["id"], "created_at": r["created_at"], "score": r["score"]} for r in reversed(all_reports(repo, "readiness", 50)) if r["score"] is not None]
    return service.forecast(role, ctx, missions_all, repo.completed_roadmap_tasks(), repo.open_roadmap_task_count(), history)
