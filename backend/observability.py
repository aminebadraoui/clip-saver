"""Sentry error reporting. Off (no-op) unless SENTRY_DSN is set."""
import os

from fastapi import APIRouter, Depends, HTTPException

from auth import get_current_user
from models import User


def app_env() -> str:
    return (os.getenv("APP_ENV") or os.getenv("ENV") or "development").strip().lower()


def init_sentry() -> bool:
    """Initialise Sentry from env. Returns True when enabled. Never raises."""
    dsn = (os.getenv("SENTRY_DSN") or "").strip()
    if not dsn:
        return False
    try:
        import sentry_sdk
        from sentry_sdk.integrations.fastapi import FastApiIntegration
        from sentry_sdk.integrations.starlette import StarletteIntegration

        sentry_sdk.init(
            dsn=dsn,
            environment=app_env(),
            release=os.getenv("SENTRY_RELEASE") or os.getenv("SOURCE_COMMIT") or None,
            send_default_pii=False,
            traces_sample_rate=float(os.getenv("SENTRY_TRACES_SAMPLE_RATE", "0")),
            integrations=[StarletteIntegration(), FastApiIntegration()],
        )
        return True
    except Exception as exc:  # reporting must never stop the API starting
        print(f"WARNING: Sentry init failed: {type(exc).__name__}")
        return False


router = APIRouter()


@router.post("/api/health/sentry-test", include_in_schema=False)
def sentry_test(current_user: User = Depends(get_current_user)):
    """Raise a deliberate error to prove Sentry receives it.

    Needs a signed-in user, and is refused (404) in production.
    """
    if app_env() in ("production", "prod"):
        raise HTTPException(status_code=404, detail="Not found")
    raise RuntimeError("Sentry test error (MNF-729)")
