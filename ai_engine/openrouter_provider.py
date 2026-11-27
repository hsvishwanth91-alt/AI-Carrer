"""OpenRouter provider (OpenAI-compatible chat completions API).

Secrets: the API key is only ever placed in the Authorization header of the request. It is never logged,
never returned to API clients and never included in error messages.
"""
from __future__ import annotations

import logging
import time
from urllib.parse import urlparse

import requests

from ai_engine.base import AIResponse, LLMProvider
from ai_engine.errors import AIConfigurationError, AIRequestError

logger = logging.getLogger(__name__)

DEFAULT_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "openai/gpt-4o-mini"
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def validate_base_url(url: str) -> str:
    """Require https (plain http only for a local proxy) so the key is never sent in clear text over a network."""
    cleaned = (url or "").strip().rstrip("/")
    parsed = urlparse(cleaned)
    if not parsed.hostname or parsed.scheme not in {"https", "http"}:
        raise AIConfigurationError("OPENROUTER_BASE_URL is not a valid URL. Expected something like https://openrouter.ai/api/v1")
    if parsed.scheme == "http" and parsed.hostname not in _LOCAL_HOSTS:
        raise AIConfigurationError("OPENROUTER_BASE_URL must use https:// (http is only allowed for localhost).")
    return cleaned


class OpenRouterProvider(LLMProvider):
    name = "openrouter"

    def __init__(self, api_key: str | None, model: str = DEFAULT_MODEL, base_url: str = DEFAULT_BASE_URL,
                 timeout_seconds: int = 30, max_retries: int = 2, app_url: str = "http://localhost:8501",
                 app_title: str = "AI Career Intelligence Platform", session: requests.Session | None = None):
        self.api_key = api_key
        self.model = (model or DEFAULT_MODEL).strip()
        self.base_url = validate_base_url(base_url or DEFAULT_BASE_URL)
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.app_url = app_url
        self.app_title = app_title
        self._http = session or requests

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    def _headers(self) -> dict[str, str]:
        if not self.api_key:
            raise AIConfigurationError(
                "OPENROUTER_API_KEY is not set. Add it to the .env file in the project folder "
                "(OPENROUTER_API_KEY=sk-or-...), then restart the backend. Keys are created at https://openrouter.ai/keys")
        return {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json",
                "HTTP-Referer": self.app_url, "X-Title": self.app_title}

    @staticmethod
    def _extract_text(data: dict) -> str:
        choices = data.get("choices") or []
        if not choices:
            raise AIRequestError("OpenRouter returned no choices.")
        content = (choices[0].get("message") or {}).get("content")
        if isinstance(content, list):  # some models return content parts
            content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
        return (content or "").strip()

    def generate(self, prompt, *, system=None, temperature=0.2, json_mode=False) -> AIResponse:
        headers = self._headers()
        messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
        body: dict = {"model": self.model, "messages": messages, "temperature": temperature}
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        attempts = self.max_retries + 1
        last_exc: Exception | None = None
        for attempt in range(attempts):
            start = time.perf_counter()
            try:
                resp = self._http.post(f"{self.base_url}/chat/completions", headers=headers, json=body, timeout=self.timeout_seconds)
            except (requests.Timeout, requests.ConnectionError) as exc:
                last_exc = exc
                logger.warning("OpenRouter attempt %d/%d failed (%s)", attempt + 1, attempts, type(exc).__name__)
            else:
                status = resp.status_code
                if status == 401 or status == 403:
                    raise AIConfigurationError("OpenRouter rejected the API key. Check OPENROUTER_API_KEY in .env (no quotes or spaces), then restart the backend.")
                if status == 402:
                    raise AIConfigurationError("OpenRouter reports insufficient credits for this model. Add credits at https://openrouter.ai/credits or choose a free model in OPENROUTER_MODEL.")
                if status == 404 or status == 400:
                    raise AIConfigurationError(f"OpenRouter did not accept the model '{self.model}'. Check OPENROUTER_MODEL against https://openrouter.ai/models and restart the backend.")
                if status == 429 or status >= 500:
                    last_exc = AIRequestError(f"HTTP {status}")
                    logger.warning("OpenRouter attempt %d/%d failed (HTTP %d)", attempt + 1, attempts, status)
                elif status >= 400:
                    raise AIRequestError("The AI provider rejected the request.")
                else:
                    try:
                        data = resp.json()
                    except ValueError as exc:
                        raise AIRequestError("OpenRouter returned a non-JSON reply.") from exc
                    if isinstance(data, dict) and data.get("error"):
                        # Upstream model errors arrive as HTTP 200 with an error object.
                        last_exc = AIRequestError("upstream error")
                        logger.warning("OpenRouter attempt %d/%d failed (upstream error)", attempt + 1, attempts)
                    else:
                        text = self._extract_text(data)
                        if not text:
                            raise AIRequestError("The AI model returned an empty reply.")
                        return AIResponse(text, self.name, str(data.get("model") or self.model), int((time.perf_counter() - start) * 1000))
            if attempt < attempts - 1:
                time.sleep(min(2 ** attempt, 8))
        raise AIRequestError("The AI provider did not complete the request. Please try again later.") from last_exc

    def check_model(self) -> dict:
        """Ask OpenRouter's public model catalogue whether the configured model id exists. No key is sent."""
        try:
            resp = self._http.get(f"{self.base_url}/models", timeout=self.timeout_seconds)
            resp.raise_for_status()
            models = resp.json().get("data", [])
        except (requests.RequestException, ValueError, AttributeError) as exc:
            raise AIRequestError("Could not read the OpenRouter model catalogue.") from exc
        ids = {m.get("id") for m in models if isinstance(m, dict)}
        found = next((m for m in models if isinstance(m, dict) and m.get("id") == self.model), None)
        pricing = (found or {}).get("pricing") or {}
        free = bool(found) and str(pricing.get("prompt", "1")) in {"0", "0.0"} and str(pricing.get("completion", "1")) in {"0", "0.0"}
        similar = sorted(i for i in ids if i and self.model.split("/")[-1].split(":")[0][:8] in i)[:5] if not found else []
        return {"model": self.model, "available": bool(found), "free": free, "catalogue_size": len(ids), "similar": similar,
                "context_length": (found or {}).get("context_length")}
