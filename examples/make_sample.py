"""Regenera o EPUB de exemplo ``livro_teste.epub``.

Uso::

    python examples/make_sample.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tests.sample_builder import build_epub3  # noqa: E402

if __name__ == "__main__":
    out = Path(__file__).resolve().parent / "livro_teste.epub"
    build_epub3(out)
    print(f"Gerado: {out}")
