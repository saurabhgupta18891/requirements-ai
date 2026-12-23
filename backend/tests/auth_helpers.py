"""Locally generated RSA keys and Clerk-style tokens, so auth is tested without Clerk."""

import time
from types import SimpleNamespace

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

ISSUER = "https://clerk.test.example"
ORIGIN = "http://localhost:5173"

_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class FakeJwks:
    """Stands in for PyJWKClient: always hands back the test public key."""

    def __init__(self, key=_KEY):
        self._key = key

    def get_signing_key_from_jwt(self, token):
        return SimpleNamespace(key=self._key.public_key())


def mint(user_id="user_A", *, issuer=ISSUER, azp=ORIGIN, exp_in=300, key=_KEY, algorithm="RS256", extra=None, drop=()):
    now = int(time.time())
    claims = {"sub": user_id, "iss": issuer, "azp": azp, "iat": now, "nbf": now - 1, "exp": now + exp_in}
    claims.update(extra or {})
    for name in drop:
        claims.pop(name, None)
    return jwt.encode(claims, key, algorithm=algorithm, headers={"kid": "test-key"})


def mint_with_other_key(**kw):
    return mint(key=_OTHER_KEY, **kw)


def bearer(token):
    return {"Authorization": f"Bearer {token}"}
