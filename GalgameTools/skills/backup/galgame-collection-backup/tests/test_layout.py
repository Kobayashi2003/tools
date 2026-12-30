import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

from inventory import inventory, layout
from manifest import publish


class FlatLayout(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.root = self.base / 'source'
        self.dev = self.root / 'Sample'
        self.paths, self.web = layout()
        self.index = self.base / 'index.json'

    def put(self, rel, content=b''):
        path = self.dev / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return path

    def scan(self, *indexes):
        rows, errors, _, _ = inventory([self.root], set(), indexes=indexes, local=self.base)
        self.assertEqual(errors, [])
        return {src.relative_to(self.dev).as_posix(): dest.relative_to('Sample').as_posix()
                for src, _, dest, _, _ in rows}

    def test_two_categories_web_and_raw_marker_names(self):
        web = sorted(self.web)[0]
        examples = [
            (web / '[150101]「Game」Clip.mp3', b'a', 'メディア/[WEB]「Game」Clip (MP3).rar'),
            (web / '「Game」Vol.02', b'', 'メディア/[未所持][WEB]「Game」Vol.02'),
            (web / '# 「Game」Clip.jpg', b'b', 'メディア/[購入済][WEB]「Game」Clip.jpg'),
            (self.paths['printMaterials'] / 'Book.pdf', b'p', '書籍/Book (PDF).rar'),
            (self.paths['audio.main'] / '## 「Game」#01.txt', b'', 'メディア/[要確認]「Game」#01.txt'),
            (self.paths['otherMedia'] / '[25XXXX] Disk.iso', b'c', 'メディア/[25XXXX] Disk (ISO).rar'),
        ]
        for rel, payload, _ in examples:
            self.put(rel, payload)
        self.assertEqual(self.scan(), {rel.as_posix(): name for rel, _, name in examples})

    def test_relations_match_developer_and_full_title_only(self):
        entries = []
        expected = {}
        for number, (state, status) in enumerate([('included', '収録済'), ('alternate', '別版有'),
                                                    ('reissued', '復刻有'), ('missing', '要確認')]):
            title = f'[240101]「Game」#0{number}'
            rel = self.paths['audio.main'] / ('## ' + title + '.jpg')
            self.put(rel, b'img')
            entries.append(dict(title=title, localState=state, localPath='different/owner'))
            expected[rel.as_posix()] = f'メディア/[{status}]{title}.jpg'
        entries.append(dict(company='Other', title=entries[0]['title'], localState='reissued'))
        data = dict(company='Sample', entries=entries[:1], resolvedEntries=entries[1:])
        self.index.write_text(json.dumps(data), 'utf8')
        self.assertEqual(self.scan(self.index), expected)
        data['entries'].append(dict(title=entries[0]['title'], localState='alternate'))
        self.index.write_text(json.dumps(data), 'utf8')
        self.assertIn('[要確認]', self.scan(self.index)[next(iter(expected))])

    def test_collision_holds_the_affected_developer(self):
        for branch in sorted(self.web)[:2]:
            self.put(branch / '「Game」Clip.mp3', b'clip')
        rows, errors, _, _ = inventory([self.root], set(), local=self.base)
        self.assertFalse(rows)
        self.assertIn('Destination collision', errors[0])

    def test_identical_titles_in_different_indexes_cannot_override_one_another(self):
        rel = self.paths['audio.main'] / "## 「Sample」Vol.02"
        self.put(rel)
        other = self.base / 'other.json'
        for path, state in [(self.index, 'included'), (other, 'reissued')]:
            data = dict(company='Sample', entries=[dict(title='「Sample」Vol.02', localState=state)])
            path.write_text(json.dumps(data), 'utf8')
        self.assertEqual(self.scan(self.index)[rel.as_posix()], "メディア/[収録済]「Sample」Vol.02")
        self.assertEqual(self.scan(self.index, other)[rel.as_posix()], "メディア/[要確認]「Sample」Vol.02")

    def test_history_move_rolls_back_if_manifest_write_fails(self):
        manifest = self.base / '.backup/manifest/Sample.json'
        manifest.parent.mkdir(parents=True)
        before = 'Sample/メディア/[要確認]「Game」.jpg'
        after = 'Sample/メディア/[復刻有]「Game」.jpg'
        source = 'Sample/2. 音声/## 「Game」.jpg'
        data = {before: dict(source=source)}
        manifest.write_text(json.dumps(data), 'utf8')
        old = self.base / before
        old.parent.mkdir(parents=True)
        old.write_bytes(b'old')
        stage = self.base / 'stage'
        stage.write_bytes(b'new')
        with patch.object(Path, 'replace', side_effect=OSError('busy')), self.assertRaises(OSError):
            publish(manifest, data, after, dict(source=source), stage, self.base / after, retire=before)
        self.assertEqual(data, json.loads(manifest.read_text('utf8')))
        self.assertEqual(old.read_bytes(), b'old')
        self.assertFalse((self.base / after).exists())
        self.assertEqual(stage.read_bytes(), b'new')
