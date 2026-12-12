"""Local FastAPI app: the engine runs in this process, the UI is static files.

Every URL the page uses is relative, so the app works under a gateway path prefix.
One server per data directory (a lock file), since the engine owns the database.
"""

import asyncio
import json
import os
import sys
import time
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Annotated, Any

import requests
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import (
    FileResponse,
    JSONResponse,
    RedirectResponse,
    Response,
    StreamingResponse,
)
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .config import PROJECT, SOURCE_PREFERENCES, BadSetting
from .domain.match import parse_ref
from .domain.status import has_site
from .domain.timefmt import now_utc
from .engine.context import Context
from .engine.jobs import JobRunner
from .engine.links import by_creator, list_links, set_key, set_state
from .engine.login import (
    PATREON_LOGIN,
    BrowserLogin,
    apply_patreon_session,
    apply_sessid,
    find_browser,
)
from .engine.views import (
    creator_detail,
    creators,
    overview,
    post_detail,
    post_rows,
    recent,
    recent_count,
)
from .library import archive, archive_hash, artists
from .library.layout import clean_group, preview, regrouped
from .library.thumbs import Thumbs
from .sources.fanbox import SessionRejected
from .sources.http import PermanentError
from .store.db import dump

STATIC = Path(__file__).resolve().parent / "static"
# Finished jobs in the live stream; older ones are paged in through /api/jobs.
JOBS_SHOWN = 100
FINISHED = "status NOT IN ('queued','running')"
EVENTS_SHOWN = 300
STREAM_SECONDS = 300
OVERVIEW_SECONDS = 30


class ProcessLock:
    def __init__(self, path: Path):
        self.path, self.file = path, None

    def acquire(self):
        self.file = self.path.open("a+b")
        try:
            if self.path.stat().st_size == 0:
                self.file.write(b"0")
                self.file.flush()
            self.file.seek(0)
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(self.file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(self.file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.file.close()
            self.file = None
            raise RuntimeError("Another Pawchive v2 server is using this data directory.") from None

    def release(self):
        if not self.file:
            return
        self.file.seek(0)
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(self.file.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(self.file, fcntl.LOCK_UN)
        self.file.close()


class AddCreator(BaseModel):
    ref: str = Field(min_length=1, max_length=500)
    group: str = ""
    alias: str = Field(default="", max_length=200)
    """The name the creator's folder takes; empty uses the name the sources give."""
    preference: str = ""
    """Which source a file is fetched from first; empty follows the setting."""
    sync: bool = True


class PatchCreator(BaseModel):
    alias: str | None = None
    group: str | None = None
    ignore: bool | None = None
    completed: bool | None = None
    filter: dict | None = None
    timer: dict | None = None
    clear_timer: bool = False
    preference: str | None = None


class JobRequest(BaseModel):
    kind: str
    creator_id: str | None = None
    creator_ids: list[str] | None = None
    params: dict = Field(default_factory=dict)


class PostAction(BaseModel):
    post_ids: list[str] = Field(min_length=1, max_length=20000)
    action: str
    source: str | None = None


class Session(BaseModel):
    sessid: str = Field(max_length=4000)


class PatreonSession(BaseModel):
    session_id: str = Field(max_length=4000)


class AdoptRequest(BaseModel):
    creator_id: str
    root: str = Field(min_length=1, max_length=4096)
    offset: int | None = None


class RelayoutRequest(BaseModel):
    creator_id: str
    offset: int = 0


class Resolve(BaseModel):
    folder: str
    post_id: str | None = None


class MoveCreator(BaseModel):
    group: str = Field(max_length=1000)
    alias: str | None = Field(default=None, max_length=500)


class LinkState(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=20000)
    state: str


class LinkIds(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=20000)


class LinkKey(BaseModel):
    id: int
    key: str = Field(min_length=1, max_length=200)


class MoveGroup(BaseModel):
    source: str = Field(alias="from", min_length=1, max_length=1000)
    to: str = Field(max_length=1000)


class ArchiveRoot(BaseModel):
    path: str = Field(min_length=1, max_length=4096)
    label: str = Field(default="", max_length=200)


class ArchivePost(BaseModel):
    creator_id: str = Field(min_length=1, max_length=100)
    post_id: str = Field(min_length=1, max_length=100)


class ArchiveScan(BaseModel):
    root_ids: list[int] | None = Field(default=None, min_length=1, max_length=1000)
    creator_ids: list[str] | None = Field(default=None, min_length=1, max_length=10000)
    posts: list[ArchivePost] | None = Field(default=None, min_length=1, max_length=100000)
    rematch: bool = False


class ArchivePick(ArchivePost):
    root_id: int
    relative_path: str = Field(min_length=1, max_length=4096)


class ArchiveRevision(ArchivePost):
    revision: int = Field(ge=0)
    path: str | None = Field(default=None, max_length=4096)


class ArchiveApply(BaseModel):
    items: list[ArchivePick] = Field(min_length=1, max_length=100000)


class ArchiveUnlink(BaseModel):
    items: list[ArchiveRevision] = Field(min_length=1, max_length=100000)


class ArchiveCheck(BaseModel):
    items: list[ArchivePost] = Field(min_length=1, max_length=100000)


class NewArtist(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    creator_ids: list[str] = Field(min_length=1, max_length=100)


def _not_found(e: KeyError) -> HTTPException:
    return HTTPException(404, f"Not found: {e.args[0] if e.args else ''}")


def _migration(row: Any) -> dict:
    """A migrations row with its JSON columns read."""
    out = dict(row)
    for key in ("params", "summary", "items", "result"):
        if key in out:
            out[key] = json.loads(out[key]) if out[key] else None
    return out


def create_app(data_dir: Path, start_engine: bool = True) -> FastAPI:
    ctx = Context(data_dir)
    runner = JobRunner(ctx, ctx.settings.max_concurrent_creators)
    lock = ProcessLock(data_dir / "server.lock")
    login = BrowserLogin(
        data_dir / "browser",
        lambda sessid: apply_sessid(ctx, sessid, "browser", keep_previous=True),
    )
    # The same browser profile: a sign-in there serves both sites.
    patreon_login = BrowserLogin(
        data_dir / "browser",
        lambda value: apply_patreon_session(ctx, value, "browser", keep_previous=True),
        PATREON_LOGIN,
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if start_engine:
            lock.acquire()
            runner.start()
            (PROJECT / ".running.json").write_text(
                json.dumps({"pid": os.getpid(), "exe": sys.executable, "started": now_utc()}),
                encoding="utf-8",
            )
        try:
            yield
        finally:
            login.cancel()
            if start_engine:
                runner.shutdown()
                lock.release()
                (PROJECT / ".running.json").unlink(missing_ok=True)

    app = FastAPI(title="Pawchive v2", lifespan=lifespan)
    app.state.ctx = ctx
    app.state.runner = runner

    @app.middleware("http")
    async def revalidate_static(request: Request, call_next):
        # Scripts are ES modules imported by name; a cached old module next to a new one
        # breaks the page. `no-cache` still allows 304s, it only forbids reuse unchecked.
        response = await call_next(request)
        if not request.url.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-cache")
        return response

    @app.exception_handler(BadSetting)
    async def bad_setting(_r: Request, e: BadSetting):
        return JSONResponse({"detail": str(e)}, status_code=400)

    # ---------------- overview ----------------

    def _creator(cid: str) -> Any:
        try:
            return ctx.require_creator(cid)
        except KeyError as e:
            raise _not_found(e) from None

    @app.get("/api/state")
    def state():
        jobs = ctx.db.all(f"SELECT * FROM jobs WHERE NOT ({FINISHED}) ORDER BY id")
        quota = ctx.pawchive_http.throttle.quota.snapshot()
        return {
            "session": ctx.session(),
            "session_from_env": ctx.store.sessid_from_env(),
            "patreon_session": ctx.session("patreon"),
            "patreon_session_from_env": ctx.store.patreon_session_from_env(),
            "jobs": _jobs(jobs),
            "quota": quota,
            "download_dir": ctx.settings.download_dir,
        }

    def _jobs(rows: list) -> list[dict]:
        names = {
            r["id"]: r["alias"] or r["name"]
            for r in ctx.db.all("SELECT id, alias, name FROM creators")
        }
        out = []
        for j in rows:
            d = dict(j)
            d["params"] = json.loads(d["params"] or "{}")
            d["progress"] = runner.progress.get(j["id"])
            if j["creator_id"]:
                d["creator_name"] = names.get(j["creator_id"], j["creator_id"])
            out.append(d)
        return out

    @app.get("/api/stream")
    async def stream(request: Request):
        """Server-sent events `state`, `jobs` and `events`, each sent only when it changed,
        so a view can update the rows that moved instead of redrawing on a timer. A stream
        ends after a while and the browser reconnects, which keeps shutdown prompt."""

        def snapshot(after: int) -> tuple[dict, list[dict], list[dict]]:
            # Every active job, however many are queued, then the latest to finish: a long
            # job that ends must show up even when hundreds of newer ones finished before it.
            jobs = _jobs(
                ctx.db.all(f"SELECT * FROM jobs WHERE NOT ({FINISHED}) ORDER BY id DESC")
                + ctx.db.all(
                    f"SELECT * FROM jobs WHERE {FINISHED} ORDER BY finished_at DESC, id DESC "
                    "LIMIT ?",
                    (JOBS_SHOWN,),
                )
            )
            events = ctx.db.all(
                "SELECT * FROM events WHERE id > ? ORDER BY id DESC LIMIT ?", (after, EVENTS_SHOWN)
            )
            return state(), jobs, [dict(r) for r in events]

        async def messages():
            yield "retry: 2000\n\n"
            sent: dict[str, str] = {}
            last_event, first = 0, True
            started = quiet = time.monotonic()
            while time.monotonic() - started < STREAM_SECONDS:
                if await request.is_disconnected():
                    return
                current, jobs, events = await asyncio.to_thread(snapshot, last_event)
                out = []
                for kind, value in (("state", current), ("jobs", jobs)):
                    data = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
                    if sent.get(kind) != data:
                        sent[kind] = data
                        out.append(f"event: {kind}\ndata: {data}\n\n")
                if events or first:
                    payload = {"reset": first, "items": events}
                    out.append(
                        f"event: events\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
                    )
                    last_event = max([last_event, *(e["id"] for e in events)])
                    first = False
                if out:
                    quiet = time.monotonic()
                    yield "".join(out)
                elif time.monotonic() - quiet > 15:
                    quiet = time.monotonic()
                    yield ": ping\n\n"
                await asyncio.sleep(1)

        return StreamingResponse(
            messages(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"}
        )

    # ---------------- creators ----------------

    @app.get("/api/creators")
    def list_creators():
        return creators(ctx)

    # Classifying every post takes a few seconds; the overview is reused for a while.
    cached: dict[str, Any] = {"at": 0.0, "value": None}

    @app.get("/api/overview")
    def get_overview():
        if cached["value"] is None or time.monotonic() - cached["at"] > OVERVIEW_SECONDS:
            cached["value"], cached["at"] = overview(ctx), time.monotonic()
        return cached["value"]

    # Read only: the Inbox lists what arrived; looking through and moving folders stays by hand.
    @app.get("/api/recent")
    def get_recent(since: str | None = None, limit: int = 500):
        return recent(ctx, since or None, max(1, min(limit, 2000)))

    @app.get("/api/recent/count")
    def get_recent_count(since: str):
        return {"n": recent_count(ctx, since)}

    @app.post("/api/creators")
    def add_creator(body: AddCreator):
        ref = parse_ref(body.ref)
        if ref is None:
            raise HTTPException(
                400,
                "Unrecognised link or id. Paste a Pawchive, Fanbox, Patreon or pixiv creator or post link.",
            )
        if body.preference and body.preference not in SOURCE_PREFERENCES:
            raise HTTPException(400, "Unknown source preference")
        user_id, service, name, handle, icon = ref.user_id, ref.service, "", None, None
        try:
            if ref.kind == "fanbox_creator":
                info = ctx.fanbox.creator(ref.creator_id)
                user_id, handle = str(info["user"]["userId"]), ref.creator_id
                name, icon = info["user"].get("name", ""), info["user"].get("iconUrl")
            elif ref.kind == "fanbox_post":
                detail = ctx.fanbox.post(ref.post_id)
                user_id = detail.user_id
                handle = ref.creator_id or None
            elif ref.kind == "patreon_vanity":
                found = ctx.patreon.campaign_by_vanity(ref.creator_id)
                if not found or not found["user_id"]:
                    raise HTTPException(404, f"No creator patreon.com/{ref.creator_id}.")
                user_id, handle, name = found["user_id"], found["campaign_id"], found["name"]
            elif ref.kind == "patreon_post":
                user_id = ctx.patreon.post(ref.post_id).user_id
        except PermanentError:
            raise HTTPException(404, "No such creator or post on Fanbox or Patreon.") from None
        cid = f"{service}_{user_id}"
        if ctx.creator(cid):
            return {"id": cid, "existing": True}
        pawchive_state = "unknown"
        try:
            profile = ctx.pawchive.profile(service, user_id)
            name = name or str(profile.get("name") or "")
        except PermanentError:
            pawchive_state = "none"
        if service == "fanbox" and not handle:
            handle = ctx.fanbox.creator_id_of(user_id)
        elif service == "patreon" and not handle:
            # The campaign id, kept where a Fanbox creator keeps its handle. A hidden or
            # suspended account answers 403; the sync then records that there is no page.
            try:
                handle = ctx.patreon.campaign_of(user_id)
            except PermanentError, requests.HTTPError:
                handle = None
        config = {"source_preference": body.preference} if body.preference else {}
        ctx.db.run(
            """INSERT INTO creators(id, service, user_id, name, alias, group_path, icon_url,
               fanbox_creator_id, fanbox_state, pawchive_state, config, added_at)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                cid,
                service,
                user_id,
                # A Patreon campaign id is no name to show.
                name or (handle if service == "fanbox" else None) or user_id,
                body.alias.strip(),
                clean_group(body.group),
                icon,
                handle,
                "ok" if handle else ("none" if has_site(service) else "unknown"),
                pawchive_state,
                dump(config),
                now_utc(),
            ),
        )
        ctx.events.log("info", f"Added creator {name or cid}", cid)
        if body.sync:
            runner.enqueue("sync", cid, {})
        return {"id": cid, "existing": False}

    @app.get("/api/creators/{cid}")
    def get_creator(cid: str):
        try:
            return creator_detail(ctx, cid)
        except KeyError as e:
            raise _not_found(e) from None

    def _move(cid: str, group: str | None, alias: str | None) -> int | None:
        """Queue moving a creator's folder to a new group or alias; None if neither changes.
        A destination that another creator owns is refused before anything is queued."""
        creator = _creator(cid)
        to: str = creator["group_path"] if group is None else clean_group(group)
        name: str = creator["alias"] if alias is None else alias.strip()
        if to == creator["group_path"] and name == creator["alias"]:
            return None
        try:
            preview(ctx, creator, to, name)
        except ValueError as e:
            raise HTTPException(409, str(e)) from None
        return runner.enqueue("move", cid, {"group": to, "alias": name})

    @app.get("/api/creators/{cid}/move")
    def move_preview(cid: str, group: str, alias: str | None = None):
        creator = _creator(cid)
        try:
            return preview(
                ctx, creator, clean_group(group), creator["alias"] if alias is None else alias
            )
        except ValueError as e:
            raise HTTPException(409, str(e)) from None

    @app.post("/api/creators/{cid}/move")
    def move_creator(cid: str, body: MoveCreator):
        return {"job": _move(cid, body.group, body.alias)}

    @app.post("/api/groups/move")
    def move_group(body: MoveGroup):
        """Rename a group, or move it under another: every creator in it (and in its
        subgroups) moves, folders included."""
        source, to = clean_group(body.source), clean_group(body.to)
        if regrouped(to, source, "") is not None:
            raise HTTPException(400, "A group cannot move into itself.")
        moves = []
        for c in ctx.db.all("SELECT id, group_path FROM creators ORDER BY group_path"):
            target = regrouped(c["group_path"], source, to)
            if target is not None:
                moves.append((c["id"], target))
        if not moves:
            raise HTTPException(404, f"No creator is in {source}")
        # Checked as a whole first, so a refused move does not leave the group half moved.
        for cid, target in moves:
            creator = _creator(cid)
            try:
                preview(ctx, creator, target, creator["alias"])
            except ValueError as e:
                raise HTTPException(409, str(e)) from None
        return {"jobs": [job for cid, target in moves if (job := _move(cid, target, None))]}

    @app.patch("/api/creators/{cid}")
    def patch_creator(cid: str, body: PatchCreator):
        creator = _creator(cid)
        job = _move(cid, body.group, body.alias)
        sets: dict[str, Any] = {}
        if body.ignore is not None:
            sets["ignore"] = int(body.ignore)
        if body.completed is not None:
            sets["completed"] = int(body.completed)
        if body.filter is not None:
            sets["filter"] = dump(body.filter)
        if body.timer is not None or body.clear_timer:
            sets["timer"] = None if body.clear_timer else dump(body.timer)
        if body.preference is not None:
            config = json.loads(creator["config"] or "{}")
            if body.preference in ("", "inherit"):
                config.pop("source_preference", None)
            elif body.preference in SOURCE_PREFERENCES:
                config["source_preference"] = body.preference
            else:
                raise HTTPException(400, "Unknown source preference")
            sets["config"] = dump(config)
        if sets:
            ctx.db.run(
                f"UPDATE creators SET {', '.join(k + '=?' for k in sets)} WHERE id=?",
                (*sets.values(), cid),
            )
        return {**creator_detail(ctx, cid), "job": job}

    @app.delete("/api/creators/{cid}")
    def delete_creator(cid: str):
        with ctx.db.tx() as conn:
            for table in ("files", "posts", "post_obs", "subscriptions"):
                conn.execute(f"DELETE FROM {table} WHERE creator_id=?", (cid,))
            conn.execute("DELETE FROM creators WHERE id=?", (cid,))
        ctx.events.log("info", f"Removed creator {cid} (files on disk kept)")
        return {"ok": True}

    @app.get("/api/creators/{cid}/posts")
    def get_posts(cid: str):
        try:
            return post_rows(ctx, cid)
        except KeyError as e:
            raise _not_found(e) from None

    @app.get("/api/creators/{cid}/posts/{pid}")
    def get_post(cid: str, pid: str):
        try:
            return post_detail(ctx, cid, pid)
        except KeyError as e:
            raise _not_found(e) from None

    @app.post("/api/creators/{cid}/posts/action")
    def post_action(cid: str, body: PostAction):
        _creator(cid)
        if body.action in ("download", "redownload"):
            if body.source not in (None, "pawchive", "fanbox"):
                raise HTTPException(400, "Unknown source")
            job = runner.enqueue(
                "download",
                cid,
                {
                    "post_ids": body.post_ids,
                    "force": body.source,
                    "skip_sync": True,
                    "redownload": body.action == "redownload",
                },
            )
            return {"job": job}
        if body.action == "resync":
            return {"job": runner.enqueue("sync", cid, {"deep": True})}
        if body.action in ("mark_done", "mark_undone"):
            done = body.action == "mark_done"
            marks = ",".join("?" * len(body.post_ids))
            ctx.db.run(
                f"UPDATE posts SET local_done=?, done_at=?, origin=CASE WHEN ? THEN 'manual' "
                f"ELSE (CASE WHEN origin='manual' THEN NULL ELSE origin END) END "
                f"WHERE creator_id=? AND post_id IN ({marks})",
                (int(done), now_utc() if done else None, int(done), cid, *body.post_ids),
            )
            return {"ok": True}
        raise HTTPException(400, "Unknown action")

    @app.post("/api/open")
    def open_folder(body: dict):
        path = Path(str(body.get("path") or ""))
        if not path.is_absolute():
            raise HTTPException(400, "An absolute path is required")
        target = path if path.exists() else next((p for p in path.parents if p.exists()), None)
        if target is None:
            raise HTTPException(404, "No such folder")
        # Windows-only; looked up dynamically so the module still imports elsewhere.
        startfile = getattr(os, "startfile", None)
        if startfile is None:
            raise HTTPException(501, "Opening folders only works on Windows")
        startfile(target)
        return {"opened": str(target), "exact": target == path}

    # ---------------- jobs & events ----------------

    @app.get("/api/jobs")
    def list_jobs(limit: int = 100, offset: int = 0):
        """Finished jobs, the most recently finished first; the stream carries the newest."""
        return _jobs(
            ctx.db.all(
                f"SELECT * FROM jobs WHERE {FINISHED} ORDER BY finished_at DESC, id DESC "
                "LIMIT ? OFFSET ?",
                (min(limit, 500), max(offset, 0)),
            )
        )

    @app.post("/api/jobs")
    def add_job(body: JobRequest):
        if body.kind in ("archive_scan", "archive_hash"):
            raise HTTPException(400, "Start archive jobs from the Local archive page")
        ids = body.creator_ids or ([body.creator_id] if body.creator_id else [None])
        if body.kind in ("sync", "download") and ids == [None]:
            ids = [
                c["id"]
                for c in ctx.db.all("SELECT id FROM creators WHERE ignore=0 AND completed=0")
            ]
        try:
            return {"jobs": [runner.enqueue(body.kind, cid, body.params) for cid in ids]}
        except ValueError as e:
            raise HTTPException(400, str(e)) from None

    @app.post("/api/jobs/{job_id}/cancel")
    def cancel_job(job_id: int):
        return {"ok": runner.cancel(job_id)}

    @app.post("/api/jobs/cancel-all")
    def cancel_all():
        return {"cancelled": runner.cancel_all()}

    @app.get("/api/events")
    def events(limit: int = 200, before: int = 0):
        """Newest first; `before` pages back past the lines the stream carries."""
        return [
            dict(r)
            for r in ctx.db.all(
                "SELECT * FROM events WHERE ? = 0 OR id < ? ORDER BY id DESC LIMIT ?",
                (before, before, min(limit, 1000)),
            )
        ]

    # ---------------- links ----------------

    @app.get("/api/links")
    def get_links(state: str | None = None, creator_id: str | None = None):
        return list_links(ctx, state or None, creator_id or None)

    @app.post("/api/links/state")
    def mark_links(body: LinkState):
        try:
            return {"changed": set_state(ctx, body.ids, body.state)}
        except ValueError as e:
            raise HTTPException(400, str(e)) from None

    # One job per creator, so a creator's links never run beside its own downloads.
    @app.post("/api/links/check")
    def check_links_job(body: LinkIds):
        return {
            "jobs": [
                runner.enqueue("link_check", cid, {"ids": ids})
                for cid, ids in by_creator(ctx, body.ids).items()
            ]
        }

    @app.post("/api/links/key")
    def key_link(body: LinkKey):
        """Keep a typed key, then check the link with it."""
        try:
            row = set_key(ctx, body.id, body.key)
        except KeyError as e:
            raise _not_found(e) from None
        except ValueError as e:
            raise HTTPException(400, str(e)) from None
        return {"job": runner.enqueue("link_check", row["creator_id"], {"ids": [body.id]})}

    @app.post("/api/links/fetch")
    def fetch_links_job(body: LinkIds):
        return {
            "jobs": [
                runner.enqueue("link_fetch", cid, {"ids": ids})
                for cid, ids in by_creator(ctx, body.ids).items()
            ]
        }

    # ---------------- settings & Fanbox ----------------

    @app.get("/api/settings")
    def get_settings():
        return {"values": asdict(ctx.settings), "env": ctx.store.overridden()}

    @app.patch("/api/settings")
    def patch_settings(body: dict):
        if ctx.db.one("SELECT 1 FROM jobs WHERE status='running'"):
            raise HTTPException(409, "A job is running; change settings once it finishes.")
        ctx.store.save(body)
        ctx.reload_settings()
        return get_settings()

    def _no_env_cookie():
        if ctx.store.sessid_from_env():
            raise HTTPException(
                409,
                "The cookie comes from FANBOX_SESSID in the environment; a value set here would not be used.",
            )

    @app.post("/api/fanbox/session")
    def set_session(body: Session):
        _no_env_cookie()
        return apply_sessid(ctx, body.sessid, "manual")

    @app.post("/api/fanbox/login")
    def start_login():
        _no_env_cookie()
        browser = find_browser(ctx.settings.browser_path)
        if not browser:
            raise HTTPException(
                400, "Chrome or Edge was not found. Set browser_path to the browser's program."
            )
        return login.start(browser)

    @app.get("/api/fanbox/login")
    def login_status():
        return login.status

    @app.delete("/api/fanbox/login")
    def cancel_login():
        login.cancel()
        return login.status

    # ---------------- Patreon ----------------

    def _no_env_patreon_cookie():
        if ctx.store.patreon_session_from_env():
            raise HTTPException(
                409,
                "The cookie comes from PATREON_SESSION_ID in the environment; a value set here would not be used.",
            )

    @app.post("/api/patreon/session")
    def set_patreon_session(body: PatreonSession):
        _no_env_patreon_cookie()
        return apply_patreon_session(ctx, body.session_id, "manual")

    @app.post("/api/patreon/login")
    def start_patreon_login():
        _no_env_patreon_cookie()
        if login.status.get("state") == "waiting":
            raise HTTPException(409, "A Fanbox sign-in is open in the browser; finish it first.")
        browser = find_browser(ctx.settings.browser_path)
        if not browser:
            raise HTTPException(
                400, "Chrome or Edge was not found. Set browser_path to the browser's program."
            )
        return patreon_login.start(browser)

    @app.get("/api/patreon/login")
    def patreon_login_status():
        return patreon_login.status

    @app.delete("/api/patreon/login")
    def cancel_patreon_login():
        patreon_login.cancel()
        return patreon_login.status

    def _fanbox_cards(items: list[dict], **extra: str) -> list[dict]:
        """Search results and supported plans as one card shape; `extra` maps an output
        field to the item's key."""
        known = {
            r["user_id"] for r in ctx.db.all("SELECT user_id FROM creators WHERE service='fanbox'")
        }
        out = []
        for item in items:
            user_id = str((item.get("user") or {}).get("userId") or "")
            out.append(
                {
                    "user_id": user_id,
                    "creator_id": item.get("creatorId"),
                    "name": (item.get("user") or {}).get("name"),
                    "tracked": user_id in known,
                    **{k: item.get(v) for k, v in extra.items()},
                }
            )
        return out

    @app.get("/api/fanbox/search")
    def search(q: str, page: int = 0):
        cards = _fanbox_cards(ctx.fanbox.search(q, page), description="description")
        for c in cards:
            c["description"] = (c["description"] or "")[:140]
        return cards

    @app.get("/api/fanbox/supporting")
    def supporting():
        if not ctx.store.fanbox_sessid():
            raise HTTPException(400, "No Fanbox cookie is set.")
        try:
            plans = ctx.fanbox.supporting()
        except SessionRejected as e:
            ctx.set_session_state(state="rejected", message=str(e))
            raise HTTPException(401, str(e)) from None
        return _fanbox_cards(plans, fee="fee", title="title")

    # ---------------- migrations ----------------

    @app.post("/api/migrations/adopt")
    def adopt(body: AdoptRequest):
        from .library.migrate import plan_adopt

        try:
            plan_id = plan_adopt(ctx, body.creator_id, Path(body.root), body.offset)
        except (FileNotFoundError, RuntimeError) as e:
            raise HTTPException(400, str(e)) from None
        except KeyError as e:
            raise _not_found(e) from None
        return get_migration(plan_id)

    @app.post("/api/migrations/relayout")
    def relayout(body: RelayoutRequest):
        from .library.migrate import plan_relayout

        try:
            return get_migration(plan_relayout(ctx, body.creator_id, body.offset))
        except KeyError as e:
            raise _not_found(e) from None

    @app.get("/api/migrations")
    def list_migrations(creator_id: str | None = None):
        rows = ctx.db.all(
            "SELECT id, kind, creator_id, created_at, executed_at, summary, result FROM migrations "
            + ("WHERE creator_id=? " if creator_id else "")
            + "ORDER BY id DESC LIMIT 30",
            (creator_id,) if creator_id else (),
        )
        return [_migration(r) for r in rows]

    @app.get("/api/migrations/{plan_id}")
    def get_migration(plan_id: int):
        row = ctx.db.one("SELECT * FROM migrations WHERE id=?", (plan_id,))
        if row is None:
            raise HTTPException(404, "No such plan")
        return _migration(row)

    @app.post("/api/migrations/{plan_id}/resolve")
    def resolve_item(plan_id: int, body: Resolve):
        from .library.migrate import resolve

        try:
            return resolve(ctx, plan_id, body.folder, body.post_id)
        except KeyError as e:
            raise _not_found(e) from None
        except RuntimeError as e:
            raise HTTPException(400, str(e)) from None

    @app.post("/api/migrations/{plan_id}/execute")
    def execute_plan(plan_id: int):
        row = ctx.db.one("SELECT creator_id, executed_at FROM migrations WHERE id=?", (plan_id,))
        if row is None:
            raise HTTPException(404, "No such plan")
        if row["executed_at"]:
            raise HTTPException(400, "This plan has already been executed")
        return {"job": runner.enqueue("migration", row["creator_id"], {"plan_id": plan_id})}

    # ---------------- local archive ----------------

    @app.get("/api/archive/roots")
    def archive_roots():
        return archive.list_roots(ctx)

    @app.post("/api/archive/roots")
    def add_archive_root(body: ArchiveRoot):
        try:
            return archive.add_root(ctx, body.path, body.label)
        except ValueError as e:
            raise HTTPException(400, str(e)) from None

    @app.patch("/api/archive/roots/{root_id}")
    def edit_archive_root(root_id: int, body: ArchiveRoot):
        try:
            return archive.update_root(ctx, root_id, body.path, body.label)
        except KeyError as e:
            raise _not_found(e) from None
        except ValueError as e:
            raise HTTPException(400, str(e)) from None

    @app.delete("/api/archive/roots/{root_id}")
    def delete_archive_root(root_id: int):
        try:
            archive.remove_root(ctx, root_id)
        except KeyError as e:
            raise _not_found(e) from None
        except ValueError as e:
            raise HTTPException(400, str(e)) from None
        return {"ok": True}

    @app.get("/api/archive/records")
    def archive_records(
        creator: Annotated[list[str] | None, Query()] = None, post: str | None = None
    ):
        if post and (not creator or len(creator) != 1):
            raise HTTPException(400, "Choose one account to look up a post")
        return archive.list_records(
            ctx,
            creator,
            [{"creator_id": creator[0], "post_id": post}] if post and creator else None,
        )

    @app.get("/api/archive/scans")
    def archive_scans():
        return _jobs(
            ctx.db.all("SELECT * FROM jobs WHERE kind='archive_scan' ORDER BY id DESC LIMIT 50")
        )

    @app.post("/api/archive/check")
    def check_archives(body: ArchiveCheck):
        try:
            return archive.list_records(
                ctx,
                post_keys=[
                    {"creator_id": post.creator_id, "post_id": post.post_id} for post in body.items
                ],
            )
        except ValueError as e:
            raise HTTPException(400, str(e)) from None

    @app.post("/api/archive/hash-checks")
    def queue_archive_hash(body: ArchiveCheck):
        posts: list[archive.PostKey] = [
            {"creator_id": item.creator_id, "post_id": item.post_id} for item in body.items
        ]
        try:
            archive._scope(None, posts)
        except ValueError as e:
            raise HTTPException(400, str(e)) from None
        return {"job": runner.enqueue("archive_hash", params={"posts": posts})}

    @app.get("/api/archive/hash-checks/{job_id}")
    def archive_hash_result(job_id: int):
        row = ctx.db.one("SELECT * FROM jobs WHERE id=? AND kind='archive_hash'", (job_id,))
        if row is None:
            raise HTTPException(404, "No such archive hash check")
        job = _jobs([row])[0]
        job["result"] = archive_hash.get_result(ctx, job_id) if row["status"] == "done" else None
        return job

    @app.post("/api/archive/scans")
    def queue_archive_scan(body: ArchiveScan):
        if body.rematch and not (body.posts or body.creator_ids):
            raise HTTPException(400, "Choose accounts or posts to rematch")
        roots = {row["id"] for row in archive.list_roots(ctx)}
        if not roots or (body.root_ids and not set(body.root_ids) <= roots):
            raise HTTPException(400, "Choose configured archive roots")
        return {"job": runner.enqueue("archive_scan", params=body.model_dump(exclude_none=True))}

    def archive_job(job_id: int):
        row = ctx.db.one("SELECT * FROM jobs WHERE id=? AND kind='archive_scan'", (job_id,))
        if row is None:
            raise HTTPException(404, "No such archive scan")
        return row

    @app.get("/api/archive/scans/{job_id}")
    def get_archive_scan(job_id: int):
        row = archive_job(job_id)
        job = _jobs([row])[0]
        job["preview"] = archive.get_preview(ctx, job_id) if row["status"] == "done" else None
        return job

    @app.post("/api/archive/scans/{job_id}/apply")
    def apply_archive_scan(job_id: int, body: ArchiveApply):
        if archive_job(job_id)["status"] != "done":
            raise HTTPException(409, "Wait for the scan to finish before saving matches")
        try:
            return archive.apply(
                ctx,
                job_id,
                [
                    {
                        "creator_id": item.creator_id,
                        "post_id": item.post_id,
                        "root_id": item.root_id,
                        "relative_path": item.relative_path,
                    }
                    for item in body.items
                ],
            )
        except ValueError as e:
            raise HTTPException(400, str(e)) from None

    @app.post("/api/archive/unlink")
    def unlink_archive_posts(body: ArchiveUnlink):
        items: list[archive.Unlink] = []
        for item in body.items:
            selection: archive.Unlink = {
                "creator_id": item.creator_id,
                "post_id": item.post_id,
                "revision": item.revision,
            }
            if item.path is not None:
                selection["path"] = item.path
            items.append(selection)
        try:
            return archive.unlink(ctx, items)
        except ValueError as e:
            raise HTTPException(400, str(e)) from None

    # ---------------- artists ----------------

    @app.get("/api/artists")
    def artist_list():
        return artists.list_artists(ctx)

    @app.post("/api/artists")
    def add_artist(body: NewArtist):
        try:
            return artists.create_artist(ctx, body.name, body.creator_ids)
        except KeyError as e:
            raise _not_found(e) from None
        except ValueError as e:
            raise HTTPException(400, str(e)) from None

    @app.get("/api/artists/{artist_id}")
    def get_artist(artist_id: int, service: str | None = None, limit: int = 100, offset: int = 0):
        try:
            return artists.artist_detail(ctx, artist_id, service, limit, offset)
        except KeyError as e:
            raise _not_found(e) from None
        except ValueError as e:
            raise HTTPException(400, str(e)) from None

    @app.put("/api/artists/{artist_id}/accounts/{creator_id}")
    def link_artist_account(artist_id: int, creator_id: str):
        try:
            return artists.link_account(ctx, artist_id, creator_id)
        except KeyError as e:
            raise _not_found(e) from None
        except ValueError as e:
            raise HTTPException(400, str(e)) from None

    @app.delete("/api/artists/{artist_id}/accounts/{creator_id}")
    def unlink_artist_account(artist_id: int, creator_id: str):
        try:
            return artists.unlink_account(ctx, artist_id, creator_id)
        except KeyError as e:
            raise _not_found(e) from None
        except ValueError as e:
            raise HTTPException(400, str(e)) from None

    # ---------------- thumbnails ----------------

    thumbs = Thumbs(ctx)

    @app.get("/api/thumbs/{cid}/{pid}")
    def thumb(cid: str, pid: str):
        path = thumbs.get(cid, pid)
        if path is None:
            return Response(status_code=404, headers={"Cache-Control": "no-cache"})
        cache = "no-cache" if path != thumbs.path(cid, pid) else "max-age=604800"
        return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": cache})

    # ---------------- static ----------------

    @app.get("/")
    def index():
        return FileResponse(STATIC / "index.html")

    @app.get("/index.html")
    def index_redirect():
        return RedirectResponse("./", status_code=308)

    app.mount("/", StaticFiles(directory=STATIC), name="static")
    return app
