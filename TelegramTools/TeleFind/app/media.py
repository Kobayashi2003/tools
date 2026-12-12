"""Serve indexed media directly from the verified Telegram source."""

import asyncio
import re
from contextlib import aclosing

from aiohttp import web

from .downloads import Downloads
from .telegram import BLOCK

TYPES = {
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "webp": "image/webp",
    "gif": "image/gif",
    "avif": "image/avif",
    "mp4": "video/mp4",
    "m4v": "video/mp4",
    "webm": "video/webm",
    "mov": "video/quicktime",
    "ogv": "video/ogg",
    "mkv": "video/x-matroska",
}


def interval(header: str | None, size: int) -> tuple[int, int]:
    """Return the requested half-open interval, including suffix requests."""
    if header is None:
        return 0, size
    match = re.fullmatch(r"bytes=(\d{0,20})-(\d{0,20})", header.strip())
    if match:
        first, last = match.groups()
        if first:
            start, stop = int(first), min(size, int(last) + 1) if last else size
        else:
            start, stop = max(0, size - int(last or 0)), size
        if start < stop:
            return start, stop
    raise web.HTTPRequestRangeNotSatisfiable(headers={"Content-Range": f"bytes */{size}"})


async def stream(request: web.Request, downloads: Downloads) -> web.StreamResponse:
    if request.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin" or (
        request.headers.get("Origin", f"http://{request.host}") != f"http://{request.host}"
    ):
        raise web.HTTPForbidden()
    try:
        item = dict(downloads.store.item(request.match_info["key"]))
    except ValueError as exc:
        raise web.HTTPNotFound() from exc
    source = downloads.source
    if not source or item["locked"] or item["blocked"]:
        raise web.HTTPForbidden()
    mime = TYPES.get(item["ext"])
    size = item["size"]
    if not mime or size <= 0 or request.match_info["identity"] != item["media"]:
        raise web.HTTPNotFound()
    header = request.headers.get("Range")
    start, stop = interval(header, size)
    headers = {
        "Accept-Ranges": "bytes",
        "Content-Type": mime,
        "Content-Length": str(stop - start),
        "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff",
        "Cross-Origin-Resource-Policy": "same-origin",
        "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'; sandbox",
    }
    if header:
        headers["Content-Range"] = f"bytes {start}-{stop - 1}/{size}"
    response = web.StreamResponse(status=206 if header else 200, headers=headers)
    if request.method == "HEAD":
        return response
    # Telegram requires aligned requests. Discard only the prefix of the first block.
    pos = start - start % BLOCK
    try:
        async with asyncio.timeout(45) as deadline, aclosing(source.chunks(item, pos)) as chunks:
            async for part in chunks:
                if not request.transport or request.transport.is_closing():
                    return response
                if not response.prepared:
                    await response.prepare(request)
                await response.write(part[max(0, start - pos) : stop - pos])
                pos += len(part)
                if pos >= stop:
                    return response
                deadline.reschedule(asyncio.get_running_loop().time() + 45)
            raise OSError("Incomplete media stream")
    except Exception as exc:
        if not response.prepared:
            raise web.HTTPBadGateway() from exc
        # Never append a JSON or HTML error to a partially delivered video.
        if request.transport:
            request.transport.close()
        return response
