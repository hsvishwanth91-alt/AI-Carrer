from fastapi import APIRouter, Depends, HTTPException, Request

from ai_engine import LLMProvider
from backend.config import Settings
from backend.deps import get_ai, get_repo, get_settings_dep
from backend.security import expensive_rate_limit
from database.repository import Repository
from modules.github_analyzer import service
from modules.github_analyzer.client import (GitHubClient, GitHubError, GitHubInputError, GitHubNotFound,
                                            GitHubRateLimited)
from modules.github_analyzer.schemas import GitHubReport, GitHubRequest

router = APIRouter(prefix="/api/github", tags=["github-analyzer"])


def get_github_client(request: Request, settings: Settings = Depends(get_settings_dep)) -> GitHubClient:
    """Tests inject `app.state.github_client`; otherwise build one from settings (token never leaves the server)."""
    injected = getattr(request.app.state, "github_client_factory", None)
    if injected is not None:
        return injected()
    return GitHubClient(token=settings.github_token)


@router.post("/analyze", response_model=GitHubReport, dependencies=[Depends(expensive_rate_limit)])
def analyze(req: GitHubRequest, repo: Repository = Depends(get_repo), client: GitHubClient = Depends(get_github_client),
            ai: LLMProvider = Depends(get_ai)):
    try:
        report = service.analyze(req, client, ai if req.use_ai_summary else None)
    except GitHubInputError as exc:
        raise HTTPException(422, str(exc)) from exc
    except GitHubNotFound as exc:
        raise HTTPException(404, str(exc)) from exc
    except GitHubRateLimited as exc:
        raise HTTPException(429, str(exc)) from exc
    except GitHubError as exc:
        raise HTTPException(502, str(exc)) from exc
    scores = [v for v in report.indicator_scores.values() if v is not None]
    report.analysis_id = repo.save_analysis(
        "github", f"@{report.username}" + (f" / {req.repo_url.rstrip('/').split('/')[-1]}" if req.repo_url else ""),
        {"input": {"username": req.username, "repo_url": req.repo_url}, "report": report.model_dump(exclude={"analysis_id"})},
        score=round(sum(scores) / len(scores), 1) if scores else None)
    return report
