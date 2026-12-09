"""Mocked-Stripe tests for /billing/create-checkout-session and /billing/create-portal-session.

No live Stripe call: every stripe.* entry point the routes use is replaced.
"""
from types import SimpleNamespace

import pytest
import stripe
from sqlmodel import select

from models import User
from routers import billing

PRICE_ID = "price_test_pro"


class FakeStripe:
    """Records calls and lets a test script Stripe's answers."""

    def __init__(self):
        self.calls = []
        self.missing_customers = set()  # customer ids Stripe answers "No such customer" for
        self.list_result = []
        self.fail_customer_create = False
        self.created = 0

    def customer_create(self, **kwargs):
        self.calls.append(("Customer.create", kwargs))
        if self.fail_customer_create:
            raise stripe.error.APIConnectionError("stripe down")
        self.created += 1
        return SimpleNamespace(id=f"cus_new_{self.created}")

    def customer_list(self, **kwargs):
        self.calls.append(("Customer.list", kwargs))
        return SimpleNamespace(data=self.list_result)

    def _check_customer(self, kwargs):
        if kwargs["customer"] in self.missing_customers:
            raise stripe.error.InvalidRequestError(f"No such customer: '{kwargs['customer']}'", "customer")

    def checkout_create(self, **kwargs):
        self.calls.append(("checkout.Session.create", kwargs))
        self._check_customer(kwargs)
        return SimpleNamespace(url="https://checkout.stripe.test/c")

    def portal_create(self, **kwargs):
        self.calls.append(("billing_portal.Session.create", kwargs))
        self._check_customer(kwargs)
        return SimpleNamespace(url="https://billing.stripe.test/p")

    def names(self):
        return [name for name, _ in self.calls]

    def kwargs_of(self, name):
        return [kw for n, kw in self.calls if n == name]


@pytest.fixture(autouse=True)
def in_tmp_dir(tmp_path, monkeypatch):
    # The routes write error.log / portal_debug.log into the working directory.
    monkeypatch.chdir(tmp_path)


@pytest.fixture
def fake_stripe(monkeypatch):
    fake = FakeStripe()
    monkeypatch.setattr(stripe.Customer, "create", fake.customer_create)
    monkeypatch.setattr(stripe.Customer, "list", fake.customer_list)
    monkeypatch.setattr(stripe.checkout.Session, "create", fake.checkout_create)
    monkeypatch.setattr(stripe.billing_portal.Session, "create", fake.portal_create)
    monkeypatch.setattr(billing, "STRIPE_PRICE_ID", PRICE_ID)
    monkeypatch.setattr(billing, "CLIENT_URL", "https://app.test")
    return fake


def stored_customer(db, account):
    db.expire_all()
    return db.get(User, account.id).stripe_customer_id


def set_customer(db, account, customer_id):
    user = db.get(User, account.id)
    user.stripe_customer_id = customer_id
    db.add(user)
    db.commit()


# ---- checkout ---------------------------------------------------------------

def test_checkout_success_uses_configured_price(client, db, freeloader, fake_stripe):
    set_customer(db, freeloader, "cus_existing")
    response = client.post("/billing/create-checkout-session", headers=freeloader.headers)

    assert response.status_code == 200
    assert response.json() == {"url": "https://checkout.stripe.test/c"}
    assert fake_stripe.names() == ["checkout.Session.create"]
    kwargs = fake_stripe.kwargs_of("checkout.Session.create")[0]
    assert kwargs["customer"] == "cus_existing"
    assert kwargs["mode"] == "subscription"
    assert kwargs["line_items"] == [{"price": PRICE_ID, "quantity": 1}]
    assert kwargs["metadata"]["user_id"] == str(freeloader.id)
    assert kwargs["subscription_data"]["metadata"]["user_id"] == str(freeloader.id)
    assert kwargs["success_url"].startswith("https://app.test/subscription")
    assert kwargs["cancel_url"] == "https://app.test/subscription?canceled=true"


def test_checkout_creates_missing_customer_and_stores_it(client, db, freeloader, fake_stripe):
    assert stored_customer(db, freeloader) is None
    response = client.post("/billing/create-checkout-session", headers=freeloader.headers)

    assert response.status_code == 200
    assert fake_stripe.names() == ["Customer.create", "checkout.Session.create"]
    assert fake_stripe.kwargs_of("Customer.create")[0]["metadata"] == {"user_id": str(freeloader.id)}
    assert stored_customer(db, freeloader) == "cus_new_1"
    assert fake_stripe.kwargs_of("checkout.Session.create")[0]["customer"] == "cus_new_1"


def test_checkout_recreates_customer_deleted_in_stripe(client, db, freeloader, fake_stripe):
    set_customer(db, freeloader, "cus_gone")
    fake_stripe.missing_customers.add("cus_gone")
    response = client.post("/billing/create-checkout-session", headers=freeloader.headers)

    assert response.status_code == 200
    assert fake_stripe.names() == ["checkout.Session.create", "Customer.create", "checkout.Session.create"]
    assert stored_customer(db, freeloader) == "cus_new_1"
    assert fake_stripe.kwargs_of("checkout.Session.create")[1]["customer"] == "cus_new_1"


def test_checkout_stripe_failure_is_500_and_grants_nothing(client, db, freeloader, fake_stripe):
    fake_stripe.fail_customer_create = True
    response = client.post("/billing/create-checkout-session", headers=freeloader.headers)

    assert response.status_code == 500
    db.expire_all()
    assert db.get(User, freeloader.id).subscription_status == "inactive"
    assert stored_customer(db, freeloader) is None


def test_checkout_requires_auth(client, db, fake_stripe):
    assert client.post("/billing/create-checkout-session").status_code == 401
    assert client.post("/billing/create-checkout-session",
                       headers={"Authorization": "Bearer nonsense"}).status_code == 401
    assert fake_stripe.calls == []


# ---- portal -----------------------------------------------------------------

def test_portal_success_for_subscriber(client, db, alice, fake_stripe):
    set_customer(db, alice, "cus_alice")
    response = client.post("/billing/create-portal-session", headers=alice.headers)

    assert response.status_code == 200
    assert response.json() == {"url": "https://billing.stripe.test/p"}
    assert fake_stripe.names() == ["billing_portal.Session.create"]
    kwargs = fake_stripe.kwargs_of("billing_portal.Session.create")[0]
    assert kwargs["customer"] == "cus_alice"
    assert kwargs["return_url"] == "https://app.test/settings"


def test_portal_missing_customer_reuses_existing_stripe_customer_by_email(client, db, alice, fake_stripe):
    fake_stripe.list_result = [SimpleNamespace(id="cus_by_email")]
    response = client.post("/billing/create-portal-session", headers=alice.headers)

    assert response.status_code == 200
    assert fake_stripe.names() == ["Customer.list", "billing_portal.Session.create"]
    assert stored_customer(db, alice) == "cus_by_email"
    assert fake_stripe.kwargs_of("billing_portal.Session.create")[0]["customer"] == "cus_by_email"


def test_portal_missing_customer_creates_one(client, db, alice, fake_stripe):
    response = client.post("/billing/create-portal-session", headers=alice.headers)

    assert response.status_code == 200
    assert fake_stripe.names() == ["Customer.list", "Customer.create", "billing_portal.Session.create"]
    assert stored_customer(db, alice) == "cus_new_1"


def test_portal_recovers_customer_deleted_in_stripe(client, db, alice, fake_stripe):
    set_customer(db, alice, "cus_gone")
    fake_stripe.missing_customers.add("cus_gone")
    response = client.post("/billing/create-portal-session", headers=alice.headers)

    assert response.status_code == 200
    assert stored_customer(db, alice) == "cus_new_1"
    assert fake_stripe.kwargs_of("billing_portal.Session.create")[-1]["customer"] == "cus_new_1"


def test_portal_non_subscriber_never_gains_access(client, db, freeloader, fake_stripe):
    """The portal is open to any signed-in user (a lapsed subscriber must reach it to resubscribe or
    fix a card). It must not change the plan: only Stripe webhooks do that."""
    response = client.post("/billing/create-portal-session", headers=freeloader.headers)

    assert response.status_code == 200
    db.expire_all()
    assert db.get(User, freeloader.id).subscription_status == "inactive"
    assert client.get("/api/clips", headers=freeloader.headers).status_code == 403


def test_portal_stripe_failure_is_500(client, db, alice, fake_stripe):
    fake_stripe.fail_customer_create = True
    response = client.post("/billing/create-portal-session", headers=alice.headers)

    assert response.status_code == 500
    assert stored_customer(db, alice) is None


def test_portal_requires_auth(client, fake_stripe):
    assert client.post("/billing/create-portal-session").status_code == 401
    assert fake_stripe.calls == []
