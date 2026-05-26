import pytest

from src.cli.main import cli


def test_cli_rejects_unsupported_output_mode(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["ao", "--output", "xml", "status"])

    with pytest.raises(SystemExit) as exc_info:
        cli()

    assert exc_info.value.code == 2
    assert "invalid choice: 'xml'" in capsys.readouterr().err


def test_cli_accepts_supported_output_mode(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["ao", "--output", "json", "status"])

    cli()

    assert "Checking agent status..." in capsys.readouterr().out
