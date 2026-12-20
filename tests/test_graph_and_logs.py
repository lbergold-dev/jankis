"""The map, the table of contents, the access log and the change log."""

from datetime import date
from pathlib import Path

import pytest

from jankis.graph import build_map, build_rules, build_toc
from jankis.markdown import Relation
from jankis.vault import Vault

TODAY = date(2026, 11, 21)


@pytest.fixture
def vault(tmp_path: Path) -> Vault:
    vault = Vault(tmp_path, today=lambda: TODAY)
    (tmp_path / "AGENTS.md").write_text("# Rules\n")
    vault.create_note(
        "coding.md", "Coding", "Hub for programming", [Relation("has_part", "python")]
    )
    vault.create_note(
        "python.md",
        "Python",
        "Python preferences",
        [Relation("part_of", "coding"), Relation("prefers_over", "java")],
    )
    vault.write_section("python.md", "Tooling", "- Uses uv for projects", expected_hash=None)
    return vault


# --- Map and table of contents -----------------------------------------------------------------


def test_map_has_one_line_per_note_with_summary_and_relations(vault: Vault) -> None:
    lines = build_map(vault).splitlines()
    assert "coding | Hub for programming | has_part → python" in lines
    assert any(line.startswith("python | Python preferences | part_of → coding") for line in lines)


def test_a_vault_without_agent_rules_shows_none(vault: Vault) -> None:
    assert build_rules(vault) == ""


def test_map_marks_dead_links(vault: Vault) -> None:
    assert "prefers_over → java ⚠ missing" in build_map(vault)


def test_map_tells_archived_links_apart_from_missing_ones(vault: Vault) -> None:
    vault.create_note("java.md", "Java", "Java notes", [Relation("part_of", "coding")])
    vault.archive_note("java")
    vault.create_note("rust.md", "Rust", "Rust notes", [Relation("relates_to", "zig")])

    graph = build_map(vault)
    assert "prefers_over → java ⚠ archived" in graph
    assert "relates_to → zig ⚠ missing" in graph


def test_map_leaves_out_agents_md(vault: Vault) -> None:
    assert "AGENTS.md" not in build_map(vault)


def test_toc_shows_dates_relations_and_sections_with_first_line(vault: Vault) -> None:
    toc = build_toc(vault, "python.md")
    assert "python: Python preferences" in toc
    assert "created 2026-11-21 · updated 2026-11-21" in toc
    assert "part_of → coding" in toc
    assert "- Tooling: - Uses uv for projects [added: 2026-11-21]" in toc
    assert "- Graph connections" not in toc


# --- Access log --------------------------------------------------------------------------------


def test_reading_a_section_is_recorded(vault: Vault) -> None:
    vault.read_section("python.md", "Tooling")
    assert vault.access_log.last_reads() == {"python.md#Tooling": "2026-11-21"}


def test_building_the_map_is_not_recorded_as_reading(vault: Vault) -> None:
    build_map(vault)
    build_toc(vault, "python.md")
    assert vault.access_log.last_reads() == {}


# --- Change log --------------------------------------------------------------------------------


def test_every_change_is_written_to_log_md(vault: Vault) -> None:
    vault.write_section("python.md", "Old", "- Used pip", expected_hash=None)
    old = vault.read_section("python.md", "Old")
    vault.archive_section("python.md", "Old", expected_hash=old.hash)
    vault.update_summary("python.md", "Python tooling")
    vault.archive_note("coding.md")

    day = vault.read_note("log.md").find_section("2026-11-21")
    assert day is not None
    assert day.body.splitlines() == [
        "- create_note coding.md",
        "- create_note python.md",
        "- write_section python.md#Tooling",
        "- write_section python.md#Old",
        "- archive_section python.md#Old",
        "- update_summary python.md",
        "- archive_note coding.md",
    ]


def test_log_md_groups_by_day_newest_first(tmp_path: Path) -> None:
    clock = {"today": date(2026, 11, 21)}
    vault = Vault(tmp_path, today=lambda: clock["today"])
    vault.create_note("a.md", "A", "A", [Relation("relates_to", "b")])
    clock["today"] = date(2026, 11, 22)
    vault.create_note("b.md", "B", "B", [Relation("relates_to", "a")])

    log = vault.read_note("log.md")
    assert [section.heading for section in log.sections] == ["2026-11-22", "2026-11-21"]
    assert log.frontmatter["summary"].startswith("Automatic history")
