"""Browser checks against temporary offline data. No site requests or personal profile."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from build_index import build

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None


DAY = "2026-12-17"
HIT = dict(checkedAt=DAY, note="テスト", status="available", saleType="単品", shipping="送料無料",
           price="¥2,000", priceForTarget={"currency": "CNY", "amount": 130},
           url="https://jp.mercari.com/item/m1234567")


def example():
    data = dict(company="テスト", checkedAt=DAY, entries=[],
                sitePlan=dict(release=["公式サイト"], artwork=[], sources=["AList"],
                              offers=["メルカリ"], digitalOffers=[]))
    for name, state in [("abc", "missing"), ("bcd", "partial"), ("cde", "purchased")]:
        data["entries"].append(dict(
            id=name, title="ヒカリ " + name.upper(), work="ヒカリ", category="广播剧", localState=state,
            sources={"AList": [dict(checkedAt=DAY, note="配布", status="valid", url="https://example.org/")]},
            siteChecks={"release": {"公式サイト": [dict(checkedAt=DAY, status="not_found", note="特典欄")]}}
        ))
    data["entries"][0]["offers"] = {"煤炉": [HIT], "骏河屋": [
        dict(HIT, url="https://www.suruga-ya.jp/product/detail/123456789",
             priceForTarget={"currency": "CNY", "amount": 50})]}
    data["entries"][1]["offers"] = {"メルカリ": [dict(HIT, status="sold")]}
    data["entries"][2]["offers"] = {"煤炉": [dict(HIT, refreshCheck=dict(confirmed=False, note="HTTP 403",
                                                                         attemptedAt=DAY))]}
    return data


@unittest.skipUnless(sync_playwright, "Install Playwright to run browser checks")
class OfflineIndex(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch(channel="chrome")

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        source = folder / "test.json"
        source.write_text(json.dumps(example()), encoding="utf-8")
        self.url = build(source, folder).as_uri()
        self.page = self.browser.new_page(viewport={"width": 1300, "height": 800})
        self.addCleanup(self.page.close)
        self.page.set_default_timeout(3000)
        self.page.goto(self.url)

    def ids(self):
        return self.page.evaluate("visibleReleases.map(i => i.entry.id)")

    def test_store_and_price_are_from_same_listing(self):
        p = self.page
        p.select_option("#shop", value="メルカリ")
        self.assertEqual(self.ids(), ["abc"])
        self.assertTrue(p.is_visible("#release-abc .high-price"))
        p.click('[data-filter="pending"]')
        p.click('[data-filter="online"]')
        self.assertEqual(self.ids(), ["abc"])
        p.evaluate("offers => applyOfferUpdates({abc: offers})", {"煤炉": [dict(HIT, status="sold")]})
        self.assertEqual(self.ids(), [])
        p.click("#reset")
        self.assertEqual(len(self.ids()), 3)

    def test_drill_down_uses_filtered_products(self):
        p = self.page
        p.click('[data-filter="pending"]')
        p.click("#audit-open")
        row = p.locator("#audit-rows tr").filter(has_text="メルカリ")
        self.assertEqual(row.locator("td").all_text_contents(), ["2", "2", "—", "—", "—"])
        row.locator(".done").click()
        self.assertEqual(p.locator("#audit-products button").count(), 2)
        p.locator("#audit-products button").last.click()
        self.assertTrue(p.is_visible('#release-bcd [aria-current="true"]'))
        self.assertTrue(p.is_visible('[data-site="offers/メルカリ"][open]'))

    def test_mark_and_unmark(self):
        p = self.page
        p.click(".mark-toggle.purchased")
        p.reload()
        p.click('[data-filter="purchased"]')
        self.assertEqual(self.ids(), ["abc", "cde"])
        p.click(".mark-toggle.purchased")
        self.assertEqual(self.ids(), ["cde"])
        p.click(".mark-toggle.purchased")
        self.assertEqual(self.ids(), [])
        p.click("#reset")
        p.reload()
        p.click('[data-filter="pending"]')
        self.assertCountEqual(self.ids(), ["abc", "bcd", "cde"])
        p.click("#release-bcd .release-control")
        p.click(".mark-toggle.purchased")
        self.assertNotIn("bcd", self.ids())
        p.click("#reset")
        p.click("#release-bcd .release-control")
        p.click(".mark-toggle.purchased")
        self.assertTrue(p.is_visible("#release-bcd .partial"))

    def test_audit_and_search(self):
        p = self.page
        p.select_option("#site", "offers/メルカリ")
        p.select_option("#site-state", "blocked")
        self.assertEqual(self.ids(), ["cde"])
        self.assertTrue(p.is_visible("details.active-site[open]"))
        p.select_option("#site-state", "done")
        self.assertEqual(self.ids(), ["abc", "bcd"])
        p.fill("#query", "ＡＢＣ ひかり")
        self.assertEqual(self.ids(), ["abc"])
        p.set_viewport_size({"width": 390, "height": 860})
        p.locator("#filter-toggle").wait_for(state="visible")
        self.assertTrue(p.evaluate("document.documentElement.scrollWidth <= innerWidth"))

    def test_missing_site_is_not_a_negative_result(self):
        self.assertEqual(self.page.evaluate("""reviewGroups({localState:'missing', sources:{AList:[]},
          offers:{'煤炉':[{status:'not_applicable'}]}}).flatMap(g => g.sites.map(s => s.state))"""),
                         ["unchecked"] * 3)
        self.assertEqual(self.page.evaluate("""reviewGroups({sitePlan:{release:[], artwork:[], sources:[],
          offers:['Yahoo!']}, offers:{'Yahoo!':[{status:'not_found',checkedAt:'2026-12-17',note:'検索'}]}})
          .flatMap(g => g.sites.map(s => s.state))"""), ["unchecked", "unchecked"])

    def test_site_coverage_agrees_with_command_line(self):
        from audit_index import coverage

        data = example()
        entry = data["entries"][0]
        entry["offers"]["煤炉"] = [dict(HIT, remaining="2ページ目")]
        entry["sitePlan"] = dict(offers=["Yahoo!", "煤炉", "駿河屋", "Mercari"])
        entry["offers"]["Yahoo!"] = [dict(HIT, url="https://auctions.yahoo.co.jp/jp/auction/x123")]
        second = data["entries"][1]
        second["sources"]["AList"] = [dict(status="unchecked", remaining="初回調査")]
        second["offers"] = {"Yahoo!": [HIT]}  # An unrelated URL cannot close a Mercari check.
        self.assertEqual(dict(coverage(data, second))["sources/AList"], "unchecked")
        self.assertEqual(dict(coverage(data, second))["offers/メルカリ"], "unchecked")
        for product in data["entries"]:
            browser = self.page.evaluate("""entry => Object.fromEntries(
                reviewGroups(entry).flatMap(g => g.sites.map(s => [s.key, s.state])))""", product)
            self.assertEqual(browser, dict(coverage(data, product)))
        self.assertEqual(dict(coverage(data, entry))["offers/メルカリ"], "verify")

    def test_alternate_edition_match(self):
        body = self.page.evaluate("""() => ownedAudioSection({
            localState: "alternate", audioMatch: "partial",
            ownedAudio: [{title: "別版", contents: "Disc 2", artNote: "盤面未確認"}]
        }).textContent""")
        for value in ("一部一致", "別版", "Disc 2", "盤面未確認"):
            self.assertIn(value, body)

    def test_old_refresh_without_timestamp(self):
        entry = example()["entries"][0]
        entry["offers"] = {"煤炉": [dict(HIT, refreshCheck={"confirmed": False})]}
        self.page.evaluate("offers => applyOfferUpdates({abc: offers})", entry["offers"])
        self.assertTrue(self.page.locator(".status-stale").first.is_visible())
        self.assertNotIn("undefined", self.page.locator(".status-stale").first.inner_text())

    def test_japanese_notes_stay_visible(self):
        self.assertEqual(self.page.evaluate('researchNote("特典を付与。価格は据え置き。").textContent'),
                         "特典を付与。価格は据え置き。")
        self.assertEqual(self.page.evaluate('researchNote("没有找到同版图片").querySelector("blockquote").textContent'),
                         "没有找到同版图片")
