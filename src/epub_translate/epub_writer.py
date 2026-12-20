"""Escrita de arquivos EPUB preservando os bytes originais.

O escritor copia todos os arquivos do modelo em memória e aplica, se houver, um
dicionário de substituições (arquivos que foram traduzidos/modificados). Isso
garante que recursos não tocados (imagens, fontes, CSS, JS) sejam reproduzidos
byte a byte.
"""

from __future__ import annotations

import zipfile
from pathlib import Path

from .epub_reader import Book

_MIMETYPE = "mimetype"
_MIMETYPE_CONTENT = b"application/epub+zip"


def write_epub(book: Book, output: str | Path, overrides: dict[str, bytes] | None = None) -> None:
    """Grava ``book`` em ``output``.

    Args:
        book: Modelo em memória do EPUB.
        output: Caminho de destino (será sobrescrito).
        overrides: Mapa ``{nome_do_arquivo: bytes}`` de arquivos modificados.
    """
    overrides = overrides or {}
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as zf:
        # O mimetype deve ser o primeiro arquivo e ficar sem compressão.
        if _MIMETYPE in book.files:
            zf.writestr(_MIMETYPE, _MIMETYPE_CONTENT, compress_type=zipfile.ZIP_STORED)

        for name, data in book.files.items():
            if name == _MIMETYPE:
                continue
            if name in overrides:
                data = overrides[name]
            zf.writestr(name, data)
