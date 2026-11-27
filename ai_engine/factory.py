from typing import Callable

from ai_engine.base import LLMProvider
from ai_engine.errors import AIConfigurationError
from ai_engine.openrouter_provider import OpenRouterProvider

_REGISTRY: dict[str, Callable[..., LLMProvider]] = {"openrouter": OpenRouterProvider}


def register_provider(name: str, factory: Callable[..., LLMProvider]) -> None:
    """Add a provider (e.g. an OllamaProvider) without touching any module code."""
    _REGISTRY[name.lower()] = factory


def create_provider(name: str, **options) -> LLMProvider:
    try:
        factory = _REGISTRY[name.lower()]
    except KeyError:
        raise AIConfigurationError(f"Unknown AI_PROVIDER '{name}'. Available: {sorted(_REGISTRY)}. Set AI_PROVIDER=openrouter in .env.") from None
    return factory(**options)
