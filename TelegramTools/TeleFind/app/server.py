import asyncio
import base64
import io
import os
from collections.abc import AsyncIterator, Awaitable, Callable
from pathlib import Path

from aiohttp import web
from telethon import TelegramClient

from .auth import BrowserLogin
from .config import DOWNLOADS, INDEX, ROOT, STATE
from .downloads import Downloads
from .media import stream
from .store import Store
from .telegram import Telegram, credentials, disconnect, save_account


class Server:
    def __init__(self, store: Store, downloads: Downloads, telegram: Telegram | None, mode: str):
        self.store = store
        self.downloads = downloads
        self.telegram = telegram
        self.mode = mode
        self.sync_task: asyncio.Task[None] | None = None
        self.notice = ""
        self.login = BrowserLogin()
        self.login_client: TelegramClient | None = None
        self.pump: asyncio.Task[None] | None = None

    def activate(self, client: TelegramClient, user_id: int) -> None:
        profile = str(user_id)
        store = Store(INDEX / profile / "messages.db", STATE / profile / "library.db")
        try:
            telegram = Telegram(client, store)
            downloads = Downloads(store, DOWNLOADS / profile, telegram)
            save_account(user_id)
        except BaseException:
            store.db.close()
            raise
        self.login_client = client
        self.store, self.telegram, self.downloads = store, telegram, downloads
        self.mode = "Connected"
        self.pump = asyncio.create_task(downloads.pump())

    async def sync(self, ids: list[str], limit: int) -> None:
        assert self.telegram
        failed = []
        for chat in ids:
            self.telegram.progress = f"Opening chat {chat}..."
            try:
                await self.telegram.sync(chat, limit)
            except Exception as e:
                failed.append(f"{chat} ({type(e).__name__})")
        self.notice = "Sync failed for " + ", ".join(failed) if failed else "Sync complete."

    def busy(self) -> bool:
        return bool(self.sync_task and not self.sync_task.done())

    async def dispatch(self, name: str, data: dict) -> dict:
        db = self.store.db
        key = str(data.get("key", ""))
        if name in ("login-phone", "login-code", "login-password", "login-resume", "login-cancel"):
            if self.mode != "Setup":
                raise ValueError("Sign-in is only available in an unconnected workspace.")
            return await self.login.process(name.removeprefix("login-"), data, self.activate)
        if name == "status":
            jobs = [dict(r) for r in db.execute("SELECT * FROM saved.jobs ORDER BY rowid DESC")]
            return {
                "mode": self.mode,
                "canSignIn": self.mode == "Setup" and credentials() is not None,
                "root": str(
                    self.downloads.root.relative_to(ROOT)
                    if self.downloads.root.is_relative_to(ROOT)
                    else self.downloads.root
                ),
                "busy": self.busy(),
                "notice": self.telegram.progress if self.busy() and self.telegram else self.notice,
                "jobs": jobs,
                "chats": [
                    dict(r)
                    for r in db.execute(
                        "SELECT id,title,kind,complete,blocked FROM chats ORDER BY rowid"
                    )
                ],
            }
        if name == "search":
            return self.store.search(data)
        if name == "select":
            return self.store.search(data, True)
        if name == "context":
            return {"rows": self.store.context(key)}
        if name == "star":
            self.store.item(key)
            with db:
                if data.get("value"):
                    db.execute("INSERT OR IGNORE INTO saved.stars VALUES(?)", (key,))
                else:
                    db.execute("DELETE FROM saved.stars WHERE key=?", (key,))
            return {}
        if name in ("plan", "enqueue"):
            if self.downloads.source is None:
                raise ValueError("Connect to Telegram to download files.")
            return self.downloads.plan(
                dict(data["picks"]), name == "enqueue", bool(data.get("group", True))
            )
        if name == "control":
            self.downloads.change(str(data["action"]), key)
            return {}
        if name == "folder":
            row = db.execute(
                "SELECT path FROM saved.jobs WHERE status='Completed' AND key=?", (key,)
            ).fetchone()
            if not row or not Path(row["path"]).is_file():
                raise ValueError("File is missing. Select it again to download.")
            if os.name == "nt":
                os.startfile(str(Path(row["path"]).parent))
            return {"path": row["path"]}
        if not self.telegram:
            raise ValueError("Connect a Telegram account first.")
        if name == "avatar":
            peer = str(data.get("peer", ""))
            if peer != "me" and not (
                db.execute("SELECT 1 FROM chats WHERE id=?", (peer,)).fetchone()
                or db.execute("SELECT 1 FROM messages WHERE sender=? LIMIT 1", (peer,)).fetchone()
            ):
                raise ValueError("Unknown profile.")
            photo = io.BytesIO()
            try:
                await self.telegram.client.download_profile_photo(
                    "me" if peer == "me" else int(peer), file=photo, download_big=False
                )
            except ValueError:
                return {"image": ""}
            return {"image": base64.b64encode(photo.getvalue()).decode("ascii")}
        if name == "thumbnails":
            keys = data.get("keys")
            if not isinstance(keys, list) or len(keys) > 40:
                raise ValueError("Choose up to 40 items.")
            return await self.telegram.thumbnails(keys)
        if name == "dialogs":
            return {"chats": await self.telegram.dialogs()}
        if name == "sync":
            if self.busy():
                raise ValueError("A sync is already running.")
            ids = list(dict.fromkeys(str(int(i)) for i in data["ids"]))
            limit = int(data["limit"])
            if not ids or limit not in (500, 5000, 0, -1):
                raise ValueError("Choose at least one chat and a history range.")
            self.sync_task = asyncio.create_task(self.sync(ids, limit))
            return {}
        if name == "stop-sync" and self.sync_task:
            self.sync_task.cancel()
            await asyncio.gather(self.sync_task, return_exceptions=True)
            self.notice = "Sync stopped. Indexed messages are still available."
            return {}
        raise ValueError("Unknown action.")

    async def api(self, request: web.Request) -> web.Response:
        try:
            data = await request.json()
            if not isinstance(data, dict):
                raise ValueError("Invalid request.")
            result = await self.dispatch(request.match_info["action"], data)
            return web.json_response(result)
        except ValueError as e:
            return web.json_response({"error": str(e)}, status=400)
        except TypeError, KeyError, OverflowError:
            return web.json_response({"error": "Invalid request."}, status=400)
        except Exception as e:
            return web.json_response({"error": f"Request failed ({type(e).__name__})."}, status=500)

    async def lifecycle(self, app: web.Application) -> AsyncIterator[None]:
        if self.downloads.source:
            self.pump = asyncio.create_task(self.downloads.pump())
        try:
            yield
        finally:
            tasks = [task for task in (self.pump, self.sync_task) if task]
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            await self.login.close()
            if self.login_client:
                try:
                    await disconnect(self.login_client)
                finally:
                    self.store.db.close()

    def application(self, port: int) -> web.Application:
        @web.middleware
        async def guard(
            request: web.Request, handler: Callable[[web.Request], Awaitable[web.StreamResponse]]
        ) -> web.StreamResponse:
            if request.host not in {f"127.0.0.1:{port}", f"localhost:{port}"}:
                raise web.HTTPForbidden()
            if request.method == "POST" and (
                request.headers.get("X-TeleFind") != "1"
                or request.headers.get("Origin", f"http://{request.host}")
                != f"http://{request.host}"
            ):
                raise web.HTTPForbidden()
            response = await handler(request)
            response.headers.update(
                {
                    "Cache-Control": "no-store",
                    "X-Content-Type-Options": "nosniff",
                    "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'",
                }
            )
            return response

        async def index(request: web.Request) -> web.FileResponse:
            return web.FileResponse(ROOT / "web/index.html")

        app = web.Application(middlewares=[guard], client_max_size=32 * 1024**2)
        app.cleanup_ctx.append(self.lifecycle)

        async def media(request: web.Request) -> web.StreamResponse:
            return await stream(request, self.downloads)

        app.router.add_get("/media/{key}/{identity}", media)
        app.router.add_post("/api/{action}", self.api)
        app.router.add_get("/", index)
        app.router.add_static("/", ROOT / "web")
        return app
