import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from _shared.scripts.paths import Paths, SHARED, SKILLS_ROOT, resource, split_template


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
        self.assertEqual(self.paths.resolve("audioIndex.root").parent, self.base)
        self.paths.env["GALGAME_COLLECTION_ROOT"] = ""
        with self.assertRaises(ValueError):
            self.paths.root("collection")

    def test_partial_template_and_explicit_parent(self):
        path = self.paths.resolve("pcGamePathTemplate", base=self.base, publisher="戯画")
        self.assertEqual(path.relative_to(self.base).parts[0], "戯画")
        self.assertEqual(path.name, "[{releaseDateYYMMDD}] {title}")
        self.assertFalse(path.exists())
        self.assertEqual(self.paths.resolve("collection.nukige", base=self.base).parent, self.base)
        self.assertEqual(self.paths.resolve("audio.placeholder", base=self.base, markerPrefix="",
                                            productName="作品", extension="jpg").name, "作品.jpg")
        with self.assertRaises(ValueError):
            self.paths.resolve("audio.main")

    def test_invalid_paths(self):
        for bad in ("", ".", "relative", self.base / ".."):
            with self.assertRaises(ValueError):
                self.paths.resolve("publisherPath", base=bad)
        for bad in ("..", "", "x/y", "a\\b", "x:stream", "a\nb", "x.", "x "):
            with self.assertRaises(ValueError):
                self.paths.resolve("publisherPath", base=self.base, publisher=bad)
        with self.assertRaises(ValueError):
            self.paths.resolve("publisherPath", base=self.base, unknown="x")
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
