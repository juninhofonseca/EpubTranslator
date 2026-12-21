"""Fase 6: interface de linha de comando."""

from __future__ import annotations

from epub_translate import cli


def test_cli_dry_run_does_not_call_api(tmp_path, epub3_path, monkeypatch, capsys):
    from epub_translate import pipeline

    class SpyProvider:
        name = "ollama"

        def __init__(self, **kwargs):
            self.calls = 0

        def estimate_tokens(self, text):
            return max(1, len(text) // 4)

        def estimate_cost(self, i, o):
            return 0.0

        def list_models(self):
            raise AssertionError("não deve chamar a API no dry-run")

        def translate_batch(self, segments, system_prompt):
            self.calls += 1
            raise AssertionError("não deve chamar a API no dry-run")

        @property
        def tokens_used(self):
            return 0

    monkeypatch.setattr(pipeline, "_create_provider", lambda cfg, from_lang: SpyProvider())
    rc = cli.main([str(epub3_path), "--dry-run", "--provider", "ollama", "--model", "qwen3.5:4b"])
    assert rc == 0
    capsys.readouterr()


def test_cli_help():
    try:
        cli.main(["--help"])
    except SystemExit as exc:
        assert exc.code == 0
    else:  # pragma: no cover
        raise AssertionError("--help deveria encerrar com SystemExit(0)")


def test_cli_missing_input(tmp_path, capsys):
    missing = tmp_path / "nao_existe.epub"
    rc = cli.main([str(missing), "--dry-run"])
    assert rc == 1
    assert "não encontrado" in capsys.readouterr().err


def test_cli_deepseek_requires_key(tmp_path, epub3_path, capsys, monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    rc = cli.main([str(epub3_path), "--provider", "deepseek", "--dry-run"])
    assert rc == 1
    assert "DEEPSEEK_API_KEY" in capsys.readouterr().err
