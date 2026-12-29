import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from audit_collection import inventory, layout_paths


class CollectionAudit(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def test_explicit_groups_and_preserved_paths(self):
        local = self.root / "private"
        (local / "overrides").mkdir(parents=True)
        developer = self.root / "Sample"
        game = developer / "1. ゲーム - 家庭用/PSP/[240101] Game"
        game.mkdir(parents=True)
        series = developer / "2. 音声/「Series」"
        album = series / "Set"
        (album / "[240101] Disc").mkdir(parents=True)
        (album / "[240101] Disc/track.wav").write_bytes(b"one")
        (album / "[240101] Jacket.jpg").write_bytes(b"jacket")
        (series / "[240101] Missing.txt").touch()
        (series / "Later").mkdir()
        (local / "overrides/Sample.md").write_text(
            '+++\npreserve=["2. 音声/「Series」/Later"]\n[media]\ngroups=["2. 音声/「Series」"]\n'
            'products=["2. 音声/「Series」/Set"]\n[games]\ngroups=["1. ゲーム - 家庭用/PSP"]\n+++', "utf8")
        result = inventory([developer], local=local)
        self.assertEqual(result["issues"], [])
        self.assertEqual(result["games"], [str(game)])
        self.assertEqual(result["skipped"], [{"role": "preserved", "path": str(series / "Later")}])
        self.assertEqual([x["kind"] for x in result["markers"]], ["text"])
        (local / "overrides/Sample.md").unlink()
        result = inventory([developer], local=local)
        self.assertIn("check-product-boundary", [x["code"] for x in result["issues"]])

    def test_developer_scope_cannot_be_bypassed_by_mixed_roots(self):
        with self.assertRaisesRegex(ValueError, "separately"):
            inventory([self.root], media=[self.root / "Other"])

    def test_excluded_developer_requires_no_disk_access(self):
        (self.root / "exclusions.toml").write_text('developers=["Skip"]', "utf8")
        result = inventory([self.root / "Skip"], local=self.root)
        self.assertFalse(result["issues"])
        self.assertEqual(result["skipped"][0]["role"], "excluded")

    def test_nested_groups_and_game_without_audio(self):
        paths = layout_paths()
        pc = self.root / Path(paths["pcGamePathTemplate"]).parts[1]
        (pc / "[240101] A").mkdir(parents=True)
        (pc / "[240102] B").mkdir()
        group = self.root / paths["audio.main"] / "ドラマ" / "CD"
        album = group / "[240101]「A」Disc"
        (album / "BK").mkdir(parents=True)
        (album / "BK/Disc.jpg").write_bytes(b"cover")
        (album / "01.wav").write_bytes(b"audio")
        (album / "[240101]「A」.jpg").write_bytes(b"cover")
        marker = group / "## [240101]「A」Disc.jpg"
        marker.write_bytes(b"cover")
        (group / "- [240101]「A」Disc").touch()
        (group / "「A」特典「Vol.1」").touch()
        (group / "[240101]「A」Other.png").write_bytes(b"cover")
        before = sorted(self.root.rglob("*"))
        data = inventory([self.root])
        self.assertEqual(len(data["games"]), 2)
        self.assertEqual(len(data["markers"]), 4)
        self.assertEqual(data["media"][0]["audioFiles"], 1)
        self.assertEqual({x["code"] for x in data["issues"]}, {
            "same-image", "duplicate-marker", "marker-and-media", "nonstandard-marker", "single-image-in-bk", "check-product-boundary"})
        self.assertEqual(before, sorted(self.root.rglob("*")))
        self.assertEqual(marker.read_bytes(), b"cover")

    def test_box_markers_are_local_to_the_album_root(self):
        album = self.root / "ALBUM"
        product = album / "[CD-01] Title"
        product.mkdir(parents=True)
        (product / "01.wav").write_bytes(b"audio")
        (product / "Cover.jpg").write_bytes(b"cover")
        (product / "「A」.jpg").write_bytes(b"cover")
        (album / "## [CD-02] Voice.jpg").write_bytes(b"cover")
        (album / "Disc 02 Special.txt").touch()
        (album / "Theme.txt").touch()
        normal = inventory(media=[album])
        self.assertFalse(any(Path(m["path"]).parent == album for m in normal["markers"]))
        box = inventory(box_media=[album])
        self.assertEqual(box["scope"], "box-media")
        self.assertCountEqual([x["kind"] for x in box["markers"]], ["image", "text", "text"])
        self.assertFalse(box["issues"])
        (album / "# [CD-01] Title.txt").touch()
        (album / "Cover.jpg").write_bytes(b"image")
        (album / "loose.wav").write_bytes(b"audio")
        self.assertCountEqual([x["code"] for x in inventory(box_media=[album])["issues"]],
                              ["marker-and-media", "check-loose-file", "check-loose-file"])

    def test_box_product_with_artwork_only_and_full_date_needs_review(self):
        product = self.root / "[2401XX]「Title」Album"
        product.mkdir()
        (product / "Cover.jpg").write_bytes(b"cover")
        data = inventory(box_media=[self.root])
        self.assertFalse(data["markers"])
        self.assertCountEqual([i["code"] for i in data["issues"]], ["check-box-date", "check-box-product"])

    def test_same_image_across_separate_boxes_is_intentional(self):
        boxes = [self.root / name / "ALBUM" for name in ("A", "B")]
        for album in boxes:
            album.mkdir(parents=True)
            (album / "[CD-01] Title.jpg").write_bytes(b"scan")
        self.assertFalse(inventory(box_media=boxes)["issues"])
        (boxes[0] / "Second.jpg").write_bytes(b"scan")
        self.assertEqual(inventory(box_media=boxes)["issues"][0]["code"], "same-image")
        with self.assertRaises(ValueError):
            inventory(media=[self.root], box_media=boxes)

    def test_explicit_roots_and_nonempty_text(self):
        (self.root / "[240101]「A」.txt").write_text("memo")
        (self.root / "「B」.txt").touch()
        (self.root / "「C」.jpg").touch()
        (self.root / "Empty").mkdir()
        data = inventory(media=[self.root, self.root])
        self.assertEqual([x["kind"] for x in data["markers"]], ["text"])
        self.assertCountEqual([x["code"] for x in data["issues"]],
                              ["check-loose-file", "check-loose-file", "empty-or-inaccessible"])

    def test_aliases_do_not_collapse_distinct_edition_names(self):
        for name in ("[200101]「A」(DL)", "[200101]「A」(Disc)"):
            (self.root / (name + ".txt")).touch()
        self.assertFalse(inventory(media=[self.root])["issues"])

    def test_multidisc_and_overlapping_roots(self):
        series = self.root / "「Series」"
        album = series / "[240102]「A」OST"
        for num in (1, 2):
            cd = album / f"Disc {num}"
            cd.mkdir(parents=True)
            (cd / "01.wav").write_bytes(b"music")
        (album / (album.name + ".jpg")).write_bytes(b"jacket")
        (series / (album.name + ".txt")).touch()
        (series / "[240101]「B」.jpg").write_bytes(b"other")
        data = inventory(media=[album, self.root])
        self.assertEqual(len(data["media"]), 2)
        self.assertEqual(len(data["markers"]), 2)
        self.assertEqual([x["code"] for x in data["issues"]], ["marker-and-media"])

    def test_nested_layout_scans_only_declared_branches(self):
        from unittest.mock import patch
        paths = dict(layout_paths(), pcGamePathTemplate="{developer}/Games/PC/{title}")
        paths["audio.main"] = "Music/Albums"
        (self.root / "Games/PC/Title").mkdir(parents=True)
        (self.root / "Games/PC/Title/「Not an album」.txt").touch()
        (self.root / "Music/Albums").mkdir(parents=True)
        (self.root / "Music/Albums/「Album」.txt").touch()
        with patch("audit_collection.layout_paths", return_value=paths):
            report = inventory([self.root])
        self.assertEqual(report["games"], [str(self.root / "Games/PC/Title")])
        self.assertEqual([Path(m["path"]).name for m in report["markers"]], ["「Album」.txt"])
        self.assertFalse(report["issues"])

    def test_console_and_other_media_are_checked_together(self):
        paths = layout_paths()
        title = self.root / paths["consoleGameDirectory"] / "[240229] Game"
        title.mkdir(parents=True)
        (title / "Not a product.iso").touch()
        web = self.root / paths["audio.webRadio"]
        web.mkdir(parents=True)
        (web / "「Show」.txt").touch()
        extra = self.root / paths["otherMedia"] / "[240229]「Title」BD/BDMV/STREAM"
        extra.mkdir(parents=True)
        (extra / "00001.m2ts").write_bytes(b"video")
        (extra / "setup.mdf").write_bytes(b"image")
        result = inventory([self.root])
        self.assertEqual(result["games"], [str(title)])
        self.assertEqual(len(result["markers"]), 1)
        self.assertEqual(result["media"], [{"path": str(extra), "files": 2, "audioFiles": 0}])
        self.assertEqual(result["issues"][0]["missing"], ".mds")
        (extra / "setup.mds").write_bytes(b"header")
        self.assertFalse(inventory([self.root])["issues"])
        (self.root / "3. Unknown").mkdir()
        self.assertEqual(inventory([self.root])["issues"][0]["code"], "unrecognized-media-root")

    def test_image_only_item_is_neither_a_marker_nor_automatically_complete(self):
        folder = self.root / "[240229]「A」Images"
        folder.mkdir()
        (folder / "Cover.jpg").write_bytes(b"jacket")
        result = inventory(media=[self.root])
        self.assertFalse(result["media"])
        self.assertFalse(result["markers"])
        self.assertEqual([i["code"] for i in result["issues"]], ["check-image-only-product"])

    def test_box_special_accepts_short_labels_and_preserves_disc_images(self):
        special = self.root / "SPECIAL"
        disc = special / "Disc 05"
        disc.mkdir(parents=True)
        (disc / "bonus.iso").write_bytes(b"image")
        (special / "Disc 06.txt").touch()
        result = inventory(box_media=[special])
        self.assertEqual(result["markers"], [{"path": str(special / "Disc 06.txt"), "kind": "text"}])
        self.assertFalse(result["issues"])

    def test_web_root_exposes_bad_groups_and_keeps_their_markers(self):
        paths = layout_paths()
        (self.root / paths["consoleGameDirectory"] / "Title").mkdir(parents=True)
        extra = self.root / paths["audio.web"] / "Live"
        extra.mkdir(parents=True)
        (extra / "「Song」.txt").touch()
        report = inventory([self.root])
        self.assertEqual([x["code"] for x in report["issues"]], ["unrecognized-web-category"])
        self.assertEqual(report["markers"][0]["section"], "audio.web")

    def test_a_disc_descriptor_belongs_with_the_product(self):
        paths = layout_paths()
        (self.root / paths["consoleGameDirectory"] / "Game").mkdir(parents=True)
        group = self.root / paths["otherMedia"]
        group.mkdir()
        (group / "「Disc」.mds").write_bytes(b"descriptor")
        (group / "「Disc」.mdf").write_bytes(b"data")
        (self.root / paths["audio.main"]).touch()
        issues = inventory([self.root])["issues"]
        self.assertCountEqual([x["code"] for x in issues], ["check-product-boundary", "invalid-category-path"])
        album = group / "「Disc」"
        album.mkdir()
        for member in group.glob("*.md*"):
            member.rename(album / member.name)
        self.assertEqual([x["code"] for x in inventory([self.root])["issues"]], ["invalid-category-path"])

    def test_empty_tracks_do_not_establish_an_album(self):
        (self.root / "Track.wav").touch()
        report = inventory(box_media=[self.root])
        self.assertFalse(report["media"])
        self.assertIn("empty-media", [x["code"] for x in report["issues"]])

    def test_explicit_roots_need_no_developer_layout(self):
        from unittest.mock import patch
        (self.root / "「A」.txt").touch()
        with patch("audit_collection.layout_paths", side_effect=AssertionError("unnecessary lookup")):
            result = inventory(media=[self.root])
        self.assertEqual(len(result["markers"]), 1)
        self.assertFalse(result["issues"])
