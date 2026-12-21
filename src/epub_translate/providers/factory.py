"""Fábrica de provedores de tradução."""

from __future__ import annotations

from .base import ProviderError, TranslationProvider
from .deepseek import DeepSeekProvider
from .google import GoogleProvider
from .ollama import OllamaProvider
from .openai_compat import OpenAICompatibleProvider


def create_provider(name: str, **kwargs) -> TranslationProvider:
    """Cria um provedor pelo nome.

    Ex.: ``create_provider("ollama", model="qwen3.5:4b")``.
    """
    name = (name or "").strip().lower()
    if name == "ollama":
        return OllamaProvider(**kwargs)
    if name == "deepseek":
        return DeepSeekProvider(**kwargs)
    if name in ("openai", "openai-compat"):
        return OpenAICompatibleProvider(**kwargs)
    if name == "google":
        return GoogleProvider(**kwargs)
    raise ProviderError(
        f"Provedor desconhecido: {name!r}. Disponíveis: ollama, deepseek, openai, google."
    )
