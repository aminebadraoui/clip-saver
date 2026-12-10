"""Discontinued Replicate models are never sent to Replicate (MNF-799)."""
from unittest.mock import patch

from database import engine
from models import ReplicateModelCache
from sqlmodel import Session, select

from services import replicate_service as rs

RETIRED = "google/imagen-4-fast"


def test_retired_model_not_in_curated_list():
    ids = [m["model_id"] for ms in rs.CURATED_MODELS.values() for m in ms]
    assert RETIRED not in ids
    assert rs.DEFAULT_IMAGE_MODEL_ID in ids


def test_resolve_model_id():
    assert rs.resolve_model_id(RETIRED) == rs.DEFAULT_IMAGE_MODEL_ID
    assert rs.resolve_model_id("stability-ai/sdxl") == "stability-ai/sdxl"
    assert rs.resolve_model_id(None) is None


def test_run_prediction_falls_back_to_default():
    with patch.object(rs.replicate, "run", return_value="http://x/img.png") as run:
        rs.ReplicateService().run_prediction(RETIRED, {"prompt": "hi"})
    assert run.call_args.args[0] == rs.DEFAULT_IMAGE_MODEL_ID


def test_stale_cache_row_is_deactivated_and_hidden():
    svc = rs.ReplicateService()
    with Session(engine) as s:
        s.add(ReplicateModelCache(
            model_id=RETIRED, model_name="old", description="", category="image-generation",
            input_schema="{}", output_schema="{}", cost_per_run=1, is_active=True, last_updated=0))
        s.commit()
        svc.initialize_model_cache(s)
        row = s.exec(select(ReplicateModelCache).where(ReplicateModelCache.model_id == RETIRED)).one()
        assert row.is_active is False
        assert RETIRED not in [m.model_id for m in svc.get_available_models(s, "image-generation")]
