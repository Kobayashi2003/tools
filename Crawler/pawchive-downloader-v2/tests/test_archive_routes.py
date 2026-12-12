from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image

from app.engine.context import Context
from app.server import create_app


def test_archive_job_preview_apply_unlink_and_rematch(ctx: Context, tmp_path: Path) -> None:
    account, post = "fanbox_43920763", "10523079"
    root = tmp_path / "archive"
    main = root / account / f"[2025.09.05][{post}] Published"
    old = main.with_name(f"{main.name} [old 2025.09.05]")
    main.mkdir(parents=True)
    old.mkdir()
    Image.new("RGB", (16, 16), "red").save(main / "0.png")
    ctx.db.run(
        """INSERT INTO creators(id,service,user_id,name,added_at)
           VALUES(?,'fanbox','43920763','Example','2026-12-01T00:00:00')""",
        (account,),
    )
    ctx.db.run(
        """INSERT INTO posts(creator_id,post_id,title,local_dir,local_done,first_seen)
           VALUES(?,?,'Published',?,1,'2026-12-01T00:00:00')""",
        (account, post, str(main)),
    )
    app = create_app(ctx.data_dir, start_engine=False)

    with TestClient(app) as client:
        assert client.post("/api/archive/roots", json={"path": str(root)}).status_code == 200
        record_url = f"/api/creators/{account}/posts/{post}"
        thumb_url = f"/api/thumbs/{account}/{post}"
        assert client.get(thumb_url).status_code == 200

        def preview(rematch: bool = False) -> tuple[str, dict]:
            key = {"creator_id": account, "post_id": post}
            queued = client.post("/api/archive/scans", json={"posts": [key], "rematch": rematch})
            assert queued.status_code == 200
            url = f"/api/archive/scans/{queued.json()['job']}"
            assert client.get(url).json()["preview"] is None
            app.state.runner._run_one()
            result = client.get(url).json()
            assert result["status"] == "done"
            return url, result["preview"]["items"][0]

        url, item = preview()
        candidate = item["candidates"][0]
        pick = {
            "creator_id": account,
            "post_id": post,
            "root_id": candidate["root_id"],
            "relative_path": candidate["relative_path"],
        }
        assert item["status"] == "new" and candidate["path"] == str(main)
        assert client.get(record_url).json()["archive_revision"] == 0
        assert not client.get(record_url).json()["archive_linked"]
        assert client.post(f"{url}/apply", json={"items": [pick]}).json()["saved"] == 1

        matched = client.get(record_url).json()
        assert matched["archive"]["status"] == "matched"
        assert matched["archive_linked"]
        assert client.get(f"/api/creators/{account}/posts").json()[0]["archive_linked"]
        assert matched["archive"]["versions"][0]["path"] == str(old)
        assert client.get(thumb_url).status_code == 200
        unlink = {"creator_id": account, "post_id": post, "revision": matched["archive_revision"]}
        assert client.post("/api/archive/unlink", json={"items": [unlink]}).json()["saved"] == 1
        unlinked = client.get(record_url).json()
        assert unlinked["archive"]["status"] == "unlinked" and unlinked["dir"] != str(main)
        assert not unlinked["archive_linked"]
        assert unlinked["archive_revision"] == 2
        assert client.get(thumb_url).status_code == 404

        url, item = preview()
        assert item["status"] == "unlinked"
        assert client.post(f"{url}/apply", json={"items": [pick]}).json()["saved"] == 0
        url, item = preview(rematch=True)
        assert client.post(f"{url}/apply", json={"items": [pick]}).json()["saved"] == 1
        assert client.get(record_url).json()["archive"]["status"] == "matched"
        assert client.get(thumb_url).status_code == 200

        check = {"items": [{"creator_id": account, "post_id": post}]}

        def archive_status() -> tuple[str, int]:
            response = client.post("/api/archive/check", json=check)
            assert response.status_code == 200
            [record] = response.json()
            return record["status"], record["revision"]

        assert archive_status() == ("matched", 3)
        moved = main.with_name("Moved")
        main.rename(moved)
        assert archive_status() == ("missing", 3)
        offline_root = root.with_name("Disconnected")
        root.rename(offline_root)
        assert archive_status() == ("offline", 3)
        offline_root.rename(root)
        moved.rename(main)
        assert archive_status() == ("matched", 3)

    after = ctx.db.one("SELECT local_dir,local_done FROM posts WHERE creator_id=?", (account,))
    assert after is not None and list(after) == [str(main), 1]
    assert old.is_dir() and (main / "0.png").is_file()
