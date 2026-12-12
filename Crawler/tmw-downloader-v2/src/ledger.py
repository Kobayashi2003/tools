"""What has actually landed on disk, job by job.

The tick beside a recommendation says "I have this one". That claim is only
worth anything if it can be checked, so what is recorded is not a flag but the
files themselves -- where they went, how big they were, and when. It is what
lets the page say *where* a book is rather than only that it was fetched once,
and what makes a second run skip a file already on disk instead of asking the
bot for another claim.

Kept beside the downloads rather than in the state file: it describes a folder,
and moving the folder should move its record with it.
"""

import hashlib
import json
import os
import tempfile
import threading
from datetime import UTC, datetime
from pathlib import Path


def fingerprint(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def intact(file: dict) -> bool:
    try:
        path = Path(file["path"])
        return path.is_file() and path.stat().st_size == file["size"]
    except OSError, KeyError:
        return False


class Ledger:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.lock = threading.RLock()
        self.jobs: dict[str, dict] = {}
        self.books: dict[str, dict] = {}
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except json.JSONDecodeError, OSError:
            return
        self.jobs = {str(k): v for k, v in (data.get("jobs") or {}).items()}
        self.books.clear()
        for entry in self.jobs.values():
            for file in entry.get("files", []):
                key = file.get("book_id")
                if key and file.get("sha256"):
                    before = self.books.get(key, {})
                    if file.get("at", "") >= before.get("at", ""):
                        self.books[key] = file

    def save(self) -> None:
        with self.lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            handle, temp = tempfile.mkstemp(dir=str(self.path.parent), suffix=".tmp")
            try:
                with os.fdopen(handle, "w", encoding="utf-8") as file:
                    json.dump({"version": 1, "jobs": self.jobs}, file, ensure_ascii=False, indent=1)
                os.replace(temp, self.path)
            except BaseException:
                Path(temp).unlink(missing_ok=True)
                raise

    def listing(self, job: str, title: str, folder: Path, books: dict[str, int]) -> None:
        """Keep share membership separate from the files this job wrote."""
        with self.lock:
            entry = self.jobs.setdefault(
                str(job), {"title": title, "dir": str(folder), "files": []}
            )
            if entry.get("books") != books:
                entry["books"] = books
                self.save()

    def record(self, job: str, title: str, folder: Path, file: dict) -> None:
        with self.lock:
            entry = self.jobs.setdefault(str(job), {"files": []})
            entry["title"] = title or entry.get("title", "")
            entry["dir"] = str(folder)
            entry["at"] = datetime.now(UTC).isoformat()
            old = entry["files"]
            entry["files"] = [f for f in old if f.get("book_id") != file["book_id"]] + [file]
            self.books[file["book_id"]] = file
            self.save()

    def get(self, job: str) -> dict | None:
        return self.jobs.get(str(job))

    def book(self, book_id: str, size: int = 0, *, verify: bool = False) -> dict | None:
        with self.lock:
            file = self.books.get(book_id)
        if not file or (size and file["size"] != size) or not intact(file):
            return None
        try:
            path = Path(file["path"])
            if (verify or path.stat().st_mtime_ns != file.get("mtime_ns")) and fingerprint(
                path
            ) != file["sha256"]:
                return None
        except OSError:
            return None
        return file

    def same_content(self, job: str, size: int, digest: str) -> Path | None:
        """Verify matching bytes, including legacy files from this share."""
        with self.lock:
            candidates = [f for f in self.books.values() if f.get("sha256") == digest]
            candidates.extend(
                f for f in (self.get(job) or {}).get("files", []) if not f.get("book_id")
            )
        for file in candidates:
            if file.get("size") == size and intact(file):
                path = Path(file["path"])
                try:
                    if fingerprint(path) == digest:
                        return path
                except OSError:
                    continue
        return None

    def summary(self, job: str) -> dict | None:
        with self.lock:
            entry = self.get(job)
            if not entry:
                return None
            books = entry.get("books")
            if books:
                local = [file for key, size in books.items() if (file := self.book(key, size))]
                directory = entry["dir"]
                if local:
                    try:
                        directory = os.path.commonpath(
                            [str(Path(file["path"]).parent) for file in local]
                        )
                    except ValueError:
                        directory = str(self.path.parent)
                return {
                    "dir": directory,
                    "n": len(local),
                    "total": len(books),
                    "complete": len(local) == len(books),
                }
            files = entry.get("files", [])
            if not files:
                return None
            count = sum(intact(file) for file in files)
            return {
                "dir": entry["dir"],
                "n": count,
                "total": len(files),
                "complete": bool(entry.get("complete") and count == len(files)),
            }

    def held(self, job: str) -> bool:
        """Whether every file recorded for this job is still where it was."""
        return bool((self.summary(job) or {}).get("complete"))

    def __contains__(self, job) -> bool:
        return str(job) in self.jobs
