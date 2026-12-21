"""Provedores de tradução.

Cada provedor implementa :class:`TranslationProvider` (ver ``base.py``). O
projeto usa um único backend compatível com OpenAI (:mod:`openai_compat`), do
qual derivam ``ollama`` e ``deepseek`` — trocar de provedor é só mudar
``base_url``/``model``/``api_key``.
"""

from .base import (
    ProviderAPIError,
    ProviderError,
    ProviderResponseError,
    TranslationProvider,
)
from .deepseek import DeepSeekProvider
from .factory import create_provider
from .google import GoogleProvider
from .ollama import OllamaProvider
from .openai_compat import OpenAICompatibleProvider

__all__ = [
    "TranslationProvider",
    "ProviderError",
    "ProviderAPIError",
    "ProviderResponseError",
    "OpenAICompatibleProvider",
    "OllamaProvider",
    "DeepSeekProvider",
    "GoogleProvider",
    "create_provider",
]
