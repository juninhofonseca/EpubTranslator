"""Fase 3: erros do provedor são tratados (429, 5xx, JSON inválido)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from openai import OpenAIError

from epub_translate.providers import (
    OpenAICompatibleProvider,
    ProviderAPIError,
    ProviderError,
    ProviderResponseError,
)


def ok_response(content: str):
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])


class FakeCompletions:
    def __init__(self, create):
        self.create = create


class FakeChat:
    def __init__(self, completions):
        self.completions = completions


class FakeModels:
    def __init__(self, ids):
        self._ids = ids

    def list(self):
        return SimpleNamespace(data=[SimpleNamespace(id=i) for i in self._ids])


class FakeClient:
    def __init__(self, *, model_ids=None, create=None):
        self.models = FakeModels(model_ids or [])
        self.chat = FakeChat(FakeCompletions(create or (lambda **kw: ok_response("{}"))))


def make_provider(client):
    return OpenAICompatibleProvider(base_url="http://x/v1", model="m", client=client)


def test_translate_batch_returns_mapping():
    client = FakeClient(
        create=lambda **kw: ok_response('{"translations": [{"id": "0", "text": "olá"}]}')
    )
    provider = make_provider(client)
    result = provider.translate_batch([{"id": "0", "text": "hello"}], "system")
    assert result == {"0": "olá"}


def test_invalid_json_raises_response_error():
    client = FakeClient(create=lambda **kw: ok_response("isto não é json"))
    provider = make_provider(client)
    with pytest.raises(ProviderResponseError):
        provider.translate_batch([{"id": "0", "text": "hello"}], "system")


def test_wrong_count_raises_response_error():
    client = FakeClient(
        create=lambda **kw: ok_response('{"translations": [{"id": "0", "text": "a"}]}')
    )
    provider = make_provider(client)
    with pytest.raises(ProviderResponseError):
        provider.translate_batch([{"id": "0", "text": "a"}, {"id": "1", "text": "b"}], "system")


def test_missing_id_raises_response_error():
    client = FakeClient(
        create=lambda **kw: ok_response('{"translations": [{"id": "9", "text": "a"}]}')
    )
    provider = make_provider(client)
    with pytest.raises(ProviderResponseError):
        provider.translate_batch([{"id": "0", "text": "a"}], "system")


def _status_error(status_code):
    def create(**kw):
        err = OpenAIError(f"erro {status_code}")
        err.status_code = status_code
        raise err

    return create


@pytest.mark.parametrize("status", [429, 500, 503])
def test_retryable_status_raises_api_error(status):
    client = FakeClient(create=_status_error(status))
    provider = make_provider(client)
    with pytest.raises(ProviderAPIError) as excinfo:
        provider.translate_batch([{"id": "0", "text": "a"}], "system")
    assert excinfo.value.retryable is True
    assert excinfo.value.status_code == status


def test_4xx_non_rate_limit_is_not_retryable():
    client = FakeClient(create=_status_error(400))
    provider = make_provider(client)
    with pytest.raises(ProviderAPIError) as excinfo:
        provider.translate_batch([{"id": "0", "text": "a"}], "system")
    assert excinfo.value.retryable is False


def test_list_models():
    client = FakeClient(model_ids=["m1", "m2"])
    provider = make_provider(client)
    assert provider.list_models() == ["m1", "m2"]


def test_validate_model_raises_when_missing():
    client = FakeClient(model_ids=["m1", "m2"])
    provider = make_provider(client)
    with pytest.raises(ProviderError):
        provider.validate_model()


def test_ollama_host_normalization():
    from epub_translate.providers.ollama import OllamaProvider, _normalize_host

    assert _normalize_host("0.0.0.0:11434") == "http://127.0.0.1:11434"
    assert _normalize_host("localhost:11434") == "http://localhost:11434"
    assert _normalize_host("http://localhost:11434") == "http://localhost:11434"

    provider = OllamaProvider(host="0.0.0.0:11434", model="m")
    assert provider.base_url == "http://127.0.0.1:11434/v1"
