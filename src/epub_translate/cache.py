"""Cache de traduções e estado de progresso em SQLite.

A chave do cache é um hash de:

    texto original + idioma de origem + idioma de destino + provedor + modelo
    + versão do prompt + versão do glossário

Assim, mudanças em qualquer um desses componentes invalidam o cache.

O cache é usado por múltiplas threads (a tradução é concorrente), então todas as
operações são serializadas por um lock e a conexão usa ``check_same_thread=False``.
"""

from __future__ import annotations

import hashlib
import sqlite3
import threading
from pathlib import Path


class TranslationCache:
    """Cache em SQLite com tabela de progresso por capítulo."""

    def __init__(
        self,
        path: str | Path,
        *,
        from_lang: str,
        to_lang: str,
        provider: str,
        model: str,
        prompt_version: str = "1",
        glossary_version: str = "",
    ) -> None:
        self._conn = sqlite3.connect(str(path), check_same_thread=False)
        self._lock = threading.Lock()
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS translations (key TEXT PRIMARY KEY, translated TEXT NOT NULL)"
        )
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS progress (chapter TEXT PRIMARY KEY, status TEXT NOT NULL)"
        )
        self._conn.commit()
        self._components = (
            from_lang,
            to_lang,
            provider,
            model,
            prompt_version,
            glossary_version,
        )

    def _key(self, text: str) -> str:
        payload = "\x1f".join([text, *self._components])
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def get(self, text: str) -> str | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT translated FROM translations WHERE key = ?", (self._key(text),)
            ).fetchone()
        return row[0] if row else None

    def put(self, text: str, translated: str) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO translations (key, translated) VALUES (?, ?)",
                (self._key(text), translated),
            )
            self._conn.commit()

    def put_many(self, pairs: list[tuple[str, str]]) -> None:
        with self._lock:
            self._conn.executemany(
                "INSERT OR REPLACE INTO translations (key, translated) VALUES (?, ?)",
                [(self._key(t), tr) for t, tr in pairs],
            )
            self._conn.commit()

    def set_chapter_status(self, chapter: str, status: str) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO progress (chapter, status) VALUES (?, ?)",
                (chapter, status),
            )
            self._conn.commit()

    def get_chapter_status(self, chapter: str) -> str | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT status FROM progress WHERE chapter = ?", (chapter,)
            ).fetchone()
        return row[0] if row else None

    def mark_chapter_done(self, chapter: str) -> None:
        self.set_chapter_status(chapter, "done")

    def is_chapter_done(self, chapter: str) -> bool:
        return self.get_chapter_status(chapter) == "done"

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def __enter__(self) -> TranslationCache:
        return self

    def __exit__(self, *exc) -> None:
        self.close()


def load_progress(path: str | Path) -> dict[str, str]:
    """Lê a tabela de progresso sem criar o cache completo (para retomada)."""
    path = Path(path)
    if not path.exists():
        return {}
    conn = sqlite3.connect(str(path))
    try:
        rows = conn.execute("SELECT chapter, status FROM progress").fetchall()
    except sqlite3.DatabaseError:
        return {}
    finally:
        conn.close()
    return {chapter: status for chapter, status in rows}
