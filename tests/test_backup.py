"""The backup commits and pushes the vault, never overwrites anything, and failures get noticed.

Everything happens in throwaway folders; a bare local repository plays GitHub.
"""

import os
import subprocess
import threading
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from jankis import cli, server
from jankis.backup import BackupError, back_up, backup_warning
from jankis.config import ConfigError, Mode, Settings, load_settings
from jankis.server import create_server
from mcp_helpers import call

NOW = datetime(2026, 11, 24, 14, 0)


@pytest.fixture(autouse=True)
def isolated_git(monkeypatch: pytest.MonkeyPatch) -> None:
    """No settings, logins or repositories of the person running the tests."""
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for role in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{role}_NAME", "Test")
        monkeypatch.setenv(f"GIT_{role}_EMAIL", "test@example.com")


def git(folder: Path, *arguments: str) -> str:
    result = subprocess.run(
        ["git", *arguments], cwd=folder, capture_output=True, text=True, check=True
    )
    return result.stdout.strip()


@pytest.fixture
def remote(tmp_path: Path) -> Path:
    remote = tmp_path / "remote.git"
    git(tmp_path, "init", "--quiet", "--bare", "--initial-branch=main", str(remote))
    return remote


@pytest.fixture
def vault(tmp_path: Path, remote: Path) -> Path:
    vault = tmp_path / "vault"
    git(tmp_path, "clone", "--quiet", str(remote), str(vault))
    (vault / "AGENTS.md").write_text("# Rules\n")
    return vault


def messages(repository: Path) -> list[str]:
    return git(repository, "log", "--format=%s", "main").splitlines()


# --- Backing up ---------------------------------------------------------------------------------


def test_changes_are_committed_and_pushed(vault: Path, remote: Path) -> None:
    assert back_up(vault, NOW) == "Backed up the changes."
    assert messages(remote) == ["backup: 2026-11-24 14:00"]
    assert git(remote, "show", "main:AGENTS.md") == "# Rules"


def test_deleted_notes_are_backed_up_too(vault: Path, remote: Path) -> None:
    back_up(vault, NOW)
    (vault / "AGENTS.md").unlink()
    (vault / "other.md").write_text("# Other\n")
    back_up(vault, NOW)
    assert git(remote, "ls-tree", "--name-only", "main") == "other.md"


def test_without_changes_there_is_no_empty_commit(vault: Path, remote: Path) -> None:
    back_up(vault, NOW)
    assert back_up(vault, NOW) == "Nothing new to back up."
    assert len(messages(remote)) == 1


def test_a_failed_push_is_delivered_by_the_next_run(vault: Path, remote: Path) -> None:
    offline = remote.rename(remote.with_name("offline.git"))
    with pytest.raises(BackupError, match="git push failed"):
        back_up(vault, NOW)
    offline.rename(remote)

    assert back_up(vault, NOW) == "Nothing new to back up."
    assert messages(remote) == ["backup: 2026-11-24 14:00"]


def test_commits_of_others_are_never_overwritten(vault: Path, remote: Path, tmp_path: Path) -> None:
    back_up(vault, NOW)
    git(tmp_path, "clone", "--quiet", str(remote), "other")
    git(tmp_path / "other", "commit", "--quiet", "--allow-empty", "-m", "edited elsewhere")
    git(tmp_path / "other", "push", "--quiet")

    (vault / "new.md").write_text("# New\n")
    with pytest.raises(BackupError, match="git push failed"):
        back_up(vault, NOW)
    assert messages(remote)[0] == "edited elsewhere"
    assert (vault / "new.md").read_text() == "# New\n"


# --- Clear errors -------------------------------------------------------------------------------


def test_a_vault_inside_another_repository_is_not_backed_up_there(vault: Path) -> None:
    inner = vault / "inner"
    inner.mkdir()
    with pytest.raises(BackupError, match="not a Git repository"):
        back_up(inner, NOW)


def test_a_vault_without_remote_is_rejected(vault: Path) -> None:
    git(vault, "remote", "remove", "origin")
    with pytest.raises(BackupError, match="no Git remote called 'origin'"):
        back_up(vault, NOW)


def test_missing_git_is_reported(vault: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", "")
    with pytest.raises(BackupError, match="Git is not installed"):
        back_up(vault, NOW)


class AsksForPassword(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="test"')
        self.end_headers()

    def log_message(self, *_: object) -> None:
        pass


def test_it_fails_instead_of_waiting_for_a_password(vault: Path) -> None:
    web_server = HTTPServer(("127.0.0.1", 0), AsksForPassword)
    threading.Thread(target=web_server.serve_forever, daemon=True).start()
    git(vault, "remote", "set-url", "origin", f"http://127.0.0.1:{web_server.server_port}/x.git")
    try:
        with pytest.raises(BackupError, match="git push failed"):
            back_up(vault, NOW)
    finally:
        web_server.shutdown()
        web_server.server_close()


# --- The warning for the agents -----------------------------------------------------------------


def test_no_warning_up_to_two_days_after_a_success(vault: Path) -> None:
    back_up(vault, NOW)
    assert backup_warning(vault, NOW + timedelta(days=2)) == ""


def test_warning_after_more_than_two_days(vault: Path) -> None:
    back_up(vault, NOW)
    assert (
        backup_warning(vault, NOW + timedelta(days=4))
        == "⚠ backup: last success 2026-11-24 (4 days ago)"
    )


def test_warning_before_the_first_success(vault: Path) -> None:
    assert backup_warning(vault, NOW) == "⚠ backup: no successful backup yet"


def test_a_failure_does_not_count_as_success(vault: Path, remote: Path) -> None:
    back_up(vault, NOW)
    remote.rename(remote.with_name("offline.git"))
    with pytest.raises(BackupError):
        back_up(vault, NOW + timedelta(days=3))
    assert "last success 2026-11-24" in backup_warning(vault, NOW + timedelta(days=3))


def test_a_run_without_changes_counts_as_success(vault: Path) -> None:
    back_up(vault, NOW)
    back_up(vault, NOW + timedelta(days=3))
    assert backup_warning(vault, NOW + timedelta(days=4)) == ""


@pytest.mark.parametrize(("git_backup", "warned"), [(True, True), (False, False)])
def test_the_map_warns_only_when_the_backup_is_on(
    vault: Path, git_backup: bool, warned: bool
) -> None:
    settings = Settings(
        mode=Mode.LOCAL, port=8000, vault_path=vault, github=None, git_backup=git_backup
    )
    graph = call(create_server(settings), "get_graph")
    assert graph.startswith("⚠ backup: no successful backup yet\nnote | ") is warned
    assert ("⚠ backup" in graph) is warned


# --- Setting and command ------------------------------------------------------------------------


@pytest.fixture
def configured(vault: Path, monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    """Settings come only from these values, not from a real .env file."""
    monkeypatch.setattr("jankis.config.load_dotenv", lambda _: None)
    monkeypatch.setenv("MODE", "local")
    monkeypatch.setenv("VAULT_PATH", str(vault))
    monkeypatch.delenv("GIT_BACKUP", raising=False)
    monkeypatch.setattr("sys.argv", ["jankis", "backup"])
    return monkeypatch


def test_the_backup_is_off_by_default(
    configured: pytest.MonkeyPatch, remote: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cli.main()
    assert "Backup is off" in capsys.readouterr().out
    assert git(remote, "branch") == ""


def test_the_command_backs_up_when_switched_on(
    configured: pytest.MonkeyPatch, remote: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    configured.setenv("GIT_BACKUP", "on")
    cli.main()
    assert capsys.readouterr().out == "Backed up the changes.\n"
    assert len(messages(remote)) == 1


def test_the_command_fails_visibly(configured: pytest.MonkeyPatch, vault: Path) -> None:
    """The timer of the system sees a failed command, not a quiet success."""
    configured.setenv("GIT_BACKUP", "on")
    git(vault, "remote", "remove", "origin")
    with pytest.raises(SystemExit, match="Error: The vault has no Git remote"):
        cli.main()


def test_a_bad_setting_is_rejected(configured: pytest.MonkeyPatch) -> None:
    configured.setenv("GIT_BACKUP", "maybe")
    with pytest.raises(ConfigError, match="GIT_BACKUP must be 'on' or 'off'"):
        load_settings()


def test_without_a_command_the_server_starts(configured: pytest.MonkeyPatch) -> None:
    started: list[bool] = []
    configured.setattr("sys.argv", ["jankis"])
    configured.setattr(server, "main", lambda: started.append(True))
    cli.main()
    assert started == [True]
