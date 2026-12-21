"""Fase 6: pipeline completo (ler → traduzir → escrever → validar) e dry-run."""

from __future__ import annotations

import zipfile

import pytest

from epub_translate import pipeline
from epub_translate.config import Config
from epub_translate.epub_reader import read_epub
from epub_translate.providers.base import ProviderAPIError


class FakeProvider:
    name = "fake"

    def __init__(self, model: str = "fake"):
        self.model = model
        self.calls: list[list[dict]] = []
        self._tokens = 0

    def estimate_tokens(self, text: str) -> int:
        return max(1, len(text) // 4)

    def estimate_cost(self, input_tokens: int, output_tokens: int) -> float:
        return 0.0

    def list_models(self) -> list[str]:
        return ["fake"]

    def validate_model(self) -> None:
        return None

    @property
    def tokens_used(self) -> int:
        return self._tokens

    def translate_batch(self, segments, system_prompt):
        self.calls.append(segments)
        self._tokens += sum(len(s["text"]) for s in segments) // 4
        return {s["id"]: f"TR:{s['text']}" for s in segments}


@pytest.fixture
def run_pipeline(monkeypatch):
    def _run(config, provider):
        monkeypatch.setattr(pipeline, "_create_provider", lambda cfg, from_lang: provider)
        return pipeline.translate_epub(config)

    return _run


def make_config(tmp_path, epub, **kwargs):
    defaults = dict(
        input=epub,
        provider="fake",
        model="fake",
        from_lang="en",
        to_lang="pt-BR",
        output=tmp_path / "out.epub",
    )
    defaults.update(kwargs)
    return Config(**defaults)


def read_zip(path) -> dict[str, bytes]:
    with zipfile.ZipFile(path) as zf:
        return {n: zf.read(n) for n in zf.namelist() if not n.endswith("/")}


def test_end_to_end_translation(tmp_path, epub3_path, run_pipeline):
    provider = FakeProvider()
    report = run_pipeline(make_config(tmp_path, epub3_path), provider)
    assert report.output and (tmp_path / "out.epub").exists()

    files = read_zip(tmp_path / "out.epub")
    # conteúdo traduzido presente
    assert b"TR:" in files["OEBPS/chapter1.xhtml"]
    # dc:language atualizado
    assert b">pt-BR<" in files["OEBPS/content.opf"] or b"pt-BR" in files["OEBPS/content.opf"]
    # recursos preservados byte a byte
    assert files["OEBPS/style.css"] == b"body { font-family: serif; }\n"


def test_output_epub_is_valid(tmp_path, epub3_path, run_pipeline):
    provider = FakeProvider()
    report = run_pipeline(make_config(tmp_path, epub3_path), provider)
    # reabre sem erro e com manifest íntegro
    book = read_epub(report.output)
    assert book.language == "pt-BR"
    assert len(book.manifest) >= 5


def test_dry_run_does_not_call_api(tmp_path, epub3_path, run_pipeline):
    provider = FakeProvider()
    config = make_config(tmp_path, epub3_path, dry_run=True)
    report = run_pipeline(config, provider)
    assert provider.calls == []
    assert report.dry_run is True
    assert report.segments > 0
    assert not (tmp_path / "out.epub").exists()


def test_translate_alt(tmp_path, epub3_path, run_pipeline):
    provider = FakeProvider()
    config = make_config(tmp_path, epub3_path, translate_alt=True)
    run_pipeline(config, provider)
    files = read_zip(tmp_path / "out.epub")
    # o alt da imagem foi traduzido (prefixo TR:)
    assert b'alt="TR:Alice and the White Rabbit"' in files["OEBPS/chapter1.xhtml"]


def test_translate_title(tmp_path, epub3_path, run_pipeline):
    provider = FakeProvider()
    config = make_config(tmp_path, epub3_path, translate_title=True)
    run_pipeline(config, provider)
    files = read_zip(tmp_path / "out.epub")
    assert b"TR:Sample Book" in files["OEBPS/content.opf"]


def test_epub2_ncx_translated(tmp_path, epub2_path, run_pipeline):
    provider = FakeProvider()
    config = make_config(tmp_path, epub2_path)
    run_pipeline(config, provider)
    files = read_zip(tmp_path / "out.epub")
    assert b"TR:" in files["OEBPS/toc.ncx"]
    assert b"pt-BR" in files["OEBPS/content.opf"]


def test_failure_keeps_original(tmp_path, epub3_path, run_pipeline):
    provider = FakeProvider()

    def fail(segments, system_prompt):
        raise ProviderAPIError("bad request", status_code=400, retryable=False)

    provider.translate_batch = fail
    config = make_config(tmp_path, epub3_path)
    report = run_pipeline(config, provider)
    assert report.failed == report.segments
    # conteúdo mantém o original (sem TR:)
    files = read_zip(tmp_path / "out.epub")
    assert b"TR:" not in files["OEBPS/chapter1.xhtml"]
    assert b"Alice was beginning" in files["OEBPS/chapter1.xhtml"]


def test_bilingual_output(tmp_path, epub3_path, run_pipeline):
    provider = FakeProvider()
    config = make_config(tmp_path, epub3_path, bilingual=True)
    run_pipeline(config, provider)
    files = read_zip(tmp_path / "out.epub")
    content = files["OEBPS/chapter1.xhtml"].decode("utf-8")
    assert "Alice was beginning" in content  # original mantido
    assert "TR:Alice was beginning" in content  # tradução adicionada
    assert "<br" in content


def test_html_named_entities_do_not_break_output(tmp_path, epub3_path, run_pipeline):
    # o capítulo 2 contém &nbsp; (entidade HTML nomeada, comum em EPUBs reais)
    provider = FakeProvider()
    report = run_pipeline(make_config(tmp_path, epub3_path), provider)
    files = read_zip(tmp_path / "out.epub")
    assert b"TR:" in files["OEBPS/chapter2.xhtml"]  # capítulo traduzido, sem erro de entidade
    book = read_epub(report.output)  # reabre sem erro (validação interna ok)
    assert book.language == "pt-BR"
