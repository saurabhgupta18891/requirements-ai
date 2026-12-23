"""Authentication: verify Clerk session tokens and resolve the current user.

The frontend sends the Clerk session token as `Authorization: Bearer <jwt>`. It is verified
locally against Clerk's public keys (JWKS, RS256) — issuer, expiry and the authorized
party (`azp`) are checked — so no Clerk API call is made per request.

With `AUTH_ENABLED=false` (default, local development) every request is the single user
`local`. Production must run with `AUTH_ENABLED=true`.
"""

import logging
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Dict, Optional

import jwt
from fastapi import HTTPException, Request

from config import settings

logger = logging.getLogger(__name__)

LOCAL_USER_ID = "local"
_LEEWAY_SECONDS = 10  # tolerate small clock differences with the token issuer


@dataclass(frozen=True)
class User:
    id: str
    authenticated: bool = True


class AuthConfigError(RuntimeError):
    """Auth is switched on but not configured; the server must not start."""


def validate_auth_config() -> None:
    """Fail closed: refuse to start with auth enabled and no way to verify tokens."""
    if not settings.auth_enabled:
        return
    missing = [name for name, value in (("CLERK_ISSUER", settings.clerk_issuer), ("CLERK_JWKS_URL", settings.clerk_jwks_url)) if not value]
    if missing:
        raise AuthConfigError(f"AUTH_ENABLED is true but {', '.join(missing)} is not set")


def production_warnings() -> list:
    """Settings that are legal but risky or incomplete for a public deployment (empty in local mode)."""
    if not settings.auth_enabled:
        return []
    warnings = []
    if settings.cors_origins_list == ["*"]:
        warnings.append("CORS_ORIGINS is '*': set it to the real frontend origin")
    if not settings.authorized_parties_list:
        warnings.append("CLERK_AUTHORIZED_PARTIES is empty: tokens issued for other origins are accepted")
    if not settings.litellm_master_key:
        warnings.append("LITELLM_MASTER_KEY (the LLM API key) is not set: runs will fail")
    if settings.db_sslmode in ("disable", "allow", "prefer"):
        warnings.append(f"DB_SSLMODE is '{settings.db_sslmode}': use 'require' for a hosted database")
    if not (settings.stripe_secret_key and settings.stripe_webhook_secret and settings.stripe_price_individual and settings.stripe_price_team):
        warnings.append("Stripe is not fully configured: upgrades and the webhook will return errors")
    if settings.frontend_url.startswith("http://localhost"):
        warnings.append("FRONTEND_URL points at localhost: Stripe will send users back to the wrong place")
    return warnings


@lru_cache(maxsize=4)
def _jwks_client(url: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(url, cache_keys=True)


def verify_token(token: str, jwks_client: Optional[jwt.PyJWKClient] = None) -> Dict[str, Any]:
    """Return the verified claims, or raise jwt.PyJWTError."""
    client = jwks_client or _jwks_client(settings.clerk_jwks_url or "")
    signing_key = client.get_signing_key_from_jwt(token).key
    claims = jwt.decode(
        token,
        signing_key,
        algorithms=["RS256"],
        issuer=settings.clerk_issuer,
        leeway=_LEEWAY_SECONDS,
        options={"require": ["exp", "sub", "iss"], "verify_aud": False},  # Clerk session tokens carry no `aud`
    )
    parties = settings.authorized_parties_list
    if parties and claims.get("azp") not in parties:
        raise jwt.InvalidTokenError("Token was issued for a different origin")
    return claims


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(status_code=401, detail=detail, headers={"WWW-Authenticate": "Bearer"})


def current_user(request: Request) -> User:
    """FastAPI dependency: the signed-in user (401 when the token is missing or invalid)."""
    if not settings.auth_enabled:
        return User(id=LOCAL_USER_ID, authenticated=False)

    header = request.headers.get("Authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise _unauthorized("Not authenticated")
    try:
        claims = verify_token(token.strip())
    except jwt.ExpiredSignatureError:
        raise _unauthorized("Session expired") from None
    except jwt.PyJWTError as exc:
        logger.info("auth | rejected token: %s", exc)
        raise _unauthorized("Invalid token") from None
    return User(id=str(claims["sub"]))
