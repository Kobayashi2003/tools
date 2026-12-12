from __future__ import annotations

import json
import re
import time
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from unicodedata import normalize
from urllib.parse import urljoin

from offer_links import Listing, listing


@dataclass(frozen=True)
class Check:
    note: str
    status: str = ""
    price: int = 0
    shipping: str = ""
    price_mode: str = ""
    access_limited: bool = False


ACCESS_LIMITS = {
    401: "認証が必要です（HTTP 401）。",
    403: "サイトがアクセスを拒否しました（HTTP 403）。",
    429: "アクセス回数の制限に達しました（HTTP 429）。",
}
CHALLENGE_TEXT = re.compile(
    r"Just a moment|Checking your browser|アクセスが集中|ロボットではない|"
    r"Verify (?:you are|that you are) human|人間であることを確認",
    re.I,
)
SURUGA_INTERVAL = 4.0


def yen(value) -> int | None:
    match = re.fullmatch(r"(?:(?:JPY|JP¥|¥)\s*)?(\d{1,3}(?:,\d{3})+|\d+)(?:\.0+)?(?:\s*円)?",
                         normalize("NFKC", str(value)).strip(), re.I)
    return int(match[1].replace(",", "")) if match else None


def purchase_header(body: str) -> str:
    return re.split(r"(?m)^[ \t]*(?:商品情報|商品の情報|商品の説明|商品詳細情報)[ \t]*\r?$", body, maxsplit=1)[0]


def yahoo_auction_shipping(body: str) -> str:
    header = normalize("NFKC", purchase_header(body))
    lines = [line.strip() for line in header.splitlines() if line.strip()]
    for index, line in enumerate(lines):
        field = re.fullmatch(r"送料(?:\s*:\s*|\s+|(?=\d|¥)|$)(.*)", line)
        if not field:
            continue
        value = field[1]
        if not value and index + 1 < len(lines):
            index += 1
            value = lines[index]
        region = re.fullmatch(r"(?:全国一律|運賃)\s*:?\s*(.*)", value)
        if region:
            value = region[1]
            if not value and index + 1 < len(lines):
                index += 1
                value = lines[index]
        if re.fullmatch(r"(?:送料無料|無料|込み|出品者負担)(?:\s*\(出品者負担\))?", value):
            return "包邮"
        if value.endswith("円") or re.match(r"(?:JPY|JP¥|¥)", value, re.I):
            amount = yen(value)
            continuation = lines[index + 1] if index + 1 < len(lines) else ""
            if amount is not None and not re.match(r"[~〜～\-–—]\s*(?=$|\d|¥|JP¥|JPY)|から|より|以上", continuation, re.I):
                return f"运费 ¥{amount:,}" if amount else "包邮"
        return "运费见商品页"
    return "包邮" if any(line in {"送料無料", "送料込み"} for line in lines) else "运费见商品页"


def products(value):
    if isinstance(value, list):
        for item in value:
            yield from products(item)
    elif isinstance(value, dict):
        if value.get("@type") == "Product":
            yield value
        yield from products(value.get("@graph"))


def matches_product(target: Listing, final_url: str, product: dict, offer: dict) -> bool:
    product_id = product.get("productID")
    links = [link for link in (product.get("url"), offer.get("url")) if link]
    if product_id not in (None, "") and str(product_id) != target.item.rsplit("/", 1)[-1]:
        return False
    try:
        return bool(links or product_id) and all(
            isinstance(link, str) and listing(urljoin(final_url, link) if link.startswith("/") else link) == target
            for link in links
        )
    except ValueError:
        return False


def parse_listing(url: str, final_url: str, http: int, body: str, structured: list[str], has_cart: bool, title: str = "") -> Check:
    target = listing(url)
    if target is None:
        return Check("この販売先の商品ページは確認対象外です。")
    if http in ACCESS_LIMITS:
        return Check(ACCESS_LIMITS[http], access_limited=True)
    if CHALLENGE_TEXT.search(title + "\n" + body[:1000]):
        return Check("サイトに認証画面、またはアクセス制限の案内が表示されました。", access_limited=True)
    if http in {404, 410} and listing(final_url) == target:
        return Check(f"商品ページが見つかりませんでした（HTTP {http}）。", "removed")
    if http != 200:
        return Check(f"商品ページを開けませんでした（HTTP {http}）。前回の結果を残しました。")
    if listing(final_url) != target:
        return Check("商品ページが別のページに移動したため、前回の結果を残しました。")
    if len(body.strip()) < 50:
        return Check("商品情報を読み込めませんでした。")
    header = purchase_header(body)
    if re.search(r"商品が見つかりません|この商品は削除され|商品は存在しません|指定されたオークションは存在しません", (title + "\n" + header)[:2600]):
        return Check("掲載が終了したか、商品ページが削除されています。", "removed")
    if target.site == "suruga":
        if "商品詳細情報" not in body or target.item not in body:
            return Check("対象商品の管理番号と詳細情報を確認できませんでした。")
        if has_cart:
            prices = set()
            for match in re.finditer(r"(?m)^[ \t]*(?:中古|新品|予約)[ \t]+([\d,]+)円[ \t]*[（(]税込[）)](?:[ \t]+在庫数[：:][ \t]*\d+)?[ \t]*\r?$", header):
                price = yen(match[1])
                if price:
                    prices.add(price)
            if len(prices) > 1:
                return Check("対象商品の価格を一つに特定できませんでした。前回の結果を残しました。")
            if prices:
                return Check("価格と購入ボタンを確認しました。", "available", prices.pop(), "按卖家、收货地及订单金额")
        if re.search(r"(?:申し訳ございません。?\s*)?品切れ中(?:です)?|現在(?:、)?在庫がございません", header):
            return Check("商品ページに在庫切れと表示されています。", "out_of_stock")
        return Check("価格と購入ボタンの両方は確認できませんでした。")

    offers = []
    for raw in structured:
        try:
            nodes = list(products(json.loads(raw)))
        except ValueError:
            continue
        for item in nodes:
            offer = item.get("offers")
            if not isinstance(offer, dict) or not matches_product(target, final_url, item, offer):
                continue
            if offer not in offers:
                offers.append(offer)
    if len(offers) > 1:
        return Check("価格が複数表示されています。商品ページで確認してください。")
    offer = offers[0] if offers else {}
    availability = str(offer.get("availability", "")).rsplit("/", 1)[-1]
    if availability in {"SoldOut", "Discontinued"}:
        return Check("販売が終了しています。", "sold" if availability == "SoldOut" else "removed")
    if availability == "OutOfStock" and target.site in {"mercari", "yahoo-flea", "suruga-global"}:
        if target.site == "yahoo-flea" or target.site == "mercari" and target.item.startswith("item/"):
            return Check("売り切れを確認しました。", "sold")
        return Check("商品ページに在庫切れと表示されています。", "out_of_stock")

    if target.site == "yahoo-auction":
        if re.search(r"オークションは終了しました|このオークションは終了|落札されました", header):
            return Check("オークションが終了しています。", "sold")
        end = offer.get("priceValidUntil")
        try:
            if end and datetime.fromisoformat(end) <= datetime.now(timezone.utc):
                return Check("商品ページに表示された終了日時を過ぎています。", "sold")
        except (ValueError, TypeError):
            return Check("オークションの終了日時を確認できませんでした。")
        if not re.search(r"終了予定|入札する|今すぐ落札", header):
            return Check("入札・購入できる状態を確認できませんでした。")
    elif target.site == "mercari" and not offer:
        if re.search(r"(?:^|\n)(?:売り切れました|売り切れ|SOLD OUT)(?:\n|$)", header):
            return Check("出品ページに売り切れと表示されています。", "sold")
    elif target.site == "yahoo-flea" and not offer:
        if re.search(r"この商品は売り切れました|この商品は購入できません", header):
            return Check("この商品は購入できないと表示されています。", "removed")

    if not offer:
        return Check("対象商品の販売情報を特定できなかったため、前回の結果を残しました。")
    price = yen(offer.get("price"))
    if availability not in {"InStock", "LimitedAvailability", "OnlineOnly"} or offer.get("priceCurrency") != "JPY" or not price:
        return Check("販売状況または日本円の価格を確認できませんでした。")
    if target.site == "yahoo-auction":
        # Distinguish the fixed buyout from the current bid even when both appear.
        fixed = re.search(r"(?:^|\n)即決\s*\n?\s*([\d,]+)円(?:\s|\n|$)", header)
        current = re.search(r"(?:^|\n)現在\s*\n?\s*([\d,]+)円(?:\s|\n|$)", header)
        amount = fixed or current
        price = yen(amount[1]) if amount else None
        if not price:
            return Check("価格の表示はありますが、即決価格と現在価格を区別できませんでした。")
        mode = "一口价" if fixed else "当前出价"
        return Check("開催中のオークションの価格を確認しました。", "available", price, yahoo_auction_shipping(body), mode)
    if target.site == "yahoo-flea":
        return Check("販売中であることと価格を確認しました。", "available", price, "包邮", "雅虎闲置交易")
    if target.site == "mercari":
        charge = re.search(r"送料\s*¥\s*([\d,]+)(?:\s*[~～〜]\s*([\d,]+))?", header)
        minimum = yen(charge[1]) if charge else None
        maximum = yen(charge[2]) if charge else None
        if "送料込み" in header:
            shipping = "包邮"
        elif minimum is not None and maximum is not None:
            shipping = f"运费 ¥{minimum:,} 至 ¥{maximum:,}"
        elif charge and not charge[2] and minimum is not None:
            shipping = f"运费 ¥{minimum:,}"
        elif "着払い" in header:
            shipping = "运费到付"
        else:
            shipping = "运费见商品页"
        return Check("販売中であることと価格を確認しました。", "available", price, shipping)
    return Check("販売中であることと日本円の価格を確認しました。", "available", price, "运费见商品页")


@contextmanager
def browser_checks():
    from playwright.sync_api import Error, sync_playwright

    with sync_playwright() as playwright:
        # A standard Chrome page is needed for the shops that render product data with JavaScript.
        browser = playwright.chromium.launch(channel="chrome", headless=False, args=["--start-minimized"])
        context = browser.new_context(locale="ja-JP", accept_downloads=False, service_workers="block")
        page = context.new_page()
        page.route("**/*", lambda route: route.abort()
                   if route.request.resource_type in {"image", "media", "font"} else route.continue_())

        next_start = {}

        def check(url: str) -> Check:
            target = listing(url)
            site = target.site if target else ""
            remaining = next_start.get(site, 0.0) - time.monotonic()
            if remaining > 0:
                time.sleep(remaining)
            try:
                response = page.goto(url, wait_until="domcontentloaded", timeout=16000)
                http = response.status if response else 0
                if http in ACCESS_LIMITS:
                    return parse_listing(url, response.url, http, "", [], False)
                if response and response.status == 200 and target and target.site == "mercari":
                    try:
                        page.locator('script[type="application/ld+json"]').first.wait_for(state="attached", timeout=9500)
                    except Error:
                        pass
                result = parse_listing(
                    url, page.url, response.status if response else 0,
                    page.locator("body").inner_text(timeout=5000),
                    page.locator('script[type="application/ld+json"]').all_text_contents(),
                    page.locator("button.btn_buy.cart1:visible:enabled").count() > 0,
                    page.title(),
                )
            except Error:
                result = Check("商品ページを読み込めませんでした。接続状況を確認して、再度お試しください。")
            finally:
                if site.startswith("suruga"):
                    next_start[site] = time.monotonic() + SURUGA_INTERVAL
                else:
                    time.sleep(0.6)
            return result

        try:
            yield check
        finally:
            browser.close()


def apply_check(row: dict, result: Check) -> dict:
    current = dict(row)
    now = datetime.now(timezone(timedelta(hours=8)))
    current["refreshCheck"] = {
        "attemptedAt": now.isoformat(timespec="minutes"),
        "confirmed": bool(result.status),
        "note": result.note,
        "originalCheckedAt": row.get("refreshCheck", {}).get("originalCheckedAt", row.get("checkedAt")),
    }
    if result.access_limited:
        current["refreshCheck"]["accessLimited"] = True
    if result.status:
        checked_at = now.date().isoformat()
        current.update(status=result.status, checkedAt=checked_at)
        if not current.get("note"):
            current["note"] = result.note
            current["refreshCheck"]["originalCheckedAt"] = checked_at
        if result.status == "available":
            base = re.sub(r"\s*·\s*(?:当前出价|一口价|フリマ|雅虎闲置交易)$", "", current.get("saleType", "出品"))
            current.update(shipping=result.shipping, saleType=f"{base} · {result.price_mode}" if result.price_mode else base)
            if yen(row.get("price")) != result.price:
                current["price"] = f"¥{result.price:,}"
                current.pop("priceForTarget", None)
        elif current.get("price"):
            current["historicalPrice"] = current.pop("price")
            current.pop("priceForTarget", None)
    return current

