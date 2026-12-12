"""Compare saved archive files with the content hashes recorded by Pawchive."""

import hashlib
import os
import re
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from threading import Event
from typing import TypedDict, cast

from ..domain.match import sha_of
from ..engine.context import Context
from ..store.db import dump, load
from .archive import PostKey, _scope, _stop, post_archive

SHA256 = re.compile(r"^[0-9a-f]{64}$", re.I)


class ExpectedFile(TypedDict):
    name: str
    role: str
    sha256: str
    local: str | None


class CheckedPost(PostKey):
    title: str
    path: str | None
    status: str
    expected: list[ExpectedFile]
    unhashed_attachments: int
    files_read: int
    read_errors: int


class HashCheck(TypedDict):
    items: list[CheckedPost]
    counts: dict[str, int]


def network_hash(path: str | None, digest: str | None) -> str:
    if named := sha_of(path or ""):
        return named
    return digest.lower() if digest and SHA256.fullmatch(digest) else ""


def _manifest(ctx: Context, key: tuple[str, str]) -> tuple[list[ExpectedFile], int]:
    expected: list[ExpectedFile] = []
    unhashed = 0
    for row in ctx.db.all(
        """SELECT name,role,p_path,sha256,present_p FROM files
           WHERE creator_id=? AND post_id=? AND (present_p=1 OR present_f=1)
           ORDER BY role<>'cover',ordinal,id""",
        key,
    ):
        digest = network_hash(row["p_path"], row["sha256"]) if row["present_p"] else ""
        if digest:
            expected.append(
                {"name": row["name"], "role": row["role"], "sha256": digest, "local": None}
            )
        elif row["role"] != "cover":
            unhashed += 1
    return expected, unhashed


def _digest(path: Path, cancel: Event) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        before = os.fstat(stream.fileno())
        while True:
            _stop(cancel)
            data = stream.read(1024 * 1024)
            if not data:
                break
            digest.update(data)
        after = os.fstat(stream.fileno())
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise OSError(f"{path.name} changed while being read")
    return digest.hexdigest()


def _find_hashes(folder: Path, wanted: set[str], cancel: Event) -> tuple[dict[str, str], int, int]:
    """Search the primary folder by bytes, including files in nested folders."""
    found: dict[str, str] = {}
    read = errors = 0
    directories = [folder]
    while directories and len(found) < len(wanted):
        directory = directories.pop()
        _stop(cancel)
        try:
            with os.scandir(directory) as entries:
                for entry in entries:
                    _stop(cancel)
                    if entry.is_symlink() or entry.is_junction():
                        continue
                    if entry.is_dir(follow_symlinks=False):
                        directories.append(Path(entry.path))
                    elif entry.is_file(follow_symlinks=False):
                        path = Path(entry.path)
                        try:
                            digest = _digest(path, cancel)
                            read += 1
                            if digest in wanted:
                                found[digest] = path.relative_to(folder).as_posix()
                                if len(found) == len(wanted):
                                    break
                        except OSError:
                            errors += 1
        except OSError:
            errors += 1
    return found, read, errors


def _check_post(ctx: Context, post: PostKey, cancel: Event) -> CheckedPost:
    key = post["creator_id"], post["post_id"]
    label = ctx.db.one("SELECT title FROM posts WHERE creator_id=? AND post_id=?", key)
    record = post_archive(ctx.db, *key)
    result: CheckedPost = {
        **post,
        "title": label["title"] if label else "",
        "path": record["path"] if record and not record["legacy"] else None,
        "status": "unlinked",
        "expected": [],
        "unhashed_attachments": 0,
        "files_read": 0,
        "read_errors": 0,
    }
    if not record or record["legacy"] or record["status"] == "unlinked":
        return result
    if record["status"] != "matched":
        result["status"] = "unavailable"
        return result
    expected, unhashed = _manifest(ctx, key)
    result["unhashed_attachments"] = unhashed
    if not expected:
        result["status"] = "no_hashes"
        return result

    wanted = {entry["sha256"] for entry in expected}
    found, read, errors = _find_hashes(Path(record["path"]), wanted, cancel)
    current = post_archive(ctx.db, *key)
    if (
        not current
        or current["status"] != "matched"
        or current["revision"] != record["revision"]
        or current["path"] != record["path"]
        or _manifest(ctx, key) != (expected, unhashed)
    ):
        result["status"] = "changed"
        return result

    for entry in expected:
        entry["local"] = found.get(entry["sha256"])
    result.update(
        status="matched" if wanted <= found.keys() else "incomplete" if errors else "different",
        expected=expected,
        files_read=read,
        read_errors=errors,
    )
    return result


def verify_job(
    ctx: Context, job_id: int, posts: list[PostKey], cancel: Event, progress: Callable[[str], None]
) -> HashCheck:
    _scope(None, posts)
    keys = list(dict.fromkeys((p["creator_id"], p["post_id"]) for p in posts))
    items = []
    for n, (creator, post) in enumerate(keys, 1):
        _stop(cancel)
        progress(f"Verifying {n:,}/{len(keys):,} · {creator}/{post}")
        items.append(_check_post(ctx, {"creator_id": creator, "post_id": post}, cancel))
    result: HashCheck = {"items": items, "counts": dict(Counter(i["status"] for i in items))}
    _stop(cancel)
    ctx.db.run(
        """INSERT INTO archive_hash_checks(job_id,result) VALUES(?,?)
           ON CONFLICT(job_id) DO UPDATE SET result=excluded.result""",
        (job_id, dump(result)),
    )
    return result


def get_result(ctx: Context, job_id: int) -> HashCheck | None:
    row = ctx.db.one("SELECT result FROM archive_hash_checks WHERE job_id=?", (job_id,))
    return cast(HashCheck, load(row["result"])) if row else None
