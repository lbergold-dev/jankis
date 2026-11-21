"""Settings are read from the environment; the app refuses to start with missing or invalid values."""

from pathlib import Path

import pytest

from agents_brain.config import ConfigError, Mode, load_settings

SERVER_VALUES = {
    "PUBLIC_URL": "https://brain.example.ts.net",
    "GITHUB_CLIENT_ID": "id",
    "GITHUB_CLIENT_SECRET": "secret",
    "OWNER_GITHUB_ID": "1000",
    "JWT_SIGNING_KEY": "key",
}
ALL_KEYS = ["MODE", "PORT", "VAULT_PATH", *SERVER_VALUES]


@pytest.fixture
def clean_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """Only an existing vault folder is set; returns a path with no .env file."""
    for key in ALL_KEYS:
        monkeypatch.delenv(key, raising=False)
    vault = tmp_path / "vault"
    vault.mkdir()
    monkeypatch.setenv("VAULT_PATH", str(vault))
    return tmp_path / "missing.env"


def test_defaults_to_local_mode_without_login(clean_env: Path) -> None:
    settings = load_settings(clean_env)
    assert settings.mode is Mode.LOCAL
    assert settings.port == 8000
    assert settings.vault_path.name == "vault"
    assert settings.github is None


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


def test_server_mode_without_secrets_refuses_to_start(
    clean_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MODE", "server")
    with pytest.raises(ConfigError, match="PUBLIC_URL"):
        load_settings(clean_env)


def test_unknown_mode_is_rejected(clean_env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MODE", "public")
    with pytest.raises(ConfigError, match="MODE"):
        load_settings(clean_env)


def test_missing_vault_path_is_rejected(
    clean_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("VAULT_PATH")
    with pytest.raises(ConfigError, match="VAULT_PATH"):
        load_settings(clean_env)


def test_vault_path_must_exist(
    clean_env: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("VAULT_PATH", str(tmp_path / "does-not-exist"))
    with pytest.raises(ConfigError, match="existing folder"):
        load_settings(clean_env)
