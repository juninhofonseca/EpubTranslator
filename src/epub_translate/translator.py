"""Orquestração da tradução: lotes, concorrência, retomada e fallback."""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from .cache import TranslationCache
from .html_segments import Segment, validate_markers
from .providers.base import (
    ProviderAPIError,
    ProviderError,
    ProviderResponseError,
    TranslationProvider,
)

_LANG_NAMES = {
    "en": "English",
    "pt": "Portuguese",
    "pt-BR": "Brazilian Portuguese",
    "pt-br": "Brazilian Portuguese",
    "es": "Spanish",
    "fr": "French",
    "de": "German",
    "it": "Italian",
}


def _lang_name(code: str) -> str:
    return _LANG_NAMES.get(code, code)


@dataclass
class TranslationStats:
    """Métricas acumuladas de uma execução."""

    segments: int = 0
    translated: int = 0
    from_cache: int = 0
    failed: int = 0
    tokens_used: int = 0
    elapsed: float = 0.0


def build_system_prompt(
    *,
    from_lang: str,
    to_lang: str,
    title: str = "",
    glossary_entries: list[tuple[str, str]] | None = None,
    prior_summary: str = "",
) -> str:
    """Monta o prompt de sistema para tradução literária."""
    lines = [
        "You are a professional literary translator.",
        f"Translate the following text from {_lang_name(from_lang)} to {_lang_name(to_lang)}.",
        "",
        "Rules:",
        "- Be faithful to the original: keep tone, register, humor and the author's style.",
        "- Do NOT summarize, omit, or add explanations. Translate everything.",
        "- Use Brazilian Portuguese conventions when translating to pt-BR: "
        "curly quotes \u201c\u201d for quotations, em dash \u2014 for dialogue, "
        "and standard Brazilian number/date formats.",
        '- Translate "you" as "você" unless the context clearly requires otherwise.',
        "- IMPORTANT: preserve any markers like [[0]] or [[/0]] exactly as they are, "
        "in the same order. They represent formatting tags.",
    ]

    if title:
        lines.append("")
        lines.append(f"Book title: {title}")

    if glossary_entries:
        lines.append("")
        lines.append("Glossary (always apply these translations):")
        for term, translation in glossary_entries:
            lines.append(f"- {term} -> {translation}")

    if prior_summary:
        lines.append("")
        lines.append(f"Summary of the previous chapter (for context):\n{prior_summary}")

    lines.append("")
    lines.append("Follow the output format specified in the user message.")
    return "\n".join(lines)


class Translator:
    """Traduz segmentos em lotes, com cache, concorrência, retry e fallback."""

    def __init__(
        self,
        provider: TranslationProvider,
        *,
        from_lang: str,
        to_lang: str,
        title: str = "",
        cache: TranslationCache | None = None,
        glossary_entries: list[tuple[str, str]] | None = None,
        batch_tokens: int = 2000,
        concurrency: int = 3,
        retry_delay: float = 1.0,
        max_retries: int = 3,
    ) -> None:
        self.provider = provider
        self.from_lang = from_lang
        self.to_lang = to_lang
        self.title = title
        self.cache = cache
        self.glossary_entries = glossary_entries or []
        self.batch_tokens = batch_tokens
        self.concurrency = max(1, concurrency)
        self.retry_delay = retry_delay
        self.max_retries = max_retries

        self.stats = TranslationStats()
        self.failures: list[dict] = []
        self._lock = threading.Lock()

    # -- público ---------------------------------------------------------

    def translate(
        self, segments: list[Segment], *, chapter_id: str = "", prior_summary: str = ""
    ) -> None:
        """Traduz ``segments`` no lugar, preenchendo ``translation``/``failed``."""
        for seg in segments:
            seg.chapter = chapter_id

        self.stats.segments += len(segments)
        if not segments:
            return

        started = time.monotonic()
        system_prompt = build_system_prompt(
            from_lang=self.from_lang,
            to_lang=self.to_lang,
            title=self.title,
            glossary_entries=self.glossary_entries,
            prior_summary=prior_summary,
        )

        batches = self._make_batches(segments)
        with ThreadPoolExecutor(max_workers=self.concurrency) as executor:
            list(executor.map(lambda b: self._translate_batch(b, system_prompt), batches))

        self.stats.elapsed += time.monotonic() - started

        if chapter_id and not any(s.failed for s in segments) and self.cache is not None:
            self.cache.mark_chapter_done(chapter_id)

    def is_chapter_done(self, chapter_id: str) -> bool:
        if self.cache is None:
            return False
        return self.cache.is_chapter_done(chapter_id)

    # -- internos --------------------------------------------------------

    def _make_batches(self, segments: list[Segment]) -> list[list[Segment]]:
        batches: list[list[Segment]] = []
        current: list[Segment] = []
        current_tokens = 0
        for seg in segments:
            tokens = self.provider.estimate_tokens(seg.source)
            if current and current_tokens + tokens > self.batch_tokens:
                batches.append(current)
                current = []
                current_tokens = 0
            current.append(seg)
            current_tokens += tokens
        if current:
            batches.append(current)
        return batches

    def _translate_batch(self, batch: list[Segment], system_prompt: str) -> None:
        uncached: list[Segment] = []
        for seg in batch:
            cached = self.cache.get(seg.source) if self.cache is not None else None
            if cached is not None:
                with self._lock:
                    seg.translation = cached
                    seg.from_cache = True
                    self.stats.from_cache += 1
            else:
                uncached.append(seg)

        if not uncached:
            return

        items = [{"id": seg.id, "text": seg.source} for seg in uncached]
        try:
            result = self._translate_with_retries(items, system_prompt)
        except Exception:
            result = None

        if result is not None:
            for seg in uncached:
                self._apply_result(seg, result.get(seg.id))
        else:
            for seg in uncached:
                self._translate_individual(seg, system_prompt)

    def _translate_individual(self, seg: Segment, system_prompt: str) -> None:
        error: str | None = None
        try:
            result = self._translate_with_retries(
                [{"id": seg.id, "text": seg.source}], system_prompt
            )
            text = result.get(seg.id)
        except Exception as exc:  # noqa: BLE001 - falha por segmento não aborta
            text = None
            error = str(exc)
        self._apply_result(seg, text, error=error)

    def _apply_result(self, seg: Segment, text: str | None, error: str | None = None) -> None:
        if text is None:
            self._record_failure(seg, "falha do provedor", detail=error)
            return
        if not validate_markers(text, seg.markers, seg.closers):
            self._record_failure(seg, "marcadores inline ausentes")
            return
        with self._lock:
            seg.translation = text
            self.stats.translated += 1
        if self.cache is not None:
            self.cache.put(seg.source, text)

    def _record_failure(self, seg: Segment, reason: str, detail: str | None = None) -> None:
        with self._lock:
            seg.failed = True
            seg.translation = None
            self.stats.failed += 1
            failure = {
                "chapter": seg.chapter,
                "segment_id": seg.id,
                "reason": reason,
                "source": seg.source[:200],
            }
            if detail:
                failure["detail"] = detail[:300]
            self.failures.append(failure)

    def _translate_with_retries(self, items: list[dict], system_prompt: str) -> dict[str, str]:
        last_exc: Exception | None = None
        for attempt in range(self.max_retries):
            try:
                return self.provider.translate_batch(items, system_prompt)
            except ProviderResponseError as exc:
                last_exc = exc  # JSON inválido/contagem: tentar de novo
                delay = self.retry_delay * (2**attempt)
            except ProviderAPIError as exc:
                if not exc.retryable:
                    raise
                last_exc = exc
                delay = (
                    exc.retry_after
                    if exc.retry_after is not None
                    else self.retry_delay * (2**attempt)
                )
            if attempt < self.max_retries - 1:
                time.sleep(delay)
        raise last_exc if last_exc is not None else ProviderError("sem tentativas")
