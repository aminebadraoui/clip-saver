"""Offline guard for the alembic revision chain (MNF-363). No DB, no network."""
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory

BACKEND = Path(__file__).resolve().parent.parent
# The revision the live Neon DB is stamped at (docs/ALEMBIC.md).
LIVE_STAMP = "3fc995162fba"


def _script() -> ScriptDirectory:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    return ScriptDirectory.from_config(cfg)


def test_single_head():
    assert len(_script().get_heads()) == 1, _script().get_heads()


def test_no_missing_parent_and_single_root():
    script = _script()
    revs = {r.revision: r for r in script.walk_revisions()}
    roots = []
    for rev in revs.values():
        parents = rev.down_revision
        if parents is None:
            roots.append(rev.revision)
            continue
        for parent in (parents,) if isinstance(parents, str) else parents:
            assert parent in revs, f"{rev.revision} has missing parent {parent}"
    assert len(roots) == 1, roots


def test_live_stamp_is_in_chain_and_is_head():
    script = _script()
    assert script.get_revision(LIVE_STAMP) is not None
    assert script.get_heads() == [LIVE_STAMP]
