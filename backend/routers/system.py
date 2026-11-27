from fastapi import APIRouter, Depends, HTTPException

from ai_engine import LLMProvider
from backend.config import Settings
from backend.deps import get_ai, get_repo, get_settings_dep
from backend.security import expensive_rate_limit
from backend.schemas import AIPingResponse, AIStatus, HealthResponse
from database.repository import Repository

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health", response_model=HealthResponse)
def health(settings: Settings = Depends(get_settings_dep), repo: Repository = Depends(get_repo)):
    return HealthResponse(status="ok", version=settings.app_version, database_ok=repo.ping())


@router.get("/ai/status", response_model=AIStatus)
def ai_status(settings: Settings = Depends(get_settings_dep)):
    """Reports configuration state only. Secrets are never returned."""
    try:
        from backend.deps import provider_options
        configured = bool(provider_options(settings).get("api_key"))
    except Exception:  # noqa: BLE001
        configured = False
    return AIStatus(
        provider=settings.ai_provider,
        model=settings.openrouter_model if settings.ai_provider == "openrouter" else None,
        configured=configured,
        github_token_configured=bool(settings.github_token),
    )


@router.post("/ai/ping", response_model=AIPingResponse, dependencies=[Depends(expensive_rate_limit)])
def ai_ping(ai: LLMProvider = Depends(get_ai)):
    """Real round-trip to the configured model. Errors surface as 503/502 with a fix hint."""
    result = ai.generate("Reply with the single word: ready", temperature=0.0)
    return AIPingResponse(ok=True, provider=result.provider, model=result.model,
                          latency_ms=result.latency_ms, reply=result.text.strip()[:80])


@router.get("/ai/model-check", dependencies=[Depends(expensive_rate_limit)])
def ai_model_check(ai: LLMProvider = Depends(get_ai)):
    """Checks the configured model id against OpenRouter's public catalogue (no key is sent, no tokens are used)."""
    check = getattr(ai, "check_model", None)
    if check is None:
        raise HTTPException(501, "The active AI provider does not support model catalogue checks.")
    return check()
