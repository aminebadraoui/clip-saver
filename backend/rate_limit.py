"""Per-user and global rate/cost limits for endpoints that spend money or CPU.

Sliding windows kept in process memory: the API runs as a single uvicorn process
(start.sh). Counters reset on restart; move to a shared store before adding workers.

Override any rule with RATE_LIMIT_<NAME>="per_user_minute,per_user_day,global_day".
"""
import os
import threading
import time
from collections import deque

from fastapi import Depends, HTTPException

from auth import get_active_subscriber
from models import User

MINUTE = 60
DAY = 24 * 60 * 60

# name: (per user per minute, per user per day, all users per day)
DEFAULT_LIMITS = {
    "info": (30, 300, 1000),         # ~2 YouTube quota units + yt-dlp per call
    "download": (3, 20, 100),        # yt-dlp full video download
    "progress": (60, 2000, 20000),
    "capture": (20, 200, 1000),      # yt-dlp + ffmpeg
    "cleanup": (30, 200, 2000),
    "viral": (5, 40, 1000),          # cache misses are capped separately below
    "viral_quota": (2, 5, 18),       # 400+ YouTube quota units per cache miss
    "trending": (20, 200, 5000),
    "transcribe": (5, 50, 500),      # Replicate Whisper
}

_hits: dict = {}
_lock = threading.Lock()


def reset() -> None:
    with _lock:
        _hits.clear()


def limits_for(name: str) -> tuple:
    raw = os.getenv(f"RATE_LIMIT_{name.upper()}")
    if not raw:
        return DEFAULT_LIMITS[name]
    values = tuple(int(part) for part in raw.split(","))
    if len(values) != 3:
        raise ValueError(f"RATE_LIMIT_{name.upper()} must be 'minute,day,global_day'")
    return values


def consume(name: str, user_id) -> None:
    """Record one hit, or raise 429 without recording if any window is full."""
    per_minute, per_day, global_day = limits_for(name)
    rules = [
        ((name, "user-minute", str(user_id)), per_minute, MINUTE),
        ((name, "user-day", str(user_id)), per_day, DAY),
        ((name, "global-day"), global_day, DAY),
    ]
    now = time.monotonic()
    with _lock:
        for key, maximum, window in rules:
            bucket = _hits.setdefault(key, deque())
            while bucket and bucket[0] <= now - window:
                bucket.popleft()
            if len(bucket) >= maximum:
                retry_after = int(bucket[0] + window - now) + 1 if bucket else window
                raise HTTPException(
                    status_code=429,
                    detail="Rate limit exceeded. Please try again later.",
                    headers={"Retry-After": str(retry_after)},
                )
        for key, _, _ in rules:
            _hits[key].append(now)


def limited(name: str):
    """Dependency: require an active subscriber and charge one hit against `name`."""

    def dependency(current_user: User = Depends(get_active_subscriber)) -> User:
        consume(name, current_user.id)
        return current_user

    return dependency
