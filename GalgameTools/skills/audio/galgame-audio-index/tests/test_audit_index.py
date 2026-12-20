import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from audit_index import audit, coverage
from build_index import build


class AuditIndex(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.source = self.root / "test.json"
        self.marker = self.root / "[240101]「A」.txt"
        self.marker.touch()
        self.entry = dict(id="a", company="Sample", work="A", title="A", category="ドラマCD",
                          localPath=self.marker.name, localState="missing")
        self.data = dict(company="All", combined=True, title="未所持の音声一覧（完全整理）",
                         checkedAt="2026-01-02", entries=[self.entry], refreshEnabled=True,
                         sitePlan=dict(release=[], artwork=[], sources=[], offers=[], digitalOffers=[]))

    def generate(self):
        self.source.write_text(json.dumps(self.data), "utf-8")
        return build(self.source, self.root)

    def test_page_and_missing_path(self):
        page = self.generate()
        key = self.root / "音声索引資料" / ".offer-refresh-key"
        key.unlink()
        result = audit(self.data, self.root, self.root)
        self.assertEqual(result["issues"], [])
        self.assertFalse(key.exists())
        self.marker.unlink()
        page.write_text("old", "utf-8")
        report = dict(markers=[dict(path=str(self.root / "other.jpg"))], issues=[])
        result = audit(self.data, self.root, self.root, [report])
        self.assertEqual({x["code"] for x in result["issues"]},
                         {"path-unavailable", "missing-or-stale-html", "marker-outside-index"})
        self.assertEqual(page.read_text(), "old")

    def test_relationship_and_resolved_entry(self):
        self.entry.update(localState="included", audioMatch="full")
        self.generate()
        self.assertEqual({x["code"] for x in audit(self.data, self.root, self.root)["issues"]},
                         {"resolved-still-listed", "unverified-relationship"})
        self.data["resolvedEntries"] = [dict(self.entry)]
        with self.assertRaisesRegex(ValueError, "Duplicate product id"):
            self.generate()

    def test_partial_coverage_and_legacy_aliases(self):
        row = dict(status="not_found", checkedAt=self.data["checkedAt"], note="検索")
        self.entry.update(sitePlan=dict(offers=["Yahoo!", "煤炉", "メルカリ", "駿河屋"]),
                          offers={"Yahoo!": [dict(row, url="https://auctions.yahoo.co.jp/jp/auction/x1")],
                                  "Mercari": [dict(row, remaining="2ページ目")],
                                  "骏河屋": [dict(row, refreshCheck=dict(confirmed=False))]})
        self.generate()
        self.assertEqual(dict(coverage(self.data, self.entry)), {
            "offers/Yahoo!オークション": "none", "offers/Yahoo!フリマ": "unchecked",
            "offers/メルカリ": "verify", "offers/駿河屋": "blocked"})
        result = audit(self.data, self.root, self.root)
        self.assertEqual((result["completeSites"], result["requiredSites"]), (1, 4))
        self.assertEqual(len(result["gaps"]["a"]), 3)

    def test_bad_progress_record(self):
        self.entry["sources"] = {"AList": [dict(status="unchecked", remaining="  ")]}
        with self.assertRaisesRegex(ValueError, "remaining"):
            self.generate()

    def test_multiple_image_gaps_and_legacy_resolution(self):
        def art(name):
            return dict(kind="Disc", label="盤面", path=name, origin="local")
        (self.root / "zero.jpg").touch()
        self.entry["artwork"] = [art("missing.jpg"), art("zero.jpg")]
        self.data["resolvedEntries"] = [dict(self.entry, id="b", title="B", localState="alternate",
                                             artwork=[art("lost.jpg")], ownedAudio=[dict(localPath=str(self.root))])]
        with self.assertRaisesRegex(ValueError, "image missing or empty"):
            self.generate()
        issues = audit(self.data, self.root, self.root)["issues"]
        self.assertCountEqual([x["code"] for x in issues], ["missing-image", "missing-image",
                              "missing-resolved-image", "unconfirmed-resolution", "missing-or-stale-html"])

    def test_unknown_legacy_label_keeps_source(self):
        self.entry["category"] = "未整理分类"
        page = self.generate()
        self.assertIn("未整理分类", json.loads(self.source.read_text("utf-8"))["entries"][0]["category"])
        self.assertNotIn("未整理分类", page.read_text("utf-8"))
        self.assertEqual([x["code"] for x in audit(self.data, self.root, self.root)["issues"]],
                         ["unverified-item"])

    def test_layout_override_and_nondefault_port(self):
        from unittest.mock import patch
        from index_layout import PATHS
        self.data["refreshPort"] = 31112
        with patch.dict(PATHS, {"audioIndex.assetsRoot": "custom/assets",
                                "audioIndex.combinedHtml": "list-{scope}.html"}):
            page = self.generate()
            self.assertEqual(page.name, "list-完全整理.html")
            self.assertTrue((self.root / "custom/assets/.offer-refresh-key").is_file())
            self.assertIn('"port": 31112', page.read_text(encoding="utf-8"))
            self.assertEqual(audit(self.data, self.root, self.root)["issues"], [])
        self.data["refreshPort"] = 65536
        with self.assertRaisesRegex(ValueError, "refreshPort"):
            self.generate()

    def test_invalid_layout_is_rejected(self):
        from unittest.mock import patch
        from index_layout import PATHS
        with patch.dict(PATHS, {"audioIndex.assetsRoot": "../outside"}):
            with self.assertRaisesRegex(ValueError, "index-relative path"):
                self.generate()
        self.assertFalse(list(self.root.glob("*.html")))

    def test_invalid_refresh_check_is_rejected_before_rendering(self):
        self.entry["offers"] = {"Mercari": [dict(status="unchecked", refreshCheck={"confirmed": "false"})]}
        with self.assertRaisesRegex(ValueError, "refreshCheck"):
            self.generate()

    def test_research_only_entry_has_no_marker_path(self):
        del self.entry["localPath"]
        self.data.update(combined=False, company="Sample", refreshEnabled=False)
        self.generate()
        self.assertFalse(audit(self.data, self.root)["issues"])
        self.entry["localState"] = "archived"
        self.generate()
        self.assertEqual([i["code"] for i in audit(self.data, self.root)["issues"]], ["missing-path"])

    def test_custom_catalog_can_list_owned_items(self):
        self.entry["localState"] = "archived"
        self.entry["localPath"] = str(self.root)
        self.data.update(title="全作品の音声", refreshEnabled=False)
        self.generate()
        self.assertFalse(audit(self.data, self.root)["issues"])
        self.data["title"] = "未所持の音声一覧（完全整理）"
        self.generate()
        self.assertEqual([i["code"] for i in audit(self.data, self.root)["issues"]], ["resolved-still-listed"])
