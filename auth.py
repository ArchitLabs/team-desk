"""Sign-in: Team Desk checks the tokens Keycloak issues.

Team Desk never signs anyone in and never sees a
password. Keycloak does that, and gives the client an
access token: a JWT that Keycloak signed. On every
request Team Desk checks the token's signature against
Keycloak's published keys, its issuer and its expiry,
and reports who the token is for (its audience). The
SDK then refuses a token that is not for Team Desk's
own URL (validate_token_resource in server.py).
"""
import logging

import anyio
import httpx2
import jwt
from mcp.server.auth.provider import AccessToken, TokenVerifier

log = logging.getLogger("team-desk.auth")


def metadata_url(issuer: str) -> str:
    """Where an issuer with a path publishes its metadata
    (RFC 8414): the well-known name goes BEFORE the path.
    http://h/realms/team-desk ->
    http://h/.well-known/oauth-authorization-server/realms/team-desk"""
    scheme, _, rest = issuer.partition("://")
    host, _, path = rest.partition("/")
    return (f"{scheme}://{host}/.well-known/"
            f"oauth-authorization-server/{path}")


class KeycloakTokens(TokenVerifier):
    """Checks a token from one Keycloak realm (the issuer)."""

    def __init__(self, issuer: str, url: str):
        self.issuer = issuer   # the realm's URL
        self.url = url         # Team Desk's own URL
        self._keys: jwt.PyJWKClient | None = None

    def keys(self) -> jwt.PyJWKClient:
        """Keycloak's signing keys, found through its
        metadata on first use (and refreshed by PyJWT when
        a token names a key it has not seen)."""
        if self._keys is None:
            meta = httpx2.get(metadata_url(self.issuer))
            meta = meta.raise_for_status().json()
            if meta["issuer"] != self.issuer:
                raise RuntimeError(
                    f"{self.issuer} says its issuer is "
                    f"{meta['issuer']}")
            self._keys = jwt.PyJWKClient(meta["jwks_uri"])
        return self._keys

    async def verify_token(self, token: str) -> AccessToken | None:
        try:
            key = await anyio.to_thread.run_sync(
                self.keys().get_signing_key_from_jwt, token)
            claims = jwt.decode(
                token, key, algorithms=["RS256"],
                issuer=self.issuer,
                # the audience is reported below, and the
                # SDK compares it with Team Desk's URL
                options={"verify_aud": False,
                         "require": ["exp", "iss", "aud"]})
        except jwt.PyJWTError as e:
            # never log the token itself
            log.warning("token refused: %s", e)
            return None
        aud = claims["aud"]
        auds = aud if isinstance(aud, list) else [aud]
        for_whom = self.url if self.url in auds else auds[0]
        log.info("token from Keycloak for %s", for_whom)
        return AccessToken(
            token=token,
            client_id=claims.get("azp", ""),
            scopes=claims.get("scope", "").split(),
            expires_at=claims["exp"],
            resource=for_whom,
            subject=claims.get("sub"),
            claims=claims)
