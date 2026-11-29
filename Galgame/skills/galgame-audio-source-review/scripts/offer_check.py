from __future__ import annotations

import json
import re
import time
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from offer_links import listing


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


def yen(value) -> int:
    match = re.fullmatch(r"(?:¥\s*)?([\d,]+)(?:\s*円)?", str(value).strip())
    return int(match[1].replace(",", "")) if match else 0


def products(value):
    if isinstance(value, list):
        for item in value:
            yield from products(item)
    elif isinstance(value, dict):
        if value.get("@type") == "Product":
            yield value
        yield from products(value.get("@graph"))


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
    if re.search(r"商品が見つかりません|この商品は削除され|商品は存在しません|指定されたオークションは存在しません", body[:2600]):
        return Check("掲載が終了したか、商品ページが削除されています。", "removed")
    lines = [line.strip() for line in body.splitlines() if line.strip()]
    if target.site == "suruga":
        if "商品詳細情報" not in body or target.item not in body:
            return Check("対象商品の管理番号と詳細情報を確認できませんでした。")
        if has_cart:
            price = next((yen(match[1]) for line in lines if (match := re.fullmatch(r"(?:中古|新品|予約)\s+([\d,]+)円\s*[（(]税込[）)](?:\s+在庫数[：:]\s*\d+)?", line))), 0)
            if price:
                return Check("価格と購入ボタンを確認しました。", "available", price, "按卖家、收货地及订单金额")
        if re.search(r"(?:申し訳ございません。?\s*)?品切れ中(?:です)?|現在(?:、)?在庫がございません", body):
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
            if not isinstance(offer, dict):
                continue
            offer_url = offer.get("url") or item.get("url")
            if offer_url and listing(offer_url) != target:
                continue
            if item.get("productID") and target.site == "mercari" and item["productID"] != target.item.split("/")[-1]:
                continue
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
        if re.search(r"オークションは終了しました|このオークションは終了|落札されました", body):
            return Check("オークションが終了しています。", "sold")
        end = offer.get("priceValidUntil")
        try:
            if end and datetime.fromisoformat(end) <= datetime.now(timezone.utc):
                return Check("商品ページに表示された終了日時を過ぎています。", "sold")
        except (ValueError, TypeError):
            return Check("オークションの終了日時を確認できませんでした。")
        if not re.search(r"終了予定|入札する|今すぐ落札", body):
            return Check("入札・購入できる状態を確認できませんでした。")
    elif target.site == "mercari" and not offer:
        if re.search(r"(?:^|\n)(?:売り切れました|売り切れ|SOLD OUT)(?:\n|$)", body):
            return Check("出品ページに売り切れと表示されています。", "sold")
    elif target.site == "yahoo-flea" and not offer:
        if re.search(r"この商品は売り切れました|この商品は購入できません", body):
            return Check("この商品は購入できないと表示されています。", "removed")

    price = yen(offer.get("price"))
    if availability not in {"InStock", "LimitedAvailability", "OnlineOnly"} or offer.get("priceCurrency") != "JPY" or not price:
        return Check("販売状況または日本円の価格を確認できませんでした。")
    if target.site == "yahoo-auction":
        # Distinguish the fixed buyout from the current bid even when both appear.
        fixed = re.search(r"(?:^|\n)即決\s*\n?\s*([\d,]+)円(?:\s|\n|$)", body)
        current = re.search(r"(?:^|\n)現在\s*\n?\s*([\d,]+)円(?:\s|\n|$)", body)
        if fixed:
            mode = "一口价"
            price = yen(fixed[1])
        elif current:
            mode = "当前出价"
            price = yen(current[1])
        else:
            return Check("価格の表示はありますが、即決価格と現在価格を区別できませんでした。")
        shipping_area = body.partition("商品情報")[0].partition("送料")[-1][:220]
        postage = re.search(r"(?:運賃|送料|全国一律)\s*[：:]?\s*([\d,]+)円", shipping_area)
        shipping = "包邮" if re.search(r"送料無料|出品者負担", shipping_area) else f"运费 ¥{yen(postage[1]):,}" if postage else "运费见商品页"
        return Check("開催中のオークションの価格を確認しました。", "available", price, shipping, mode)
    if target.site == "yahoo-flea":
        return Check("販売中であることと価格を確認しました。", "available", price, "包邮", "雅虎闲置交易")
    if target.site == "mercari":
        header = body.partition("商品の説明")[0]
        charge = re.search(r"送料\s*¥\s*([\d,]+)(?:\s*[~～〜]\s*([\d,]+))?", header)
        if "送料込み" in header:
            shipping = "包邮"
        elif charge and not charge[2]:
            shipping = f"运费 ¥{yen(charge[1]):,}"
        elif charge:
            shipping = f"运费 ¥{yen(charge[1]):,} 至 ¥{yen(charge[2]):,}"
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
        current.update(status=result.status, checkedAt=now.date().isoformat())
        if result.status == "available":
            base = re.sub(r"\s*·\s*(?:当前出价|一口价|フリマ|雅虎闲置交易)$", "", current.get("saleType", "出品"))
            current.update(price=f"¥{result.price:,}", shipping=result.shipping,
                           saleType=f"{base} · {result.price_mode}" if result.price_mode else base)
            if current["price"] != row.get("price"):
                current.pop("priceForTarget", None)
        elif current.get("price"):
            current["historicalPrice"] = current.pop("price")
            current.pop("priceForTarget", None)
    return current

