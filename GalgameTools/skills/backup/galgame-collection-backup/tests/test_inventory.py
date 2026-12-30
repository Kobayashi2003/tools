import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from inventory import inventory, layout
from manifest import current, publish, safe
from unittest.mock import patch


class Boundaries(unittest.TestCase):
    def test_local_rules_flatten_groups_and_do_not_pack_a_series(self):
        with tempfile.TemporaryDirectory() as tmp:
            local = Path(tmp) / "private"
            root = Path(tmp) / "collection"
            (local / "overrides").mkdir(parents=True)
            series = root / "Sample/2. 音声/「Series」"
            album = series / "Set"
            (album / "[240101] Disc").mkdir(parents=True)
            (album / "[240101] Disc/track.wav").write_bytes(b"audio")
            (series / "[240101] Missing.txt").touch()
            (series / "Private").mkdir()
            (root / "Skip/2. Unknown").mkdir(parents=True)
            (local / "exclusions.toml").write_text('developers=["Skip"]', "utf8")
            rows, errors, _, _ = inventory([root], set(), local=local)
            self.assertFalse(rows)
            self.assertIn("Confirm product boundary", errors[0])
            (local / "overrides/Sample.md").write_text(
                '+++\nexclude=["2. 音声/「Series」/Private"]\n[media]\ngroups=["2. 音声/「Series」"]\n'
                'products=["2. 音声/「Series」/Set"]\n+++', "utf8")
            rows, errors, empty, skipped = inventory([root], set(), local=local)
            self.assertEqual((errors, empty), ([], []))
            self.assertEqual(skipped, {Path("Skip"): "excluded", Path("Sample/2. 音声/「Series」/Private"): "excluded"})
            self.assertEqual({r[2] for r in rows}, {Path("Sample/メディア/Set (WAV).rar"),
                                                   Path("Sample/メディア/[未所持][240101] Missing.txt")})
            self.assertEqual({r[1].parent for r in rows}, {series.relative_to(root)})

    def test_media_sections_are_complete_or_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            developer = root / "Maker"
            paths, web = layout()
            for branch in (paths["audio.main"], *web, paths["otherMedia"]):
                item = developer / branch / f"[240229]「Game」{branch.name}"
                item.mkdir(parents=True)
                (item / "data.iso").write_bytes(b"x")
            rows, issues, _, _ = inventory([root], set())
            self.assertFalse(issues)
            self.assertEqual(len(rows), 2 + len(web))
            (developer / "2. Unknown").mkdir()
            rows, issues, _, _ = inventory([root], set())
            self.assertFalse(rows)
            self.assertIn("Check media section", issues[0])

    def test_other_media_and_web_groups_are_not_archived_as_one_product(self):
        paths, web = layout()
        for section in (paths["otherMedia"], *web):
            with self.subTest(section=section), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                group = root / "Maker" / section / "Series" / "「First」"
                group.mkdir(parents=True)
                (group / "item.iso").write_bytes(b"disc")
                rows, issues, _, _ = inventory([root], set())
                self.assertFalse(rows)
                self.assertIn("Confirm product boundary", issues[0])

    def test_disc_pair_must_stay_in_one_backup_item(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            group = root / "Maker" / layout()[0]["otherMedia"]
            group.mkdir(parents=True)
            for suffix in ("mdf", "mds"):
                (group / ("「Disc」." + suffix)).write_bytes(b"data")
            rows, issues, _, _ = inventory([root], set())
            self.assertFalse(rows)
            self.assertIn("Confirm product boundary", issues[0])
            album = group / "「Disc」"
            album.mkdir()
            for member in group.glob("*.md*"):
                member.rename(album / member.name)
            rows, issues, _, _ = inventory([root], set())
            self.assertFalse(issues)
            self.assertEqual(len(rows), 1)
            self.assertEqual(len(rows[0][-1]), 2)

    def test_isolated_developers(self):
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
            rows, issues, empty, _ = inventory([root], set())
            self.assertEqual(empty, ["Empty"])
            self.assertEqual(len(issues), 1)
            self.assertEqual([row[1].parts[0] for row in rows], ['Good', 'Good'])
            self.assertEqual(sum(row[3] for row in rows), 1)

    def test_catalog_failure_rolls_back_payload_and_memory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out, stage, file = root / "a.rar", root / "stage", root / "A.json"
            stage.write_bytes(b"new")
            file.write_text("{}", "utf8")
            for exists in (False, True):
                if exists:
                    out.write_bytes(b"old")
                old = {out.name: {"source": "a"}} if exists else {}
                data = old.copy()
                with patch.object(Path, "replace", side_effect=OSError("busy")), self.assertRaises(OSError):
                    publish(file, data, out.name, dict(source="a", bytes=3), stage, out)
                self.assertEqual(data, old)
                self.assertEqual(out.read_bytes() if out.exists() else None, b"old" if exists else None)
                self.assertEqual(stage.read_bytes(), b"new")
                self.assertEqual(file.read_text("utf8"), "{}")
                self.assertEqual(set(root.iterdir()), {file, stage, out} if exists else {file, stage})

    def test_manifest_cannot_escape_the_target(self):
        for bad in ("../parent", "x/.. /parent", "C:/outside", "x/CON.txt", "x/file:stream"):
            with self.assertRaises(ValueError):
                safe(Path.cwd(), bad)

    def test_ambiguous_manifest(self):
        with self.assertRaises(ValueError):
            current({'one': {'source': 'Album'}, 'two': {'source': 'Album'}})

    def test_marker_backup_keeps_extensionless_names_and_skips_media(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            main = root / "Sample" / layout()[0]["audio.main"]
            main.mkdir(parents=True)
            names = {"-- [08XXXX]「Sample」", "「Sample」特典「Vol.1」", "[240101]「A」 Vol.02",
                     "## [2505XX]「Marker」.txt"}
            for name in names:
                (main / name).touch()
            (main / "[240101]「A」.flac").write_bytes(b"audio")
            rows, errors, empty, _ = inventory([root], set(), only_markers=True)
            self.assertFalse(errors)
            self.assertEqual({row[0].name for row in rows}, names)
            self.assertTrue(all(row[3] for row in rows))

    def test_distinct_formats_cannot_claim_one_restore_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            roots = [Path(tmp) / "One", Path(tmp) / "Two"]
            for root, extension in zip(roots, ["wav", "flac"], strict=True):
                album = root / "Sample" / layout()[0]["audio.main"] / "[240101]「Album」"
                album.mkdir(parents=True)
                (album / ("track." + extension)).write_bytes(b"track")
            rows, issues, empty, _ = inventory(roots, set())
            self.assertEqual(rows, [])
            self.assertIn("Restore path collision", issues[0])

    def test_windows_developer_case_conflict_is_isolated(self):
        with tempfile.TemporaryDirectory() as tmp:
            roots = [Path(tmp) / "One", Path(tmp) / "Two"]
            for root, name in zip(roots, ["Sample", "SAMPLE"], strict=True):
                folder = root / name / layout()[0]["audio.main"]
                folder.mkdir(parents=True)
                (folder / ("「" + name + "」.txt")).touch()
            for selected in (set(), {"Sample"}):
                with self.subTest(selected=selected):
                    rows, issues, empty, _ = inventory(roots, selected)
                    self.assertEqual(rows, [])
                    self.assertIn("Developer name collision", issues[0])
