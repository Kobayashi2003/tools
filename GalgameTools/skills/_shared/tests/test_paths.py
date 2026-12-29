import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from _shared.scripts.paths import Paths, SHARED, SKILLS_ROOT, filename, resource, split_template


class PathTests(unittest.TestCase):
    def setUp(self):
        sandbox = tempfile.TemporaryDirectory()
        self.addCleanup(sandbox.cleanup)
        self.base = Path(sandbox.name).resolve()
        self.config = self.base / "paths.toml"
        self.paths = Paths(self.config, {})

    def test_config_and_environment(self):
        root = self.base / "本地 作品"
        self.config.write_text(f'[roots]\ncollection = "{root.as_posix()}"\n', "utf8")
        self.assertEqual(self.paths.root("collection"), root)
        with self.assertRaises(ValueError):
            self.paths.root("workspace")
        self.paths.env["GALGAME_COLLECTION_ROOT"] = str(self.base)
        self.assertEqual(self.paths.resolve("collection.partial").parent, self.base)
        self.assertEqual(self.paths.resolve("mediaIndex.root").parent, self.base)
        self.paths.env["GALGAME_COLLECTION_ROOT"] = ""
        with self.assertRaises(ValueError):
            self.paths.root("collection")

    def test_partial_template_and_explicit_parent(self):
        path = self.paths.resolve("pcGamePathTemplate", base=self.base, developer="戯画")
        self.assertEqual(path.relative_to(self.base).parts[0], "戯画")
        self.assertEqual(path.name, "[{releaseDateYYMMDD}] {title}")
        self.assertFalse(path.exists())
        self.assertEqual(self.paths.resolve("collection.nukige", base=self.base).parent, self.base)
        self.assertEqual(self.paths.resolve("media.placeholder", base=self.base, markerPrefix="",
                                            productName="作品", extension="jpg").name, "作品.jpg")
        with self.assertRaises(ValueError):
            self.paths.resolve("audio.main")

    def test_developer_is_shared_by_both_game_layouts(self):
        fields = dict(developer="リドルソフト", releaseDateYYMMDD="011122", title="Title")
        folder = self.paths.resolve("developerPath", base=self.base, developer=fields["developer"])
        regular = self.paths.resolve("pcGamePathTemplate", base=self.base, **fields)
        flat = self.paths.resolve("nukige.game", base=self.base, **fields)
        self.assertEqual(regular, folder / "1. ゲーム - PC/[011122] Title")
        self.assertEqual(flat, self.base / "[リドルソフト][011122] Title")

    def test_release_date_precision(self):
        fields = dict(base=self.base, developer="A", title="Game")
        for key, expected in (("pcGamePathTemplate", "Game"), ("nukige.game", "[A] Game")):
            self.assertEqual(self.paths.resolve(key, releaseDateYYMMDD="", **fields).name, expected)
        for value in ("230229", "2400XX", "2413XX", "24XX01", "24XXXX~25XXXX", None):
            with self.assertRaises(ValueError):
                self.paths.resolve("nukige.game", releaseDateYYMMDD=value, **fields)

    def test_convert_names_once_at_the_storage_boundary(self):
        raw = 'A\\B/C:D*E?F"G<H>I|J\r\n1\r2\n3'
        disk = 'A＼B／C：D＊E？F＂G＜H＞I｜J_1_2_3'
        self.assertEqual(filename(raw), disk)
        self.assertEqual(filename(disk), disk)
        fields = dict(base=self.base, developer="A/B", title="X:Y?", releaseDateYYMMDD="260101")
        self.assertEqual(self.paths.resolve("pcGamePathTemplate", **fields),
                         self.base / "A／B/1. ゲーム - PC/[260101] X：Y？")
        self.assertEqual(self.paths.resolve("nukige.game", **fields), self.base / "[A／B][260101] X：Y？")
        self.assertEqual(self.paths.resolve("media.placeholder", base=self.base,
                                           markerPrefix="## ", productName="A*B", extension="jpg"),
                         self.base / "## A＊B.jpg")
        with self.assertRaises(ValueError):
            self.paths.resolve("media.artwork.single", base=self.base, artworkStem="Disc", extension="jpg/other")

    def test_box_member_is_one_component_below_the_category(self):
        for key, tail in {
            "gameDisc.directory": "GAME_DISC/A／B",
            "gameDisc.materials": "GAME_DISC/A／B/{discMaterialTypes}",
            "gameFiles.directory": "GAME_FILES/A／B",
            "patch.update": "PATCH/A／B",
            "patch.updatePackage": "PATCH/A／B/{patchPackageName}",
            "patch.crackNumbered": "PATCH_CRACK/A／B/crack{number}",
            "patch.uncensored": "PATCH_UNCENSORED/A／B/uncensored patch{methodSuffix}",
        }.items():
            with self.subTest(key=key):
                self.assertEqual(self.paths.resolve(key, base=self.base, member="A/B"), self.base / tail)
        self.assertEqual(self.paths.resolve("patch.crack", base=self.base), self.base / "PATCH_CRACK/crack")
        with self.assertRaises(ValueError):
            self.paths.resolve("game.serial", base=self.base, member="test")
        for bad in ("", "..", "A.", "CON"):
            with self.assertRaises(ValueError):
                self.paths.resolve("patch.crack", base=self.base, member=bad)

    def test_serial_and_minigame_paths(self):
        self.assertEqual(self.paths.resolve("game.serial", base=self.base), self.base / "SERIAL.txt")
        self.assertEqual(self.paths.resolve("gameDisc.serialCard", base=self.base),
                         self.base / "GAME_DISC/シリアルカード")
        self.assertEqual(self.paths.resolve("bonus.minigame", base=self.base, title="X:Y"),
                         self.base / "BONUS/ミニゲーム/X：Y")

    def test_invalid_paths(self):
        for bad in ("", ".", "relative", self.base / ".."):
            with self.assertRaises(ValueError):
                self.paths.resolve("developerPath", base=bad)
        for bad in ("..", "", "x.", "x ", "con", "COM¹.zip", "LPT2", "AUX .txt", "x\x07b"):
            with self.assertRaises(ValueError):
                self.paths.resolve("developerPath", base=self.base, developer=bad)
        with self.assertRaises(ValueError):
            self.paths.resolve("developerPath", base=self.base, unknown="x")
        for bad in ("${roots.unknown}/a", "x/${roots.collection}", "{broken", "../a"):
            with self.assertRaises(ValueError):
                split_template(bad)

    def test_live_save_overlap(self):
        self.paths.env["GALGAME_COLLECTION_ROOT"] = str(self.base)
        live = self.paths.resolve("save.live")
        for bad in (live, live / "slot", self.base):
            with self.assertRaises(ValueError):
                self.paths.check_target(bad)
        self.assertEqual(self.paths.check_target(self.base / "archive"), self.base / "archive")

    @unittest.skipUnless(os.name == "nt", "Windows path semantics")
    def test_unc(self):
        self.paths.env["GALGAME_NUKIGE_ROOT"] = "//server/share/日本語"
        self.assertEqual(self.paths.resolve("collection.nukige").parent, Path("//server/share/日本語"))

    def test_resources(self):
        self.assertEqual(resource("@skills/_shared/layout/collection-layout.toml"), SHARED / "layout" / "collection-layout.toml")
        self.assertEqual(resource("@skill:login-kf#section"), SKILLS_ROOT / "login/login-kf/SKILL.md")
        with self.assertRaises(ValueError):
            resource("@skills/../README.md")
        with self.assertRaises(KeyError):
            resource("@skill:unknown")

    def test_invalid_local_key(self):
        self.config.write_text('[roots]\ncollections = "wrong"', "utf8")
        with self.assertRaisesRegex(ValueError, "Unknown root"):
            self.paths.root("collection")

    def test_cli_from_another_directory(self):
        root = self.base / "整理记录 音声"
        env = dict(os.environ, GALGAME_WORKSPACE_ROOT=str(root), PYTHONIOENCODING="cp932")
        result = subprocess.check_output([sys.executable, "-B", str(SHARED / "scripts" / "paths.py"), "workspace.archive"],
                                         cwd=self.base, env=env, encoding="utf8")
        self.assertEqual(Path(result.strip()).parent, root)
        self.assertFalse(root.exists())
