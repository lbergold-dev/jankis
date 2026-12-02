"""Guards keep agents inside the vault, away from read-only files and away from secrets."""

import time
from pathlib import Path

import pytest

from jankis.guards import (
    GuardError,
    ensure_no_sensitive_data,
    ensure_writable,
    find_sensitive_data,
    resolve_vault_file,
)

# --- Paths -------------------------------------------------------------------------------------


@pytest.mark.parametrize("file_name", ["00-me.md", "clean-code.md", "python.md", "AGENTS.md"])
def test_flat_kebab_case_files_are_allowed(tmp_path: Path, file_name: str) -> None:
    assert resolve_vault_file(tmp_path, file_name) == (tmp_path / file_name).resolve()


@pytest.mark.parametrize(
    "file_name",
    [
        "../.env",  # escape the vault
        "/etc/passwd",  # absolute path
        "_archive/old.md",  # archive is invisible to agents
        "sub/folder.md",  # flat vault, no folders
        ".access.json",  # hidden server files
        "notes.txt",  # only Markdown
        "Clean Code.md",  # kebab-case only
        "",
    ],
)
def test_path_tricks_and_bad_names_are_rejected(tmp_path: Path, file_name: str) -> None:
    with pytest.raises(GuardError):
        resolve_vault_file(tmp_path, file_name)


def test_symlink_pointing_outside_the_vault_is_rejected(tmp_path: Path) -> None:
    vault = tmp_path / "vault"
    vault.mkdir()
    outside = tmp_path / "secret.md"
    outside.write_text("outside")
    (vault / "innocent.md").symlink_to(outside)

    with pytest.raises(GuardError, match="outside the vault"):
        resolve_vault_file(vault, "innocent.md")


# Short names like 'AGENTS' are normalized first; on macOS and Windows a name in other letter
# case ('agents.md') opens the same file.
@pytest.mark.parametrize(
    "name",
    ["AGENTS.md", "log.md", "maintenance.md"]
    + ["AGENTS", "log", "maintenance"]
    + ["agents", "agents.md", "Agents", "LOG.md", "Maintenance"],
)
def test_read_only_files_cannot_be_changed_in_any_spelling(name: str) -> None:
    with pytest.raises(GuardError, match="read-only"):
        ensure_writable(name)


def test_normal_files_can_be_changed() -> None:
    ensure_writable("00-me.md")  # no error


# --- Sensitive data ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "My IBAN is DE89 3704 0044 0532 0130 00",
        "Card 4111 1111 1111 1111 for online shopping",
        "API key sk-ant-api03-abcdefghijklmnopqrstuvwxyz0123456789",
        "use ghp_abcdefghijklmnopqrstuvwxyz0123456789 for the repo",
        "AWS AKIAIOSFODNN7EXAMPLE",
        "-----BEGIN OPENSSH PRIVATE KEY-----",
        "Wifi password: hunter2",
        "Mein Passwort = sommer2026",
        "PIN: 4711",
        "secret=8f3a9c2b7d1e6f4a0b5c",
        # Markdown, as agents write it
        "- **Password**: hunter2",
        "- `pin`: 4711",
        "- api_key: `abcdef0123456789abcdef`",
        '- secret = "abcdef0123456789abcdef"',
        "- **Password:** hunter2",
        "- **API key:** abcdef0123456789abcdef",
        "_sk-ant-api03-abcdefghijklmnopqrstuvwxyz0123456789_",
        "_4111 1111 1111 1111_",
        "db_password: hunter2",
        "-----BEGIN PGP PRIVATE KEY BLOCK-----",
        # More key formats
        "tskey-auth-kAbCdEf1CNTRL-0123456789abcdefghijk",
        "glpat-abcdefghijklmnopqrstu",
        "hf_abcdefghijklmnopqrstuvwxyz012345",
        "sk_live_abcdefghijklmnop0123",
        "AGE-SECRET-KEY-1QQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQ",
    ],
)
def test_sensitive_data_is_blocked(text: str) -> None:
    with pytest.raises(GuardError, match="Not saved"):
        ensure_no_sensitive_data(text)


@pytest.mark.parametrize(
    "text",
    [
        "Prefers direct answers without filler [added: 2026-11-21]",
        "Exam on linear algebra [added: 2026-11-21] [expires: 2027-02-15]",
        "Uses a model with a context token: 1M window",
        "Student ID format is not stored here",
        "Phone order number 1234 5678 9012 3456",  # 16 digits, but fails the card checksum
        "Likes the password manager ExamplePass",
        "Ran 1000000 iterations in 2026",
        "- **Password manager**: prefers one with passkeys",
        "- Uses `pin_memory=True` in PyTorch data loaders",
    ],
)
def test_normal_notes_are_not_blocked(text: str) -> None:
    ensure_no_sensitive_data(text)  # no error


@pytest.mark.parametrize(
    "text",
    [
        "password:" + "*" * 100_000,
        "token: " + "_" * 100_000 + "!",
        "-----BEGIN " + "A" * 100_000,
        "eyJ-" * 25_000,
        "1 " * 50_000,
    ],
)
def test_odd_long_text_is_checked_quickly(text: str) -> None:
    started = time.perf_counter()
    find_sensitive_data(text)
    assert time.perf_counter() - started < 1  # takes milliseconds; a slow pattern takes seconds


def test_error_message_does_not_repeat_the_secret() -> None:
    secret_text = "Wifi password: hunter2"
    with pytest.raises(GuardError) as error:
        ensure_no_sensitive_data(secret_text)
    assert "hunter2" not in str(error.value)


def test_each_kind_of_secret_is_named() -> None:
    found = find_sensitive_data("password: x and DE89 3704 0044 0532 0130 00")
    assert "a password or PIN" in found
    assert "an IBAN" in found


# --- Note names with or without .md ------------------------------------------------------------


@pytest.mark.parametrize("name", ["coding", "coding.md", " coding "])
def test_note_names_work_with_and_without_md(tmp_path: Path, name: str) -> None:
    assert resolve_vault_file(tmp_path, name) == (tmp_path / "coding.md").resolve()
