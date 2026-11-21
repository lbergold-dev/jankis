"""Graph: builds the navigation map and the table of contents. Read-only, written for agents.

The map is the first thing an agent loads: one short line per note, so it can decide where to
look without opening anything. The table of contents is the second step: what is inside a note.
"""

from agents_brain.guards import CONSTITUTION_FILE
from agents_brain.markdown import GRAPH_CONNECTIONS, Relation, first_line
from agents_brain.vault import Vault

MISSING_MARK = "⚠ missing"
_NO_SUMMARY = "(no summary yet)"


def build_map(vault: Vault) -> str:
    """One line per note: name | summary | relations. Dead links are marked."""
    existing_notes = set(vault.note_names())
    lines = ["note | summary | relations  (⚠ missing = linked note does not exist)"]
    for name in vault.note_names():
        if name == CONSTITUTION_FILE:
            continue  # agents already receive AGENTS.md as their instructions
        note = vault.read_note(name)
        summary = note.frontmatter.get("summary", _NO_SUMMARY)
        relations = _format_relations(note.relations, existing_notes)
        lines.append(f"{name} | {summary} | {relations}")
    return "\n".join(lines)


def build_toc(vault: Vault, name: str) -> str:
    """Summary, dates, relations and every `##` section with its first line."""
    note = vault.read_note(name)
    existing_notes = set(vault.note_names())
    frontmatter = note.frontmatter

    lines = [
        f"{name}: {frontmatter.get('summary', _NO_SUMMARY)}",
        f"created {frontmatter.get('created', '?')} · updated {frontmatter.get('updated', '?')}",
        f"relations: {_format_relations(note.relations, existing_notes)}",
        "sections:",
    ]
    for section in note.sections:
        if section.heading == GRAPH_CONNECTIONS:
            continue  # already shown as relations above
        lines.append(f"- {section.heading}: {first_line(section.body)}")
    return "\n".join(lines)


def _format_relations(relations: list[Relation], existing_notes: set[str]) -> str:
    if not relations:
        return "—"
    return ", ".join(_format_relation(relation, existing_notes) for relation in relations)


def _format_relation(relation: Relation, existing_notes: set[str]) -> str:
    text = f"{relation.kind} → {relation.target}"
    if _target_note(relation.target) not in existing_notes:
        text += f" {MISSING_MARK}"
    return text


def _target_note(target: str) -> str:
    """'coding#Python' and 'coding' both point to the note 'coding.md'."""
    note_name = target.split("#", 1)[0].strip()
    return note_name if note_name.endswith(".md") else f"{note_name}.md"
