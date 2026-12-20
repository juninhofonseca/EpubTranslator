"""Glossário em CSV (termo_original, traducao, observacao).

O glossário mantém nomes próprios e termos técnicos consistentes na tradução.
Ele entra no prompt do modelo e sua versão entra na chave do cache.
"""

from __future__ import annotations

import csv
import hashlib
from pathlib import Path


class Glossary:
    """Glossário carregado de um CSV, com pares ``(original, tradução)``."""

    def __init__(self, entries: list[tuple[str, str]]) -> None:
        self.entries = entries
        self.version = self._compute_version(entries)

    def __len__(self) -> int:
        return len(self.entries)

    def __iter__(self):
        return iter(self.entries)

    @staticmethod
    def _compute_version(entries: list[tuple[str, str]]) -> str:
        payload = "\n".join(f"{a}\x1f{b}" for a, b in entries)
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]


def load_glossary(path: str | Path | None) -> Glossary:
    """Carrega um glossário CSV.

    O CSV deve ter cabeçalho ``termo_original,traducao,observacao`` (a coluna
    ``observacao`` é opcional e ignorada pela ferramenta).
    """
    if path is None:
        return Glossary([])

    path = Path(path)
    entries: list[tuple[str, str]] = []
    with open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            term = (row.get("termo_original") or "").strip()
            translation = (row.get("traducao") or "").strip()
            if term and translation:
                entries.append((term, translation))
    return Glossary(entries)
