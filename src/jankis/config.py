"""Configuration: loads settings from .env and decides between server and local mode."""

import os
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from urllib.parse import urlparse

from dotenv import find_dotenv, load_dotenv

from jankis.clients import CLIENT_PRESETS, redirect_uri_patterns

LOCALHOST = "127.0.0.1"
DEFAULT_STALE_AFTER_DAYS = 120
MIN_JWT_SIGNING_KEY_LENGTH = 32
_LOOPBACK_HOSTS = {"localhost", "127.0.0.1"}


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
    # Where a login result may be sent: patterns of the chosen client presets + extra exact URIs.
    allowed_redirect_uris: tuple[str, ...]
    # The preset names from ALLOWED_CLIENTS, only to show them (jankis check).
    allowed_clients: tuple[str, ...] = ()


@dataclass(frozen=True)
class Settings:
    """All settings of the app. `github` is only set in server mode."""

    mode: Mode
    port: int
    vault_path: Path
    github: GitHubAuthSettings | None
    stale_after_days: int = DEFAULT_STALE_AFTER_DAYS
    git_backup: bool = False


def load_settings(env_file: Path | None = None) -> Settings:
    """Read settings from the environment (and the .env file, if present)."""
    # Search from the current folder: by default python-dotenv searches from this file's folder,
    # which is somewhere in uv's cache when Jankis is installed as a package.
    load_dotenv(env_file or find_dotenv(usecwd=True))

    mode = _read_mode()
    port = _read_port()
    vault_path = _read_vault_path()
    github = _read_github_settings() if mode is Mode.SERVER else None

    return Settings(
        mode=mode,
        port=port,
        vault_path=vault_path,
        github=github,
        stale_after_days=_read_stale_after_days(),
        git_backup=_read_git_backup(),
    )


def _read_mode() -> Mode:
    # No default: a server whose MODE line got lost would otherwise run without any login.
    value = _require("MODE")
    try:
        return Mode(value)
    except ValueError:
        raise ConfigError(f"MODE must be 'local' or 'server', got '{value}'") from None


def _read_port() -> int:
    value = os.getenv("PORT", "8000")
    if not value.isdigit():
        raise ConfigError(f"PORT must be a number, got '{value}'")
    return int(value)


def _read_stale_after_days() -> int:
    value = os.getenv("STALE_AFTER_DAYS", str(DEFAULT_STALE_AFTER_DAYS))
    if not value.isdigit() or int(value) == 0:
        raise ConfigError(f"STALE_AFTER_DAYS must be a number of at least 1, got '{value}'")
    return int(value)


def _read_git_backup() -> bool:
    """Off unless switched on, so nothing is ever uploaded by accident."""
    value = os.getenv("GIT_BACKUP", "off").strip().lower()
    if value not in ("on", "off"):
        raise ConfigError(f"GIT_BACKUP must be 'on' or 'off', got '{value}'")
    return value == "on"


def _read_vault_path() -> Path:
    vault_path = Path(_require("VAULT_PATH")).expanduser()
    if not vault_path.is_dir():
        raise ConfigError(f"VAULT_PATH must be an existing folder, got '{vault_path}'")
    return vault_path.resolve()


def _read_github_settings() -> GitHubAuthSettings:
    client_names = _read_list("ALLOWED_CLIENTS", lowercase=True)
    return GitHubAuthSettings(
        public_url=_read_public_url(),
        client_id=_require("GITHUB_CLIENT_ID", in_server_mode=True),
        client_secret=_require("GITHUB_CLIENT_SECRET", in_server_mode=True),
        owner_github_id=_read_owner_github_id(),
        jwt_signing_key=_read_jwt_signing_key(),
        allowed_redirect_uris=_read_allowed_redirect_uris(client_names),
        allowed_clients=tuple(client_names),
    )


def _read_public_url() -> str:
    """Login results are sent to this address, so it must be encrypted."""
    url = _require("PUBLIC_URL", in_server_mode=True)
    if not url.startswith("https://"):
        raise ConfigError(f"PUBLIC_URL must start with https://, got '{url}'")
    return url


def _read_owner_github_id() -> str:
    """A username would start fine but let nobody in, so the mistake is caught here."""
    value = _require("OWNER_GITHUB_ID", in_server_mode=True)
    if not value.isdigit():
        raise ConfigError(
            "OWNER_GITHUB_ID must be your numeric GitHub user ID, not the username. "
            'Find it at https://api.github.com/users/<your-username> ("id").'
        )
    return value


def _read_jwt_signing_key() -> str:
    """The key signs every login token; the message never repeats it."""
    value = _require("JWT_SIGNING_KEY", in_server_mode=True)
    if len(value) < MIN_JWT_SIGNING_KEY_LENGTH:
        raise ConfigError(
            f"JWT_SIGNING_KEY must have at least {MIN_JWT_SIGNING_KEY_LENGTH} characters. "
            'Generate one: python3 -c "import secrets; print(secrets.token_urlsafe(48))"'
        )
    return value


def _read_allowed_redirect_uris(client_names: list[str]) -> tuple[str, ...]:
    """Client presets (ALLOWED_CLIENTS) plus exact extra URIs (EXTRA_REDIRECT_URIS).

    Never empty: FastMCP would treat a missing list as "every client may log in".
    """
    unknown = [name for name in client_names if name not in CLIENT_PRESETS]
    if unknown:
        raise ConfigError(
            f"ALLOWED_CLIENTS has unknown clients: {', '.join(unknown)}. "
            f"Known: {', '.join(CLIENT_PRESETS)}. For other clients use EXTRA_REDIRECT_URIS."
        )

    extra_uris = _read_list("EXTRA_REDIRECT_URIS")
    for uri in extra_uris:
        _check_extra_redirect_uri(uri)

    allowed = redirect_uri_patterns(client_names)
    allowed += [uri for uri in extra_uris if uri not in allowed]
    if not allowed:
        raise ConfigError(
            "ALLOWED_CLIENTS is required in server mode (e.g. ALLOWED_CLIENTS=claude). "
            "Without it, no AI client could log in."
        )
    return tuple(allowed)


def _check_extra_redirect_uri(uri: str) -> None:
    """Extra URIs are exact addresses: https, or http only on the own machine. No wildcards."""
    parsed = urlparse(uri)
    if "*" in uri:
        raise ConfigError(f"EXTRA_REDIRECT_URIS must be exact addresses without '*': '{uri}'")
    is_https = parsed.scheme == "https" and bool(parsed.hostname)
    is_loopback = parsed.scheme == "http" and parsed.hostname in _LOOPBACK_HOSTS
    if not (is_https or is_loopback):
        raise ConfigError(
            f"EXTRA_REDIRECT_URIS entries must start with https:// "
            f"(or http://localhost / http://127.0.0.1): '{uri}'"
        )


def _read_list(name: str, *, lowercase: bool = False) -> list[str]:
    """A comma-separated setting as a list without empty entries."""
    items = [item.strip() for item in os.getenv(name, "").split(",")]
    return [item.lower() if lowercase else item for item in items if item]


def _require(name: str, *, in_server_mode: bool = False) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        when = " in server mode" if in_server_mode else ""
        raise ConfigError(f"{name} is required{when} (set it in .env)")
    return value
