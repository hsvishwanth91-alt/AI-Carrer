from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException

from ai_engine import AIError, LLMProvider
from backend.deps import get_ai, get_repo
from backend.security import expensive_rate_limit
from database.repository import Repository
from modules.common.context import load_context
from modules.common.roles import DEFAULT_ROLES, EXPERIENCE_LEVELS, topics_for
from modules.common.skills import canonical
from modules.interview_engine import service
from modules.interview_engine.rubric import LEVELS, next_difficulty, rubric_for_display
from modules.interview_engine.schemas import AnswerIn, AssessmentCreate, AssessmentSubmit, HintIn, SessionCreate

router = APIRouter(prefix="/api/interview", tags=["adaptive-interviewer"])


def _topics(body: SessionCreate) -> list[str]:
    return [canonical(t) or t for t in body.topics] or topics_for(body.role)[:3]


def _detail(repo: Repository, sid: int) -> dict:
    s = repo.get_session(sid)
    if s is None:
        raise HTTPException(404, "Interview session not found.")
    turns = repo.list_turns(sid)
    return {"session": s, "turns": turns, "pending_turn": next((t for t in turns if t["answer"] is None), None),
            "summary": service.session_summary(turns)}


def _session_or_404(repo: Repository, sid: int, mode: str) -> dict:
    s = repo.get_session(sid)
    if s is None or s["mode"] != mode:
        raise HTTPException(404, "Session not found.")
    return s


def _turn_or_404(repo: Repository, sid: int, turn_id: int) -> dict:
    t = repo.get_turn(turn_id)
    if t is None or t["session_id"] != sid:
        raise HTTPException(404, "Question not found in this session.")
    return t


@router.get("/options")
def options(ai: LLMProvider = Depends(get_ai)):
    return {"roles": DEFAULT_ROLES, "levels": LEVELS, "experience_levels": EXPERIENCE_LEVELS, "topics_by_role": {r: topics_for(r) for r in DEFAULT_ROLES},
            "ai_configured": ai.is_configured, "rubric": rubric_for_display()}


@router.post("/sessions", status_code=201, dependencies=[Depends(expensive_rate_limit)])
def start_session(body: SessionCreate, repo: Repository = Depends(get_repo), ai: LLMProvider = Depends(get_ai)):
    ctx = load_context(repo)
    pers = service.personalisation(ctx, body.role) if body.personalise else {"used": False}
    topics = _topics(body)
    qs, src = service.generate_questions(ai, body.role, body.experience_level, topics, body.difficulty, 1, pers)  # before saving: no orphan sessions
    sid = repo.create_session(body.role, body.difficulty, body.experience_level, topics, "practice", pers["used"])
    repo.add_turn(sid, qs[0]["topic"], body.difficulty, qs[0]["question"], "new_topic", src)
    return _detail(repo, sid)


@router.get("/sessions")
def list_sessions(mode: str | None = None, repo: Repository = Depends(get_repo)):
    if mode not in (None, "practice", "assessment"):
        raise HTTPException(422, "mode must be practice or assessment")
    return repo.list_sessions(mode)


@router.get("/sessions/{sid}")
def get_session(sid: int, repo: Repository = Depends(get_repo)):
    return _detail(repo, sid)


@router.delete("/sessions/{sid}", status_code=204)
def delete_session(sid: int, repo: Repository = Depends(get_repo)):
    if not repo.delete_session(sid):
        raise HTTPException(404, "Session not found.")


@router.post("/sessions/{sid}/hint", dependencies=[Depends(expensive_rate_limit)])
def hint(sid: int, body: HintIn, repo: Repository = Depends(get_repo), ai: LLMProvider = Depends(get_ai)):
    s = _session_or_404(repo, sid, "practice")
    t = _turn_or_404(repo, sid, body.turn_id)
    if t["answer"] is not None:
        raise HTTPException(409, "This question has already been answered.")
    h = service.generate_hint(ai, s["role"], t["topic"], t["question"])
    repo.save_hint(t["id"], h)
    return {"hint": h, "hints_used": t["hints_used"] + 1}


@router.post("/sessions/{sid}/answer", dependencies=[Depends(expensive_rate_limit)])
def answer(sid: int, body: AnswerIn, repo: Repository = Depends(get_repo), ai: LLMProvider = Depends(get_ai)):
    s = _session_or_404(repo, sid, "practice")
    if s["status"] != "active":
        raise HTTPException(409, "This session has finished. Start a new one to continue practising.")
    t = _turn_or_404(repo, sid, body.turn_id)
    if t["answer"] is not None:
        raise HTTPException(409, "This question has already been answered.")
    ev = service.evaluate_answer(ai, s["role"], t["topic"], t["difficulty"], t["question"], body.answer)  # AI errors propagate as 502/503; nothing saved
    repo.save_answer(t["id"], body.answer, ev, ev["score"])
    new_diff = next_difficulty(s["current_difficulty"], ev["score"])
    repo.update_session(sid, current_difficulty=new_diff, score=repo.session_average(sid))
    return {**_next_payload(repo, sid, ai, ctx_role=s["role"]), "evaluation": ev, "answered_turn": repo.get_turn(t["id"]),
            "difficulty_change": {"from": s["current_difficulty"], "to": new_diff}}


def _next_payload(repo: Repository, sid: int, ai: LLMProvider, ctx_role: str) -> dict:
    s = repo.get_session(sid)
    turns = repo.list_turns(sid)
    pers = service.personalisation(load_context(repo), ctx_role) if s["personalised"] else None
    try:
        nq = service.next_question(ai, s, turns, pers)
        tid = repo.add_turn(sid, nq["topic"], nq["difficulty"], nq["question"], nq["kind"], nq["source"])
        return {"next_turn": repo.get_turn(tid), "next_note": "", "session": repo.get_session(sid), "summary": service.session_summary(repo.list_turns(sid))}
    except AIError as exc:
        return {"next_turn": None, "next_note": f"Your answer was saved, but the next question could not be generated: {exc} Use 'Next question' to retry.",
                "session": s, "summary": service.session_summary(turns)}


@router.post("/sessions/{sid}/next", dependencies=[Depends(expensive_rate_limit)])
def next_question(sid: int, repo: Repository = Depends(get_repo), ai: LLMProvider = Depends(get_ai)):
    s = _session_or_404(repo, sid, "practice")
    if s["status"] != "active":
        raise HTTPException(409, "This session has finished.")
    if any(t["answer"] is None for t in repo.list_turns(sid)):
        raise HTTPException(409, "Answer the current question first.")
    pers = service.personalisation(load_context(repo), s["role"]) if s["personalised"] else None
    nq = service.next_question(ai, s, repo.list_turns(sid), pers)
    repo.add_turn(sid, nq["topic"], nq["difficulty"], nq["question"], nq["kind"], nq["source"])
    return _detail(repo, sid)


@router.post("/sessions/{sid}/finish")
def finish(sid: int, repo: Repository = Depends(get_repo)):
    _session_or_404(repo, sid, "practice")
    repo.update_session(sid, status="completed", score=repo.session_average(sid), ended_at=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"))
    return _detail(repo, sid)


# ---- Technical assessment (Stage B of the readiness simulator) ----
@router.post("/assessments", status_code=201, dependencies=[Depends(expensive_rate_limit)])
def start_assessment(body: AssessmentCreate, repo: Repository = Depends(get_repo), ai: LLMProvider = Depends(get_ai)):
    ctx = load_context(repo)
    pers = service.personalisation(ctx, body.role) if body.personalise else {"used": False}
    topics = _topics(body) if body.topics else topics_for(body.role)[:5]
    qs, src = service.generate_questions(ai, body.role, body.experience_level, topics, body.difficulty, body.num_questions, pers)
    sid = repo.create_session(body.role, body.difficulty, body.experience_level, topics, "assessment", pers["used"])
    for q in qs:
        repo.add_turn(sid, q["topic"], body.difficulty, q["question"], "assessment", src)
    return _detail(repo, sid)


@router.post("/assessments/{sid}/submit", dependencies=[Depends(expensive_rate_limit)])
def submit_assessment(sid: int, body: AssessmentSubmit, repo: Repository = Depends(get_repo), ai: LLMProvider = Depends(get_ai)):
    s = _session_or_404(repo, sid, "assessment")
    evaluated, skipped = [], []
    for a in body.answers:
        t = _turn_or_404(repo, sid, a.turn_id)
        if t["answer"] is not None:
            skipped.append(t["id"])
            continue
        ev = service.evaluate_answer(ai, s["role"], t["topic"], t["difficulty"], t["question"], a.answer)
        repo.save_answer(t["id"], a.answer, ev, ev["score"])
        evaluated.append(t["id"])
    turns = repo.list_turns(sid)
    done = all(t["answer"] is not None for t in turns)
    repo.update_session(sid, score=repo.session_average(sid), status="completed" if done else "active",
                        **({"ended_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")} if done else {}))
    return {**_detail(repo, sid), "evaluated_turn_ids": evaluated, "already_answered_turn_ids": skipped}
