"""Test setup: SQLite database, fake credentials, no network calls to paid services."""
import base64
import os
import sys
import tempfile
import time
import uuid
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

_DB_DIR = tempfile.mkdtemp(prefix="clipsaver-tests-")

# Fake values built at runtime so secret scanners do not match them.
REPLICATE_FIXTURE_BYTES = b"r" * 24
_REPLICATE_FIXTURE = "whsec_" + base64.b64encode(REPLICATE_FIXTURE_BYTES).decode()

# Set before the app is imported. load_dotenv() never overrides these.
os.environ.update({
    "DATABASE_URL": f"sqlite:///{_DB_DIR}/test.db",
    "SECRET_KEY": "x" * 40,
    "STRIPE_SECRET_KEY": "sk_test_dummy",
    "STRIPE_WEBHOOK_SECRET": "whsec_test_dummy",
    "REPLICATE_WEBHOOK_SIGNING_SECRET": _REPLICATE_FIXTURE,
    "REPLICATE_API_TOKEN": "dummy",
    "YOUTUBE_API_KEY": "dummy",
    "SCRAPECREATORS_API_KEY": "dummy",
})

from fastapi.testclient import TestClient  # noqa: E402
from sqlmodel import Session, SQLModel  # noqa: E402

import main  # noqa: E402
import rate_limit  # noqa: E402
from auth import create_access_token  # noqa: E402
from database import engine  # noqa: E402
from models import Clip, Moodboard, Space, Spark, User  # noqa: E402

engine.echo = False


@pytest.fixture(autouse=True)
def clean_state():
    SQLModel.metadata.drop_all(engine)
    SQLModel.metadata.create_all(engine)
    rate_limit.reset()
    main.viral_cache.clear()
    main.trending_cache.update(timestamp=0, keywords=[])
    main.download_progress.clear()
    main.download_task_owners.clear()
    main.download_file_owners.clear()
    yield


@pytest.fixture
def client():
    return TestClient(main.app)


@pytest.fixture
def db():
    with Session(engine) as session:
        yield session


def now_ms() -> int:
    return int(time.time() * 1000)


class Account:
    def __init__(self, db, subscription="active"):
        email = f"{uuid.uuid4().hex}@example.com"
        user = User(email=email, password_hash="x", created_at=now_ms(), subscription_status=subscription)
        db.add(user)
        db.commit()
        db.refresh(user)
        space = Space(name="My Space", createdAt=now_ms(), user_id=user.id)
        db.add(space)
        db.commit()
        db.refresh(space)
        self.db = db
        self.user = user
        self.id = user.id
        self.space = space
        self.headers = {"Authorization": f"Bearer {create_access_token({'sub': email})}"}

    def _add(self, obj):
        self.db.add(obj)
        self.db.commit()
        self.db.refresh(obj)
        return obj

    def clip(self, **extra):
        values = dict(videoId="dQw4w9WgXcQ", title="Secret title", thumbnail="https://example.com/t.jpg",
                      createdAt=now_ms(), user_id=self.id, space_id=self.space.id)
        values.update(extra)
        return self._add(Clip(**values))

    def spark(self):
        return self._add(Spark(content="Secret spark", createdAt=now_ms(), updatedAt=now_ms(),
                               user_id=self.id, space_id=self.space.id))

    def moodboard(self):
        return self._add(Moodboard(name="Board", createdAt=now_ms(), updatedAt=now_ms(),
                                   user_id=self.id, space_id=self.space.id))


@pytest.fixture
def alice(db):
    return Account(db)


@pytest.fixture
def mallory(db):
    return Account(db)


@pytest.fixture
def freeloader(db):
    return Account(db, subscription="inactive")
