import pytest
from fastapi.testclient import TestClient

from ai_engine.base import AIResponse, LLMProvider
from backend.config import Settings
from backend.main import create_app


class FakeProvider(LLMProvider):
    name = "fake"
    model = "fake-1"
    is_configured = True

    def generate(self, prompt, *, system=None, temperature=0.2, json_mode=False):
        return AIResponse("ready", self.name, self.model, 5)


@pytest.fixture
def settings(tmp_path):
    return Settings(_env_file=None, database_path=tmp_path / "t.db", upload_dir=tmp_path / "up",
                    log_dir=tmp_path / "logs", openrouter_api_key=None, github_token=None)


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as c:
        yield c


@pytest.fixture
def client_with_ai(settings):
    app = create_app(settings)
    app.state.ai_provider = FakeProvider()
    with TestClient(app) as c:
        yield c


@pytest.fixture
def ai():
    from tests.ai_fakes import ScriptedAI
    return ScriptedAI()


@pytest.fixture
def ai_api(settings, ai):
    """Client with a scripted AI provider injected (no network)."""
    app = create_app(settings)
    app.state.ai_provider = ai
    with TestClient(app) as c:
        yield c


@pytest.fixture
def noai_api(client):
    return client
