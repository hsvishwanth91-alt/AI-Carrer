"""Thin HTTP client for the FastAPI backend. The UI never touches the database or AI directly."""
import os
from pathlib import Path

import requests
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")


def _normalize_api_base_url(value: str) -> str:
    value = value.strip().rstrip("/")
    if not value:
        raise ValueError("API_BASE_URL must not be empty.")
    if "://" not in value:
        value = f"https://{value}"
    return value


API_BASE_URL = _normalize_api_base_url(os.getenv("API_BASE_URL", "http://127.0.0.1:8000"))


class ApiError(Exception):
    """Raised with a user-readable message."""


def _request(method: str, path: str, timeout: int = 120, **kwargs):
    url = f"{API_BASE_URL}{path}"
    try:
        resp = requests.request(method, url, timeout=timeout, **kwargs)
    except requests.ConnectionError as exc:
        raise ApiError(f"Cannot reach the backend at {API_BASE_URL}. Start it with `python run.py`.") from exc
    except requests.Timeout as exc:
        raise ApiError("The backend took too long to respond. Try again.") from exc
    if not resp.ok:
        try:
            detail = resp.json().get("detail", resp.text)
        except ValueError:
            detail = resp.text
        raise ApiError(str(detail))
    return resp.json() if resp.content else None


def get_health():
    return _request("GET", "/api/health")


def get_dashboard_summary():
    return _request("GET", "/api/dashboard/summary")


def get_ai_status():
    return _request("GET", "/api/ai/status")


def ping_ai():
    return _request("POST", "/api/ai/ping", timeout=60)


def list_analyses(module: str | None = None, limit: int = 20):
    params = {"limit": limit, **({"module": module} if module else {})}
    return _request("GET", "/api/analyses", params=params)


# ---- Stage 3 ----
def analyze_scam(payload: dict):
    return _request("POST", "/api/scam/analyze", json=payload, timeout=60)


def analyze_github(payload: dict):
    return _request("POST", "/api/github/analyze", json=payload, timeout=120)


def analyze_linkedin(payload: dict):
    return _request("POST", "/api/linkedin/analyze", json=payload, timeout=90)


def analyze_linkedin_pdf(filename: str, data: bytes, target_role: str = "", use_ai: bool = True):
    return _request("POST", "/api/linkedin/analyze-pdf", timeout=90,
                    files={"file": (filename, data, "application/pdf")},
                    data={"target_role": target_role, "use_ai": str(use_ai).lower()})


# ---- Stage 2 ----
def analyze_resume(payload: dict):
    return _request("POST", "/api/resume/analyze", json=payload, timeout=90)


def analyze_resume_pdf(filename: str, data: bytes, target_role: str = "", use_ai: bool = True):
    return _request("POST", "/api/resume/analyze-pdf", timeout=90, files={"file": (filename, data, "application/pdf")},
                    data={"target_role": target_role, "use_ai": str(use_ai).lower()})


def analyze_internship(payload: dict):
    return _request("POST", "/api/internship/analyze", json=payload)


def verify_skills(payload: dict):
    return _request("POST", "/api/skills/verify", json=payload)


def analyze_gap(payload: dict):
    return _request("POST", "/api/gap/analyze", json=payload)


# ---- Stage 4 ----
def interview_options():
    return _request("GET", "/api/interview/options")


def start_session(payload: dict):
    return _request("POST", "/api/interview/sessions", json=payload, timeout=90)


def get_session(sid: int):
    return _request("GET", f"/api/interview/sessions/{sid}")


def list_sessions(mode: str | None = None):
    return _request("GET", "/api/interview/sessions", params={"mode": mode} if mode else None)


def session_hint(sid: int, turn_id: int):
    return _request("POST", f"/api/interview/sessions/{sid}/hint", json={"turn_id": turn_id}, timeout=60)


def session_answer(sid: int, turn_id: int, answer: str):
    return _request("POST", f"/api/interview/sessions/{sid}/answer", json={"turn_id": turn_id, "answer": answer}, timeout=120)


def session_next(sid: int):
    return _request("POST", f"/api/interview/sessions/{sid}/next", timeout=90)


def session_finish(sid: int):
    return _request("POST", f"/api/interview/sessions/{sid}/finish")


def start_assessment(payload: dict):
    return _request("POST", "/api/interview/assessments", json=payload, timeout=90)


def submit_assessment(sid: int, answers: list[dict]):
    return _request("POST", f"/api/interview/assessments/{sid}/submit", json={"answers": answers}, timeout=300)


def simulate_readiness(payload: dict):
    return _request("POST", "/api/readiness/simulate", json=payload, timeout=30)


def roadmap_generate(payload: dict):
    return _request("POST", "/api/roadmap/generate", json=payload, timeout=90)


def roadmap_get():
    return _request("GET", "/api/roadmap")


def roadmap_set_status(task_id: int, status: str):
    return _request("PATCH", f"/api/roadmap/tasks/{task_id}", json={"status": status})


def roadmap_adapt(roadmap_id: int):
    return _request("POST", f"/api/roadmap/{roadmap_id}/adapt")


def roadmap_delete(roadmap_id: int):
    return _request("DELETE", f"/api/roadmap/{roadmap_id}")


def analytics_overview():
    return _request("GET", "/api/analytics/overview")


def delete_all_local_data():
    return _request("DELETE", "/api/privacy/data", json={"confirm": True})


# ---- AI Career Twin ----
def twin_context():
    return _request("GET", "/api/twin/context")


def twin_what_if(payload: dict):
    return _request("POST", "/api/twin/what-if", json=payload)


def twin_priorities(payload: dict):
    return _request("POST", "/api/twin/priorities", json=payload)


def twin_match(payload: dict):
    return _request("POST", "/api/twin/match-explanation", json=payload, timeout=90)


def twin_ideas(payload: dict):
    return _request("POST", "/api/twin/project-ideas", json=payload, timeout=90)


def twin_missions():
    return _request("GET", "/api/twin/missions")


def twin_generate_missions(payload: dict):
    return _request("POST", "/api/twin/missions/generate", json=payload)


def twin_set_mission(mission_id: int, status: str):
    return _request("PATCH", f"/api/twin/missions/{mission_id}", json={"status": status})


def twin_forecast(role: str | None = None):
    return _request("GET", "/api/twin/forecast", params={"target_role": role} if role else None)


def ai_model_check():
    return _request("GET", "/api/ai/model-check", timeout=30)
