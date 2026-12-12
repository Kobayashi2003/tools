"""Download one recommendation at a time, requesting URLs as each file is reached."""

import hashlib
import os
import re
import threading
import time
import unicodedata
from collections import deque
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from zipfile import is_zipfile

import requests

from .config import USER_AGENT, Config
from .hosted import Archive, Claim, QuotaExhausted, RemoteFile, ShareExpired
from .ledger import Ledger, fingerprint
from .models import human_size
from .proxy import apply_to_session

CHUNK = 256 * 1024
# Windows keeps a short list of characters a name may not contain, and a name
# may not end in a dot or a space either.
FORBIDDEN = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
RESERVED = {"con", "prn", "aux", "nul", "com1", "com2", "com3", "com4", "lpt1", "lpt2", "lpt3"}


class DownloadLinkExpired(RuntimeError):
    """The signed file URL needs to be renewed on the next user retry."""


def safe_name(text: str, fallback: str = "untitled", limit: int = 110) -> str:
    """A folder or file name a filesystem will accept, still readable.

    Japanese titles are the norm here, so nothing is transliterated away: only
    what Windows refuses is replaced, and the length is capped in characters
    because a path limit is what a long series title actually runs into.
    """
    name = unicodedata.normalize("NFC", str(text or ""))
    name = re.sub(r"\s+", " ", name).strip()
    name = FORBIDDEN.sub("_", name).strip(" .")
    if name.split(".")[0].lower() in RESERVED:
        name = "_" + name
    if len(name) > limit:
        name = name[:limit].strip(" .")
    return name or fallback


@dataclass
class Transfer:
    """One file on its way to disk."""

    key: str
    name: str
    book_id: str = ""
    url: str = ""
    index: int = 0
    size: int = 0
    got: int = 0
    state: str = "queued"
    """queued | active | done | held | failed | cancelled"""
    error: str = ""
    path: str = ""

    @property
    def active(self) -> bool:
        return self.state in ("queued", "active")

    def to_json(self) -> dict:
        return {
            "key": self.key,
            "name": self.name,
            "book_id": self.book_id,
            "size": self.size,
            "size_human": human_size(self.size),
            "got": self.got,
            "pct": round(100 * self.got / self.size, 1) if self.size else 0,
            "state": self.state,
            "error": self.error,
            "path": self.path,
        }


@dataclass
class Task:
    """One job: press the button, then fetch what it gives."""

    job: str
    message_id: str
    title: str
    club: str
    selected: tuple[str, ...] | None = None
    """None means all books, for the command-line entry point."""
    state: str = "queued"
    """queued | opening | working | done | failed | cancelled"""
    error: str = ""
    note: str = ""
    transfers: list[Transfer] = field(default_factory=list)
    folder: str = ""
    queued_at: float = field(default_factory=time.time)
    finished_at: float | None = None

    @property
    def active(self) -> bool:
        return self.state in ("queued", "opening", "working")

    def to_json(self) -> dict:
        files = [t.to_json() for t in self.transfers]
        size = sum(t.size for t in self.transfers)
        got = sum(t.got for t in self.transfers)
        return {
            "job": self.job,
            "id": self.message_id,
            "title": self.title,
            "state": self.state,
            "error": self.error,
            "note": self.note,
            "folder": self.folder,
            "files": files,
            "size": size,
            "size_human": human_size(size),
            "got": got,
            "pct": round(100 * got / size, 1) if size else 0,
            "done": sum(1 for t in self.transfers if t.state in ("done", "held")),
            "queued_at": self.queued_at,
        }


class Downloads:
    """One queue for the whole run, shared by every channel on the page."""

    def __init__(
        self,
        config: Config,
        ledger: Ledger,
        archive: Archive,
        open_job: Callable[[Task], Claim],
        on_finish: Callable[[Task], None] | None = None,
    ):
        self.config = config
        self.ledger = ledger
        self.archive = archive
        # Press the button for this task and hand back a live claim. Supplied
        # from above, because pressing needs a channel and a gateway and this
        # needs neither.
        self.open_job = open_job
        # Told when a task stops, so the tick beside the recommendation is set
        # by the thing that finished rather than by whoever next asks.
        self.on_finish = on_finish or (lambda task: None)

        self.lock = threading.RLock()
        self.tasks: dict[str, Task] = {}
        self.pending: deque[str] = deque()
        self._wake = threading.Event()
        self._worker: threading.Thread | None = None
        self._current: Task | None = None
        self._stop = False
        self.last_error = ""
        self._plain: requests.Session | None = None

    # -- queueing ---------------------------------------------------------

    def folder_for(self, title: str, club: str, job: str) -> Path:
        """The series or standalone title under its recommendation channel."""
        return (
            self.config.download_path / safe_name(club or "recommendations") / safe_name(title, job)
        )

    def queue(
        self,
        job: str,
        message_id: str,
        title: str,
        club: str,
        selected: tuple[str, ...] | None = None,
    ) -> Task:
        """Put a job in the queue, or hand back the one already there."""
        with self.lock:
            held = self.tasks.get(job)
            if held is not None and held.active:
                return held
            if self._current is not None and self._current.job == job:
                raise RuntimeError("this download is still stopping. Try again in a moment.")
            task = Task(
                job=job,
                message_id=str(message_id),
                title=title,
                club=club,
                selected=selected,
                folder=str(self.folder_for("", club, job).parent),
            )
            self.tasks[job] = task
            self.pending.append(job)
        self._ensure_worker()
        return task

    def requeue(self, job: str) -> Task | None:
        """Try a failed job again, from wherever its files got to."""
        with self.lock:
            task = self.tasks.get(job)
            if task is None or task.active or task is self._current:
                return task
            task.state = "queued"
            task.error = ""
            task.finished_at = None
            for transfer in task.transfers:
                if transfer.state in ("failed", "cancelled"):
                    transfer.state = "queued"
                    transfer.error = ""
            self.pending.append(job)
        self._ensure_worker()
        return task

    def _ensure_worker(self) -> None:
        with self.lock:
            if self._worker is None or not self._worker.is_alive():
                self._stop = False
                self._worker = threading.Thread(target=self._run, daemon=True, name="downloads")
                self._worker.start()
        self._wake.set()

    # -- reporting --------------------------------------------------------

    def status(self, limit: int = 60) -> dict:
        with self.lock:
            tasks = list(self.tasks.values())
        tasks.sort(key=lambda t: (not t.active, -t.queued_at))
        shown = tasks[:limit]
        return {
            "tasks": [dict(t.to_json(), held=self.ledger.summary(t.job)) for t in shown],
            "queued": sum(1 for t in tasks if t.state == "queued"),
            "active": sum(1 for t in tasks if t.active),
            "failed": sum(1 for t in tasks if t.state == "failed"),
            "done": sum(1 for t in tasks if t.state == "done"),
            "bytes": sum(sum(f.got for f in t.transfers) for t in tasks),
            "error": self.last_error,
            "quota": self.archive.quota(),
            "pending_books": sorted(self.pending_books()),
            "reserved_books": sorted(self.pending_books(unissued=True)),
        }

    def pending_books(self, *, unissued: bool = False) -> set[str]:
        with self.lock:
            return {
                book
                for task in self.tasks.values()
                if task.active
                for book in (
                    [f.book_id for f in task.transfers if f.active and (not unissued or not f.url)]
                    if task.transfers
                    else task.selected or ()
                )
            }

    def busy(self, job: str) -> bool:
        with self.lock:
            task = self.tasks.get(job)
            return bool((task and task.active) or (self._current and self._current.job == job))

    def cancel(self, job: str) -> None:
        with self.lock:
            task = self.tasks.get(job)
            if task is None or not task.active:
                return
            task.state = "cancelled"
            task.finished_at = time.time()
            for transfer in task.transfers:
                if transfer.active:
                    transfer.state = "cancelled"

    def forget_finished(self) -> None:
        with self.lock:
            self.tasks = {k: t for k, t in self.tasks.items() if t.active}
            self.last_error = ""

    # -- the work ---------------------------------------------------------

    def _next(self) -> Task | None:
        with self.lock:
            while self.pending:
                task = self.tasks.get(self.pending.popleft())
                if task is not None and task.state == "queued":
                    task.state = "opening"
                    self._current = task
                    return task
        return None

    def _run(self) -> None:
        while not self._stop:
            self._wake.clear()
            task = self._next()
            if task is None:
                if not self._wake.wait(30):
                    with self.lock:
                        if not self.pending:
                            self._worker = None
                            return
                continue
            try:
                self._do(task)
            except Exception as exc:
                task.state = "failed"
                task.error = f"{exc}"
                task.finished_at = time.time()
                self.last_error = f"{task.title or task.job}: {exc}"
            try:
                self.on_finish(task)
            except Exception:
                pass  # a tick is not worth losing the queue over
            finally:
                with self.lock:
                    self._current = None

    def _do(self, task: Task) -> None:
        if task.state == "cancelled":
            return
        self.last_error = ""
        task.note = ""
        task.state = "opening"
        claim = self.open_job(task)
        if task.state == "cancelled" or self._stop:
            return
        if claim.title:
            task.title = claim.title
        books = {file.book_id: file for file in claim.files}
        club = self.folder_for("", task.club, task.job).parent
        task.folder = str(club)
        self.ledger.listing(task.job, task.title, club, {key: f.size for key, f in books.items()})
        selected = task.selected if task.selected is not None else tuple(books)
        if not set(selected) <= books.keys():
            raise LookupError(
                "the archive list changed. Open it again to review the available books."
            )
        task.selected = selected
        files = [books[key] for key in selected]
        task.transfers = [
            Transfer(
                key=f"{task.job}:{file.book_id}",
                name=file.name,
                book_id=file.book_id,
                index=file.index,
                size=file.size,
                url=file.url,
            )
            for file in files
        ]

        task.state = "working"
        for transfer, file in zip(task.transfers, files, strict=True):
            if self._stop or task.state == "cancelled":
                return
            try:
                self._fetch(task, transfer, claim, file)
            except (QuotaExhausted, ShareExpired) as exc:
                transfer.state = "failed"
                transfer.error = self.last_error = str(exc)
                for pending in task.transfers:
                    if pending.state == "queued":
                        pending.state = "cancelled"
                break
            except Exception as exc:
                transfer.state = "failed"
                transfer.error = str(exc)
                # Which file, not just which book: a job can be twenty volumes
                # and nineteen of them fine.
                self.last_error = f"{transfer.name}: {exc}"

        if self._stop or task.state == "cancelled":
            return
        failed = [t for t in task.transfers if t.state == "failed"]
        summary = self.ledger.summary(task.job)
        if summary:
            task.folder = summary["dir"]
        if task.transfers and all(t.state == "held" for t in task.transfers):
            task.note = "already on disk"
        task.state = "failed" if failed else "done"
        task.error = failed[0].error if failed else ""
        task.finished_at = time.time()

    def _fetch(self, task: Task, transfer: Transfer, claim: Claim, file: RemoteFile) -> None:
        existing = self.ledger.book(file.book_id, file.size, verify=True)
        if existing:
            transfer.state = "held"
            transfer.got = transfer.size = existing["size"]
            transfer.path = existing["path"]
            return

        folder = self.folder_for(
            file.series or file.name.removesuffix(".epub"), task.club, task.job
        )
        identity = hashlib.sha256(file.book_id.encode()).hexdigest()
        folder.mkdir(parents=True, exist_ok=True)
        part = folder / f".archive-{identity}.part"
        with _part_lock(self.config.download_path, identity):
            self._fetch_part(task, transfer, claim, file, part, identity)

    def _fetch_part(
        self,
        task: Task,
        transfer: Transfer,
        claim: Claim,
        file: RemoteFile,
        part: Path,
        identity: str,
    ) -> None:
        if part.is_file() and file.size and part.stat().st_size >= file.size:
            if part.stat().st_size == file.size and is_zipfile(part):
                transfer.got = transfer.size = file.size
                self._commit(task, transfer, part, identity)
                return
            part.unlink()

        # Only the file GET is retried automatically. Reissuing a URL can spend quota again.
        if not file.url:
            live = self.open_job(task) if claim.stale else claim
            live_file = next((f for f in live.files if f.book_id == file.book_id), None)
            if live_file is None:
                raise LookupError("the selected book is no longer in the archive list")
            file.url = live_file.url = live_file.url or self.archive.issue(live, live_file)
        transfer.url = file.url
        last = None
        for attempt in range(1, max(1, self.config.retry) + 1):
            if self._stop or task.state == "cancelled":
                return
            try:
                self._attempt(task, transfer, part)
                if transfer.state != "cancelled":
                    self._commit(task, transfer, part, identity)
                return
            except DownloadLinkExpired:
                file.url = ""
                raise
            except (requests.RequestException, OSError) as exc:
                last = exc
                if attempt >= max(1, self.config.retry):
                    break
                transfer.error = f"{_plainly(exc)} — trying again ({attempt})"
                time.sleep(min(2**attempt, 20))
        raise RuntimeError(_plainly(last) if last else "the transfer failed")

    def _attempt(self, task: Task, transfer: Transfer, part: Path) -> None:
        """One go at the file, from wherever the last one stopped."""
        transfer.state = "active"
        transfer.error = ""

        have = part.stat().st_size if part.exists() else 0
        with self._session().get(
            transfer.url,
            headers={"Range": f"bytes={have}-"} if have else {},
            stream=True,
            timeout=self._timeout,
            allow_redirects=True,
        ) as response:
            if response.status_code in (401, 403, 410):
                raise DownloadLinkExpired(
                    "the signed archive URL expired. Try this download again."
                )
            if response.status_code == 200:
                have = 0
            elif response.status_code == 206:
                if not response.headers.get("Content-Range", "").startswith(f"bytes {have}-"):
                    raise RuntimeError("the file host returned a different byte range")
            else:
                raise RuntimeError(f"HTTP {response.status_code}")

            total = _total_size(response, have)
            if transfer.size and total and total != transfer.size:
                raise RuntimeError("the downloaded file size differs from the archive listing")
            transfer.size = total or transfer.size
            transfer.got = have

            with part.open("ab" if have else "wb") as file:
                for chunk in response.iter_content(CHUNK):
                    if self._stop or task.state == "cancelled" or transfer.state == "cancelled":
                        transfer.state = "cancelled"
                        return
                    if chunk:
                        file.write(chunk)
                        transfer.got += len(chunk)

        if transfer.size and transfer.got != transfer.size:
            raise RuntimeError(f"short read: {transfer.got:,} of {transfer.size:,} bytes")
        transfer.size = transfer.size or transfer.got
        if not is_zipfile(part):
            part.unlink()
            raise RuntimeError("the archive did not return a valid EPUB file")

    def _commit(self, task: Task, transfer: Transfer, part: Path, identity: str) -> None:
        digest = fingerprint(part)
        target = self.ledger.same_content(task.job, transfer.size, digest)
        if target is None:
            target = _publish(part, transfer.name, identity, digest)
        transfer.path = str(target)
        self.ledger.record(
            task.job,
            task.title,
            Path(task.folder),
            {
                "name": transfer.name,
                "size": transfer.size,
                "path": transfer.path,
                "book_id": transfer.book_id,
                "sha256": digest,
                "mtime_ns": target.stat().st_mtime_ns,
                "at": datetime.now(UTC).isoformat(),
            },
        )
        part.unlink(missing_ok=True)
        transfer.state = "done"

    @property
    def _timeout(self):
        """Separate connect and read limits.

        One number for both is the wrong shape here: a connect that has not
        answered in fifteen seconds never will, while a read on a server sending
        a 400 MB file down a thin pipe is allowed to pause far longer than that.
        """
        return (min(15, self.config.timeout), self.config.read_timeout)

    def _session(self) -> requests.Session:
        """File requests carry neither the archive key nor the Discord token."""
        if self._plain is None:
            session = requests.Session()
            session.headers.update({"User-Agent": USER_AGENT})
            apply_to_session(session, self.config.proxy)
            self._plain = session
        return self._plain

    def close(self) -> None:
        self._stop = True
        self._wake.set()


@contextmanager
def _part_lock(root: Path, identity: str) -> Iterator[None]:
    locks = root / ".archive-locks"
    locks.mkdir(parents=True, exist_ok=True)
    with (locks / identity).open("a+b") as lock:
        try:
            if os.name == "nt":
                import msvcrt

                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise RuntimeError(
                "another worker is downloading this book. Try again when it finishes."
            ) from None
        yield


def _publish(part: Path, name: str, identity: str, digest: str) -> Path:
    """Publish on the same volume with no replace, even if a file arrives mid-download."""
    stem, suffix = name.removesuffix(".epub"), ".epub"
    limit = max(48, min(110, 245 - len(str(part.parent)))) if os.name == "nt" else 110
    attempt = 0
    while True:
        if not attempt:
            tag = ""
        elif attempt <= 3:
            tag = f" [{identity[: (8, 16, 32)[attempt - 1]]}]"
        else:
            tag = f" [{identity[:32]}-{attempt - 2}]"
        base = safe_name(stem, limit=limit - len(tag) - len(suffix))
        target = part.with_name(base + tag + suffix)
        try:
            if os.name == "nt":
                part.rename(target)  # Windows rename fails if the destination exists.
            else:
                os.link(part, target)
            return target
        except FileExistsError:
            try:
                if target.is_file() and fingerprint(target) == digest:
                    return target
            except OSError:
                pass
        attempt += 1


def _plainly(exc) -> str:
    """A network failure in one line a reader can act on.

    requests wraps the real cause two deep, so the useful sentence -- "the host
    did not answer" -- arrives buried in a ConnectionPool repr with the URL, the
    retry count and the urllib3 class names around it. The cause is what matters
    and the URL is already on the card.
    """
    if isinstance(exc, requests.exceptions.ConnectTimeout):
        return "the reader did not answer in time"
    if isinstance(exc, requests.exceptions.ReadTimeout):
        return "the reader stopped sending"
    if isinstance(exc, requests.exceptions.ConnectionError):
        return "the connection to the reader dropped"

    # Anything else: the innermost cause, which is where the real sentence is.
    inner = exc
    for _ in range(5):
        deeper = inner.__cause__ or inner.__context__
        if deeper is None:
            break
        inner = deeper
    kind = type(inner).__name__
    text = str(inner).strip() or kind
    return text if kind in text else f"{kind}: {text}"


def _total_size(response, already: int) -> int:
    """The whole file's size, whether the answer is a range or the lot."""
    span = response.headers.get("Content-Range") or ""
    if "/" in span:
        tail = span.rsplit("/", 1)[-1].strip()
        if tail.isdigit():
            return int(tail)
    length = response.headers.get("Content-Length")
    if length and length.isdigit():
        return already + int(length)
    return 0
