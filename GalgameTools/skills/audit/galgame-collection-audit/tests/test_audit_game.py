import json
import os
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from audit_game import audit_game, layout_paths, run


class AuditTests(unittest.TestCase):
    def setUp(self):
        area = tempfile.TemporaryDirectory()
        self.addCleanup(area.cleanup)
        self.root = Path(area.name).resolve()
        self.config = self.root / "exclusions.toml"
        self.game = self.root / "A+B/1. ゲーム - PC/[240229] Title"
        self.game.mkdir(parents=True)

    def check_game(self, root=None, *, nukige=False):
        result = run("A+B", [root or self.game], nukige, self.config)
        self.assertEqual(result["games"][0]["blocked"], [])
        return result["games"][0]["issues"]

    def test_disk_spelling_does_not_change_developer_identity(self):
        game = self.root / "[A／B][240229] Title"
        game.mkdir()
        result = run("A/B", [game], True, self.config)
        self.assertEqual(result["developer"], "A/B")
        self.assertNotIn("game-path", {item["code"] for item in result["games"][0]["issues"]})
        self.config.write_text('developers = ["A/B"]', "utf-8")
        self.assertEqual(run("A/B", [game], True, self.config)["status"], "excluded")

    def test_exclusion_before_layout_or_disk_access(self):
        self.config.write_text('developers = ["A+B"]', "utf-8-sig")
        with patch("audit_game.layout_paths", side_effect=AssertionError), patch("audit_game.directory", side_effect=AssertionError):
            for flat in (False, True):
                self.assertEqual(run("a+b", [self.root / "unavailable"], flat, self.config)["status"], "excluded")
            self.assertEqual(run("A+BC", [], False, self.config)["status"], "eligible")

    def test_invalid_list_never_becomes_an_empty_list(self):
        for text in ('developer = ["X"]', 'developers = "X"', 'developers = [1]', 'developers = [" "]', '['):
            self.config.write_text(text, "utf8")
            with self.assertRaises(ValueError):
                run("A+B", [self.game], False, self.config)

    def test_explicit_scope_and_failed_target(self):
        (self.game / "unplaced").mkdir()
        result = run("A+B", [self.game, self.game, self.root / "missing"], False, self.config)
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(len(result["games"]), 2)
        self.assertEqual({x["code"] for x in result["games"][0]["issues"]},
                         {"check-placement", "missing-game-marker"})
        self.assertTrue(result["games"][1]["blocked"])

    def test_flat_layout_and_real_date(self):
        game = self.root / "[A+B][240229] Works"
        for name in ("ALBUM", "SPECIAL"):
            (game / name).mkdir(parents=True)
            (game / name / "untouched").touch()
        (game / "GAME_NOT_REQUIRED.txt").touch()
        self.assertEqual(self.check_game(game, nukige=True), [])
        other = game.rename(self.root / "[A+B][230229] Works")
        self.assertEqual(self.check_game(other, nukige=True)[0]["code"], "release-date")

    def test_layout_is_read_from_shared_templates(self):
        game = self.root / "A+B/Games/PC/[240229] Title"
        (game / "Files").mkdir(parents=True)
        (game / "Files/data.bin").write_bytes(b"test")
        layout = layout_paths()
        layout["pcGamePathTemplate"] = "{developer}/Games/PC/[{releaseDateYYMMDD}] {title}"
        layout["gameFiles.directory"] = "Files"
        self.assertEqual(audit_game(game, "A+B", False, layout)["issues"], [])

    def test_disc_group_and_materials(self):
        disc = self.game / "GAME_DISC/Disc1"
        disc.mkdir(parents=True)
        for file in ("a.1.IMG", "a.1.sub", "B.mds", "b.ISO", "c.MDF", "C.MDS"):
            (disc / file).write_bytes(b"test")
        issues = self.check_game()
        self.assertEqual([x["detail"] for x in issues], [".ccd"])
        self.assertTrue(issues[0]["path"].endswith("a.1"))
        (disc / "a.1.ccd").write_bytes(b"test")
        (disc / "レーベル・マニュアル").mkdir()
        (disc / "レーベル・マニュアル/data").touch()
        self.assertEqual(self.check_game()[0]["detail"], "マニュアル・レーベル")

    def test_packages_and_save_wrapper(self):
        for folder in ("PATCH_CRACK/crack1", "PATCH_CRACK/crack2", "PATCH_UNCENSORED/uncensored patch 1 (AI)",
                       "PATCH_UNCENSORED/uncensored patch 2 (Hand Drawn)", "SAVE_FULL/abc"):
            (self.game / folder).mkdir(parents=True)
            (self.game / folder / "data").touch()
        (self.game / "GAME_UNFOUND.txt").touch()
        (self.game / "PATCH").mkdir()
        (self.game / "PATCH/original.zip").touch()
        self.assertEqual(self.check_game(), [])
        (self.game / "PATCH_CRACK/patch").touch()
        (self.game / "PATCH_CRACK/crack 3").mkdir()
        (self.game / "SAVE_FULL/abc/abc").mkdir()
        (self.game / "PATCH_UNCENSORED/uncensored patch 2").mkdir()
        self.assertEqual({x["code"] for x in self.check_game()},
                         {"loose-patch", "patch-name", "check-save-wrapper", "duplicate-patch-number", "empty-directory"})

    def test_marker_lifecycle(self):
        (self.game / "BONUS/art").mkdir(parents=True)
        (self.game / "BONUS/art/cover.jpg").write_bytes(b"scan")
        self.assertEqual([x["code"] for x in self.check_game()], ["missing-game-marker"])
        wanted = self.game / "GAME_UNFOUND.txt"
        exempt = self.game / "GAME_NOT_REQUIRED.txt"
        for marker, state in [(wanted, "unfound"), (exempt, "not_required")]:
            marker.touch()
            report = run("A+B", [self.game], False, self.config)
            self.assertEqual(report["status"], "checked")
            self.assertEqual(report["games"][0]["media"], state)
            marker.unlink()
        wanted.touch()
        exempt.touch()
        self.assertEqual(self.check_game()[0]["code"], "conflicting-game-markers")
        exempt.unlink()
        (self.game / "GAME_FILES/sub").mkdir(parents=True)
        (self.game / "GAME_FILES/sub/game.exe").write_bytes(b"test")
        self.assertEqual(self.check_game()[0]["code"], "game-marker-with-media")
        wanted.unlink()
        self.assertEqual(self.check_game(), [])
        (self.game / "GAME_DISC").mkdir()
        (self.game / "GAME_DISC/a.iso").write_bytes(b"test")
        self.assertEqual(self.check_game(), [])
        exempt.touch()
        self.assertEqual(self.check_game()[0]["code"], "game-marker-with-media")

    def test_marker_must_be_an_empty_regular_file(self):
        marker = self.game / "GAME_UNFOUND.txt"
        marker.write_text("keep", encoding="utf8")
        self.assertEqual(self.check_game()[0]["code"], "invalid-game-marker")
        self.assertEqual(marker.read_text("utf8"), "keep")
        marker.unlink()
        marker.mkdir()
        self.assertEqual(self.check_game()[0]["code"], "invalid-game-marker")

    def test_no_false_media_from_incomplete_files_or_artwork(self):
        for index, rel in enumerate(["GAME_DISC/レーベル/scan.jpg", "GAME_DISC/only.mds",
                                     "GAME_FILES/readme.txt", "GAME_FILES/game.exe.part",
                                     "GAME_FILES/img/cover.png", "GAME_DISC/empty.iso", "GAME_FILES/empty/"]):
            with self.subTest(rel=rel):
                game = self.game.with_name("[240229] Game" + str(index))
                path = game / rel
                path.parent.mkdir(parents=True)
                if rel.endswith("/"):
                    path.mkdir()
                else:
                    path.write_bytes(b"" if rel.endswith(".iso") else b"test")
                report = audit_game(game, "A+B", False, layout_paths())
                self.assertEqual(report["media"], "review")
                codes = {x["code"] for x in report["issues"]}
                self.assertTrue(codes)
                self.assertNotIn("missing-game-marker", codes)

    def test_unrelated_leftovers_do_not_change_media(self):
        (self.game / "GAME_UNFOUND.txt").touch()
        (self.game / "download.part").touch()
        result = audit_game(self.game, "A+B", False, layout_paths())
        self.assertEqual(result["media"], "unfound")
        self.assertEqual([x["code"] for x in result["issues"]], ["check-leftover"])

    def test_unreadable_disc_does_not_mean_absent(self):
        (self.game / "GAME_DISC").mkdir()
        with patch("audit_game.GameAudit.disc", side_effect=PermissionError("offline")):
            result = audit_game(self.game, "A+B", False, layout_paths())
        self.assertEqual(result["media"], "blocked")
        self.assertEqual(result["issues"], [])

    def test_empty_media_folder_cannot_stand_in_for_a_marker(self):
        (self.game / "GAME_FILES").mkdir()
        (self.game / "GAME_UNFOUND.txt").touch()
        report = audit_game(self.game, "A+B", False, layout_paths())
        self.assertEqual(report["media"], "review")
        self.assertEqual([x["code"] for x in report["issues"]], ["empty-directory"])

    def test_wrong_media_type_and_misplaced_marker(self):
        (self.game / "GAME_DISC").touch()
        (self.game / "GAME_FILES").mkdir()
        (self.game / "GAME_FILES/GAME_UNFOUND.txt").touch()
        self.assertEqual({x["code"] for x in self.check_game()}, {"expected-media-directory", "no-game-data"})

    def test_material_only_release_needs_materials(self):
        marker = self.game / "GAME_NOT_REQUIRED.txt"
        marker.touch()
        self.assertEqual([x["code"] for x in self.check_game()], ["check-missing-extras"])
        self.assertTrue(marker.exists())

    def test_incomplete_disc_is_not_a_verified_copy(self):
        (self.game / "GAME_DISC").mkdir()
        (self.game / "GAME_DISC/game.mdf").write_bytes(b"disc")
        report = audit_game(self.game, "A+B", False, layout_paths())
        self.assertEqual(report["media"], "review")
        self.assertEqual([x["code"] for x in report["issues"]], ["check-disc-companion"])

    def test_marker_names_from_layout(self):
        layout = layout_paths()
        layout["game.unfound"] = "Missing.txt"
        (self.game / "Missing.txt").touch()
        result = audit_game(self.game, "A+B", False, layout)
        self.assertEqual(result["media"], "unfound")
        self.assertEqual(result["issues"], [])

    def test_link_never_followed(self):
        target = self.root / "external"
        target.mkdir()
        (target / "secret.mdf").touch()
        link = self.game / "GAME_DISC"
        if os.name == "nt":
            subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                            "New-Item -ItemType Junction -Path $env:LINK_PATH -Target $env:LINK_TARGET -ErrorAction Stop"],
                           env=dict(os.environ, LINK_PATH=str(link), LINK_TARGET=str(target)),
                           check=True, capture_output=True)
        else:
            link.symlink_to(target, target_is_directory=True)
        result = run("A+B", [self.game], False, self.config)
        self.assertEqual(result["status"], "blocked")
        self.assertNotIn("secret", json.dumps(result))
        self.assertEqual(result["games"][0]["media"], "blocked")
        self.assertEqual(result["games"][0]["issues"], [])
        (target / "child").mkdir()
        result = run("A+B", [link / "child"], False, self.config)
        self.assertEqual(result["status"], "blocked")

    def test_developer_and_edition_are_independent_of_collection_status(self):
        (self.game / "GAME_FILES").mkdir()
        (self.game / "GAME_FILES/game.exe").write_bytes(b"test")
        self.assertEqual(self.check_game(), [])
        other = run("Other", [self.game], False, self.config)
        self.assertEqual(other["games"][0]["issues"][0]["code"], "game-path")
        special = self.game.rename(self.game.with_name("[240229] Title 特別版"))
        self.assertEqual(self.check_game(special)[0]["code"], "check-edition-label")
        self.assertTrue(special.is_dir())

    def test_cli_is_read_only_from_other_directory(self):
        # Isolate the CLI from the user's machine-specific exclusions.
        skills = Path(__file__).resolve().parents[3]
        for rel in ("audit/galgame-collection-audit/scripts/audit_game.py", "_shared/scripts/paths.py",
                    "_shared/scripts/collection_files.py", "_shared/layout/collection-layout.toml"):
            target = self.root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(skills / rel, target)
        script = self.root / "audit/galgame-collection-audit/scripts/audit_game.py"
        before = list(self.root.rglob("*"))
        response = subprocess.run([sys.executable, "-B", "-X", "utf8", str(script), "--developer", "A+B", str(self.game)],
                                  cwd=self.root, capture_output=True)
        self.assertEqual(response.returncode, 1, response.stderr)
        self.assertEqual(json.loads(response.stdout)["status"], "review")
        self.assertEqual(list(self.root.rglob("*")), before)
