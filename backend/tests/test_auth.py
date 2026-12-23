"""Clerk token verification and the current-user dependency."""

import base64
import hashlib
import hmac
import json
import time
from unittest.mock import patch

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from fastapi.testclient import TestClient

import app as app_module
from auth_helpers import ISSUER, ORIGIN, FakeJwks, bearer, mint, mint_with_other_key
from config import settings
from tools import auth


@pytest.fixture
def auth_on(monkeypatch):
    monkeypatch.setattr(settings, "auth_enabled", True)
    monkeypatch.setattr(settings, "clerk_issuer", ISSUER)
    monkeypatch.setattr(settings, "clerk_jwks_url", "https://clerk.test.example/.well-known/jwks.json")
    monkeypatch.setattr(settings, "clerk_authorized_parties", ORIGIN)
    with patch.object(auth, "_jwks_client", return_value=FakeJwks()):
        yield


@pytest.fixture
def client(auth_on):
    with patch.object(app_module, "init_tables"), patch.object(app_module, "init_runs_table"), \
         patch.object(app_module, "init_review_table"), patch("workflow.build_app"), \
         patch.object(app_module, "list_runs", return_value=[]) as list_runs, \
         TestClient(app_module.app) as c:
        c.list_runs = list_runs
        yield c


def get_runs(client, token=None, header=None):
    headers = header or (bearer(token) if token else {})
    return client.get("/runs", headers=headers)


# ── verify_token ─────────────────────────────────────────────────────────────

def test_valid_token_returns_its_claims(auth_on):
    claims = auth.verify_token(mint("user_42"), FakeJwks())
    assert claims["sub"] == "user_42" and claims["iss"] == ISSUER


@pytest.mark.parametrize("kwargs, expected", [
    ({"exp_in": -3600}, jwt.ExpiredSignatureError),
    ({"issuer": "https://evil.example"}, jwt.InvalidIssuerError),
    ({"azp": "https://evil.example"}, jwt.InvalidTokenError),
    ({"drop": ("sub",)}, jwt.MissingRequiredClaimError),
    ({"drop": ("exp",)}, jwt.MissingRequiredClaimError),
    ({"drop": ("iss",)}, jwt.MissingRequiredClaimError),
])
def test_bad_claims_are_rejected(auth_on, kwargs, expected):
    with pytest.raises(expected):
        auth.verify_token(mint(**kwargs), FakeJwks())


def test_token_signed_with_another_key_is_rejected(auth_on):
    with pytest.raises(jwt.InvalidSignatureError):
        auth.verify_token(mint_with_other_key(), FakeJwks())


def _b64(raw: bytes) -> bytes:
    return base64.urlsafe_b64encode(raw).rstrip(b"=")


def test_hs256_token_signed_with_the_public_key_is_rejected(auth_on):
    """Algorithm-confusion attack: the public key is used as an HMAC secret. Only RS256 is accepted."""
    public_pem = FakeJwks().get_signing_key_from_jwt("x").key.public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    head = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    body = _b64(json.dumps({"sub": "user_A", "iss": ISSUER, "exp": int(time.time()) + 300}).encode())
    sig = _b64(hmac.new(public_pem, head + b"." + body, hashlib.sha256).digest())
    forged = (head + b"." + body + b"." + sig).decode()
    with pytest.raises(jwt.InvalidAlgorithmError):
        auth.verify_token(forged, FakeJwks())


def test_unsigned_alg_none_token_is_rejected(auth_on):
    head = _b64(json.dumps({"alg": "none"}).encode()).decode()
    body = _b64(json.dumps({"sub": "user_A", "iss": ISSUER}).encode()).decode()
    token = f"{head}.{body}."
    with pytest.raises(jwt.PyJWTError):
        auth.verify_token(token, FakeJwks())


def test_authorized_party_check_is_skipped_when_none_are_configured(auth_on, monkeypatch):
    monkeypatch.setattr(settings, "clerk_authorized_parties", "")
    assert auth.verify_token(mint(azp="https://anything.example"), FakeJwks())["sub"] == "user_A"


def test_several_authorized_parties_are_allowed(auth_on, monkeypatch):
    monkeypatch.setattr(settings, "clerk_authorized_parties", f"https://a.example, {ORIGIN}")
    assert auth.verify_token(mint(), FakeJwks())["sub"] == "user_A"
    assert auth.verify_token(mint(azp="https://a.example"), FakeJwks())["sub"] == "user_A"


# ── the dependency, through real requests ────────────────────────────────────

def test_valid_bearer_token_reaches_the_endpoint_as_that_user(client):
    r = get_runs(client, mint("user_42"))
    assert r.status_code == 200
    client.list_runs.assert_called_once_with("user_42", limit=50)


@pytest.mark.parametrize("header", [
    None,
    {"Authorization": ""},
    {"Authorization": "Bearer"},
    {"Authorization": "Bearer "},
    {"Authorization": "Basic dXNlcjpwYXNz"},
    {"Authorization": "Bearer not-a-jwt"},
])
def test_missing_or_malformed_credentials_return_401(client, header):
    r = client.get("/runs", headers=header or {})
    assert r.status_code == 401
    assert r.headers["www-authenticate"] == "Bearer"
    client.list_runs.assert_not_called()


def test_expired_token_returns_401_with_a_clear_message(client):
    r = get_runs(client, mint(exp_in=-3600))
    assert r.status_code == 401 and r.json()["detail"] == "Session expired"


@pytest.mark.parametrize("token_kwargs", [{"issuer": "https://evil.example"}, {"azp": "https://evil.example"}])
def test_tokens_from_the_wrong_issuer_or_origin_return_401(client, token_kwargs):
    assert get_runs(client, mint(**token_kwargs)).status_code == 401


def test_token_from_another_key_returns_401(client):
    assert get_runs(client, mint_with_other_key()).status_code == 401


def test_error_responses_do_not_leak_verification_details(client):
    assert get_runs(client, mint(issuer="https://evil.example")).json()["detail"] == "Invalid token"


def test_jwks_failure_is_a_401_not_a_server_error(client):
    class Down:
        def get_signing_key_from_jwt(self, token):
            raise jwt.PyJWKClientConnectionError("jwks unreachable")

    with patch.object(auth, "_jwks_client", return_value=Down()):
        assert get_runs(client, mint()).status_code == 401


@pytest.mark.parametrize("method, path", [
    ("get", "/runs"), ("get", "/runs/t-1"), ("get", "/runs/t-1/export"), ("get", "/runs/t-1/reviews"),
    ("post", "/start"), ("post", "/resume"), ("get", "/session/local"), ("post", "/session/local"),
    ("get", "/billing/usage"), ("post", "/billing/checkout"), ("post", "/billing/portal"),
])
def test_every_data_endpoint_requires_a_token(client, method, path):
    assert getattr(client, method)(path).status_code == 401


def test_health_config_and_webhook_stay_public(client):
    assert client.get("/").status_code == 200
    assert client.get("/config").status_code == 200
    # the webhook is not behind a login: it fails on its signature (400), not on missing credentials (401)
    assert client.post("/billing/webhook", content=b"{}").status_code in (400, 503)


# ── local mode and configuration ─────────────────────────────────────────────

def test_local_mode_needs_no_token_and_acts_as_the_local_user(monkeypatch):
    monkeypatch.setattr(settings, "auth_enabled", False)
    with patch.object(app_module, "init_tables"), patch.object(app_module, "init_runs_table"), \
         patch.object(app_module, "init_review_table"), patch("workflow.build_app"), \
         patch.object(app_module, "list_runs", return_value=[]) as list_runs, \
         TestClient(app_module.app) as c:
        assert c.get("/runs").status_code == 200
    list_runs.assert_called_once_with("local", limit=50)


def test_auth_enabled_without_clerk_settings_refuses_to_start(monkeypatch):
    monkeypatch.setattr(settings, "auth_enabled", True)
    monkeypatch.setattr(settings, "clerk_issuer", None)
    monkeypatch.setattr(settings, "clerk_jwks_url", None)
    with pytest.raises(auth.AuthConfigError, match="CLERK_ISSUER, CLERK_JWKS_URL"):
        auth.validate_auth_config()
    with patch.object(app_module, "init_tables"), pytest.raises(auth.AuthConfigError), TestClient(app_module.app):
        pass


def test_auth_disabled_needs_no_clerk_settings(monkeypatch):
    monkeypatch.setattr(settings, "auth_enabled", False)
    monkeypatch.setattr(settings, "clerk_issuer", None)
    auth.validate_auth_config()


# ── deployment warnings ──────────────────────────────────────────────────────

def test_local_mode_has_no_production_warnings(monkeypatch):
    monkeypatch.setattr(settings, "auth_enabled", False)
    assert auth.production_warnings() == []


def test_a_fully_configured_deployment_has_no_warnings(auth_on, monkeypatch):
    for name, value in {"cors_origins": ORIGIN, "litellm_master_key": "sk-x", "db_sslmode": "require",
                        "stripe_secret_key": "sk", "stripe_webhook_secret": "wh", "stripe_price_individual": "p1",
                        "stripe_price_team": "p2", "frontend_url": "https://app.example.com"}.items():
        monkeypatch.setattr(settings, name, value)
    assert auth.production_warnings() == []


def test_risky_settings_are_each_reported(auth_on, monkeypatch):
    monkeypatch.setattr(settings, "cors_origins", "*")
    monkeypatch.setattr(settings, "clerk_authorized_parties", "")
    monkeypatch.setattr(settings, "litellm_master_key", None)
    monkeypatch.setattr(settings, "db_sslmode", "prefer")
    monkeypatch.setattr(settings, "stripe_secret_key", None)
    monkeypatch.setattr(settings, "frontend_url", "http://localhost:5173")
    text = " | ".join(auth.production_warnings())
    for fragment in ("CORS_ORIGINS", "CLERK_AUTHORIZED_PARTIES", "LITELLM_MASTER_KEY", "DB_SSLMODE", "Stripe", "FRONTEND_URL"):
        assert fragment in text
