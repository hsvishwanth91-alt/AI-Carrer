"""Endpoint + database tests for the Stage 3 modules. External services are mocked."""
import pytest
from fastapi.testclient import TestClient

from backend.main import create_app
from database.repository import Repository
from tests.helpers import FakeGitHubSession, FakeResp, TIMEOUT
from modules.github_analyzer.client import GitHubClient
from tests.test_linkedin import FULL
from tests.test_scam import GENUINE, SCAM


@pytest.fixture
def make_client(settings):
    def _make(gh_overrides=None):
        app = create_app(settings)
        app.state.github_client_factory = lambda: GitHubClient(session=FakeGitHubSession(gh_overrides))
        return TestClient(app)
    return _make


@pytest.fixture
def api(make_client):
    with make_client() as c:
        yield c


# ---------------- scam ----------------
def test_scam_endpoint_and_persistence(api, settings):
    r = api.post("/api/scam/analyze", json={"job_description": SCAM, "company_name": "Acme", "recruiter_contact": "x@gmail.com"})
    assert r.status_code == 200
    body = r.json()
    assert body["risk_category"] == "High" and body["analysis_id"] and body["verified_facts"] == []
    saved = Repository(settings.database_path).get_analysis(body["analysis_id"])
    assert saved["module"] == "scam" and saved["score"] == body["risk_score"]
    assert saved["payload"]["input"]["company_name"] == "Acme"
    assert saved["payload"]["report"]["signals"]
    assert api.get("/api/analyses", params={"module": "scam"}).json()[0]["id"] == body["analysis_id"]


@pytest.mark.parametrize("payload", [{}, {"job_description": "short"}, {"job_description": GENUINE, "application_url": "ftp://x.com"},
                                     {"job_description": "x" * 20001}])
def test_scam_validation_422(api, payload):
    assert api.post("/api/scam/analyze", json=payload).status_code == 422


def test_scam_without_ai_key_still_works(api):
    r = api.post("/api/scam/analyze", json={"job_description": GENUINE}).json()
    assert r["ai_summary"] is None and "no AI key" in r["ai_summary_status"]


# ---------------- github ----------------
def test_github_endpoint_and_persistence(api, settings):
    r = api.post("/api/github/analyze", json={"username": "octo"})
    assert r.status_code == 200
    b = r.json()
    assert b["username"] == "octo" and b["data_access"]["authenticated"] is False
    saved = Repository(settings.database_path).get_analysis(b["analysis_id"])
    assert saved["module"] == "github" and saved["score"] is not None
    assert "token" not in str(saved["payload"]).lower().replace("not a token", "")


@pytest.mark.parametrize("name", ["-bad", "bad name", "https://gitlab.com/x"])
def test_github_invalid_input_422(api, name):
    assert api.post("/api/github/analyze", json={"username": name}).status_code == 422


def test_github_error_mapping(make_client):
    cases = [(FakeResp(404, {}), 404), (FakeResp(403, {}, {"X-RateLimit-Remaining": "0"}), 429),
             (FakeResp(503, {}), 502), (TIMEOUT, 502)]
    for override, code in cases:
        with make_client({"/users/octo": override}) as c:
            r = c.post("/api/github/analyze", json={"username": "octo"})
            assert r.status_code == code, (override, r.text)
            assert r.json()["detail"]


def test_failed_github_analysis_is_not_saved(make_client, settings):
    with make_client({"/users/octo": FakeResp(404, {})}) as c:
        c.post("/api/github/analyze", json={"username": "octo"})
    assert Repository(settings.database_path).list_analyses(module="github") == []


def test_github_token_never_in_status_or_responses(settings):
    from backend.config import Settings
    s = Settings(_env_file=None, database_path=settings.database_path, upload_dir=settings.upload_dir,
                 log_dir=settings.log_dir, github_token="ghp_SECRET123")
    app = create_app(s)
    app.state.github_client_factory = lambda: GitHubClient(token="ghp_SECRET123", session=FakeGitHubSession())
    with TestClient(app) as c:
        assert "ghp_SECRET123" not in c.get("/api/ai/status").text
        assert c.get("/api/ai/status").json()["github_token_configured"] is True
        assert "ghp_SECRET123" not in c.post("/api/github/analyze", json={"username": "octo"}).text


# ---------------- linkedin ----------------
def test_linkedin_endpoint_and_persistence(api, settings):
    r = api.post("/api/linkedin/analyze", json={**FULL, "target_role": "Backend Intern"})
    assert r.status_code == 200
    b = r.json()
    assert b["quality_score"] >= 80 and b["analysis_id"]
    saved = Repository(settings.database_path).get_analysis(b["analysis_id"])
    assert saved["module"] == "linkedin" and saved["payload"]["source"] == "text"


def test_linkedin_empty_and_bad_url_rejected(api):
    assert api.post("/api/linkedin/analyze", json={}).status_code == 422
    assert api.post("/api/linkedin/analyze", json={"headline": "x", "linkedin_url": "https://evil.com/a"}).status_code == 422


def test_linkedin_pdf_upload(api):
    from tests.helpers import make_text_pdf

    pdf = make_text_pdf(
        "Jane Doe\nStudent | Python\nAbout\nI build APIs with FastAPI and SQL every single day.\nSkills\nPython, SQL, Git"
    )
    r = api.post("/api/linkedin/analyze-pdf", files={"file": ("p.pdf", pdf, "application/pdf")}, data={"target_role": "Intern"})
    assert r.status_code == 200 and r.json()["quality_score"] > 0
    assert Repository(api.app.state.settings.database_path).list_analyses(module="linkedin")


def test_linkedin_pdf_rejects_non_pdf_and_oversize(api, settings):
    r = api.post("/api/linkedin/analyze-pdf", files={"file": ("x.pdf", b"not a pdf at all", "application/pdf")})
    assert r.status_code == 422 and "not a PDF" in r.json()["detail"]
    big = b"%PDF-" + b"0" * (settings.max_upload_mb * 1024 * 1024)
    assert api.post("/api/linkedin/analyze-pdf", files={"file": ("x.pdf", big, "application/pdf")}).status_code == 413


# ---------------- dashboard / registry / db ----------------
def test_dashboard_reflects_stage3_modules(api):
    api.post("/api/scam/analyze", json={"job_description": SCAM})
    api.post("/api/linkedin/analyze", json=FULL)
    api.post("/api/github/analyze", json={"username": "octo"})
    mods = {m["key"]: m for m in api.get("/api/dashboard/summary").json()["modules"]}
    for k in ("scam", "github", "linkedin"):
        assert mods[k]["implemented"] is True and mods[k]["analyses_count"] == 1 and mods[k]["latest_score"] is not None
    for k in ("resume", "interview", "roadmap"):
        # Implemented since Stage 4, but with no data yet nothing is faked: zero records and no score.
        assert mods[k]["implemented"] is True and mods[k]["analyses_count"] == 0 and mods[k]["latest_score"] is None


def test_stage1_endpoints_still_work(api):
    assert api.get("/api/health").json()["database_ok"] is True
    assert api.post("/api/ai/ping").status_code == 503


def test_delete_stage3_analysis(api):
    aid = api.post("/api/scam/analyze", json={"job_description": SCAM}).json()["analysis_id"]
    assert api.delete(f"/api/analyses/{aid}").status_code == 204
    assert api.get(f"/api/analyses/{aid}").status_code == 404
