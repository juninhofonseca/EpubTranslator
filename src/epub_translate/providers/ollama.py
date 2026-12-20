"""Provedor Ollama (local, sem custo, sem chave)."""

from __future__ import annotations

from .openai_compat import OpenAICompatibleProvider

DEFAULT_OLLAMA_HOST = "http://localhost:11434"


def _normalize_host(host: str) -> str:
    """Normaliza o endereço do Ollama (adiciona esquema e corrige 0.0.0.0)."""
    host = (host or DEFAULT_OLLAMA_HOST).strip()
    if "://" not in host:
        host = "http://" + host
    # 0.0.0.0 é endereço de bind (de "ollama serve"), não de conexão.
    host = host.replace("://0.0.0.0", "://127.0.0.1")
    return host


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
        base_url = _normalize_host(host).rstrip("/") + "/v1"
        super().__init__(
            base_url=base_url,
            model=model,
            api_key="ollama",
            reasoning=reasoning,
            **kwargs,
        )
        self.host = host

    def _request_kwargs(self) -> dict:
        # Modelos "thinking" (ex.: qwen3.5) geram cadeia de raciocínio por padrão,
        # o que estoura o limite de saída em tradução. Desligamos por padrão.
        return {"reasoning_effort": "high" if self.reasoning else "none"}
