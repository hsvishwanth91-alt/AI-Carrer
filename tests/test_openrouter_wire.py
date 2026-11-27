"""Real-socket test of the OpenRouter integration against a local stand-in for OpenRouter.

It proves the wire format (URL, auth header, body), `.env` loading, the dashboard-facing status, the model catalogue check and
that the key never appears in any API response. It cannot prove OpenRouter itself accepts a given key or model."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.main import create_app

KEY = "sk-or-v1-test-key-1234567890"
SEEN: list[dict] = []


class FakeOpenRouter(BaseHTTPRequestHandler):
    def log_message(self, *a):  # silence
        pass

    def _send(self, code, body):
        raw = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path == "/api/v1/models":
            self._send(200, {"data": [{"id": "test/model-a", "context_length": 8000, "pricing": {"prompt": "0", "completion": "0"}}]})
        else:
            self._send(404, {})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        SEEN.append({"path": self.path, "auth": self.headers.get("Authorization"), "referer": self.headers.get("HTTP-Referer"), "body": body})
        if self.headers.get("Authorization") != f"Bearer {KEY}":
            return self._send(401, {"error": {"message": "bad key"}})
        if body["model"] != "test/model-a":
            return self._send(404, {"error": {"message": "no such model"}})
        prompt = body["messages"][-1]["content"]
        text = "ready"
        if "TASK: generate_questions" in prompt:
            n = int(prompt.split("Number of questions:")[1].split("\n")[0])
            topics = json.loads(prompt.split("Topics:")[1].split("\n")[0].strip().replace("'", '"'))
            text = json.dumps({"questions": [{"topic": topics[i % len(topics)], "question": f"Explain {topics[i % len(topics)]} to a teammate (q{i})?"} for i in range(n)]})
        self._send(200, {"model": body["model"], "choices": [{"message": {"role": "assistant", "content": text}}]})


@pytest.fixture(scope="module")
def server():
    srv = HTTPServer(("127.0.0.1", 0), FakeOpenRouter)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}/api/v1"
    srv.shutdown()


def make_client(tmp_path, base, key=KEY, model="test/model-a", env_file=None):
    kw = dict(database_path=tmp_path / "w.db", upload_dir=tmp_path / "u", log_dir=tmp_path / "l")
    if env_file is None:
        s = Settings(_env_file=None, openrouter_api_key=key, openrouter_base_url=base, openrouter_model=model, ai_max_retries=0, **kw)
    else:
        s = Settings(_env_file=env_file, **kw)
    return TestClient(create_app(s))


def test_env_file_is_loaded_with_openrouter_settings(tmp_path, server):
    env = tmp_path / ".env"
    env.write_text(f'AI_PROVIDER=openrouter\nOPENROUTER_API_KEY="{KEY}"\nOPENROUTER_BASE_URL={server}\nOPENROUTER_MODEL=test/model-a\nGEMINI_API_KEY=ignored\n')
    s = Settings(_env_file=env)
    assert (s.ai_provider, s.openrouter_api_key, s.openrouter_base_url, s.openrouter_model) == ("openrouter", KEY, server, "test/model-a")
    with make_client(tmp_path, server, env_file=env) as c:
        st = c.get("/api/ai/status").json()
        assert st == {"provider": "openrouter", "model": "test/model-a", "configured": True, "github_token_configured": False}
        assert c.post("/api/ai/ping").json()["reply"] == "ready"


def test_real_request_shape_over_http(tmp_path, server):
    SEEN.clear()
    with make_client(tmp_path, server) as c:
        r = c.post("/api/ai/ping")
    assert r.status_code == 200 and r.json()["provider"] == "openrouter" and r.json()["model"] == "test/model-a"
    call = SEEN[-1]
    assert call["path"] == "/api/v1/chat/completions" and call["auth"] == f"Bearer {KEY}"
    assert call["body"]["messages"][-1]["role"] == "user" and call["referer"].startswith("http://localhost:")


def test_model_catalogue_check_over_http(tmp_path, server):
    with make_client(tmp_path, server) as c:
        ok = c.get("/api/ai/model-check").json()
    assert ok["available"] is True and ok["free"] is True
    with make_client(tmp_path, server, model="test/typo") as c:
        assert c.get("/api/ai/model-check").json()["available"] is False


def test_wrong_key_and_wrong_model_give_actionable_errors_without_leaking(tmp_path, server):
    with make_client(tmp_path, server, key="sk-or-WRONG-key-999") as c:
        r = c.post("/api/ai/ping")
        assert r.status_code == 503 and "rejected the API key" in r.json()["detail"] and "WRONG" not in r.text
    with make_client(tmp_path, server, model="test/typo") as c:
        r = c.post("/api/ai/ping")
        assert r.status_code == 503 and "OPENROUTER_MODEL" in r.json()["detail"]


def test_key_never_appears_in_any_api_response_or_log(tmp_path, server, caplog):
    with caplog.at_level("DEBUG"), make_client(tmp_path, server) as c:
        bodies = [c.get("/api/ai/status").text, c.post("/api/ai/ping").text, c.get("/api/dashboard/summary").text, c.get("/api/health").text,
                  c.get("/openapi.json").text]
    assert all(KEY not in b for b in bodies)
    assert KEY not in caplog.text


def test_ai_feature_uses_openrouter_end_to_end(tmp_path, server):
    """An interview session with AI-generated questions goes through the real provider over HTTP, not a test double."""
    SEEN.clear()
    with make_client(tmp_path, server) as c:
        r = c.post("/api/interview/sessions", json={"role": "AI Engineer", "difficulty": "beginner", "experience_level": "student / no experience",
                                                     "topics": ["python"], "mode": "practice", "question_count": 1})
    assert r.status_code == 201, r.text
    assert any("generate_questions" in x["body"]["messages"][-1]["content"] for x in SEEN)
    assert "Explain python" in json.dumps(r.json())
