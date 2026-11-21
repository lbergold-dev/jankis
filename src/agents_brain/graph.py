"""Graph: builds the navigation map and the table of contents. Read-only, written for agents.

The map is the first thing an agent loads: one short line per note, so it can decide where to
look without opening anything. The table of contents is the second step: what is inside a note.
"""

from dataclasses import dataclass

from agents_brain.guards import CONSTITUTION_FILE, note_file_name
from agents_brain.markdown import GRAPH_CONNECTIONS, Relation, first_line
from agents_brain.vault import Vault

ARCHIVED_MARK = "⚠ archived"  # the linked note was archived on purpose
MISSING_MARK = "⚠ missing"  # the linked note never existed (or was deleted by hand)
_MAP_HEADER = (
    "note | summary | relations  "
    "(⚠ archived = linked note was archived on purpose; ⚠ missing = it does not exist)"
)
_NO_SUMMARY = "(no summary yet)"


@dataclass(frozen=True)
class _LinkChecker:
    """Knows which notes are active and which are archived, to mark broken links."""

    active: set[str]
    archived: set[str]

    @classmethod
    def for_vault(cls, vault: Vault) -> "_LinkChecker":
        return cls(active=set(vault.note_names()), archived=set(vault.archived_note_names()))

    def mark(self, target: str) -> str:
        note = note_file_name(target.split("#", 1)[0])  # 'coding#Python' -> 'coding.md'
        if note in self.active:
            return ""
        return ARCHIVED_MARK if note in self.archived else MISSING_MARK


def build_map(vault: Vault) -> str:
    """One line per note: name | summary | relations. Broken links are marked."""
    links = _LinkChecker.for_vault(vault)
    lines = [_MAP_HEADER]
    for name in vault.note_names():
        if name == CONSTITUTION_FILE:
            continue  # agents already receive AGENTS.md as their instructions
        note = vault.read_note(name)
        summary = note.frontmatter.get("summary", _NO_SUMMARY)
        lines.append(f"{_short_name(name)} | {summary} | {_format_relations(note.relations, links)}")
    return "\n".join(lines)


def build_toc(vault: Vault, name: str) -> str:
    """Summary, dates, relations and every `##` section with its first line."""
    name = note_file_name(name)
    note = vault.read_note(name)
    links = _LinkChecker.for_vault(vault)
    frontmatter = note.frontmatter

    lines = [
        f"{_short_name(name)}: {frontmatter.get('summary', _NO_SUMMARY)}",
        f"created {frontmatter.get('created', '?')} · updated {frontmatter.get('updated', '?')}",
        f"relations: {_format_relations(note.relations, links)}",
        "sections:",
    ]
    for section in note.sections:
        if section.heading == GRAPH_CONNECTIONS:
            continue  # already shown as relations above
        lines.append(f"- {section.heading}: {first_line(section.body)}")
    return "\n".join(lines)


def _format_relations(relations: list[Relation], links: _LinkChecker) -> str:
    if not relations:
        return "—"
    formatted = []
    for relation in relations:
        mark = links.mark(relation.target)
        formatted.append(f"{relation.kind} → {relation.target}" + (f" {mark}" if mark else ""))
    return ", ".join(formatted)


def _short_name(file_name: str) -> str:
    """Show notes the way links are written: 'coding', not 'coding.md'."""
    return file_name.removesuffix(".md")
