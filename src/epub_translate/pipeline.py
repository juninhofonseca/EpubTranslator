"""Pipeline completo: ler EPUB → traduzir → escrever → validar."""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path

from lxml import etree

from ._xml import find_local, parse_xhtml
from .cache import TranslationCache
from .config import PROMPT_VERSION, Config
from .epub_reader import Book, read_epub
from .epub_writer import write_epub
from .glossary import load_glossary
from .html_segments import Segment, apply_translation, extract_segments, serialize_xhtml
from .providers import create_provider
from .providers.base import TranslationProvider
from .report import RunReport
from .translator import Translator

ProgressFn = Callable[[int, int, str], None]


def translate_epub(config: Config, *, progress: ProgressFn | None = None) -> RunReport:
    """Executa a tradução completa de um EPUB conforme ``config``."""
    started = time.monotonic()
    book = read_epub(config.input)

    from_lang = config.from_lang or book.language or "en"
    model = config.effective_model
    glossary = load_glossary(config.glossary)
    provider = _create_provider(config, from_lang)

    if not config.dry_run:
        provider.validate_model()

    cache = _build_cache(config, book, from_lang, model, glossary)

    translator = Translator(
        provider,
        from_lang=from_lang,
        to_lang=config.to_lang,
        title=book.title,
        cache=cache,
        glossary_entries=list(glossary),
        batch_tokens=config.batch_tokens,
        concurrency=config.concurrency,
        retry_delay=config.retry_delay,
        max_retries=config.max_retries,
    )

    if config.dry_run:
        report = _dry_run(book, config, from_lang, model, provider)
    else:
        report = _translate(book, translator, config, from_lang, model, progress)

    report.elapsed = time.monotonic() - started
    if cache is not None:
        cache.close()
    return report


def _create_provider(config: Config, from_lang: str) -> TranslationProvider:
    kwargs: dict = {"model": config.effective_model, "reasoning": config.reasoning}
    if config.provider == "ollama":
        kwargs["host"] = config.ollama_host
    elif config.provider == "deepseek" or config.provider == "openai":
        kwargs["api_key"] = config.api_key or ""
    elif config.provider == "google":
        kwargs["source"] = from_lang
        kwargs["target"] = config.to_lang
        kwargs["request_delay"] = config.request_delay
    return create_provider(config.provider, **kwargs)


def _build_cache(
    config: Config, book: Book, from_lang: str, model: str, glossary
) -> TranslationCache | None:
    if config.no_cache or config.dry_run:
        return None
    cache_dir = config.cache_dir or (Path(config.input).parent / ".epub-translate")
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = cache_dir / "cache.sqlite"
    return TranslationCache(
        path,
        from_lang=from_lang,
        to_lang=config.to_lang,
        provider=config.provider,
        model=model,
        prompt_version=PROMPT_VERSION,
        glossary_version=glossary.version,
    )


def _translate(
    book: Book,
    translator: Translator,
    config: Config,
    from_lang: str,
    model: str,
    progress: ProgressFn | None,
) -> RunReport:
    overrides: dict[str, bytes] = {}
    processed: set[str] = set()
    prior_summary = ""

    def translate_xhtml(path: str) -> None:
        nonlocal prior_summary
        exact = book.find_file(path)
        if exact is None or exact in processed:
            return
        processed.add(exact)
        try:
            root = parse_xhtml(book.files[exact])
        except etree.XMLSyntaxError:
            return  # mantém o original se o arquivo estiver malformado

        segments = extract_segments(root)
        translator.translate(segments, chapter_id=exact, prior_summary=prior_summary)
        for seg in segments:
            apply_translation(seg, bilingual=config.bilingual)
        if config.translate_alt:
            _translate_alts(root, translator, exact)

        overrides[exact] = serialize_xhtml(root)
        if segments:
            prior_summary = " ".join(s.source for s in segments[:5])[:2000]

    spine_paths = book.spine_paths()
    for i, path in enumerate(spine_paths):
        translate_xhtml(path)
        if progress:
            progress(i + 1, len(spine_paths), path)

    # nav (se não estiver na spine) e ncx (EPUB2)
    if book.nav_path and book.nav_path not in processed:
        translate_xhtml(book.nav_path)
    if book.ncx_path:
        _translate_ncx(book, translator, config, overrides, processed)

    # OPF: atualiza dc:language e, opcionalmente, o título
    overrides[book.opf_path] = _update_opf(book, translator, config)

    output = config.output or _default_output(config.input, config.to_lang)
    write_epub(book, output, overrides=overrides)
    _validate_output(output, book)

    tokens_used = translator.provider.tokens_used
    report = RunReport(
        input=str(config.input),
        output=str(output),
        provider=config.provider,
        model=model,
        from_lang=from_lang,
        to_lang=config.to_lang,
        chapters_processed=len(spine_paths),
        segments=translator.stats.segments,
        translated=translator.stats.translated,
        from_cache=translator.stats.from_cache,
        failed=translator.stats.failed,
        tokens_used=tokens_used,
        cost_usd=translator.provider.estimate_cost(tokens_used, tokens_used),
        failures=translator.failures,
    )
    return report


def _translate_alts(root: etree._Element, translator: Translator, chapter_id: str) -> None:
    imgs = root.xpath(".//*[local-name()='img']")
    pairs: list[tuple[etree._Element, Segment]] = []
    for i, img in enumerate(imgs):
        alt = (img.get("alt") or "").strip()
        if alt:
            pairs.append((img, Segment(id=f"alt-{i}", source=alt)))
    if not pairs:
        return
    translator.translate([seg for _, seg in pairs], chapter_id=f"{chapter_id}#alt")
    for img, seg in pairs:
        if seg.translation is not None:
            img.set("alt", seg.translation)


def _translate_ncx(
    book: Book,
    translator: Translator,
    config: Config,
    overrides: dict[str, bytes],
    processed: set[str],
) -> None:
    ncx_path = book.ncx_path
    if not ncx_path:
        return
    exact = book.find_file(ncx_path)
    if exact is None or exact in processed:
        return
    processed.add(exact)
    try:
        root = parse_xhtml(book.files[exact])
    except etree.XMLSyntaxError:
        return

    texts = root.xpath(".//*[local-name()='text']")
    segments = [
        Segment(id=str(i), source=(t.text or "").strip(), element=t)
        for i, t in enumerate(texts)
        if (t.text or "").strip()
    ]
    if segments:
        translator.translate(segments, chapter_id=exact)
        for seg in segments:
            if seg.translation is not None:
                seg.element.text = seg.translation

    overrides[exact] = etree.tostring(root, encoding="utf-8", xml_declaration=True)


def _update_opf(book: Book, translator: Translator, config: Config) -> bytes:
    lang_el = find_local(book.opf, "language")
    if lang_el is not None:
        lang_el.text = config.to_lang

    if config.translate_title and book.title:
        seg = Segment(id="title", source=book.title)
        translator.translate([seg], chapter_id="title")
        if seg.translation is not None:
            title_el = find_local(book.opf, "title")
            if title_el is not None:
                title_el.text = seg.translation

    return etree.tostring(book.opf, encoding="utf-8", xml_declaration=True)


def _dry_run(
    book: Book, config: Config, from_lang: str, model: str, provider: TranslationProvider
) -> RunReport:
    sources = list(_iter_sources(book, config))
    total_segments = len(sources)
    total_chars = sum(len(s) for s in sources)
    input_tokens = sum(provider.estimate_tokens(s) for s in sources)
    output_tokens = input_tokens  # aproximação (tradução ≈ tamanho do original)
    cost_usd = provider.estimate_cost(input_tokens, output_tokens)

    return RunReport(
        input=str(config.input),
        output=str(config.output or _default_output(config.input, config.to_lang)),
        provider=config.provider,
        model=model,
        from_lang=from_lang,
        to_lang=config.to_lang,
        chapters_processed=len(book.spine_paths()),
        segments=total_segments,
        chars=total_chars,
        translated=0,
        from_cache=0,
        failed=0,
        tokens_used=input_tokens + output_tokens,
        cost_usd=cost_usd,
        dry_run=True,
        failures=[],
    )


def _iter_sources(book: Book, config: Config):
    for path in book.spine_paths():
        exact = book.find_file(path)
        if exact is None:
            continue
        try:
            root = parse_xhtml(book.files[exact])
        except etree.XMLSyntaxError:
            continue
        for seg in extract_segments(root):
            yield seg.source

    if book.ncx_path:
        exact = book.find_file(book.ncx_path)
        if exact is not None:
            try:
                root = parse_xhtml(book.files[exact])
            except etree.XMLSyntaxError:
                root = None
            if root is not None:
                for t in root.xpath(".//*[local-name()='text']"):
                    if (t.text or "").strip():
                        yield (t.text or "").strip()

    if config.translate_title and book.title:
        yield book.title


def _default_output(input_path: Path, to_lang: str) -> Path:
    return input_path.with_name(f"{input_path.stem}_{to_lang}.epub")


def _validate_output(output: Path, book: Book) -> None:
    """Reabre o EPUB gerado e confere integridade (XML e manifest)."""
    try:
        result = read_epub(output)
    except Exception as exc:  # noqa: BLE001 - validação deve reportar, não abortar
        raise ValueError(f"EPUB de saída inválido: {exc}") from exc

    # Todos os arquivos do manifesto existem no zip?
    missing = []
    for item in result.manifest.values():
        resolved = result.resolve(item.href)
        if result.find_file(resolved) is None:
            missing.append(item.href)
    if missing:
        raise ValueError(f"Arquivos do manifesto ausentes no EPUB de saída: {missing}")

    # Todos os arquivos de conteúdo são XML bem-formado?
    malformed = []
    for path in result.spine_paths():
        exact = result.find_file(path)
        if exact is None:
            continue
        try:
            parse_xhtml(result.files[exact])
        except etree.XMLSyntaxError as exc:
            malformed.append((exact, str(exc)))

    if malformed:
        import logging

        for exact, exc in malformed:
            logging.warning("XHTML malformado em %s: %s", exact, exc)
        raise ValueError(
            "EPUB de saída contém XHTML malformado: " + "; ".join(f"{n}" for n, _ in malformed)
        )

    _run_epubcheck(output)


def _run_epubcheck(output: Path) -> None:
    """Executa o epubcheck se estiver disponível no PATH (best-effort)."""
    import shutil
    import subprocess

    epubcheck = shutil.which("epubcheck")
    if epubcheck is None:
        return  # epubcheck não instalado; a validação interna já foi feita

    result = subprocess.run(
        [epubcheck, str(output)],
        capture_output=True,
        text=True,
        timeout=120,
    )
    if result.returncode not in (0, 1):  # 1 = erros reportados; outros = falha de execução
        raise ValueError(f"epubcheck falhou: {result.stderr.strip()}")
