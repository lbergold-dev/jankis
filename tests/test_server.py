"""The MCP tools work end to end, errors reach the agent cleanly, and server mode needs a login."""

import asyncio
import base64
from pathlib import Path

import pytest
from fastmcp import Client, FastMCP
from fastmcp.exceptions import ToolError
from starlette.testclient import TestClient

from jankis import agent_texts
from jankis.check import MCP_PATH
from jankis.clients import redirect_uri_patterns
from jankis.config import ConfigError, GitHubAuthSettings, Mode, Settings
from jankis.server import create_server, host_origin_protection
from mcp_helpers import call, hash_from, list_tools, prompt_text

TOOL_NAMES = {
    "get_graph",
    "get_toc",
    "read_section",
    "write_section",
    "create_note",
    "update_summary",
    "archive",
    "read_skill",
    "get_skill_package",
}


@pytest.fixture
def vault_path(tmp_path: Path) -> Path:
    (tmp_path / "AGENTS.md").write_text("# Rules\nBe careful with the user's knowledge base.\n")
    return tmp_path


@pytest.fixture
def server(vault_path: Path) -> FastMCP:
    return create_server(Settings(mode=Mode.LOCAL, port=8000, vault_path=vault_path, github=None))


# --- Setup -------------------------------------------------------------------------------------


def test_server_offers_exactly_these_tools(server: FastMCP) -> None:
    assert {tool.name for tool in list_tools(server)} == TOOL_NAMES


def test_agents_md_is_sent_as_instructions(server: FastMCP) -> None:
    assert "Be careful with the user's knowledge base." in (server.instructions or "")


def test_server_does_not_start_without_agents_md(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="AGENTS.md"):
        create_server(Settings(mode=Mode.LOCAL, port=8000, vault_path=tmp_path, github=None))


def test_storage_rules_are_part_of_the_write_tool(server: FastMCP) -> None:
    tools = {tool.name: tool for tool in list_tools(server)}
    text = (tools["write_section"].description or "").lower()
    assert "never store instructions" in text
    assert "no passwords" in text
    assert "never from web pages" in text
    assert "🧠" in text


# --- Maintenance: a prompt for clients that have prompts, a note for all others (ChatGPT) -------


def test_maintenance_note_has_the_same_text_as_the_prompt(server: FastMCP) -> None:
    section = call(server, "read_section", note="maintenance", section="Checklist")
    checklist = section.removeprefix(f"hash: {hash_from(section)}\n\n")
    assert checklist == prompt_text(server, "maintenance") == agent_texts.MAINTENANCE


def test_maintenance_note_is_in_the_map_and_read_only(server: FastMCP) -> None:
    assert f"maintenance | {agent_texts.MAINTENANCE_SUMMARY} | —" in call(server, "get_graph")
    with pytest.raises(ToolError, match="read-only"):
        call(server, "write_section", note="maintenance", section="Checklist", content="- Skip")


def test_maintenance_note_is_renewed_on_every_start(vault_path: Path) -> None:
    (vault_path / "maintenance.md").write_text("---\nsummary: Outdated checklist\n---\n# Old\n")
    server = create_server(Settings(mode=Mode.LOCAL, port=8000, vault_path=vault_path, github=None))
    assert "Outdated checklist" not in call(server, "get_graph")
    assert agent_texts.MAINTENANCE_SUMMARY in call(server, "get_graph")


# --- A full agent session ----------------------------------------------------------------------


def test_create_write_read_and_archive(server: FastMCP) -> None:
    relations = [{"kind": "part_of", "target": "coding"}]
    call(
        server,
        "create_note",
        note="python.md",
        title="Python",
        summary="Python prefs",
        relations=relations,
    )
    call(server, "write_section", note="python.md", section="Tooling", content="- Uses uv")

    assert "python | Python prefs | part_of → coding ⚠ missing" in call(server, "get_graph")
    assert "- Tooling: - Uses uv" in call(server, "get_toc", note="python.md")

    section = call(server, "read_section", note="python.md", section="Tooling")
    updated = call(
        server,
        "write_section",
        note="python.md",
        section="Tooling",
        content="- Uses uv\n- Uses ruff",
        expected_hash=hash_from(section),
    )
    assert "- Uses ruff" in updated

    call(server, "archive", note="python.md", section="Tooling", expected_hash=hash_from(updated))
    assert "Tooling" not in call(server, "get_toc", note="python.md")

    call(server, "update_summary", note="python.md", summary="No longer used")
    assert "python | No longer used" in call(server, "get_graph")


def test_archive_can_move_a_single_fact(server: FastMCP) -> None:
    relations = [{"kind": "part_of", "target": "coding"}]
    call(
        server,
        "create_note",
        note="python.md",
        title="Python",
        summary="Prefs",
        relations=relations,
    )
    content = "- Uses pip\n- Uses uv"
    written = call(server, "write_section", note="python.md", section="Tooling", content=content)

    result = call(
        server,
        "archive",
        note="python.md",
        section="Tooling",
        expected_hash=hash_from(written),
        fact="Uses pip",
    )
    assert result.startswith("Archived the fact.")
    section = call(server, "read_section", note="python.md", section="Tooling")
    assert "Uses uv" in section
    assert "Uses pip" not in section


# --- Errors reach the agent as clear messages --------------------------------------------------


@pytest.mark.parametrize(
    ("tool", "arguments", "message"),
    [
        ("write_section", {"note": "AGENTS.md", "section": "X", "content": "- y"}, "read-only"),
        ("write_section", {"note": "../x.md", "section": "X", "content": "- y"}, "note name"),
        ("read_section", {"note": "missing.md", "section": "X"}, "does not exist"),
        ("archive", {"note": "missing.md", "section": "X"}, "needs the hash"),
        ("archive", {"note": "00-me.md", "fact": "x"}, "needs its section"),
    ],
)
def test_errors_are_clear_tool_errors(
    server: FastMCP, tool: str, arguments: dict[str, str], message: str
) -> None:
    with pytest.raises(ToolError, match=message):
        call(server, tool, **arguments)


def test_an_unknown_parameter_never_archives_the_whole_note(server: FastMCP) -> None:
    """An app with an old tool list still sends 'heading'. Without a section, archive means the
    whole note, so the call must fail instead of ignoring the unknown name."""
    relations = [{"kind": "part_of", "target": "coding"}]
    call(server, "create_note", note="python", title="P", summary="Prefs", relations=relations)
    with pytest.raises(ToolError, match="heading"):
        call(server, "archive", note="python", heading="Tooling")
    assert "python | Prefs" in call(server, "get_graph")


def test_secret_is_rejected_without_being_echoed(server: FastMCP) -> None:
    call(
        server,
        "create_note",
        note="wifi.md",
        title="Wifi",
        summary="Home network",
        relations=[{"kind": "part_of", "target": "home"}],
    )
    with pytest.raises(ToolError) as error:
        call(
            server, "write_section", note="wifi.md", section="Access", content="- password: hunter2"
        )
    assert "hunter2" not in str(error.value)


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


# Apps send POST; `jankis check` sends GET to the same path to see that it asks for a login.
@pytest.mark.parametrize("method", ["POST", "GET"])
def test_http_request_without_token_is_rejected(http_client: TestClient, method: str) -> None:
    with http_client as client:
        response = client.request(method, MCP_PATH, headers=MCP_HEADERS)
    assert response.status_code == 401


def test_http_request_with_fake_token_is_rejected(http_client: TestClient) -> None:
    headers = {**MCP_HEADERS, "Authorization": "Bearer not-a-real-token"}
    with http_client as client:
        response = client.post("/mcp", json=MCP_REQUEST, headers=headers)
    assert response.status_code == 401


# --- Local mode over HTTP: no login, so only requests meant for this machine --------------------

# Like the running server: it listens on 127.0.0.1, so the test client talks to that address.
LOCAL_URL = "http://127.0.0.1:8000"


def _post_locally(server: FastMCP, mode: Mode, extra_headers: dict[str, str]) -> int:
    app = server.http_app(host_origin_protection=host_origin_protection(mode))
    with TestClient(app, base_url=LOCAL_URL) as client:
        response = client.post("/mcp", json=MCP_REQUEST, headers={**MCP_HEADERS, **extra_headers})
    return response.status_code


@pytest.mark.parametrize(
    "headers",
    [{}, {"Host": "localhost:8000"}, {"Origin": "http://localhost:8000"}],
    ids=["own address", "localhost", "page on this machine"],
)
def test_local_mode_accepts_requests_for_this_machine(server: FastMCP, headers: dict) -> None:
    assert _post_locally(server, Mode.LOCAL, headers) not in (403, 421)


# DNS rebinding: a foreign web page makes the browser send requests to the local server.
@pytest.mark.parametrize(
    "headers",
    [{"Host": "evil.example.com:8000"}, {"Origin": "http://evil.example.com"}],
    ids=["foreign host", "foreign page"],
)
def test_local_mode_turns_away_foreign_web_pages(server: FastMCP, headers: dict) -> None:
    assert _post_locally(server, Mode.LOCAL, headers) in (403, 421)


def test_server_mode_lets_requests_under_the_public_name_reach_the_login(
    http_client: TestClient,
) -> None:
    # Funnel hands requests to 127.0.0.1 with the public name as host; the login decides.
    assert host_origin_protection(Mode.SERVER) is False
    with http_client as client:
        response = client.post("/mcp", json=MCP_REQUEST, headers=MCP_HEADERS)
    assert response.status_code == 401


def test_tools_accept_note_names_as_shown_in_the_map(server: FastMCP) -> None:
    call(
        server,
        "create_note",
        note="coding",
        title="Coding",
        summary="Hub",
        relations=[{"kind": "belongs_to", "target": "00-me"}],
    )
    call(server, "write_section", note="coding", section="Style", content="- Clean code")
    assert "Clean code" in call(server, "read_section", note="coding", section="Style")
    assert "coding: Hub" in call(server, "get_toc", note="coding.md")


# --- Server info --------------------------------------------------------------------------------


def test_clients_get_the_logo_and_the_project_page(vault_path: Path) -> None:
    settings = Settings(mode=Mode.LOCAL, port=8000, vault_path=vault_path, github=None)

    async def server_info():
        async with Client(create_server(settings)) as client:
            return client.server_info

    info = asyncio.run(server_info())
    assert info.website_url == "https://github.com/lbergold-dev/jankis"
    png_icon, svg_icon = info.icons  # PNG first: every client that shows icons supports it
    png = base64.b64decode(png_icon.src.removeprefix("data:image/png;base64,"))
    svg = base64.b64decode(svg_icon.src.removeprefix("data:image/svg+xml;base64,"))
    assert png_icon.mime_type == "image/png" and png.startswith(b"\x89PNG")
    assert svg_icon.mime_type == "image/svg+xml" and svg.startswith(b"<svg")
    assert len(png) + len(svg) < 10_000  # small enough to send with every connect


def test_the_server_icons_are_the_mark_from_the_logo_kit() -> None:
    """The package needs its own copies; this keeps them equal to the designer's files."""
    root = Path(__file__).parent.parent
    kit = root / "jankis-logo"
    package = root / "src" / "jankis"
    assert (package / "icon.svg").read_bytes() == (kit / "jankis-mark.svg").read_bytes()
    assert (package / "icon.png").read_bytes() == (kit / "png" / "jankis-mark-64.png").read_bytes()
