import pytest
from fastapi.testclient import TestClient

from app.engine.context import Context
from app.library.artists import (
    artist_detail,
    create_artist,
    link_account,
    list_artists,
    unlink_account,
)
from app.server import create_app

FANBOX = "fanbox_43920763"
PATREON = "patreon_82224513"
ANOTHER = "fanbox_123"


def _creator(ctx: Context, creator_id: str) -> None:
    service, user_id = creator_id.split("_", 1)
    ctx.db.run(
        "INSERT INTO creators(id,service,user_id,name,added_at) VALUES(?,?,?,?,?)",
        (creator_id, service, user_id, creator_id, "2026-12-11T00:00:00"),
    )


def _post(ctx: Context, creator_id: str, post_id: str, published: str) -> None:
    ctx.db.run(
        "INSERT INTO posts(creator_id,post_id,title,published,first_seen) VALUES(?,?,?,?,?)",
        (creator_id, post_id, "Cross-posted title", published, published),
    )


def test_timeline_keeps_platform_account_and_post_identity(ctx: Context) -> None:
    _creator(ctx, FANBOX)
    _creator(ctx, PATREON)
    _post(ctx, FANBOX, "11", "2025-09-30T08:00:00")
    _post(ctx, PATREON, "11", "2025-09-30T09:00:00")
    artist = create_artist(ctx, " billy ", [FANBOX, PATREON])
    assert list_artists(ctx) == [artist]
    assert artist["name"] == "billy"
    timeline = artist_detail(ctx, artist["id"])
    assert timeline["total"] == 2
    assert [(p["creator_id"], p["post_id"]) for p in timeline["posts"]] == [
        (PATREON, "11"),
        (FANBOX, "11"),
    ]
    assert artist_detail(ctx, artist["id"], "fanbox")["posts"] == timeline["posts"][1:]
    assert artist_detail(ctx, artist["id"], limit=1, offset=1)["posts"] == timeline["posts"][1:]


def test_association_is_reversible_and_never_moves_an_account_between_artists(ctx: Context) -> None:
    for creator_id in [FANBOX, PATREON, ANOTHER]:
        _creator(ctx, creator_id)
    _post(ctx, PATREON, "1", "2025-09-30T09:00:00")
    artist = create_artist(ctx, "billy", [FANBOX])
    other = create_artist(ctx, "another artist", [ANOTHER])
    assert create_artist(ctx, "billy", [FANBOX]) == artist
    updated = link_account(ctx, artist["id"], PATREON)
    assert link_account(ctx, artist["id"], PATREON) == updated
    with pytest.raises(ValueError, match="already linked to billy"):
        link_account(ctx, other["id"], PATREON)
    assert unlink_account(ctx, other["id"], PATREON) == other
    assert unlink_account(ctx, artist["id"], PATREON) == artist
    assert artist_detail(ctx, artist["id"])["total"] == 0
    assert link_account(ctx, other["id"], PATREON)["accounts"][1]["id"] == PATREON
    assert artist_detail(ctx, other["id"])["total"] == 1


def test_missing_accounts_do_not_leave_incomplete_profiles(ctx: Context) -> None:
    _creator(ctx, FANBOX)
    with pytest.raises(KeyError, match=PATREON):
        create_artist(ctx, "billy", [FANBOX, PATREON])
    assert list_artists(ctx) == []
    artist = create_artist(ctx, "billy", [FANBOX])
    ctx.db.run("DELETE FROM creators WHERE id=?", (FANBOX,))
    assert artist_detail(ctx, artist["id"])["accounts"] == []


def test_artist_page_api_preserves_its_platform_filter_after_unlink(ctx: Context) -> None:
    _creator(ctx, FANBOX)
    _creator(ctx, PATREON)
    _post(ctx, FANBOX, "11", "2025-09-30T08:00:00")
    _post(ctx, PATREON, "11", "2025-09-30T09:00:00")
    with TestClient(create_app(ctx.data_dir, start_engine=False)) as client:
        created = client.post("/api/artists", json={"name": "billy", "creator_ids": [FANBOX]})
        assert created.status_code == 200
        url = f"/api/artists/{created.json()['id']}"
        assert client.put(f"{url}/accounts/{PATREON}").status_code == 200
        filtered = client.get(url, params={"service": "patreon"}).json()
        assert [post["creator_id"] for post in filtered["posts"]] == [PATREON]
        assert client.delete(f"{url}/accounts/{PATREON}").status_code == 200
        assert client.get(url, params={"service": "patreon"}).json()["total"] == 0
        assert client.get(f"/api/creators/{PATREON}/posts/11").status_code == 200
