import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from build_index import build
from offer_check import Check, parse_listing, yahoo_auction_shipping
from refresh_offers import RefreshServer


AUCTION = "https://auctions.yahoo.co.jp/jp/auction/a123456789"
FLEA = "https://paypayfleamarket.yahoo.co.jp/item/z123456789"
PRODUCT_BODY = "商品情報\nこのページにはテスト用の商品説明と購入方法の情報のみを掲載しています。価格または在庫の表示を確認します。"


def product_document(**product_fields):
    product = {"@type": "Product", "offers": {"price": 2000, "priceCurrency": "JPY",
                                              "availability": "https://schema.org/InStock"}}
    product.update(product_fields)
    return json.dumps(product)


class ListingChecks(unittest.TestCase):
    def test_yahoo_shipping_accepts_fixed_amounts_only(self):
        for body, expected in (
            ("送料 ¥700", "送料 ¥700"),
            ("送料 全国一律 １，２００円", "送料 ¥1,200"),
            ("送料\n全国一律\n700円", "送料 ¥700"),
            ("送料 700円\n---\n配送方法", "送料 ¥700"),
            ("送料 700円\nおすすめ商品\n送料無料", "送料 ¥700"),
            ("送料 0円", "送料無料"),
            ("送料 700円〜1,200円", "送料は商品ページを参照"),
            ("送料 700円\n～1,200円", "送料は商品ページを参照"),
            ("送料\n700円\nから", "送料は商品ページを参照"),
            ("送料\n全国一律\n700円\n～1,200円", "送料は商品ページを参照"),
        ):
            with self.subTest(body=body):
                self.assertEqual(yahoo_auction_shipping(body), expected)

    def test_structured_offer_must_refer_to_requested_item(self):
        for url, fields, status in (
            (FLEA, {"productID": "z123456789"}, "available"),
            (FLEA, {"url": "/item/z123456789"}, "available"),
            (FLEA, {"productID": "z999999999"}, ""),
            (FLEA, {"productID": "z999999999", "url": FLEA}, ""),
            (FLEA, {"productID": "z123456789", "url": "/item/z999999999"}, ""),
            (FLEA, {"url": "//["}, ""),
            (FLEA, {"url": "#recommendation"}, ""),
            (FLEA, {}, ""),
            ("https://jp.mercari.com/item/m123456789", {"productID": "m123456789"}, "available"),
            ("https://www.suruga-ya.com/en/product/123456789", {"productID": 123456789}, "available"),
        ):
            with self.subTest(url=url, fields=fields):
                result = parse_listing(url, url, 200, PRODUCT_BODY, [product_document(**fields)], False)
                self.assertEqual(result.status, status)

    def test_auction_keeps_buyout_distinct_from_current_bid(self):
        body = "現在 1,500円\n即決 2,000円\n送料 700円\n今すぐ落札\n" + PRODUCT_BODY
        result = parse_listing(AUCTION, AUCTION, 200, body, [product_document(url=AUCTION)], False)
        self.assertEqual((result.status, result.price, result.shipping, result.price_mode),
                         ("available", 2000, "送料 ¥700", "即決"))

    def test_recommended_auction_does_not_change_current_listing(self):
        body = "現在\n2,000円\n送料 700円\n入札する\n" + PRODUCT_BODY
        body += "\nおすすめ商品\nこのオークションは終了しました\n即決 900円"
        result = parse_listing(AUCTION, AUCTION, 200, body, [product_document(url=AUCTION)], False)
        self.assertEqual((result.status, result.price, result.price_mode), ("available", 2000, "現在価格"))
        ended = parse_listing(AUCTION, AUCTION, 200, "このオークションは終了しました\n" + PRODUCT_BODY, [], False)
        self.assertEqual(ended.status, "sold")

    def test_suruga_requires_unambiguous_price(self):
        url = "https://www.suruga-ya.jp/product/detail/123456789?tenpo_cd=1000"
        details = "\n商品詳細情報\n管理番号 123456789\n商品の説明を表示しています。購入前に詳細をご確認ください。"
        unambiguous = parse_listing(url, url, 200, "中古 1,000円 (税込)" + details, [], True)
        self.assertEqual((unambiguous.status, unambiguous.price), ("available", 1000))
        ambiguous = parse_listing(url, url, 200, "中古 1,000円 (税込)\n中古 3,000円 (税込)" + details, [], True)
        self.assertEqual(ambiguous.status, "")


class RefreshReport(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.folder = Path(scratch.name).resolve()
        self.source = self.folder / "メディア索引資料" / "完全整理.json"
        self.source.parent.mkdir()
        self.server = RefreshServer(self.folder, 0)
        self.addCleanup(self.server.server_close)
        self.title = "未所持メディア一覧（完全整理）"

    def prepare(self, old):
        data = {"company": "Sample", "title": self.title, "checkedAt": "2026-12-06",
                "combined": True, "storageId": "main", "refreshEnabled": True,
                "entries": [{"id": "fixture", "company": "Sample", "title": "Fixture", "work": "Sample",
                             "section": "audio.main", "categories": ["drama"], "localState": "missing", "offers": {"Yahoo!オークション": [old]}}]}
        self.source.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        build(self.source, self.folder)
        return self.select()

    def select(self):
        return self.server.select({"index": self.title, "ids": ["fixture"], "urls": [AUCTION]})

    def refresh(self, old, check):
        source, targets = self.prepare(old)
        updated, outcomes, skipped = self.server.merge(source, targets, {AUCTION: check})
        self.assertEqual(skipped, 0)
        saved = json.loads(source.read_bytes())["entries"][0]["offers"]["Yahoo!オークション"][0]
        self.assertEqual(saved, updated["fixture"]["offers"]["Yahoo!オークション"][0])
        return saved, outcomes[0]

    def test_refresh_reports_changes_in_value_only(self):
        price = {"amount": 1800, "currency": "JPY"}
        previous = {"status": "available", "url": AUCTION, "checkedAt": "2026-12-06", "price": "JPY 2,000",
                    "shipping": "送料無料", "saleType": "単品 · 即決", "note": "Fixture", "priceForTarget": price}
        for baseline, check, changed, keeps_price in (
            (dict(previous, shipping="送料込み"), Check("Fixture", "available", 2000, "送料無料", "即決"), False, True),
            (dict(previous, shipping="送料 700円"), Check("Fixture", "available", 2000, "送料 ¥700", "即決"), False, True),
            (previous, Check("Fixture", "available", 2000, "送料 ¥700", "即決"), True, True),
            (previous, Check("Fixture", "available", 2001, "送料無料", "即決"), True, False),
            (previous, Check("Fixture", "available", 2000, "送料無料", "現在価格"), True, True),
            (previous, Check("Fixture", "sold"), True, False),
            (previous, Check("Verification pending"), False, True),
        ):
            with self.subTest(baseline=baseline, check=check):
                saved, outcome = self.refresh(baseline, check)
                self.assertEqual(outcome["changed"], changed)
                self.assertEqual(saved.get("priceForTarget"), price if keeps_price else None)
                if keeps_price:
                    self.assertEqual(saved["price"], previous["price"])

    def test_first_successful_check_saves_evidence(self):
        result = Check("Matched evidence", "available", 2000, "送料無料", "即決")
        saved, outcome = self.refresh({"status": "unchecked", "url": AUCTION}, result)
        self.assertTrue(outcome["changed"])
        self.assertEqual(saved["note"], result.note)
        self.assertEqual(saved["refreshCheck"]["originalCheckedAt"], saved["checkedAt"])

        source, targets = self.select()
        updated, _, _ = self.server.merge(source, targets, {AUCTION: Check("Access blocked", access_limited=True)})
        self.assertEqual(updated["fixture"]["review"]["Yahoo!オークション"], "blocked")
        stored = updated["fixture"]["offers"]["Yahoo!オークション"][0]
        self.assertEqual(stored["note"], result.note)
        self.assertEqual(stored["checkedAt"], saved["checkedAt"])
        self.assertEqual(stored["status"], "available")
        self.assertTrue(stored["refreshCheck"]["accessLimited"])

    def test_override_updates_only_the_explicit_source(self):
        self.prepare({"status": "unchecked", "url": AUCTION})
        original = self.source.read_bytes()
        custom = self.folder / "catalog.json"
        custom.write_bytes(original)
        with RefreshServer(self.folder, 0, [custom]) as server:
            source, targets = server.select({"index": self.title, "ids": ["fixture"], "urls": [AUCTION],
                                             "source": str(self.source)})
            self.assertEqual(source, custom)
            server.merge(source, targets, {AUCTION: Check("Fixture", "sold")})
            self.assertEqual(self.source.read_bytes(), original)
            self.assertEqual(json.loads(custom.read_bytes())["entries"][0]["offers"]["Yahoo!オークション"][0]["status"], "sold")
        with self.assertRaisesRegex(ValueError, "Duplicate index source"):
            RefreshServer(self.folder, 0, [self.source, custom])

    def test_wrong_scope_never_updated(self):
        source, targets = self.prepare({"status": "unchecked", "url": AUCTION})
        data = json.loads(source.read_bytes())
        data["title"] = "未所持メディア一覧（部分整理）"
        source.write_text(json.dumps(data), "utf-8")
        before = source.read_bytes()
        with self.assertRaises(ValueError):
            self.select()
        with self.assertRaises(ValueError):
            self.server.merge(source, targets, {AUCTION: Check("Fixture", "sold")})
        self.assertEqual(source.read_bytes(), before)

    def test_duplicate_link_preserves_each_store_record(self):
        old = {"status": "unchecked", "url": AUCTION}
        source, _ = self.prepare(old)
        data = json.loads(source.read_bytes())
        rows = data["entries"][0]["offers"]
        rows["Yahoo!オークション"].append(dict(old, note="別の調査"))
        rows["Yahoo!オークション"].append(dict(old, status="not_applicable"))
        source.write_text(json.dumps(data), encoding="utf-8")
        source, targets = self.select()
        updated, outcomes, skipped = self.server.merge(source, targets, {AUCTION: Check("Fixture", "sold")})
        self.assertEqual((len(outcomes), skipped), (1, 0))
        self.assertEqual(updated["fixture"]["offers"]["Yahoo!オークション"][0]["status"], "sold")
        self.assertEqual(updated["fixture"]["offers"]["Yahoo!オークション"][2]["status"], "not_applicable")
        self.assertEqual(updated["fixture"]["offers"]["Yahoo!オークション"][1]["status"], "sold")
        self.assertEqual(updated["fixture"]["offers"]["Yahoo!オークション"][1]["note"], "別の調査")

    def test_duplicate_link_leaves_edited_rows_untouched(self):
        old = {"status": "unchecked", "url": AUCTION}
        source, _ = self.prepare(old)
        data = json.loads(source.read_bytes())
        rows = data["entries"][0]["offers"]["Yahoo!オークション"]
        rows.append(dict(old, note="既存"))
        source.write_text(json.dumps(data), encoding="utf-8")
        source, targets = self.select()
        rows[1]["note"] = "編集中"
        source.write_text(json.dumps(data), encoding="utf-8")
        updated, outcomes, skipped = self.server.merge(source, targets, {AUCTION: Check("Fixture", "sold")})
        self.assertEqual((len(outcomes), skipped), (1, 1))
        self.assertEqual(updated["fixture"]["offers"]["Yahoo!オークション"][0]["status"], "sold")
        self.assertEqual(updated["fixture"]["offers"]["Yahoo!オークション"][1], rows[1])

    def test_result_for_removed_entry_is_counted_as_skipped(self):
        source, targets = self.prepare({"status": "unchecked", "url": AUCTION})
        data = json.loads(source.read_bytes())
        data["entries"] = []
        source.write_text(json.dumps(data), encoding="utf-8")
        before = source.read_bytes()
        updates, outcomes, skipped = self.server.merge(source, targets, {AUCTION: Check("Fixture", "sold")})
        self.assertEqual((updates, outcomes, skipped), ({}, [], 1))
        self.assertEqual(source.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
