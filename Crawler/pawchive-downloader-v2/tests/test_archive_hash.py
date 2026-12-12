import hashlib
from pathlib import Path
from threading import Event

import pytest
from fastapi.testclient import TestClient

from app.engine.context import Context
from app.engine.sync import Stopped
from app.library import archive, archive_hash
from app.server import create_app

CID = "fanbox_5123"
NOW = "2026-12-11T00:00:00"


def _fixtures(ctx: Context, root: Path) -> list[archive.PostKey]:
    ctx.db.run(
        """INSERT INTO creators(id,service,user_id,name,added_at)
           VALUES(?,'fanbox','5123','Example',?)""",
        (CID, NOW),
    )
    keys = []
    for pid in ("11", "12", "13"):
        ctx.db.run(
            """INSERT INTO posts(creator_id,post_id,title,local_done,first_seen)
               VALUES(?,?,'Example',1,?)""",
            (CID, pid, NOW),
        )
        folder = root / CID / f"[2026.12.11][{pid}] Example"
        nested = folder / "renamed"
        nested.mkdir(parents=True)
        data = b"local post bytes" if pid == "11" else b"different bytes"
        (nested / "local-name.bin").write_bytes(data)
        keys.append({"creator_id": CID, "post_id": pid})
    digest = hashlib.sha256(b"local post bytes").hexdigest()
    for pid in ("11", "12"):
        ctx.db.run(
            """INSERT INTO files(creator_id,post_id,key,role,ordinal,name,p_path,sha256,present_p)
               VALUES(?,?,'remote','file',0,'network-name.bin',?,?,1)""",
            (CID, pid, f"/{digest[:2]}/{digest[2:4]}/{digest}.bin", digest),
        )
    ctx.db.run(
        """INSERT INTO files(creator_id,post_id,key,role,ordinal,name,f_url,present_f)
           VALUES(?,'11','official','file',1,'another.bin','https://example.test/another.bin',1)""",
        (CID,),
    )
    archive.add_root(ctx, str(root))
    scan = archive.scan(ctx, 99)
    picks: list[archive.Pick] = [
        {
            "creator_id": item["creator_id"],
            "post_id": item["post_id"],
            "root_id": item["candidates"][0]["root_id"],
            "relative_path": item["candidates"][0]["relative_path"],
        }
        for item in scan["items"]
    ]
    assert archive.apply(ctx, 99, picks)["saved"] == 3
    return keys


def test_hash_job_uses_bytes_and_keeps_download_state(ctx: Context, tmp_path: Path) -> None:
    root = tmp_path / "archive"
    keys = _fixtures(ctx, root)
    app = create_app(ctx.data_dir, start_engine=False)
    with TestClient(app) as client:
        post = client.get(f"/api/creators/{CID}/posts/11").json()
        assert [f["network_hash"] for f in post["files"]] == [True, False]
        queued = client.post("/api/archive/hash-checks", json={"items": keys})
        assert queued.status_code == 200
        url = f"/api/archive/hash-checks/{queued.json()['job']}"
        assert client.get(url).json()["result"] is None
        app.state.runner._run_one()
        checked = client.get(url).json()
        assert checked["status"] == "done"
        assert checked["result"]["counts"] == {"matched": 1, "different": 1, "no_hashes": 1}
        one, two, three = checked["result"]["items"]
        assert one["expected"][0]["local"] == "renamed/local-name.bin"
        assert one["unhashed_attachments"] == 1
        assert two["expected"][0]["local"] is None
        assert three["files_read"] == 0
    row = ctx.db.one(
        "SELECT local_done,local_dir FROM posts WHERE creator_id=? AND post_id='11'", (CID,)
    )
    assert row and tuple(row) == (1, None)
    assert [
        (r["revision"], r["unlinked"]) for r in ctx.db.all("SELECT * FROM archive_matches")
    ] == [(1, 0), (1, 0), (1, 0)]
    assert (
        root / CID / "[2026.12.11][11] Example/renamed/local-name.bin"
    ).read_bytes() == b"local post bytes"


def test_cancelled_hash_job_has_no_saved_result(ctx: Context, tmp_path: Path) -> None:
    keys = _fixtures(ctx, tmp_path / "archive")
    cancelled = Event()
    cancelled.set()
    with pytest.raises(Stopped):
        archive_hash.verify_job(ctx, 57, keys, cancelled, lambda _: None)
    assert archive_hash.get_result(ctx, 57) is None
