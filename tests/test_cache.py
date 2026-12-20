"""Fase 3: cache em SQLite evita chamadas repetidas à API."""

from __future__ import annotations

from epub_translate.cache import TranslationCache


def _cache(tmp_path, **kwargs):
    defaults = dict(
        from_lang="en",
        to_lang="pt-BR",
        provider="ollama",
        model="qwen3.5:4b",
    )
    defaults.update(kwargs)
    return TranslationCache(tmp_path / "cache.db", **defaults)


def test_get_put_roundtrip(tmp_path):
    with _cache(tmp_path) as c:
        assert c.get("hello") is None
        c.put("hello", "olá")
        assert c.get("hello") == "olá"


def test_changing_model_invalidates_cache(tmp_path):
    with _cache(tmp_path, model="model-a") as c:
        c.put("hello", "olá")
    with _cache(tmp_path, model="model-b") as c:
        assert c.get("hello") is None


def test_changing_glossary_invalidates_cache(tmp_path):
    with _cache(tmp_path, glossary_version="v1") as c:
        c.put("Alice", "Alice")
    with _cache(tmp_path, glossary_version="v2") as c:
        assert c.get("Alice") is None


def test_cache_avoids_repeated_api_calls(tmp_path):
    calls: list[str] = []

    class FakeProvider:
        def translate(self, text: str) -> str:
            calls.append(text)
            return f"traduzido: {text}"

    fake = FakeProvider()

    def translate(text: str) -> str:
        cached = c.get(text)
        if cached is not None:
            return cached
        translated = fake.translate(text)
        c.put(text, translated)
        return translated

    with _cache(tmp_path) as c:
        assert translate("hello") == "traduzido: hello"
        assert translate("hello") == "traduzido: hello"
        assert translate("world") == "traduzido: world"

    assert calls == ["hello", "world"]


def test_put_many(tmp_path):
    with _cache(tmp_path) as c:
        c.put_many([("a", "1"), ("b", "2")])
        assert c.get("a") == "1"
        assert c.get("b") == "2"


def test_chapter_progress(tmp_path):
    with _cache(tmp_path) as c:
        assert not c.is_chapter_done("ch1")
        c.mark_chapter_done("ch1")
        assert c.is_chapter_done("ch1")
        assert not c.is_chapter_done("ch2")
