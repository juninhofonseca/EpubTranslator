"""Provedor DeepSeek (pago), pronto para uso quando houver chave.

O modo de raciocínio (thinking) é ligado por padrão na API da DeepSeek; aqui o
desligamos por padrão para tradução em lote, controlando via ``reasoning``.
"""

from __future__ import annotations

from .openai_compat import OpenAICompatibleProvider

DEEPSEEK_BASE_URL = "https://api.deepseek.com"


class DeepSeekProvider(OpenAICompatibleProvider):
    """Tradução via API da DeepSeek (compatível com OpenAI)."""

    name = "deepseek"

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        reasoning: bool = False,
        **kwargs,
    ) -> None:
        super().__init__(
            base_url=DEEPSEEK_BASE_URL,
            model=model,
            api_key=api_key,
            reasoning=reasoning,
            **kwargs,
        )

    def _request_kwargs(self) -> dict:
        # thinking é habilitado por padrão na DeepSeek; explicitamos o desejado.
        return {"extra_body": {"thinking": {"type": "enabled" if self.reasoning else "disabled"}}}
