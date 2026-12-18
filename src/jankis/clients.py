"""Clients: which AI apps may start a login, as named presets of redirect URI patterns.

During login, the server sends the result to a redirect URI that the client chose. Only URIs on
this list are accepted, so a login result can never be sent to an address an attacker controls.
(The owner check and the consent screen in `auth.py` are the actual lock; this list keeps
attacker-hosted targets out.)

Users pick presets by name in `.env` (`ALLOWED_CLIENTS=claude,chatgpt`) and can add exact URIs
of their own (`EXTRA_REDIRECT_URIS`), e.g. when a client changes its address before this file is
updated. Patterns use FastMCP's matching: `*` only inside the provider's own address, and a
loopback address without a port matches any port (RFC 8252).
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class ClientPreset:
    """The redirect URI patterns of one AI client, with where they were verified."""

    description: str
    redirect_uri_patterns: tuple[str, ...]
    source: str  # official documentation or how it was verified, with date


# Desktop and terminal apps receive the login result on the user's own machine.
_LOOPBACK = ("http://localhost", "http://127.0.0.1")

# Gemini registers all six at once (three Google environments x two paths); each ends with an
# id bound to the user's connector.
_GEMINI = tuple(
    f"https://{host}.googleusercontent.com/{path}/user_bound_custom-mcp-*"
    for host in ("oauth-redirect", "oauth-redirect-sandbox", "oauth-redirect-test")
    for path in ("r", "a")
)

CLIENT_PRESETS: dict[str, ClientPreset] = {
    "claude": ClientPreset(
        description="Claude apps (web, desktop, mobile) and Claude Code via a claude.ai connector",
        redirect_uri_patterns=("https://claude.ai/api/mcp/auth_callback",),
        source="Login test 2026-11-21 (CIMD)",
    ),
    "claude-code": ClientPreset(
        description="Claude Code with its own MCP config (local callback)",
        redirect_uri_patterns=_LOOPBACK,
        source="Login test 2026-11-28 (CIMD, callback on localhost with a random port)",
    ),
    "chatgpt": ClientPreset(
        description="ChatGPT (stable redirect, or one per connector)",
        redirect_uri_patterns=(
            "https://chatgpt.com/connector_platform_oauth_redirect",
            "https://chatgpt.com/connector/oauth/*",
        ),
        source="https://developers.openai.com/plugins/build/auth (2026-11-22)",
    ),
    "codex": ClientPreset(
        description="OpenAI Codex (local callback printed by `codex mcp add`)",
        redirect_uri_patterns=_LOOPBACK,
        source="https://developers.openai.com/codex/mcp (2026-11-22)",
    ),
    "gemini": ClientPreset(
        description="Gemini app (custom connector)",
        redirect_uri_patterns=_GEMINI,
        source="Login test 2026-11-22 (DCR, six URIs at once)",
    ),
    "antigravity": ClientPreset(
        description="Google Antigravity",
        redirect_uri_patterns=("https://antigravity.google/oauth-callback",),
        source="Login test 2026-11-21 (CIMD)",
    ),
    "vscode": ClientPreset(
        description="VS Code with GitHub Copilot",
        redirect_uri_patterns=("http://127.0.0.1", "https://vscode.dev/redirect"),
        source="https://code.visualstudio.com/api/extension-guides/ai/mcp (2026-11-22)",
    ),
    "cursor": ClientPreset(
        description="Grok Build, formerly Cursor (desktop app and its agents on the web)",
        redirect_uri_patterns=(
            "https://www.cursor.com/agents/mcp/oauth/callback",
            "http://localhost:8787/callback",
        ),
        source="https://docs.grok.com/build/agents-window/mcp (2026-12-18)",
    ),
}


def redirect_uri_patterns(client_names: list[str]) -> list[str]:
    """All patterns of the named presets, without duplicates, in a stable order."""
    patterns: list[str] = []
    for name in client_names:
        for pattern in CLIENT_PRESETS[name].redirect_uri_patterns:
            if pattern not in patterns:
                patterns.append(pattern)
    return patterns
