"""Fase 1: leitura e escrita de EPUB sem tradução (round-trip)."""

from __future__ import annotations

import zipfile

from epub_translate.epub_reader import read_epub
from epub_translate.epub_writer import write_epub


def _read_all(path) -> dict[str, bytes]:
    with zipfile.ZipFile(path) as zf:
        return {name: zf.read(name) for name in zf.namelist() if not name.endswith("/")}


def test_read_epub_parses_metadata(epub3):
    assert epub3.title == "Sample Book"
    assert epub3.language == "en"
    assert epub3.version == "3"
    assert epub3.opf_path == "OEBPS/content.opf"


def test_spine_order_is_preserved(epub3):
    paths = epub3.spine_paths()
    assert paths == ["OEBPS/nav.xhtml", "OEBPS/chapter1.xhtml", "OEBPS/chapter2.xhtml"]


def test_nav_and_ncx_detection(epub3, epub2_path):
    assert epub3.nav_path == "OEBPS/nav.xhtml"
    book2 = read_epub(epub2_path)
    assert book2.ncx_path == "OEBPS/toc.ncx"
    assert book2.version == "2"


def test_roundtrip_is_equivalent(epub3_path, tmp_path):
    original = _read_all(epub3_path)
    book = read_epub(epub3_path)
    out = tmp_path / "out.epub"
    write_epub(book, out)

    result = _read_all(out)
    assert set(result) == set(original)
    for name in original:
        assert result[name] == original[name], f"arquivo divergente: {name}"


def test_roundtrip_epub2(epub2_path, tmp_path):
    original = _read_all(epub2_path)
    book = read_epub(epub2_path)
    out = tmp_path / "out2.epub"
    write_epub(book, out)
    result = _read_all(out)
    assert result == original


def test_mimetype_is_first_and_stored(epub3_path, tmp_path):
    book = read_epub(epub3_path)
    out = tmp_path / "out.epub"
    write_epub(book, out)
    with zipfile.ZipFile(out) as zf:
        infos = zf.infolist()
        assert infos[0].filename == "mimetype"
        assert infos[0].compress_type == zipfile.ZIP_STORED
        assert zf.read("mimetype") == b"application/epub+zip"


def test_overrides_replace_only_target_files(epub3_path, tmp_path):
    book = read_epub(epub3_path)
    out = tmp_path / "out.epub"
    override = book.files["OEBPS/chapter1.xhtml"].replace(b"Alice", b"Alice (traduzido)")
    write_epub(book, out, overrides={"OEBPS/chapter1.xhtml": override})

    with zipfile.ZipFile(out) as zf:
        assert b"Alice (traduzido)" in zf.read("OEBPS/chapter1.xhtml")
        # arquivos não sobrescritos permanecem idênticos
        assert zf.read("OEBPS/chapter2.xhtml") == book.files["OEBPS/chapter2.xhtml"]
        assert zf.read("OEBPS/style.css") == book.files["OEBPS/style.css"]


def test_missing_container_raises(tmp_path):
    with zipfile.ZipFile(tmp_path / "broken.epub", "w") as zf:
        zf.writestr("whatever.txt", b"x")
    try:
        read_epub(tmp_path / "broken.epub")
        raise AssertionError("deveria ter levantado ValueError")
    except ValueError as exc:
        assert "container.xml" in str(exc)
