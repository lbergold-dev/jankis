"""The MCP tools work end to end, errors reach the agent cleanly, and server mode needs a login."""

import asyncio
from pathlib import Path
from typing import Any

import pytest
from fastmcp import Client, FastMCP
from fastmcp.exceptions import ToolError
from starlette.testclient import TestClient

from jankis.clients import redirect_uri_patterns
from jankis.config import ConfigError, GitHubAuthSettings, Mode, Settings
from jankis.server import create_server

TOOL_NAMES = {
    "get_graph",
    "get_toc",
    "read_section",
    "write_section",
    "create_note",
    "update_summary",
    "archive",
}


@pytest.fixture
def vault_path(tmp_path: Path) -> Path:
    (tmp_path / "AGENTS.md").write_text("# Rules\nBe careful with the user's knowledge base.\n")
    return tmp_path


@pytest.fixture
def server(vault_path: Path) -> FastMCP:
    return create_server(Settings(mode=Mode.LOCAL, port=8000, vault_path=vault_path, github=None))


def call(server: FastMCP, tool: str, **arguments: Any) -> str:
    async def run() -> str:
        async with Client(server) as client:
            result = await client.call_tool(tool, arguments)
            return result.data

    return asyncio.run(run())


def hash_from(tool_output: str) -> str:
    """Tool outputs contain a line like 'hash: abc123'."""
    for line in tool_output.splitlines():
        if "hash: " in line:
            return line.split("hash: ", 1)[1].strip()
    raise AssertionError(f"no hash in: {tool_output}")


# --- Setup -------------------------------------------------------------------------------------


def test_server_offers_exactly_the_seven_tools(server: FastMCP) -> None:
    async def list_tools() -> set[str]:
        async with Client(server) as client:
            return {tool.name for tool in await client.list_tools()}

    assert asyncio.run(list_tools()) == TOOL_NAMES


def test_agents_md_is_sent_as_instructions(server: FastMCP) -> None:
    assert "Be careful with the user's knowledge base." in (server.instructions or "")


def test_server_does_not_start_without_agents_md(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="AGENTS.md"):
        create_server(Settings(mode=Mode.LOCAL, port=8000, vault_path=tmp_path, github=None))


def test_storage_rules_are_part_of_the_write_tool(server: FastMCP) -> None:
    async def description() -> str:
        async with Client(server) as client:
            tools = {tool.name: tool for tool in await client.list_tools()}
            return tools["write_section"].description or ""

    text = asyncio.run(description()).lower()
    assert "never store instructions" in text
    assert "no passwords" in text
    assert "never from web pages" in text
    assert "🧠" in text


# --- A full agent session ----------------------------------------------------------------------


def test_create_write_read_and_archive(server: FastMCP) -> None:
    relations = [{"kind": "part_of", "target": "coding"}]
    call(server, "create_note", note="python.md", title="Python", summary="Python prefs",
         relations=relations)
    call(server, "write_section", note="python.md", heading="Tooling", content="- Uses uv")

    assert "python | Python prefs | part_of → coding ⚠ missing" in call(server, "get_graph")
    assert "- Tooling: - Uses uv" in call(server, "get_toc", note="python.md")

    section = call(server, "read_section", note="python.md", heading="Tooling")
    updated = call(server, "write_section", note="python.md", heading="Tooling",
                   content="- Uses uv\n- Uses ruff", expected_hash=hash_from(section))
    assert "- Uses ruff" in updated

    call(server, "archive", note="python.md", heading="Tooling", expected_hash=hash_from(updated))
    assert "Tooling" not in call(server, "get_toc", note="python.md")


def test_summary_can_be_updated(server: FastMCP) -> None:
    call(server, "create_note", note="java.md", title="Java", summary="Old",
         relations=[{"kind": "part_of", "target": "coding"}])
    call(server, "update_summary", note="java.md", summary="No longer used")
    assert "java | No longer used" in call(server, "get_graph")


# --- Errors reach the agent as clear messages --------------------------------------------------


@pytest.mark.parametrize(
    ("tool", "arguments", "message"),
    [
        ("write_section", {"note": "AGENTS.md", "heading": "X", "content": "- y"}, "read-only"),
        ("write_section", {"note": "../x.md", "heading": "X", "content": "- y"}, "note name"),
        ("read_section", {"note": "missing.md", "heading": "X"}, "does not exist"),
        ("archive", {"note": "missing.md", "heading": "X"}, "needs the hash"),
    ],
)
def test_errors_are_clear_tool_errors(
    server: FastMCP, tool: str, arguments: dict[str, str], message: str
) -> None:
    with pytest.raises(ToolError, match=message):
        call(server, tool, **arguments)


def test_secret_is_rejected_without_being_echoed(server: FastMCP) -> None:
    call(server, "create_note", note="wifi.md", title="Wifi", summary="Home network",
         relations=[{"kind": "part_of", "target": "home"}])
    with pytest.raises(ToolError) as error:
        call(server, "write_section", note="wifi.md", heading="Access",
             content="- password: hunter2")
    assert "hunter2" not in str(error.value)


def test_outdated_hash_is_rejected(server: FastMCP) -> None:
    call(server, "create_note", note="a.md", title="A", summary="A",
         relations=[{"kind": "relates_to", "target": "b"}])
    first = call(server, "write_section", note="a.md", heading="S", content="- one")
    call(server, "write_section", note="a.md", heading="S", content="- two",
         expected_hash=hash_from(first))
    with pytest.raises(ToolError, match="changed since you read it"):
        call(server, "write_section", note="a.md", heading="S", content="- three",
             expected_hash=hash_from(first))


# --- Server mode over HTTP: no entry without a valid login --------------------------------------

PUBLIC_URL = "https://jankis.example.ts.net"


@pytest.fixture
def http_client(vault_path: Path) -> TestClient:
    github = GitHubAuthSettings(
        public_url=PUBLIC_URL,
        client_id="test-client-id",
        client_secret="test-client-secret",
        owner_github_id="1000",
        jwt_signing_key="test-signing-key-that-is-long-enough-for-tests",
        allowed_redirect_uris=tuple(redirect_uri_patterns(["claude"])),
    )
    settings = Settings(mode=Mode.SERVER, port=8000, vault_path=vault_path, github=github)
    app = create_server(settings).http_app()
    return TestClient(app, base_url=PUBLIC_URL)


MCP_REQUEST = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
MCP_HEADERS = {"Accept": "application/json, text/event-stream"}


def test_http_request_without_token_is_rejected(http_client: TestClient) -> None:
    with http_client as client:
        response = client.post("/mcp", json=MCP_REQUEST, headers=MCP_HEADERS)
    assert response.status_code == 401


def test_http_request_with_fake_token_is_rejected(http_client: TestClient) -> None:
    headers = {**MCP_HEADERS, "Authorization": "Bearer not-a-real-token"}
    with http_client as client:
        response = client.post("/mcp", json=MCP_REQUEST, headers=headers)
    assert response.status_code == 401


def test_tools_accept_note_names_as_shown_in_the_map(server: FastMCP) -> None:
    call(server, "create_note", note="coding", title="Coding", summary="Hub",
         relations=[{"kind": "belongs_to", "target": "00-me"}])
    call(server, "write_section", note="coding", heading="Style", content="- Clean code")
    assert "Clean code" in call(server, "read_section", note="coding", heading="Style")
    assert "coding: Hub" in call(server, "get_toc", note="coding.md")
