"""Relatório de falhas e resumo da execução."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass
class RunReport:
    """Dados do relatório final de uma execução."""

    input: str = ""
    output: str = ""
    provider: str = ""
    model: str = ""
    from_lang: str = ""
    to_lang: str = ""
    chapters_processed: int = 0
    segments: int = 0
    chars: int = 0
    translated: int = 0
    from_cache: int = 0
    failed: int = 0
    tokens_used: int = 0
    cost_usd: float = 0.0
    elapsed: float = 0.0
    dry_run: bool = False
    failures: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)

    def write_json(self, path: str | Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")

    def write_markdown(self, path: str | Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        lines = [
            "# Relatório de tradução",
            "",
            f"- Entrada: `{self.input}`",
            f"- Saída: `{self.output}`",
            f"- Provedor: {self.provider} ({self.model})",
            f"- Idioma: {self.from_lang} → {self.to_lang}",
            f"- Capítulos processados: {self.chapters_processed}",
            f"- Segmentos: {self.segments}",
            f"- Traduzidos: {self.translated}",
            f"- Do cache: {self.from_cache}",
            f"- Falhas: {self.failed}",
            f"- Tokens usados: {self.tokens_used}",
            f"- Custo estimado: US$ {self.cost_usd:.4f}",
            f"- Tempo total: {self.elapsed:.1f}s",
        ]
        if self.failures:
            lines += ["", "## Falhas", ""]
            for f in self.failures:
                lines.append(
                    f"- capítulo `{f.get('chapter') or '-'}` / segmento `{f.get('segment_id')}`: "
                    f"{f.get('reason')} — `{f.get('source', '')}`"
                )
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
