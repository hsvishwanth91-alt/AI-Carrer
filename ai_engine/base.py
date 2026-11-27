from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class AIResponse:
    text: str
    provider: str
    model: str
    latency_ms: int


class LLMProvider(ABC):
    """Interface every provider (OpenRouter, Ollama, ...) implements. Modules depend only on this."""

    name: str = "base"
    model: str = ""

    @property
    @abstractmethod
    def is_configured(self) -> bool: ...

    @abstractmethod
    def generate(self, prompt: str, *, system: str | None = None,
                 temperature: float = 0.2, json_mode: bool = False) -> AIResponse: ...
