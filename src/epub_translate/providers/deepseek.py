"""Provedor DeepSeek (pago), pronto para uso quando houver chave.

O modo de raciocínio (thinking) é ligado por padrão na API da DeepSeek; aqui o
desligamos por padrão para tradução em lote, controlando via ``reasoning``.
"""

from __future__ import annotations

from .openai_compat import OpenAICompatibleProvider

DEEPSEEK_BASE_URL = "https://api.deepseek.com"

# Preço em USD por 1M tokens (off-peak), para estimativa em --dry-run.
_DEEPSEEK_PRICING_USD_PER_1M = {
    "deepseek-flash": {"input": 0.15, "output": 0.60},
    "deepseek-v4-pro": {"input": 0.66, "output": 1.98},
}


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

    def estimate_cost(self, input_tokens: int, output_tokens: int) -> float:
        price = _DEEPSEEK_PRICING_USD_PER_1M.get(self.model)
        if price is None:
            return 0.0
        return input_tokens / 1e6 * price["input"] + output_tokens / 1e6 * price["output"]

    def _request_kwargs(self) -> dict:
        # thinking é habilitado por padrão na DeepSeek; explicitamos o desejado.
        return {"extra_body": {"thinking": {"type": "enabled" if self.reasoning else "disabled"}}}
