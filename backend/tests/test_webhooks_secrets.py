import base64
import hashlib
import hmac
import json
import os
import re
import subprocess
import sys
import time

import pytest
from jose import jwt

from conftest import BACKEND, REPLICATE_FIXTURE_BYTES, now_ms
from models import AsyncJob

KEY = REPLICATE_FIXTURE_BYTES


def signed_headers(body: bytes, key=KEY, timestamp=None):
    timestamp = str(int(timestamp or time.time()))
    digest = hmac.new(key, f"msg_1.{timestamp}.".encode() + body, hashlib.sha256).digest()
    return {
        "webhook-id": "msg_1",
        "webhook-timestamp": timestamp,
        "webhook-signature": f"v1,bogus v1,{base64.b64encode(digest).decode()}",
    }


@pytest.fixture
def job(db, alice):
    row = AsyncJob(type="video_outline", input_payload="{}", prediction_id="pred_1",
                   created_at=now_ms(), updated_at=now_ms(), user_id=alice.id)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


BODY = json.dumps({"id": "pred_1", "status": "succeeded", "output": "done"}).encode()


def status_of(db, job):
    db.expire_all()
    return db.get(AsyncJob, job.id).status


def test_replicate_signed_webhook_updates_job(client, db, job):
    assert client.post("/api/webhooks/replicate", content=BODY, headers=signed_headers(BODY)).status_code == 200
    assert status_of(db, job) == "succeeded"


@pytest.mark.parametrize("headers", [
    {},
    signed_headers(BODY, key=b"wrong"),
    signed_headers(b"other body"),
    signed_headers(BODY, timestamp=time.time() - 3600),
    {**signed_headers(BODY), "webhook-timestamp": "soon"},
    {**signed_headers(BODY), "webhook-id": "msg_2"},
])
def test_replicate_forged_webhook_is_rejected(client, db, job, headers):
    assert client.post("/api/webhooks/replicate", content=BODY, headers=headers).status_code == 401
    assert status_of(db, job) == "pending"


def test_replicate_webhook_fails_closed_without_secret(client, db, job, monkeypatch):
    monkeypatch.delenv("REPLICATE_WEBHOOK_SIGNING_SECRET")
    assert client.post("/api/webhooks/replicate", content=BODY, headers=signed_headers(BODY)).status_code == 503
    assert status_of(db, job) == "pending"


@pytest.mark.parametrize("value", [None, "", "short"])
def test_api_refuses_to_start_without_strong_secret_key(value, tmp_path):
    env = {k: v for k, v in os.environ.items() if k != "SECRET_KEY"}
    if value is not None:
        env["SECRET_KEY"] = value
    # Stub dotenv so a developer's local backend/.env cannot supply the key.
    code = ("import sys, types; m = types.ModuleType('dotenv'); m.load_dotenv = lambda *a, **k: None; "
            f"sys.modules['dotenv'] = m; sys.path.insert(0, {str(BACKEND)!r}); import auth")
    result = subprocess.run([sys.executable, "-c", code], env=env, cwd=tmp_path, capture_output=True, text=True)
    assert result.returncode != 0
    assert "SECRET_KEY must be set" in result.stderr


def test_token_signed_with_old_hardcoded_key_is_rejected(client, alice):
    forged = jwt.encode({"sub": alice.user.email, "exp": int(time.time()) + 60}, "supersecretkey", algorithm="HS256")
    assert client.get("/users/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401


def test_no_key_literals_in_source():
    auth_source = (BACKEND / "auth.py").read_text()
    assert not re.search(r"SECRET_KEY\s*=\s*[\"']", auth_source)
    scrape_source = (BACKEND / "test_scrape.py").read_text()
    assert not re.search(r"API_KEY\s*=.*or\s*[\"']", scrape_source)
    assert 'os.getenv("SCRAPECREATORS_API_KEY")' in scrape_source
