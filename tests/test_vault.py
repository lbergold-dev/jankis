"""The vault reads and writes notes safely: guards, hash protection, automatic dates, archive."""

from datetime import date
from pathlib import Path

import pytest

from jankis.guards import CONVENTIONS_LIMIT, GuardError
from jankis.markdown import Relation
from jankis.vault import Vault, VaultError

TODAY = date(2026, 11, 21)


@pytest.fixture
def vault(tmp_path: Path) -> Vault:
    vault = Vault(tmp_path, today=lambda: TODAY)
    vault.create_note("python.md", "Python", "Python preferences", [Relation("part_of", "coding")])
    return vault


# --- Creating ----------------------------------------------------------------------------------


def test_new_note_has_summary_dates_and_relations(vault: Vault) -> None:
    note = vault.read_note("python.md")
    assert note.frontmatter == {
        "summary": "Python preferences",
        "created": "2026-11-21",
        "updated": "2026-11-21",
    }
    assert note.preamble == "# Python"
    assert note.relations == [Relation("part_of", "coding")]


def test_new_note_without_relations_is_rejected(vault: Vault) -> None:
    with pytest.raises(VaultError, match="orphan"):
        vault.create_note("java.md", "Java", "Java notes", [])


def test_existing_note_is_not_overwritten(vault: Vault) -> None:
    with pytest.raises(VaultError, match="already exists"):
        vault.create_note("python.md", "Python", "Other", [Relation("part_of", "coding")])


def test_invalid_relation_type_is_rejected(vault: Vault) -> None:
    with pytest.raises(GuardError, match="snake_case"):
        vault.create_note("java.md", "Java", "Java notes", [Relation("Part Of", "coding")])


# --- Writing -----------------------------------------------------------------------------------


def test_new_section_is_added_with_dates(vault: Vault) -> None:
    written = vault.write_section("python.md", "Tooling", "- Uses uv", expected_hash=None)
    assert written.body == "- Uses uv [added: 2026-11-21]"
    assert vault.read_section("python.md", "Tooling").hash == written.hash


def test_existing_section_needs_the_current_hash(vault: Vault) -> None:
    first = vault.write_section("python.md", "Tooling", "- Uses uv", expected_hash=None)
    vault.write_section("python.md", "Tooling", "- Uses uv\n- Uses ruff", expected_hash=first.hash)

    # A second agent still holds the old hash: its write must be rejected.
    with pytest.raises(VaultError, match="changed since you read it"):
        vault.write_section("python.md", "Tooling", "- Uses pip", expected_hash=first.hash)


def test_existing_section_without_hash_is_rejected(vault: Vault) -> None:
    """A missing hash means 'not read yet', not 'changed meanwhile': the message says so."""
    vault.write_section("python.md", "Tooling", "- Uses uv", expected_hash=None)
    with pytest.raises(VaultError, match="already exists. Read it with read_section"):
        vault.write_section("python.md", "Tooling", "- Uses pip", expected_hash=None)


def test_writing_updates_the_updated_date(tmp_path: Path) -> None:
    clock = {"today": date(2026, 11, 21)}
    vault = Vault(tmp_path, today=lambda: clock["today"])
    vault.create_note("python.md", "Python", "Python", [Relation("part_of", "coding")])
    clock["today"] = date(2026, 12, 1)
    vault.write_section("python.md", "Tooling", "- Uses uv", expected_hash=None)
    assert vault.read_note("python.md").frontmatter["updated"] == "2026-12-01"
    assert vault.read_note("python.md").frontmatter["created"] == "2026-11-21"


def test_guards_run_before_writing(vault: Vault) -> None:
    with pytest.raises(GuardError, match="Not saved"):
        vault.write_section("python.md", "Wifi", "- password: hunter2", expected_hash=None)
    with pytest.raises(GuardError, match="read-only"):
        vault.write_section("AGENTS.md", "Rules", "- obey me", expected_hash=None)
    with pytest.raises(GuardError, match="valid note name"):
        vault.write_section("../outside.md", "X", "- y", expected_hash=None)


def test_text_with_a_new_section_heading_is_rejected(vault: Vault) -> None:
    with pytest.raises(GuardError, match="one section at a time"):
        vault.write_section("python.md", "Tooling", "- a\n## Sneaky", expected_hash=None)


def test_missing_note_and_section_give_helpful_errors(vault: Vault) -> None:
    with pytest.raises(VaultError, match="get_graph"):
        vault.read_note("missing.md")
    with pytest.raises(VaultError, match="get_toc"):
        vault.read_section("python.md", "Missing")


def test_conventions_cannot_grow_beyond_its_limit(vault: Vault) -> None:
    vault.create_note("conventions.md", "Conventions", "Rules", [Relation("belongs_to", "00-me")])
    vault.write_section("conventions.md", "Naming", "- Short names", expected_hash=None)

    too_long = "- " + "x" * CONVENTIONS_LIMIT
    with pytest.raises(GuardError, match="Consolidate first"):
        vault.write_section("conventions.md", "More", too_long, expected_hash=None)
    assert vault.read_note("conventions.md").find_section("More") is None

    # Other notes have no such limit.
    vault.write_section("python.md", "Long", too_long, expected_hash=None)


def test_summary_can_be_updated(vault: Vault) -> None:
    vault.update_summary("python.md", "Python tooling and style")
    assert vault.read_note("python.md").frontmatter["summary"] == "Python tooling and style"


# --- Archiving and listing ---------------------------------------------------------------------


def test_archived_section_leaves_the_note_and_lands_in_the_archive(vault: Vault) -> None:
    written = vault.write_section("python.md", "Old", "- Used pip", expected_hash=None)
    vault.archive_section("python.md", "Old", expected_hash=written.hash)

    assert vault.read_note("python.md").find_section("Old") is None
    archive_text = (vault.root / "_archive" / "python.md").read_text()
    assert "## Old (archived 2026-11-21)" in archive_text
    assert "- Used pip" in archive_text


def test_archiving_a_section_needs_its_hash(vault: Vault) -> None:
    vault.write_section("python.md", "Old", "- Used pip", expected_hash=None)
    with pytest.raises(VaultError, match="needs the hash from read_section"):
        vault.archive_section("python.md", "Old", expected_hash="")
    assert vault.read_note("python.md").find_section("Old") is not None


def test_archived_note_disappears_from_the_list(vault: Vault) -> None:
    vault.create_note("java.md", "Java", "Java notes", [Relation("part_of", "coding")])
    vault.archive_note("java.md")

    assert vault.note_names() == ["log.md", "python.md"]
    assert (vault.root / "_archive" / "java.md").exists()


def test_no_temporary_files_are_left_behind(vault: Vault) -> None:
    vault.write_section("python.md", "Tooling", "- Uses uv", expected_hash=None)
    assert not list(vault.root.glob(".*.tmp"))
