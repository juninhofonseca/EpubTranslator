"""Interface de linha de comando (``epub-translate``)."""

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

from .config import (
    DEFAULT_BATCH_TOKENS,
    DEFAULT_CONCURRENCY,
    DEFAULT_OLLAMA_HOST,
    DEFAULT_PROVIDER,
    DEFAULT_TO,
    Config,
)
from .pipeline import translate_epub
from .providers.base import ProviderError
from .report import RunReport


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="epub-translate",
        description="Traduz um EPUB preservando estrutura, formatação, imagens e metadados.",
    )
    parser.add_argument("input", type=Path, help="arquivo .epub de entrada")
    parser.add_argument(
        "--from",
        dest="from_lang",
        metavar="LANG",
        help="idioma de origem (padrão: dc:language do OPF, senão 'en')",
    )
    parser.add_argument(
        "--to", dest="to_lang", default=DEFAULT_TO, help=f"idioma de destino (padrão: {DEFAULT_TO})"
    )
    parser.add_argument(
        "--provider",
        default=DEFAULT_PROVIDER,
        choices=["ollama", "deepseek", "openai", "google"],
        help="provedor de tradução",
    )
    parser.add_argument("--model", help="modelo (padrão depende do provedor)")
    parser.add_argument(
        "--reasoning",
        choices=["on", "off"],
        default="off",
        help="modo de raciocínio (padrão: off)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="conta segmentos e estima tokens/custo, sem chamar a API",
    )
    parser.add_argument(
        "--bilingual", action="store_true", help="modo bilíngue (original + tradução)"
    )
    parser.add_argument("--resume", action="store_true", help="continua usando o cache existente")
    parser.add_argument(
        "--concurrency", type=int, default=DEFAULT_CONCURRENCY, help="concorrência de lotes"
    )
    parser.add_argument(
        "--batch-tokens", type=int, default=DEFAULT_BATCH_TOKENS, help="tokens por lote"
    )
    parser.add_argument(
        "--max-retries", type=int, default=3, help="tentativas por lote (padrão: 3)"
    )
    parser.add_argument(
        "--retry-delay", type=float, default=1.0, help="espera base entre tentativas (segundos)"
    )
    parser.add_argument(
        "--request-delay",
        type=float,
        default=0.0,
        help="pausa entre requisições ao provedor, em segundos (evita rate-limit; ex.: 1.0)",
    )
    parser.add_argument(
        "--translate-title", action="store_true", help="traduz também o título do livro"
    )
    parser.add_argument(
        "--translate-alt", action="store_true", help="traduz também o alt text das imagens"
    )
    parser.add_argument("--no-cache", action="store_true", help="desabilita o cache")
    parser.add_argument("--verbose", "-v", action="store_true", help="saída detalhada")
    parser.add_argument("--log-file", type=Path, help="arquivo de log")
    parser.add_argument("--output", "-o", type=Path, help="arquivo .epub de saída")
    parser.add_argument("--glossary", type=Path, help="arquivo CSV de glossário")
    parser.add_argument(
        "--report-format", choices=["json", "md"], default="json", help="formato do relatório"
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    load_dotenv()
    _setup_logging(args)

    config = _build_config(args)

    if not config.input.exists():
        print(f"[erro] arquivo de entrada não encontrado: {config.input}", file=sys.stderr)
        return 1
    if config.provider == "deepseek" and not config.api_key:
        print(
            "[erro] DEEPSEEK_API_KEY não definida (use .env ou variável de ambiente).",
            file=sys.stderr,
        )
        return 1

    try:
        report = _run_with_progress(config)
    except ProviderError as exc:
        print(f"[erro] {exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001 - a CLI deve reportar e encerrar
        logging.exception("erro inesperado")
        print(f"[erro] {exc}", file=sys.stderr)
        return 1

    _print_summary(report, config)
    if not config.dry_run:
        _write_report(report, config, args.report_format)
    return 0


def _build_config(args: argparse.Namespace) -> Config:
    model = args.model
    if model is None and args.provider == "ollama":
        model = os.environ.get("OLLAMA_MODEL")

    api_key: str | None = None
    if args.provider == "deepseek":
        api_key = os.environ.get("DEEPSEEK_API_KEY")
    elif args.provider == "openai":
        api_key = os.environ.get("OPENAI_API_KEY")

    return Config(
        input=args.input,
        output=args.output,
        from_lang=args.from_lang,
        to_lang=args.to_lang,
        provider=args.provider,
        model=model,
        reasoning=args.reasoning == "on",
        dry_run=args.dry_run,
        bilingual=args.bilingual,
        resume=args.resume,
        concurrency=args.concurrency,
        batch_tokens=args.batch_tokens,
        max_retries=args.max_retries,
        retry_delay=args.retry_delay,
        request_delay=args.request_delay,
        translate_title=args.translate_title,
        translate_alt=args.translate_alt,
        no_cache=args.no_cache,
        verbose=args.verbose,
        log_file=args.log_file,
        glossary=args.glossary,
        ollama_host=os.environ.get("OLLAMA_HOST", DEFAULT_OLLAMA_HOST),
        api_key=api_key,
    )


def _setup_logging(args: argparse.Namespace) -> None:
    level = logging.DEBUG if args.verbose else logging.WARNING
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stderr)]
    if args.log_file:
        handlers.append(logging.FileHandler(args.log_file, encoding="utf-8"))
    logging.basicConfig(level=level, format="%(levelname)s: %(message)s", handlers=handlers)


def _run_with_progress(config: Config) -> RunReport:
    if config.dry_run or config.verbose or not _rich_available():
        return translate_epub(config)

    from rich.progress import (
        BarColumn,
        Progress,
        SpinnerColumn,
        TextColumn,
        TimeElapsedColumn,
    )

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TextColumn("{task.completed}/{task.total}"),
        TimeElapsedColumn(),
    ) as progress:
        task = progress.add_task("Traduzindo...", total=1)

        def cb(done: int, total: int, label: str) -> None:
            progress.update(task, total=total, completed=done, description=f"Capítulo {label}")

        return translate_epub(config, progress=cb)


def _rich_available() -> bool:
    try:
        import rich  # noqa: F401

        return True
    except ImportError:
        return False


def _print_summary(report: RunReport, config: Config) -> None:
    if _rich_available():
        from rich.console import Console
        from rich.table import Table

        console = Console()
        table = Table(title="Resumo da tradução" if not report.dry_run else "Resumo (dry-run)")
        table.add_column("Métrica", style="bold")
        table.add_column("Valor")

        table.add_row("Entrada", report.input)
        if not report.dry_run:
            table.add_row("Saída", report.output)
        table.add_row("Provedor", f"{report.provider} ({report.model})")
        table.add_row("Idioma", f"{report.from_lang} → {report.to_lang}")
        table.add_row("Capítulos", str(report.chapters_processed))
        table.add_row("Segmentos", str(report.segments))
        if report.dry_run:
            table.add_row("Caracteres", f"{report.chars:,}")
            table.add_row("Tokens (estimativa)", f"{report.tokens_used:,}")
            table.add_row("Custo estimado", _fmt_cost(report))
            table.add_row("Tempo", f"{report.elapsed:.1f}s")
        else:
            table.add_row("Traduzidos", str(report.translated))
            table.add_row("Do cache", str(report.from_cache))
            table.add_row("Falhas", str(report.failed))
            table.add_row("Tokens usados", f"{report.tokens_used:,}")
            table.add_row("Custo estimado", _fmt_cost(report))
            table.add_row("Tempo total", f"{report.elapsed:.1f}s")
        console.print(table)
        if report.dry_run:
            console.print("[dim]Nenhuma chamada à API foi feita. Tokens são uma estimativa.[/dim]")
        return

    _print_plain(report)


def _fmt_cost(report: RunReport) -> str:
    if report.cost_usd <= 0:
        return "gratuito"
    return f"US$ {report.cost_usd:.4f}"


def _print_plain(report: RunReport) -> None:
    print(f"Entrada: {report.input}")
    if not report.dry_run:
        print(f"Saída: {report.output}")
    print(f"Provedor: {report.provider} ({report.model})")
    print(f"Idioma: {report.from_lang} → {report.to_lang}")
    print(f"Capítulos: {report.chapters_processed}")
    print(f"Segmentos: {report.segments}")
    if report.dry_run:
        print(f"Tokens (estimativa): {report.tokens_used:,}")
        print(f"Custo estimado: {_fmt_cost(report)}")
    else:
        print(
            f"Traduzidos: {report.translated} | Do cache: {report.from_cache} | Falhas: {report.failed}"
        )
        print(f"Tokens usados: {report.tokens_used:,} | Custo: {_fmt_cost(report)}")
    print(f"Tempo total: {report.elapsed:.1f}s")


def _write_report(report: RunReport, config: Config, report_format: str) -> None:
    output = config.output or report.output
    base = Path(output)
    path = base.with_suffix(f".report.{report_format}")
    if report_format == "md":
        report.write_markdown(path)
    else:
        report.write_json(path)
    print(f"Relatório: {path}")


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
