"""Exercise a built updater offline. Run via python3 scripts/test_portable_updater.py PACKAGE."""
import hashlib
import json
from pathlib import Path
import runpy
import shutil
import sys
import tempfile
import unittest

PACKAGE = Path(sys.argv.pop(1)).resolve()
WEB = PACKAGE / 'web'
META = json.loads((WEB / 'manifest.json').read_text(encoding='utf-8'))
SCRIPT = WEB / META['updater']['path']
assert hashlib.sha256(SCRIPT.read_bytes()).hexdigest() == META['updater']['sha256']
RUNTIME = runpy.run_path(str(SCRIPT), run_name='test_module')
UPDATE = RUNTIME['update']
SKILL = RUNTIME['SKILL']
INDEX = RUNTIME['INDEX']
VERSION_FILE = RUNTIME['VERSION_FILE']


def get(name):
    return (WEB / name).read_bytes()


class UpgradeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / '既存案件 2026'
        shutil.copytree(PACKAGE / '動画編集セット', self.root)
        (self.root / '素材/元動画.mov').write_bytes(b'raw')
        (self.root / '完成動画/納品.mp4').write_bytes(b'previous')

    def tearDown(self):
        self.assertEqual((self.root / '素材/元動画.mov').read_bytes(), b'raw')
        self.assertEqual((self.root / '完成動画/納品.mp4').read_bytes(), b'previous')

    def test_custom_skill_kept_and_official_copy_reused(self):
        path = self.root / SKILL / 'SKILL.md'
        path.write_text('独自編集', encoding='utf-8')
        before = (self.root / 'AGENTS.md').read_bytes()
        report = UPDATE(self.root, get)
        self.assertEqual(report['status'], 'isolated')
        self.assertEqual(report['conflicts'], [SKILL + 'SKILL.md'])
        self.assertEqual(path.read_text(encoding='utf-8'), '独自編集')
        self.assertEqual((self.root / 'AGENTS.md').read_bytes(), before)
        active = Path(report['activeRoot'])
        self.assertEqual((active / SKILL / 'SKILL.md').read_bytes(),
                         (PACKAGE / '動画編集セット' / SKILL / 'SKILL.md').read_bytes())
        self.assertFalse((active / '素材/元動画.mov').exists())
        second = UPDATE(self.root, lambda name: self.fail('repeat download'))
        self.assertEqual(second['activeRoot'], report['activeRoot'])
        self.assertEqual(second['bytes'], 0)

    def test_bad_download_leaves_existing_tree_untouched(self):
        path = self.root / SKILL / 'SKILL.md'
        path.unlink()
        before = (self.root / INDEX).read_bytes()
        with self.assertRaises(ValueError):
            UPDATE(self.root, lambda name: get(name)[:-1]+bytes([get(name)[-1]^1]))
        self.assertFalse(path.exists())
        self.assertEqual((self.root / INDEX).read_bytes(),before)
        with self.assertRaises(OSError):
            UPDATE(self.root, lambda name: (_ for _ in ()).throw(OSError('offline')))
        self.assertFalse(path.exists())
        self.assertEqual(UPDATE(self.root, get)['changed'],1)
        self.assertTrue(path.exists())

    def test_modified_index_is_rejected(self):
        (self.root / INDEX).write_text('{}', encoding='utf-8')
        with self.assertRaises(ValueError):
            UPDATE(self.root, lambda n: self.fail('unexpected download'))

    def test_newer_version_is_never_downgraded(self):
        marker = self.root / VERSION_FILE
        data = json.loads(marker.read_text(encoding='utf-8'))
        data['libraryVersion'] = '99.0.0'
        marker.write_text(json.dumps(data),encoding='utf-8')
        with self.assertRaises(ValueError):
            UPDATE(self.root, lambda n: self.fail('unexpected download'))

    def test_staged_write_rollback(self):
        folder = self.root
        files = ['AGENTS.md','はじめに.md']
        old = RUNTIME['snapshot'](folder,files)
        stage = folder/'staging'
        (stage/'new').mkdir(parents=True)
        (stage/'new'/files[0]).write_bytes(b'new')
        expected = dict.fromkeys(files,hashlib.sha256(b'new').hexdigest())
        with self.assertRaises(FileNotFoundError):
            RUNTIME['commit'](folder, stage, files, old, expected)
        self.assertEqual(RUNTIME['snapshot'](folder,files),old)

    def test_symlink_is_rejected(self):
        dest = self.root/'AGENTS.md'
        dest.unlink()
        dest.symlink_to(self.root / '完成動画/納品.mp4')
        with self.assertRaises(ValueError):
            UPDATE(self.root, lambda n: self.fail('unexpected download'))

    def test_missing_and_unknown_folders(self):
        with self.assertRaises(ValueError):
            UPDATE(self.root / '素材', lambda n: self.fail('unexpected download'))
        self.assertEqual(list((self.root / '素材').iterdir()), [self.root/'素材/元動画.mov'])


if __name__ == '__main__':
    unittest.main()
