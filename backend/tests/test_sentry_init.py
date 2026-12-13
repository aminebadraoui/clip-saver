"""With a DSN, Sentry really starts (a newer SDK once failed quietly here)."""
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]

PROBE = """
import os
os.environ["SENTRY_DSN"] = "https://public@o0.ingest.sentry.io/1"
import observability
print(observability.init_sentry())
"""


def test_init_succeeds_with_a_dsn():
    # separate process: sentry_sdk.init is global
    out = subprocess.run([sys.executable, "-c", PROBE], cwd=BACKEND,
                         capture_output=True, text=True, check=True).stdout.split()
    assert out[-1] == "True"
