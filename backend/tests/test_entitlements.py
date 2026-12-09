"""Entitlement gate: paid actions need an active plan, and only the Stripe webhook grants one."""
import re
from pathlib import Path

import pytest
from fastapi.routing import APIRoute
from sqlmodel import select

import main
from auth import get_active_subscriber
from models import CreditTransaction, User
from tests.test_billing_credits import send_event
from tests.test_open_endpoints import iter_routes

BACKEND = Path(__file__).resolve().parent.parent

# Every endpoint that spends money on a third party (LLM, Replicate, transcript scraping)
# must require an active plan, checked before any work starts.
PAID_ACTIONS = [
    ("post", "/api/ideation/clips/c1/outline", {}),
    ("post", "/api/ideation/generate-titles", {"json": {}}),
    ("post", "/api/ideation/readapt-outline", {"json": {}}),
    ("post", "/api/ideation/generate-script", {"json": {}}),
    ("post", "/api/ideation/generate-thumbnails", {"json": {}}),
    ("post", "/api/lab/transcript/fetch", {"json": {}}),
    ("post", "/api/lab/extract/script", {"json": {}}),
    ("post", "/api/lab/extract/title", {"json": {}}),
    ("post", "/api/lab/extract/thumbnail", {"json": {}}),
    ("post", "/api/lab/extract/summary", {"json": {}}),
    ("post", "/api/workflows/00000000-0000-0000-0000-000000000000/execute", {"json": {"input_data": {}}}),
    ("post", "/api/replicate/models/refresh", {}),
]


def depends_on_subscriber(dependant):
    return dependant.call is get_active_subscriber or any(
        depends_on_subscriber(child) for child in dependant.dependencies
    )


@pytest.mark.parametrize("method,url,kwargs", PAID_ACTIONS)
def test_paid_action_rejects_non_subscriber_before_work(client, freeloader, method, url, kwargs):
    assert freeloader.user.credit_balance > 0  # credits alone do not unlock paid actions
    response = getattr(client, method)(url, headers=freeloader.headers, **kwargs)
    assert response.status_code == 403


@pytest.mark.parametrize("method,url,kwargs", PAID_ACTIONS)
def test_paid_action_requires_login(client, method, url, kwargs):
    assert getattr(client, method)(url, **kwargs).status_code == 401


# refresh would call Replicate for real; its gate is covered by the registration test below.
PAID_ACTIONS_SAFE_TO_CALL = [a for a in PAID_ACTIONS if "models/refresh" not in a[1]]


@pytest.mark.parametrize("method,url,kwargs", PAID_ACTIONS_SAFE_TO_CALL)
@pytest.mark.parametrize("plan", ["active", "trialing"])
def test_paid_user_passes_the_gate(client, db, method, url, kwargs, plan):
    from tests.conftest import Account
    account = Account(db, subscription=plan)
    response = getattr(client, method)(url, headers=account.headers, **kwargs)
    # Empty bodies fail validation or find no row, but never "Active subscription required".
    assert response.status_code not in (401, 403), response.text


def test_paid_action_routes_are_registered_with_the_gate():
    routes = {(r.path, m.lower()): r for r in iter_routes(main.app.routes) for m in r.methods}
    for method, url, _ in PAID_ACTIONS:
        matches = [r for (path, m), r in routes.items()
                   if m == method and re.fullmatch(re.sub(r"\{[^}]+\}", "[^/]+", path), url)]
        assert matches, f"{method} {url} is not a route any more: update PAID_ACTIONS"
        assert depends_on_subscriber(matches[0].dependant), f"{method} {url} is not gated"


def make_customer(db, account, customer="cus_1"):
    account.user.stripe_customer_id = customer
    db.add(account.user)
    db.commit()


def subscription(status, customer="cus_1", **extra):
    return {"id": "sub_1", "object": "subscription", "customer": customer, "status": status, **extra}


def status_of(db, account):
    db.expire_all()
    return db.get(User, account.id).subscription_status


def test_subscription_events_drive_the_plan(client, db, freeloader):
    make_customer(db, freeloader)
    assert send_event(client, subscription("active", current_period_end=1900000000),
                      "customer.subscription.updated").status_code == 200
    assert status_of(db, freeloader) == "active"
    assert client.get("/api/clips", headers=freeloader.headers).status_code == 200

    assert send_event(client, subscription("canceled"), "customer.subscription.deleted").status_code == 200
    assert status_of(db, freeloader) == "canceled"
    assert client.get("/api/clips", headers=freeloader.headers).status_code == 403


def test_checkout_session_completed_never_activates_a_plan(client, db, freeloader):
    make_customer(db, freeloader)
    checkout = {"id": "cs_9", "object": "checkout.session", "mode": "subscription", "payment_status": "paid",
                "customer": "cus_1", "metadata": {"user_id": str(freeloader.id)}}
    assert send_event(client, checkout).status_code == 200
    assert status_of(db, freeloader) == "inactive"  # only customer.subscription.* changes the plan
    assert db.exec(select(CreditTransaction)).all() == []


def test_forged_subscription_event_is_rejected(client, db, freeloader):
    make_customer(db, freeloader)
    assert send_event(client, subscription("active"), "customer.subscription.updated",
                      secret="whsec_wrong").status_code == 400
    assert client.post("/billing/webhook", json=subscription("active")).status_code == 400
    assert status_of(db, freeloader) == "inactive"


def test_webhook_refuses_everything_when_secret_unset(client, db, freeloader, monkeypatch):
    import routers.billing as billing
    make_customer(db, freeloader)
    monkeypatch.setattr(billing, "STRIPE_WEBHOOK_SECRET", None)
    assert send_event(client, subscription("active"), "customer.subscription.updated").status_code == 503
    assert status_of(db, freeloader) == "inactive"


def test_sync_endpoint_cannot_activate_a_plan(client, db, freeloader, monkeypatch):
    import stripe
    make_customer(db, freeloader)
    active = {"id": "sub_1", "status": "active", "current_period_end": 1900000000}
    monkeypatch.setattr(stripe.Subscription, "list", lambda **kw: type("L", (), {"data": [active]})())
    client.post("/billing/sync", headers=freeloader.headers)
    assert status_of(db, freeloader) == "inactive"


def test_registration_input_has_no_plan_or_credit_fields():
    assert set(main.UserCreate.model_fields) == {"email", "password"}
    assert User.model_fields["subscription_status"].default == "inactive"


def test_only_the_webhook_handler_writes_subscription_status():
    writers = []
    for path in BACKEND.rglob("*.py"):
        rel = path.relative_to(BACKEND).as_posix()
        if rel.startswith(("tests/", "venv/", ".venv/", "alembic/")) or rel == "models.py":
            continue
        if re.search(r"\.subscription_status\s*=[^=]|subscription_status\s*=\s*['\"]", path.read_text()):
            writers.append(rel)
    assert writers == ["routers/billing.py"]


def test_stale_subscription_deletion_does_not_cancel_a_newer_plan(client, db, freeloader):
    make_customer(db, freeloader)
    new = subscription("active")
    new["id"] = "sub_new"
    assert send_event(client, new, "customer.subscription.updated").status_code == 200
    old = subscription("canceled")
    old["id"] = "sub_old"
    assert send_event(client, old, "customer.subscription.deleted").status_code == 200
    assert status_of(db, freeloader) == "active"


def test_only_credit_service_writes_credit_balance():
    writers = []
    for path in BACKEND.rglob("*.py"):
        rel = path.relative_to(BACKEND).as_posix()
        if rel.startswith(("tests/", "venv/", ".venv/", "alembic/")) or rel in ("models.py", "services/credit_service.py"):
            continue
        if re.search(r"credit_balance\s*[-+]?=[^=]|setattr\([^)]*credit_balance|subscription_status[\"']\s*,", path.read_text()):
            writers.append(rel)
    assert writers == []


def test_no_route_can_grant_a_plan_besides_the_webhook():
    names = {r.path for r in iter_routes(main.app.routes) if isinstance(r, APIRoute)}
    assert not {p for p in names if "activate" in p or "grant" in p or "debug" in p}
