"""Offline fixtures run through the same search and download code as a signed-in profile."""

import asyncio
import io
import zipfile
from collections.abc import AsyncGenerator
from datetime import datetime

from .config import ROOT
from .store import Item, Store

CHATS = [
    "Japan Travel Club",
    "Photo Collective",
    "Travel Library",
    "Kansai Foodies",
    "Pixel Studio",
    "Language Lab",
    "Trail Notes",
]
AUTHORS = ["Kai", "Mika", "Haru", "Yuki", "Leo", "Aria"]
PHOTO = ROOT / "web/assets/kyoto.jpg"


def payload(name: str) -> bytes:
    if name.endswith(".jpg"):
        return PHOTO.read_bytes()
    content = f"# {name.rsplit('.', 1)[0]}\n\nDemo itinerary\n\nKyoto Station, Kiyomizu-dera, Gion, Arashiyama.\n".encode()
    if not name.endswith(".zip"):
        return content
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("Itinerary.md", content)
        z.writestr("Kiyomizu.jpg", PHOTO.read_bytes())
    return buf.getvalue()


class Demo:
    async def chunks(self, item: dict, offset: int) -> AsyncGenerator[bytes]:
        data = payload(item["file"])
        for pos in range(offset, len(data), 16384):
            await asyncio.sleep(0.12)
            yield data[pos : pos + 16384]


def seed(store: Store) -> None:
    for i, name in enumerate(CHATS):
        store.chat(str(i + 1), name, "Group")
    items = []

    def add(
        g: int, p: int, stamp: str, body: str, file: str = "", link: str = "", locked: bool = False
    ) -> None:
        sent = int(datetime.fromisoformat(f"2026-{stamp}").timestamp())
        items.append(
            Item(
                key=f"{g}:{sent}",
                chat=str(g),
                mid=sent,
                sent=sent,
                sender=str(p),
                author=AUTHORS[p],
                body=body,
                file=file,
                link=link,
                media=str(sent) if file else "",
                size=len(payload(file)) if file else 0,
                locked=int(locked),
                url="",
            )
        )

    add(1, 4, "12-12 10:28", "Are the leaves still red this weekend?")
    add(1, 1, "12-12 10:36", "Kiyomizu-dera last week. Perfect timing!", "Kiyomizu.jpg")
    add(
        1,
        0,
        "12-12 10:42",
        "My Kyoto fall guide is ready! It includes routes and train connections.",
        "Kyoto Fall Guide 2026.zip",
    )
    add(1, 2, "12-12 10:45", "Just in time for my trip. Thank you!")
    add(2, 1, "12-12 09:18", "Try Ninenzaka before 7 am for soft light and quiet streets in Kyoto.")
    add(3, 2, "12-11 21:36", "Offline maps for Kyoto, Osaka and Nara.", "Kansai Transport Maps.zip")
    add(
        4,
        3,
        "12-11 18:05",
        "My favorite matcha stop in Kyoto, just around the corner from Gion.",
        "",
        "https://maps.google.com/?q=Gion+Kyoto",
    )
    add(
        1,
        4,
        "12-11 15:20",
        "From Kyoto Station, take the JR line to Arashiyama. It takes about 20 minutes.",
    )
    add(2, 0, "12-10 22:08", "Here is the set I mentioned yesterday.", "Kyoto Street Photos.zip")
    add(
        1,
        3,
        "12-10 13:10",
        "A five-day plan with a free afternoon for shopping.",
        "Kyoto Itinerary.md",
    )
    add(6, 2, "12-09 19:24", "How do you ask for directions to Kyoto Station?")
    add(
        3,
        1,
        "12-08 12:19",
        "Check the Kyoto visitor guide before heading out.",
        "",
        "https://kyoto.travel/en/",
    )
    add(7, 4, "12-06 08:03", "Anyone interested in the Kyoto Trail this weekend?")
    add(1, 0, "12-04 17:05", "A few indoor alternatives for rainy days.", "Kyoto Museums.md")
    add(5, 1, "12-03 16:05", "Colors inspired by the temples in Kyoto.", "Autumn Palette.zip")
    add(
        1,
        2,
        "11-27 11:15",
        "Check the last Kyoto bus before heading out.",
        "",
        "https://www.city.kyoto.lg.jp/kotsu/",
    )
    add(1, 4, "11-25 13:50", "Kyoto in November, shot from the lookout.", "Temple View.jpg")
    add(4, 3, "11-21 18:07", "The ramen street at Kyoto Station stays open late.")
    for i, file in enumerate(
        [
            "Osaka Metro.md",
            "Nara Park.zip",
            "Airport Express.md",
            "Kobe Lights.zip",
            "Budget.md",
            "Rail Pass.md",
            "Night Market.zip",
            "Hakone.md",
            "Train Notes.md",
            "Hokkaido.md",
            "Sapporo.md",
            "Tokyo Metro.md",
            "Packing List.md",
            "Kansai.zip",
        ]
    ):
        add(1, i % 6, f"11-{20 - i:02d} 12:20", "Save a copy for the journey.", file, locked=i == 7)
    store.save(items)
    with store.db:
        store.db.execute("UPDATE chats SET complete=1")
