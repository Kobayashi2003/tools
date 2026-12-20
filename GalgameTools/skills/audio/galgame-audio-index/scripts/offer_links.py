from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import parse_qs, urlsplit

SURUGA = "www.suruga-ya.jp"


@dataclass(frozen=True)
class Listing:
    site: str
    item: str
    shop: str = ""


def listing(url: str) -> Listing | None:
    if not isinstance(url, str):
        return None
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    if parts.scheme != "https" or parts.netloc != parts.hostname:
        return None
    host, path = parts.hostname, parts.path.rstrip("/")
    if host == SURUGA and (match := re.fullmatch(r"/product/detail/(\d{9})", path)):
        shop = parse_qs(parts.query).get("tenpo_cd", [""])[0]
        if shop and not shop.isdecimal():
            return None
        return Listing("suruga", match[1], shop)
    if host == "www.suruga-ya.com" and (match := re.fullmatch(r"/(?:[a-z]{2}/)?product/(\d{9})", path)):
        return Listing("suruga-global", match[1])
    if host == "jp.mercari.com" and (match := re.fullmatch(r"/(?:en/)?(item/m\d+|shops/product/[A-Za-z0-9]+)", path)):
        return Listing("mercari", match[1])
    if host == "auctions.yahoo.co.jp" and (match := re.fullmatch(r"/(?:jp/)?auction/([a-zA-Z0-9]+)", path)):
        return Listing("yahoo-auction", match[1])
    if host == "paypayfleamarket.yahoo.co.jp" and (match := re.fullmatch(r"/item/(z\d+)", path)):
        return Listing("yahoo-flea", match[1])
    return None


def offer_targets(entry: dict) -> dict[str, list[tuple[str, dict]]]:
    """Check a URL once while keeping every eligible row, including old store aliases."""
    targets = {}
    for store, rows in entry.get("offers", {}).items():
        for row in rows:
            url = row.get("url")
            if row["status"] not in {"buyback", "not_applicable"} and listing(url):
                targets.setdefault(url, []).append((store, row))
    return targets
