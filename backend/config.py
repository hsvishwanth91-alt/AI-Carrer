"""Central configuration. All secrets come from environment variables / .env."""
from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent
_PLACEHOLDERS = {"changeme", "change_me", "xxx", "none", "null", "sk-or-xxxx", "sk-or-..."}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "AI Career Intelligence & Trust Platform"
    app_version: str = "0.2.0"
    app_env: str = "development"
    log_level: str = "INFO"
    log_dir: Path = BASE_DIR / "logs"

    backend_host: str = "127.0.0.1"
    backend_port: int = 8000
    frontend_port: int = 8501

    database_path: Path = BASE_DIR / "database" / "career_platform.db"
    upload_dir: Path = BASE_DIR / "uploads"
    max_upload_mb: int = 10

    # Comma-separated extra browser origins. Local Streamlit origins are always
    # included. Do not use a wildcard for a service that handles personal data.
    cors_allowed_origins: str = ""
    rate_limit_enabled: bool = True
    rate_limit_requests: int = Field(30, ge=1, le=1_000)
    rate_limit_window_seconds: int = Field(60, ge=1, le=3_600)

    ai_provider: str = "openrouter"
    openrouter_api_key: str | None = None
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_model: str = "openai/gpt-4o-mini"
    ai_timeout_seconds: int = 30
    ai_max_retries: int = 2

    github_token: str | None = None

    @field_validator("ai_provider")
    @classmethod
    def normalize_provider(cls, value: str) -> str:
        return value.strip().lower()

    @field_validator("openrouter_api_key", "github_token", mode="before")
    @classmethod
    def clean_secret(cls, value):
        """Trim whitespace/quotes; treat blank values and template placeholders as 'not set'."""
        if value is None:
            return None
        cleaned = str(value).strip().strip("\"'").strip()
        if not cleaned or cleaned.lower() in _PLACEHOLDERS or cleaned.lower().startswith(("your_", "your-", "paste")):
            return None
        return cleaned

    @field_validator("openrouter_base_url", "openrouter_model", mode="before")
    @classmethod
    def clean_text(cls, value):
        return str(value).strip().strip("\"'").strip() if value is not None else value

    @property
    def allowed_cors_origins(self) -> list[str]:
        """Local UI origins plus explicitly configured production UI origins."""
        local = [f"http://localhost:{self.frontend_port}", f"http://127.0.0.1:{self.frontend_port}"]
        extra = []
        for value in self.cors_allowed_origins.split(","):
            origin = value.strip().rstrip("/")
            if not origin:
                continue
            if "*" in origin:
                raise ValueError("CORS_ALLOWED_ORIGINS must name trusted origins; '*' is not allowed.")
            if "://" not in origin:
                origin = f"https://{origin}"
            extra.append(origin)
        return list(dict.fromkeys([*local, *extra]))


@lru_cache
def get_settings() -> Settings:
    return Settings()
