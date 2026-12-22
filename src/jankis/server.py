"""Server: exposes the vault to agents as MCP tools (thin layer over the other modules)."""

import base64
import logging
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from importlib.resources import files
from pathlib import Path
from typing import Annotated, Literal

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from mcp.types import Icon, ToolAnnotations
from pydantic import BaseModel, Field

from jankis import agent_texts
from jankis.auth import create_auth_provider
from jankis.backup import backup_warning
from jankis.config import LOCALHOST, ConfigError, Mode, Settings, load_settings
from jankis.graph import build_map, build_rules, build_toc
from jankis.guards import (
    CONSTITUTION_FILE,
    SIZE_LIMITS,
    GuardError,
    note_file_name,
    short_note_name,
)
from jankis.maintenance import start_daily_cleanup
from jankis.markdown import Relation
from jankis.skills import MAIN_FILE, VaultSkillsProvider, pack_skill, read_skill_file
from jankis.vault import Vault, VaultError

SERVER_NAME = "jankis"
WEBSITE_URL = "https://github.com/lbergold-dev/jankis"

_READ_ONLY = ToolAnnotations(read_only_hint=True, idempotent_hint=True)
_CHANGES_CONTENT = ToolAnnotations(read_only_hint=False, destructive_hint=False)
_REMOVES_CONTENT = ToolAnnotations(read_only_hint=False, destructive_hint=True)


class RelationInput(BaseModel):
    """A typed link from the new note to another note or a skill."""

    kind: str = Field(description="snake_case relation type, e.g. 'part_of'")
    target: str = Field(description="note name, e.g. 'coding', or skill, e.g. 'skills/goodnotes'")


# Tool parameters with a short description each (texts in agent_texts.py).
NoteName = Annotated[str, Field(description=agent_texts.PARAM_NOTE)]
NewNoteName = Annotated[str, Field(description=agent_texts.PARAM_NEW_NOTE)]
Heading = Annotated[str, Field(description=agent_texts.PARAM_HEADING)]
Content = Annotated[str, Field(description=agent_texts.PARAM_CONTENT)]
WriteHash = Annotated[str, Field(description=agent_texts.PARAM_WRITE_HASH)]
ArchiveHeading = Annotated[str, Field(description=agent_texts.PARAM_ARCHIVE_HEADING)]
ArchiveHash = Annotated[str, Field(description=agent_texts.PARAM_ARCHIVE_HASH)]
ArchiveFact = Annotated[str, Field(description=agent_texts.PARAM_ARCHIVE_FACT)]
Title = Annotated[str, Field(description=agent_texts.PARAM_TITLE)]
Summary = Annotated[str, Field(description=agent_texts.PARAM_SUMMARY)]
Relations = Annotated[list[RelationInput], Field(description=agent_texts.PARAM_RELATIONS)]
SkillName = Annotated[str, Field(description=agent_texts.PARAM_SKILL)]
SkillFile = Annotated[str, Field(description=agent_texts.PARAM_SKILL_FILE)]
SkillPart = Annotated[int, Field(description=agent_texts.PARAM_SKILL_PART)]


def create_server(settings: Settings, vault: Vault | None = None) -> FastMCP:
    """Build the MCP server. Login is only active in server mode."""
    vault = vault or Vault(settings.vault_path)
    instructions = load_instructions(settings.vault_path)
    vault.write_maintenance_note(agent_texts.MAINTENANCE_SUMMARY, agent_texts.MAINTENANCE)
    auth = create_auth_provider(settings.github) if settings.github else None

    server = FastMCP(
        name=SERVER_NAME,
        instructions=instructions,
        auth=auth,
        icons=server_icons(),
        website_url=WEBSITE_URL,
        providers=[VaultSkillsProvider(vault.root)],
    )
    _register_read_tools(server, vault, settings.git_backup)
    _register_skill_tools(server, vault)
    _register_write_tools(server, vault)
    _register_prompts(server, vault)
    return server


def server_icons() -> list[Icon]:
    """The Jankis mark, embedded as data URIs: clients that show icons need no extra request.

    PNG first, because the MCP spec only requires clients that show icons to support PNG and
    JPEG; SVG for clients that can scale it. Claude shows the favicon of the domain instead
    (ts.net); other clients may use these.
    """
    return [
        _embedded_icon("icon.png", "image/png", "64x64"),
        _embedded_icon("icon.svg", "image/svg+xml", "any"),
    ]


def _embedded_icon(file_name: str, mime_type: str, size: str) -> Icon:
    data = base64.b64encode((files("jankis") / file_name).read_bytes()).decode("ascii")
    return Icon(src=f"data:{mime_type};base64,{data}", mimeType=mime_type, sizes=[size])


def load_instructions(vault_path: Path) -> str:
    """AGENTS.md is sent to every agent as instructions. Without it, the server does not start."""
    constitution = vault_path / CONSTITUTION_FILE
    if not constitution.is_file():
        raise ConfigError(f"{CONSTITUTION_FILE} is missing in the vault ({vault_path}).")
    return constitution.read_text(encoding="utf-8")


@contextmanager
def _agent_friendly_errors() -> Iterator[None]:
    """Turn our own errors into tool errors, so the agent sees a clear message, not a crash."""
    try:
        yield
    except (GuardError, VaultError) as error:
        raise ToolError(str(error)) from error


def _register_read_tools(server: FastMCP, vault: Vault, git_backup: bool) -> None:
    @server.tool(description=agent_texts.GET_GRAPH, annotations=_READ_ONLY)
    def get_graph() -> str:
        with _agent_friendly_errors():
            rules, graph = build_rules(vault), build_map(vault)
        warning = backup_warning(vault.root, datetime.now()) if git_backup else ""
        answer = f"{rules}\n\n{graph}" if rules else graph
        return f"{warning}\n{answer}" if warning else answer

    @server.tool(description=agent_texts.GET_TOC, annotations=_READ_ONLY)
    def get_toc(note: NoteName) -> str:
        with _agent_friendly_errors():
            return build_toc(vault, note)

    @server.tool(description=agent_texts.READ_SECTION, annotations=_READ_ONLY)
    def read_section(note: NoteName, heading: Heading) -> str:
        with _agent_friendly_errors():
            section = vault.read_section(note, heading)
        return f"hash: {section.hash}\n{_size_line(vault, note)}\n{section.body}"


def _size_line(vault: Vault, note: str) -> str:
    """For notes with a limit: how full they are, so the agent sees its room before changing a
    rule. Models count characters badly, so the server tells them."""
    limit = SIZE_LIMITS.get(note_file_name(note))
    if limit is None:
        return ""
    return (
        f"size: {short_note_name(note)} has {vault.note_length(note):,} of {limit:,} characters\n"
    )


def _register_skill_tools(server: FastMCP, vault: Vault) -> None:
    """For apps that cannot load real skills yet, and for scripts, which need a real folder."""

    @server.tool(description=agent_texts.READ_SKILL, annotations=_READ_ONLY)
    def read_skill(skill: SkillName, file: SkillFile = MAIN_FILE, part: SkillPart = 1) -> str:
        with _agent_friendly_errors():
            return read_skill_file(vault.root, skill, file, part)

    @server.tool(description=agent_texts.GET_SKILL_PACKAGE, annotations=_READ_ONLY)
    def get_skill_package(skill: SkillName) -> str:
        with _agent_friendly_errors():
            return pack_skill(vault.root, skill)


def _register_write_tools(server: FastMCP, vault: Vault) -> None:
    # Optional parameters are plain strings with an empty default (not "string or null"):
    # some clients, e.g. Gemini-based ones, reject nullable schemas.

    @server.tool(description=agent_texts.WRITE_SECTION, annotations=_CHANGES_CONTENT)
    def write_section(
        note: NoteName, heading: Heading, content: Content, expected_hash: WriteHash = ""
    ) -> str:
        with _agent_friendly_errors():
            section = vault.write_section(note, heading, content, expected_hash or None)
        return (
            f"Saved. hash: {section.hash}\n"
            f"{confirmation('Saved to', note, heading)}\n\n{section.body}"
        )

    @server.tool(description=agent_texts.CREATE_NOTE, annotations=_CHANGES_CONTENT)
    def create_note(note: NewNoteName, title: Title, summary: Summary, relations: Relations) -> str:
        with _agent_friendly_errors():
            vault.create_note(
                note, title, summary, [Relation(kind=r.kind, target=r.target) for r in relations]
            )
        return (
            f"Created {short_note_name(note)}. Add its content with write_section.\n"
            f"{confirmation('Saved to', note)}"
        )

    @server.tool(description=agent_texts.UPDATE_SUMMARY, annotations=_CHANGES_CONTENT)
    def update_summary(note: NoteName, summary: Summary) -> str:
        with _agent_friendly_errors():
            vault.update_summary(note, summary)
        return f"Summary updated.\n{confirmation('Saved to', note, 'summary')}"

    @server.tool(description=agent_texts.ARCHIVE, annotations=_REMOVES_CONTENT)
    def archive(
        note: NoteName,
        heading: ArchiveHeading = "",
        expected_hash: ArchiveHash = "",
        fact: ArchiveFact = "",
    ) -> str:
        with _agent_friendly_errors():
            if not heading:
                if fact.strip():  # never archive the whole note when only a fact was meant
                    raise VaultError("Archiving a fact needs the heading of its section.")
                vault.archive_note(note)
                return f"Archived the whole note.\n{confirmation('Archived', note)}"
            vault.archive_section(note, heading, expected_hash, fact)
        archived = "the fact" if fact.strip() else "the section"
        return f"Archived {archived}.\n{confirmation('Archived', note, heading)}"


def confirmation(action: str, note: str, heading: str = "") -> str:
    """The ready-made 🧠 line for the agent's answer. Data only: the instruction to use it
    lives in the tool descriptions, because agents rightly do not follow orders in tool output."""
    target = f"{short_note_name(note)}#{heading}" if heading else short_note_name(note)
    return f"confirmation: 🧠 {action} {target}"


def _register_prompts(server: FastMCP, vault: Vault) -> None:
    @server.prompt(name="maintenance", description="Clean up and reorganize the knowledge base.")
    def maintenance() -> str:
        vault.access_log.pause()
        return agent_texts.MAINTENANCE


def main() -> None:
    """Start the server. It always listens on localhost only; Tailscale Funnel exposes it."""
    _show_jankis_log_messages()
    settings = load_settings()
    vault = Vault(settings.vault_path)
    server = create_server(settings, vault)
    # The same vault object, so the cleanup shares its write lock with the tools.
    start_daily_cleanup(vault, settings.stale_after_days)
    print(f"Starting {SERVER_NAME} in {settings.mode} mode on {LOCALHOST}:{settings.port}")
    server.run(
        transport="http",
        host=LOCALHOST,
        port=settings.port,
        host_origin_protection=host_origin_protection(settings.mode),
    )


def host_origin_protection(mode: Mode) -> Literal["auto", False]:
    """Whether FastMCP turns away requests that are addressed to another host or come from a
    foreign web page.

    Local mode has no login, so it needs this check: otherwise a web page open in the browser
    could reach the server through DNS rebinding and read or change the vault. In server mode
    every request arrives through Funnel under the public name, and the login protects it.
    """
    return "auto" if mode is Mode.LOCAL else False


def _show_jankis_log_messages() -> None:
    """Print our own log messages (e.g. rejected clients) next to the server output."""
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(levelname)s:  %(name)s: %(message)s"))
    jankis_logger = logging.getLogger("jankis")
    jankis_logger.addHandler(handler)
    jankis_logger.setLevel(logging.INFO)


if __name__ == "__main__":
    main()
