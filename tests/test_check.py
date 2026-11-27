"""`jankis check` finds what is missing or broken, changes nothing and reports it clearly.

Everything happens in throwaway folders; a bare local repository plays GitHub and a tiny local
web server plays the Jankis address. No real network.
"""

import socket
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from git_helpers import git, isolate_git, make_remote, make_vault
from jankis import check, cli
from jankis.agent_texts import CLIENT_TEXT_LIMIT
from jankis.backup import back_up
from jankis.check import Status, run_checks
from jankis.clients import redirect_uri_patterns
from jankis.config import GitHubAuthSettings, Mode, Settings
from jankis.server import create_server

NOW = datetime(2026, 11, 27, 12, 0)
PUBLIC_URL = "https://jankis.example.ts.net"


@pytest.fixture(autouse=True)
def isolated_git(monkeypatch: pytest.MonkeyPatch) -> None:
    isolate_git(monkeypatch)


@pytest.fixture
def remote(tmp_path: Path) -> Path:
    return make_remote(tmp_path)


@pytest.fixture
def vault(tmp_path: Path, remote: Path) -> Path:
    return make_vault(tmp_path, remote)


def answering_with(status: int) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(status)
            self.end_headers()

        def log_message(self, *_: object) -> None:
            pass

    return Handler


@contextmanager
def web_server_answering(status: int) -> Iterator[int]:
    """A local web server that answers every request with this status; yields its port."""
    web_server = HTTPServer(("127.0.0.1", 0), answering_with(status))
    # A short poll interval, so stopping it takes milliseconds instead of half a second.
    threading.Thread(target=web_server.serve_forever, args=(0.01,), daemon=True).start()
    try:
        yield web_server.server_port
    finally:
        web_server.shutdown()
        web_server.server_close()


@pytest.fixture
def running_server() -> Iterator[int]:
    """Answers like a running Jankis in local mode (406: a plain GET is no MCP request)."""
    with web_server_answering(406) as port:
        yield port


def free_port() -> int:
    """A port where nothing listens."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


@pytest.fixture
def configured(vault: Path, running_server: int, monkeypatch: pytest.MonkeyPatch):
    """Local mode with a running server; settings only from these values, not from a .env file."""
    monkeypatch.setattr("jankis.config.load_dotenv", lambda _: None)
    monkeypatch.setenv("MODE", "local")
    monkeypatch.setenv("VAULT_PATH", str(vault))
    monkeypatch.setenv("PORT", str(running_server))
    monkeypatch.delenv("GIT_BACKUP", raising=False)
    return monkeypatch


@pytest.fixture
def server_mode(configured: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    values = {
        "MODE": "server",
        "PUBLIC_URL": PUBLIC_URL,
        "GITHUB_CLIENT_ID": "test-client-id",
        "GITHUB_CLIENT_SECRET": "test-client-secret",
        "OWNER_GITHUB_ID": "1000",
        "JWT_SIGNING_KEY": "test-signing-key-that-is-long-enough-for-tests",
        "ALLOWED_CLIENTS": "claude,chatgpt",
    }
    for name, value in values.items():
        configured.setenv(name, value)
    return configured


def result(name: str) -> check.Result:
    return next(result for result in run_checks(NOW) if result.name == name)


# --- Settings and vault ---------------------------------------------------------------------


def test_a_complete_local_setup_passes(configured: pytest.MonkeyPatch) -> None:
    results = run_checks(NOW)
    assert [result.status for result in results] == [Status.OK] * 4
    assert check.report(results).endswith("All checks passed.")


def test_bad_settings_are_the_only_line(configured: pytest.MonkeyPatch) -> None:
    configured.setenv("MODE", "cloud")
    results = run_checks(NOW)
    assert [(result.status, result.name) for result in results] == [(Status.FAIL, "settings")]
    assert "MODE must be 'local' or 'server'" in results[0].message


def test_a_missing_agents_file_fails(configured: pytest.MonkeyPatch, vault: Path) -> None:
    (vault / "AGENTS.md").unlink()
    assert result("vault").status is Status.FAIL
    assert "AGENTS.md is missing" in result("vault").message


def test_a_long_agents_file_only_warns(configured: pytest.MonkeyPatch, vault: Path) -> None:
    (vault / "AGENTS.md").write_text("x" * (CLIENT_TEXT_LIMIT + 1))
    vault_result = result("vault")
    assert vault_result.status is Status.WARN
    assert "2,049 of 2,048 characters" in vault_result.message
    assert check.all_passed(run_checks(NOW))


def test_server_mode_names_the_allowed_clients(server_mode: pytest.MonkeyPatch) -> None:
    server_mode.setattr(check, "_http_status", lambda _: 401)
    assert result("settings").message == "server mode, clients: claude, chatgpt"


# --- Backup -------------------------------------------------------------------------------------


def test_backup_off_needs_nothing(configured: pytest.MonkeyPatch, vault: Path) -> None:
    git(vault, "remote", "remove", "origin")
    assert result("backup").status is Status.OK
    assert "off" in result("backup").message


def test_backup_on_with_a_recent_success_passes(
    configured: pytest.MonkeyPatch, vault: Path
) -> None:
    configured.setenv("GIT_BACKUP", "on")
    back_up(vault, NOW - timedelta(hours=2))
    backup = result("backup")
    assert backup.status is Status.OK
    assert backup.message == "origin reachable, last success 2026-11-27 10:00"


def test_backup_on_before_the_first_success_warns(configured: pytest.MonkeyPatch) -> None:
    configured.setenv("GIT_BACKUP", "on")
    backup = result("backup")
    assert backup.status is Status.WARN
    assert "no successful backup yet" in backup.message


def test_an_unreachable_remote_fails(
    configured: pytest.MonkeyPatch, vault: Path, tmp_path: Path
) -> None:
    configured.setenv("GIT_BACKUP", "on")
    git(vault, "remote", "set-url", "origin", str(tmp_path / "gone.git"))
    backup = result("backup")
    assert backup.status is Status.FAIL
    assert "ls-remote failed" in backup.message


def test_a_vault_without_remote_fails(configured: pytest.MonkeyPatch, vault: Path) -> None:
    configured.setenv("GIT_BACKUP", "on")
    git(vault, "remote", "remove", "origin")
    assert "no Git remote called 'origin'" in result("backup").message


# --- Address ------------------------------------------------------------------------------------


def test_local_mode_fails_when_the_server_is_not_running(configured: pytest.MonkeyPatch) -> None:
    configured.setenv("PORT", str(free_port()))
    address = result("address")
    assert address.status is Status.FAIL
    assert "start it with `jankis`" in address.message


@pytest.mark.parametrize(
    ("status", "expected", "words"),
    [
        (401, Status.OK, "login required"),
        (200, Status.FAIL, "WITHOUT a login"),
        (404, Status.FAIL, "check PUBLIC_URL"),
        (None, Status.FAIL, "does not answer"),
    ],
)
def test_server_mode_needs_an_address_that_asks_for_a_login(
    server_mode: pytest.MonkeyPatch, status: int | None, expected: Status, words: str
) -> None:
    server_mode.setattr(check, "_http_status", lambda _: status)
    address = result("address")
    assert address.status is expected
    assert words in address.message
    assert address.message.startswith(f"{PUBLIC_URL}/mcp")


def test_the_public_address_must_use_https(server_mode: pytest.MonkeyPatch) -> None:
    server_mode.setenv("PUBLIC_URL", "http://jankis.example.ts.net")
    assert result("address").message == "PUBLIC_URL must start with https://"


@pytest.mark.parametrize("status", [401, 404, 406])
def test_the_http_status_is_read_from_the_answer(status: int) -> None:
    with web_server_answering(status) as port:
        assert check._http_status(f"http://127.0.0.1:{port}/mcp") == status


def test_the_real_server_asks_for_a_login_on_the_checked_path(vault: Path) -> None:
    """What the address check relies on: Jankis answers 401 there without a login."""
    github = GitHubAuthSettings(
        public_url=PUBLIC_URL,
        client_id="test-client-id",
        client_secret="test-client-secret",
        owner_github_id="1000",
        jwt_signing_key="test-signing-key-that-is-long-enough-for-tests",
        allowed_redirect_uris=tuple(redirect_uri_patterns(["claude"])),
    )
    settings = Settings(mode=Mode.SERVER, port=8000, vault_path=vault, github=github)
    client = TestClient(create_server(settings).http_app(), base_url=PUBLIC_URL)
    assert client.get(check.MCP_PATH).status_code == 401


# --- Command ------------------------------------------------------------------------------------


def test_the_command_prints_one_line_per_check(
    configured: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    configured.setattr("sys.argv", ["jankis", "check"])
    cli.main()
    lines = capsys.readouterr().out.splitlines()
    assert [line.split()[:2] for line in lines[:4]] == [
        ["ok", "settings"],
        ["ok", "vault"],
        ["ok", "backup"],
        ["ok", "address"],
    ]
    assert lines[4] == "All checks passed."
    assert all(line.isascii() for line in lines)


def test_the_command_exits_with_1_when_a_check_fails(
    configured: pytest.MonkeyPatch, vault: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    configured.setattr("sys.argv", ["jankis", "check"])
    (vault / "AGENTS.md").unlink()
    with pytest.raises(SystemExit) as stopped:
        cli.main()
    assert stopped.value.code == 1
    assert capsys.readouterr().out.splitlines()[-1] == "1 of 4 checks failed."


def test_the_check_changes_nothing(configured: pytest.MonkeyPatch, vault: Path) -> None:
    before = sorted(path.relative_to(vault) for path in vault.rglob("*"))
    configured.setenv("GIT_BACKUP", "on")
    run_checks(NOW)
    assert sorted(path.relative_to(vault) for path in vault.rglob("*")) == before
