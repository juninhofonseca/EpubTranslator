"""Fábrica de provedores de tradução."""

from __future__ import annotations

from .base import ProviderError, TranslationProvider
from .deepseek import DeepSeekProvider
from .ollama import OllamaProvider
from .openai_compat import OpenAICompatibleProvider


def create_provider(name: str, **kwargs) -> TranslationProvider:
    """Cria um provedor pelo nome.

    Ex.: ``create_provider("ollama", model="qwen3.5:4b")``.
    """
    name = (name or "").strip().lower()
    if name in ("ollama",):
        return OllamaProvider(**kwargs)
    if name in ("deepseek",):
        return DeepSeekProvider(**kwargs)
    if name in ("openai", "openai-compat"):
        return OpenAICompatibleProvider(**kwargs)
    raise ProviderError(f"Provedor desconhecido: {name!r}. Disponíveis: ollama, deepseek, openai.")
