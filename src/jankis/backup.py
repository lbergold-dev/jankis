"""Backup: commits the vault to its own Git repository and pushes it.

A timer of the operating system runs `jankis backup`; the server never pushes. The way is one-way:
the backup never pulls and never overwrites anything on the other side.

A backup that fails unnoticed protects nothing. So every success is remembered, and the map warns
the agents when the last one is too long ago (they tell the user).
"""

import os
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

from jankis.files import write_atomically

REMOTE = "origin"
WARN_AFTER = timedelta(days=2)

# Inside .git, so remembering a success is not a change that needs a backup itself.
_LAST_SUCCESS_FILE = Path(".git") / "jankis-last-backup"


class BackupError(Exception):
    """Raised when the vault could not be backed up."""


def back_up(vault_path: Path, now: datetime) -> str:
    """Commit what changed and push it. Returns a short message about what happened."""
    if not (vault_path / ".git").is_dir():
        raise BackupError(f"The vault is not a Git repository ({vault_path}).")
    if _git(vault_path, "remote", "get-url", REMOTE).returncode != 0:
        raise BackupError(f"The vault has no Git remote called '{REMOTE}'.")

    committed = _commit_changes(vault_path, now)
    # Always push: this also delivers commits whose push failed in an earlier run. If the remote
    # has commits that are missing here, Git rejects the push and somebody has to look at it.
    _require_success(_git(vault_path, "push", "--quiet", REMOTE, "HEAD"), "push")

    write_atomically(vault_path / _LAST_SUCCESS_FILE, now.isoformat(timespec="seconds"))
    return "Backed up the changes." if committed else "Nothing new to back up."


def backup_warning(vault_path: Path, now: datetime) -> str:
    """A line for the map if the last successful backup is too long ago, otherwise empty."""
    last_success = _last_success(vault_path)
    if last_success is None:
        return "⚠ backup: no successful backup yet"
    if now - last_success <= WARN_AFTER:
        return ""
    days = (now - last_success).days
    return f"⚠ backup: last success {last_success.date().isoformat()} ({days} days ago)"


def _last_success(vault_path: Path) -> datetime | None:
    try:
        return datetime.fromisoformat((vault_path / _LAST_SUCCESS_FILE).read_text("utf-8"))
    except (OSError, ValueError):
        return None


def _commit_changes(vault_path: Path, now: datetime) -> bool:
    """Commit everything that changed. Returns False if there was nothing to commit."""
    _require_success(_git(vault_path, "add", "--all"), "add")
    if _git(vault_path, "diff", "--cached", "--quiet").returncode == 0:
        return False
    message = f"backup: {now:%Y-%m-%d %H:%M}"
    # No signing: it may ask for a passphrase, and nobody is there to answer.
    commit = _git(vault_path, "-c", "commit.gpgsign=false", "commit", "--quiet", "-m", message)
    _require_success(commit, "commit")
    return True


def _git(vault_path: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    """Run Git in exactly this repository, without ever waiting for a password."""
    command = ["git", f"--git-dir={vault_path / '.git'}", f"--work-tree={vault_path}", *arguments]
    no_questions = {"GIT_TERMINAL_PROMPT": "0", "GIT_ASKPASS": "", "SSH_ASKPASS_REQUIRE": "never"}
    try:
        return subprocess.run(
            command,
            cwd=vault_path,
            env={**os.environ, **no_questions},
            stdin=subprocess.DEVNULL,
            start_new_session=True,  # without a terminal, SSH cannot ask either
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError:
        raise BackupError("Git is not installed.") from None


def _require_success(result: subprocess.CompletedProcess[str], step: str) -> None:
    if result.returncode != 0:
        raise BackupError(f"git {step} failed: {result.stderr.strip()}")
