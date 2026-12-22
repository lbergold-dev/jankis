"""Auth: GitHub login that lets exactly one GitHub account in, the owner.

FastMCP's GitHubProvider only answers "who are you?" (authentication). It accepts every
GitHub account. This module adds the second question, "are you allowed in?" (authorization),
and checks it on every single request, not only at login.
"""

import logging
from typing import Any

from fastmcp.server.auth.auth import AccessToken
from fastmcp.server.auth.oauth_proxy.upstream import OAuthError
from fastmcp.server.auth.providers.github import GitHubProvider
from fastmcp.server.auth.redirect_validation import validate_redirect_uri
from mcp.server.auth.provider import RefreshToken, RegistrationError, TokenError
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken

from jankis.config import GitHubAuthSettings

logger = logging.getLogger(__name__)

# We only need to know who the user is, so we ask GitHub for read-only profile access.
# (FastMCP's default "user" scope would also allow changing the profile.)
GITHUB_SCOPES = ["read:user"]

# Strangers can send client names and URIs of any length and number. The log shows enough of
# them to recognize a client, but no single request can flood it.
LOG_TEXT_LIMIT = 200  # characters of a name or URI
LOGGED_URIS_LIMIT = 10  # rejected URIs per client
_REPORTED_CLIENTS_LIMIT = 100  # clients remembered as already reported


class OwnerOnlyGitHubProvider(GitHubProvider):
    """GitHub login that rejects every account except the owner's.

    The check uses the numeric GitHub user ID. Unlike the username it can never change,
    so a renamed account can't be taken over by someone who later claims the old name.

    Only the AI clients allowed in `.env` may start a login (see `clients.py`). When a client
    is turned away because of its redirect URI, the log says which URI, so the owner can add it.
    """

    def __init__(
        self,
        *,
        owner_github_id: str,
        allowed_redirect_uris: list[str],
        **github_provider_options: Any,
    ) -> None:
        super().__init__(
            allowed_client_redirect_uris=allowed_redirect_uris, **github_provider_options
        )
        self._owner_github_id = owner_github_id
        self._allowed_redirect_uris = allowed_redirect_uris
        self._reported_clients: set[str] = set()

    def set_mcp_path(self, mcp_path: str | None) -> None:
        """Keep refresh tokens as short as they were before FastMCP 4.2.7.

        Since then they also name their grant, 509 instead of 437 characters. With that, Gemini
        fetched its token and then gave up without an error (2026-12-22). FastMCP does not need the
        name: without it, it looks the grant up in its own storage.
        """
        super().set_mcp_path(mcp_path)  # makes a new token issuer
        issue = self.jwt_issuer.issue_refresh_token

        def issue_without_grant(**claims: Any) -> str:
            claims.pop("grant_id", None)
            return issue(**claims)

        self.jwt_issuer.issue_refresh_token = issue_without_grant

    async def load_access_token(self, token: str) -> AccessToken | None:
        access_token = await super().load_access_token(token)
        if access_token is None:
            return None  # invalid, expired or revoked token
        if not self._belongs_to_owner(access_token):
            return None  # valid GitHub login, but not the owner
        return access_token

    def _belongs_to_owner(self, access_token: AccessToken) -> bool:
        github_user_id = access_token.claims.get("sub")
        return github_user_id == self._owner_github_id

    # --- A login that GitHub dropped -----------------------------------------------------------

    async def exchange_refresh_token(
        self, client: OAuthClientInformationFull, refresh_token: RefreshToken, scopes: list[str]
    ) -> OAuthToken:
        """Tell the client to log in again when GitHub no longer accepts its login.

        GitHub keeps at most ten logins per user and app; one more pushes out the least recently
        used one. GitHub then answers 'bad_refresh_token', which FastMCP only passes on as a
        server error, so the client gives up. The standard answer 'invalid_grant' makes it start
        a new login instead.
        """
        try:
            return await super().exchange_refresh_token(client, refresh_token, scopes)
        except OAuthError as error:
            if error.error != "bad_refresh_token":
                raise
            raise TokenError("invalid_grant", "GitHub no longer accepts this login") from error

    # --- Clear log messages for rejected clients ------------------------------------------------

    async def register_client(self, client_info: OAuthClientInformationFull) -> None:
        """Clients that register themselves (e.g. Gemini, Grok Build, VS Code)."""
        try:
            await super().register_client(client_info)
        except RegistrationError:
            uris = [str(uri) for uri in client_info.redirect_uris or []]
            self._report_rejected_uris(client_info.client_name or "unknown", uris)
            raise

    async def get_client(self, client_id: str) -> OAuthClientInformationFull | None:
        """Clients with a published identity (e.g. Claude, Antigravity) are checked at login."""
        client = await super().get_client(client_id)
        document = getattr(client, "cimd_document", None)
        if document is not None and client_id not in self._reported_clients:
            name = document.client_name or client_id
            uris = [str(uri) for uri in document.redirect_uris or []]
            reported = self._report_rejected_uris(name, uris)
            if reported and len(self._reported_clients) < _REPORTED_CLIENTS_LIMIT:
                self._reported_clients.add(client_id)  # say it once, not on every request
        return client

    def _report_rejected_uris(self, client_name: str, uris: list[str]) -> bool:
        """Log the URIs that are not allowed. Returns True if there was one.

        Name and URIs come from anyone on the internet, so %r escapes them (a line break in
        them cannot forge a log line) and the limits above keep the log short.
        """
        allowed = self._allowed_redirect_uris
        rejected = [uri for uri in uris if not validate_redirect_uri(uri, allowed)]
        for uri in rejected[:LOGGED_URIS_LIMIT]:
            logger.warning(
                "Client %r uses the redirect URI %r, which is not allowed, so logins with it "
                "are rejected. If you trust this client, add it to ALLOWED_CLIENTS (known "
                "clients) or EXTRA_REDIRECT_URIS.",
                client_name[:LOG_TEXT_LIMIT],
                uri[:LOG_TEXT_LIMIT],
            )
        return bool(rejected)


def create_auth_provider(settings: GitHubAuthSettings) -> OwnerOnlyGitHubProvider:
    """Build the login for server mode from the settings in .env."""
    return OwnerOnlyGitHubProvider(
        owner_github_id=settings.owner_github_id,
        allowed_redirect_uris=list(settings.allowed_redirect_uris),
        client_id=settings.client_id,
        client_secret=settings.client_secret,
        base_url=settings.public_url,
        jwt_signing_key=settings.jwt_signing_key,
        required_scopes=GITHUB_SCOPES,
    )
