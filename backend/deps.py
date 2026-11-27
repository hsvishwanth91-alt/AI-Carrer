from fastapi import Request

from ai_engine import LLMProvider, create_provider
from backend.config import Settings
from database.repository import Repository


def get_settings_dep(request: Request) -> Settings:
    return request.app.state.settings


def get_repo(request: Request) -> Repository:
    return Repository(request.app.state.settings.database_path)


def provider_options(settings: Settings) -> dict:
    """Map settings to provider constructor args. Add an `ollama` branch here later."""
    if settings.ai_provider == "openrouter":
        return {
            "api_key": settings.openrouter_api_key,
            "model": settings.openrouter_model,
            "base_url": settings.openrouter_base_url,
            "timeout_seconds": settings.ai_timeout_seconds,
            "max_retries": settings.ai_max_retries,
            "app_url": f"http://localhost:{settings.frontend_port}",
        }
    return {}


def get_ai(request: Request) -> LLMProvider:
    state = request.app.state
    if getattr(state, "ai_provider", None) is None:
        state.ai_provider = create_provider(state.settings.ai_provider, **provider_options(state.settings))
    return state.ai_provider
