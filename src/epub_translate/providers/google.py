"""Provedor Google Translate (gratuito, via endpoint web não oficial).

Não exige chave nem custo. Como o endpoint gratuito não segue instruções de
preservar marcadores, a marcação inline é preservada traduzindo-se apenas os
trechos de texto entre marcadores e remontando o resultado.

Observação: é um wrapper do endpoint gratuito ``translate.googleapis.com``
(``client=gtx``), que é não oficial e pode estar sujeito a limites de uso.
"""

from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable

from ..html_segments import is_marker, split_markers
from .base import ProviderAPIError, TranslationProvider

_GOOGLE_URL = "https://translate.googleapis.com/translate_a/single"
_MAX_CHARS_PER_REQUEST = 3500  # limite do endpoint gratuito fica ~5k; usamos margem
_DEFAULT_RATE_LIMIT_WAIT = 60.0  # espera padrão ao tomar 429 sem cabeçalho Retry-After


def to_google_code(lang: str) -> str:
    """Converte um código de idioma (ex.: ``pt-BR``) para o código do Google (``pt``)."""
    return (lang or "en").lower().split("-")[0].split("_")[0]


def _http_get(url: str, timeout: float) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


class GoogleProvider(TranslationProvider):
    """Tradução via endpoint gratuito do Google Translate."""

    name = "google"

    def __init__(
        self,
        *,
        source: str,
        target: str,
        model: str | None = None,
        reasoning: bool = False,
        timeout: float = 30.0,
        request_delay: float = 0.0,
        http_get: Callable[[str, float], bytes] | None = None,
        sleep_fn: Callable[[float], None] | None = None,
    ) -> None:
        super().__init__(model=model or "google", reasoning=reasoning)
        self.source = to_google_code(source)
        self.target = to_google_code(target)
        self.timeout = timeout
        self._http_get = http_get or _http_get
        self.request_delay = request_delay
        self._sleep = sleep_fn or time.sleep
        self._rate_lock = threading.Lock()
        self._last_request = 0.0

    def list_models(self) -> list[str]:
        return ["google"]  # o endpoint gratuito não expõe lista de modelos

    def translate_batch(self, segments: list[dict], system_prompt: str) -> dict[str, str]:
        # 1. Divide cada segmento em tokens (texto + marcadores) e separa os
        #    espaços de cada trecho de texto (traduzimos só o "núcleo").
        parsed: list[tuple[str, list[str]]] = []
        runs: list[tuple[str, int, str, str, str]] = []  # (id, índice, leading, core, trailing)
        for seg in segments:
            sid = seg["id"]
            tokens = split_markers(seg["text"])
            parsed.append((sid, tokens))
            for i, token in enumerate(tokens):
                if is_marker(token):
                    continue
                leading = token[: len(token) - len(token.lstrip())]
                trailing = token[len(token.rstrip()) :]
                core = token.strip()
                if core:
                    runs.append((sid, i, leading, core, trailing))

        # 2. Traduz os núcleos (em lote, com chunking).
        translated = self._translate_texts([run[3] for run in runs])

        # 3. Remonta cada segmento: marcadores e espaços originais são preservados.
        run_map = {
            (sid, i): leading + tr + trailing
            for (sid, i, leading, _, trailing), tr in zip(runs, translated, strict=True)
        }
        results: dict[str, str] = {}
        for sid, tokens in parsed:
            out: list[str] = []
            for i, token in enumerate(tokens):
                if is_marker(token) or not token.strip():
                    out.append(token)
                else:
                    out.append(run_map[(sid, i)])
            results[sid] = "".join(out)
        return results

    def _translate_texts(self, texts: list[str]) -> list[str]:
        if not texts:
            return []
        translated: list[str] = []
        for chunk in self._chunk(texts):
            joined = "\n".join(chunk)
            lines = self._request(joined)
            if len(lines) != len(chunk):
                # Fallback: traduz um a um (o chunk pode conter quebras de linha).
                lines = [self._request(t)[0] for t in chunk]
            translated.extend(lines)
        return translated

    @staticmethod
    def _chunk(texts: list[str], max_chars: int = _MAX_CHARS_PER_REQUEST) -> list[list[str]]:
        chunks: list[list[str]] = []
        current: list[str] = []
        current_len = 0
        for text in texts:
            if current and current_len + len(text) > max_chars:
                chunks.append(current)
                current = []
                current_len = 0
            current.append(text)
            current_len += len(text)
        if current:
            chunks.append(current)
        return chunks

    @staticmethod
    def _retry_after(exc: urllib.error.HTTPError) -> float | None:
        headers = getattr(exc, "headers", None)
        value = headers.get("Retry-After") if hasattr(headers, "get") else None
        if not value:
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    def _throttle(self) -> None:
        """Garante um intervalo mínimo entre requisições (evita rate-limit).

        É thread-safe: as requisições são serializadas e espaçadas por
        ``self.request_delay`` segundos.
        """
        if self.request_delay <= 0:
            return
        with self._rate_lock:
            now = time.monotonic()
            wait = self._last_request + self.request_delay - now
            if wait > 0:
                self._sleep(wait)
            self._last_request = time.monotonic()

    def _request(self, text: str) -> list[str]:
        """Faz UMA requisição HTTP e retorna uma tradução por linha."""
        self._throttle()
        params = [
            ("client", "gtx"),
            ("sl", self.source),
            ("tl", self.target),
            ("dt", "t"),
            ("q", text),
        ]
        url = _GOOGLE_URL + "?" + urllib.parse.urlencode(params)
        try:
            raw = self._http_get(url, self.timeout)
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                retry_after = self._retry_after(exc) or _DEFAULT_RATE_LIMIT_WAIT
                raise ProviderAPIError(
                    "Google Translate HTTP 429 (rate limit)",
                    status_code=429,
                    retryable=True,
                    retry_after=retry_after,
                ) from exc
            retryable = exc.code >= 500
            raise ProviderAPIError(
                f"Google Translate HTTP {exc.code}", status_code=exc.code, retryable=retryable
            ) from exc
        except Exception as exc:  # noqa: BLE001 - rede/timeout
            raise ProviderAPIError(f"Google Translate: {exc}", retryable=True) from exc

        try:
            data = json.loads(raw.decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise ProviderAPIError(
                f"Google Translate: resposta inválida: {exc}", retryable=True
            ) from exc

        groups = data[0] if isinstance(data, list) and data else []
        # Cada grupo corresponde a uma linha de entrada; o texto traduzido está em
        # grupo[0]. Removemos o "\n" separador que o Google devolve nas linhas
        # intermediárias.
        return [
            g[0].rstrip("\n") if isinstance(g, list) and g and isinstance(g[0], str) else ""
            for g in groups
        ]
