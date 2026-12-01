"""Client presets let each known AI app log in with its real addresses, and nothing else."""

from urllib.parse import urlparse

import pytest
from fastmcp.server.auth.redirect_validation import validate_redirect_uri

from jankis.clients import CLIENT_PRESETS, redirect_uri_patterns

# Real redirect URIs, as documented or seen in our login tests.
REAL_REDIRECT_URIS = {
    "claude": ["https://claude.ai/api/mcp/auth_callback"],
    "claude-code": ["http://localhost:54545/callback", "http://127.0.0.1:8080/callback"],
    "chatgpt": [
        "https://chatgpt.com/connector_platform_oauth_redirect",
        "https://chatgpt.com/connector/oauth/abc123",
    ],
    "codex": ["http://localhost:8432/oauth/callback"],
    "gemini": [
        f"https://{host}.googleusercontent.com/{path}/user_bound_custom-mcp-0123456789abcdef01234567"
        for host in ("oauth-redirect", "oauth-redirect-sandbox", "oauth-redirect-test")
        for path in ("r", "a")
    ],
    "antigravity": ["https://antigravity.google/oauth-callback"],
    "vscode": ["http://127.0.0.1:33418", "https://vscode.dev/redirect"],
    "cursor": [
        "https://www.cursor.com/agents/mcp/oauth/callback",
        "http://localhost:8787/callback",
    ],
}

# Addresses an attacker could control or that only look similar.
FOREIGN_REDIRECT_URIS = [
    "https://evil.example.com/callback",
    "https://claude.ai.evil.example.com/api/mcp/auth_callback",
    "https://chatgpt.com.evil.example.com/connector/oauth/x",
    "https://chatgpt.com/connector/oauth/x/../../steal",
    "https://oauth-redirect.googleusercontent.com/r/some-other-google-project",
    "http://localhost@evil.example.com/callback",
    "http://evil.example.com:8787/callback",
    "javascript:alert(1)",
]


def test_every_preset_has_real_uris_to_test() -> None:
    assert set(REAL_REDIRECT_URIS) == set(CLIENT_PRESETS)


@pytest.mark.parametrize(
    ("client", "redirect_uri"),
    [(client, uri) for client, uris in REAL_REDIRECT_URIS.items() for uri in uris],
)
def test_preset_allows_the_clients_real_addresses(client: str, redirect_uri: str) -> None:
    assert validate_redirect_uri(redirect_uri, redirect_uri_patterns([client]))


@pytest.mark.parametrize("redirect_uri", FOREIGN_REDIRECT_URIS)
def test_all_presets_together_still_reject_foreign_addresses(redirect_uri: str) -> None:
    assert not validate_redirect_uri(redirect_uri, redirect_uri_patterns(list(CLIENT_PRESETS)))


@pytest.mark.parametrize(
    "redirect_uri",
    [
        "https://chatgpt.com/connector_platform_oauth_redirect",
        "http://localhost:3000/callback",  # apps on the own machine only when allowed in .env
    ],
)
def test_a_preset_only_lets_in_its_own_client(redirect_uri: str) -> None:
    assert not validate_redirect_uri(redirect_uri, redirect_uri_patterns(["claude"]))


@pytest.mark.parametrize("name", list(CLIENT_PRESETS))
def test_wildcards_stay_inside_the_providers_own_address(name: str) -> None:
    for pattern in CLIENT_PRESETS[name].redirect_uri_patterns:
        host = urlparse(pattern).hostname or ""
        assert "*" not in host, f"{name}: wildcard in host of {pattern}"
        assert CLIENT_PRESETS[name].source


def test_shared_patterns_are_listed_once() -> None:
    patterns = redirect_uri_patterns(["codex", "claude-code"])
    assert patterns == ["http://localhost", "http://127.0.0.1"]
