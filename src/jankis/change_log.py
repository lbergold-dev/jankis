"""Change log: every change to the vault is written to log.md, grouped by day, newest first.

    ## 2026-11-21
    - write_section python.md#Tooling
    - create_note java.md

Grouping by day keeps the table of contents of log.md short: an agent can read "what changed
yesterday" without loading the whole history. The daily cleanup moves old days into the archive,
so the file does not grow forever. Only the server writes this file.
"""

from datetime import date
from pathlib import Path

from jankis.files import write_atomically
from jankis.markdown import Note, Section, parse_date, parse_note, render_note

REPORT_HEADING = "Maintenance report"
CHANGE_LOG_SUMMARY = (
    "Automatic history of all changes to the knowledge base, grouped by day (newest first)"
)


class ChangeLog:
    """Appends one line per change to log.md."""

    def __init__(self, path: Path) -> None:
        self._path = path

    def record(self, operation: str, target: str, day: date) -> None:
        """Add an entry like "- write_section python.md#Tooling" under today's heading.

        Callers hold the vault's write lock, so entries never interleave.
        """
        note = self._load()
        heading = day.isoformat()
        section = note.find_section(heading)
        if section is None:
            section = Section(heading=heading, body="")
            note.sections.insert(0, section)  # newest day first
        entry = f"- {operation} {target}"
        section.body = f"{section.body}\n{entry}" if section.body else entry
        note.frontmatter["updated"] = heading
        write_atomically(self._path, render_note(note))

    def write_report(self, report: str, day: date) -> None:
        """Replace the report of the daily cleanup. An unchanged report is not written again,
        so a quiet day leaves no trace in Git. Callers hold the vault's write lock."""
        note = self._load()
        section = note.find_section(REPORT_HEADING)
        if section is None:
            section = Section(heading=REPORT_HEADING, body="")
            note.sections.append(section)
        if section.body == report:
            return
        section.body = report
        note.frontmatter["updated"] = day.isoformat()
        write_atomically(self._path, render_note(note))

    def days_before(self, day: date) -> list[Section]:
        """The day sections older than `day`, oldest first. The report is never one of them."""
        if not self._path.exists():
            return []
        old_days = [section for section in self._load().sections if _is_day_before(section, day)]
        return list(reversed(old_days))  # the file lists the newest day first

    def remove_days_before(self, day: date) -> None:
        """Remove the day sections older than `day`. Callers hold the vault's write lock."""
        note = self._load()
        note.sections = [section for section in note.sections if not _is_day_before(section, day)]
        write_atomically(self._path, render_note(note))

    def _load(self) -> Note:
        if self._path.exists():
            return parse_note(self._path.read_text(encoding="utf-8"))
        return Note(frontmatter={"summary": CHANGE_LOG_SUMMARY}, preamble="# Change log")


def _is_day_before(section: Section, day: date) -> bool:
    section_day = parse_date(section.heading)
    return section_day is not None and section_day < day
