"""Vault: read, write, create and archive Markdown notes and their sections.

Every change goes through the guards first (valid file name, not read-only, no sensitive data)
and, before saving, through the size limit of conventions.
Writes are protected by a lock and by the section hash: an agent can only overwrite a section
it has seen in its current state, so two agents never silently overwrite each other.
"""

import re
import threading
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from jankis.access_log import ACCESS_LOG_FILE, AccessLog
from jankis.change_log import ChangeLog
from jankis.files import write_atomically
from jankis.guards import (
    ARCHIVE_FOLDER,
    CHANGE_LOG_FILE,
    MAINTENANCE_FILE,
    GuardError,
    ensure_archivable,
    ensure_no_sensitive_data,
    ensure_within_size_limit,
    ensure_writable,
    is_note_name,
    is_skill_link,
    note_file_name,
    resolve_vault_file,
)
from jankis.markdown import (
    CODE_FENCE,
    GRAPH_CONNECTIONS,
    Note,
    Relation,
    Section,
    add_missing_dates,
    contains_section_heading,
    fact_positions,
    parse_note,
    render_note,
    section_hash,
    split_expired,
    split_fact,
)

_RELATION_KIND_PATTERN = re.compile(r"[a-z][a-z0-9_]*")

# Unicode categories of control characters and line breaks. Any of them in a one-line field
# could turn into a new line when the note is read again (e.g. "\r") and slip in a heading.
_LINE_BREAKS_AND_CONTROLS = frozenset({"Cc", "Zl", "Zp"})

# Titles, headings and summaries are short. Summaries go into the map that every agent loads
# first, so one huge summary would fill the context of every later chat.
ONE_LINE_LIMIT = 300


class VaultError(Exception):
    """Raised when a vault operation cannot be done (missing note, outdated hash, ...)."""


@dataclass(frozen=True)
class SectionContent:
    """A section as an agent sees it: its text and the hash needed to change it later."""

    heading: str
    body: str
    hash: str


class Vault:
    """All file access to the vault folder.

    Every read of a section is noted in the access log, every change in the change log (log.md).
    """

    def __init__(self, root: Path, today: Callable[[], date] = date.today) -> None:
        self.root = root.resolve()
        self._today = today
        self._write_lock = threading.Lock()
        self.access_log = AccessLog(self.root / ACCESS_LOG_FILE)
        self._change_log = ChangeLog(self.root / CHANGE_LOG_FILE)

    def today(self) -> date:
        return self._today()

    # --- Reading ------------------------------------------------------------------------------

    def note_names(self) -> list[str]:
        """All active notes (the archive is not included), sorted by name."""
        return sorted(path.name for path in self.root.glob("*.md") if path.is_file())

    def archived_note_names(self) -> list[str]:
        """Notes (or parts of notes) that were moved to the archive."""
        archive = self.root / ARCHIVE_FOLDER
        return sorted(path.name for path in archive.glob("*.md")) if archive.is_dir() else []

    def read_note(self, name: str) -> Note:
        path = resolve_vault_file(self.root, name)
        if not path.is_file():
            raise VaultError(f"Note '{name}' does not exist. Check get_graph for existing notes.")
        return parse_note(path.read_text(encoding="utf-8"))

    def read_section(self, name: str, heading: str) -> SectionContent:
        name = note_file_name(name)
        heading = heading.strip()  # the file keeps headings without surrounding spaces
        section = self.read_note(name).find_section(heading)
        if section is None:
            raise VaultError(f"Note '{name}' has no section '## {heading}'. Check get_toc.")
        if name == MAINTENANCE_FILE:
            self.access_log.pause()
        self.access_log.record_read(name, heading, self._today())
        return SectionContent(heading=heading, body=section.body, hash=section_hash(section.body))

    def note_length(self, name: str) -> int:
        """Characters of the whole note file, counted the same way as the size limit."""
        return len(resolve_vault_file(self.root, name).read_text(encoding="utf-8"))

    # --- Writing ------------------------------------------------------------------------------

    def write_section(
        self, name: str, heading: str, body: str, expected_hash: str | None
    ) -> SectionContent:
        """Replace a section, or add it if it does not exist yet.

        To replace an existing section, `expected_hash` must be the hash from the last read.
        If someone changed the section in between, the write is rejected.
        """
        name = note_file_name(name)
        ensure_writable(name)
        # "Tooling " must find the existing "## Tooling", or it would bypass the hash.
        heading = heading.strip()
        _check_heading(heading)
        # Windows line endings; a lone "\r" would become a line break on the next read anyway.
        body = body.replace("\r\n", "\n").replace("\r", "\n")
        _check_body(body)
        ensure_no_sensitive_data(f"{heading}\n{body}")

        with self._write_lock:
            note = self.read_note(name)
            section = note.find_section(heading)
            if section is None:
                if expected_hash is not None:
                    raise VaultError(f"Section '## {heading}' no longer exists. Read it again.")
                section = Section(heading=heading, body="")
                note.sections.append(section)
            elif expected_hash is None:
                raise VaultError(
                    f"Section '## {heading}' already exists. Read it with read_section, then "
                    "write the whole section with your change and its hash."
                )
            elif expected_hash != section_hash(section.body):
                raise VaultError(
                    f"Section '## {heading}' was changed since you read it. "
                    "Read it again and apply your change to the current text."
                )

            today = self._today()
            section.body = add_missing_dates(body.strip("\n"), today)
            self._save_change(name, note, today, "write_section", f"{name}#{heading}")
        return SectionContent(heading=heading, body=section.body, hash=section_hash(section.body))

    def create_note(self, name: str, title: str, summary: str, relations: list[Relation]) -> None:
        """Create a new note. Every note needs a summary and at least one relation (no orphans)."""
        name = note_file_name(name)
        ensure_writable(name)
        path = resolve_vault_file(self.root, name)
        _check_one_line("title", title)
        _check_one_line("summary", summary)
        if not relations:
            raise VaultError("A new note needs at least one relation, so it is not an orphan.")
        for relation in relations:
            _check_relation(relation)
        relation_lines = "\n".join(f"- {r.kind}:: [[{r.target}]]" for r in relations)
        # The name and the links count too: a card number is also a valid note name.
        ensure_no_sensitive_data(f"{name}\n{title}\n{summary}\n{relation_lines}")

        today = self._today()
        note = Note(
            frontmatter={"summary": summary, "created": today.isoformat()},
            preamble=f"# {title}",
            sections=[Section(heading=GRAPH_CONNECTIONS, body=relation_lines)],
        )
        with self._write_lock:
            if path.exists():
                raise VaultError(f"Note '{name}' already exists. Update it instead of creating it.")
            self._save_change(name, note, today, "create_note", name)

    def update_summary(self, name: str, summary: str) -> None:
        """Change the one-sentence summary of a note (shown in the map)."""
        name = note_file_name(name)
        ensure_writable(name)
        _check_one_line("summary", summary)
        ensure_no_sensitive_data(summary)
        with self._write_lock:
            note = self.read_note(name)
            note.frontmatter["summary"] = summary
            self._save_change(name, note, self._today(), "update_summary", name)

    # --- Archiving ----------------------------------------------------------------------------

    def archive_note(self, name: str) -> None:
        """Move a whole note into the archive. It disappears from the map but stays in Git."""
        name = note_file_name(name)
        ensure_writable(name)
        ensure_archivable(name)
        with self._write_lock:
            path = resolve_vault_file(self.root, name)
            if not path.is_file():
                raise VaultError(f"Note '{name}' does not exist.")
            today = self._today()
            marker = f"<!-- archived note, {today.isoformat()} -->"
            self._append_to_archive(name, f"{marker}\n{path.read_text(encoding='utf-8')}")
            path.unlink()
            self._change_log.record("archive_note", name, today)

    def archive_section(self, name: str, heading: str, expected_hash: str, fact: str = "") -> None:
        """Move one section into the archive, or only the fact (list line) that contains `fact`.

        Needs the hash, like any other change. A section left empty goes with its heading, as in
        the daily cleanup.
        """
        name = note_file_name(name)
        fact = fact.strip()
        ensure_writable(name)
        heading = heading.strip()
        if heading == GRAPH_CONNECTIONS:
            raise VaultError("The graph connections cannot be archived; edit them instead.")
        if not expected_hash:
            raise VaultError(
                f"Archiving '## {heading}' needs the hash from read_section. Read it first."
            )
        with self._write_lock:
            note = self.read_note(name)
            section = note.find_section(heading)
            if section is None:
                raise VaultError(f"Note '{name}' has no section '## {heading}'.")
            if expected_hash != section_hash(section.body):
                raise VaultError(f"Section '## {heading}' was changed since you read it.")
            kept, archived = "", section.body
            if fact:
                positions = fact_positions(section.body, fact)
                if len(positions) != 1:
                    found = "no list line" if not positions else f"{len(positions)} list lines"
                    raise VaultError(
                        f"The fact matches {found} in '## {heading}'. Pass a part of exactly "
                        "one line, as read_section shows it."
                    )
                kept, archived = split_fact(section.body, positions[0])
            today = self._today()
            self._append_to_archive(
                name, f"## {heading} (archived {today.isoformat()})\n{archived}"
            )
            section.body = kept
            if not kept:
                note.sections.remove(section)
            operation = "archive_fact" if fact else "archive_section"
            self._save_change(name, note, today, operation, f"{name}#{heading}")

    def archive_expired(self, name: str) -> None:
        """Move all expired facts of a note into the archive (daily cleanup, no agent involved).

        A section that becomes empty is removed.
        """
        with self._write_lock:
            note = self.read_note(name)
            today = self._today()
            for section in list(note.sections):
                kept, expired = split_expired(section.body, today)
                if not expired:
                    continue
                heading = section.heading
                self._append_to_archive(
                    name, f"## {heading} (expired {today.isoformat()})\n{expired}"
                )
                section.body = kept
                if not kept and heading != GRAPH_CONNECTIONS:
                    note.sections.remove(section)
                self._save_change(name, note, today, "archive_expired", f"{name}#{heading}")

    def archive_old_log_days(self, keep_days: int) -> None:
        """Move the days of log.md older than `keep_days` into the archive (daily cleanup).

        Keeps log.md short for agents; Git keeps the whole history anyway. No log entry, because
        the log would only report on itself.
        """
        with self._write_lock:
            before = self._today() - timedelta(days=keep_days)
            old_days = self._change_log.days_before(before)
            if not old_days:
                return
            # Archive first, then remove: if saving the archive fails, nothing is lost.
            archived = "\n\n".join(f"## {day.heading}\n{day.body}" for day in old_days)
            self._append_to_archive(CHANGE_LOG_FILE, archived)
            self._change_log.remove_days_before(before)

    # --- Written by the server itself --------------------------------------------------------

    def write_report(self, report: str) -> None:
        """Replace the report of the daily cleanup in log.md."""
        with self._write_lock:
            self._change_log.write_report(report, self._today())

    def write_maintenance_note(self, summary: str, checklist: str) -> None:
        """Write maintenance.md: the maintenance prompt as a read-only note, for clients
        without MCP prompts (e.g. ChatGPT).

        Called on every server start, so the note always matches the prompt. It has no dates
        and no log entry: it is generated text, not a change made by an agent.
        """
        note = Note(
            frontmatter={"summary": summary},
            preamble="# Maintenance",
            sections=[Section(heading="Checklist", body=checklist)],
        )
        write_atomically(resolve_vault_file(self.root, MAINTENANCE_FILE), render_note(note))

    # --- Internals ----------------------------------------------------------------------------

    def _save_change(self, name: str, note: Note, today: date, operation: str, target: str) -> None:
        """Set `updated`, save the note and add the change to log.md. Caller holds the lock.

        The size limit is checked here, on the finished text, so it covers every kind of change.
        """
        note.frontmatter["updated"] = today.isoformat()
        text = render_note(note)
        ensure_within_size_limit(name, text)
        write_atomically(resolve_vault_file(self.root, name), text)
        self._change_log.record(operation, target, today)

    def _append_to_archive(self, name: str, text: str) -> None:
        archive_folder = self.root / ARCHIVE_FOLDER
        archive_folder.mkdir(exist_ok=True)
        archive_file = archive_folder / name
        existing = archive_file.read_text(encoding="utf-8") if archive_file.exists() else ""
        separator = "\n\n" if existing else ""
        write_atomically(archive_file, f"{existing.rstrip()}{separator}{text.strip()}\n")


# --- Validation helpers -----------------------------------------------------------------------


def _check_heading(heading: str) -> None:
    _check_one_line("heading", heading)
    if heading.startswith("#"):
        raise GuardError("Give the heading text without '#', e.g. 'Tooling'.")


def _check_body(body: str) -> None:
    if contains_section_heading(body):
        raise GuardError(
            "The text contains a '## ' heading. Write one section at a time "
            "(use '###' for sub-headings inside a section)."
        )
    # An open code block would swallow every following section of the note.
    fences = sum(line.startswith(CODE_FENCE) for line in body.splitlines())
    if fences % 2:
        raise GuardError("A code block (```) is not closed. Close it inside this section.")


def _check_one_line(field_name: str, value: str) -> None:
    has_break_or_control = any(
        unicodedata.category(char) in _LINE_BREAKS_AND_CONTROLS for char in value
    )
    if not value.strip() or has_break_or_control:
        raise GuardError(
            f"The {field_name} must be a single, non-empty line without control characters."
        )
    if len(value) > ONE_LINE_LIMIT:
        raise GuardError(
            f"The {field_name} has {len(value):,} characters, the limit is {ONE_LINE_LIMIT}. "
            "Shorten it."
        )


# The messages do not repeat the value: it might hold a secret.
def _check_relation(relation: Relation) -> None:
    if not _RELATION_KIND_PATTERN.fullmatch(relation.kind):
        raise GuardError("A relation type must be snake_case, e.g. 'part_of'.")
    if not (is_note_name(relation.target) or is_skill_link(relation.target)):
        raise GuardError(
            "A relation target must be a note name, e.g. 'coding' (kebab-case), or a skill, "
            "e.g. 'skills/goodnotes'."
        )
