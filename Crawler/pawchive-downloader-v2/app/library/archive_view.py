"""Read a post's archive location while keeping the downloader's path separate."""

import sqlite3
from pathlib import Path

from ..engine.context import Context
from ..engine.download import post_dir, save_dir
from .archive import Record, post_archive


def post_locations(
    ctx: Context, creator: sqlite3.Row, post: sqlite3.Row
) -> tuple[Path, Record | None]:
    archive = post_archive(ctx.db, creator["id"], post["post_id"], post["local_dir"])
    folder = post_dir(ctx, creator, post)
    if archive and archive.get("legacy_archive") and archive["revision"]:
        folder = save_dir(ctx, creator, post)
    return folder, archive
