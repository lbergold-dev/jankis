"""Markdown: split a vault note into its parts and put it back together. Pure text, no files.

A note looks like this:

    ---
    summary: Python preferences and tooling
    created: 2026-11-21
    updated: 2026-11-24
    ---
    # Python

    ## Graph connections
    - part_of:: [[coding]]

    ## Tooling
    - Uses uv for projects [added: 2026-11-21]

Everything before the first `##` heading is the "preamble" (usually the `# Title`).
Each `##` heading starts a section; `###` headings belong to the section above them.
"""

import hashlib
import re
from dataclasses import dataclass, field
from datetime import date

import yaml

GRAPH_CONNECTIONS = "Graph connections"

_FRONTMATTER_PATTERN = re.compile(r"\A---\n(.*?)\n---\n?", re.DOTALL)
# These patterns run on text from agents, so they must stay fast on any input: an odd line
# (e.g. 100,000 spaces) must not freeze the server. Dates are trimmed later, so the date
# patterns stop at the next bracket or line break instead of skipping spaces first.
_SECTION_HEADING_PATTERN = re.compile(r"^## (.*\S)\s*$")
_RELATION_PATTERN = re.compile(r"^\s*-\s*([a-z][a-z0-9_]*)::\s*\[\[([^\]]+)\]\]\s*$")
_FACT_LINE_PATTERN = re.compile(r"^\s*- ")
# A line with this start opens or closes a code block; inside one, "## " is not a heading.
CODE_FENCE = "```"
_ADDED_TAG = "[added:"
_ADDED_DATE_PATTERN = re.compile(r"\[added:([^\[\]\n]*)\]")
_EXPIRY_DATE_PATTERN = re.compile(r"\[expires:([^\[\]\n]*)\]")
_ISO_DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")
_FIRST_LINE_MAX_LENGTH = 80
_HASH_LENGTH = 12


@dataclass
class Section:
    """One `##` section: its heading and the text below it (without the heading line)."""

    heading: str
    body: str


@dataclass(frozen=True)
class Relation:
    """A typed link, written as `- part_of:: [[coding]]` (subject = the note it is in)."""

    kind: str
    target: str


@dataclass
class Note:
    """A parsed vault note."""

    frontmatter: dict[str, str] = field(default_factory=dict)
    preamble: str = ""
    sections: list[Section] = field(default_factory=list)

    def find_section(self, heading: str) -> Section | None:
        return next((section for section in self.sections if section.heading == heading), None)

    @property
    def relations(self) -> list[Relation]:
        graph_section = self.find_section(GRAPH_CONNECTIONS)
        return parse_relations(graph_section.body) if graph_section else []


# --- Parsing ----------------------------------------------------------------------------------


def parse_note(text: str) -> Note:
    """Split note text into frontmatter, preamble and `##` sections."""
    frontmatter, rest = _split_frontmatter(text)

    # Each block is (heading, lines). The first block has no heading: it is the preamble.
    blocks: list[tuple[str | None, list[str]]] = [(None, [])]
    inside_code_block = False
    for line in rest.splitlines():
        if line.startswith(CODE_FENCE):
            inside_code_block = not inside_code_block
        heading = None if inside_code_block else _SECTION_HEADING_PATTERN.match(line)
        if heading:
            blocks.append((heading.group(1), []))
        else:
            blocks[-1][1].append(line)

    preamble = _clean_block("\n".join(blocks[0][1]))
    sections = [
        Section(heading=heading, body=_clean_block("\n".join(lines)))
        for heading, lines in blocks[1:]
        if heading is not None
    ]
    return Note(frontmatter=frontmatter, preamble=preamble, sections=sections)


def parse_relations(text: str) -> list[Relation]:
    """Read all `- kind:: [[target]]` lines from a block of text."""
    relations = []
    for line in text.splitlines():
        match = _RELATION_PATTERN.match(line)
        if match:
            relations.append(Relation(kind=match.group(1), target=match.group(2).strip()))
    return relations


def _split_frontmatter(text: str) -> tuple[dict[str, str], str]:
    match = _FRONTMATTER_PATTERN.match(text)
    if not match:
        return {}, text
    loaded = yaml.safe_load(match.group(1)) or {}
    # YAML turns "2026-11-21" into a date object; we keep every value as plain text.
    frontmatter = {str(key): str(value) for key, value in loaded.items()}
    return frontmatter, text[match.end() :]


def _clean_block(text: str) -> str:
    return text.strip("\n")


# --- Rendering --------------------------------------------------------------------------------


def render_note(note: Note) -> str:
    """Put a note back together as Markdown text."""
    blocks = [note.preamble] if note.preamble else []
    for section in note.sections:
        block = f"## {section.heading}"
        if section.body:
            block += f"\n{section.body}"
        blocks.append(block)
    body = "\n\n".join(blocks) + "\n"

    if not note.frontmatter:
        return body
    # No line width limit: PyYAML would otherwise wrap long summaries after 80 characters.
    yaml_text = yaml.safe_dump(
        note.frontmatter, sort_keys=False, allow_unicode=True, width=float("inf")
    )
    return f"---\n{yaml_text}---\n{body}"


# --- Small helpers used by the vault ----------------------------------------------------------


def section_hash(body: str) -> str:
    """Short fingerprint of a section's text. Changes whenever the text changes."""
    return hashlib.sha256(body.encode("utf-8")).hexdigest()[:_HASH_LENGTH]


def first_line(body: str) -> str:
    """The first non-empty line of a section, shortened. Used in the table of contents."""
    for line in body.splitlines():
        stripped = line.strip()
        if stripped:
            if len(stripped) <= _FIRST_LINE_MAX_LENGTH:
                return stripped
            return stripped[: _FIRST_LINE_MAX_LENGTH - 1] + "…"
    return ""


def add_missing_dates(body: str, today: date) -> str:
    """Append `[added: today]` to every fact line that has no date yet.

    Relation lines (`- kind:: [[target]]`) are links, not facts, so they get no date. Code blocks
    stay as they are.
    """
    lines = body.splitlines()
    in_code = _code_block_lines(lines)
    dated_lines = []
    for position, line in enumerate(lines):
        is_fact = _FACT_LINE_PATTERN.match(line) and not _RELATION_PATTERN.match(line)
        if is_fact and position not in in_code and _ADDED_TAG not in line:
            line = f"{line.rstrip()} [added: {today.isoformat()}]"
        dated_lines.append(line)
    return "\n".join(dated_lines)


def contains_section_heading(text: str) -> bool:
    """True if the text would start a new `##` section when inserted into a note."""
    return any(_SECTION_HEADING_PATTERN.match(line) for line in text.splitlines())


# --- Dates of facts (used by the daily cleanup) -----------------------------------------------


def parse_date(text: str) -> date | None:
    """A date like '2026-11-21', or None if the text is not a real date in this form."""
    text = text.strip()
    if not _ISO_DATE_PATTERN.fullmatch(text):
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:  # right form, but no real date, e.g. 2027-13-40
        return None


def newest_added_date(body: str) -> date | None:
    """When the newest fact of a section was added."""
    dates = [parse_date(text) for text in _ADDED_DATE_PATTERN.findall(body)]
    return max((day for day in dates if day), default=None)


def has_invalid_expiry_date(body: str) -> bool:
    return any(parse_date(text) is None for text in _EXPIRY_DATE_PATTERN.findall(body))


def split_expired(body: str, today: date) -> tuple[str, str]:
    """Split a section into (text to keep, expired facts).

    A fact is expired the day after its `[expires]` date. Lines indented below a fact belong to
    it and go with it. A fact with an invalid date is kept, and so is everything in a code block:
    removing a single fence line would leave the block open and hide the rest of the note.
    """
    lines = body.splitlines()
    in_code = _code_block_lines(lines)
    expired: set[int] = set()
    for position, line in enumerate(lines):
        if position not in in_code and _is_expired(line, today):
            start = _fact_start(lines, position)
            expired.update(range(start, _fact_end(lines, start)))

    kept_lines = [line for position, line in enumerate(lines) if position not in expired]
    expired_lines = [lines[position] for position in sorted(expired)]
    return _clean_block("\n".join(kept_lines)), "\n".join(expired_lines)


def fact_positions(body: str, text: str) -> list[int]:
    """Positions of the list lines of a section that contain `text`, outside code blocks."""
    lines = body.splitlines()
    in_code = _code_block_lines(lines)
    return [
        position
        for position, line in enumerate(lines)
        if position not in in_code and _FACT_LINE_PATTERN.match(line) and text in line
    ]


def split_fact(body: str, position: int) -> tuple[str, str]:
    """Split a section into (text to keep, the fact at `position`).

    Like an expired fact, the lines indented below it go with it, and its parent point stays.
    """
    lines = body.splitlines()
    end = _fact_end(lines, position)
    kept = lines[:position] + lines[end:]
    return _clean_block("\n".join(kept)), "\n".join(lines[position:end])


def _is_expired(line: str, today: date) -> bool:
    dates = [parse_date(text) for text in _EXPIRY_DATE_PATTERN.findall(line)]
    return any(dates) and all(day < today for day in dates if day)


def _fact_start(lines: list[str], position: int) -> int:
    """The list line a line belongs to: itself, or the fact it is indented below."""
    if _FACT_LINE_PATTERN.match(lines[position]):
        return position
    for above in range(position - 1, -1, -1):
        if not lines[above].strip():
            break
        if _FACT_LINE_PATTERN.match(lines[above]) and _indent(lines[above]) < _indent(
            lines[position]
        ):
            return above
    return position


def _fact_end(lines: list[str], start: int) -> int:
    """The first line after a fact and everything indented below it."""
    end = start + 1
    while end < len(lines) and lines[end].strip() and _indent(lines[end]) > _indent(lines[start]):
        end += 1
    return end


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip())


def _code_block_lines(lines: list[str]) -> set[int]:
    """Positions of the lines that open, close or sit inside a code block."""
    positions = set()
    inside = False
    for position, line in enumerate(lines):
        is_fence = line.startswith(CODE_FENCE)
        if inside or is_fence:
            positions.add(position)
        if is_fence:
            inside = not inside
    return positions
