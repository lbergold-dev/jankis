"""The login must let in the owner and nobody else."""

import asyncio

import pytest
from fastmcp.server.auth.auth import AccessToken
from fastmcp.server.auth.providers.github import GitHubProvider
from fastmcp.server.auth.redirect_validation import validate_redirect_uri
from key_value.aio.stores.memory import MemoryStore

from agents_brain.auth import ALLOWED_CLIENT_REDIRECT_URIS, GITHUB_SCOPES, OwnerOnlyGitHubProvider

OWNER_ID = "1000"
STRANGER_ID = "2000"


def make_provider() -> OwnerOnlyGitHubProvider:
    return OwnerOnlyGitHubProvider(
        owner_github_id=OWNER_ID,
        client_id="test-client-id",
        client_secret="test-client-secret",
        base_url="https://brain.example.ts.net",
        jwt_signing_key="test-signing-key",
        required_scopes=GITHUB_SCOPES,
        client_storage=MemoryStore(),  # keep tests in memory, nothing on disk
    )


def github_login_as(monkeypatch: pytest.MonkeyPatch, github_user_id: str | None) -> None:
    """Pretend GitHub verified a token for this user (None = token invalid)."""

    async def fake_load_access_token(self: GitHubProvider, token: str) -> AccessToken | None:
        if github_user_id is None:
            return None
        return AccessToken(
            token=token,
            client_id="claude",
            scopes=GITHUB_SCOPES,
            claims={"sub": github_user_id},
        )

    monkeypatch.setattr(GitHubProvider, "load_access_token", fake_load_access_token)


def test_owner_is_let_in(monkeypatch: pytest.MonkeyPatch) -> None:
    github_login_as(monkeypatch, OWNER_ID)
    result = asyncio.run(make_provider().load_access_token("token"))
    assert result is not None


def test_other_github_account_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    github_login_as(monkeypatch, STRANGER_ID)
    result = asyncio.run(make_provider().load_access_token("token"))
    assert result is None


def test_invalid_token_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    github_login_as(monkeypatch, None)
    result = asyncio.run(make_provider().load_access_token("token"))
    assert result is None


def test_only_read_access_to_github_profile_is_requested() -> None:
    assert GITHUB_SCOPES == ["read:user"]


@pytest.mark.parametrize(
    "redirect_uri",
    ["https://claude.ai/api/mcp/auth_callback", "https://antigravity.google/oauth-callback"],
)
def test_known_ai_clients_may_log_in(redirect_uri: str) -> None:
    assert validate_redirect_uri(redirect_uri, ALLOWED_CLIENT_REDIRECT_URIS)


@pytest.mark.parametrize(
    "redirect_uri",
    [
        "https://evil.example.com/callback",
        "http://localhost:3000/callback",
        "https://claude.ai.evil.example.com/api/mcp/auth_callback",
    ],
)
def test_other_clients_may_not_log_in(redirect_uri: str) -> None:
    assert not validate_redirect_uri(redirect_uri, ALLOWED_CLIENT_REDIRECT_URIS)
