"""Stage 5 security, privacy and deployment-safety regressions."""
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.main import create_app
from database.repository import Repository
from tests.test_scam import GENUINE


def test_api_adds_basic_browser_security_headers(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"


def test_upload_rejects_non_pdf_content_type(noai_api):
    response = noai_api.post(
        "/api/resume/analyze-pdf",
        files={"file": ("resume.txt", b"%PDF-not actually a PDF", "text/plain")},
    )
    assert response.status_code == 415


def test_expensive_endpoint_rate_limit_is_per_route_and_returns_retry_header(tmp_path):
    settings = Settings(
        _env_file=None,
        database_path=tmp_path / "rate.db",
        upload_dir=tmp_path / "uploads",
        log_dir=tmp_path / "logs",
        rate_limit_requests=1,
        rate_limit_window_seconds=60,
    )
    with TestClient(create_app(settings)) as api:
        payload = {"job_description": GENUINE, "use_ai_summary": False}
        assert api.post("/api/scam/analyze", json=payload).status_code == 200
        blocked = api.post("/api/scam/analyze", json=payload)
        assert blocked.status_code == 429
        assert blocked.headers["retry-after"]
        # The limiter bucket includes the endpoint path, not unrelated reads.
        assert api.get("/api/health").status_code == 200


def test_delete_all_data_requires_confirmation_and_removes_records(client, settings):
    repo = Repository(settings.database_path)
    repo.save_analysis("scam", "Synthetic record", {"safe": True}, score=1)
    assert client.request("DELETE", "/api/privacy/data", json={"confirm": False}).status_code == 422
    deleted = client.request("DELETE", "/api/privacy/data", json={"confirm": True})
    assert deleted.status_code == 200
    assert deleted.json()["deleted"]["analyses"] == 1
    assert repo.list_analyses() == []


def test_wildcard_cors_configuration_is_rejected(settings):
    for origin in ("*", "https://*", "https://*.example.com"):
        unsafe = Settings(
            _env_file=None,
            database_path=settings.database_path,
            upload_dir=settings.upload_dir,
            log_dir=settings.log_dir,
            cors_allowed_origins=origin,
        )
        try:
            create_app(unsafe)
        except ValueError as exc:
            assert "must name trusted origins" in str(exc)
        else:  # pragma: no cover - assertion reads more clearly than pytest.raises here
            raise AssertionError(f"Wildcard CORS origin {origin!r} must not be accepted")
