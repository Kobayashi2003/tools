"""Resolve private bot replies and request archive downloads through the share API."""

import re
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from urllib.parse import urlparse

import requests

from .config import USER_AGENT, Config
from .proxy import apply_to_session

ARCHIVE_ORIGIN = "https://books.tmw.moe"
ARCHIVE_API = "https://api.tmw.moe"
SHARE_LINK = re.compile(r"https://books\.tmw\.moe/recommend/books#([A-Za-z0-9_-]+)")
CATALOG_KEY = re.compile(r"\x60([A-Za-z0-9-]{4,32})\x60")
SHARE_MINUTES = 60


@dataclass
class RemoteFile:
    index: int
    name: str
    size: int = 0
    url: str = field(default="", repr=False)
    book_id: str = ""
    series: str = ""

    def to_json(self) -> dict:
        return {"index": self.index, "name": self.name, "size": self.size, "book_id": self.book_id}


@dataclass
class Claim:
    job: str
    title: str = ""
    files: list[RemoteFile] = field(default_factory=list)
    share_token: str = field(default="", repr=False)
    opened_at: float = 0.0

    @property
    def stale(self) -> bool:
        return bool(
            self.share_token and time.monotonic() - self.opened_at > (SHARE_MINUTES - 1) * 60
        )

    def to_json(self) -> dict:
        return {
            "job": self.job,
            "title": self.title,
            "files": [file.to_json() for file in self.files],
            "minutes": SHARE_MINUTES,
        }


@dataclass(frozen=True)
class Quota:
    limit: int
    remaining: int
    resets_at: datetime | None

    @property
    def expired(self) -> bool:
        return self.resets_at is not None and self.resets_at <= datetime.now(UTC)

    @classmethod
    def from_json(cls, data: object) -> Quota | None:
        if not isinstance(data, dict):
            return None
        limit, remaining = data.get("limit"), data.get("remaining")
        if (
            not isinstance(limit, int)
            or not isinstance(remaining, int)
            or not 0 <= remaining <= limit
        ):
            return None
        reset = data.get("resets_at")
        resets_at = None
        if isinstance(reset, str):
            try:
                parsed = datetime.fromisoformat(reset)
                if parsed.tzinfo is not None:
                    resets_at = parsed
            except ValueError:
                pass
        return cls(limit, remaining, resets_at)

    def to_json(self) -> dict:
        return {
            "limit": self.limit,
            "remaining": self.remaining,
            "resets_at": self.resets_at.isoformat() if self.resets_at else None,
        }


class ArchiveError(RuntimeError):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


class QuotaExhausted(ArchiveError):
    def __init__(self, quota: Quota | None = None):
        super().__init__(429, "the archive's daily download quota is exhausted")
        self.quota = quota


class ShareExpired(ArchiveError):
    def __init__(self, status: int):
        super().__init__(status, "the archive list expired. Try this download again.")


def reply_text(reply: dict) -> str:
    bits = [reply.get("content") or ""]
    for embed in reply.get("embeds") or []:
        for key in ("url", "title", "description"):
            if embed.get(key):
                bits.append(str(embed[key]))
    return "\n".join(bit for bit in bits if bit)


class Archive:
    def __init__(self, config: Config):
        self.config = config
        self._lock = threading.Lock()
        self._catalog = self._session()
        self._quota: Quota | None = None

    def _session(self) -> requests.Session:
        session = requests.Session()
        session.headers.update(
            {"User-Agent": USER_AGENT, "Accept": "application/json", "Origin": ARCHIVE_ORIGIN}
        )
        apply_to_session(session, self.config.proxy)
        return session

    def _request(self, session: requests.Session, method: str, path: str, **kwargs) -> dict:
        try:
            with session.request(
                method,
                f"{ARCHIVE_API}{path}",
                timeout=(min(15, self.config.timeout), self.config.read_timeout),
                allow_redirects=False,
                **kwargs,
            ) as response:
                try:
                    data = response.json()
                except ValueError:
                    data = None
                status = response.status_code
                if status == 429 and path.endswith("/download"):
                    quota = Quota.from_json(data.get("quota")) if isinstance(data, dict) else None
                    raise QuotaExhausted(quota)
                if not 200 <= status < 300:
                    raise ArchiveError(status, f"the archive answered HTTP {status}")
        except requests.RequestException:
            raise RuntimeError("could not reach the archive") from None
        if not isinstance(data, dict):
            raise RuntimeError("the archive returned an unexpected response")
        return data

    def open(self, job: str, reply: dict) -> Claim:
        match = SHARE_LINK.search(reply_text(reply))
        if match is None:
            raise RuntimeError("the bot did not return an archive book list")
        token = match.group(1)
        opened_at = time.monotonic()
        try:
            with self._session() as session:
                data = self._request(
                    session, "GET", "/api/shares/books", headers={"x-share-token": token}
                )
        except ArchiveError as exc:
            if exc.status in (401, 403, 404, 410):
                raise RuntimeError(
                    "the archive list is unavailable or expired. Open it again."
                ) from None
            raise

        books = data.get("books")
        if not isinstance(books, list) or not books:
            raise RuntimeError("the archive list contains no books")
        claim = Claim(job=job, share_token=token, opened_at=opened_at)
        for index, book in enumerate(books):
            book_id = book.get("id") if isinstance(book, dict) else None
            if not isinstance(book_id, (int, str)) or not re.fullmatch(
                r"[A-Za-z0-9_-]+", str(book_id)
            ):
                raise RuntimeError("the archive list contains an invalid book ID")
            title = " ".join(str(book.get("title") or f"Book {book_id}").split())
            size = book.get("file_size")
            claim.files.append(
                RemoteFile(
                    index,
                    f"{title}.epub",
                    size if isinstance(size, int) else 0,
                    book_id=str(book_id),
                    series=str(book.get("series") or "").strip(),
                )
            )
        if len(books) == 1:
            claim.title = str(books[0].get("title") or "")
        elif books[0].get("series") and len({book.get("series_id") for book in books}) == 1:
            claim.title = str(books[0]["series"])
        else:
            first_title = str(books[0].get("series") or books[0].get("title") or "Recommendations")
            claim.title = f"{first_title} and more [{job}]"
        return claim

    def issue(self, claim: Claim, file: RemoteFile) -> str:
        """Request a signed URL once. The archive charges quota at this step."""
        with self._lock, self._session() as session:
            current = self._quota
            if current and current.resets_at and not current.expired and current.remaining == 0:
                raise QuotaExhausted(current)
            try:
                data = self._request(
                    session,
                    "POST",
                    f"/api/shares/books/{file.book_id}/download",
                    headers={"x-share-token": claim.share_token},
                )
            except QuotaExhausted as exc:
                if exc.quota:
                    self._quota = exc.quota
                elif current and not current.expired:
                    self._quota = Quota(current.limit, 0, current.resets_at)
                raise
            except ArchiveError as exc:
                if exc.status in (401, 403, 410):
                    claim.opened_at = float("-inf")
                    raise ShareExpired(exc.status) from None
                raise
            quota = Quota.from_json(data.get("quota"))
            if quota is not None:
                if quota.resets_at is None and current and not current.expired:
                    quota = Quota(quota.limit, quota.remaining, current.resets_at)
                self._quota = quota
        url = data.get("url")
        if not isinstance(url, str) or urlparse(url).scheme != "https" or not urlparse(url).netloc:
            raise RuntimeError("the archive did not return a secure download URL")
        return url

    def refresh_quota(self, ring: Callable[[], dict]) -> None:
        """Read account quota using the same catalog entrance members use."""
        with self._lock:
            data = None
            if self._catalog.cookies:
                try:
                    data = self._request(self._catalog, "GET", "/api/me")
                except ArchiveError as exc:
                    if exc.status not in (401, 403):
                        raise
                    self._catalog.cookies.clear()
            if data is None:
                found = CATALOG_KEY.search(reply_text(ring()))
                if found is None:
                    raise RuntimeError("the librarian did not return an archive entrance key")
                self._request(self._catalog, "POST", "/api/session", json={"code": found.group(1)})
                data = self._request(self._catalog, "GET", "/api/me")
            quota = Quota.from_json(data.get("quota"))
            if quota is None:
                raise RuntimeError("the archive did not return the account's quota")
            self._quota = quota

    def quota(self) -> dict | None:
        quota = self._quota
        if quota is None or quota.expired:
            return None
        return quota.to_json()

    def close(self) -> None:
        self._catalog.close()
