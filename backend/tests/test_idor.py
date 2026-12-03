import pytest
from sqlmodel import select

from models import (
    Clip, Image, MoodboardClipLink, MoodboardSparkLink, ScriptTemplate, ScriptTemplateClipLink,
    ThumbnailTemplate, TitleTemplate, TitleTemplateClipLink,
)
from routers import lab

from conftest import now_ms

# The seven places lab.py loads a clip by id.
LAB_CLIP_ROUTES = [
    ("post", "/api/lab/transcript/fetch", {}),
    ("post", "/api/lab/extract/script", {}),
    ("post", "/api/lab/extract/title", {}),
    ("post", "/api/lab/extract/thumbnail", {}),
    ("post", "/api/lab/extract/summary", {}),
    ("patch", "/api/lab/extract/summary", {"summary": "owned"}),
    ("patch", "/api/lab/notes", {"notes": "owned"}),
]


@pytest.fixture
def ai_calls(monkeypatch):
    calls = []
    for name in ("extract_script_structure", "extract_title_structure", "extract_thumbnail_description",
                 "summarize_video", "fetch_transcript_scrapecreators"):
        monkeypatch.setattr(lab, name, lambda *a, _n=name: calls.append(_n) or f"result of {_n}")
    import ai_agent
    monkeypatch.setattr(ai_agent, "fetch_transcript_scrapecreators", lambda *a: calls.append("fetch") or "t")
    return calls


@pytest.mark.parametrize("method,url,extra", LAB_CLIP_ROUTES)
def test_lab_cannot_touch_another_users_clip(client, db, alice, mallory, ai_calls, method, url, extra):
    clip = alice.clip(transcript="private transcript", notes="private", user_notes="private")
    response = getattr(client, method)(url, json={"clipId": str(clip.id), **extra}, headers=mallory.headers)

    assert response.status_code == 404
    assert "private" not in response.text
    assert ai_calls == []
    db.expire_all()
    stored = db.get(Clip, clip.id)
    assert (stored.notes, stored.user_notes) == ("private", "private")


@pytest.mark.parametrize("method,url,extra", LAB_CLIP_ROUTES)
def test_lab_still_works_for_owner(client, alice, ai_calls, method, url, extra):
    clip = alice.clip(transcript="private transcript")
    response = getattr(client, method)(url, json={"clipId": str(clip.id), **extra}, headers=alice.headers)
    assert response.status_code == 200, response.text


def test_lab_invalid_clip_id_is_404(client, alice):
    response = client.patch("/api/lab/notes", json={"clipId": "nope", "notes": "x"}, headers=alice.headers)
    assert response.status_code == 404


@pytest.mark.parametrize("kind,model", [("title", TitleTemplate), ("thumbnail", ThumbnailTemplate),
                                        ("script", ScriptTemplate)])
def test_cannot_save_template_against_another_users_clip(client, db, alice, mallory, kind, model):
    clip = alice.clip()
    body = {"content": "x", "sourceClipId": str(clip.id)}
    assert client.post(f"/api/lab/save/{kind}", json=body, headers=mallory.headers).status_code == 404
    assert db.exec(select(model)).all() == []
    assert client.post(f"/api/lab/save/{kind}", json=body, headers=alice.headers).status_code == 200


def test_foreign_template_links_are_neither_shown_nor_overwritten(client, db, alice, mallory, ai_calls):
    """Links planted before the fix must not leak or be modified."""
    clip = alice.clip()
    planted = TitleTemplate(text="mallory text", created_at=now_ms(), user_id=mallory.id)
    db.add(planted)
    db.commit()
    db.refresh(planted)
    db.add(TitleTemplateClipLink(template_id=planted.id, clip_id=clip.id))
    db.commit()

    library = client.get("/api/lab/libraries/titles", headers=mallory.headers).json()
    assert library[0]["sources"] == []
    clips = client.get("/api/clips", headers={**alice.headers, "X-Space-Id": "all"}).json()
    assert clips[0]["title_templates"] == []

    assert client.post("/api/lab/extract/title", json={"clipId": str(clip.id)}, headers=alice.headers).status_code == 200
    db.expire_all()
    assert db.get(TitleTemplate, planted.id).text == "mallory text"
    mine = db.exec(select(TitleTemplate).where(TitleTemplate.user_id == alice.id)).all()
    assert len(mine) == 1


@pytest.mark.parametrize("kind,link", [("clips", MoodboardClipLink), ("sparks", MoodboardSparkLink)])
def test_moodboard_cannot_link_another_users_item(client, db, alice, mallory, kind, link):
    item = alice.clip() if kind == "clips" else alice.spark()
    board = mallory.moodboard()
    url = f"/api/moodboards/{board.id}/{kind}"

    assert client.post(url, json={"item_id": str(item.id)}, headers=mallory.headers).status_code == 404
    assert db.exec(select(link)).all() == []

    own = mallory.clip() if kind == "clips" else mallory.spark()
    assert client.post(url, json={"item_id": str(own.id)}, headers=mallory.headers).status_code == 200
    assert [row["id"] for row in client.get(url, headers=mallory.headers).json()] == [str(own.id)]


@pytest.mark.parametrize("kind", ["clips", "sparks"])
def test_moodboard_listing_hides_previously_planted_links(client, db, alice, mallory, kind):
    item = alice.clip() if kind == "clips" else alice.spark()
    board = mallory.moodboard()
    if kind == "clips":
        db.add(MoodboardClipLink(moodboard_id=board.id, clip_id=item.id))
    else:
        db.add(MoodboardSparkLink(moodboard_id=board.id, spark_id=item.id))
    db.commit()
    response = client.get(f"/api/moodboards/{board.id}/{kind}", headers=mallory.headers)
    assert response.status_code == 200 and response.json() == []


def test_deleting_a_moodboard_keeps_other_users_images(client, db, alice, mallory):
    board = mallory.moodboard()
    planted = Image(title="alice image", image_url="https://example.com/i.jpg", createdAt=now_ms(),
                    user_id=alice.id, space_id=alice.space.id, moodboard_id=board.id)
    db.add(planted)
    db.commit()
    db.refresh(planted)
    image_id = planted.id

    assert client.delete(f"/api/moodboards/{board.id}", headers=mallory.headers).status_code == 200
    db.expire_all()
    assert db.get(Image, image_id).moodboard_id is None


def test_image_cannot_be_added_to_another_users_moodboard(client, db, alice, mallory):
    board = alice.moodboard()
    body = {"title": "x", "image_url": "https://example.com/i.jpg", "moodboard_id": str(board.id)}
    assert client.post("/api/images", json=body, headers=mallory.headers).status_code == 404
    assert db.exec(select(Image)).all() == []
    assert client.post("/api/images", json=body, headers=alice.headers).status_code == 200
