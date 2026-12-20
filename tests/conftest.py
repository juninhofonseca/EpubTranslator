"""Fixtures compartilhadas dos testes."""

from __future__ import annotations

import pytest

from epub_translate.epub_reader import read_epub

from .sample_builder import build_epub2, build_epub3


@pytest.fixture
def epub3_path(tmp_path):
    """Caminho de um EPUB3 de exemplo."""
    return build_epub3(tmp_path / "book.epub")


@pytest.fixture
def epub2_path(tmp_path):
    """Caminho de um EPUB2 de exemplo."""
    return build_epub2(tmp_path / "book2.epub")


@pytest.fixture
def epub3(tmp_path):
    """Modelo Book de um EPUB3 de exemplo."""
    path = build_epub3(tmp_path / "book.epub")
    return read_epub(path)
