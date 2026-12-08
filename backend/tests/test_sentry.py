"""Sentry is off without a DSN; the test route refuses in production."""
from fastapi.testclient import TestClient

import observability

PATH = "/api/health/sentry-test"


def test_init_noop_without_dsn(monkeypatch):
    monkeypatch.delenv("SENTRY_DSN", raising=False)
    assert observability.init_sentry() is False


def test_init_survives_bad_dsn(monkeypatch):
    monkeypatch.setenv("SENTRY_DSN", "not-a-dsn")
    assert observability.init_sentry() in (True, False)  # never raises


def test_route_refused_in_production(client, alice, monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    assert client.post(PATH, headers=alice.headers).status_code == 404


def test_route_needs_auth(client, monkeypatch):
    monkeypatch.setenv("APP_ENV", "dev")
    assert client.post(PATH).status_code == 401


def test_route_raises_outside_production(alice, monkeypatch):
    import main
    monkeypatch.setenv("APP_ENV", "dev")
    c = TestClient(main.app, raise_server_exceptions=False)
    assert c.post(PATH, headers=alice.headers).status_code == 500
