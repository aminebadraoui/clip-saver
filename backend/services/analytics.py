"""Server-side PostHog capture (docs/ANALYTICS.md). No-op unless POSTHOG_KEY is set.

Properties must never contain PII: opaque user id as distinct_id, plus plan/price id,
credits pack and source only.
"""
import json
import os
import urllib.request
import uuid
from datetime import datetime, timezone

_ALLOWED_PROPS = {"plan", "price_id", "pack", "source"}
# The PostHog project is shared between apps: every event says which app sent it.
APP_NAME = "clip-saver"


def capture(event: str, user_id, properties: dict | None = None, dedupe_key: str | None = None,
            created: int | None = None) -> bool:
    """Send one event. Never raises. Returns True if a request was sent OK."""
    key = os.getenv("POSTHOG_KEY")
    if not key or not user_id:
        return False
    host = (os.getenv("POSTHOG_HOST") or "https://us.i.posthog.com").rstrip("/")
    props = {k: v for k, v in (properties or {}).items() if k in _ALLOWED_PROPS and v is not None}
    props["app"] = APP_NAME
    body = {"api_key": key, "event": event, "distinct_id": str(user_id), "properties": props}
    if dedupe_key:
        # Same Stripe object => same event uuid, so PostHog drops webhook retries.
        body["uuid"] = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{event}:{dedupe_key}"))
    if created:
        # Stripe's own time: retries on a later day keep the same timestamp for dedupe
        body["timestamp"] = datetime.fromtimestamp(int(created), timezone.utc).isoformat()
    try:
        req = urllib.request.Request(
            f"{host}/capture/", data=json.dumps(body).encode(), method="POST",
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=2) as resp:
            return resp.status < 300
    except Exception as e:  # analytics must never break billing
        print(f"PostHog capture failed: {type(e).__name__}")
        return False
