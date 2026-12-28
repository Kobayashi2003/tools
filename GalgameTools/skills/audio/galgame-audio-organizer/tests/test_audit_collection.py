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
            "same-image", "duplicate-marker", "marker-and-media", "nonstandard-marker", "single-image-in-bk"})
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
        normal = inventory(audio=[album])
        self.assertFalse(any(Path(m["path"]).parent == album for m in normal["markers"]))
        box = inventory(box_albums=[album])
        self.assertEqual(box["scope"], "box-album")
        self.assertCountEqual([x["kind"] for x in box["markers"]], ["image", "text", "text"])
        self.assertFalse(box["issues"])
        (album / "# [CD-01] Title.txt").touch()
        (album / "Cover.jpg").write_bytes(b"image")
        (album / "loose.wav").write_bytes(b"audio")
        self.assertCountEqual([x["code"] for x in inventory(box_albums=[album])["issues"]],
                              ["marker-and-media", "check-loose-file", "check-loose-file"])

    def test_box_product_with_artwork_only_and_full_date_needs_review(self):
        product = self.root / "[2401XX]「Title」Album"
        product.mkdir()
        (product / "Cover.jpg").write_bytes(b"cover")
        data = inventory(box_albums=[self.root])
        self.assertFalse(data["markers"])
        self.assertCountEqual([i["code"] for i in data["issues"]], ["check-box-date", "check-box-product"])

    def test_same_image_across_separate_boxes_is_intentional(self):
        boxes = [self.root / name / "ALBUM" for name in ("A", "B")]
        for album in boxes:
            album.mkdir(parents=True)
            (album / "[CD-01] Title.jpg").write_bytes(b"scan")
        self.assertFalse(inventory(box_albums=boxes)["issues"])
        (boxes[0] / "Second.jpg").write_bytes(b"scan")
        self.assertEqual(inventory(box_albums=boxes)["issues"][0]["code"], "same-image")
        with self.assertRaises(ValueError):
            inventory(audio=[self.root], box_albums=boxes)

    def test_explicit_roots_and_nonempty_text(self):
        (self.root / "[240101]「A」.txt").write_text("memo")
        (self.root / "「B」.txt").touch()
        (self.root / "「C」.jpg").touch()
        (self.root / "Empty").mkdir()
        data = inventory(audio=[self.root, self.root])
        self.assertEqual([x["kind"] for x in data["markers"]], ["text"])
        self.assertCountEqual([x["code"] for x in data["issues"]],
                              ["check-loose-file", "check-loose-file", "empty-or-inaccessible"])

    def test_aliases_do_not_collapse_distinct_edition_names(self):
        for name in ("[200101]「A」(DL)", "[200101]「A」(Disc)"):
            (self.root / (name + ".txt")).touch()
        self.assertFalse(inventory(audio=[self.root])["issues"])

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
        data = inventory(audio=[album, self.root])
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

    def test_explicit_roots_need_no_developer_layout(self):
        from unittest.mock import patch
        (self.root / "「A」.txt").touch()
        with patch("audit_collection.layout_paths", side_effect=AssertionError("unnecessary lookup")):
            result = inventory(audio=[self.root])
        self.assertEqual(len(result["markers"]), 1)
        self.assertFalse(result["issues"])
