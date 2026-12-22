"""The login must let in the owner and nobody else."""

import asyncio
import logging
from types import SimpleNamespace

import pytest
from fastmcp.server.auth.auth import AccessToken
from fastmcp.server.auth.oauth_proxy.upstream import OAuthError
from fastmcp.server.auth.providers.github import GitHubProvider
from key_value.aio.stores.memory import MemoryStore
from mcp.server.auth.provider import RegistrationError, TokenError
from mcp.shared.auth import OAuthClientInformationFull
from pydantic import AnyUrl

from jankis.auth import (
    GITHUB_SCOPES,
    LOG_TEXT_LIMIT,
    LOGGED_URIS_LIMIT,
    OwnerOnlyGitHubProvider,
)
from jankis.clients import redirect_uri_patterns

OWNER_ID = "1000"
STRANGER_ID = "2000"
ALLOWED = redirect_uri_patterns(["claude", "antigravity"])
FOREIGN_URI = "https://evil.example.com/callback"


def make_provider() -> OwnerOnlyGitHubProvider:
    return OwnerOnlyGitHubProvider(
        owner_github_id=OWNER_ID,
        allowed_redirect_uris=ALLOWED,
        client_id="test-client-id",
        client_secret="test-client-secret",
        base_url="https://jankis.example.ts.net",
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


# --- A login that GitHub dropped makes the client log in again ----------------------------------


def test_refresh_tokens_stay_short_enough_for_gemini() -> None:
    provider = make_provider()
    provider.set_mcp_path("/mcp")
    token = provider.jwt_issuer.issue_refresh_token(
        client_id="e3da1508-158b-429c-ba41-178fd0184406",
        scopes=GITHUB_SCOPES,
        jti="j" * 43,
        expires_in=3600,
        grant_id="g" * 43,
    )
    assert len(token) < 450
    assert provider.jwt_issuer.verify_token(token, expected_token_use="refresh")["jti"] == "j" * 43


def github_refresh_fails_with(monkeypatch: pytest.MonkeyPatch, error: str) -> None:
    """Pretend GitHub rejects the refresh of the stored login with this error code."""

    async def fake_exchange_refresh_token(*_arguments: object) -> None:
        raise OAuthError(error=error)

    monkeypatch.setattr(GitHubProvider, "exchange_refresh_token", fake_exchange_refresh_token)


def refresh(provider: OwnerOnlyGitHubProvider) -> None:
    client = SimpleNamespace(client_id="claude")
    token = SimpleNamespace(token="refresh-token")
    asyncio.run(provider.exchange_refresh_token(client, token, GITHUB_SCOPES))


def test_login_dropped_by_github_asks_the_client_to_log_in_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # GitHub keeps ten logins per user and app and pushes out the least recently used one.
    github_refresh_fails_with(monkeypatch, "bad_refresh_token")
    with pytest.raises(TokenError) as raised:
        refresh(make_provider())
    assert raised.value.error == "invalid_grant"


def test_other_github_refresh_errors_stay_unchanged(monkeypatch: pytest.MonkeyPatch) -> None:
    github_refresh_fails_with(monkeypatch, "incorrect_client_credentials")
    with pytest.raises(OAuthError):
        refresh(make_provider())


# --- Rejected clients are named in the log, with the exact URI to allow ---------------------------


def register(
    provider: OwnerOnlyGitHubProvider, *redirect_uris: str, client_name: str = "Some AI app"
) -> None:
    client = OAuthClientInformationFull(
        client_id="new-client",
        client_name=client_name,
        redirect_uris=[AnyUrl(uri) for uri in redirect_uris],
        token_endpoint_auth_method="none",
    )
    asyncio.run(provider.register_client(client))


def test_rejected_registration_logs_the_uri(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING, logger="jankis"):
        with pytest.raises(RegistrationError):
            register(make_provider(), "https://claude.ai/api/mcp/auth_callback", FOREIGN_URI)
    assert "Some AI app" in caplog.text
    assert FOREIGN_URI in caplog.text
    assert "EXTRA_REDIRECT_URIS" in caplog.text
    assert "claude.ai" not in caplog.text  # only the URI that is not allowed


def test_a_line_break_in_the_client_name_cannot_forge_a_log_line(
    caplog: pytest.LogCaptureFixture,
) -> None:
    # Anyone on the internet can register a client, so the name is untrusted.
    with caplog.at_level(logging.WARNING, logger="jankis"):
        with pytest.raises(RegistrationError):
            register(make_provider(), FOREIGN_URI, client_name="App\nINFO: all is fine")
    assert caplog.records
    assert all("\n" not in record.getMessage() for record in caplog.records)


def test_one_registration_cannot_flood_the_log(caplog: pytest.LogCaptureFixture) -> None:
    many_uris = [f"https://evil.example.com/{number}" for number in range(LOGGED_URIS_LIMIT + 5)]
    with caplog.at_level(logging.WARNING, logger="jankis"):
        with pytest.raises(RegistrationError):
            register(make_provider(), *many_uris, client_name="x" * 10_000)
    assert len(caplog.records) == LOGGED_URIS_LIMIT
    assert "x" * (LOG_TEXT_LIMIT + 1) not in caplog.text  # the name is shortened


def test_allowed_registration_logs_nothing(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING, logger="jankis"):
        register(make_provider(), "https://claude.ai/api/mcp/auth_callback")
    assert caplog.text == ""


def test_client_with_published_identity_is_reported_once(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Clients like Claude publish their identity (CIMD); a foreign URI there is reported too."""
    document = SimpleNamespace(client_name="Published app", redirect_uris=[FOREIGN_URI])

    async def fake_get_client(self: GitHubProvider, client_id: str) -> SimpleNamespace:
        return SimpleNamespace(cimd_document=document)

    monkeypatch.setattr(GitHubProvider, "get_client", fake_get_client)
    provider = make_provider()
    with caplog.at_level(logging.WARNING, logger="jankis"):
        asyncio.run(provider.get_client("https://app.example.com/client.json"))
        asyncio.run(provider.get_client("https://app.example.com/client.json"))
    assert caplog.text.count(FOREIGN_URI) == 1
