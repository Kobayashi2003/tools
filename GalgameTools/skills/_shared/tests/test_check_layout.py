"""Exercise both CLI forms against a small, isolated skills tree."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from _shared.scripts.paths import SHARED


class LayoutCheckTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve() / "作品 資料"
        shared = self.root / "_shared"
        scripts = shared / "scripts"
        scripts.mkdir(parents=True)
        for file in ("paths.py", "check_layout.py"):
            shutil.copyfile(SHARED / "scripts" / file, scripts / file)
        self.checker = scripts / "check_layout.py"
        layout = shared / "layout"
        layout.mkdir()
        (layout / "collection-layout.toml").write_text(
            '[paths]\n"collection.sample" = "${roots.collection}/作品"\n', encoding="utf8")
        self.table = layout / "collection-layout.md"
        self.row = "| Sample | `collection.sample` | `作品` | `roots.collection` | Sample |\r\n"
        self.table.write_bytes(self.row.encode())
        self.readme = self.root / "README.md"
        self.readme.write_text("[Layout](_shared/layout/collection-layout.md)\n", encoding="utf8")

    def invoke(self, *args, module=False, success=True):
        command = ["-m", "_shared.scripts.check_layout"] if module else [str(self.checker)]
        result = subprocess.run([sys.executable, "-B", *command, *args],
                                cwd=self.root if module else self.root.parent,
                                capture_output=True, encoding="utf8", errors="replace")
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def test_cli_parity_without_machine_configuration(self):
        self.assertEqual(self.invoke(), self.invoke(module=True))
        self.assertFalse((self.root / "_shared/.local").exists())

    def test_sync_is_explicit_and_idempotent(self):
        old = self.row.replace("作品", "old").replace("roots.collection", "roots.workspace").encode()
        self.table.write_bytes(old)
        self.assertIn("out of date", self.invoke(success=False))
        self.assertEqual(self.table.read_bytes(), old)
        self.invoke("--sync", module=True)
        self.assertEqual(self.table.read_bytes(), self.row.encode())
        self.invoke("--sync")
        self.assertEqual(self.table.read_bytes(), self.row.encode())

    def test_sync_rejects_duplicate_or_missing_rows(self):
        for data in (b"", self.row.encode() * 2):
            self.table.write_bytes(data)
            self.invoke("--sync", success=False)
            self.assertEqual(self.table.read_bytes(), data)

    def test_broken_references_are_identified(self):
        for example in ("python -B _shared/old.py", "`@skill:missing`", "'@skills/_shared/stale.md'",
                        "[old](_shared/layout/collection-layout.md#missing)", "`collection.unknown`"):
            with self.subTest(example=example):
                self.readme.write_text(example, encoding="utf8")
                self.assertIn("README.md", self.invoke(success=False))
