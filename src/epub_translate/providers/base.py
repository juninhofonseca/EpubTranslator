"""Interface abstrata dos provedores de tradução."""

from __future__ import annotations

import threading
from abc import ABC, abstractmethod


class ProviderError(Exception):
    """Erro base de um provedor de tradução."""


class ProviderAPIError(ProviderError):
    """Erro de API/transporte (HTTP, rede, timeout).

    ``retryable`` indica se vale a pena tentar de novo (429 e 5xx, por exemplo).
    ``retry_after`` (em segundos) é o tempo sugerido pelo servidor para re-tentar.
    """

    def __init__(
        self,
        message: str,
        status_code: int | None = None,
        retryable: bool = True,
        retry_after: float | None = None,
    ):
        super().__init__(message)
        self.status_code = status_code
        self.retryable = retryable
        self.retry_after = retry_after


class ProviderResponseError(ProviderError):
    """Resposta inválida do modelo (JSON inválido, contagem errada, etc.)."""


class TranslationProvider(ABC):
    """Contrato que todo backend de tradução deve implementar."""

    name: str = "base"

    def __init__(self, model: str, *, reasoning: bool = False) -> None:
        self.model = model
        self.reasoning = reasoning
        self._tokens_used = 0
        self._usage_lock = threading.Lock()

    @abstractmethod
    def list_models(self) -> list[str]:
        """Retorna os identificadores dos modelos disponíveis no backend."""

    @abstractmethod
    def translate_batch(self, segments: list[dict], system_prompt: str) -> dict[str, str]:
        """Traduz um lote de segmentos.

        Args:
            segments: lista de ``{"id": str, "text": str}``.
            system_prompt: prompt de sistema (instruções de estilo, glossário, etc.).

        Returns:
            Mapeamento ``{id: texto_traduzido}``.
        """

    def estimate_tokens(self, text: str) -> int:
        """Estimativa heurística de tokens (sem chamada à API)."""
        return max(1, len(text) // 4)

    def estimate_cost(self, input_tokens: int, output_tokens: int) -> float:
        """Custo estimado em USD (0.0 para provedores locais/grátis)."""
        return 0.0

    def _add_tokens(self, amount: int) -> None:
        with self._usage_lock:
            self._tokens_used += amount

    @property
    def tokens_used(self) -> int:
        """Total de tokens reportados pela API (0 se a API não informar)."""
        return self._tokens_used

    def validate_model(self) -> None:
        """Verifica se o modelo configurado existe; lança ``ProviderError`` se não."""
        models = self.list_models()
        if self.model not in models:
            raise ProviderError(
                f"Modelo '{self.model}' não encontrado no provedor {self.name}. "
                f"Disponíveis: {', '.join(models) or '(nenhum)'}"
            )
