from contextlib import redirect_stdout
from io import StringIO
import json
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from inventory import layout
from backup import main


class RoundTrip(unittest.TestCase):
    def test_multiple_web_marker_transitions_and_original_restore(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            target, source, restored = base / "backup", base / "source", base / "restored"
            target.mkdir()
            script = Path(__file__).resolve().parents[1] / "scripts/backup.py"
            index = base / "index.json"
            branch = source / "Sample" / sorted(layout()[1])[0]
            branch.mkdir(parents=True)
            entries = []
            for title in ["[220214]「Game」First", "「Game」Second"]:
                (branch / f"## {title}.jpg").write_bytes(title.encode())
                entries.append(dict(title=title, localState="alternate"))
            index.write_text(json.dumps(dict(company="Sample", entries=entries)), "utf8")

            def call(command, *options, success=True):
                result = subprocess.run([sys.executable, "-B", "-X", "utf8", script, command,
                                         "--all", "--target", target, *options], capture_output=True)
                self.assertEqual(result.returncode, 0 if success else 1, result.stdout + result.stderr)
                return result.stdout

            call("run", "--source", source)
            self.assertTrue((target / "Sample/メディア/[要確認][WEB]「Game」First.jpg").is_file())
            call("run", "--source", source, "--index", index)
            self.assertTrue((target / "Sample/メディア/[別版有][WEB]「Game」First.jpg").is_file())
            self.assertEqual(len(list((target / "Sample/メディア").iterdir())), 2)
            report = call("run", "--source", source, success=False)
            self.assertIn(b"Unresolved marker change", report)
            call("verify", "--full")
            call("restore", "--output", restored)
            for f in branch.iterdir():
                self.assertEqual((restored / f.relative_to(source)).read_bytes(), f.read_bytes())

    def test_retained_skip_does_not_mask_other_missing_items(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            local = root / "local"
            (local / "overrides").mkdir(parents=True)
            source = root / "source"
            target = root / "target"
            target.mkdir()
            section = source / "Sample/2. 音声"
            section.mkdir(parents=True)
            later = section / "[240101] Later.txt"
            other = section / "[240102] Other.txt"
            later.touch()
            other.touch()

            def invoke(command, expected=0, *extra):
                output = StringIO()
                args = ["backup", command, "--source", str(source), "--target", str(target),
                        "--developer", "Sample", *extra]
                with patch("_shared.scripts.collection_rules.LOCAL", local), patch.object(sys, "argv", args):
                    with patch("backup.logging.basicConfig"), redirect_stdout(output):
                        self.assertEqual(main(), expected, output.getvalue())
                return output.getvalue()

            invoke("run")
            (local / "overrides/Sample.md").write_text(
                '+++\npreserve=["2. 音声/[240101] Later.txt"]\n+++', "utf8")
            later.unlink()
            self.assertIn("PRESERVED", invoke("plan"))
            self.assertNotIn("Missing item", invoke("plan", 0, "--item", later.relative_to(source).as_posix()))
            other.unlink()
            report = invoke("plan", 1)
            self.assertEqual(report.count("REVIEW retained"), 1)
            self.assertIn("Other.txt", report)
            self.assertTrue((target / "Sample/メディア/[未所持][240101] Later.txt").exists())
            invoke("verify")
            restored = root / "restored"
            invoke("restore", 0, "--output", str(restored))
            self.assertTrue((restored / later.relative_to(source)).exists())

    def test_item(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            dest = base / 'out'
            dest.mkdir()
            source = base / 'in'
            paths, secondary = layout()
            rel = Path('Test') / paths['audio.main']
            album = source / rel / '[250101] 作品'
            (album / 'BK').mkdir(parents=True)
            (album / 'BK/01.jpg').write_bytes(b'picture')
            track = album / '01.wav'
            track.write_bytes(b'sample')
            marker = album.parent / '# [240101] 特典.webp'
            marker.write_bytes(b'marker')
            media = dest / 'Test/メディア'
            archive = media / '[250101] 作品 (WAV+BK).rar'
            script = Path(__file__).resolve().parents[1] / 'scripts/backup.py'

            def run(*args, success=True):
                scope = ['--developer', 'Test'] if '--item' in args else ['--all']
                result = subprocess.run([sys.executable, '-B', '-X', 'utf8', script,
                                         '--target', dest, '--source', source, *args, *scope],
                                        capture_output=True)
                self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
                return result.stdout

            group = album.parent / 'Group'
            group.mkdir()
            (group / 'child.wav').write_bytes(b'sample')
            run('run', success=False)
            self.assertFalse(list(dest.iterdir()))
            (group / 'child.wav').unlink()
            group.rmdir()
            sub = source / 'Test' / sorted(secondary)[0]
            sub.mkdir(parents=True)
            (sub / 'Clip.wav').write_bytes(b'clip')
            self.assertIn(b'Clip (WAV).rar', run('plan'))
            (sub / 'Clip.wav').unlink()
            run('plan')
            self.assertFalse(list(dest.iterdir()))
            run('run')
            self.assertTrue(archive.is_file())
            self.assertEqual((media / '[購入済][240101] 特典.webp').read_bytes(), b'marker')
            self.assertIn(b"'skip': 2", run('run'))
            track.write_bytes(b'new content')
            run('run')
            run('verify', '--full')
            output = base / 'restored'
            run('restore', '--output', output)
            self.assertEqual((output / track.relative_to(source)).read_bytes(), b'new content')
            self.assertEqual((output / marker.relative_to(source)).read_bytes(), b'marker')
            run('restore', '--output', output, success=False)
            cue = album / 'track.cue'
            cue.write_bytes(b'cue')
            run('run')
            self.assertFalse(archive.exists())
            history = list((dest / '.backup/history').rglob('*.rar'))
            self.assertEqual([f.name for f in history], [archive.name])
            run('verify', '--full')
            other = base / 'latest'
            run('restore', '--output', other)
            self.assertEqual((other / cue.relative_to(source)).read_bytes(), b'cue')
            archive = media / '[250101] 作品 (WAV+CUE+BK).rar'
            single = base / 'single'
            run('restore', '--item', 'Test/missing', '--output', single, success=False)
            self.assertFalse(single.exists())
            run('restore', '--item', album.relative_to(source).as_posix(), '--output', single)
            self.assertTrue((single / cue.relative_to(source)).exists())
            self.assertFalse((single / rel / marker.name).exists())
            archive.write_bytes(b'invalid')
            failed = base / 'invalid'
            run('restore', '--item', album.relative_to(source).as_posix(), '--output', failed, success=False)
            self.assertFalse(failed.exists())
            run('verify', success=False)
            run('run', success=False)
            self.assertEqual(archive.read_bytes(), b'invalid')

    def test_developer_name_conversion_and_collisions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            album = root / "A／B" / layout()[0]["audio.main"]
            album.mkdir(parents=True)
            (album / "「作品」.txt").touch()
            cmd = [sys.executable, "-B", "-X", "utf8", Path(__file__).resolve().parents[1] / "scripts/backup.py",
                   "estimate", "--source", root, "--developer", "A/B"]
            result = subprocess.run(cmd, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn(b"1 markers", result.stdout)
            result = subprocess.run(cmd + ["A／B"], capture_output=True)
            self.assertIn(b"collide", result.stderr)

    def test_empty_marker_scan_still_reports_existing_backups(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            target = base / "Backup"
            target.mkdir()
            source = base / "Collection"
            rel = Path("Sample") / layout()[0]["audio.main"] / "[240101]「A」.txt"
            item = source / rel
            item.parent.mkdir(parents=True)
            item.touch()
            script = Path(__file__).resolve().parents[1] / "scripts/backup.py"

            def execute(command):
                return subprocess.run([sys.executable, "-B", "-X", "utf8", script, command, "--target", target,
                                       "--source", source, "--all", "--placeholders-only"], capture_output=True)

            plan = execute("plan")
            self.assertEqual(plan.returncode, 0, plan.stderr)
            self.assertFalse(list(target.iterdir()))
            self.assertEqual(execute("run").returncode, 0)
            item.unlink()
            for command in ("plan", "run"):
                result = execute(command)
                self.assertIn(b"REVIEW retained", result.stdout)
                self.assertEqual(result.returncode, 1)
                self.assertTrue((target / 'Sample/メディア/[未所持][240101]「A」.txt').is_file())
