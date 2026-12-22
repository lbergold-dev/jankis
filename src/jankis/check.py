"""`jankis check`: is this installation complete? Checks settings, vault, backup and address.

It changes nothing. Each check prints one line, so people and agents setting up Jankis can read
the result, and the exit code says whether everything works.
"""

import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from jankis.agent_texts import CLIENT_TEXT_LIMIT
from jankis.backup import BackupError, backup_problem, check_remote, last_success
from jankis.config import LOCALHOST, ConfigError, Settings, load_settings
from jankis.guards import BASE_FILES, CONSTITUTION_FILE, short_note_name
from jankis.skills import load_skills

# FastMCP serves the MCP endpoint of its http transport under this path.
MCP_PATH = "/mcp"
TIMEOUT_SECONDS = 10


class Status(StrEnum):
    OK = "ok"
    WARN = "warn"  # works, but worth a look
    FAIL = "FAIL"  # needs a fix


@dataclass(frozen=True)
class Result:
    status: Status
    name: str
    message: str


def run_checks(now: datetime) -> list[Result]:
    """Run every check that applies to these settings."""
    try:
        settings = load_settings()
    except ConfigError as error:
        # Without valid settings the other checks have nothing to work with.
        return [Result(Status.FAIL, "settings", str(error))]
    return [
        _settings_result(settings),
        _check_vault(settings),
        _check_backup(settings, now),
        _check_address(settings),
    ]


def report(results: list[Result]) -> str:
    """The lines to print. Plain ASCII, so every terminal can show them."""
    lines = [f"{result.status.value:<5} {result.name:<9} {result.message}" for result in results]
    failed = sum(result.status is Status.FAIL for result in results)
    warned = sum(result.status is Status.WARN for result in results)
    if failed:
        lines.append(f"{failed} of {len(results)} checks failed.")
    elif warned:
        lines.append(f"All checks passed, {warned} with a warning.")
    else:
        lines.append("All checks passed.")
    return "\n".join(lines)


def all_passed(results: list[Result]) -> bool:
    return all(result.status is not Status.FAIL for result in results)


def _settings_result(settings: Settings) -> Result:
    if settings.github is None:
        return Result(Status.OK, "settings", "local mode (no login, this machine only)")
    clients = ", ".join(settings.github.allowed_clients) or "only EXTRA_REDIRECT_URIS"
    return Result(Status.OK, "settings", f"server mode, clients: {clients}")


def _check_vault(settings: Settings) -> Result:
    constitution = settings.vault_path / CONSTITUTION_FILE
    if not constitution.is_file():
        return Result(
            Status.FAIL, "vault", f"{CONSTITUTION_FILE} is missing in {settings.vault_path}"
        )
    length = len(constitution.read_text(encoding="utf-8"))
    size = f"{CONSTITUTION_FILE} {length:,} of {CLIENT_TEXT_LIMIT:,} characters"
    if length > CLIENT_TEXT_LIMIT:
        return Result(Status.WARN, "vault", f"{size}: Claude Code cuts it there, so shorten it")
    missing = sorted(name for name in BASE_FILES if not (settings.vault_path / name).is_file())
    if missing:
        names = ", ".join(short_note_name(name) for name in missing)
        return Result(
            Status.WARN, "vault", f"start notes missing: {names} (docs/server.md, 'Start files')"
        )
    skills = load_skills(settings.vault_path)
    if skills.broken:
        problems = "; ".join(f"{name}: {reason}" for name, reason in skills.broken.items())
        return Result(Status.WARN, "vault", f"skills that cannot be loaded: {problems}")
    return Result(Status.OK, "vault", f"{settings.vault_path}, {size}")


def _check_backup(settings: Settings, now: datetime) -> Result:
    if not settings.git_backup:
        return Result(Status.OK, "backup", "off (GIT_BACKUP=off), nothing to check")
    try:
        check_remote(settings.vault_path)
    except BackupError as error:
        return Result(Status.FAIL, "backup", str(error))
    problem = backup_problem(settings.vault_path, now)
    if problem:
        return Result(Status.WARN, "backup", f"origin reachable, but {problem}")
    success = last_success(settings.vault_path)
    return Result(Status.OK, "backup", f"origin reachable, last success {success:%Y-%m-%d %H:%M}")


def _check_address(settings: Settings) -> Result:
    """Server mode: the public address must ask for a login. Local mode: the server must run."""
    if settings.github is None:
        url = f"http://{LOCALHOST}:{settings.port}{MCP_PATH}"
        status = _http_status(url)
        if status is None:
            return Result(Status.FAIL, "address", f"{url} does not answer: start it with `jankis`")
        return Result(Status.OK, "address", f"{url} answers")

    # The settings already refuse an address without https.
    url = settings.github.public_url.rstrip("/") + MCP_PATH
    status = _http_status(url)
    if status is None:
        return Result(
            Status.FAIL,
            "address",
            f"{url} does not answer: is the server running and the public address (Funnel) on?",
        )
    if status == 401:
        return Result(Status.OK, "address", f"{url} answers 401 (login required)")
    if status < 400:
        return Result(Status.FAIL, "address", f"{url} answers {status} WITHOUT a login")
    return Result(Status.FAIL, "address", f"{url} answers {status}, not Jankis: check PUBLIC_URL")


def _http_status(url: str) -> int | None:
    """The HTTP status code the address answers with, or None if nothing answers."""
    try:
        with urllib.request.urlopen(url, timeout=TIMEOUT_SECONDS) as response:
            return response.status
    except urllib.error.HTTPError as error:
        return error.code
    except (urllib.error.URLError, OSError):
        return None
