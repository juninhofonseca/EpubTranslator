"""Fase 5: glossário CSV e modo bilíngue."""

from __future__ import annotations

from epub_translate.glossary import Glossary, load_glossary
from epub_translate.translator import build_system_prompt


def test_load_glossary_from_csv(tmp_path):
    path = tmp_path / "glossario.csv"
    path.write_text(
        "termo_original,traducao,observacao\nAlice,Alice,nome\nWonderland,País das Maravilhas,\n",
        encoding="utf-8",
    )
    glossary = load_glossary(path)
    assert list(glossary) == [("Alice", "Alice"), ("Wonderland", "País das Maravilhas")]


def test_load_glossary_handles_bom(tmp_path):
    path = tmp_path / "g.csv"
    path.write_text("termo_original,traducao\nAlice,Alice\n", encoding="utf-8-sig")
    glossary = load_glossary(path)
    assert list(glossary) == [("Alice", "Alice")]


def test_empty_glossary_when_none():
    glossary = load_glossary(None)
    assert len(glossary) == 0


def test_glossary_version_changes_with_content():
    g1 = Glossary([("Alice", "Alice")])
    g2 = Glossary([("Alice", "Alicia")])
    g3 = Glossary([("Alice", "Alice")])
    assert g1.version != g2.version
    assert g1.version == g3.version


def test_glossary_enters_system_prompt():
    prompt = build_system_prompt(
        from_lang="en",
        to_lang="pt-BR",
        glossary_entries=[
            ("White Rabbit", "Coelho Branco"),
            ("daisy-chain", "corrente de margaridas"),
        ],
    )
    assert "White Rabbit -> Coelho Branco" in prompt
    assert "daisy-chain -> corrente de margaridas" in prompt
