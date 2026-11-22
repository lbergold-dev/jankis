"""What agents read must reach every client: within length limits, simple schemas, 🧠 line."""

import asyncio
import json
import shutil
from pathlib import Path
from typing import Any

import pytest
from fastmcp import Client, FastMCP

from jankis.config import Mode, Settings
from jankis.guards import CONVENTIONS_LIMIT
from jankis.server import create_server

TEMPLATE = Path(__file__).parent.parent / "vault-template"
START_NOTES = ("00-me", "01-current-missions", "conventions", "proposals")

# Claude Code cuts server instructions and every tool description after this many characters.
CLIENT_TEXT_LIMIT = 2048
# OpenAI: the first 512 characters of the instructions should stand on their own.
INSTRUCTIONS_CORE = 512


@pytest.fixture
def server(tmp_path: Path) -> FastMCP:
    """A fresh vault, made from the template exactly as a new user would."""
    shutil.copytree(TEMPLATE, tmp_path, dirs_exist_ok=True)
    return create_server(Settings(mode=Mode.LOCAL, port=8000, vault_path=tmp_path, github=None))


def list_tools(server: FastMCP) -> list[Any]:
    async def run() -> list[Any]:
        async with Client(server) as client:
            return await client.list_tools()

    return asyncio.run(run())


def call(server: FastMCP, tool: str, **arguments: Any) -> str:
    async def run() -> str:
        async with Client(server) as client:
            return (await client.call_tool(tool, arguments)).data

    return asyncio.run(run())


# --- Length limits ---------------------------------------------------------------------------


def test_agents_md_is_not_cut_by_any_client() -> None:
    text = (TEMPLATE / "AGENTS.md").read_text(encoding="utf-8")
    assert len(text) <= CLIENT_TEXT_LIMIT


def test_agents_md_core_comes_first() -> None:
    """Clients that read only the start still learn what Jankis is and to call get_graph."""
    core = (TEMPLATE / "AGENTS.md").read_text(encoding="utf-8")[:INSTRUCTIONS_CORE]
    assert "knowledge base" in core
    assert "get_graph" in core


def test_conventions_template_fits_its_limit() -> None:
    assert len((TEMPLATE / "conventions.md").read_text(encoding="utf-8")) <= CONVENTIONS_LIMIT


def test_fresh_vault_shows_every_start_note_without_broken_links(server: FastMCP) -> None:
    graph = call(server, "get_graph")
    for note in START_NOTES:
        assert f"\n{note} | " in graph, note
    assert graph.count("⚠") == graph.splitlines()[0].count("⚠")  # only the legend has marks


def test_every_tool_description_is_not_cut_by_any_client(server: FastMCP) -> None:
    for tool in list_tools(server):
        assert len(tool.description or "") <= CLIENT_TEXT_LIMIT, tool.name


# --- Schemas every client accepts ------------------------------------------------------------


def test_tool_schemas_have_no_nullable_or_referenced_types(server: FastMCP) -> None:
    """Gemini-based clients reject 'string or null' unions; some clients cannot follow $ref."""
    for tool in list_tools(server):
        schema = json.dumps(tool.input_schema)
        assert '"null"' not in schema, tool.name
        assert "$ref" not in schema, tool.name


# --- The 🧠 line comes ready-made from every write tool ---------------------------------------


def test_write_tools_return_the_confirmation_line(server: FastMCP) -> None:
    created = call(
        server, "create_note", note="coding.md", title="Coding", summary="Hub",
        relations=[{"kind": "belongs_to", "target": "00-me"}],
    )
    assert "confirmation: 🧠 Saved to coding" in created

    written = call(server, "write_section", note="coding", heading="Style", content="- Clean")
    assert "confirmation: 🧠 Saved to coding#Style" in written

    summary = call(server, "update_summary", note="coding", summary="Programming hub")
    assert "confirmation: 🧠 Saved to coding#summary" in summary

    hash_line = next(line for line in written.splitlines() if line.startswith("Saved. hash: "))
    archived = call(
        server, "archive", note="coding", heading="Style",
        expected_hash=hash_line.removeprefix("Saved. hash: "),
    )
    assert "confirmation: 🧠 Archived coding#Style" in archived

    assert "confirmation: 🧠 Archived coding" in call(server, "archive", note="coding")


def test_write_tools_tell_the_agent_how_to_use_the_line(server: FastMCP) -> None:
    """The instruction sits in the description (trusted), the result only carries the text."""
    descriptions = {tool.name: tool.description or "" for tool in list_tools(server)}
    for name in ("write_section", "create_note", "update_summary", "archive"):
        assert "🧠" in descriptions[name], name
