"""Change log: every change to the vault is written to log.md, grouped by day, newest first.

    ## 2026-11-21
    - write_section python.md#Tooling
    - create_note java.md

Grouping by day keeps the table of contents of log.md short: an agent can read "what changed
yesterday" without loading the whole history. Only the server writes this file.
"""

import os
from datetime import date
from pathlib import Path

from jankis.markdown import Note, Section, parse_note, render_note

CHANGE_LOG_SUMMARY = "Automatic history of all changes to the knowledge base, grouped by day (newest first)"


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
        self._save(note)

    def _load(self) -> Note:
        if self._path.exists():
            return parse_note(self._path.read_text(encoding="utf-8"))
        return Note(frontmatter={"summary": CHANGE_LOG_SUMMARY}, preamble="# Change log")

    def _save(self, note: Note) -> None:
        temporary = self._path.with_name(f".{self._path.name}.tmp")
        temporary.write_text(render_note(note), encoding="utf-8")
        os.replace(temporary, self._path)
