from pathlib import Path
from threading import Event

import pytest

from app.engine.context import Context
from app.engine.sync import Stopped
from app.library import archive

FANBOX = "fanbox_43920763"
PATREON = "patreon_82224513"


def _post(ctx: Context, creator_id: str, post_id: str, local: Path | None = None) -> None:
    ctx.db.run(
        """INSERT INTO posts(creator_id,post_id,title,local_dir,local_done,first_seen)
           VALUES(?,?,'Title',?,1,'2026-01-01T01:01:01')""",
        (creator_id, post_id, str(local) if local else None),
    )


def _folder(
    root: Path, account: str, post_id: str, title: str = "Title", *, artist: str = "Billy"
) -> Path:
    folder = root / artist / account / f"[2026.12.05][{post_id}] {title}"
    folder.mkdir(parents=True)
    return folder


def _pick(item: archive.PreviewItem, index: int = 0) -> archive.Pick:
    candidate = item["candidates"][index]
    return {
        "creator_id": item["creator_id"],
        "post_id": item["post_id"],
        "root_id": candidate["root_id"],
        "relative_path": candidate["relative_path"],
    }


def _unlink(record: archive.Record) -> archive.Unlink:
    return {
        "creator_id": record["creator_id"],
        "post_id": record["post_id"],
        "revision": record["revision"],
        "path": record["path"],
    }


def test_scan_matches_exact_platform_and_id_without_writing_files(ctx: Context, tmp_path: Path):
    root = tmp_path / "J"
    _post(ctx, FANBOX, "15")
    _post(ctx, PATREON, "15")
    primary = _folder(root, FANBOX, "15")
    old = _folder(root, FANBOX, "15", "Title [old 2026.11.20] (2)")
    patreon = _folder(root, PATREON, "15")
    only_local = _folder(root, FANBOX, "88")
    (primary / "content.txt").write_text("Text", encoding="utf-8")
    bad = root / "Billy" / FANBOX / "[2026.11.21] No ID"
    bad.mkdir()
    _folder(root / "repeat", FANBOX, "15")
    _folder(root / "tokuten", FANBOX, "15")
    _folder(root, f"{FANBOX}-delisted", "15")
    archive.add_root(ctx, str(root))

    progress: list[str] = []
    preview = archive.scan(ctx, 1, progress=progress.append)
    assert progress[0] == "Scanning J"
    assert archive.get_preview(ctx, 1) == preview
    assert preview["roots"][0]["status"] == "online"
    assert [issue["path"] for issue in preview["issues"]] == [str(bad)]
    fan, local, pat = preview["items"]
    assert (fan["status"], local["status"], pat["status"]) == ("new", "local_only", "new")
    assert [c["path"] for c in fan["candidates"]] == [str(primary), str(old)]
    assert local["candidates"][0]["path"] == str(only_local)
    assert pat["candidates"][0]["path"] == str(patreon)
    assert archive.list_records(ctx) == []

    result = archive.apply(ctx, 1, [_pick(fan), _pick(pat), _pick(local)])
    assert result["saved"] == 2
    assert result["skipped"][0]["post_id"] == "88"
    record = archive.post_archive(ctx.db, FANBOX, "15")
    assert record is not None
    assert record["status"] == "matched" and record["path"] == str(primary)
    assert record["versions"][0]["path"] == str(old)
    assert record["batch_id"] == result["batch_id"]
    row = ctx.db.one("SELECT local_dir,local_done FROM posts WHERE creator_id=?", (FANBOX,))
    assert row is not None and list(row) == [None, 1]
    assert (primary / "content.txt").read_text(encoding="utf-8") == "Text"


def test_unlink_rematch_and_legacy_visibility(ctx: Context, tmp_path: Path):
    root = tmp_path / "J"
    primary = _folder(root, FANBOX, "15")
    other = _folder(root, FANBOX, "16")
    temp = tmp_path / "downloads" / "post"
    _post(ctx, FANBOX, "15", primary)
    _post(ctx, FANBOX, "16", temp)
    archive.add_root(ctx, str(root))

    [legacy] = archive.list_records(ctx)
    assert legacy["legacy_archive"] and legacy["legacy"] and legacy["revision"] == 0
    assert archive.unlink(ctx, [_unlink(legacy)])["saved"] == 1
    tombstone = archive.post_archive(ctx.db, FANBOX, "15")
    assert tombstone is not None
    assert (tombstone["status"], tombstone["revision"]) == ("unlinked", 1)
    assert tombstone["legacy_archive"] and primary.is_dir()

    one, two = archive.scan(ctx, 2)["items"]
    assert one["status"] == "unlinked"
    assert archive.apply(ctx, 2, [_pick(one), _pick(two)])["saved"] == 1
    assert archive.post_archive(ctx.db, FANBOX, "16") is not None
    [match_again] = archive.scan(
        ctx, 3, post_keys=[{"creator_id": FANBOX, "post_id": "15"}], rematch=True
    )["items"]
    assert archive.apply(ctx, 3, [_pick(match_again)])["saved"] == 1
    active = archive.post_archive(ctx.db, FANBOX, "15")
    assert active is not None and active["status"] == "matched" and active["revision"] == 2

    assert (
        archive.unlink(ctx, [*map(_unlink, archive.list_records(ctx)), _unlink(legacy)])["saved"]
        == 2
    )
    assert primary.is_dir() and other.is_dir()
    unlinked = archive.post_archive(ctx.db, FANBOX, "16")
    assert unlinked is not None and unlinked["status"] == "unlinked"
    assert not unlinked["legacy_archive"]
    with pytest.raises(ValueError, match="Choose accounts or posts"):
        archive.scan(ctx, 4, rematch=True)


def test_both_old_only_and_two_current_folders_require_a_choice(ctx: Context, tmp_path: Path):
    root = tmp_path / "J"
    _post(ctx, FANBOX, "15")
    _post(ctx, FANBOX, "16")
    lone_old = _folder(root, FANBOX, "15", "Title [old 2026.11.20]")
    _folder(root, FANBOX, "16", "1")
    _folder(root, FANBOX, "16", "2")
    _folder(root, FANBOX, "16", "3 [old 2026.11.22]")
    archive.add_root(ctx, str(root))
    only_old, multiple = archive.scan(ctx, 1)["items"]
    assert only_old["status"] == multiple["status"] == "conflict"
    assert archive.apply(ctx, 1, [_pick(multiple, 2)])["saved"] == 0
    assert archive.apply(ctx, 1, [_pick(only_old), _pick(multiple, 1)])["saved"] == 2
    record = archive.post_archive(ctx.db, FANBOX, "15")
    assert record is not None and record["path"] == str(lone_old) and record["versions"] == []


def test_unlink_detects_a_changed_legacy_folder(ctx: Context, tmp_path: Path):
    root = tmp_path / "J"
    original = _folder(root, FANBOX, "15")
    current = _folder(root, FANBOX, "15", "Renamed")
    _post(ctx, FANBOX, "15", original)
    archive.add_root(ctx, str(root))
    [legacy] = archive.list_records(ctx)
    ctx.db.run("UPDATE posts SET local_dir=?", (str(current),))
    assert archive.unlink(ctx, [_unlink(legacy)])["saved"] == 0
    [legacy] = archive.list_records(ctx)
    assert legacy["revision"] == 0 and legacy["path"] == str(current)
    assert archive.unlink(ctx, [_unlink(legacy)])["saved"] == 1


def test_stale_preview_and_unlink_are_rejected(ctx: Context, tmp_path: Path):
    root = tmp_path / "J"
    _post(ctx, FANBOX, "15")
    _post(ctx, FANBOX, "16")
    _folder(root, FANBOX, "15")
    moving = _folder(root, FANBOX, "16")
    archive.add_root(ctx, str(root))

    first = archive.scan(ctx, 1)
    [p1, p2] = second = archive.scan(ctx, 2)["items"]
    assert archive.apply(ctx, 1, [_pick(first["items"][0])])["saved"] == 1
    assert archive.apply(ctx, 1, [_pick(first["items"][0])])["saved"] == 0
    moving.rename(moving.with_name(f"{moving.name} moved"))
    result = archive.apply(ctx, 2, [_pick(p1), _pick(p2)])
    assert result["saved"] == 0 and len(result["skipped"]) == len(second)
    assert (
        archive.unlink(ctx, [{"creator_id": FANBOX, "post_id": "15", "revision": 0}])["saved"] == 0
    )


def test_offline_and_repoint_keep_associations(ctx: Context, tmp_path: Path):
    original = tmp_path / "J"
    replacement = tmp_path / "K"
    primary = _folder(original, FANBOX, "15")
    _post(ctx, FANBOX, "15", primary)
    root = archive.add_root(ctx, str(original), "NAS")
    assert archive.list_roots(ctx) == [root]
    with pytest.raises(ValueError, match="already configured"):
        archive.add_root(ctx, str(original))
    [item] = archive.scan(ctx, 1)["items"]
    assert archive.apply(ctx, 1, [_pick(item)])["saved"] == 1

    original.rename(replacement)
    assert archive.scan(ctx, 2)["roots"][0]["status"] == "offline"
    [offline] = archive.list_records(ctx)
    assert offline["status"] == "offline" and offline["revision"] == 1

    archive.update_root(ctx, root["id"], str(replacement), "Moved NAS")
    [available] = archive.list_records(ctx)
    assert available["status"] == "matched"
    assert available["path"] == str(replacement / primary.relative_to(original))
    assert available["legacy_archive"]
    archive.remove_root(ctx, root["id"])
    [removed] = archive.list_records(ctx)
    assert removed["status"] == "offline" and removed["legacy_archive"]
    assert archive.unlink(ctx, [_unlink(removed)])["saved"] == 1


def test_cancelled_scan_cannot_apply(ctx: Context, tmp_path: Path):
    root = tmp_path / "J"
    _folder(root, FANBOX, "15")
    archive.add_root(ctx, str(root))
    cancel = Event()
    cancel.set()
    with pytest.raises(Stopped):
        archive.scan(ctx, 1, cancel=cancel)
    assert archive.get_preview(ctx, 1) is None
    with pytest.raises(ValueError, match="No archive preview"):
        archive.apply(ctx, 1, [])
    assert archive.list_records(ctx) == []
