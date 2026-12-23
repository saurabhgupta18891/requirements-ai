"""Subscriptions: Stripe Checkout, customer portal and webhook handling.

Billing state comes only from signed Stripe webhooks, never from the browser redirect.
Checkout puts `user_id` and `plan` on the *subscription's* metadata, so every
`customer.subscription.*` event identifies its user regardless of event order. A user is on a
paid plan while the subscription is `active` or `trialing`.
"""

import json
import logging
from typing import Any, Dict, Optional

from config import settings
from tools.db import connect

logger = logging.getLogger(__name__)

PLANS = ("individual", "team")
PAID_STATUSES = ("active", "trialing")
HANDLED_EVENTS = (
    "customer.subscription.created",
    "customer.subscription.updated",
    "customer.subscription.deleted",
)

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS subscriptions (
    user_id                 TEXT PRIMARY KEY,
    plan                    TEXT NOT NULL DEFAULT 'free',
    status                  TEXT NOT NULL DEFAULT 'none',
    stripe_customer_id      TEXT,
    stripe_subscription_id  TEXT,
    current_period_end      TIMESTAMPTZ,
    last_event_at           BIGINT NOT NULL DEFAULT 0,
    updated_at              TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS subscriptions_customer_idx ON subscriptions (stripe_customer_id);
"""


class BillingError(Exception):
    """A billing request that cannot be served; carries the HTTP status to return."""

    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.message = message


def init_table() -> None:
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(CREATE_TABLE_SQL)


# ── subscription state ───────────────────────────────────────────────────────

def get_subscription(user_id: str) -> Optional[Dict[str, Any]]:
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT plan, status, stripe_customer_id, stripe_subscription_id, current_period_end
                FROM subscriptions WHERE user_id = %s
                """,
                (user_id,),
            )
            row = cur.fetchone()
    if not row:
        return None
    return {
        "plan": row[0],
        "status": row[1],
        "stripe_customer_id": row[2],
        "stripe_subscription_id": row[3],
        "current_period_end": row[4].isoformat() if row[4] else None,
    }


def effective_plan(subscription: Optional[Dict[str, Any]]) -> str:
    """'individual' | 'team' while the subscription is paid up, otherwise 'free'."""
    if subscription and subscription.get("status") in PAID_STATUSES and subscription.get("plan") in PLANS:
        return subscription["plan"]
    return "free"


def upsert_subscription(
    user_id: str,
    plan: str,
    status: str,
    customer_id: Optional[str],
    subscription_id: Optional[str],
    period_end: Optional[int],
    event_created: int,
) -> bool:
    """Apply a webhook event unless a newer one was already applied. Returns True when written."""
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO subscriptions (user_id, plan, status, stripe_customer_id, stripe_subscription_id,
                                           current_period_end, last_event_at)
                VALUES (%s, %s, %s, %s, %s, to_timestamp(%s), %s)
                ON CONFLICT (user_id) DO UPDATE SET
                    plan = EXCLUDED.plan,
                    status = EXCLUDED.status,
                    stripe_customer_id = COALESCE(EXCLUDED.stripe_customer_id, subscriptions.stripe_customer_id),
                    stripe_subscription_id = EXCLUDED.stripe_subscription_id,
                    current_period_end = EXCLUDED.current_period_end,
                    last_event_at = EXCLUDED.last_event_at,
                    updated_at = NOW()
                WHERE EXCLUDED.last_event_at >= subscriptions.last_event_at
                """,
                (user_id, plan, status, customer_id, subscription_id, period_end, event_created),
            )
            written = cur.rowcount == 1
    return written


# ── Stripe ───────────────────────────────────────────────────────────────────

def _stripe():
    import stripe

    if not settings.stripe_secret_key:
        raise BillingError(503, "Billing is not configured")
    stripe.api_key = settings.stripe_secret_key
    return stripe


def price_id_for(plan: str) -> Optional[str]:
    return {"individual": settings.stripe_price_individual, "team": settings.stripe_price_team}.get(plan)


def plan_for_price(price_id: Optional[str]) -> Optional[str]:
    for plan in PLANS:
        if price_id and price_id == price_id_for(plan):
            return plan
    return None


def create_checkout_session(user_id: str, plan: str) -> str:
    """Return the Stripe Checkout URL for subscribing `user_id` to `plan`."""
    if plan not in PLANS:
        raise BillingError(422, f"Unknown plan '{plan}'. Choose from: {', '.join(PLANS)}")
    price = price_id_for(plan)
    if not price:
        raise BillingError(503, "Billing is not configured")

    existing = get_subscription(user_id)
    if effective_plan(existing) != "free":
        raise BillingError(409, "You already have an active subscription. Use Manage billing to change it.")

    stripe = _stripe()
    metadata = {"user_id": user_id, "plan": plan}
    params: Dict[str, Any] = {
        "mode": "subscription",
        "line_items": [{"price": price, "quantity": 1}],
        "client_reference_id": user_id,
        "metadata": metadata,
        "subscription_data": {"metadata": metadata},
        "success_url": f"{settings.frontend_url}/?billing=success",
        "cancel_url": f"{settings.frontend_url}/?billing=cancelled",
    }
    if existing and existing.get("stripe_customer_id"):
        params["customer"] = existing["stripe_customer_id"]  # reuse the customer after a cancellation
    session = stripe.checkout.Session.create(**params)
    return session.url


def create_portal_session(user_id: str) -> str:
    """Return the Stripe customer-portal URL (change plan, update card, cancel)."""
    existing = get_subscription(user_id)
    if not existing or not existing.get("stripe_customer_id"):
        raise BillingError(409, "No billing account yet")
    stripe = _stripe()
    session = stripe.billing_portal.Session.create(customer=existing["stripe_customer_id"], return_url=f"{settings.frontend_url}/")
    return session.url


def _period_end(subscription: Dict[str, Any]) -> Optional[int]:
    """The billing-period end; newer Stripe API versions moved it onto the subscription items."""
    if subscription.get("current_period_end"):
        return subscription["current_period_end"]
    items = (subscription.get("items") or {}).get("data") or []
    return items[0].get("current_period_end") if items else None


def handle_webhook(payload: bytes, signature: Optional[str]) -> Dict[str, Any]:
    """Verify the Stripe signature and apply the event. Raises BillingError(400) on a bad signature."""
    import stripe

    if not settings.stripe_webhook_secret:
        raise BillingError(503, "Billing is not configured")
    try:
        stripe.Webhook.construct_event(payload, signature or "", settings.stripe_webhook_secret)  # verifies signature + age
        event = json.loads(payload)  # plain dicts: the SDK's event object is not a dict
    except (ValueError, stripe.SignatureVerificationError) as exc:
        logger.warning("billing | rejected webhook: %s", exc)
        raise BillingError(400, "Invalid webhook signature") from exc

    if event["type"] not in HANDLED_EVENTS:
        return {"handled": False, "type": event["type"]}

    sub = event["data"]["object"]
    metadata = sub.get("metadata") or {}
    user_id = metadata.get("user_id")
    if not user_id:
        logger.warning("billing | subscription %s has no user_id metadata; ignored", sub.get("id"))
        return {"handled": False, "type": event["type"]}

    price = (((sub.get("items") or {}).get("data") or [{}])[0].get("price") or {}).get("id")
    plan = metadata.get("plan") if metadata.get("plan") in PLANS else plan_for_price(price)
    status = "canceled" if event["type"] == "customer.subscription.deleted" else sub.get("status", "none")
    written = upsert_subscription(
        user_id=user_id,
        plan=plan or "free",
        status=status,
        customer_id=sub.get("customer"),
        subscription_id=sub.get("id"),
        period_end=_period_end(sub),
        event_created=int(event.get("created") or 0),
    )
    logger.info("billing | %s user=%s plan=%s status=%s applied=%s", event["type"], user_id, plan, status, written)
    return {"handled": True, "type": event["type"], "applied": written}
