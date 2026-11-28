"""`jankis init` creates a vault from the packaged template and never overwrites anything."""

from pathlib import Path

import pytest

from jankis import cli
from jankis.config import Mode, Settings
from jankis.server import create_server
from jankis.template import InitError, create_vault
from mcp_helpers import call

TEMPLATE = Path(__file__).parent.parent / "src" / "jankis" / "vault_template"
START_FILES = sorted(path.name for path in TEMPLATE.iterdir())


def test_a_new_folder_gets_every_start_file(tmp_path: Path) -> None:
    vault = tmp_path / "new" / "vault"
    assert create_vault(vault) == START_FILES
    for name in START_FILES:
        assert (vault / name).read_text() == (TEMPLATE / name).read_text()


def test_an_empty_cloned_repository_is_fine(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    create_vault(tmp_path)
    assert (tmp_path / "AGENTS.md").is_file()


def test_a_folder_with_content_is_refused_and_left_alone(tmp_path: Path) -> None:
    (tmp_path / "AGENTS.md").write_text("my own rules")
    with pytest.raises(InitError, match="is not empty"):
        create_vault(tmp_path)
    assert [path.name for path in tmp_path.iterdir()] == ["AGENTS.md"]
    assert (tmp_path / "AGENTS.md").read_text() == "my own rules"


def test_the_new_vault_starts_a_server(tmp_path: Path) -> None:
    create_vault(tmp_path)
    settings = Settings(mode=Mode.LOCAL, port=8000, vault_path=tmp_path, github=None)
    header, notes = call(create_server(settings), "get_graph").split("\n", 1)
    assert "00-me" in notes
    assert "⚠" not in notes  # the header explains the marks; no note line may carry one


def test_the_command_names_the_next_step(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("sys.argv", ["jankis", "init", str(tmp_path / "vault")])
    cli.main()
    output = capsys.readouterr().out
    assert "Created a vault" in output
    assert f"VAULT_PATH={(tmp_path / 'vault').resolve()}" in output


def test_the_command_fails_visibly(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "note.md").write_text("x")
    monkeypatch.setattr("sys.argv", ["jankis", "init", str(tmp_path)])
    with pytest.raises(SystemExit, match="is not empty"):
        cli.main()
