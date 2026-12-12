"""Manual discovery and linking of local post folders, without writing to the archive."""

import os
import re
import sqlite3
import stat
from collections import defaultdict
from collections.abc import Callable
from pathlib import Path, PurePosixPath
from threading import Event
from typing import TYPE_CHECKING, Literal, NotRequired, TypedDict, cast

from ..domain.timefmt import now_utc
from ..engine.sync import Stopped
from ..store.db import Database, dump, load

if TYPE_CHECKING:
    from ..engine.context import Context

ACCOUNT = re.compile(r"(?:fanbox|patreon)_[0-9]+", re.IGNORECASE)
POST = re.compile(r"^\[\d{4}\.\d{2}\.\d{2}\]\[([0-9]+)\](?:\s|$)")
OLD = re.compile(r" \[old [^\]]+\](?: \([0-9]+\))?$", re.IGNORECASE)
SKIP = {"fanbox", "patreon", "repeat", "tokuten", "tokten", "$recycle.bin"}
Key = tuple[str, str]


class PostKey(TypedDict):
    creator_id: str
    post_id: str


class Pick(PostKey):
    root_id: int
    relative_path: str


class Unlink(PostKey):
    revision: int
    path: NotRequired[str]


class Root(TypedDict):
    id: int
    path: str
    label: str


class RootResult(Root):
    status: Literal["online", "offline", "incomplete"]
    error: str | None


class Candidate(TypedDict):
    root_id: int
    relative_path: str
    path: str
    old: bool


class Issue(TypedDict):
    root_id: int
    path: str
    reason: str


class Record(PostKey):
    title: str
    revision: int
    status: Literal["matched", "offline", "missing", "unlinked"]
    path: str
    root_id: int
    relative_path: str
    versions: list[Candidate]
    batch_id: int | None
    legacy: bool
    legacy_archive: bool


PreviewStatus = Literal[
    "new", "same", "changed", "conflict", "no_candidate", "unlinked", "local_only"
]


class PreviewItem(PostKey):
    title: str
    revision: int
    status: PreviewStatus
    current_path: str | None
    candidates: list[Candidate]


class Preview(TypedDict):
    job_id: int
    rematch: bool
    roots: list[RootResult]
    items: list[PreviewItem]
    issues: list[Issue]


class Skipped(PostKey):
    reason: str


class Result(TypedDict):
    saved: int
    skipped: list[Skipped]
    batch_id: int | None


def _root(row: sqlite3.Row) -> Root:
    return {"id": row["id"], "path": row["path"], "label": row["label"]}


def _roots(db: sqlite3.Connection) -> dict[int, Root]:
    return {r["id"]: _root(r) for r in db.execute("SELECT * FROM archive_roots ORDER BY id")}


def list_roots(ctx: Context) -> list[Root]:
    with ctx.db.connect() as db:
        return list(_roots(db).values())


def _root_fields(path: str, label: str) -> tuple[str, str, str]:
    directory = Path(path.strip())
    if not directory.is_absolute() or "\0" in path:
        raise ValueError("An archive root must be an absolute folder path.")
    normal = os.path.normpath(directory)
    return normal, os.path.normcase(normal), label.strip() or directory.name or normal


def add_root(ctx: Context, path: str, label: str = "") -> Root:
    try:
        with ctx.db.tx() as db:
            row = db.execute(
                "INSERT INTO archive_roots(path,path_key,label) VALUES(?,?,?) RETURNING *",
                _root_fields(path, label),
            ).fetchone()
            return _root(row)
    except sqlite3.IntegrityError:
        raise ValueError("That archive root is already configured.") from None


def update_root(ctx: Context, root_id: int, path: str, label: str = "") -> Root:
    try:
        with ctx.db.tx() as db:
            row = db.execute(
                "UPDATE archive_roots SET path=?,path_key=?,label=? WHERE id=? RETURNING *",
                (*_root_fields(path, label), root_id),
            ).fetchone()
            if row is None:
                raise ValueError("Unknown archive root.")
            return _root(row)
    except sqlite3.IntegrityError:
        raise ValueError("That archive root is already configured.") from None


def remove_root(ctx: Context, root_id: int) -> None:
    # Existing associations keep their root ID and last path for display if the root is removed.
    if not ctx.db.run("DELETE FROM archive_roots WHERE id=?", (root_id,)):
        raise ValueError("Unknown archive root.")


def _key(row: PostKey) -> Key:
    return row["creator_id"], row["post_id"]


def _scope(creator_ids: list[str] | None, post_keys: list[PostKey] | None) -> Callable[[Key], bool]:
    creators, posts = set(creator_ids or ()), {_key(p) for p in post_keys or ()}
    if any(not ACCOUNT.fullmatch(cid) for cid in creators | {cid for cid, _ in posts}):
        raise ValueError("Archive matching requires FANBOX or Patreon account IDs.")
    if any(not re.fullmatch(r"[0-9]+", pid) for _, pid in posts):
        raise ValueError("Post IDs must be numeric.")
    return lambda key: (not creators or key[0] in creators) and (not posts or key in posts)


def _legacy_location(roots: dict[int, Root], legacy: str | None) -> Candidate | None:
    if not legacy or not Path(legacy).is_absolute():
        return None
    path = Path(legacy)
    for root in sorted(roots.values(), key=lambda r: -len(Path(r["path"]).parts)):
        base = Path(root["path"])
        if path != base and path.is_relative_to(base):
            return _candidate(root["id"], base, path)
    return None


def _candidate(root_id: int, base: Path, path: Path) -> Candidate:
    return {
        "root_id": root_id,
        "relative_path": path.relative_to(base).as_posix(),
        "path": str(path),
        "old": bool(OLD.search(path.name)),
    }


def _full_path(root: Root, relative: str) -> Path:
    return Path(root["path"]).joinpath(*PurePosixPath(relative).parts)


def _directory(path: Path) -> bool:
    info = path.lstat()
    return stat.S_ISDIR(info.st_mode) and not (
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def _usable(root: Root, relative: str) -> bool:
    parts = PurePosixPath(relative).parts
    if any(part in (".", "..") or Path(part).anchor for part in parts):
        return False
    path = Path(root["path"])
    if not _directory(path):
        return False
    for part in parts:
        path = path / part
        if not _directory(path):
            return False
    return True


class _Availability:
    """Use one directory listing per parent when a list shows many post folders."""

    def __init__(self, *, bulk: bool = True) -> None:
        self.bulk = bulk
        self.roots: dict[int, bool] = {}
        self.entries: dict[Path, set[Path] | None] = {}

    def status(self, root: Root | None, path: Path) -> Literal["matched", "offline", "missing"]:
        if root is None:
            return "offline"
        if root["id"] not in self.roots:
            try:
                self.roots[root["id"]] = _directory(Path(root["path"]))
            except OSError:
                self.roots[root["id"]] = False
        if not self.roots[root["id"]]:
            return "offline"
        if not self.bulk:
            try:
                rel = path.relative_to(Path(root["path"])).as_posix()
                return "matched" if _usable(root, rel) else "missing"
            except FileNotFoundError:
                return "missing"
            except OSError:
                return "offline"
        parent = path.parent
        if parent not in self.entries:
            try:
                rel = parent.relative_to(Path(root["path"])).as_posix()
                if _usable(root, rel):
                    with os.scandir(parent) as children:
                        self.entries[parent] = {
                            Path(entry.path)
                            for entry in children
                            if entry.is_dir(follow_symlinks=False) and not entry.is_junction()
                        }
                else:
                    self.entries[parent] = set()
            except FileNotFoundError:
                self.entries[parent] = set()
            except OSError:
                self.entries[parent] = None
        names = self.entries[parent]
        return "offline" if names is None else "matched" if path in names else "missing"


_JOIN = """SELECT p.creator_id,p.post_id,p.title,p.local_dir,
    m.root_id,m.relative_path,m.last_path,m.legacy_path,m.versions,m.unlinked,m.revision,m.batch_id
    FROM posts p LEFT JOIN archive_matches m USING (creator_id,post_id)"""


def _location(row: sqlite3.Row, roots: dict[int, Root], legacy: str | None) -> Candidate | None:
    if row["revision"] is None:
        return _legacy_location(roots, legacy)
    root = roots.get(row["root_id"])
    path = str(_full_path(root, row["relative_path"])) if root else row["last_path"]
    return {
        "root_id": row["root_id"],
        "relative_path": row["relative_path"],
        "path": path,
        "old": bool(OLD.search(Path(path).name)),
    }


def _record(
    row: sqlite3.Row, roots: dict[int, Root], legacy: str | None, availability: _Availability
) -> Record | None:
    location = _location(row, roots, legacy)
    if location is None:
        return None
    versions = cast(list[Candidate], load(row["versions"], []))
    for version in versions:
        root = roots.get(version["root_id"])
        if root:
            version["path"] = str(_full_path(root, version["relative_path"]))
    path = location["path"]
    return {
        "creator_id": row["creator_id"],
        "post_id": row["post_id"],
        "title": row["title"],
        "revision": row["revision"] or 0,
        "status": "unlinked"
        if row["unlinked"]
        else availability.status(roots.get(location["root_id"]), Path(path)),
        "path": path,
        "root_id": location["root_id"],
        "relative_path": location["relative_path"],
        "versions": versions,
        "batch_id": row["batch_id"],
        "legacy": row["revision"] is None,
        "legacy_archive": bool(
            _legacy_location(roots, legacy)
            or (legacy and row["legacy_path"] and Path(legacy) == Path(row["legacy_path"]))
        ),
    }


def list_records(
    ctx: Context, creator_ids: list[str] | None = None, post_keys: list[PostKey] | None = None
) -> list[Record]:
    in_scope = _scope(creator_ids, post_keys)
    with ctx.db.connect() as db:
        roots = _roots(db)
        rows = db.execute(
            _JOIN + " WHERE p.local_dir IS NOT NULL OR m.revision IS NOT NULL"
        ).fetchall()
    availability = _Availability()
    return [
        record
        for row in rows
        if in_scope((row["creator_id"], row["post_id"]))
        and (record := _record(row, roots, row["local_dir"], availability)) is not None
    ]


def post_archive(
    db: Database, creator_id: str, post_id: str, legacy: str | None = None
) -> Record | None:
    with db.connect() as conn:
        row = conn.execute(
            _JOIN + " WHERE p.creator_id=? AND p.post_id=?", (creator_id, post_id)
        ).fetchone()
        if row is None:
            return None
        roots = _roots(conn)
    if row["revision"] is None and not roots:
        return None
    return _record(
        row, roots, legacy if legacy is not None else row["local_dir"], _Availability(bulk=False)
    )


def _stop(cancel: Event | None) -> None:
    if cancel is not None and cancel.is_set():
        raise Stopped()


def _scan_root(
    root: Root,
    in_scope: Callable[[Key], bool],
    creators: set[str],
    found: dict[Key, list[Candidate]],
    issues: list[Issue],
    cancel: Event | None,
    progress: Callable[[str], None],
) -> RootResult:
    def issue(path: Path, description: str) -> None:
        issues.append({"root_id": root["id"], "path": str(path), "reason": description})

    _stop(cancel)
    progress(f"Scanning {root['label']}")
    base = Path(root["path"])
    error = None
    try:
        if not _directory(base):
            raise OSError("Archive root is not an ordinary folder.")
    except OSError as exc:
        return {**root, "status": "offline", "error": str(exc)}

    pending = [base]
    checked = 0
    while pending:
        _stop(cancel)
        directory = pending.pop()
        account = directory.name.lower() if ACCOUNT.fullmatch(directory.name) else None
        if account:
            if creators and account not in creators:
                continue
            checked += 1
            if checked == 1 or checked % 10 == 0:
                progress(f"Scanning {root['label']}: {checked} account folders")
        try:
            with os.scandir(directory) as entries:
                for item in entries:
                    _stop(cancel)
                    path = Path(item.path)
                    if not item.is_dir(follow_symlinks=False) or item.is_junction():
                        continue
                    name = item.name.casefold()
                    if name in SKIP or name.endswith("-delisted") or name.startswith("."):
                        continue
                    if not account:
                        if not name.startswith("["):
                            pending.append(path)
                        continue
                    post = POST.match(item.name)
                    if post is None:
                        issue(path, "Post folder has no standard date and ID.")
                        continue
                    key = account, post.group(1)
                    if in_scope(key):
                        found[key].append(_candidate(root["id"], base, path))
        except OSError as exc:
            error = "Some folders could not be read."
            issue(directory, str(exc))
    return {**root, "status": "incomplete" if error else "online", "error": error}


def _preview_item(
    key: Key, row: sqlite3.Row | None, roots: dict[int, Root], candidates: list[Candidate]
) -> PreviewItem:
    current = _location(row, roots, row["local_dir"]) if row else None
    # Overlapping configured roots can report the same directory. Prefer its current root.
    unique: dict[Path, Candidate] = {}
    for candidate in candidates:
        path = Path(candidate["path"])
        if path not in unique or (current and candidate["root_id"] == current["root_id"]):
            unique[path] = candidate
    candidates = list(unique.values())
    main = [candidate for candidate in candidates if not candidate["old"]]
    status: PreviewStatus
    if row is None:
        status = "local_only"
    elif row["unlinked"]:
        status = "unlinked"
    elif len(main) > 1 or (not main and candidates):
        status = "conflict"
    elif not main:
        status = "no_candidate"
    elif not current or row["revision"] is None:
        status = "new"
    elif Path(main[0]["path"]) == Path(current["path"]):
        status = "same"
    else:
        status = "changed"
    title = row["title"] if row else Path(candidates[0]["path"]).name
    return {
        "creator_id": key[0],
        "post_id": key[1],
        "title": title,
        "revision": (row["revision"] or 0) if row else 0,
        "status": status,
        "current_path": current["path"] if current else None,
        "candidates": candidates,
    }


def scan(
    ctx: Context,
    job_id: int,
    root_ids: list[int] | None = None,
    creator_ids: list[str] | None = None,
    post_keys: list[PostKey] | None = None,
    *,
    rematch: bool = False,
    cancel: Event | None = None,
    progress: Callable[[str], None] = lambda _: None,
) -> Preview:
    in_scope = _scope(creator_ids, post_keys)
    if rematch and not (creator_ids or post_keys):
        raise ValueError("Choose accounts or posts to match again.")
    with ctx.db.connect() as db:
        roots = _roots(db)
    requested = set(root_ids if root_ids is not None else roots)
    if not requested or not requested.issubset(roots):
        raise ValueError("Choose at least one configured archive root.")

    found: dict[Key, list[Candidate]] = defaultdict(list)
    issues: list[Issue] = []
    creators = set(creator_ids or ()) | {cid for cid, _ in map(_key, post_keys or ())}
    root_results = [
        _scan_root(root, in_scope, creators, found, issues, cancel, progress)
        for root_id, root in roots.items()
        if root_id in requested
    ]
    _stop(cancel)
    with ctx.db.connect() as db:
        rows = {
            (r["creator_id"], r["post_id"]): r
            for r in db.execute(
                _JOIN + " WHERE p.creator_id LIKE 'fanbox_%' OR p.creator_id LIKE 'patreon_%'"
            )
            if in_scope((r["creator_id"], r["post_id"]))
        }
    items = [
        _preview_item(
            key,
            rows.get(key),
            roots,
            sorted(found.get(key, []), key=lambda c: (c["old"], c["path"])),
        )
        for key in sorted(rows.keys() | found.keys())
    ]
    preview: Preview = {
        "job_id": job_id,
        "rematch": rematch,
        "roots": root_results,
        "items": items,
        "issues": issues,
    }
    _stop(cancel)
    with ctx.db.tx() as db:
        _stop(cancel)
        job = db.execute("SELECT status,note FROM jobs WHERE id=?", (job_id,)).fetchone()
        if job and (job["status"] == "cancelled" or job["note"] == "cancelling"):
            raise Stopped()
        db.execute(
            """INSERT INTO archive_scans(job_id,preview) VALUES(?,?)
               ON CONFLICT(job_id) DO UPDATE SET preview=excluded.preview""",
            (job_id, dump(preview)),
        )
    return preview


def get_preview(ctx: Context, job_id: int) -> Preview | None:
    row = ctx.db.one(
        """SELECT s.preview FROM archive_scans s LEFT JOIN jobs j ON j.id=s.job_id
           WHERE s.job_id=? AND COALESCE(j.status,'')<>'cancelled'
           AND COALESCE(j.note,'')<>'cancelling'""",
        (job_id,),
    )
    return cast(Preview, load(row["preview"])) if row else None


def _batch(db: sqlite3.Connection, action: str, job_id: int | None = None) -> int:
    return db.execute(
        "INSERT INTO archive_batches(action,job_id,created_at) VALUES(?,?,?) RETURNING id",
        (action, job_id, now_utc()),
    ).fetchone()["id"]


def _skip(key: Key, reason: str) -> Skipped:
    return {"creator_id": key[0], "post_id": key[1], "reason": reason}


def _current(db: sqlite3.Connection, key: Key) -> sqlite3.Row | None:
    return db.execute(_JOIN + " WHERE p.creator_id=? AND p.post_id=?", key).fetchone()


def _acceptable(
    item: PreviewItem | None, pick: Pick, rematch: bool
) -> tuple[Candidate | None, str | None]:
    if item is None or item["status"] == "local_only":
        return None, "This post is outside the preview or has no Pawchive record."
    if item["status"] == "unlinked" and not rematch:
        return None, "This post was unlinked. Run Match again for this post or account."
    candidate = next(
        (
            c
            for c in item["candidates"]
            if c["root_id"] == pick["root_id"] and c["relative_path"] == pick["relative_path"]
        ),
        None,
    )
    if candidate is None:
        return None, "That folder was not in the preview."
    if candidate["old"] and any(not c["old"] for c in item["candidates"]):
        return None, "Choose a current folder. Historical versions are kept separately."
    return candidate, None


def apply(ctx: Context, job_id: int, picks: list[Pick]) -> Result:
    preview = get_preview(ctx, job_id)
    if preview is None:
        raise ValueError("No archive preview is available for this job.")
    items = {_key(item): item for item in preview["items"]}
    rescanned = {root["id"] for root in preview["roots"] if root["status"] == "online"}
    with ctx.db.connect() as db:
        roots = _roots(db)
    skipped: list[Skipped] = []
    ready: list[tuple[Key, PreviewItem, Candidate]] = []
    seen: set[Key] = set()
    for pick in picks:
        key = _key(pick)
        if key in seen:
            continue
        seen.add(key)
        item = items.get(key)
        candidate, problem = _acceptable(item, pick, preview["rematch"])
        if problem or candidate is None or item is None:
            skipped.append(_skip(key, problem or "No matching folder."))
            continue
        root = roots.get(candidate["root_id"])
        try:
            valid = (
                root is not None
                and str(_full_path(root, candidate["relative_path"])) == candidate["path"]
                and _usable(root, candidate["relative_path"])
            )
        except OSError:
            valid = False
        if valid:
            ready.append((key, item, candidate))
        else:
            skipped.append(_skip(key, "The root or folder changed or is offline. Scan again."))

    batch_id = None
    saved = 0
    with ctx.db.tx() as db:
        current_roots = _roots(db)
        for key, item, candidate in ready:
            row = _current(db, key)
            if row is None or (row["revision"] or 0) != item["revision"]:
                skipped.append(_skip(key, "The association changed after the scan. Scan again."))
                continue
            old_location = _location(row, current_roots, row["local_dir"])
            if (old_location["path"] if old_location else None) != item["current_path"]:
                skipped.append(
                    _skip(key, "The previous folder changed after the scan. Scan again.")
                )
                continue
            root_id = candidate["root_id"]
            if roots.get(root_id, {}).get("path") != current_roots.get(root_id, {}).get("path"):
                skipped.append(_skip(key, "The archive root changed. Scan again."))
                continue
            legacy = row["legacy_path"]
            if _legacy_location(current_roots, row["local_dir"]):
                legacy = row["local_dir"]
            old_versions = cast(list[Candidate], load(row["versions"], []))
            available = [c for c in item["candidates"] if c["old"] and c != candidate]
            retained = [c for c in old_versions if c["root_id"] not in rescanned and c != candidate]
            unique = {(c["root_id"], c["relative_path"]): c for c in retained + available}
            versions = [unique[version_key] for version_key in sorted(unique)]
            if (
                row["revision"] is not None
                and not row["unlinked"]
                and old_location == candidate
                and old_versions == versions
            ):
                skipped.append(_skip(key, "This folder is already linked."))
                continue
            if batch_id is None:
                batch_id = _batch(db, "apply", job_id)
            db.execute(
                """INSERT INTO archive_matches(creator_id,post_id,root_id,relative_path,last_path,
                       legacy_path,versions,unlinked,revision,batch_id) VALUES(?,?,?,?,?,?,?,0,?,?)
                   ON CONFLICT(creator_id,post_id) DO UPDATE SET root_id=excluded.root_id,
                       relative_path=excluded.relative_path,last_path=excluded.last_path,
                       legacy_path=excluded.legacy_path,versions=excluded.versions,unlinked=0,
                       revision=excluded.revision,batch_id=excluded.batch_id""",
                (
                    *key,
                    root_id,
                    candidate["relative_path"],
                    candidate["path"],
                    legacy,
                    dump(versions),
                    item["revision"] + 1,
                    batch_id,
                ),
            )
            saved += 1
    return {"saved": saved, "skipped": skipped, "batch_id": batch_id}


def unlink(ctx: Context, items: list[Unlink]) -> Result:
    skipped: list[Skipped] = []
    batch_id = None
    saved = 0
    seen: set[Key] = set()
    with ctx.db.tx() as db:
        roots = _roots(db)
        for item in items:
            key = _key(item)
            if key in seen:
                continue
            seen.add(key)
            row = _current(db, key)
            if row is None or (row["revision"] or 0) != item["revision"]:
                skipped.append(_skip(key, "The association changed. Refresh the list."))
                continue
            location = _location(row, roots, row["local_dir"])
            if location is None or row["unlinked"]:
                skipped.append(_skip(key, "There is no active association to unlink."))
                continue
            if (path := item.get("path")) is not None and Path(path) != Path(location["path"]):
                skipped.append(_skip(key, "The archive folder changed. Refresh the list."))
                continue
            if batch_id is None:
                batch_id = _batch(db, "unlink")
            legacy = row["legacy_path"]
            if _legacy_location(roots, row["local_dir"]):
                legacy = row["local_dir"]
            db.execute(
                """INSERT INTO archive_matches(creator_id,post_id,root_id,relative_path,last_path,
                       legacy_path,versions,unlinked,revision,batch_id) VALUES(?,?,?,?,?,?,?,1,?,?)
                   ON CONFLICT(creator_id,post_id) DO UPDATE SET last_path=excluded.last_path,
                       legacy_path=excluded.legacy_path,unlinked=1,revision=excluded.revision,
                       batch_id=excluded.batch_id""",
                (
                    *key,
                    location["root_id"],
                    location["relative_path"],
                    location["path"],
                    legacy,
                    row["versions"] or "[]",
                    item["revision"] + 1,
                    batch_id,
                ),
            )
            saved += 1
    return {"saved": saved, "skipped": skipped, "batch_id": batch_id}
