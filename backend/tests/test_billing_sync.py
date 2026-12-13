"""/billing/sync unlocks a paid user even when no webhook arrived."""
import stripe

from models import User


def fake_list(*subs):
    def _list(**kwargs):
        return stripe.ListObject.construct_from({"object": "list", "data": list(subs)}, "sk_test_x")
    return _list


def sub(sub_id, status):
    return {"id": sub_id, "object": "subscription", "customer": "cus_sync", "status": status,
            "cancel_at": None, "cancel_at_period_end": False,
            "items": {"object": "list", "data": [{"current_period_end": 1900000000}]}}


def test_sync_sets_status_from_stripe(client, db, freeloader, monkeypatch):
    user = db.get(User, freeloader.id)
    user.stripe_customer_id = "cus_sync"
    db.add(user)
    db.commit()
    monkeypatch.setattr(stripe.Subscription, "list",
                        fake_list(sub("sub_new", "incomplete"), sub("sub_paid", "active")))

    r = client.post("/billing/sync", headers=freeloader.headers)

    assert r.status_code == 200, r.text
    assert "password_hash" not in r.text
    db.expire_all()
    user = db.get(User, freeloader.id)
    assert (user.subscription_status, user.subscription_id) == ("active", "sub_paid")
