"""Provedor Ollama (local, sem custo, sem chave)."""

from __future__ import annotations

from .openai_compat import OpenAICompatibleProvider

DEFAULT_OLLAMA_HOST = "http://localhost:11434"


class OllamaProvider(OpenAICompatibleProvider):
    """Tradução via Ollama local, usando o endpoint compatível com OpenAI."""

    name = "ollama"

    def __init__(
        self,
        *,
        host: str = DEFAULT_OLLAMA_HOST,
        model: str,
        reasoning: bool = False,
        **kwargs,
    ) -> None:
        base_url = host.rstrip("/") + "/v1"
        super().__init__(
            base_url=base_url,
            model=model,
            api_key="ollama",
            reasoning=reasoning,
            **kwargs,
        )
        self.host = host
