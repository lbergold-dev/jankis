"""The daily cleanup archives expired facts, reports what needs a decision and deletes nothing."""

from datetime import date, timedelta
from pathlib import Path

import pytest
from fastmcp import FastMCP

from jankis import maintenance
from jankis.access_log import MAINTENANCE_PAUSE_SECONDS, AccessLog
from jankis.config import Mode, Settings
from jankis.guards import SYSTEM_FILES
from jankis.maintenance import LOG_DAYS_KEPT, build_report, clean_up
from jankis.markdown import Relation, split_expired
from jankis.server import create_server
from jankis.vault import Vault
from mcp_helpers import call, prompt_text

TODAY = date(2026, 11, 24)
STALE_AFTER_DAYS = 120
LONG_AGO = TODAY - timedelta(days=STALE_AFTER_DAYS)


@pytest.fixture
def vault(tmp_path: Path) -> Vault:
    vault = Vault(tmp_path, today=lambda: TODAY)
    vault.create_note("missions", "Missions", "Missions", [Relation("belongs_to", "00-me")])
    return vault


def run(vault: Vault) -> None:
    clean_up(vault, STALE_AFTER_DAYS)


def report(vault: Vault) -> str:
    section = vault.read_note("log").find_section("Maintenance report")
    assert section is not None
    return section.body


# --- Which facts are expired --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("expires", "is_expired"),
    [("2026-11-23", True), ("2026-11-24", False), ("2026-11-25", False), ("2026-13-40", False)],
)
def test_a_fact_expires_the_day_after_its_date(expires: str, is_expired: bool) -> None:
    fact = f"- Exam [expires: {expires}]"
    assert split_expired(fact, TODAY) == (("", fact) if is_expired else (fact, ""))


def test_lines_indented_below_an_expired_fact_go_with_it() -> None:
    body = "- Keep\n- Exam [expires: 2026-01-01]\n  - Chapter 1\n  more text\n- Keep too"
    kept, expired = split_expired(body, TODAY)
    assert kept == "- Keep\n- Keep too"
    assert expired == "- Exam [expires: 2026-01-01]\n  - Chapter 1\n  more text"


def test_a_date_on_a_continuation_line_belongs_to_its_fact() -> None:
    body = "- Exam\n  in Paris [expires: 2026-01-01]\n- Keep"
    assert split_expired(body, TODAY) == ("- Keep", "- Exam\n  in Paris [expires: 2026-01-01]")


def test_an_expired_sub_point_leaves_its_fact_alone() -> None:
    body = "- Thesis\n  - Register [expires: 2026-01-01]\n  - Write"
    assert split_expired(body, TODAY) == (
        "- Thesis\n  - Write",
        "  - Register [expires: 2026-01-01]",
    )


def test_code_blocks_are_never_split() -> None:
    body = "```text [expires: 2026-01-01]\n- code [expires: 2026-01-01]\n```"
    assert split_expired(body, TODAY) == (body, "")


# --- Archiving ----------------------------------------------------------------------------------


def test_expired_facts_move_to_the_archive_and_into_the_log(vault: Vault) -> None:
    vault.write_section("missions", "Exams", "- Old [expires: 2026-01-01]\n- New", None)
    run(vault)

    exams = vault.read_note("missions").find_section("Exams")
    assert exams is not None and exams.body == "- New [added: 2026-11-24]"
    archive = (vault.root / "_archive" / "missions.md").read_text(encoding="utf-8")
    assert "## Exams (expired 2026-11-24)\n- Old [expires: 2026-01-01]" in archive
    assert "- archive_expired missions.md#Exams" in (vault.root / "log.md").read_text()


def test_a_section_without_facts_left_is_removed(vault: Vault) -> None:
    vault.write_section("missions", "Exams", "- Old [expires: 2026-01-01]", None)
    run(vault)
    assert vault.read_note("missions").find_section("Exams") is None


def test_a_second_run_changes_nothing(vault: Vault) -> None:
    vault.write_section("missions", "Exams", "- Old [expires: 2026-01-01]\n- New", None)
    run(vault)
    before = {path: path.read_bytes() for path in vault.root.rglob("*.md")}
    run(vault)
    assert {path: path.read_bytes() for path in vault.root.rglob("*.md")} == before


def test_old_days_of_the_log_move_to_the_archive_oldest_first(vault: Vault) -> None:
    kept = TODAY - timedelta(days=LOG_DAYS_KEPT)
    old = kept - timedelta(days=1)
    older = kept - timedelta(days=2)
    (vault.root / "log.md").write_text(
        f"# Change log\n\n## {kept}\n- create_note a.md\n\n## {old}\n- create_note b.md\n\n"
        f"## {older}\n- create_note c.md\n"
    )
    run(vault)

    log = (vault.root / "log.md").read_text()
    assert f"## {kept}" in log and "## Maintenance report" in log
    assert f"## {old}" not in log and f"## {older}" not in log
    archive = (vault.root / "_archive" / "log.md").read_text()
    assert f"## {older}\n- create_note c.md\n\n## {old}\n- create_note b.md" in archive


@pytest.mark.parametrize("name", sorted(SYSTEM_FILES - {"log.md"}))
def test_system_notes_are_left_alone(vault: Vault, name: str) -> None:
    text = "# System\n\n## Rules\n- Rule [added: 2020-01-01] [expires: 2020-01-01]\n"
    (vault.root / name).write_text(text)
    run(vault)
    assert (vault.root / name).read_text() == text
    assert report(vault) == "Nothing to report."


# --- Report -------------------------------------------------------------------------------------


def test_unused_sections_are_reported_but_kept(vault: Vault) -> None:
    body = f"- Old fact [added: {LONG_AGO}]"
    vault.write_section("missions", "Old", body, None)
    vault.write_section("missions", "New", "- Fresh fact", None)
    run(vault)
    assert report(vault) == (
        f"Not used for 120 days or more:\n- missions#Old (last used {LONG_AGO})"
    )
    assert vault.read_note("missions").find_section("Old") is not None


def test_a_section_that_was_read_recently_is_not_reported(vault: Vault) -> None:
    vault.write_section("missions", "Old", f"- Old fact [added: {LONG_AGO}]", None)
    vault.read_section("missions", "Old")
    assert build_report(vault, STALE_AFTER_DAYS) == "Nothing to report."


def test_one_day_before_the_limit_is_not_reported(vault: Vault) -> None:
    almost = LONG_AGO + timedelta(days=1)
    vault.write_section("missions", "Old", f"- Old fact [added: {almost}]", None)
    assert build_report(vault, STALE_AFTER_DAYS) == "Nothing to report."


def test_without_any_date_the_date_of_the_note_counts(vault: Vault) -> None:
    (vault.root / "old.md").write_text(f"---\nupdated: {LONG_AGO}\n---\n# Old\n\n## Text\nPlain\n")
    (vault.root / "undated.md").write_text("# Undated\n\n## Text\nPlain\n")
    found = build_report(vault, STALE_AFTER_DAYS)
    assert "- old#Text" in found
    assert "undated" not in found


def test_the_profile_is_never_unused_but_its_facts_can_expire(vault: Vault) -> None:
    (vault.root / "00-me.md").write_text(
        "# Me\n\n## Goals\n- Goal [added: 2020-01-01]\n- Trip [expires: 2020-01-01]\n"
    )
    run(vault)
    assert report(vault) == "Nothing to report."
    assert "Trip" not in (vault.root / "00-me.md").read_text()


def test_invalid_dates_are_reported_without_repeating_them(vault: Vault) -> None:
    vault.write_section("missions", "Exams", "- Exam [expires: 2027-13-40]", None)
    run(vault)
    assert report(vault) == "Invalid [expires] dates:\n- missions#Exams"


def test_the_report_is_replaced_not_repeated(vault: Vault) -> None:
    exams = vault.write_section("missions", "Exams", "- Exam [expires: soon]", None)
    run(vault)
    vault.write_section("missions", "Exams", "- Exam [expires: 2027-01-01]", exams.hash)
    run(vault)
    assert report(vault) == "Nothing to report."
    assert (vault.root / "log.md").read_text().count("## Maintenance report") == 1


# --- Reads during a maintenance run do not count ------------------------------------------------


def test_reads_count_again_after_the_pause(tmp_path: Path) -> None:
    clock = {"now": 0.0}
    log = AccessLog(tmp_path / ".access.json", clock=lambda: clock["now"])
    log.pause()
    clock["now"] = MAINTENANCE_PAUSE_SECONDS - 1
    log.record_read("a.md", "During", TODAY)
    clock["now"] = MAINTENANCE_PAUSE_SECONDS
    log.record_read("a.md", "After", TODAY)
    assert list(log.last_reads()) == ["a.md#After"]


@pytest.fixture
def server(vault: Vault) -> FastMCP:
    (vault.root / "AGENTS.md").write_text("# Rules\n")
    vault.write_section("missions", "Exams", "- Exam", None)
    settings = Settings(mode=Mode.LOCAL, port=8000, vault_path=vault.root, github=None)
    return create_server(settings, vault)


def test_the_note_starts_the_pause(vault: Vault, server: FastMCP) -> None:
    call(server, "read_section", note="maintenance", heading="Checklist")
    call(server, "read_section", note="missions", heading="Exams")
    assert vault.access_log.last_reads() == {}


def test_the_prompt_starts_the_pause(vault: Vault, server: FastMCP) -> None:
    prompt_text(server, "maintenance")
    call(server, "read_section", note="missions", heading="Exams")
    assert vault.access_log.last_reads() == {}


def test_normal_reads_count(vault: Vault, server: FastMCP) -> None:
    call(server, "read_section", note="missions", heading="Exams")
    assert list(vault.access_log.last_reads()) == ["missions.md#Exams"]


# --- Running every day --------------------------------------------------------------------------


class EndOfTest(Exception):
    """Leaves the endless daily loop."""


def test_the_cleanup_goes_on_after_an_error(vault: Vault, monkeypatch: pytest.MonkeyPatch) -> None:
    runs: list[int] = []

    def failing_clean_up(vault: Vault, stale_after_days: int) -> None:
        runs.append(stale_after_days)
        raise ValueError("broken note")

    def sleep(seconds: float) -> None:
        assert seconds == 24 * 60 * 60
        if len(runs) == 3:
            raise EndOfTest

    monkeypatch.setattr(maintenance, "clean_up", failing_clean_up)
    monkeypatch.setattr(maintenance.time, "sleep", sleep)
    with pytest.raises(EndOfTest):
        maintenance._run_daily(vault, STALE_AFTER_DAYS)
    assert runs == [120, 120, 120]
