"""Settings are read from the environment; the app refuses to start with missing or bad values."""

from pathlib import Path

import pytest

from jankis.config import ConfigError, Mode, load_settings

SERVER_VALUES = {
    "PUBLIC_URL": "https://jankis.example.ts.net",
    "GITHUB_CLIENT_ID": "id",
    "GITHUB_CLIENT_SECRET": "secret",
    "OWNER_GITHUB_ID": "1000",
    "JWT_SIGNING_KEY": "test-signing-key-that-is-long-enough-for-tests",
    "ALLOWED_CLIENTS": "claude",
}
ALL_KEYS = [
    "MODE",
    "PORT",
    "VAULT_PATH",
    "STALE_AFTER_DAYS",
    "GIT_BACKUP",
    "EXTRA_REDIRECT_URIS",
    *SERVER_VALUES,
]
CLAUDE_CALLBACK = "https://claude.ai/api/mcp/auth_callback"


@pytest.fixture
def clean_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """Only local mode and an existing vault folder are set; returns a path with no .env file."""
    for key in ALL_KEYS:
        monkeypatch.delenv(key, raising=False)
    vault = tmp_path / "vault"
    vault.mkdir()
    monkeypatch.setenv("MODE", "local")
    monkeypatch.setenv("VAULT_PATH", str(vault))
    return tmp_path / "missing.env"


def test_local_mode_has_no_login_and_sensible_defaults(clean_env: Path) -> None:
    settings = load_settings(clean_env)
    assert settings.mode is Mode.LOCAL
    assert settings.port == 8000
    assert settings.vault_path.name == "vault"
    assert settings.github is None
    assert settings.stale_after_days == 120


def test_missing_mode_is_rejected(clean_env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Without MODE, a server whose settings lost that line would run without any login."""
    monkeypatch.delenv("MODE")
    for key, value in SERVER_VALUES.items():
        monkeypatch.setenv(key, value)
    with pytest.raises(ConfigError, match="MODE is required"):
        load_settings(clean_env)


def test_the_env_file_of_the_current_folder_is_used(
    clean_env: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An installed jankis lives in uv's cache, so it must look where it is started."""
    # Registered first, so the values the .env file sets are removed again after the test.
    monkeypatch.setenv("STALE_AFTER_DAYS", "")
    monkeypatch.delenv("STALE_AFTER_DAYS")
    monkeypatch.delenv("VAULT_PATH")
    (tmp_path / ".env").write_text(f"VAULT_PATH={tmp_path / 'vault'}\nSTALE_AFTER_DAYS=30\n")
    started_in = tmp_path / "sub"
    started_in.mkdir()
    monkeypatch.chdir(started_in)  # a parent folder's .env counts too
    settings = load_settings()
    assert settings.vault_path.name == "vault"
    assert settings.stale_after_days == 30


def test_server_mode_reads_github_settings(
    clean_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MODE", "server")
    for key, value in SERVER_VALUES.items():
        monkeypatch.setenv(key, value)

    settings = load_settings(clean_env)

    assert settings.mode is Mode.SERVER
    assert settings.github is not None
    assert settings.github.owner_github_id == "1000"


@pytest.fixture
def server_env(clean_env: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Server mode with all values set; tests change single values."""
    monkeypatch.setenv("MODE", "server")
    for key, value in SERVER_VALUES.items():
        monkeypatch.setenv(key, value)
    return clean_env


def allowed_uris(env_file: Path) -> tuple[str, ...]:
    settings = load_settings(env_file)
    assert settings.github is not None
    return settings.github.allowed_redirect_uris


def test_allowed_clients_become_redirect_uri_patterns(
    server_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ALLOWED_CLIENTS", " Claude , chatgpt ")
    uris = allowed_uris(server_env)
    assert CLAUDE_CALLBACK in uris
    assert "https://chatgpt.com/connector_platform_oauth_redirect" in uris


def test_no_clients_at_all_refuses_to_start(
    server_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An empty list would let every client in, so the server must not start."""
    monkeypatch.setenv("ALLOWED_CLIENTS", "")
    with pytest.raises(ConfigError, match="ALLOWED_CLIENTS is required"):
        load_settings(server_env)


def test_unknown_client_name_is_rejected_with_the_known_ones(
    server_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ALLOWED_CLIENTS", "claude,grokk")
    with pytest.raises(ConfigError, match="grokk.*Known: claude"):
        load_settings(server_env)


def test_extra_uris_are_added_and_work_without_presets(
    server_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ALLOWED_CLIENTS", "")
    monkeypatch.setenv(
        "EXTRA_REDIRECT_URIS", "https://grok.example.com/callback, http://localhost:9000/cb"
    )
    assert allowed_uris(server_env) == (
        "https://grok.example.com/callback",
        "http://localhost:9000/cb",
    )


@pytest.mark.parametrize(
    "uri",
    [
        "https://*.example.com/callback",  # wildcard
        "http://example.com/callback",  # plain http outside the own machine
        "callback",  # not an address
        "javascript:alert(1)",
    ],
)
def test_unsafe_extra_uris_refuse_to_start(
    server_env: Path, monkeypatch: pytest.MonkeyPatch, uri: str
) -> None:
    monkeypatch.setenv("EXTRA_REDIRECT_URIS", uri)
    with pytest.raises(ConfigError, match="EXTRA_REDIRECT_URIS"):
        load_settings(server_env)


def test_server_mode_without_secrets_refuses_to_start(
    clean_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MODE", "server")
    with pytest.raises(ConfigError, match="PUBLIC_URL"):
        load_settings(clean_env)


@pytest.mark.parametrize(
    ("key", "value", "message"),
    [
        ("PUBLIC_URL", "http://jankis.example.ts.net", "https://"),
        ("OWNER_GITHUB_ID", "octocat", "numeric GitHub user ID"),
        ("JWT_SIGNING_KEY", "short-key", "at least 32 characters"),
    ],
)
def test_weak_server_settings_refuse_to_start(
    server_env: Path, monkeypatch: pytest.MonkeyPatch, key: str, value: str, message: str
) -> None:
    monkeypatch.setenv(key, value)
    with pytest.raises(ConfigError, match=message) as error:
        load_settings(server_env)
    assert "short-key" not in str(error.value)  # a key is never repeated


def test_unknown_mode_is_rejected(clean_env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MODE", "public")
    with pytest.raises(ConfigError, match="MODE"):
        load_settings(clean_env)


def test_missing_vault_path_is_rejected(clean_env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("VAULT_PATH")
    with pytest.raises(ConfigError, match="VAULT_PATH"):
        load_settings(clean_env)


def test_vault_path_must_exist(
    clean_env: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("VAULT_PATH", str(tmp_path / "does-not-exist"))
    with pytest.raises(ConfigError, match="existing folder"):
        load_settings(clean_env)


def test_stale_after_days_can_be_changed(clean_env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STALE_AFTER_DAYS", "30")
    assert load_settings(clean_env).stale_after_days == 30


@pytest.mark.parametrize("value", ["0", "-5", "soon"])
def test_bad_stale_after_days_is_rejected(
    clean_env: Path, monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv("STALE_AFTER_DAYS", value)
    with pytest.raises(ConfigError, match="STALE_AFTER_DAYS"):
        load_settings(clean_env)
