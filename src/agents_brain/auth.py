"""Auth: GitHub login that lets exactly one GitHub account in, the owner.

FastMCP's GitHubProvider only answers "who are you?" (authentication). It accepts every
GitHub account. This module adds the second question, "are you allowed in?" (authorization),
and checks it on every single request, not only at login.
"""

from typing import Any

from fastmcp.server.auth.auth import AccessToken
from fastmcp.server.auth.providers.github import GitHubProvider

from agents_brain.config import GitHubAuthSettings

# We only need to know who the user is, so we ask GitHub for read-only profile access.
# (FastMCP's default "user" scope would also allow changing the profile.)
GITHUB_SCOPES = ["read:user"]

# Only these AI clients may start a login. A login result is only ever sent to one of these
# addresses, so no other program can obtain a token for this server, even with a trick link.
# Both clients identify themselves with a published identity (CIMD); FastMCP checks it.
ALLOWED_CLIENT_REDIRECT_URIS = [
    "https://claude.ai/api/mcp/auth_callback",  # Claude (web, desktop, mobile, Claude Code)
    "https://antigravity.google/oauth-callback",  # Google Antigravity
]


class OwnerOnlyGitHubProvider(GitHubProvider):
    """GitHub login that rejects every account except the owner's.

    The check uses the numeric GitHub user ID. Unlike the username it can never change,
    so a renamed account can't be taken over by someone who later claims the old name.
    """

    def __init__(self, *, owner_github_id: str, **github_provider_options: Any) -> None:
        super().__init__(**github_provider_options)
        self._owner_github_id = owner_github_id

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


def create_auth_provider(settings: GitHubAuthSettings) -> OwnerOnlyGitHubProvider:
    """Build the login for server mode from the settings in .env."""
    return OwnerOnlyGitHubProvider(
        owner_github_id=settings.owner_github_id,
        client_id=settings.client_id,
        client_secret=settings.client_secret,
        base_url=settings.public_url,
        jwt_signing_key=settings.jwt_signing_key,
        required_scopes=GITHUB_SCOPES,
        allowed_client_redirect_uris=ALLOWED_CLIENT_REDIRECT_URIS,
    )
