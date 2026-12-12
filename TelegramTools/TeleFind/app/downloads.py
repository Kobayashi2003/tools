import asyncio
import hashlib
import os
import re
import shutil
from contextlib import aclosing
from pathlib import Path

from telethon.errors import FloodWaitError

from .store import Store
from .telegram import BLOCK, Source


def filename(value: str) -> str:
    clean = (
        re.sub(r'[\x00-\x1f<>:"/\\|?*\u202a-\u202e\u2066-\u2069]', "_", value).strip(" .")
        or "attachment"
    )
    if re.fullmatch(r"(?i)(con|nul|aux|prn|com[0-9]|lpt[0-9])", clean.split(".")[0].rstrip()):
        clean = "_" + clean
    if len(clean) > 140:
        clean = clean[:120] + Path(clean).suffix[:20]
    return clean


class Downloads:
    def __init__(self, store: Store, root: Path, source: Source | None):
        self.store = store
        self.db = store.db
        self.root = root.resolve()
        self.source = source
        self.running: dict[str, asyncio.Task[None]] = {}
        with self.db:
            self.db.execute("UPDATE saved.jobs SET status='Queued' WHERE status='Downloading'")

    def plan(self, picks: dict[str, str], commit: bool = False, by_chat: bool = True) -> dict:
        entries = []
        size = 0
        skipped = 0
        with self.db:
            for key, media in picks.items():
                r = self.store.item(key)
                if not r["file"] or r["blocked"] or r["locked"] or media != r["media"]:
                    skipped += 1
                    continue
                old = self.db.execute("SELECT * FROM saved.jobs WHERE key=?", (key,)).fetchone()
                if old and (
                    old["media"] == media or old["status"] in ("Downloading", "Paused", "Queued")
                ):
                    if old["status"] != "Completed" or Path(old["path"]).is_file():
                        skipped += 1
                        continue
                size += r["size"]
                entries.append({"file": r["file"], "size": r["size"]})
                if commit:
                    folder = filename(r["title"]) if by_chat else ""
                    self.db.execute(
                        """INSERT OR REPLACE INTO saved.jobs(key,file,title,size,media,folder)
                    VALUES(?,?,?,?,?,?)""",
                        (key, r["file"], r["title"], r["size"], media, folder),
                    )
        return {"count": len(entries), "skipped": skipped, "size": size, "entries": entries[:50]}

    def change(self, action: str, key: str) -> None:
        transitions = {
            "pause": ("Paused", ("Queued", "Downloading")),
            "resume": ("Queued", ("Paused", "Failed", "Canceled")),
            "cancel": ("Canceled", ("Paused", "Queued", "Downloading", "Failed")),
        }
        if action not in transitions:
            raise ValueError("Unknown queue command.")
        state, allowed = transitions[action]
        if not key and action == "resume":
            allowed = ("Paused",)
        if not key and action == "cancel":
            raise ValueError("Choose a download to cancel.")
        with self.db:
            marks = ",".join("?" for _ in allowed)
            self.db.execute(
                f"""UPDATE saved.jobs SET status=?,error='' WHERE status IN ({marks})
            AND (key=? OR ?='')""",
                (state, *allowed, key, key),
            )
        for k, task in self.running.items():
            if (not key or key == k) and action != "resume":
                task.cancel()
        if action == "cancel":
            job = self.db.execute(
                "SELECT * FROM saved.jobs WHERE key=? AND status='Canceled'", (key,)
            ).fetchone()
            if job and key not in self.running:
                self.partial(dict(job)).unlink(missing_ok=True)

    def partial(self, job: dict) -> Path:
        folder = self.root / job["folder"]
        if not folder.resolve().is_relative_to(self.root):
            raise ValueError("Destination is outside the download directory.")
        token = hashlib.sha256((job["key"] + "-" + job["media"]).encode()).hexdigest()[:24]
        return folder / f".telefind-{token}.part"

    def update(self, key: str, status: str, error: str = "") -> None:
        with self.db:
            self.db.execute(
                "UPDATE saved.jobs SET status=?,error=? WHERE key=?", (status, error, key)
            )

    async def transfer(self, j: dict) -> None:
        assert self.source is not None
        item = dict(self.store.item(j["key"]))
        if item["media"] != j["media"] or item["locked"] or item["blocked"]:
            raise ValueError("Attachment changed or saving is restricted.")
        temp = self.partial(j)
        temp.parent.mkdir(parents=True, exist_ok=True)
        if temp.is_symlink():
            raise ValueError("Unsafe partial file.")
        offset = temp.stat().st_size if temp.exists() else 0
        offset = offset // BLOCK * BLOCK
        if j["size"] and offset >= j["size"]:
            offset = max(0, offset - BLOCK)
        if shutil.disk_usage(temp.parent).free < j["size"] - offset:
            raise ValueError("Insufficient disk space.")
        with temp.open("r+b" if temp.exists() else "xb") as f:
            f.seek(offset)
            f.truncate()
            async with aclosing(self.source.chunks(item, offset)) as chunks:
                async for part in chunks:
                    if j["size"] and f.tell() + len(part) > j["size"]:
                        raise ValueError("Unexpected attachment length.")
                    f.write(part)
                    with self.db:
                        self.db.execute(
                            "UPDATE saved.jobs SET done=? WHERE key=?", (f.tell(), j["key"])
                        )
            size = f.tell()
        if j["size"] and size != j["size"]:
            raise ValueError("Incomplete file. Retry to resume.")
        target = temp.with_name(filename(j["file"]))
        for n in range(10000):
            path = target if not n else target.with_name(f"{target.stem} ({n}){target.suffix}")
            try:
                # Publish a complete file atomically without replacing an existing name.
                if os.name == "nt":
                    temp.rename(path)
                else:
                    os.link(temp, path)
                    temp.unlink()
                break
            except FileExistsError:
                continue
        else:
            raise ValueError("Too many files with this name.")
        with self.db:
            self.db.execute(
                "UPDATE saved.jobs SET status='Completed',error='',path=?,done=? WHERE key=?",
                (str(path), size, j["key"]),
            )

    async def run_one(self, job: dict) -> None:
        key = job["key"]
        try:
            for attempt in range(3):
                try:
                    await self.transfer(job)
                    return
                except FloodWaitError as e:
                    if attempt == 2:
                        raise
                    self.update(key, "Downloading", f"Telegram requested a {e.seconds}s wait.")
                    await asyncio.sleep(e.seconds)
                except ConnectionError, TimeoutError:
                    if attempt == 2:
                        raise
                    await asyncio.sleep(2**attempt)
        except asyncio.CancelledError:
            row = self.db.execute("SELECT status FROM saved.jobs WHERE key=?", (key,)).fetchone()
            if row["status"] == "Canceled":
                self.partial(job).unlink(missing_ok=True)
            raise
        except Exception as e:
            self.update(key, "Failed", str(e) if isinstance(e, ValueError) else type(e).__name__)

    async def pump(self) -> None:
        if not self.source:
            return
        try:
            while True:
                for key, task in list(self.running.items()):
                    if task.done():
                        if not task.cancelled():
                            task.result()
                        del self.running[key]
                for row in self.db.execute(
                    "SELECT * FROM saved.jobs WHERE status='Queued' ORDER BY rowid LIMIT 3"
                ).fetchall():
                    key = row["key"]
                    if len(self.running) < 3 and key not in self.running:
                        self.update(key, "Downloading")
                        self.running[key] = asyncio.create_task(self.run_one(dict(row)))
                await asyncio.sleep(0.25)
        finally:
            for task in self.running.values():
                task.cancel()
            await asyncio.gather(*self.running.values(), return_exceptions=True)
