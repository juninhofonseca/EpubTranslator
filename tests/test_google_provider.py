"""Fase 8: provedor Google Translate (gratuito) com preservação de marcação."""

from __future__ import annotations

import json
import urllib.error
import urllib.parse

import pytest

from epub_translate.providers.base import ProviderAPIError
from epub_translate.providers.google import GoogleProvider, to_google_code


def make_http_get(transform):
    """Retorna um ``http_get`` falso que traduz cada linha via ``transform``."""

    def http_get(url: str, timeout: float) -> bytes:
        query = urllib.parse.parse_qs(url.split("?", 1)[1])
        joined = query["q"][0]
        lines = joined.split("\n")
        data = [[[transform(line), line, None, None] for line in lines], None, "en"]
        return json.dumps(data).encode("utf-8")

    return http_get


def test_language_code_mapping():
    assert to_google_code("pt-BR") == "pt"
    assert to_google_code("pt-br") == "pt"
    assert to_google_code("pt") == "pt"
    assert to_google_code("en") == "en"
    assert to_google_code("es-ES") == "es"


def test_markers_are_preserved():
    provider = GoogleProvider(source="en", target="pt", http_get=make_http_get(str.upper))
    result = provider.translate_batch([{"id": "0", "text": "I [[0]]love[[/0]] it"}], "system")
    assert result["0"] == "I [[0]]LOVE[[/0]] IT"


def test_multiple_segments_mapping():
    provider = GoogleProvider(source="en", target="pt", http_get=make_http_get(str.upper))
    segs = [{"id": "0", "text": "one"}, {"id": "1", "text": "two words"}]
    result = provider.translate_batch(segs, "system")
    assert result == {"0": "ONE", "1": "TWO WORDS"}


def test_whitespace_only_tokens_kept():
    provider = GoogleProvider(source="en", target="pt", http_get=make_http_get(str.upper))
    result = provider.translate_batch([{"id": "0", "text": "  hello  "}], "system")
    assert result["0"] == "  HELLO  "


def test_http_429_wrapped_as_retryable():
    def http_get(url, timeout):
        raise urllib.error.HTTPError(url, 429, "Too Many Requests", {}, None)

    provider = GoogleProvider(source="en", target="pt", http_get=http_get)
    with pytest.raises(ProviderAPIError) as excinfo:
        provider.translate_batch([{"id": "0", "text": "hello"}], "system")
    assert excinfo.value.retryable is True
    assert excinfo.value.status_code == 429


def test_http_5xx_wrapped_as_retryable():
    def http_get(url, timeout):
        raise urllib.error.HTTPError(url, 503, "Service Unavailable", {}, None)

    provider = GoogleProvider(source="en", target="pt", http_get=http_get)
    with pytest.raises(ProviderAPIError) as excinfo:
        provider.translate_batch([{"id": "0", "text": "hello"}], "system")
    assert excinfo.value.retryable is True


def test_chunking_respects_limit():
    texts = ["a" * 3000, "b" * 3000, "c" * 100]
    chunks = GoogleProvider._chunk(texts, max_chars=3500)
    assert len(chunks) == 2
    assert sum(len(t) for t in chunks[0]) <= 3500


def test_list_models():
    provider = GoogleProvider(source="en", target="pt")
    assert provider.list_models() == ["google"]


def test_throttle_waits_between_requests():
    sleeps: list[float] = []
    provider = GoogleProvider(source="en", target="pt", request_delay=1.0, sleep_fn=sleeps.append)
    provider._throttle()  # primeira requisição: não espera
    assert sleeps == []
    provider._throttle()  # segunda requisição imediata: espera ~1s
    assert len(sleeps) == 1
    assert sleeps[0] > 0.9


def test_no_throttle_by_default():
    provider = GoogleProvider(source="en", target="pt")
    assert provider.request_delay == 0.0
