"""The vault reads and writes notes safely: guards, hash protection, automatic dates, archive."""

from datetime import date
from pathlib import Path

import pytest

from jankis.guards import BASE_FILES, SIZE_LIMITS, GuardError
from jankis.markdown import Relation
from jankis.vault import ONE_LINE_LIMIT, Vault, VaultError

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


@pytest.mark.parametrize(
    "target",
    ["Coding Notes", "", "00-me\r## Stolen", "00-me password: hunter2", "skills/../x", "skills/"],
)
def test_relation_targets_must_be_notes_or_skills(vault: Vault, target: str) -> None:
    with pytest.raises(GuardError, match="note name") as error:
        vault.create_note("leak.md", "Leak", "Ok", [Relation("part_of", target)])
    assert "hunter2" not in str(error.value)


def test_a_note_can_link_to_a_skill(vault: Vault) -> None:
    vault.create_note("java.md", "Java", "Java notes", [Relation("uses", "skills/java-style")])
    assert vault.read_note("java.md").relations == [Relation("uses", "skills/java-style")]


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


# Each of these turns into a new line when the note is read again. A "\r" in a heading once
# slipped a forged "## Maintenance report" into log.md (found in review, 2026-12-01).
@pytest.mark.parametrize("line_break", ["\r", "\x0b", "\x85", " "])
def test_one_line_fields_reject_every_kind_of_line_break(vault: Vault, line_break: str) -> None:
    with pytest.raises(GuardError, match="single, non-empty line"):
        vault.write_section("python.md", f"Prefs{line_break}## Fake", "- x", expected_hash=None)
    with pytest.raises(GuardError, match="single, non-empty line"):
        vault.update_summary("python.md", f"Python{line_break}fake | map line")


def test_one_line_fields_have_a_length_limit(vault: Vault) -> None:
    too_long = "x" * (ONE_LINE_LIMIT + 1)
    with pytest.raises(GuardError, match="limit"):
        vault.update_summary("python.md", too_long)
    with pytest.raises(GuardError, match="limit"):
        vault.write_section("python.md", too_long, "- x", expected_hash=None)
    with pytest.raises(GuardError, match="limit"):
        vault.create_note("java.md", too_long, "Java", [Relation("part_of", "coding")])
    vault.update_summary("python.md", "x" * ONE_LINE_LIMIT)  # exactly at the limit is fine


@pytest.mark.parametrize(
    ("name", "relation"),
    [
        ("4111-1111-1111-1111", Relation("part_of", "coding")),
        ("cards", Relation("part_of", "4111-1111-1111-1111")),
        ("tokens", Relation("ghp_abcdefghijklmnopqrstuvwxyz0123456789", "coding")),
    ],
)
def test_note_names_and_relations_are_checked_for_secrets(
    vault: Vault, name: str, relation: Relation
) -> None:
    with pytest.raises(GuardError, match="Not saved"):
        vault.create_note(name, "Title", "Summary", [relation])
    assert not (vault.root / f"{name}.md").exists()


def test_a_heading_with_spaces_finds_the_existing_section(vault: Vault) -> None:
    vault.write_section("python.md", "Tooling", "- Uses uv", expected_hash=None)
    with pytest.raises(VaultError, match="already exists"):
        vault.write_section("python.md", "Tooling ", "- Uses pip", expected_hash=None)
    assert vault.read_section("python.md", " Tooling ").body == "- Uses uv [added: 2026-11-21]"


def test_an_open_code_block_is_rejected(vault: Vault) -> None:
    # It would swallow every following section of the note.
    with pytest.raises(GuardError, match="not closed"):
        vault.write_section("python.md", "Snippet", "- Run:\n```\nuv sync", expected_hash=None)
    vault.write_section("python.md", "Snippet", "- Run:\n```\nuv sync\n```", expected_hash=None)


def test_windows_line_endings_are_stored_as_plain_line_breaks(vault: Vault) -> None:
    written = vault.write_section("python.md", "Tooling", "- uv\r\n- ruff", expected_hash=None)
    assert "\r" not in written.body
    assert vault.read_section("python.md", "Tooling").hash == written.hash


def test_missing_note_and_section_give_helpful_errors(vault: Vault) -> None:
    with pytest.raises(VaultError, match="get_graph"):
        vault.read_note("missing.md")
    with pytest.raises(VaultError, match="get_toc"):
        vault.read_section("python.md", "Missing")


@pytest.mark.parametrize(("name", "limit"), SIZE_LIMITS.items())
def test_rule_notes_cannot_grow_beyond_their_limit(vault: Vault, name: str, limit: int) -> None:
    vault.create_note(name, "Rules", "Rules", [Relation("belongs_to", "00-me")])
    vault.write_section(name, "Naming", "- Short names", expected_hash=None)

    too_long = "- " + "x" * limit
    with pytest.raises(GuardError, match="Consolidate first"):
        vault.write_section(name, "More", too_long, expected_hash=None)
    assert vault.read_note(name).find_section("More") is None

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


def test_archived_fact_leaves_its_section_and_lands_in_the_archive(vault: Vault) -> None:
    content = "- Uses pip\n  - since 2020\n- Uses uv"
    written = vault.write_section("python.md", "Tools", content, expected_hash=None)
    vault.archive_section("python.md", "Tools", expected_hash=written.hash, fact="Uses pip")

    section = vault.read_note("python.md").find_section("Tools")
    assert section is not None
    assert "Uses uv" in section.body
    assert "pip" not in section.body
    assert "since 2020" not in section.body
    archive_text = (vault.root / "_archive" / "python.md").read_text()
    assert "## Tools (archived 2026-11-21)" in archive_text
    assert "- Uses pip" in archive_text
    assert "since 2020" in archive_text


def test_archiving_the_last_fact_removes_its_section(vault: Vault) -> None:
    written = vault.write_section("python.md", "Old", "- Used pip", expected_hash=None)
    vault.archive_section("python.md", "Old", expected_hash=written.hash, fact="pip")
    assert vault.read_note("python.md").find_section("Old") is None


@pytest.mark.parametrize(("fact", "found"), [("Rust", "no list line"), ("Uses", "2 list lines")])
def test_a_fact_to_archive_must_match_exactly_one_line(vault: Vault, fact: str, found: str) -> None:
    written = vault.write_section("python.md", "Tools", "- Uses pip\n- Uses uv", expected_hash=None)
    with pytest.raises(VaultError, match=found):
        vault.archive_section("python.md", "Tools", expected_hash=written.hash, fact=fact)
    section = vault.read_note("python.md").find_section("Tools")
    assert section is not None
    assert section.body.count("- Uses") == 2


def test_archived_note_disappears_from_the_list(vault: Vault) -> None:
    vault.create_note("java.md", "Java", "Java notes", [Relation("part_of", "coding")])
    vault.archive_note("java.md")

    assert vault.note_names() == ["log.md", "python.md"]
    assert (vault.root / "_archive" / "java.md").exists()


@pytest.mark.parametrize("name", sorted(BASE_FILES))
def test_a_base_note_cannot_be_archived_as_a_whole(vault: Vault, name: str) -> None:
    vault.create_note(name, "Base", "A base note", [Relation("belongs_to", "coding")])
    written = vault.write_section(name, "Old", "- Outdated", expected_hash=None)
    with pytest.raises(GuardError, match="base note"):
        vault.archive_note(name)
    assert name in vault.note_names()

    vault.archive_section(name, "Old", expected_hash=written.hash)  # its sections still can
    assert vault.read_note(name).find_section("Old") is None


def test_no_temporary_files_are_left_behind(vault: Vault) -> None:
    vault.write_section("python.md", "Tooling", "- Uses uv", expected_hash=None)
    assert not list(vault.root.glob(".*.tmp"))
