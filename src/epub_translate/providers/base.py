"""Interface abstrata dos provedores de tradução."""

from __future__ import annotations

from abc import ABC, abstractmethod


class ProviderError(Exception):
    """Erro base de um provedor de tradução."""


class ProviderAPIError(ProviderError):
    """Erro de API/transporte (HTTP, rede, timeout).

    ``retryable`` indica se vale a pena tentar de novo (429 e 5xx, por exemplo).
    """

    def __init__(self, message: str, status_code: int | None = None, retryable: bool = True):
        super().__init__(message)
        self.status_code = status_code
        self.retryable = retryable


class ProviderResponseError(ProviderError):
    """Resposta inválida do modelo (JSON inválido, contagem errada, etc.)."""


class TranslationProvider(ABC):
    """Contrato que todo backend de tradução deve implementar."""

    name: str = "base"

    def __init__(self, model: str, *, reasoning: bool = False) -> None:
        self.model = model
        self.reasoning = reasoning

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

    def validate_model(self) -> None:
        """Verifica se o modelo configurado existe; lança ``ProviderError`` se não."""
        models = self.list_models()
        if self.model not in models:
            raise ProviderError(
                f"Modelo '{self.model}' não encontrado no provedor {self.name}. "
                f"Disponíveis: {', '.join(models) or '(nenhum)'}"
            )
