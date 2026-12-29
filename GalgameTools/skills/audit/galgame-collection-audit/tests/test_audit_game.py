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

    def check_game(self, root=None, *, nukige=False, box=False):
        result = run("A+B", [root or self.game], nukige, self.root, box=box)
        self.assertEqual(result["games"][0]["blocked"], [])
        return result["games"][0]["issues"]

    def test_disk_spelling_does_not_change_developer_identity(self):
        game = self.root / "[A／B][240229] Title"
        game.mkdir()
        result = run("A/B", [game], True, self.root)
        self.assertEqual(result["developer"], "A/B")
        self.assertNotIn("game-path", {item["code"] for item in result["games"][0]["issues"]})
        self.config.write_text('developers = ["A/B"]', "utf-8")
        self.assertEqual(run("A/B", [game], True, self.root)["status"], "excluded")

    def test_exclusion_before_layout_or_disk_access(self):
        self.config.write_text('developers = ["A+B"]', "utf-8-sig")
        with patch("audit_game.layout_paths", side_effect=AssertionError), patch("audit_game.directory", side_effect=AssertionError):
            for flat in (False, True):
                self.assertEqual(run("a+b", [self.root / "unavailable"], flat, self.root)["status"], "excluded")
            self.assertEqual(run("A+BC", [], False, self.root)["status"], "eligible")

    def test_invalid_list_never_becomes_an_empty_list(self):
        for text in ('developer = ["X"]', 'developers = "X"', 'developers = [1]', 'developers = [" "]', '['):
            self.config.write_text(text, "utf8")
            with self.assertRaises(ValueError):
                run("A+B", [self.game], False, self.root)

    def test_explicit_scope_and_failed_target(self):
        (self.game / "unplaced").mkdir()
        result = run("A+B", [self.game, self.game, self.root / "missing"], False, self.root)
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

    def test_partial_dates_do_not_hide_invalid_prefixes(self):
        for flat in (True, False):
            parent, dev = (self.root, "[A+B]") if flat else (self.game.parent, "")
            for value in ("0207XX", "02XXXX", "", "0213XX", "02XX01", "0209XX~0301XX", "XXXXXX"):
                prefix = dev + (f"[{value}]" if value else "")
                game = parent / (prefix + " Game").lstrip()
                (game / "GAME_DISC").mkdir(parents=True)
                (game / "GAME_DISC/main.iso").write_bytes(b"test")
                issues = self.check_game(game, nukige=flat)
                expected = [] if value in ("0207XX", "02XXXX", "") else ["release-date"]
                self.assertEqual([i["code"] for i in issues], expected)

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

    def test_disc_title_containing_a_material_word_still_counts_as_media(self):
        disc = self.game / "GAME_DISC/Disc 01「恋のマニュアル」"
        disc.mkdir(parents=True)
        (disc / "disc.iso").write_bytes(b"image")
        self.assertEqual(self.check_game(box=True), [])
        scans = self.game / "GAME_DISC/レーベル＆ジャケット"
        scans.mkdir()
        (scans / "cover.jpg").write_bytes(b"scan")
        issues = self.check_game(box=True)
        self.assertEqual([(i["code"], i["detail"]) for i in issues],
                         [("disc-material-name", "レーベル・ジャケット")])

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

    def test_box_mode_checks_members_without_relaxing_regular_layout(self):
        (self.game / "GAME_UNFOUND.txt").touch()
        for name in ("ALBUM", "SPECIAL", "PATCH_CRACK/crack", "PATCH_CRACK/A/crack",
                     "PATCH_CRACK/B/crack1", "PATCH_CRACK/B/crack2",
                     "PATCH_UNCENSORED/A/uncensored patch (AI)"):
            folder = self.game / name
            folder.mkdir(parents=True)
            (folder / "data").write_bytes(b"x")
        (self.game / "PATCH_CRACK/A/crack/data.bak").write_bytes(b"backup")
        self.assertEqual(self.check_game(box=True), [])
        self.assertEqual({x["code"] for x in self.check_game()}, {"check-placement", "patch-name"})
        (self.game / "PATCH_CRACK/A/crack1").mkdir()
        (self.game / "PATCH_CRACK/B/extra/crack").mkdir(parents=True)
        self.assertCountEqual([x["code"] for x in self.check_game(box=True)],
                              ["mixed-patch-numbering", "empty-directory", "patch-name"])
        with self.assertRaises(ValueError):
            self.check_game(box=True, nukige=True)

    def test_serial_is_metadata_only(self):
        (self.game / "GAME_UNFOUND.txt").touch()
        serial = self.game / "SERIAL.txt"
        serial.write_text("private-sample", encoding="utf8")
        layout = layout_paths()
        with patch.object(Path, "open", side_effect=AssertionError("unexpected read")):
            report = audit_game(self.game, "A+B", False, layout)
        self.assertEqual(report["issues"], [])
        self.assertNotIn("private-sample", json.dumps(report))
        serial.write_bytes(b"")
        self.assertEqual(self.check_game()[0]["code"], "invalid-serial-file")
        serial.unlink()
        serial.mkdir()
        self.assertEqual(self.check_game()[0]["code"], "invalid-serial-file")
        serial.rmdir()
        (self.game / "PATCH_CRACK/serial").mkdir(parents=True)
        self.assertEqual(self.check_game()[0]["code"], "check-serial-location")

    def test_serial_card_is_not_game_media(self):
        card = self.game / "GAME_DISC/シリアルカード"
        card.mkdir(parents=True)
        (card / "card.jpg").write_bytes(b"x")
        for marker in ("GAME_UNFOUND.txt", "GAME_NOT_REQUIRED.txt"):
            (self.game / marker).touch()
            self.assertEqual(self.check_game(), [])
            (self.game / marker).unlink()
        (self.game / "GAME_FILES").mkdir()
        (self.game / "GAME_FILES/game.exe").write_bytes(b"x")
        self.assertEqual(self.check_game(), [])

    def test_original_discs_belong_outside_game_utilities(self):
        (self.game / "GAME_UNFOUND.txt").touch()
        for name in ("PATCH/addon/Disc.mdf", "PATCH/patch.bin", "BONUS/DVD/VIDEO_TS/VTS_01.VOB"):
            path = self.game / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"sample")
        self.assertEqual([i["code"] for i in self.check_game()], ["check-supplement-disc"] * 2)
        (self.game / "SPECIAL").mkdir()
        (self.game / "SPECIAL/disc.iso").write_bytes(b"sample")
        self.assertIn("check-placement", {i["code"] for i in self.check_game()})
        self.assertNotIn("check-placement", {i["code"] for i in self.check_game(box=True)})

    def test_minigame_is_separate_from_game_media(self):
        base = self.game / "BONUS/ミニゲーム"
        (base / "Name").mkdir(parents=True)
        (base / "Name/sample.iso").write_bytes(b"x")
        self.assertEqual(self.check_game()[0]["code"], "missing-game-marker")
        (self.game / "GAME_UNFOUND.txt").touch()
        self.assertEqual([i["code"] for i in self.check_game()], ["check-supplement-disc"])
        (base / "Name/sample.iso").rename(base / "Name/play.exe")
        self.assertEqual(self.check_game(), [])
        (base / "misplaced.zip").touch()
        self.assertEqual(self.check_game()[0]["code"], "missing-subfolder")

    def test_redundant_label_and_possible_minigame_need_review(self):
        (self.game / "GAME_UNFOUND.txt").touch()
        game = self.game.rename(self.game.with_name("[240229] [A+B] Title"))
        self.assertEqual(self.check_game(game)[0]["code"], "check-developer-prefix")
        game = game.rename(game.with_name("[240229] A+B Anniversary BOX"))
        self.assertEqual(self.check_game(game, box=True), [])
        game = game.rename(game.with_name("[240229] 「Title」 ミニゲーム「Mini」"))
        self.assertEqual(self.check_game(game)[0]["code"], "check-minigame")

    def test_empty_runtime_path_is_not_an_empty_collection_folder(self):
        (self.game / "GAME_FILES/UserData").mkdir(parents=True)
        (self.game / "GAME_FILES/game.exe").write_bytes(b"x")
        self.assertEqual(self.check_game(), [])
        (self.game / "PATCH_CRACK").mkdir()
        self.assertEqual(self.check_game()[0]["code"], "empty-directory")

    def test_backup_is_a_companion_and_not_a_second_patch(self):
        patch_dir = self.game / "PATCH_CRACK/crack"
        patch_dir.mkdir(parents=True)
        (patch_dir / "game.exe.bak").write_bytes(b"original")
        (self.game / "GAME_DISC").mkdir()
        (self.game / "GAME_DISC/title.mdx").write_bytes(b"image")
        self.assertEqual([x["code"] for x in self.check_game()], ["check-backup-only"])
        (patch_dir / "game.exe").write_bytes(b"patch")
        self.assertEqual(self.check_game(), [])
        (self.game / "PATCH").mkdir()
        (self.game / "PATCH/SERIAL.txt").write_bytes(b"private-sample")
        self.assertEqual(self.check_game()[0]["code"], "check-serial-location")

    def test_marker_lifecycle(self):
        (self.game / "BONUS/art").mkdir(parents=True)
        (self.game / "BONUS/art/cover.jpg").write_bytes(b"scan")
        self.assertEqual([x["code"] for x in self.check_game()], ["missing-game-marker"])
        wanted = self.game / "GAME_UNFOUND.txt"
        exempt = self.game / "GAME_NOT_REQUIRED.txt"
        for marker, state in [(wanted, "unfound"), (exempt, "not_required")]:
            marker.touch()
            report = run("A+B", [self.game], False, self.root)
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
        result = run("A+B", [self.game], False, self.root)
        self.assertEqual(result["status"], "blocked")
        self.assertNotIn("secret", json.dumps(result))
        self.assertEqual(result["games"][0]["media"], "blocked")
        self.assertEqual(result["games"][0]["issues"], [])
        (target / "child").mkdir()
        result = run("A+B", [link / "child"], False, self.root)
        self.assertEqual(result["status"], "blocked")

    def test_developer_and_edition_are_independent_of_collection_status(self):
        (self.game / "GAME_FILES").mkdir()
        (self.game / "GAME_FILES/game.exe").write_bytes(b"test")
        self.assertEqual(self.check_game(), [])
        other = run("Other", [self.game], False, self.root)
        self.assertEqual(other["games"][0]["issues"][0]["code"], "game-path")
        special = self.game.rename(self.game.with_name("[240229] Title 特別版"))
        self.assertEqual(self.check_game(special)[0]["code"], "check-edition-label")
        self.assertTrue(special.is_dir())

    def test_preserve_only_the_named_game(self):
        (self.root / "overrides").mkdir()
        (self.root / "overrides/A+B.md").write_text(
            '+++\npreserve=["1. ゲーム - PC/[240229] Title"]\n+++\n', "utf8")
        result = run("A+B", [self.game], False, self.root)
        self.assertEqual(result["status"], "skipped")
        self.assertEqual(result["skipped"][0]["role"], "preserved")

    def test_cli_is_read_only_from_other_directory(self):
        # Isolate the CLI from the user's machine-specific exclusions.
        skills = Path(__file__).resolve().parents[3]
        for rel in ("audit/galgame-collection-audit/scripts/audit_game.py", "_shared/scripts/paths.py",
                    "_shared/scripts/collection_files.py", "_shared/scripts/collection_rules.py", "_shared/layout/collection-layout.toml"):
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
