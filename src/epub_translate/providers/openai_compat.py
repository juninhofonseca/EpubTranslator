"""Provedor genérico compatível com a API da OpenAI.

Funciona com o Ollama (``http://localhost:11434/v1``), com a DeepSeek
(``https://api.deepseek.com``) e com a OpenAI/outros serviços compatíveis —
apenas mudando ``base_url``, ``model`` e ``api_key``.
"""

from __future__ import annotations

import json

from openai import (
    APIConnectionError,
    APITimeoutError,
    OpenAI,
    OpenAIError,
)

from .base import ProviderAPIError, ProviderResponseError, TranslationProvider


class OpenAICompatibleProvider(TranslationProvider):
    """Backend de tradução via API compatível com OpenAI (Chat Completions)."""

    name = "openai-compat"

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        api_key: str = "not-needed",
        reasoning: bool = False,
        timeout: float = 120.0,
        max_retries: int = 5,
        client: OpenAI | None = None,
    ) -> None:
        super().__init__(model=model, reasoning=reasoning)
        self.base_url = base_url
        self.api_key = api_key
        self._client = client or OpenAI(
            api_key=api_key,
            base_url=base_url,
            timeout=timeout,
            max_retries=max_retries,
        )

    def list_models(self) -> list[str]:
        try:
            models = self._client.models.list()
        except OpenAIError as exc:
            raise ProviderAPIError(f"Falha ao listar modelos: {exc}", retryable=False) from exc
        return [m.id for m in models.data]

    def translate_batch(self, segments: list[dict], system_prompt: str) -> dict[str, str]:
        expected_ids = [s["id"] for s in segments]
        user_message = self._build_user_message(segments)
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ]

        try:
            response = self._client.chat.completions.create(
                model=self.model,
                messages=messages,
                response_format={"type": "json_object"},
                **self._request_kwargs(),
            )
        except (APIConnectionError, APITimeoutError) as exc:
            raise ProviderAPIError(f"Erro de conexão/timeout: {exc}", retryable=True) from exc
        except OpenAIError as exc:
            status = getattr(exc, "status_code", None)
            retryable = status is None or status == 429 or (status >= 500)
            raise ProviderAPIError(
                f"Erro de API: {exc}", status_code=status, retryable=retryable
            ) from exc
        except Exception as exc:  # pragma: no cover - defesa extra
            raise ProviderAPIError(f"Erro de transporte: {exc}", retryable=True) from exc

        content = response.choices[0].message.content or ""
        self._record_usage(response)
        return self._parse_response(content, expected_ids)

    def _record_usage(self, response) -> None:
        usage = getattr(response, "usage", None)
        if usage is None:
            return
        prompt = getattr(usage, "prompt_tokens", 0) or 0
        completion = getattr(usage, "completion_tokens", 0) or 0
        self._add_tokens(prompt + completion)

    def _request_kwargs(self) -> dict:
        """Argumentos extras para o request (ex.: modo de raciocínio)."""
        return {}

    def _build_user_message(self, segments: list[dict]) -> str:
        payload = [{"id": s["id"], "text": s["text"]} for s in segments]
        return (
            "Translate the following segments. "
            'Return ONLY a JSON object with a "translations" array of '
            'objects {"id": "...", "text": "..."} in the same order and quantity.\n'
            "EXAMPLE OUTPUT:\n"
            '{"translations": [{"id": "0", "text": "tradução"}, '
            '{"id": "1", "text": "tradução"}]}\n'
            "SEGMENTS:\n" + json.dumps(payload, ensure_ascii=False)
        )

    def _parse_response(self, content: str, expected_ids: list[str]) -> dict[str, str]:
        content = self._strip_code_fence((content or "").strip())
        try:
            data = json.loads(content)
        except json.JSONDecodeError as exc:
            raise ProviderResponseError(f"Resposta JSON inválida: {exc}") from exc

        items = self._extract_items(data)
        if items is None:
            raise ProviderResponseError("Resposta sem array de traduções.")

        result: dict[str, str] = {}
        for item in items:
            if isinstance(item, str):
                continue
            if isinstance(item, dict):
                sid = str(item.get("id", ""))
                text = item.get("text") or item.get("translation") or ""
                if sid:
                    result[sid] = str(text)

        # Fallback: modelo devolveu só uma lista de strings, na ordem.
        if not result and items and all(isinstance(i, str) for i in items):
            if len(items) != len(expected_ids):
                raise ProviderResponseError(
                    f"Contagem incorreta: esperado {len(expected_ids)}, veio {len(items)}."
                )
            result = dict(zip(expected_ids, (str(i) for i in items), strict=True))

        if len(result) != len(expected_ids):
            raise ProviderResponseError(
                f"Contagem incorreta: esperado {len(expected_ids)}, veio {len(result)}."
            )
        for sid in expected_ids:
            if sid not in result:
                raise ProviderResponseError(f"Segmento '{sid}' ausente na resposta.")
        return result

    @staticmethod
    def _strip_code_fence(content: str) -> str:
        if content.startswith("```"):
            content = content.strip("`").strip()
            if content.lower().startswith("json"):
                content = content[4:].strip()
        return content

    @staticmethod
    def _extract_items(data):
        if isinstance(data, dict):
            if "translations" in data:
                return data["translations"]
            if "segments" in data:
                return data["segments"]
            # dicionário {id: texto}
            if all(isinstance(v, str) for v in data.values()):
                return [{"id": k, "text": v} for k, v in data.items()]
            return None
        if isinstance(data, list):
            return data
        return None
