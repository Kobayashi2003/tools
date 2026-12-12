import asyncio
from collections.abc import AsyncGenerator, Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

import pytest
from aiohttp.test_utils import TestClient, TestServer
from telethon import TelegramClient
from telethon.tl import types

from app.demo import Demo, seed
from app.downloads import Downloads, filename
from app.server import Server
from app.store import Item, Store
from app.telegram import BLOCK, Telegram, record


@pytest.fixture
def store(tmp_path: Path) -> Iterator[Store]:
    db = Store(tmp_path / "index.db", tmp_path / "state.db")
    try:
        yield db
    finally:
        db.db.close()


def message(mid: int, body: str = "Test", chat: str = "1") -> Item:
    return Item(
        key=f"{chat}:{mid}",
        chat=chat,
        mid=mid,
        sent=mid,
        author="Sam",
        sender="123",
        body=body,
        link="",
        file="",
        size=0,
        media="",
        locked=0,
        url="",
    )


def test_unicode_and_matching(store: Store) -> None:
    store.chat("1", "Travel", "Group")
    note = message(1, "\u4eac\u90fd\u8d4f\u67ab\u653b\u7565")
    note["file"] = "Guide_01.PDF"
    store.save([note, message(2, "Guide other"), message(3, "100% literal")])

    def hits(text: str, mode: str = "All") -> int:
        return store.search({"q": text, "mode": mode})["counts"]["All"]

    assert hits("\u4eac") == hits("\u4eac\u90fd") == hits("\u4eac\u90fd\u8d4f") == 1
    assert hits("\u4eac\u90fd guide") == 1
    assert hits("\u4eac\u90fd guide", "Phrase") == 0
    assert hits("\u4eac\u90fd guide", "Any") == 2
    assert hits("\uff27uide") == 2
    assert hits("100%") == hits("guide_01.pdf") == 1
    assert hits('a"bc') == 0
    note["body"] = "Edited"
    store.save([note])
    assert hits("\u4eac\u90fd\u8d4f") == 0
    assert hits("Edited") == 1


def test_context_does_not_mix_chats(store: Store) -> None:
    for chat in ("1", "2"):
        store.chat(chat, "Same name", "Group")
        store.save([message(i, chat=chat) for i in range(60)])
    data = store.context("2:30")
    assert [m["mid"] for m in data] == list(range(10, 50))
    assert {m["chat"] for m in data} == {"2"}
    with pytest.raises(ValueError):
        store.context("2:90")


def test_continuous_search_and_snapshot(store: Store, tmp_path: Path) -> None:
    seed(store)
    query = {"chat": "1", "tab": "Files", "limit": 10}
    assert len(store.search(query)["rows"]) == 10
    more = store.search({**query, "offset": 10})["rows"]
    assert len(more) == 9
    combined = store.search(query)["rows"] + more
    assert combined == store.search({**query, "limit": 100})["rows"]
    keys = store.search(query, True)["keys"]
    assert len(keys) == 18
    assert store.search({"q": "Kyoto", "ext": "zip"})["counts"]["All"] == 4
    assert (
        store.search({"q": "Kyoto", "author": "Kai", "start": "2026-12-12"})["counts"]["All"] == 1
    )
    queue = Downloads(store, tmp_path / "out", Demo())
    picks = {k: m for k, _, m in keys}
    assert queue.plan(picks)["count"] == 18
    store.db.execute("UPDATE messages SET locked=1 WHERE key=?", (keys[0][0],))
    assert queue.plan(picks, True)["count"] == 17
    assert queue.plan(picks, True)["count"] == 0
    queue.change("pause", "")
    assert (
        store.db.execute("SELECT count(*) FROM saved.jobs WHERE status='Paused'").fetchone()[0]
        == 17
    )


class Source:
    calls: list[int]

    def __init__(self) -> None:
        self.calls = []

    async def chunks(self, item: dict, offset: int) -> AsyncGenerator[bytes]:
        self.calls.append(offset)
        yield (b"a" * BLOCK + b"end")[offset:]


async def test_resume_collision_and_missing_file(store: Store, tmp_path: Path) -> None:
    source = Source()
    downloads = Downloads(store, tmp_path, source)
    store.chat("1", "../../CON", "Group")
    row = message(1)
    row.update(file="same.txt", media="10", size=BLOCK + 3)
    store.save([row])
    picks = {"1:1": "10"}
    downloads.plan(picks, True, False)
    j = dict(store.db.execute("SELECT * FROM saved.jobs").fetchone())
    downloads.partial(j).write_bytes(b"a" * BLOCK + b"b")
    original = tmp_path / "same.txt"
    original.write_bytes(b"existing")
    await downloads.run_one(j)
    assert source.calls == [BLOCK]
    assert original.read_bytes() == b"existing"
    result = tmp_path / "same (1).txt"
    assert result.read_bytes() == b"a" * BLOCK + b"end"
    assert downloads.plan(picks)["count"] == 0
    result.unlink()
    assert downloads.plan(picks)["count"] == 1


@pytest.mark.parametrize("name", ["../a", r"..\a", "a:b", "CON.txt", "...", "NUL"])
def test_unsafe_names(name: str) -> None:
    assert filename(name) not in (name, ".", "..", "")
    assert Path(filename(name)).name == filename(name)


class FakeHistory:
    def __init__(self) -> None:
        self.messages = {i: f"Record {i}" for i in range(1, 9)}

    async def get_entity(self, chat: int) -> types.User:
        return types.User(id=chat, first_name="Sam")

    async def iter_messages(
        self, chat: int, limit: float, offset_id: int, min_id: int
    ) -> AsyncGenerator[types.Message]:
        for mid in sorted(self.messages, reverse=True):
            if mid <= min_id or (offset_id and mid >= offset_id):
                continue
            if limit <= 0:
                break
            yield types.Message(
                id=mid,
                peer_id=types.PeerUser(chat),
                date=datetime.now(UTC),
                message=self.messages[mid],
            )
            limit -= 1


async def test_sync_continuation_and_rebuild(store: Store) -> None:
    fake = FakeHistory()
    source = Telegram(cast(TelegramClient, fake), store)
    await source.sync("1", 3)
    assert store.search({})["counts"]["All"] == 3
    fake.messages[9] = "Record 9"
    await source.sync("1", 3)
    assert store.search({})["counts"]["All"] == 7
    await source.sync("1", 0)
    assert store.search({})["counts"]["All"] == 9
    fake.messages.pop(5)
    fake.messages[1] = "Changed"
    await source.sync("1", -1)
    assert store.search({})["counts"]["All"] == 8
    assert store.item("1:1")["body"] == "Changed"
    assert not store.search({"q": "Record 5"})["rows"]


def test_telegram_document() -> None:
    doc = types.Document(
        id=9007199254740993,
        access_hash=0,
        file_reference=b"",
        date=datetime.now(UTC),
        mime_type="text/plain",
        size=10,
        dc_id=1,
        attributes=[types.DocumentAttributeFilename("sample.txt")],
    )
    msg = types.Message(
        id=50,
        peer_id=types.PeerChannel(1),
        date=datetime.now(UTC),
        message="A caption",
        media=types.MessageMediaDocument(document=doc),
    )
    item = record("-1000000000001", object(), msg)
    assert item["file"] == "sample.txt"
    assert item["media"] == "9007199254740993"
    assert item["size"] == 10


async def test_local_api(store: Store, tmp_path: Path) -> None:
    seed(store)
    app = Server(store, Downloads(store, tmp_path, Demo()), None, "Demo").application(21002)
    headers = {"X-TeleFind": "1"}
    async with TestClient(TestServer(app, host="127.0.0.1", port=21002)) as client:
        assert (await client.post("/api/status", json={})).status == 403
        assert (
            await client.post(
                "/api/status", headers={**headers, "Origin": "https://example.org"}, json={}
            )
        ).status == 403
        response = await client.post("/api/search", json={"q": "Kyoto"}, headers=headers)
        data = await response.json()
        assert data["counts"] == {"All": 15, "Messages": 5, "Links": 3, "Files": 7}
        key = data["rows"][0]["key"]
        await client.post("/api/star", json={"key": key, "value": True}, headers=headers)
        saved = await client.post("/api/search", json={"stars": True}, headers=headers)
        assert (await saved.json())["counts"]["All"] == 1
        await asyncio.sleep(0)


async def test_media_access_and_byte_ranges(store: Store, tmp_path: Path) -> None:
    source = Source()
    store.chat("1", "Travel", "Group")
    item = message(1)
    item.update(file="clip.mp4", media="5", size=BLOCK + 3)
    store.save([item])
    app = Server(store, Downloads(store, tmp_path, source), None, "Demo").application(21002)
    url = "/media/1%3A1/5"
    async with TestClient(TestServer(app, host="127.0.0.1", port=21002)) as client:
        head = await client.head(url)
        assert head.content_type == "video/mp4"
        assert head.content_length == BLOCK + 3
        assert head.headers["Accept-Ranges"] == "bytes"
        assert (await client.get(url + "9")).status == 404
        assert (await client.get(url, headers={"Sec-Fetch-Site": "cross-site"})).status == 403
        for bad in ("bytes=-0", "bytes=20-1", "bytes=1-3,5-9", f"bytes={BLOCK + 3}-"):
            res = await client.get(url, headers={"Range": bad})
            assert res.status == 416 and res.headers["Content-Range"] == f"bytes */{BLOCK + 3}"
        assert source.calls == []
        for interval, expected in [
            ("-2", b"nd"),
            (f"{BLOCK}-", b"end"),
            (f"{BLOCK - 1}-{BLOCK + 1}", b"aen"),
            ("1-4", b"aaaa"),
        ]:
            res = await client.get(url, headers={"Range": f"bytes={interval}"})
            assert res.status == 206 and await res.read() == expected
            assert res.headers["Content-Range"].endswith(f"/{BLOCK + 3}")
            assert "no-store" in res.headers["Cache-Control"]
        assert source.calls == [BLOCK, BLOCK, 0, 0]
        res = await client.get(url)
        assert res.status == 200 and await res.read() == b"a" * BLOCK + b"end"
        item.update(file="file.html")
        store.save([item])
        assert (await client.get(url)).status == 404
        item.update(file="image.jpg", locked=1)
        store.save([item])
        assert (await client.get(url)).status == 403
        item.update(locked=0)
        store.save([item])
        store.chat("1", "Travel", "Group", blocked=True)
        assert (await client.get(url)).status == 403
