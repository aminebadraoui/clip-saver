import time

import pytest
import replicate
from fastapi.routing import APIRoute

import main
import rate_limit
from auth import get_current_user, get_current_user_from_token
from routers import transcribe

PUBLIC_ROUTES = {
    "/auth/register",
    "/auth/login",
    "/auth/refresh",
    "/api/credits/pricing",
    "/billing/webhook",            # Stripe signature
    "/api/webhooks/replicate",     # Replicate signature
}

PROTECTED = [
    ("get", "/api/info?videoId=dQw4w9WgXcQ", {}),
    ("post", "/api/download", {"json": {"videoId": "dQw4w9WgXcQ"}}),
    ("get", "/api/download/progress/abc", {}),
    ("get", "/api/youtube/viral", {}),
    ("get", "/api/youtube/trending-keywords", {}),
    ("post", "/api/capture-thumbnail", {"json": {"videoId": "dQw4w9WgXcQ", "timestamp": 1}}),
    ("request:DELETE", "/api/cleanup", {"json": {"filename": "a.mp4"}}),
    ("post", "/api/transcribe/", {"files": {"audio": ("a.webm", b"x", "audio/webm")}}),
]


def call(client, method, url, kwargs, headers=None):
    if method.startswith("request:"):
        return client.request(method.split(":")[1], url, headers=headers, **kwargs)
    return getattr(client, method)(url, headers=headers, **kwargs)


def uses_auth(dependant):
    if dependant.call in (get_current_user, get_current_user_from_token):
        return True
    return any(uses_auth(child) for child in dependant.dependencies)


def iter_routes(routes):
    for route in routes:
        if isinstance(route, APIRoute):
            yield route
        elif hasattr(route, "original_router"):
            yield from iter_routes(route.original_router.routes)


def test_every_route_requires_auth_unless_allow_listed():
    routes = list(iter_routes(main.app.routes))
    assert len(routes) > 50, "route sweep found too few routes to be meaningful"
    assert any(r.path.startswith("/api/transcribe") for r in routes)
    unprotected = sorted({r.path for r in routes if not uses_auth(r.dependant)} - PUBLIC_ROUTES)
    assert unprotected == []


@pytest.mark.parametrize("method,url,kwargs", PROTECTED)
def test_anonymous_is_rejected(client, method, url, kwargs):
    assert call(client, method, url, kwargs).status_code == 401


@pytest.mark.parametrize("method,url,kwargs", PROTECTED)
def test_non_subscriber_is_rejected(client, freeloader, method, url, kwargs):
    assert call(client, method, url, kwargs, freeloader.headers).status_code == 403


@pytest.mark.parametrize("method,url,kwargs,name", [
    (*PROTECTED[0], "info"), (*PROTECTED[1], "download"), (*PROTECTED[2], "progress"),
    (*PROTECTED[3], "viral"), (*PROTECTED[4], "trending"), (*PROTECTED[5], "capture"),
    (*PROTECTED[6], "cleanup"), (*PROTECTED[7], "transcribe"),
])
def test_rate_limit_applies(client, alice, monkeypatch, method, url, kwargs, name):
    monkeypatch.setenv(f"RATE_LIMIT_{name.upper()}", "0,0,0")
    response = call(client, method, url, kwargs, alice.headers)
    assert response.status_code == 429
    assert int(response.headers["retry-after"]) > 0


def test_per_user_and_global_limits(monkeypatch):
    from fastapi import HTTPException

    monkeypatch.setenv("RATE_LIMIT_INFO", "2,10,3")
    rate_limit.consume("info", "a")
    rate_limit.consume("info", "a")
    with pytest.raises(HTTPException):
        rate_limit.consume("info", "a")      # per user per minute
    rate_limit.consume("info", "b")          # rejected hits are not counted globally
    with pytest.raises(HTTPException):
        rate_limit.consume("info", "c")      # global per day


@pytest.mark.parametrize("video_id", ["../../etc/pw", "abc", "dQw4w9WgXcQ&x=1", "-" * 12])
def test_video_id_is_validated(client, alice, video_id):
    h = alice.headers
    assert client.get("/api/info", params={"videoId": video_id}, headers=h).status_code == 400
    assert client.post("/api/download", json={"videoId": video_id}, headers=h).status_code == 400
    body = {"videoId": video_id, "timestamp": 1}
    assert client.post("/api/capture-thumbnail", json=body, headers=h).status_code == 400


@pytest.mark.parametrize("timestamp", [-1, 10**9])
def test_capture_timestamp_is_bounded(client, alice, timestamp):
    body = {"videoId": "dQw4w9WgXcQ", "timestamp": timestamp}
    assert client.post("/api/capture-thumbnail", json=body, headers=alice.headers).status_code == 422


def test_download_progress_and_cleanup_are_owner_only(client, alice, mallory, tmp_path, monkeypatch):
    monkeypatch.setattr(main, "TEMP_DIR", tmp_path)

    def fake_download(video_id, task_id, user_id):
        name = f"Title-{video_id}.mp4"
        (tmp_path / name).write_bytes(b"x")
        main.download_file_owners[name] = user_id
        main.download_progress[task_id] = {"status": "completed", "filename": name}
        main.download_slots.release()

    monkeypatch.setattr(main, "run_download", fake_download)
    task = client.post("/api/download", json={"videoId": "dQw4w9WgXcQ"}, headers=alice.headers).json()["taskId"]
    name = "Title-dQw4w9WgXcQ.mp4"

    assert client.get(f"/api/download/progress/{task}", headers=mallory.headers).status_code == 404
    assert "completed" in client.get(f"/api/download/progress/{task}", headers=alice.headers).text

    body = {"filename": name}
    assert client.request("DELETE", "/api/cleanup", json=body, headers=mallory.headers).status_code == 404
    assert (tmp_path / name).exists()
    assert client.request("DELETE", "/api/cleanup", json=body, headers=alice.headers).status_code == 200
    assert not (tmp_path / name).exists()


def test_viral_cache_hits_do_not_spend_quota(client, alice, monkeypatch):
    searches = []

    class FakeYouTube:
        def search(self):
            searches.append(1)
            return self

        def list(self, **kwargs):
            return self

        def execute(self):
            return {"items": []}

    monkeypatch.setattr(main, "build", lambda *a, **k: FakeYouTube())
    monkeypatch.setenv("RATE_LIMIT_VIRAL_QUOTA", "1,1,1")
    main.viral_cache[("today", "")] = (time.time(), [])
    assert client.get("/api/youtube/viral", headers=alice.headers).status_code == 200
    assert searches == []
    assert client.get("/api/youtube/viral?timeFilter=week", headers=alice.headers).status_code == 200
    assert client.get("/api/youtube/viral?timeFilter=month", headers=alice.headers).status_code == 429
    assert len(searches) == 1


def test_viral_rejects_bad_filter(client, alice):
    assert client.get("/api/youtube/viral?timeFilter=decade", headers=alice.headers).status_code == 400


def test_transcribe_limits_input_and_runs_for_subscriber(client, alice, monkeypatch):
    calls = []
    monkeypatch.setattr(replicate, "run", lambda *a, **k: calls.append(1) or {"text": "hello"})
    monkeypatch.setattr(transcribe, "MAX_TRANSCRIBE_BYTES", 10)

    def post(name, data):
        return client.post("/api/transcribe/", files={"audio": (name, data, "audio/webm")}, headers=alice.headers)

    assert post("a.exe", b"x").status_code == 415
    assert post("a.webm", b"x" * 11).status_code == 413
    assert calls == []
    response = post("a.webm", b"x" * 10)
    assert response.status_code == 200 and response.json() == {"text": "hello"}
    assert len(calls) == 1


def test_capture_without_ffmpeg_is_503_with_clear_detail(client, alice, tmp_path, monkeypatch):
    monkeypatch.setattr(main, "TEMP_DIR", tmp_path)
    monkeypatch.setattr(main.shutil, "which", lambda name: None)
    body = {"videoId": "dQw4w9WgXcQ", "timestamp": 1}
    r = client.post("/api/capture-thumbnail", json=body, headers=alice.headers)
    assert r.status_code == 503
    assert "ffmpeg" in r.json()["detail"]


def test_capture_upstream_failure_is_502_not_500(client, alice, tmp_path, monkeypatch):
    monkeypatch.setattr(main, "TEMP_DIR", tmp_path)
    monkeypatch.setattr(main.shutil, "which", lambda name: "/usr/bin/ffmpeg")

    async def no_yt_dlp(*args, **kwargs):
        raise FileNotFoundError("yt-dlp")

    monkeypatch.setattr(main.asyncio, "create_subprocess_exec", no_yt_dlp)

    class Boom:
        def __init__(self, opts): pass
        def download(self, urls): raise RuntimeError("Sign in to confirm you're not a bot")

    monkeypatch.setattr(main.yt_dlp, "YoutubeDL", Boom)
    body = {"videoId": "dQw4w9WgXcQ", "timestamp": 1}
    r = client.post("/api/capture-thumbnail", json=body, headers=alice.headers)
    assert r.status_code == 502
