"""The web app named by CLIENT_URL may call the API; other origins may not."""
import os
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]

PROBE = """
from fastapi.testclient import TestClient
import main
client = TestClient(main.app)
for origin in ("https://web.example.test", "https://evil.example.test"):
    r = client.options("/auth/register", headers={"Origin": origin, "Access-Control-Request-Method": "POST"})
    print(r.status_code)
"""


def test_client_url_origin_is_allowed():
    # separate process: the allowlist is read when main is imported
    env = {**os.environ, "CLIENT_URL": "https://web.example.test/"}
    out = subprocess.run([sys.executable, "-c", PROBE], cwd=BACKEND, env=env,
                         capture_output=True, text=True, check=True).stdout.split()
    assert out[-2:] == ["200", "400"]
