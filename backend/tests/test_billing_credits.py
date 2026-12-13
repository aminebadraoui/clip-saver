import uuid
import hashlib
import hmac
import json
import time
from types import SimpleNamespace

import stripe
from sqlmodel import Session, select

from database import engine
from models import CreditTransaction, User
from services.credit_service import CreditService

WEBHOOK_SECRET = "whsec_test_dummy"


def balance(db, account):
    db.expire_all()
    return db.get(User, account.id).credit_balance


def send_event(client, checkout, event_type="checkout.session.completed", secret=WEBHOOK_SECRET):
    payload = json.dumps({"id": "evt_1", "object": "event", "type": event_type, "data": {"object": checkout}})
    timestamp = int(time.time())
    signature = hmac.new(secret.encode(), f"{timestamp}.{payload}".encode(), hashlib.sha256).hexdigest()
    return client.post("/billing/webhook", content=payload,
                       headers={"stripe-signature": f"t={timestamp},v1={signature}"})


def paid_checkout(account, **overrides):
    checkout = {
        "id": "cs_1", "object": "checkout.session", "mode": "payment", "payment_status": "paid",
        "payment_intent": "pi_1", "currency": "usd", "amount_total": 2000,
        "metadata": {"kind": "credits", "user_id": str(account.id), "package_id": "basic"},
    }
    checkout.update(overrides)
    return checkout


def test_purchase_grants_nothing_and_returns_checkout(client, db, alice, monkeypatch):
    calls = {}

    def fake_create(**kwargs):
        calls.update(kwargs)
        return SimpleNamespace(url="https://checkout.stripe.test/x", id="cs_1")

    monkeypatch.setattr(stripe.checkout.Session, "create", fake_create)
    response = client.post("/api/credits/purchase", json={"package_id": "basic"}, headers=alice.headers)

    assert response.status_code == 200
    assert response.json() == {"checkout_url": "https://checkout.stripe.test/x", "session_id": "cs_1"}
    assert balance(db, alice) == 100
    assert db.exec(select(CreditTransaction)).all() == []
    assert calls["mode"] == "payment"
    assert calls["line_items"][0]["price_data"]["unit_amount"] == 2000
    assert calls["metadata"]["user_id"] == str(alice.id)


def test_purchase_without_stripe_configuration_grants_nothing(client, db, alice, monkeypatch):
    monkeypatch.delenv("STRIPE_SECRET_KEY")
    response = client.post("/api/credits/purchase", json={"package_id": "basic"}, headers=alice.headers)
    assert response.status_code == 503
    assert balance(db, alice) == 100


def test_purchase_requires_auth_and_known_package(client, alice):
    assert client.post("/api/credits/purchase", json={"package_id": "basic"}).status_code == 401
    assert client.post("/api/credits/purchase", json={"package_id": "nope"}, headers=alice.headers).status_code == 404


def test_paid_webhook_grants_exactly_once(client, db, alice):
    assert send_event(client, paid_checkout(alice)).status_code == 200
    assert balance(db, alice) == 100 + 550
    assert send_event(client, paid_checkout(alice)).status_code == 200
    assert send_event(client, paid_checkout(alice), "checkout.session.async_payment_succeeded").status_code == 200
    assert balance(db, alice) == 100 + 550
    assert len(db.exec(select(CreditTransaction)).all()) == 1


def test_grant_does_not_overwrite_a_concurrent_balance_change(db, alice):
    with Session(engine) as session:
        held = session.get(User, alice.id)       # loaded before the other write
        assert held.credit_balance == 100
        with Session(engine) as other:
            user = other.get(User, alice.id)
            user.credit_balance += 50
            other.add(user)
            other.commit()
        CreditService.grant_purchase(session, alice.id, 30, "pack", "pi_stale")
    assert balance(db, alice) == 180


def test_webhook_ignores_unpaid_wrong_amount_and_other_checkouts(client, db, alice):
    bad = [
        paid_checkout(alice, payment_status="unpaid"),
        paid_checkout(alice, amount_total=1),
        paid_checkout(alice, currency="jpy"),
        paid_checkout(alice, mode="subscription"),
        paid_checkout(alice, metadata={}),
        paid_checkout(alice, metadata={"kind": "credits", "user_id": "x", "package_id": "basic"}),
    ]
    for checkout in bad:
        assert send_event(client, checkout).status_code == 200
    assert balance(db, alice) == 100


def test_webhook_rejects_bad_or_missing_signature(client, db, alice):
    assert send_event(client, paid_checkout(alice), secret="whsec_wrong").status_code == 400
    assert client.post("/billing/webhook", json=paid_checkout(alice)).status_code == 400
    assert balance(db, alice) == 100


def test_subscription_webhook_still_updates_status(client, db, freeloader):
    freeloader.user.stripe_customer_id = "cus_1"
    db.add(freeloader.user)
    db.commit()
    subscription = {"id": "sub_1", "object": "subscription", "customer": "cus_1", "status": "active"}
    assert send_event(client, subscription, "customer.subscription.updated").status_code == 200
    db.expire_all()
    assert db.get(User, freeloader.id).subscription_status == "active"


def test_debug_activate_is_gone(client, db, freeloader):
    response = client.post("/billing/debug-activate", headers=freeloader.headers)
    assert response.status_code in (404, 405)
    db.expire_all()
    assert db.get(User, freeloader.id).subscription_status == "inactive"


# --- PostHog funnel analytics (purchase) ---

def _capture_spy(monkeypatch):
    sent = []

    class Resp:
        status = 200
        def __enter__(self): return self
        def __exit__(self, *a): return False

    monkeypatch.setattr("services.analytics.urllib.request.urlopen",
                        lambda req, timeout=None: (sent.append(json.loads(req.data)), Resp())[1])
    return sent


def test_purchase_event_has_no_pii(client, db, alice, monkeypatch):
    monkeypatch.setenv("POSTHOG_KEY", "phc_test")
    monkeypatch.setenv("POSTHOG_HOST", "https://ph.test")
    sent = _capture_spy(monkeypatch)

    assert send_event(client, paid_checkout(alice)).status_code == 200

    assert len(sent) == 1
    event = sent[0]
    assert event["event"] == "purchase"
    assert event["distinct_id"] == str(alice.id)
    assert event["properties"] == {"pack": "basic", "source": "credits", "app": "clip-saver"}
    assert db.get(User, alice.id).email not in json.dumps(event)

    # Stripe retry: nothing granted again, so no second event
    send_event(client, paid_checkout(alice))
    assert len(sent) == 1


def test_subscription_checkout_emits_purchase(client, db, alice, monkeypatch):
    monkeypatch.setenv("POSTHOG_KEY", "phc_test")
    sent = _capture_spy(monkeypatch)
    checkout = {"id": "cs_sub", "created": 1700000000, "mode": "subscription", "payment_status": "paid",
                "metadata": {"kind": "subscription", "user_id": str(alice.id)}}
    assert send_event(client, checkout).status_code == 200
    assert [e["event"] for e in sent] == ["purchase"]
    assert sent[0]["properties"]["plan"] == "pro"
    assert db.get(User, alice.id).email not in json.dumps(sent[0])


def test_capture_is_noop_without_key(client, db, alice, monkeypatch):
    monkeypatch.delenv("POSTHOG_KEY", raising=False)
    sent = _capture_spy(monkeypatch)
    assert send_event(client, paid_checkout(alice)).status_code == 200
    assert sent == []
    assert balance(db, alice) == 100 + 550  # credits still granted


def test_subscription_purchase_skipped_for_unknown_user(client, db, monkeypatch):
    monkeypatch.setenv("POSTHOG_KEY", "phc_test")
    sent = _capture_spy(monkeypatch)
    checkout = {"id": "cs_sub2", "mode": "subscription", "payment_status": "paid",
                "metadata": {"kind": "subscription", "user_id": str(uuid.uuid4())}}
    assert send_event(client, checkout).status_code == 200
    assert sent == []
