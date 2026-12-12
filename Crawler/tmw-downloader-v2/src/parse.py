"""Read book recommendations that carry an archive share button."""

import re

from .models import FileEntry, Rec, snowflake_time

# 0 default, 19 reply. The rest are joins, pins, boosts -- channel furniture.
CONTENT_TYPES = {0, 19}
ARCHIVE_APP = "1552132395681972265"
ARCHIVE_BUTTON = re.compile(r"share:[0-9]+")
BOLD_TITLE = re.compile(r"\*\*([^\n*]+)\*\*")
CHANNEL_KINDS = {
    "book-recommendations": "Book",
    "manga-recommendations": "Manga",
    "audio-recommendations": "Audio book",
    "vn-recommendations": "Visual novel",
}

# The labels the bot writes. A line starting with any of these opens a field;
# every other line continues the one above it.
LABELS = {
    "recommender": "recommender",
    "type": "type",
    "series title": "title",
    "book titles": "titles",
    "book title": "titles",
    "title": "title",
    "volumes": "volumes",
    "volume": "volumes",
    "additional description": "description",
    "description": "description",
}
LABEL_RE = re.compile(r"^\s*([A-Za-z][A-Za-z ]{1,28}?)\s*:\s*(.*)$")
MENTION_RE = re.compile(r"^<@!?(\d+)>$")

# Type is written as an English name followed by its Japanese equivalents, and
# sometimes an initialism: `Light Novel LN ラノベ ライトノベル`. The English head
# is the label worth showing; the rest is the same word again.
CJK_RE = re.compile(r"[぀-ヿ㐀-䶵一-鿿ａ-ｚＡ-Ｚ]")


def _fold_kind(text: str) -> str:
    """`Light Novel LN ラノベ ライトノベル` -> `Light Novel`."""
    head = CJK_RE.split(text or "", 1)[0].strip(" 　/|-–—")
    if not head:
        return (text or "").strip()
    words = head.split()
    # Drop a trailing initialism -- `LN` after `Light Novel` -- but never when
    # it is the only thing there, because `VN` on its own is the whole label.
    if len(words) > 1 and words[-1].isupper() and len(words[-1]) <= 3:
        words = words[:-1]
    head = " ".join(words)
    # `subtitles` and `Subtitles` are one kind; the bot is not consistent.
    return head[:1].upper() + head[1:] if head else text.strip()


def kind_key(text: str) -> str:
    """`Non-fiction`, `Non fiction` and `Nonfiction` are one kind."""
    return re.sub(r"[^0-9a-z]", "", (text or "").casefold())


def _fields(content: str) -> dict:
    """Read the labelled block. Values keep their line breaks."""
    out, current = {}, None
    blurb: list[str] = []
    for raw in (content or "").replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = raw.rstrip()
        match = LABEL_RE.match(line)
        key = LABELS.get(match.group(1).strip().casefold()) if match else None
        if match and key:
            current = key
            out[key] = match.group(2).strip()
            continue
        if current is None:
            # Before the first label: the bot's one-line aside.
            if line.strip():
                blurb.append(line.strip())
            continue
        if line.strip():
            out[current] = (out[current] + "\n" + line.strip()).strip()
    out["blurb"] = " ".join(blurb)
    return out


def _covers(raw: dict) -> list[FileEntry]:
    attachments = [FileEntry.from_attachment(a) for a in raw.get("attachments") or []]
    return [a for a in attachments if a.is_image]


def _share_button(raw: dict) -> str:
    for row in raw.get("components") or []:
        for item in row.get("components") or [row]:
            custom_id = str(item.get("custom_id") or "")
            if (
                item.get("type") == 2
                and not item.get("disabled")
                and ARCHIVE_BUTTON.fullmatch(custom_id)
            ):
                return custom_id
    return ""


def build_rec(raw: dict, channel_name: str = "") -> Rec | None:
    author = raw.get("author") or {}
    application_id = str(raw.get("application_id") or author.get("id") or "")
    if (
        raw.get("type", 0) not in CONTENT_TYPES
        or not author.get("bot")
        or application_id != ARCHIVE_APP
    ):
        return None
    custom_id = _share_button(raw)
    if not custom_id:
        return None

    content = raw.get("content") or ""
    got = _fields(content)

    who = (got.get("recommender") or "").strip()
    who_id = ""
    mention = MENTION_RE.match(who)
    if mention:
        who_id = mention.group(1)

    titles = [t.strip() for t in (got.get("titles") or "").split("\n") if t.strip()]
    title = (got.get("title") or "").strip()
    if not title and titles:
        # A post that lists filenames instead of a series: the first one names
        # it well enough to read and to search by, and the rest are on the card.
        title = titles[0]

    description = content.replace("**", "").strip()
    bold_title = BOLD_TITLE.search(content)
    if bold_title:
        title = bold_title.group(1).strip()
    elif not title and description:
        title = description.splitlines()[0][:100]
    kind = (got.get("type") or CHANNEL_KINDS.get(channel_name, "")).strip()
    return Rec(
        message_id=str(raw.get("id", "")),
        author=author.get("global_name") or author.get("username", "") or "unknown",
        application_id=application_id,
        timestamp=snowflake_time(str(raw["id"])),
        recommender=who,
        recommender_id=who_id,
        kind=kind,
        label=_fold_kind(kind),
        title=title,
        titles=titles,
        volumes=(got.get("volumes") or "").strip(),
        description=description,
        custom_id=custom_id,
        covers=_covers(raw),
        reactions=sum(int(r.get("count") or 0) for r in raw.get("reactions") or []),
    )


def why_dropped(messages: list[dict]) -> dict:
    """Count what never became a recommendation, and for which reason.

    A recommendations channel is mostly recommendations, so a poor yield means
    something is being misread rather than that the channel is quiet -- and the
    difference is worth one pass over the cache to find out.
    """
    tally = {"total": len(messages), "system": 0, "human": 0, "no_download": 0, "kept": 0}
    for raw in messages:
        if raw.get("type", 0) not in CONTENT_TYPES:
            tally["system"] += 1
        elif not (raw.get("author") or {}).get("bot"):
            tally["human"] += 1
        elif build_rec(raw) is None:
            tally["no_download"] += 1
        else:
            tally["kept"] += 1
    return tally


def _settle_labels(recs: list[Rec]) -> None:
    """Spell each kind the way the channel spells it most often.

    The bot writes the type from a fixed menu, so folding is nearly always
    exact; this only settles the odd `subtitles` against `Subtitles`.
    """
    spellings = {}
    for rec in recs:
        if rec.label:
            spellings.setdefault(kind_key(rec.label), {}).setdefault(rec.label, 0)
            spellings[kind_key(rec.label)][rec.label] += 1
    for rec in recs:
        table = spellings.get(kind_key(rec.label))
        if table:
            rec.label = max(table, key=table.get)


def build_posts(messages: list[dict], config=None) -> list[Rec]:
    """Oldest first in, oldest first out. Chatter and stickies are dropped."""
    recs: list[Rec] = []
    for raw in sorted(messages, key=lambda m: int(m["id"])):
        rec = build_rec(raw, config.channel_name if config is not None else "")
        if rec is not None:
            recs.append(rec)
    _settle_labels(recs)
    return recs


def apply_names(recs: list[Rec], names: dict) -> None:
    """Put resolved display names on the mentions, in place.

    The bot posts mentions with pings suppressed, so Discord sends the message
    with an empty `mentions` array and the id is all there is. Names are looked
    up separately, over the gateway, and folded in here.
    """
    for rec in recs:
        if rec.recommender_id:
            name = names.get(rec.recommender_id)
            rec.recommender = name or rec.recommender
