import asyncio
import base64
import inspect
import os
import re
from collections.abc import AsyncGenerator
from typing import Protocol

from telethon import TelegramClient, utils
from telethon.client.telegrambaseclient import DEFAULT_IPV4_IP
from telethon.sessions import SQLiteSession
from telethon.tl import types

from .config import STATE, proxy
from .store import Item, Store

BLOCK = 512 * 1024


def credentials() -> tuple[int, str] | None:
    api_id = os.getenv("TELEGRAM_API_ID", "").strip()
    api_hash = os.getenv("TELEGRAM_API_HASH", "").strip()
    if re.fullmatch(r"[0-9]{1,10}", api_id) and 0 < int(api_id) < 2**31 and api_hash:
        return int(api_id), api_hash
    return None


def client_for_account() -> TelegramClient:
    pair = credentials()
    if pair is None:
        raise ValueError(
            "Set TELEGRAM_API_ID and TELEGRAM_API_HASH in .env, then restart TeleFind."
        )
    api_id, api_hash = pair
    STATE.mkdir(parents=True, exist_ok=True)
    session = SQLiteSession(str(STATE / "telegram"))
    client = TelegramClient(
        session,
        api_id,
        api_hash,
        connection_retries=2,
        request_retries=2,
        receive_updates=False,
        device_model="TeleFind",
    )
    route = proxy(session.server_address or DEFAULT_IPV4_IP)
    if route:
        client.set_proxy(route)
    return client


async def disconnect(client: TelegramClient) -> None:
    closing = client.disconnect()
    if inspect.isawaitable(closing):
        await closing


async def login() -> None:
    client = client_for_account()
    try:
        starting = client.start()
        if inspect.isawaitable(starting):
            await starting
        user = await client.get_me()
        if not isinstance(user, types.User) or user.bot:
            raise ValueError("Sign in with a personal Telegram account.")
        save_account(user.id)
        print("Session saved. Run the server to choose chats.")
    finally:
        await disconnect(client)


def save_account(user_id: int) -> None:
    target = STATE / "account"
    pending = target.with_suffix(".tmp")
    pending.write_text(str(user_id), encoding="ascii")
    pending.replace(target)


def record(chat: str, entity: object, message: object) -> Item:
    date = getattr(message, "date", None)
    mid = int(getattr(message, "id", 0))
    sender = str(getattr(message, "sender_id", None) or chat)
    author = (
        utils.get_display_name(getattr(message, "sender", None))
        or getattr(message, "post_author", None)
        or sender
    )
    body = getattr(message, "message", None) or ""
    urls = re.findall(r"https?://[^\s<>]+", body)
    urls.extend(
        e.url
        for e in getattr(message, "entities", None) or []
        if isinstance(e, types.MessageEntityTextUrl)
    )
    media = getattr(message, "media", None)
    info = getattr(message, "file", None)
    name, identity, size = "", "", 0
    if (
        info
        and isinstance(media, (types.MessageMediaDocument, types.MessageMediaPhoto))
        and not getattr(media, "ttl_seconds", None)
    ):
        identity = str(info.media.id)
        name = info.name or f"attachment-{mid}{info.ext or '.bin'}"
        size = int(info.size or 0)
    url = ""
    if isinstance(entity, types.Channel):
        public = entity.username
        if not public or re.fullmatch("[A-Za-z0-9_]+", public):
            base = public or f"c/{entity.id}"
            reply = getattr(message, "reply_to", None)
            thread = getattr(reply, "reply_to_top_id", None) or getattr(
                reply, "reply_to_msg_id", None
            )
            segment = f"{thread}/" if thread and getattr(reply, "forum_topic", False) else ""
            url = f"https://t.me/{base}/{segment}{mid}"
    return Item(
        key=f"{chat}:{mid}",
        chat=chat,
        mid=mid,
        sent=int(date.timestamp()) if date else 0,
        sender=sender,
        author=author,
        body=body,
        link="\n".join(dict.fromkeys(urls)),
        file=name,
        size=size,
        media=identity,
        locked=int(bool(getattr(message, "noforwards", False))),
        url=url,
    )


class Source(Protocol):
    def chunks(self, item: dict, offset: int) -> AsyncGenerator[bytes]: ...


class Telegram:
    def __init__(self, client: TelegramClient, store: Store):
        self.client = client
        self.store = store
        self.progress = ""

    async def dialogs(self) -> list[dict]:
        chats = []
        async for d in self.client.iter_dialogs():
            chats.append(
                {
                    "id": str(d.id),
                    "title": d.name or str(d.id),
                    "kind": "Group" if d.is_group else "Channel" if d.is_channel else "Private",
                }
            )
        return chats

    async def thumbnails(self, keys: list[str]) -> dict[str, str]:
        """Read embedded thumbnails in one message lookup per visible chat."""
        groups: dict[str, dict[int, dict]] = {}
        for key in keys:
            item = dict(self.store.item(key))
            if item["media"] and not item["locked"] and not item["blocked"]:
                groups.setdefault(item["chat"], {})[item["mid"]] = item
        images: dict[str, str] = {}
        for chat, items in groups.items():
            entity = await self.client.get_entity(int(chat))
            if getattr(entity, "noforwards", False):
                continue
            async for msg in self.client.iter_messages(int(chat), ids=list(items)):
                if not msg or str(getattr(msg, "chat_id", None)) != chat:
                    continue
                fresh = record(chat, entity, msg)
                if fresh["locked"] or fresh["media"] != items[fresh["mid"]]["media"]:
                    continue
                media = getattr(msg, "document", None) or getattr(msg, "photo", None)
                sizes = getattr(media, "thumbs", None) or getattr(media, "sizes", None) or []
                for thumb in sizes:
                    if isinstance(thumb, types.PhotoStrippedSize) and len(thumb.bytes) > 3:
                        data = utils.stripped_photo_to_jpg(thumb.bytes)
                        images[fresh["key"]] = base64.b64encode(data).decode("ascii")
                        break
        return images

    async def sync(self, chat: str, limit: int) -> None:
        entity = await self.client.get_entity(int(chat))
        title = utils.get_display_name(entity) or chat
        kind = (
            "Private"
            if isinstance(entity, types.User)
            else "Channel"
            if getattr(entity, "broadcast", False)
            else "Group"
        )
        self.store.chat(chat, title, kind, bool(getattr(entity, "noforwards", False)))
        db = self.store.db
        state = db.execute("SELECT * FROM chats WHERE id=?", (chat,)).fetchone()
        total = 0

        async def read(offset: int, minimum: int, budget: int, backfill: bool) -> int:
            nonlocal total
            batch: list[Item] = []
            count = 0

            def flush() -> None:
                if not batch:
                    return
                self.store.save(batch)
                if backfill:
                    with db:
                        db.execute(
                            "UPDATE chats SET oldest=?,synced=MAX(synced,?) WHERE id=?",
                            (batch[-1]["mid"], batch[0]["mid"], chat),
                        )
                batch.clear()

            async for msg in self.client.iter_messages(
                int(chat), limit=budget or float("inf"), offset_id=offset, min_id=minimum
            ):
                if not msg or not getattr(msg, "date", None):
                    continue
                batch.append(record(chat, entity, msg))
                count += 1
                total += 1
                if len(batch) >= 100:
                    flush()
                    self.progress = f"{title} · {total:,} messages"
                    await asyncio.sleep(0)
            flush()
            return count

        if limit == -1:
            # A re-scan removes stale messages only after the entire history was read.
            db.execute("CREATE TEMP TABLE IF NOT EXISTS seen(mid INTEGER PRIMARY KEY)")
            db.execute("DELETE FROM seen")
            db.execute(
                "CREATE TEMP TRIGGER track_new AFTER INSERT ON messages BEGIN INSERT OR IGNORE INTO seen VALUES(new.mid); END"
            )
            db.execute(
                "CREATE TEMP TRIGGER track_edit AFTER UPDATE ON messages BEGIN INSERT OR IGNORE INTO seen VALUES(new.mid); END"
            )
            try:
                await read(0, 0, 0, False)
                with db:
                    db.execute(
                        "DELETE FROM messages WHERE chat=? AND mid NOT IN (SELECT mid FROM seen)",
                        (chat,),
                    )
                    db.execute("UPDATE chats SET complete=1,oldest=0 WHERE id=?", (chat,))
            finally:
                db.executescript(
                    "DROP TRIGGER track_new; DROP TRIGGER track_edit; DROP TABLE seen;"
                )
        else:
            if state["oldest"] or state["complete"]:
                # Advance the refresh cursor only after a complete pass, including retries.
                await read(0, state["synced"], 0, False)
            if not state["complete"]:
                count = await read(state["oldest"], 0, limit, True)
                if not limit or count < limit:
                    with db:
                        db.execute("UPDATE chats SET complete=1 WHERE id=?", (chat,))
        with db:
            db.execute(
                "UPDATE chats SET synced=COALESCE((SELECT max(mid) FROM messages WHERE chat=?),0) WHERE id=?",
                (chat, chat),
            )
        self.progress = f"{title} · {total:,} messages processed"

    async def chunks(self, item: dict, offset: int) -> AsyncGenerator[bytes]:
        entity = await self.client.get_entity(int(item["chat"]))
        msg = await self.client.get_messages(entity, ids=item["mid"])
        if not msg or str(getattr(msg, "chat_id", None)) != item["chat"]:
            raise ValueError("The original message is unavailable.")
        fresh = record(item["chat"], entity, msg)
        if fresh["locked"] or getattr(entity, "noforwards", False):
            raise ValueError("Saving is restricted in this chat.")
        if fresh["media"] != item["media"] or fresh["size"] != item["size"]:
            raise ValueError("The attachment changed. Re-scan this chat.")
        media = getattr(msg, "media", None)
        if not isinstance(media, (types.MessageMediaPhoto, types.MessageMediaDocument)):
            raise ValueError("The attachment is no longer available.")
        stream = self.client.iter_download(media, offset=offset, request_size=BLOCK)
        try:
            async for part in stream:
                yield bytes(part)
        finally:
            await stream.close()
