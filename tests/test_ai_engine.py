import pytest
import requests

from ai_engine import (AIConfigurationError, AIRequestError, AIResponseFormatError, create_provider,
                       extract_json, register_provider)
from ai_engine.openrouter_provider import OpenRouterProvider, validate_base_url


class FakeHTTP:
    """Stands in for `requests`: returns scripted responses and records every call."""

    def __init__(self, *responses):
        self.responses, self.calls = list(responses), []

    def post(self, url, headers=None, json=None, timeout=None):
        self.calls.append({"url": url, "headers": headers, "json": json, "timeout": timeout})
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    def get(self, url, timeout=None):
        self.calls.append({"url": url, "timeout": timeout})
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


class Resp:
    def __init__(self, status=200, data=None):
        self.status_code, self._data = status, data

    def json(self):
        if isinstance(self._data, Exception):
            raise self._data
        return self._data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError("bad")


def ok(text="ready", model="openai/gpt-4o-mini"):
    return Resp(200, {"model": model, "choices": [{"message": {"content": text}}]})


def provider(http, **kw):
    return OpenRouterProvider(api_key="sk-or-secret-123", session=http, max_retries=kw.pop("max_retries", 1), **kw)


def test_missing_key_gives_helpful_error():
    p = create_provider("openrouter", api_key=None)
    assert p.is_configured is False
    with pytest.raises(AIConfigurationError, match="OPENROUTER_API_KEY"):
        p.generate("hi")


def test_unknown_provider_mentions_openrouter():
    with pytest.raises(AIConfigurationError, match="Unknown AI_PROVIDER") as e:
        create_provider("gemini")
    assert "openrouter" in str(e.value)


def test_register_custom_provider():
    register_provider("custom", lambda **kw: OpenRouterProvider(api_key="k"))
    assert create_provider("custom").is_configured


def test_request_shape_and_auth_header():
    http = FakeHTTP(ok("hello"))
    r = provider(http).generate("Say hi", system="Be brief", temperature=0.1, json_mode=True)
    call = http.calls[0]
    assert r.text == "hello" and r.provider == "openrouter"
    assert call["url"] == "https://openrouter.ai/api/v1/chat/completions"
    assert call["headers"]["Authorization"] == "Bearer sk-or-secret-123"
    assert call["json"]["model"] == "openai/gpt-4o-mini"
    assert call["json"]["messages"] == [{"role": "system", "content": "Be brief"}, {"role": "user", "content": "Say hi"}]
    assert call["json"]["response_format"] == {"type": "json_object"}


@pytest.mark.parametrize("status,needle", [(401, "rejected the API key"), (402, "insufficient credits"), (404, "OPENROUTER_MODEL")])
def test_actionable_config_errors_never_leak_key(status, needle):
    with pytest.raises(AIConfigurationError, match=needle) as e:
        provider(FakeHTTP(Resp(status, {}))).generate("x")
    assert "sk-or-secret" not in str(e.value)


def test_retries_transient_errors_then_succeeds(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda s: None)
    http = FakeHTTP(Resp(429, {}), requests.Timeout("slow"), ok("finally"))
    assert provider(http, max_retries=2).generate("x").text == "finally"
    assert len(http.calls) == 3


def test_gives_up_with_generic_message(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda s: None)
    with pytest.raises(AIRequestError, match="did not complete") as e:
        provider(FakeHTTP(Resp(503, {}), Resp(503, {}))).generate("x")
    assert "sk-or-secret" not in str(e.value)


def test_upstream_error_object_in_200_is_retried_then_fails(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda s: None)
    bad = Resp(200, {"error": {"message": "provider down"}})
    with pytest.raises(AIRequestError):
        provider(FakeHTTP(bad, bad)).generate("x")


def test_empty_and_malformed_replies():
    with pytest.raises(AIRequestError, match="empty"):
        provider(FakeHTTP(ok("   "))).generate("x")
    with pytest.raises(AIRequestError, match="no choices"):
        provider(FakeHTTP(Resp(200, {"choices": []}))).generate("x")
    with pytest.raises(AIRequestError, match="non-JSON"):
        provider(FakeHTTP(Resp(200, ValueError("x")))).generate("x")


def test_content_parts_are_joined():
    r = Resp(200, {"choices": [{"message": {"content": [{"type": "text", "text": "a"}, {"type": "text", "text": "b"}]}}]})
    assert provider(FakeHTTP(r)).generate("x").text == "ab"


@pytest.mark.parametrize("url", ["http://evil.example.com/api/v1", "ftp://x", "not a url", ""])
def test_base_url_must_be_https_or_local(url):
    if url == "":
        assert validate_base_url("https://openrouter.ai/api/v1/") == "https://openrouter.ai/api/v1"
        return
    with pytest.raises(AIConfigurationError):
        validate_base_url(url)


def test_local_http_proxy_allowed():
    assert validate_base_url("http://localhost:4000/v1") == "http://localhost:4000/v1"


def test_check_model_found_and_missing():
    cat = Resp(200, {"data": [{"id": "openai/gpt-4o-mini", "context_length": 128000, "pricing": {"prompt": "0.00000015", "completion": "0.0000006"}},
                              {"id": "meta/free-model:free", "pricing": {"prompt": "0", "completion": "0"}}]})
    found = provider(FakeHTTP(cat)).check_model()
    assert found["available"] is True and found["free"] is False and found["context_length"] == 128000
    missing = OpenRouterProvider(api_key="k", model="openai/gpt-9", session=FakeHTTP(cat)).check_model()
    assert missing["available"] is False
    with pytest.raises(AIRequestError):
        provider(FakeHTTP(requests.ConnectionError("down"))).check_model()


@pytest.mark.parametrize("text", ['{"a": 1}', '```json\n{"a": 1}\n```', 'Sure! Here you go: {"a": 1} Hope it helps'])
def test_extract_json_variants(text):
    assert extract_json(text) == {"a": 1}


def test_extract_json_failure():
    with pytest.raises(AIResponseFormatError):
        extract_json("no json here")
