import sqlite3
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import TypedDict


def norm(value: str) -> str:
    return unicodedata.normalize("NFKC", value).lower()


class Item(TypedDict):
    key: str
    chat: str
    mid: int
    sent: int
    sender: str
    author: str
    body: str
    link: str
    file: str
    size: int
    media: str
    locked: int
    url: str


class Store:
    def __init__(self, index: Path, state: Path):
        for path in (index, state):
            path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(index)
        self.db.row_factory = sqlite3.Row
        self.db.execute("ATTACH DATABASE ? AS saved", (str(state),))
        self.db.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS chats(
          id TEXT PRIMARY KEY, title TEXT, kind TEXT, synced INTEGER DEFAULT 0,
          oldest INTEGER DEFAULT 0, complete INTEGER DEFAULT 0, blocked INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS messages(
          key TEXT UNIQUE, chat TEXT, mid INTEGER, sent INTEGER, sender TEXT, author TEXT,
          body TEXT, link TEXT, file TEXT, size INTEGER, media TEXT, locked INTEGER, url TEXT,
          kind TEXT, ext TEXT, content TEXT);
        CREATE INDEX IF NOT EXISTS by_chat ON messages(chat,mid);
        CREATE INDEX IF NOT EXISTS by_date ON messages(sent DESC);
        CREATE INDEX IF NOT EXISTS by_kind ON messages(kind,chat);
        CREATE VIRTUAL TABLE IF NOT EXISTS terms USING fts5(content,tokenize='trigram');
        CREATE TRIGGER IF NOT EXISTS add_terms AFTER INSERT ON messages BEGIN
          INSERT INTO terms(rowid,content) VALUES(new.rowid,new.content); END;
        CREATE TRIGGER IF NOT EXISTS change_terms AFTER UPDATE OF content ON messages
          WHEN old.content != new.content BEGIN
          UPDATE terms SET content=new.content WHERE rowid=new.rowid; END;
        CREATE TRIGGER IF NOT EXISTS drop_terms AFTER DELETE ON messages BEGIN
          DELETE FROM terms WHERE rowid=old.rowid; END;
        CREATE TABLE IF NOT EXISTS saved.stars(key TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS saved.jobs(
          key TEXT PRIMARY KEY, file TEXT, title TEXT, size INTEGER, media TEXT,
          folder TEXT, path TEXT DEFAULT '', status TEXT DEFAULT 'Queued',
          done INTEGER DEFAULT 0, error TEXT DEFAULT '');
        """)

    def save(self, items: list[Item]) -> None:
        with self.db:
            for item in items:
                values = dict(item)
                values.update(
                    kind="Files" if item["file"] else "Links" if item["link"] else "Messages",
                    ext=Path(item["file"]).suffix.lower().lstrip("."),
                    content=norm("\n".join((item["body"], item["file"], item["link"]))),
                )
                columns = ",".join(values)
                placeholders = ",".join("?" for _ in values)
                updates = ",".join(f"{name}=excluded.{name}" for name in values if name != "key")
                self.db.execute(
                    f"INSERT INTO messages({columns}) VALUES({placeholders}) ON CONFLICT(key) DO UPDATE SET {updates}",
                    tuple(values.values()),
                )

    def chat(self, key: str, title: str, kind: str, blocked: bool = False) -> None:
        with self.db:
            self.db.execute(
                """INSERT INTO chats(id,title,kind,blocked) VALUES(?,?,?,?)
             ON CONFLICT(id) DO UPDATE SET title=excluded.title,kind=excluded.kind,blocked=excluded.blocked""",
                (key, title, kind, blocked),
            )

    def item(self, key: str) -> sqlite3.Row:
        row = self.db.execute(
            "SELECT m.*, c.title,c.blocked FROM messages m JOIN chats c ON c.id=m.chat WHERE key=?",
            (key,),
        ).fetchone()
        if row is None:
            raise ValueError("This message is no longer indexed. Sync its chat again.")
        return row

    def context(self, key: str) -> list[dict]:
        item = self.item(key)

        def neighbors(before: bool) -> list[dict]:
            op, order = ("<", "DESC") if before else (">=", "ASC")
            sql = f"SELECT {FIELDS} FROM {SOURCE} WHERE chat=? AND mid{op}? ORDER BY mid {order} LIMIT 20"
            return [dict(r) for r in self.db.execute(sql, (item["chat"], item["mid"]))]

        return neighbors(True)[::-1] + neighbors(False)

    def search(self, q: dict, selection: bool = False) -> dict:
        where: list[str] = []
        args: list[str | int] = []
        if q.get("chat"):
            where.append("chat=?")
            args.append(str(q["chat"]))
        if q.get("stars"):
            where.append("m.key IN (SELECT key FROM saved.stars)")
        if q.get("author"):
            where.append("instr(lower(author),?)>0")
            args.append(str(q["author"]).lower())
        for field, op in (("start", ">="), ("end", "<=")):
            if q.get(field):
                where.append(f"date(sent,'unixepoch','localtime'){op}?")
                args.append(datetime.strptime(q[field], "%Y-%m-%d").date().isoformat())
        if q.get("ext"):
            exts = str(q["ext"]).lower().split(",")[:30]
            where.append("ext IN (" + ",".join("?" for _ in exts) + ")")
            args.extend(exts)
        if q.get("min"):
            where.append("size>=? AND file!=''")
            args.append(int(float(q["min"]) * 1048576))
        text = norm(str(q.get("q", "")).strip())
        words = [text] if q.get("mode") == "Phrase" and text else text.split()
        if len(words) > 32 or len(text) > 1000:
            raise ValueError("Search up to 32 terms or 1,000 characters at once.")
        matches = []
        for term in words:
            # Trigrams cannot match one- or two-character words. Keep these literal.
            if len(term) >= 3:
                matches.append("m.rowid IN (SELECT rowid FROM terms WHERE terms MATCH ?)")
                args.append('"' + term.replace('"', '""') + '"')
            else:
                matches.append("instr(content,?)>0")
                args.append(term)
        if matches:
            where.append("(" + (" OR " if q.get("mode") == "Any" else " AND ").join(matches) + ")")
        clause = " AND ".join(where) or "1"
        tab = q.get("tab", "All")
        if selection:
            return {
                "keys": [
                    list(r)
                    for r in self.db.execute(
                        f"""SELECT m.key,size,media FROM {SOURCE}
            WHERE {clause} AND m.kind='Files' AND NOT m.locked AND NOT c.blocked""",
                        args,
                    )
                ]
            }
        counts = {
            r[0]: r[1]
            for r in self.db.execute(
                f"SELECT m.kind,count(*) FROM {SOURCE} WHERE {clause} GROUP BY m.kind", args
            )
        }
        counts["All"] = sum(counts.values())
        if tab != "All":
            clause += " AND m.kind=?"
            args.append(str(tab))
        order = {"Oldest": "sent ASC", "Largest": "size DESC, sent DESC"}.get(
            str(q.get("sort")), "sent DESC"
        )
        limit = max(1, min(int(q.get("limit", 40)), 100))
        offset = max(0, int(q.get("offset", int(q.get("page", 0)) * limit)))
        results = self.db.execute(
            f"""SELECT {FIELDS} FROM {SOURCE} WHERE {clause}
          ORDER BY {order},m.rowid DESC LIMIT ? OFFSET ?""",
            [*args, limit, offset],
        )
        return {"rows": [dict(r) for r in results], "counts": counts}


SOURCE = "messages m JOIN chats c ON m.chat=c.id"
FIELDS = """m.key,chat,mid,sent,sender,author,body,link,file,size,media,(locked OR blocked) AS locked,
 url,m.kind,ext,c.title,EXISTS(SELECT 1 FROM saved.stars s WHERE s.key=m.key) AS star"""
