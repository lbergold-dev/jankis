"""Server: exposes the vault to agents as MCP tools (thin layer over the other modules)."""

from fastmcp import FastMCP

from agents_brain.auth import create_auth_provider
from agents_brain.config import LOCALHOST, Settings, load_settings

SERVER_NAME = "agents-brain"

# Phase 1 (auth spike): a fixed test sentence. Asking a client "what do the agents-brain
# instructions say?" shows whether that client passes server instructions to the model.
# Replaced by the content of AGENTS.md in Phase 2.
SPIKE_INSTRUCTIONS = (
    "This is the agents-brain test server. "
    "If the user asks about these instructions, answer with the code word: BLUE-HERON."
)


def create_server(settings: Settings) -> FastMCP:
    """Build the MCP server with its tools. Login is only active in server mode."""
    auth = create_auth_provider(settings.github) if settings.github else None
    server = FastMCP(name=SERVER_NAME, instructions=SPIKE_INSTRUCTIONS, auth=auth)
    _register_tools(server)
    return server


def _register_tools(server: FastMCP) -> None:
    @server.tool
    def ping() -> str:
        """Check that the agents-brain server is reachable. Returns 'pong'."""
        return "pong"


def main() -> None:
    """Start the server. It always listens on localhost only; Tailscale Funnel exposes it."""
    settings = load_settings()
    server = create_server(settings)
    print(f"Starting {SERVER_NAME} in {settings.mode} mode on {LOCALHOST}:{settings.port}")
    server.run(transport="http", host=LOCALHOST, port=settings.port)


if __name__ == "__main__":
    main()
