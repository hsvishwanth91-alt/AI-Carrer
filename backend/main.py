import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from ai_engine.errors import AIConfigurationError, AIError
from backend.config import Settings, get_settings
from backend.logging_config import setup_logging
from backend.routers import (analyses, analytics, dashboard, gap, github, internship, interview, linkedin, privacy, readiness, resume,
                             roadmap, scam, skills, system, twin)
from backend.security import InMemoryRateLimiter
from database.db import init_db

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    setup_logging(settings.log_level, settings.log_dir)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        init_db(settings.database_path)
        settings.upload_dir.mkdir(parents=True, exist_ok=True)
        logger.info("Started %s v%s (provider=%s)", settings.app_name, settings.app_version, settings.ai_provider)
        yield

    app = FastAPI(title=settings.app_name, version=settings.app_version, lifespan=lifespan)
    app.state.settings = settings
    app.state.ai_provider = None  # built lazily; tests may inject a fake
    app.state.rate_limiter = InMemoryRateLimiter(settings.rate_limit_requests, settings.rate_limit_window_seconds)

    @app.get("/", include_in_schema=False)
    async def root():
        return {"service": settings.app_name, "docs": "/docs", "health": "/api/health"}

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Accept", "Content-Type"],
        max_age=600,
    )

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        return response

    @app.exception_handler(AIError)
    async def ai_error_handler(_: Request, exc: AIError):
        status = 503 if isinstance(exc, AIConfigurationError) else 502
        # Configuration messages are intentionally actionable. Provider/network
        # details are kept out of API responses and logs to avoid leaking data.
        detail = str(exc) if isinstance(exc, AIConfigurationError) else "The AI service is temporarily unavailable. Please try again later."
        logger.warning("AI request failed (%s)", type(exc).__name__)
        return JSONResponse(status_code=status, content={"detail": detail})

    for r in (system.router, dashboard.router, analyses.router, scam.router, github.router, linkedin.router, resume.router,
              internship.router, skills.router, gap.router, interview.router, readiness.router, roadmap.router, analytics.router,
              privacy.router, twin.router):
        app.include_router(r)
    return app


app = create_app()
