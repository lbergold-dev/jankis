"""Configuration: loads settings from .env and decides between server and local mode."""

import os
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from dotenv import load_dotenv

LOCALHOST = "127.0.0.1"


class ConfigError(Exception):
    """Raised when a required setting is missing or invalid."""


class Mode(StrEnum):
    """How the server is exposed."""

    LOCAL = "local"  # only reachable on this machine, no login
    SERVER = "server"  # public via Tailscale Funnel, GitHub login required


@dataclass(frozen=True)
class GitHubAuthSettings:
    """Everything needed for the GitHub login in server mode."""

    public_url: str
    client_id: str
    client_secret: str
    owner_github_id: str
    jwt_signing_key: str


@dataclass(frozen=True)
class Settings:
    """All settings of the app. `github` is only set in server mode."""

    mode: Mode
    port: int
    vault_path: Path
    github: GitHubAuthSettings | None


def load_settings(env_file: Path | None = None) -> Settings:
    """Read settings from the environment (and the .env file, if present)."""
    load_dotenv(env_file)

    mode = _read_mode()
    port = _read_port()
    vault_path = _read_vault_path()
    github = _read_github_settings() if mode is Mode.SERVER else None

    return Settings(mode=mode, port=port, vault_path=vault_path, github=github)


def _read_mode() -> Mode:
    value = os.getenv("MODE", Mode.LOCAL.value)
    try:
        return Mode(value)
    except ValueError:
        raise ConfigError(f"MODE must be 'local' or 'server', got '{value}'") from None


def _read_port() -> int:
    value = os.getenv("PORT", "8000")
    if not value.isdigit():
        raise ConfigError(f"PORT must be a number, got '{value}'")
    return int(value)


def _read_vault_path() -> Path:
    vault_path = Path(_require("VAULT_PATH")).expanduser()
    if not vault_path.is_dir():
        raise ConfigError(f"VAULT_PATH must be an existing folder, got '{vault_path}'")
    return vault_path.resolve()


def _read_github_settings() -> GitHubAuthSettings:
    return GitHubAuthSettings(
        public_url=_require("PUBLIC_URL", in_server_mode=True),
        client_id=_require("GITHUB_CLIENT_ID", in_server_mode=True),
        client_secret=_require("GITHUB_CLIENT_SECRET", in_server_mode=True),
        owner_github_id=_require("OWNER_GITHUB_ID", in_server_mode=True),
        jwt_signing_key=_require("JWT_SIGNING_KEY", in_server_mode=True),
    )


def _require(name: str, *, in_server_mode: bool = False) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        when = " in server mode" if in_server_mode else ""
        raise ConfigError(f"{name} is required{when} (set it in .env)")
    return value
