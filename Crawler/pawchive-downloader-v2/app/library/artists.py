"""Group platform accounts for browsing without merging their posts or jobs."""

from __future__ import annotations

import sqlite3
from typing import TYPE_CHECKING, TypedDict

if TYPE_CHECKING:
    from ..engine.context import Context


ARTIST_SCHEMA = """
CREATE TABLE IF NOT EXISTS artists(
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS artist_accounts(
    creator_id TEXT PRIMARY KEY NOT NULL REFERENCES creators(id) ON DELETE CASCADE,
    artist_id INTEGER NOT NULL REFERENCES artists(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS artist_accounts_artist ON artist_accounts(artist_id);
"""

PLATFORMS = frozenset({"fanbox", "patreon"})

PROFILE_ROWS = """
    SELECT a.id AS artist_id, a.name AS artist_name,
           c.id, c.name, c.alias, c.service, c.user_id
    FROM artists a
    LEFT JOIN artist_accounts aa ON aa.artist_id=a.id
    LEFT JOIN creators c ON c.id=aa.creator_id
"""


class Account(TypedDict):
    id: str
    name: str
    alias: str
    service: str
    user_id: str


class Artist(TypedDict):
    id: int
    name: str
    accounts: list[Account]


class TimelinePost(TypedDict):
    creator_id: str
    post_id: str
    service: str
    title: str
    published: str
    local_done: bool


class ArtistDetail(Artist):
    posts: list[TimelinePost]
    total: int


def _profiles(rows: list[sqlite3.Row]) -> list[Artist]:
    items: dict[int, Artist] = {}
    for row in rows:
        artist_id: int = row["artist_id"]
        if artist_id not in items:
            items[artist_id] = {"id": artist_id, "name": row["artist_name"], "accounts": []}
        if row["id"] is not None:
            items[artist_id]["accounts"].append(
                {
                    "id": row["id"],
                    "name": row["name"],
                    "alias": row["alias"],
                    "service": row["service"],
                    "user_id": row["user_id"],
                }
            )
    return list(items.values())


def list_artists(ctx: Context) -> list[Artist]:
    rows = ctx.db.all(
        PROFILE_ROWS
        + " ORDER BY a.name COLLATE NOCASE, a.id, c.service, c.alias COLLATE NOCASE, c.id"
    )
    return _profiles(rows)


def _artist(conn: sqlite3.Connection, artist_id: int) -> Artist:
    rows = conn.execute(
        PROFILE_ROWS + " WHERE a.id=? ORDER BY c.service, c.alias COLLATE NOCASE, c.id",
        (artist_id,),
    ).fetchall()
    artists = _profiles(rows)
    if not artists:
        raise KeyError(f"Artist {artist_id}")
    return artists[0]


def _account_owner(conn: sqlite3.Connection, creator_id: str) -> sqlite3.Row:
    row = conn.execute(
        """
        SELECT c.service, a.id AS artist_id, a.name AS artist_name
        FROM creators c
        LEFT JOIN artist_accounts aa ON aa.creator_id=c.id
        LEFT JOIN artists a ON a.id=aa.artist_id
        WHERE c.id=?
        """,
        (creator_id,),
    ).fetchone()
    if row is None:
        raise KeyError(f"Creator {creator_id}")
    if row["service"] not in PLATFORMS:
        raise ValueError("Choose a FANBOX or Patreon account.")
    return row


def _already_linked(creator_id: str, owner: sqlite3.Row) -> ValueError:
    return ValueError(f"{creator_id} is already linked to {owner['artist_name']}.")


def create_artist(ctx: Context, name: str, creator_ids: list[str]) -> Artist:
    name = name.strip()
    ids = list(dict.fromkeys(creator_ids))
    if not name or len(name) > 200:
        raise ValueError("Enter an artist name up to 200 characters.")
    if not ids:
        raise ValueError("Choose at least one account.")
    with ctx.db.tx() as conn:
        owners = [(cid, _account_owner(conn, cid)) for cid in ids]
        existing = [(cid, row) for cid, row in owners if row["artist_id"] is not None]
        if existing:
            artist = _artist(conn, existing[0][1]["artist_id"])
            if artist["name"] == name and {c["id"] for c in artist["accounts"]} == set(ids):
                return artist
            raise _already_linked(*existing[0])
        cursor = conn.execute("INSERT INTO artists(name) VALUES(?) RETURNING id", (name,))
        artist_id = cursor.fetchone()["id"]
        cursor.close()
        conn.executemany(
            "INSERT INTO artist_accounts(creator_id,artist_id) VALUES(?,?)",
            [(cid, artist_id) for cid in ids],
        )
        return _artist(conn, artist_id)


def link_account(ctx: Context, artist_id: int, creator_id: str) -> Artist:
    with ctx.db.tx() as conn:
        artist = _artist(conn, artist_id)
        owner = _account_owner(conn, creator_id)
        if owner["artist_id"] == artist_id:
            return artist
        if owner["artist_id"] is not None:
            raise _already_linked(creator_id, owner)
        conn.execute(
            "INSERT INTO artist_accounts(creator_id,artist_id) VALUES(?,?)",
            (creator_id, artist_id),
        )
        return _artist(conn, artist_id)


def unlink_account(ctx: Context, artist_id: int, creator_id: str) -> Artist:
    with ctx.db.tx() as conn:
        conn.execute(
            "DELETE FROM artist_accounts WHERE artist_id=? AND creator_id=?",
            (artist_id, creator_id),
        )
        return _artist(conn, artist_id)


def artist_detail(
    ctx: Context, artist_id: int, service: str | None = None, limit: int = 100, offset: int = 0
) -> ArtistDetail:
    if service and service not in PLATFORMS:
        raise ValueError("Choose FANBOX or Patreon.")
    if not 1 <= limit <= 250 or not 0 <= offset < 2**63:
        raise ValueError("Invalid timeline page.")
    service = service or None
    with ctx.db.connect() as conn:
        conn.execute("BEGIN")
        artist = _artist(conn, artist_id)
        joined = """
            FROM artist_accounts aa
            JOIN creators c ON c.id=aa.creator_id
            JOIN posts p ON p.creator_id=c.id
            WHERE aa.artist_id=? AND (? IS NULL OR c.service=?)
        """
        args = (artist_id, service, service)
        total = conn.execute("SELECT COUNT(*) " + joined, args).fetchone()[0]
        rows = conn.execute(
            "SELECT p.creator_id, p.post_id, c.service, p.title, p.published, p.local_done "
            + joined
            + " ORDER BY p.published DESC, p.creator_id, p.post_id LIMIT ? OFFSET ?",
            (*args, limit, offset),
        ).fetchall()
    posts: list[TimelinePost] = [
        {
            "creator_id": row["creator_id"],
            "post_id": row["post_id"],
            "service": row["service"],
            "title": row["title"],
            "published": row["published"],
            "local_done": bool(row["local_done"]),
        }
        for row in rows
    ]
    return {**artist, "posts": posts, "total": total}
