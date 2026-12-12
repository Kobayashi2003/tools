"""Pressing the button, and what follows from it.

This is the only place that knows the whole route from a card to a file: which
message carries the button, that pressing it needs a gateway, that the reply is
a claim, and that a claim is what the download queue wants. Everything either
side of it stays ignorant -- the feed knows nothing about downloading, and the
queue knows nothing about Discord.

A share list stays available for about an hour, so Look and Get can use the
same response. The archive counts books when it issues their download URLs.
"""

import threading

from .download import Downloads, Task
from .gateway import Gateway, GatewayError
from .hosted import Archive, Claim
from .ledger import Ledger
from .parse import ARCHIVE_APP

ARCHIVE_ENTRANCE = ("1545162007354024040", "1555117276125208586", "1555216828031307940")


class Grabber:
    def __init__(self, config, feed_for):
        self.config = config
        # channel id -> Feed. The page can be looking at any of the four clubs,
        # and a job belongs to the channel its message is in.
        self.feed_for = feed_for
        self.gateway = Gateway(config)
        self.ledger = Ledger(config.ledger_path)
        self.archive = Archive(config)
        self.downloads = Downloads(
            config, self.ledger, self.archive, self._open_task, self._finished
        )
        self.lock = threading.RLock()
        self._press_lock = threading.Lock()
        self._queue_lock = threading.Lock()
        self._claims: dict[str, Claim] = {}
        # job -> (channel id, message id): where the button that opens it lives.
        self._where: dict[str, tuple] = {}

    # -- pressing ---------------------------------------------------------

    def press(self, feed, message_id: str) -> Claim:
        """Open a recommendation's list, reusing a live share if available."""
        with self._press_lock:
            return self._press(feed, message_id)

    def _press(self, feed, message_id: str) -> Claim:
        rec = feed.post(message_id)
        if rec is None:
            raise LookupError("that recommendation is not in the archive")
        if feed.client is None:
            raise RuntimeError("this run is offline: start it without --offline")

        with self.lock:
            held = self._claims.get(rec.job)
            if held is not None and not held.stale:
                return held
            self._where[rec.job] = (feed.config.channel_id, rec.message_id)

        try:
            reply = self.gateway.press(
                feed.client,
                guild_id=feed.config.guild_id,
                channel_id=feed.config.channel_id,
                message_id=rec.message_id,
                custom_id=rec.custom_id,
                application_id=rec.application_id,
            )
        except GatewayError as exc:
            # Which step failed matters: the gateway is Discord, the claim is
            # the reader, and they fail for quite different reasons. Blaming
            # the download for a websocket that never came up sends you looking
            # in the wrong place.
            raise RuntimeError(str(exc)) from exc
        except Exception as exc:
            raise RuntimeError(f"the press was refused: {exc}") from exc

        claim = self.archive.open(rec.job, reply)
        if not claim.title:
            claim.title = rec.title or rec.job
        with self.lock:
            self._claims[rec.job] = claim
        return claim

    def _open_task(self, task: Task) -> Claim:
        """What the download worker calls when it reaches a job."""
        with self.lock:
            held = self._claims.get(task.job)
            if held is not None and not held.stale:
                return held
            where = self._where.get(task.job)
        channel_id = where[0] if where else None
        feed = self.feed_for(channel_id) if channel_id else None
        if feed is None:
            raise RuntimeError("lost track of which channel this job came from")
        return self.press(feed, task.message_id)

    # -- queueing ---------------------------------------------------------

    def grab(self, feed, message_id: str, selected: tuple[str, ...] | None = None) -> Task:
        """Queue a recommendation. The button is pressed when its turn comes."""
        rec = feed.post(message_id)
        if rec is None:
            raise LookupError("that recommendation is not in the archive")
        with self.lock:
            self._where[rec.job] = (feed.config.channel_id, rec.message_id)
        return self.downloads.queue(
            rec.job, rec.message_id, rec.title or rec.job, feed.display_name, selected=selected
        )

    def preview(self, feed, message_id: str) -> dict:
        claim = self.press(feed, message_id)
        folder = self.downloads.folder_for("", feed.display_name, claim.job).parent
        self.ledger.listing(
            claim.job, claim.title, folder, {f.book_id: f.size for f in claim.files}
        )
        data = claim.to_json()
        data["files"] = [
            dict(f.to_json(), on_disk=bool(self.ledger.book(f.book_id, f.size, verify=True)))
            for f in claim.files
        ]
        data["held"] = self.ledger.summary(claim.job)
        return data

    def grab_selected(self, feed, selections: list[tuple[str, tuple[str, ...]]]) -> list[Task]:
        """Validate every selection before adding anything to the shared queue."""
        with self._queue_lock:
            ready = []
            for message_id, selected in selections:
                claim = self.press(feed, message_id)
                files = {file.book_id: file for file in claim.files}
                if not set(selected) <= files.keys():
                    raise LookupError(
                        "the archive list changed. Open it again to review the available books."
                    )
                ready.append((message_id, claim.job, selected, files))
            with self.downloads.lock:
                pending = self.downloads.pending_books()
                needed: set[str] = set()
                for _, job, selected, files in ready:
                    if self.downloads.busy(job):
                        raise RuntimeError("this share already has a download in progress")
                    for key in selected:
                        if key not in pending and not self.ledger.book(
                            key, files[key].size, verify=True
                        ):
                            needed.add(key)
                quota = self.archive.quota()
                if (
                    quota
                    and needed
                    and len(needed | self.downloads.pending_books(unissued=True))
                    > quota["remaining"]
                ):
                    raise RuntimeError(
                        "there are not enough archive download slots for this selection"
                    )
                return [
                    self.grab(feed, message_id, selected) for message_id, _, selected, _ in ready
                ]

    def _finished(self, task: Task) -> None:
        """Mark the recommendation after its files have been verified."""
        if task.state != "done":
            return
        where = self._where.get(task.job)
        feed = self.feed_for(where[0]) if where else None
        if feed is not None:
            feed.state.take([task.job], self.ledger.held(task.job))

    # -- what the page shows ----------------------------------------------

    def status(self) -> dict:
        return self.downloads.status()

    def refresh_quota(self, feed) -> dict:
        client = feed.client
        if client is None:
            raise RuntimeError("this run is offline: start it without --offline")

        def ring() -> dict:
            guild_id, channel_id, message_id = ARCHIVE_ENTRANCE
            return self.gateway.press(
                client,
                guild_id=guild_id,
                channel_id=channel_id,
                message_id=message_id,
                custom_id="library",
                application_id=ARCHIVE_APP,
            )

        self.archive.refresh_quota(ring)
        return self.status()

    def close(self) -> None:
        self.downloads.close()
        self.gateway.close()
        self.archive.close()
