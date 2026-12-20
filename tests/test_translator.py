"""Fase 4: lotes, concorrência, retomada e fallback do tradutor."""

from __future__ import annotations

from epub_translate.cache import TranslationCache
from epub_translate.html_segments import Segment
from epub_translate.providers.base import ProviderAPIError, ProviderResponseError
from epub_translate.translator import Translator, build_system_prompt


class FakeProvider:
    name = "fake"

    def __init__(self, model: str = "fake"):
        self.model = model
        self.calls: list[list[dict]] = []
        self.handler = None  # callable(segments, system_prompt) -> dict | raise

    def estimate_tokens(self, text: str) -> int:
        return max(1, len(text) // 4)

    def list_models(self) -> list[str]:
        return ["fake"]

    def translate_batch(self, segments, system_prompt):
        self.calls.append(segments)
        if self.handler is not None:
            return self.handler(segments, system_prompt)
        return {s["id"]: f"TR:{s['text']}" for s in segments}


def make_segment(text: str, idx: int = 0) -> Segment:
    return Segment(id=str(idx), source=text)


def make_cache(tmp_path, **kwargs):
    defaults = dict(from_lang="en", to_lang="pt-BR", provider="fake", model="fake")
    defaults.update(kwargs)
    return TranslationCache(tmp_path / "c.db", **defaults)


def make_translator(provider, cache=None, **kwargs):
    defaults = dict(from_lang="en", to_lang="pt-BR", retry_delay=0)
    defaults.update(kwargs)
    return Translator(provider, cache=cache, **defaults)


def test_basic_translation():
    provider = FakeProvider()
    t = make_translator(provider)
    segs = [make_segment("hello", 0), make_segment("world", 1)]
    t.translate(segs)
    assert segs[0].translation == "TR:hello"
    assert segs[1].translation == "TR:world"
    assert t.stats.translated == 2


def test_batching_respects_token_limit():
    provider = FakeProvider()
    t = make_translator(provider, batch_tokens=4)
    segs = [make_segment("x" * (4 * i), i) for i in range(1, 6)]
    batches = t._make_batches(segs)
    flat = [s for b in batches for s in b]
    assert flat == segs
    for b in batches:
        tokens = sum(provider.estimate_tokens(s.source) for s in b)
        assert tokens <= t.batch_tokens or len(b) == 1


def test_cache_avoids_repeat_api(tmp_path):
    cache = make_cache(tmp_path)
    provider = FakeProvider()
    t = make_translator(provider, cache=cache)
    t.translate([make_segment("hello")], chapter_id="c")
    assert len(provider.calls) == 1

    provider2 = FakeProvider()
    t2 = make_translator(provider2, cache=cache)
    segs2 = [make_segment("hello")]
    t2.translate(segs2, chapter_id="c")
    assert len(provider2.calls) == 0
    assert segs2[0].from_cache is True
    assert segs2[0].translation == "TR:hello"


def test_resume_after_interruption(tmp_path):
    cache = make_cache(tmp_path)
    provider = FakeProvider()
    t = make_translator(provider, cache=cache)
    t.translate([make_segment("hello")], chapter_id="ch1")
    assert cache.is_chapter_done("ch1")

    # nova execução (interrupção simulada): mesmo cache
    provider2 = FakeProvider()
    t2 = make_translator(provider2, cache=cache)
    assert t2.is_chapter_done("ch1")
    t2.translate([make_segment("other")], chapter_id="ch2")
    assert len(provider2.calls) == 1  # só o capítulo novo chamou a API


def test_missing_markers_uses_original():
    provider = FakeProvider()
    provider.handler = lambda segs, sp: {s["id"]: "tradução sem marcador" for s in segs}
    t = make_translator(provider)
    seg = Segment(id="0", source="a [[0]]b[[/0]]", markers=["<em>"], closers=["</em>"])
    t.translate([seg])
    assert seg.failed is True
    assert seg.translation is None
    assert t.stats.failed == 1
    assert t.failures[0]["reason"] == "marcadores inline ausentes"


def test_batch_failure_falls_back_to_individual():
    provider = FakeProvider()

    def handler(segs, sp):
        if len(segs) > 1:
            raise ProviderResponseError("contagem errada")
        return {segs[0]["id"]: f"TR:{segs[0]['text']}"}

    provider.handler = handler
    t = make_translator(provider, max_retries=2)
    segs = [make_segment("a", 0), make_segment("b", 1)]
    t.translate(segs)
    assert segs[0].translation == "TR:a"
    assert segs[1].translation == "TR:b"


def test_retry_then_success():
    provider = FakeProvider()
    state = {"n": 0}

    def handler(segs, sp):
        state["n"] += 1
        if state["n"] < 3:
            raise ProviderAPIError("rate limit", status_code=429, retryable=True)
        return {s["id"]: f"TR:{s['text']}" for s in segs}

    provider.handler = handler
    t = make_translator(provider, max_retries=5)
    segs = [make_segment("a")]
    t.translate(segs)
    assert segs[0].translation == "TR:a"
    assert state["n"] == 3


def test_non_retryable_error_fails_fast():
    provider = FakeProvider()

    def handler(segs, sp):
        raise ProviderAPIError("bad request", status_code=400, retryable=False)

    provider.handler = handler
    t = make_translator(provider, max_retries=5)
    segs = [make_segment("a")]
    t.translate(segs)
    assert segs[0].failed is True
    # Sem retry exponencial: 1 chamada em lote + 1 fallback individual.
    assert len(provider.calls) == 2


def test_glossary_in_prompt():
    prompt = build_system_prompt(
        from_lang="en", to_lang="pt-BR", glossary_entries=[("Alice", "Alice")]
    )
    assert "Alice -> Alice" in prompt


def test_bilingual_in_prompt():
    prompt = build_system_prompt(from_lang="en", to_lang="pt-BR", bilingual=True)
    assert "BILINGUAL" in prompt


def test_chapter_with_failure_is_not_marked_done(tmp_path):
    cache = make_cache(tmp_path)
    provider = FakeProvider()
    provider.handler = lambda segs, sp: {s["id"]: "x [[0]]" for s in segs}  # marcador faltando
    t = make_translator(provider, cache=cache)
    seg = Segment(id="0", source="a [[0]]b[[/0]]", markers=["<em>"], closers=["</em>"])
    t.translate([seg], chapter_id="ch1")
    assert not cache.is_chapter_done("ch1")


def test_concurrent_translation_is_consistent():
    provider = FakeProvider()
    t = make_translator(provider, concurrency=4)
    segs = [make_segment(f"seg{i}", i) for i in range(50)]
    t.translate(segs)
    assert all(s.translation == f"TR:seg{i}" for i, s in enumerate(segs))
    assert t.stats.translated == 50
