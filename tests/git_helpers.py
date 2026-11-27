"""Helpers for tests that need Git: a clean Git setup and a vault with a bare repo as GitHub."""

import os
import subprocess
from pathlib import Path

import pytest


def isolate_git(monkeypatch: pytest.MonkeyPatch) -> None:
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


def make_remote(tmp_path: Path) -> Path:
    """An empty bare repository that plays GitHub."""
    remote = tmp_path / "remote.git"
    git(tmp_path, "init", "--quiet", "--bare", "--initial-branch=main", str(remote))
    return remote


def make_vault(tmp_path: Path, remote: Path) -> Path:
    """A vault cloned from the remote, with a short AGENTS.md."""
    vault = tmp_path / "vault"
    git(tmp_path, "clone", "--quiet", str(remote), str(vault))
    (vault / "AGENTS.md").write_text("# Rules\n")
    return vault
