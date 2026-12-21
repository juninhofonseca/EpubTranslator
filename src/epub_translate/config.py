"""Configuração da ferramenta: dataclasses e valores padrão."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

DEFAULT_TO = "pt-BR"
DEFAULT_FROM = "en"
DEFAULT_PROVIDER = "ollama"
DEFAULT_OLLAMA_MODEL = "qwen3.5:4b"
DEFAULT_DEEPSEEK_MODEL = "deepseek-v4-pro"
DEFAULT_OPENAI_MODEL = "gpt-4o-mini"
DEFAULT_BATCH_TOKENS = 2000
DEFAULT_CONCURRENCY = 3
DEFAULT_OLLAMA_HOST = "http://localhost:11434"

# Versão do prompt de sistema (invalida o cache quando o prompt muda).
PROMPT_VERSION = "1"


@dataclass
class Config:
    """Parâmetros de uma execução, vindos da linha de comando (+ .env)."""

    input: Path
    output: Path | None = None
    from_lang: str | None = None
    to_lang: str = DEFAULT_TO
    provider: str = DEFAULT_PROVIDER
    model: str | None = None
    reasoning: bool = False
    dry_run: bool = False
    bilingual: bool = False
    resume: bool = False
    concurrency: int = DEFAULT_CONCURRENCY
    batch_tokens: int = DEFAULT_BATCH_TOKENS
    max_retries: int = 3
    retry_delay: float = 1.0
    request_delay: float = 0.0
    translate_title: bool = False
    translate_alt: bool = False
    no_cache: bool = False
    verbose: bool = False
    log_file: Path | None = None
    glossary: Path | None = None
    ollama_host: str = DEFAULT_OLLAMA_HOST
    api_key: str | None = None
    cache_dir: Path | None = None

    @property
    def effective_model(self) -> str:
        if self.model:
            return self.model
        if self.provider == "google":
            return "google"  # o endpoint gratuito não tem seleção de modelo
        if self.provider == "deepseek":
            return DEFAULT_DEEPSEEK_MODEL
        if self.provider == "openai":
            return DEFAULT_OPENAI_MODEL
        return DEFAULT_OLLAMA_MODEL
