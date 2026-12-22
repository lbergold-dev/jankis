"""Graph: builds the navigation map and the table of contents. Read-only, written for agents.

The map is the first thing an agent loads: one short line per note and per skill, so it can decide
where to look without opening anything. The table of contents is the second step: what is inside
a note.
"""

from dataclasses import dataclass
from textwrap import shorten

from jankis.guards import (
    AGENT_RULES_FILE,
    CONSTITUTION_FILE,
    SKILLS_FOLDER,
    is_skill_link,
    note_file_name,
    short_note_name,
)
from jankis.markdown import GRAPH_CONNECTIONS, Relation, first_line
from jankis.skills import Skills, load_skills
from jankis.vault import ONE_LINE_LIMIT, Vault

ARCHIVED_MARK = "⚠ archived"  # the linked note was archived on purpose
MISSING_MARK = "⚠ missing"  # the linked note or skill never existed (or was deleted by hand)
BROKEN_SKILL_MARK = "⚠ cannot be loaded:"
_MAP_HEADER = (
    "note | summary | relations  "
    "(⚠ archived = linked note was archived on purpose; ⚠ missing = it does not exist)"
)
_SKILLS_HEADER = "skill | what it is for"
_NO_SUMMARY = "(no summary yet)"
_RULES_HEADER = "Rules for agents, written by the user (note agent-rules):"


@dataclass(frozen=True)
class _LinkChecker:
    """Knows which notes and skills there are, to mark broken links."""

    active: set[str]
    archived: set[str]
    skills: set[str]

    @classmethod
    def for_vault(cls, vault: Vault, skills: Skills) -> "_LinkChecker":
        return cls(
            active=set(vault.note_names()),
            archived=set(vault.archived_note_names()),
            skills={_skill_link(name) for name in [*skills.valid, *skills.broken]},
        )

    def mark(self, target: str) -> str:
        if is_skill_link(target):
            return "" if target in self.skills else MISSING_MARK
        note = note_file_name(target.split("#", 1)[0])  # 'coding#Python' -> 'coding.md'
        if note in self.active:
            return ""
        return ARCHIVED_MARK if note in self.archived else MISSING_MARK


def build_rules(vault: Vault) -> str:
    """The user's rules for agents, shown above the map. Empty without the note or any rule.

    Agents open a note only when they think it matters, so rules for every chat come by themselves.
    """
    if AGENT_RULES_FILE not in vault.note_names():
        return ""
    sections = vault.read_note(AGENT_RULES_FILE).sections
    rules = [section.body for section in sections if section.heading != GRAPH_CONNECTIONS]
    text = "\n".join(body for body in rules if body)
    return f"{_RULES_HEADER}\n{text}" if text else ""


def build_map(vault: Vault) -> str:
    """One line per note: name | summary | relations. Then one line per skill. Broken links are
    marked."""
    skills = load_skills(vault.root)
    links = _LinkChecker.for_vault(vault, skills)
    lines = [_MAP_HEADER]
    for name in vault.note_names():
        if name == CONSTITUTION_FILE:
            continue  # agents already receive AGENTS.md as their instructions
        note = vault.read_note(name)
        summary = note.frontmatter.get("summary", _NO_SUMMARY)
        relations = _format_relations(note.relations, links)
        lines.append(f"{short_note_name(name)} | {summary} | {relations}")
    skill_lines = _build_skill_lines(skills)
    if skill_lines:
        lines += ["", _SKILLS_HEADER, *skill_lines]
    return "\n".join(lines)


def _build_skill_lines(skills: Skills) -> list[str]:
    """The start of each skill's own description: a second text for the map could get outdated."""
    texts = {name: skill.description for name, skill in skills.valid.items()}
    texts |= {name: f"{BROKEN_SKILL_MARK} {reason}" for name, reason in skills.broken.items()}
    return [
        f"{_skill_link(name)} | {shorten(text, ONE_LINE_LIMIT, placeholder=' …')}"
        for name, text in sorted(texts.items())
    ]


def _skill_link(name: str) -> str:
    """The name of a skill the way links and the map write it: 'skills/goodnotes'."""
    return f"{SKILLS_FOLDER}/{name}"


def build_toc(vault: Vault, name: str) -> str:
    """Summary, dates, relations and every `##` section with its first line."""
    name = note_file_name(name)
    note = vault.read_note(name)
    links = _LinkChecker.for_vault(vault, load_skills(vault.root))
    frontmatter = note.frontmatter

    lines = [
        f"{short_note_name(name)}: {frontmatter.get('summary', _NO_SUMMARY)}",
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
