"""Stripe billing: checkout, portal and signed webhooks (signatures are computed exactly as Stripe does)."""

import hashlib
import hmac
import json
import time
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

import app as app_module
from auth_helpers import ISSUER, ORIGIN, FakeJwks, bearer, mint
from config import settings
from tools import auth, billing
from tools.billing import BillingError

SECRET = "whsec_test_secret"


@pytest.fixture(autouse=True)
def stripe_settings(monkeypatch):
    monkeypatch.setattr(settings, "stripe_secret_key", "sk_test_123")
    monkeypatch.setattr(settings, "stripe_webhook_secret", SECRET)
    monkeypatch.setattr(settings, "stripe_price_individual", "price_ind")
    monkeypatch.setattr(settings, "stripe_price_team", "price_team")
    monkeypatch.setattr(settings, "frontend_url", "https://app.example")


# ── webhook signatures ───────────────────────────────────────────────────────

def signed(payload: dict, secret=SECRET, timestamp=None):
    body = json.dumps(payload).encode()
    t = int(timestamp or time.time())
    sig = hmac.new(secret.encode(), f"{t}.".encode() + body, hashlib.sha256).hexdigest()
    return body, f"t={t},v1={sig}"


def subscription_event(event_type="customer.subscription.updated", *, status="active", user="user_A", plan="individual",
                       created=1_800_000_000, period_end=1_802_000_000, metadata=True, price="price_ind"):
    sub = {
        "id": "sub_1", "customer": "cus_1", "status": status,
        "metadata": {"user_id": user, "plan": plan} if metadata else {},
        "items": {"data": [{"price": {"id": price}, "current_period_end": period_end}]},
    }
    return {"id": "evt_1", "object": "event", "type": event_type, "created": created, "data": {"object": sub}}


def apply(event, **kw):
    body, sig = signed(event, **kw)
    with patch.object(billing, "upsert_subscription", return_value=True) as upsert:
        result = billing.handle_webhook(body, sig)
    return result, upsert


def test_active_subscription_event_is_stored_for_its_user():
    result, upsert = apply(subscription_event())
    assert result == {"handled": True, "type": "customer.subscription.updated", "applied": True}
    upsert.assert_called_once_with(user_id="user_A", plan="individual", status="active", customer_id="cus_1",
                                  subscription_id="sub_1", period_end=1_802_000_000, event_created=1_800_000_000)


def test_created_events_are_handled_too():
    assert apply(subscription_event("customer.subscription.created", status="trialing"))[1].call_args.kwargs["status"] == "trialing"


def test_deleted_subscription_is_stored_as_canceled():
    _, upsert = apply(subscription_event("customer.subscription.deleted", status="active"))
    assert upsert.call_args.kwargs["status"] == "canceled"


def test_plan_falls_back_to_the_price_when_metadata_lacks_it():
    event = subscription_event(price="price_team")
    event["data"]["object"]["metadata"] = {"user_id": "user_A"}
    assert apply(event)[1].call_args.kwargs["plan"] == "team"


def test_period_end_can_come_from_the_subscription_itself():
    event = subscription_event()
    event["data"]["object"]["current_period_end"] = 1_900_000_000
    assert apply(event)[1].call_args.kwargs["period_end"] == 1_900_000_000


def test_subscription_without_a_user_is_ignored():
    result, upsert = apply(subscription_event(metadata=False))
    assert result["handled"] is False
    upsert.assert_not_called()


def test_unrelated_events_are_acknowledged_and_ignored():
    event = {"id": "evt_2", "object": "event", "type": "invoice.paid", "created": 1, "data": {"object": {}}}
    result, upsert = apply(event)
    assert result == {"handled": False, "type": "invoice.paid"}
    upsert.assert_not_called()


@pytest.mark.parametrize("make", [
    lambda: (json.dumps(subscription_event()).encode(), "t=1,v1=deadbeef"),                          # wrong signature
    lambda: signed(subscription_event(), secret="whsec_someone_else"),                              # signed with another secret
    lambda: signed(subscription_event(), timestamp=time.time() - 3600),                              # replayed after tolerance
    lambda: (json.dumps(subscription_event()).encode(), ""),                                          # no signature
    lambda: (b"not json", signed(subscription_event())[1]),                                          # body does not match signature
])
def test_bad_signatures_are_rejected_before_anything_is_stored(make):
    body, sig = make()
    with patch.object(billing, "upsert_subscription") as upsert, pytest.raises(BillingError) as exc:
        billing.handle_webhook(body, sig)
    assert exc.value.status_code == 400
    upsert.assert_not_called()


def test_tampered_payload_is_rejected():
    body, sig = signed(subscription_event(plan="individual"))
    tampered = body.replace(b"individual", b"team")
    with patch.object(billing, "upsert_subscription") as upsert, pytest.raises(BillingError):
        billing.handle_webhook(tampered, sig)
    upsert.assert_not_called()


def test_webhook_needs_a_configured_secret(monkeypatch):
    monkeypatch.setattr(settings, "stripe_webhook_secret", None)
    with pytest.raises(BillingError) as exc:
        billing.handle_webhook(b"{}", "t=1,v1=x")
    assert exc.value.status_code == 503


# ── plans ────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("sub, expected", [
    (None, "free"),
    ({"plan": "individual", "status": "active"}, "individual"),
    ({"plan": "team", "status": "trialing"}, "team"),
    ({"plan": "team", "status": "past_due"}, "free"),
    ({"plan": "individual", "status": "canceled"}, "free"),
    ({"plan": "individual", "status": "incomplete"}, "free"),
    ({"plan": "free", "status": "active"}, "free"),
    ({"plan": "enterprise", "status": "active"}, "free"),
])
def test_effective_plan(sub, expected):
    assert billing.effective_plan(sub) == expected


# ── checkout / portal ────────────────────────────────────────────────────────

def checkout(plan="individual", existing=None):
    created = SimpleNamespace(url="https://checkout.stripe.test/session")
    with patch.object(billing, "get_subscription", return_value=existing), \
         patch("stripe.checkout.Session.create", return_value=created) as create:
        url = billing.create_checkout_session("user_A", plan)
    return url, create


def test_checkout_creates_a_subscription_session_tagged_with_the_user_and_plan():
    url, create = checkout("team")
    assert url == "https://checkout.stripe.test/session"
    params = create.call_args.kwargs
    assert params["mode"] == "subscription"
    assert params["line_items"] == [{"price": "price_team", "quantity": 1}]
    assert params["client_reference_id"] == "user_A"
    # the webhook relies on the *subscription's* metadata to know whose plan changed
    assert params["subscription_data"]["metadata"] == {"user_id": "user_A", "plan": "team"}
    assert params["success_url"] == "https://app.example/?billing=success"
    assert params["cancel_url"] == "https://app.example/?billing=cancelled"
    assert "customer" not in params


def test_checkout_reuses_the_stripe_customer_after_a_cancellation():
    _, create = checkout(existing={"plan": "individual", "status": "canceled", "stripe_customer_id": "cus_9"})
    assert create.call_args.kwargs["customer"] == "cus_9"


def test_a_paying_user_cannot_start_a_second_subscription():
    with patch.object(billing, "get_subscription", return_value={"plan": "team", "status": "active"}), \
         patch("stripe.checkout.Session.create") as create, pytest.raises(BillingError) as exc:
        billing.create_checkout_session("user_A", "individual")
    assert exc.value.status_code == 409
    create.assert_not_called()


def test_unknown_plan_is_rejected():
    with pytest.raises(BillingError) as exc:
        billing.create_checkout_session("user_A", "enterprise")
    assert exc.value.status_code == 422


def test_checkout_without_price_or_key_reports_billing_is_not_configured(monkeypatch):
    monkeypatch.setattr(settings, "stripe_price_team", None)
    with pytest.raises(BillingError) as exc:
        billing.create_checkout_session("user_A", "team")
    assert exc.value.status_code == 503
    monkeypatch.setattr(settings, "stripe_secret_key", None)
    with patch.object(billing, "get_subscription", return_value=None), pytest.raises(BillingError) as exc2:
        billing.create_checkout_session("user_A", "individual")
    assert exc2.value.status_code == 503


def test_portal_opens_for_a_customer_and_not_for_a_stranger():
    with patch.object(billing, "get_subscription", return_value={"stripe_customer_id": "cus_1"}), \
         patch("stripe.billing_portal.Session.create", return_value=SimpleNamespace(url="https://portal.test")) as create:
        assert billing.create_portal_session("user_A") == "https://portal.test"
    assert create.call_args.kwargs == {"customer": "cus_1", "return_url": "https://app.example/"}
    with patch.object(billing, "get_subscription", return_value=None), pytest.raises(BillingError) as exc:
        billing.create_portal_session("user_A")
    assert exc.value.status_code == 409


# ── endpoints ────────────────────────────────────────────────────────────────

@pytest.fixture
def api(monkeypatch):
    monkeypatch.setattr(settings, "auth_enabled", True)
    monkeypatch.setattr(settings, "clerk_issuer", ISSUER)
    monkeypatch.setattr(settings, "clerk_jwks_url", "https://clerk.test.example/jwks.json")
    monkeypatch.setattr(settings, "clerk_authorized_parties", ORIGIN)
    with patch.object(auth, "_jwks_client", return_value=FakeJwks()), \
         patch.object(app_module, "init_tables"), patch.object(app_module, "init_runs_table"), \
         patch.object(app_module, "init_review_table"), patch("workflow.build_app"), \
         TestClient(app_module.app) as c:
        yield c


AUTH = bearer(mint("user_A"))


def test_usage_endpoint_reports_the_callers_quota(api):
    snap = {"plan": "free", "used": 2, "limit": 3, "remaining": 1, "period_start": "a", "period_end": "b"}
    with patch.object(app_module.usage, "get_usage", return_value=snap) as get_usage:
        assert api.get("/billing/usage", headers=AUTH).json() == snap
    get_usage.assert_called_once_with("user_A")


def test_usage_endpoint_in_local_mode_is_unlimited(api, monkeypatch):
    monkeypatch.setattr(settings, "auth_enabled", False)
    body = api.get("/billing/usage").json()
    assert body["plan"] == "local" and body["limit"] is None


def test_checkout_endpoint_returns_the_stripe_url(api):
    with patch.object(billing, "create_checkout_session", return_value="https://checkout.test") as create:
        r = api.post("/billing/checkout", headers=AUTH, json={"plan": "individual"})
    assert r.json() == {"url": "https://checkout.test"}
    create.assert_called_once_with("user_A", "individual")


def test_checkout_endpoint_maps_billing_errors_to_http_errors(api):
    with patch.object(billing, "get_subscription", return_value={"plan": "team", "status": "active"}):
        r = api.post("/billing/checkout", headers=AUTH, json={"plan": "individual"})
    assert r.status_code == 409 and "already have an active subscription" in r.json()["detail"]
    assert api.post("/billing/checkout", headers=AUTH, json={"plan": "gold"}).status_code == 422


def test_portal_endpoint(api):
    with patch.object(billing, "get_subscription", return_value=None):
        assert api.post("/billing/portal", headers=AUTH).status_code == 409


def test_webhook_endpoint_accepts_a_signed_event_without_a_login(api):
    body, sig = signed(subscription_event())
    with patch.object(billing, "upsert_subscription", return_value=True) as upsert:
        r = api.post("/billing/webhook", content=body, headers={"stripe-signature": sig})
    assert r.status_code == 200 and r.json()["handled"] is True
    assert upsert.call_args.kwargs["user_id"] == "user_A"


def test_webhook_endpoint_rejects_a_forged_event(api):
    body = json.dumps(subscription_event()).encode()
    with patch.object(billing, "upsert_subscription") as upsert:
        r = api.post("/billing/webhook", content=body, headers={"stripe-signature": "t=1,v1=forged"})
    assert r.status_code == 400
    upsert.assert_not_called()
