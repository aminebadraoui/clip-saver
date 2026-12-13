"""Sign-up works end to end (it stores a refresh token with naive UTC datetimes)."""


def test_register_returns_tokens(client):
    r = client.post("/auth/register", json={"email": "new-user@example.com", "password": "Pw!a-long-one-123"})
    assert r.status_code == 200, r.text
    assert r.json()["access_token"]
    assert r.json()["refresh_token"]
