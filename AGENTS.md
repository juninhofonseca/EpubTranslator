# AGENTS.md

## O que é este projeto

`EpubTranslator` é uma ferramenta de linha de comando em Python (3.11+) que
traduz arquivos EPUB preservando estrutura, formatação, imagens, índice e
metadados. O provedor padrão é o Ollama (local); a arquitetura suporta DeepSeek
e outros serviços compatíveis com OpenAI.

## Comandos verificados

```bash
# ambiente (Windows)
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev]"

# testes
.venv\Scripts\python.exe -m pytest

# lint e formatação
.venv\Scripts\python.exe -m ruff check .
.venv\Scripts\python.exe -m ruff format .

# CLI
.venv\Scripts\epub-translate.exe livro.epub --to pt-BR --provider ollama
```

## Convenções

- Código em `src/epub_translate/` com type hints e docstrings.
- Testes em `tests/` com mock — **nenhum teste faz chamada real à API**.
- Lint/format com `ruff`; testes com `pytest`.
- O cache fica em `<pasta_do_livro>/.epub-translate/cache.sqlite` (ignorado pelo git).
