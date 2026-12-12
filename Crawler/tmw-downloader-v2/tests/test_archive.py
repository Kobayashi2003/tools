import io
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile, ZipInfo

import requests

from src.config import Config
from src.download import Downloads, Task
from src.hosted import Archive, Claim, QuotaExhausted, RemoteFile
from src.ledger import Ledger
from src.parse import ARCHIVE_APP, build_posts

MESSAGE_ID = "1577665843528077343"
REPLY = {"content": "[Open the list](https://books.tmw.moe/recommend/books#example-token-)"}


def message(message_id: str, button: str, content: str, application_id: str = "") -> dict:
    return {
        "id": message_id,
        "author": {"id": "123", "bot": True},
        "application_id": application_id,
        "components": [{"components": [{"type": 2, "custom_id": button}]}],
        "content": content,
    }


def book(book_id: str, title: str) -> dict:
    return {"id": book_id, "title": title, "file_size": len(epub(b"TEST"))}


def epub(body: bytes) -> bytes:
    data = io.BytesIO()
    with ZipFile(data, "w") as reader:
        reader.writestr(ZipInfo("mimetype"), "application/epub+zip")
        reader.writestr(ZipInfo("META-INF/container.xml"), body)
    return data.getvalue()


def file_response(body: bytes) -> requests.Response:
    response = requests.Response()
    response.status_code = 200
    response.headers["Content-Length"] = str(len(body))
    response.raw = io.BytesIO(body)
    return response


class ArchiveTest(unittest.TestCase):
    def test_only_archive_webhooks_appear_in_the_feed(self) -> None:
        raw = [
            message(MESSAGE_ID, "share:83", "Sharing **百合** today.", ARCHIVE_APP),
            message("1577498720386162868", "third_party_download", "Job: `tp_1234`"),
            message("1577158017982398478", "hosted_book_download", "Job: `abcd1234`"),
            message("1577158017982398479", "share:83", "Unrelated", "999"),
        ]
        (post,) = build_posts(raw, Config())
        self.assertEqual(
            (post.job, post.title, post.application_id), (MESSAGE_ID, "百合", ARCHIVE_APP)
        )
        self.assertEqual(post.custom_id, "share:83")

    def test_quota_stops_batch_and_retry_skips_books_already_on_disk(self) -> None:
        reset = (datetime.now(UTC) + timedelta(hours=1)).isoformat()
        quota = {"limit": 100, "remaining": 99, "resets_at": reset}
        books = [
            book("first-book", "Same title"),
            book("next-book", "Same title"),
            book("last-book", "Last"),
        ]
        with TemporaryDirectory() as folder:
            config = Config(download_dir=folder, retry=2, proxy="none")
            ledger = Ledger(config.ledger_path)
            archive = Archive(config)
            self.addCleanup(archive.close)

            with patch.object(archive, "_request", return_value={"books": books}) as request:
                claim = archive.open(MESSAGE_ID, REPLY)
                request.assert_called_once()
                self.assertEqual(request.call_args.args[1:3], ("GET", "/api/shares/books"))
                self.assertEqual(
                    request.call_args.kwargs["headers"], {"x-share-token": "example-token-"}
                )
                self.assertNotIn("example-token-", str(claim.to_json()))
            downloads = Downloads(config, ledger, archive, lambda task: claim)
            task = Task(job=MESSAGE_ID, message_id=MESSAGE_ID, title="Preview", club="Books")

            with (
                patch.object(
                    archive,
                    "_request",
                    side_effect=[
                        {"quota": quota, "url": "https://files.example/first.epub"},
                        QuotaExhausted(),
                    ],
                ) as request,
                patch.object(downloads, "_session") as session,
                patch("src.download.time.sleep"),
            ):
                session.return_value.get.side_effect = [
                    requests.ConnectionError(),
                    file_response(epub(b"EPUB")),
                ]
                downloads._do(task)
                self.assertEqual(session.return_value.get.call_count, 2)
                self.assertEqual(
                    [call.args[2] for call in request.call_args_list],
                    [
                        "/api/shares/books/first-book/download",
                        "/api/shares/books/next-book/download",
                    ],
                )

            self.assertEqual(task.state, "failed")
            self.assertEqual(
                [transfer.state for transfer in task.transfers], ["done", "failed", "cancelled"]
            )
            self.assertFalse(ledger.held(MESSAGE_ID))
            status = archive.quota()
            assert status is not None
            self.assertEqual(status["remaining"], 0)

            with patch.object(archive, "_request", side_effect=[{}, {"quota": quota}]):
                archive.refresh_quota(lambda: {"content": "Your entrance key is `EXAMPLE`"})
            with (
                patch.object(
                    archive,
                    "_request",
                    side_effect=[
                        {"quota": quota, "url": "https://files.example/next.epub"},
                        {"quota": quota, "url": "https://files.example/last.epub"},
                    ],
                ) as request,
                patch.object(downloads, "_session") as session,
            ):
                session.return_value.get.side_effect = [
                    file_response(epub(b"NEXT")),
                    file_response(epub(b"LAST")),
                ]
                downloads._do(task)
                self.assertEqual(request.call_count, 2)

            self.assertEqual(task.state, "done")
            self.assertEqual([t.state for t in task.transfers], ["held", "done", "done"])
            self.assertEqual(
                [Path(t.path).read_bytes() for t in task.transfers],
                [epub(b"EPUB"), epub(b"NEXT"), epub(b"LAST")],
            )
            self.assertTrue(ledger.held(MESSAGE_ID))

    def test_selection_uses_book_ids_and_preserves_same_name_files(self) -> None:
        with TemporaryDirectory() as folder:
            config = Config(download_dir=folder, proxy="none")
            ledger = Ledger(config.ledger_path)
            archive = Archive(config)
            self.addCleanup(archive.close)
            size = len(epub(b"TEST"))
            chosen = RemoteFile(1, "Same: title.epub", size, book_id="chosen", series="A series")
            other = RemoteFile(0, "Same: title.epub", size, book_id="other", series="A series")
            alias = RemoteFile(
                0, "Alias title.epub", size, book_id="alias", series="Another series"
            )
            claims = {
                "one": Claim("one", files=[other, chosen]),
                "two": Claim("two", files=[chosen]),
                "three": Claim("three", files=[alias]),
            }
            worker = Downloads(config, ledger, archive, lambda task: claims[task.job])
            folder_path = Path(folder) / "Books" / "A series"
            folder_path.mkdir(parents=True)
            occupied = folder_path / "Same_ title.epub"
            old_bytes = epub(b"OLD!")
            occupied.write_bytes(old_bytes)
            task = Task("one", "one", "Mixed share", "Books", selected=("chosen",))
            fresh = epub(b"NEW!")

            with (
                patch.object(archive, "issue", return_value="https://files.example/book") as issue,
                patch.object(worker, "_session") as session,
            ):
                session.return_value.get.side_effect = [file_response(fresh), file_response(fresh)]
                worker._do(task)
                saved = Path(task.transfers[0].path)
                self.assertEqual(saved.parent, folder_path)
                self.assertNotEqual(saved, occupied)
                self.assertEqual(saved.read_bytes(), fresh)
                self.assertEqual(occupied.read_bytes(), old_bytes)
                self.assertEqual([file.book_id for file in task.transfers], ["chosen"])
                self.assertEqual((ledger.summary("one") or {})["n"], 1)
                self.assertFalse(ledger.held("one"))

                second = Task("two", "two", "Repeated share", "Other channel")
                worker._do(second)
                self.assertEqual(Path(second.transfers[0].path), saved)
                self.assertTrue(ledger.held("two"))
                self.assertEqual(issue.call_count, 1)

                third = Task("three", "three", "Same bytes", "Books")
                worker._do(third)
                self.assertEqual(Path(third.transfers[0].path), saved)
                self.assertEqual(issue.call_count, 2)

            self.assertEqual(set(Path(folder).rglob("*.epub")), {occupied, saved})
            self.assertTrue(Ledger(config.ledger_path).held("three"))
