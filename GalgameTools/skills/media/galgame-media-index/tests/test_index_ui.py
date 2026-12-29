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
            id=name, title="ヒカリ " + name.upper(), work="ヒカリ", section="audio.main", categories=["drama"], localState=state,
            sources={"AList": [dict(checkedAt=DAY, note="配布", status="valid", url="https://example.org/")]},
            siteChecks={"release": {"公式サイト": [dict(checkedAt=DAY, status="not_found", note="特典欄")]}}
        ))
    data["entries"][0]["offers"] = {"メルカリ": [HIT], "駿河屋": [
        dict(HIT, url="https://www.suruga-ya.jp/product/detail/123456789",
             priceForTarget={"currency": "CNY", "amount": 50})]}
    data["entries"][1]["offers"] = {"メルカリ": [dict(HIT, status="sold")]}
    data["entries"][2]["offers"] = {"メルカリ": [dict(HIT, refreshCheck=dict(confirmed=False, note="HTTP 403",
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
        self.output = folder
        self.page = self.browser.new_page(viewport={"width": 1300, "height": 800})
        self.addCleanup(self.page.close)
        self.page.set_default_timeout(3000)
        self.data_page(example())

    def data_page(self, data):
        source = self.output / "test.json"
        source.write_text(json.dumps(data), encoding="utf-8")
        self.url = build(source, self.output).as_uri()
        self.page.goto(self.url)

    def ids(self):
        return self.page.evaluate("visibleReleases.map(i => i.entry.id)")

    def test_filter_section_and_multi_content_without_duplicate_products(self):
        data = example()
        data["entries"][0].update(section="otherMedia", categories=["patch", "drama"])
        data["entries"][1].update(dlsiteId="RJ000123")
        self.data_page(data)
        p = self.page
        p.select_option("#category", "drama")
        self.assertEqual(len(self.ids()), 3)
        p.select_option("#section", "otherMedia")
        self.assertEqual(self.ids(), ["abc"])
        p.select_option("#category", "patch")
        self.assertEqual(self.ids(), ["abc"])
        p.select_option("#section", "audio.main")
        self.assertEqual(self.ids(), [])
        p.click("#reset")
        self.assertEqual(len(self.ids()), 3)
        p.fill("#query", "rj000123")
        self.assertEqual(self.ids(), ["bcd"])
        for width in (390, 1024, 1366):
            p.set_viewport_size({"width": width, "height": 800})
            self.assertTrue(p.evaluate("document.documentElement.scrollWidth <= innerWidth"))

    def test_store_and_price_are_from_same_listing(self):
        p = self.page
        p.select_option("#shop", value="メルカリ")
        self.assertEqual(self.ids(), ["abc"])
        self.assertTrue(p.is_visible("#release-abc .high-price"))
        p.click('[data-filter="pending"]')
        p.click('[data-filter="online"]')
        self.assertEqual(self.ids(), ["abc"])
        p.evaluate("offers => applyOfferUpdates({abc: {offers, review: {メルカリ: 'done'}}})", {"メルカリ": [dict(HIT, status="sold")]})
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

    def test_site_coverage_agrees_with_command_line(self):
        from site_review import site_review

        states = self.page.evaluate("""releases.map(r => Object.fromEntries(
            r.groups.map(g => [g.kind, Object.fromEntries(g.sites.map(s => [s.name, s.state]))])))""")
        data = example()
        self.assertEqual(states, [site_review(data, e) for e in data["entries"]])
        self.assertEqual(states[2]["offers"]["メルカリ"], "blocked")

    def test_stable_storage_id_preserves_and_transfers_user_marks(self):
        data = example()
        data.update(storageId="current", title="表示名")
        data["entries"][0]["manualMarksFrom"] = "other"
        data["entries"][1]["sitePlan"] = {"sources": None}
        source = self.output / "test.json"
        source.write_text(json.dumps(data), encoding="utf-8")
        build(source, source.parent)
        self.page.evaluate("""() => {
            localStorage.setItem(markKeyPrefix('other') + 'abc', 'purchased');
            localStorage.setItem(markKeyPrefix('current') + 'bcd', 'purchased');
        }""")
        self.page.reload()
        self.assertEqual(self.page.evaluate("[...marks.keys()].sort()"), ["abc", "bcd"])
        self.assertTrue(self.page.evaluate("""releases.find(r=>r.entry.id==='bcd').groups
                        .find(g=>g.kind==='sources').deferred"""))
        flags = self.page.evaluate("releases.find(r=>r.entry.id==='bcd').states")
        self.assertIn("deferred", flags)
        self.assertNotIn("complete", flags)
        self.assertNotIn("no-channel", flags)
        self.assertEqual(self.page.title(), "表示名")

    def test_mark_survives_directory_change_and_stays_with_its_index(self):
        data = example()
        data.update(storageId="former-name", title="Before")
        self.data_page(data)
        self.page.click(".mark-toggle.purchased")
        self.output = self.output / "new-directory"
        self.output.mkdir()
        data["title"] = "After"
        self.data_page(data)
        self.assertEqual(self.page.evaluate("marks.get('abc')?.id"), "purchased")
        data["storageId"] = "other"
        self.data_page(data)
        self.assertFalse(self.page.evaluate("marks.has('abc')"))

    def test_cleared_mark_does_not_return_from_a_conflicting_source(self):
        data = example()
        data["storageId"] = "new"
        data["entries"][0]["manualMarksFrom"] = "old"
        self.data_page(data)
        self.page.evaluate("""() => {
            localStorage.setItem(markKeyPrefix('old') + 'abc', 'retired');
            localStorage.setItem(markKeyPrefix('new') + 'abc', 'purchased');
        }""")
        self.page.reload()
        self.assertEqual(self.page.evaluate("marks.get('abc')?.id"), "purchased")
        self.page.click("#release-abc .release-control")
        self.page.click(".mark-toggle.purchased")
        self.page.reload()
        self.assertFalse(self.page.evaluate("marks.has('abc')"))

    def test_offer_job_uses_page_title_independent_of_mark_storage(self):
        data = example()
        data.update(combined=True, refreshEnabled=True, title="未所持メディア一覧（部分整理）", storageId="unique")
        for row in data["entries"]:
            row["company"] = data["company"]
        self.data_page(data)
        sent = self.page.evaluate("""async url => {
            let sent;
            window.fetch = async (path, options) => {
                sent = JSON.parse(options.body);
                return {ok: true, json: async () => ({id: "sample"})};
            };
            pollOfferJob = () => {};
            await startOfferCheck({ids: ["abc"], urls: [url]});
            return [sent.index, sessionStorage.getItem("media-index:active-offer-job:" + sent.index)];
        }""", HIT["url"])
        self.assertEqual(sent, [data["title"], "sample"])

    def test_alternate_edition_match(self):
        body = self.page.evaluate("""() => ownedMediaSection({
            localState: "alternate", contentMatch: "partial",
            ownedMedia: [{title: "別版", contents: "Disc 2", artNote: "盤面未確認"}]
        }).textContent""")
        for value in ("一部一致", "別版", "Disc 2", "盤面未確認"):
            self.assertIn(value, body)

    def test_old_refresh_without_timestamp(self):
        entry = example()["entries"][0]
        entry["offers"] = {"メルカリ": [dict(HIT, refreshCheck={"confirmed": False})]}
        self.page.evaluate("offers => applyOfferUpdates({abc: {offers, review: {メルカリ: 'blocked'}}})", entry["offers"])
        self.assertTrue(self.page.locator(".status-stale").first.is_visible())
        self.assertNotIn("undefined", self.page.locator(".status-stale").first.inner_text())

    def test_japanese_notes_stay_visible(self):
        self.assertEqual(self.page.evaluate('researchNote("特典を付与。価格は据え置き。").textContent'),
                         "特典を付与。価格は据え置き。")
        self.assertEqual(self.page.evaluate('researchNote("没有找到同版图片").querySelector("blockquote").textContent'),
                         "没有找到同版图片")
