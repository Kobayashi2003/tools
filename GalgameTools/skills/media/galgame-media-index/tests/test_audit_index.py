import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from audit_index import audit
from site_review import site_review
from build_index import build


class AuditIndex(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.source = self.root / "test.json"
        self.marker = self.root / "[240101]「A」.txt"
        self.marker.touch()
        self.entry = dict(id="a", company="Sample", work="A", title="A", section="audio.main", categories=["drama"],
                          localPath=self.marker.name, localState="missing")
        self.data = dict(company="All", combined=True, storageId="main", title="未所持メディア一覧（完全整理）",
                         checkedAt="2026-01-02", entries=[self.entry], refreshEnabled=True,
                         sitePlan=dict(release=[], artwork=[], sources=[], offers=[], digitalOffers=[]))

    def generate(self):
        self.source.write_text(json.dumps(self.data), "utf-8")
        return build(self.source, self.root)

    def test_box_inventory_cannot_duplicate_developer_markers(self):
        self.generate()
        box = dict(scope="box-media", markers=[{"path": "ALBUM/OST.txt"}], issues=[])
        with self.assertRaisesRegex(ValueError, "BOX media"):
            audit(self.data, self.root, self.root, inventories=[box])

    def test_private_rules_skip_local_checks_and_retain_complete_page(self):
        local = self.root / "local"
        (local / "overrides").mkdir(parents=True)
        (local / "overrides/Sample.md").write_text('+++\npreserve=["2. 音声/Later"]\n+++', "utf8")
        (local / "exclusions.toml").write_text('developers=["Skip"]', "utf8")
        self.data["entries"].extend([
            dict(self.entry, id="b", company="Skip", localPath="absent.txt"),
            dict(self.entry, id="c", localPath="Sample/2. 音声/Later/missing.txt")])
        self.generate()
        report = audit(self.data, self.root, self.root, local=local)
        self.assertEqual(report["listed"], 1)
        self.assertEqual(report["skipped"], {"b": "excluded", "c": "preserved"})
        self.assertFalse(report["issues"])

    def test_scope_limits_local_checks_but_compares_complete_page(self):
        other = dict(self.entry, id="b", company="Other", localPath="missing.txt")
        image = self.root / "other.jpg"
        image.write_bytes(b"artwork")
        other["artwork"] = [dict(path=image.name, label="Cover", kind="Cover", origin="local")]
        self.data["entries"].append(other)
        page = self.generate()
        image.unlink()
        scoped = audit(self.data, self.root, self.root, developers=["Sample"])
        self.assertEqual(scoped["listed"], 1)
        self.assertEqual(scoped["issues"], [])
        full = audit(self.data, self.root, self.root)
        self.assertEqual({i["code"] for i in full["issues"]}, {"missing-image", "path-unavailable"})
        page.write_text("stale", "utf8")
        result = audit(self.data, self.root, self.root, developers=["Sample"])
        self.assertEqual([i["code"] for i in result["issues"]], ["missing-or-stale-html"])

    def test_combined_index_needs_stable_storage_id(self):
        del self.data["storageId"]
        with self.assertRaisesRegex(ValueError, "storageId"):
            self.generate()

    def test_custom_title_is_preserved_and_only_the_filename_changes(self):
        self.data.update(title="A/B: Side?", refreshEnabled=False)
        page = self.generate()
        self.assertEqual(page.name, "A／B： Side？.html")
        self.assertIn('"title": "A/B: Side?"', page.read_text("utf8"))

    def test_developer_index_paths(self):
        from index_layout import relative_path
        with self.assertRaisesRegex(ValueError, "separator"):
            relative_path("combinedImages", scope="完全整理", developer="A", productId="x/y")
        self.assertIn("A／B", relative_path("combinedImages", scope="完全整理", developer="A/B", productId="id").parts)
        self.assertEqual(relative_path("developerHtml").name, "メディア索引.html")
        self.assertEqual(relative_path("combinedImages", scope="完全整理", developer="A", productId="id"),
                         Path("メディア索引資料/画像/完全整理/A/id"))

    def test_page_and_missing_path(self):
        page = self.generate()
        key = self.root / "メディア索引資料" / ".offer-refresh-key"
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
        self.entry.update(localState="included", contentMatch="full")
        self.generate()
        self.assertEqual({x["code"] for x in audit(self.data, self.root, self.root)["issues"]},
                         {"resolved-still-listed", "unverified-relationship"})
        self.data["resolvedEntries"] = [dict(self.entry)]
        with self.assertRaisesRegex(ValueError, "Duplicate product id"):
            self.generate()

    def test_media_vocabulary_matches_layout_and_site_plans(self):
        from _shared.scripts.paths import layout_paths
        from site_review import CATEGORIES, REVIEW_SITES
        layout = layout_paths()
        for key, label in CATEGORIES["sections"].items():
            if key != "unknown":
                self.assertEqual(layout[key], label)
        self.assertTrue(CATEGORIES["audio"].keys().isdisjoint(CATEGORIES["other"]))
        for plan in REVIEW_SITES.values():
            sites = plan["common"] + plan["audio"]
            self.assertEqual(len(set(sites)), len(sites))

    def test_plan_follows_contents_not_physical_section(self):
        self.data.pop("sitePlan")
        self.entry.update(section="otherMedia", categories=["liveVideo"])
        video = site_review(self.data, self.entry)
        self.assertEqual(set(video["release"]), {"公式サイト", "エロゲーム特典.com", "駿河屋"})
        self.assertFalse(video["sources"])
        self.assertIn("駿河屋", video["artwork"])
        self.assertIn("メルカリ", video["offers"])
        self.assertIn("BOOTH", video["digitalOffers"])
        for tags in (["liveVideo", "album"], ["patch", "unknown"]):
            self.entry["categories"] = tags
            mixed = site_review(self.data, self.entry)
            self.assertEqual(len(mixed["sources"]), 4)
            self.assertIn("VGMdb", mixed["artwork"])
            self.assertIn("Seesaa Wiki", mixed["release"])
        self.entry.update(categories=["images"], sitePlan={"artwork": ["追加店舗"]})
        self.assertEqual(site_review(self.data, self.entry)["artwork"], {"追加店舗": "unchecked"})

    def test_inconsistent_or_incomplete_content_cannot_be_silently_accepted(self):
        for invalid in (dict(section="invalid"), dict(categories=[]), dict(categories=["voice", "voice"]),
                        dict(categories=["album", "patch"]), dict(section="otherMedia"),
                        dict(categories=["unknown"], contentMatch="full"), dict(dlsiteId="RJ 007")):
            with self.subTest(invalid=invalid):
                self.data["entries"] = [dict(self.entry, **invalid)]
                with self.assertRaises(ValueError):
                    self.generate()

    def test_archived_product_keeps_release_and_artwork_checks(self):
        self.entry.update(localState="archived")
        plan = site_review({}, self.entry)
        self.assertIn("公式サイト", plan["release"])
        self.assertIn("駿河屋", plan["artwork"])
        self.assertFalse(plan["offers"])
        self.assertFalse(plan["sources"])

    def test_repeated_dlsite_id_requires_review_without_merging(self):
        self.entry["dlsiteId"] = "VJ000012"
        second = self.root / "[240101]「Other」.txt"
        second.touch()
        self.data["entries"].append(dict(self.entry, id="second", title="Different", localPath=second.name))
        self.generate()
        report = audit(self.data, self.root, self.root)
        self.assertEqual(report["listed"], 2)
        self.assertEqual([r["code"] for r in report["issues"]], ["same-dlsite-id-check-contents"])
        self.entry["catalog"] = self.entry["dlsiteId"]
        with self.assertRaisesRegex(ValueError, "catalog number"):
            self.generate()

    def test_missing_products_need_markers_instead_of_another_package(self):
        self.entry["localPath"] = str(self.root)
        self.generate()
        self.assertEqual([r["code"] for r in audit(self.data, self.root)["issues"]], ["expected-marker"])

    def test_inventory_checks_marker_location_and_unique_owner(self):
        self.data["entries"].append(dict(self.entry, id="second", title="Other"))
        self.generate()
        report = dict(markers=[dict(path=str(self.marker), section="otherMedia")], issues=[])
        findings = audit(self.data, self.root, self.root, [report])["issues"]
        self.assertCountEqual([r["code"] for r in findings], ["marker-section-mismatch", "shared-marker"])

    def test_marker_does_not_establish_an_archive_or_a_matching_edition(self):
        self.entry.update(localState="included", ownedMedia=[
            dict(title="Other", localPath=self.marker.name, contents="All", artNote="未確認")])
        self.data["resolvedEntries"] = [dict(self.entry, id="b", title="B", localState="archived", ownedMedia=[])]
        self.generate()
        findings = audit(self.data, self.root, self.root)["issues"]
        self.assertCountEqual([r["item"] for r in findings if r["code"] == "missing-media-payload"], ["a", "b"])

    def test_matching_one_part_is_not_resolution(self):
        (self.root / "voice.wav").write_bytes(b"audio")
        self.entry.update(section="otherMedia", categories=["voice", "patch"], contentMatch="partial",
                          localState="partial", ownedMedia=[dict(title="Voice", localPath="voice.wav",
                                                               contents="ボイスのみ", artNote="画像なし")])
        self.generate()
        self.assertFalse(audit(self.data, self.root, self.root)["issues"])
        self.data.update(entries=[], resolvedEntries=[self.entry])
        self.generate()
        self.assertIn("unconfirmed-resolution", {i["code"] for i in audit(self.data, self.root, self.root)["issues"]})

    def test_resolved_products_require_the_same_schema_and_confined_artwork(self):
        saved = dict(self.entry, id="b", title="B", localState="archived")
        self.data["resolvedEntries"] = [saved]
        saved["artwork"] = [dict(path="../cover.png", kind="Cover", label="表紙", origin="local")]
        with self.assertRaisesRegex(ValueError, "relative image path"):
            self.generate()
        del saved["artwork"]
        saved["categories"] = ["unknown"]
        self.generate()
        self.assertIn("unverified-item", {i["code"] for i in audit(self.data, self.root, self.root)["issues"]})

    def test_partial_coverage_by_store(self):
        row = dict(status="not_found", checkedAt=self.data["checkedAt"], note="検索")
        self.entry.update(sitePlan=dict(offers=["Yahoo!オークション", "Yahoo!フリマ", "メルカリ", "駿河屋"]),
                          offers={"Yahoo!オークション": [dict(row, url="https://auctions.yahoo.co.jp/jp/auction/x1")],
                                  "メルカリ": [dict(row, remaining="2ページ目")],
                                  "駿河屋": [dict(row, refreshCheck=dict(confirmed=False))]})
        self.generate()
        self.assertEqual(site_review(self.data, self.entry)["offers"], {
            "Yahoo!オークション": "none", "Yahoo!フリマ": "unchecked",
            "メルカリ": "verify", "駿河屋": "blocked"})
        result = audit(self.data, self.root, self.root)
        self.assertEqual((result["completeSites"], result["requiredSites"]), (1, 4))
        self.assertEqual(len(result["gaps"]["a"]), 3)

    def test_bad_progress_record(self):
        self.entry["sources"] = {"AList": [dict(status="unchecked", remaining="  ")]}
        with self.assertRaisesRegex(ValueError, "remaining"):
            self.generate()

    def test_multiple_image_gaps_and_unconfirmed_resolution(self):
        def art(name):
            return dict(kind="Disc", label="盤面", path=name, origin="local")
        (self.root / "zero.jpg").touch()
        self.entry["artwork"] = [art("missing.jpg"), art("zero.jpg")]
        owner = dict(title="B", contents="Disc 1", localPath=str(self.root), artNote="資料なし")
        self.data["resolvedEntries"] = [dict(self.entry, id="b", title="B", localState="alternate",
                                             artwork=[art("lost.jpg")], ownedMedia=[owner], localPath=str(self.root))]
        with self.assertRaisesRegex(ValueError, "image missing or empty"):
            self.generate()
        issues = audit(self.data, self.root, self.root)["issues"]
        self.assertCountEqual([x["code"] for x in issues], ["missing-image", "missing-image",
                              "missing-resolved-image", "unconfirmed-resolution", "missing-or-stale-html"])

    def test_unknown_category_rejected_without_modifying_input(self):
        self.entry["categories"] = ["invalid"]
        with self.assertRaisesRegex(ValueError, "unknown category"):
            self.generate()
        self.assertEqual(json.loads(self.source.read_bytes())["entries"][0]["categories"], ["invalid"])

    def test_deferred_and_excluded_are_distinct(self):
        self.data["sitePlan"]["sources"] = None
        self.assertIsNone(site_review(self.data, self.entry)["sources"])
        self.generate()
        report = audit(self.data, self.root, self.root)
        self.assertEqual(report["deferred"], {"a": ["sources"]})
        self.assertEqual(report["gaps"], {})
        self.entry["sitePlan"] = {"sources": []}
        self.assertEqual(site_review(self.data, self.entry)["sources"], {})
        self.entry["sitePlan"]["sources"] = ["緋月"]
        self.assertEqual(site_review(self.data, self.entry)["sources"], {"緋月": "unchecked"})
        self.generate()

    def test_layout_override_and_nondefault_port(self):
        from unittest.mock import patch
        from index_layout import PATHS
        self.data["refreshPort"] = 31112
        with patch.dict(PATHS, {"mediaIndex.assetsRoot": "custom/assets",
                                "mediaIndex.combinedHtml": "list-{scope}.html"}):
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
        with patch.dict(PATHS, {"mediaIndex.assetsRoot": "../outside"}):
            with self.assertRaisesRegex(ValueError, "Unsafe relative path"):
                self.generate()
        self.assertFalse(list(self.root.glob("*.html")))

    def test_invalid_refresh_check_is_rejected_before_rendering(self):
        self.entry["offers"] = {"メルカリ": [dict(status="unchecked", refreshCheck={"confirmed": "false"})]}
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
        self.data["title"] = "未所持メディア一覧（完全整理）"
        self.generate()
        self.assertEqual([i["code"] for i in audit(self.data, self.root)["issues"]], ["resolved-still-listed"])
