import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from inventory import inventory, layout
from manifest import current


class Boundaries(unittest.TestCase):
    def test_isolated_producers(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            main = layout()[0]['audio.main']
            for name in ('Good', 'Mixed', 'Empty'):
                (root/name/main).mkdir(parents=True)
            for name in ('Good', 'Mixed'):
                album = root/name/main/'[08XXXX]「Sample」'
                album.mkdir()
                (album/'a.wav').write_bytes(b'a')
            (root/'Mixed'/main/'cover.jpg').write_bytes(b'picture')
            (root/'Good'/main/'## [2505XX]「Marker」.txt').touch()
            rows, issues, empty = inventory([root], set())
            self.assertEqual(empty, ["Empty"])
            self.assertEqual(len(issues), 1)
            self.assertEqual([row[1].parts[0] for row in rows], ['Good', 'Good'])
            self.assertEqual(sum(row[3] for row in rows), 1)

    def test_ambiguous_legacy_manifest(self):
        with self.assertRaises(ValueError):
            current({'one': {'source': 'Album'}, 'two': {'source': 'Album'}})

    def test_only_markers_keeps_legacy_names_and_skips_media(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            main = root / "Sample" / layout()[0]["audio.main"]
            main.mkdir(parents=True)
            names = {"-- [08XXXX]「Sample」", "「Sample」特典「Vol.1」", "[240101]「A」 Vol.02",
                     "## [2505XX]「Marker」.txt"}
            for name in names:
                (main / name).touch()
            (main / "[240101]「A」.flac").write_bytes(b"audio")
            rows, errors, empty = inventory([root], set(), only_markers=True)
            self.assertFalse(errors)
            self.assertEqual({row[0].name for row in rows}, names)
            self.assertTrue(all(row[3] for row in rows))

    def test_distinct_formats_cannot_claim_one_restore_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            roots = [Path(tmp) / "One", Path(tmp) / "Two"]
            for root, extension in zip(roots, ["wav", "flac"]):
                album = root / "Sample" / layout()[0]["audio.main"] / "[240101]「Album」"
                album.mkdir(parents=True)
                (album / ("track." + extension)).write_bytes(b"track")
            rows, issues, empty = inventory(roots, set())
            self.assertEqual(rows, [])
            self.assertIn("Restore path collision", issues[0])

    def test_windows_producer_case_conflict_is_isolated(self):
        with tempfile.TemporaryDirectory() as tmp:
            roots = [Path(tmp) / "One", Path(tmp) / "Two"]
            for root, name in zip(roots, ["Sample", "SAMPLE"]):
                folder = root / name / layout()[0]["audio.main"]
                folder.mkdir(parents=True)
                (folder / ("「" + name + "」.txt")).touch()
            for selected in (set(), {"Sample"}):
                with self.subTest(selected=selected):
                    rows, issues, empty = inventory(roots, selected)
                    self.assertEqual(rows, [])
                    self.assertIn("Producer name collision", issues[0])
