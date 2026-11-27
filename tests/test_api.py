def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["database_ok"] is True


def test_api_root_has_useful_links(client):
    r = client.get("/")
    assert r.status_code == 200
    assert r.json()["docs"] == "/docs"
    assert r.json()["health"] == "/api/health"


def test_ai_status_never_leaks_key(client):
    body = client.get("/api/ai/status").json()
    assert body["configured"] is False
    assert "api_key" not in str(body).lower()


def test_ping_without_key_returns_503_with_fix_hint(client):
    r = client.post("/api/ai/ping")
    assert r.status_code == 503
    assert "OPENROUTER_API_KEY" in r.json()["detail"]


def test_ping_with_fake_provider(client_with_ai):
    r = client_with_ai.post("/api/ai/ping")
    assert r.status_code == 200
    assert r.json()["reply"] == "ready"


def test_dashboard_empty_state_has_no_fake_scores(client):
    body = client.get("/api/dashboard/summary").json()
    assert body["total_analyses"] == 0
    assert body["readiness_score"] is None
    assert len(body["modules"]) == 11
    assert all(m["latest_score"] is None for m in body["modules"])


def test_analyses_endpoints(client, settings):
    from database.repository import Repository
    aid = Repository(settings.database_path).save_analysis("github", "octocat", {"repos": 3}, score=55)
    assert client.get("/api/analyses").json()[0]["id"] == aid
    assert client.get(f"/api/analyses/{aid}").json()["payload"] == {"repos": 3}
    assert client.get("/api/dashboard/summary").json()["total_analyses"] == 1
    assert client.delete(f"/api/analyses/{aid}").status_code == 204
    assert client.get(f"/api/analyses/{aid}").status_code == 404


def test_unknown_module_filter_rejected(client):
    assert client.get("/api/analyses", params={"module": "bogus"}).status_code == 422


def test_default_provider_is_openrouter_and_status_reports_model(client):
    body = client.get("/api/ai/status").json()
    assert body["provider"] == "openrouter" and body["model"] == "openai/gpt-4o-mini"
    assert "gemini" not in str(body).lower()


def test_model_check_endpoint_uses_provider(client_with_ai):
    assert client_with_ai.get("/api/ai/model-check").status_code == 501  # FakeProvider has no catalogue


def test_placeholder_key_is_treated_as_unset(tmp_path):
    from backend.config import Settings
    s = Settings(_env_file=None, openrouter_api_key="your_openrouter_key_here", database_path=tmp_path / "x.db")
    assert s.openrouter_api_key is None
    assert Settings(_env_file=None, openrouter_api_key='  "sk-or-abc"  ').openrouter_api_key == "sk-or-abc"


def test_render_host_is_normalized_for_api_client():
    from frontend.api_client import _normalize_api_base_url

    assert _normalize_api_base_url("api.onrender.com") == "https://api.onrender.com"
    assert _normalize_api_base_url("https://api.example.com/") == "https://api.example.com"


def test_render_host_is_normalized_for_cors():
    from backend.config import Settings

    settings = Settings(_env_file=None, cors_allowed_origins="ui.onrender.com")
    assert "https://ui.onrender.com" in settings.allowed_cors_origins
