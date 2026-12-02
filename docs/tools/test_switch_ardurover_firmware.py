import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from switch_ardurover_firmware import main, show_status, switch_profile


def make_apj(path, board_id=56, git_identity='4ad40782', image_size=123456, corrupt_sha=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        'magic': 'APJFWv1',
        'board_id': board_id,
        'git_identity': git_identity,
        'image_size': image_size,
        'image_maxsize': 1966080,
        'image': 'AAAA',
    }
    raw = json.dumps(payload).encode('utf-8')
    path.write_bytes(raw)
    digest = hashlib.sha256(raw).hexdigest()
    if corrupt_sha:
        digest = ('0' if digest[0] != '0' else '1') + digest[1:]
    (path.parent / 'ardurover.apj.sha256').write_text(f'{digest}  ardurover.apj\n', encoding='utf-8')
    (path.parent / 'ardurover.apj.build.json').write_text(
        json.dumps({'profile': path.parent.name, 'artifact_sha256': digest, 'git_identity': git_identity}),
        encoding='utf-8',
    )
    return digest


class FirmwareSwitchTests(unittest.TestCase):
    def test_roundtrip_baseline_and_loiter(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base_sha = make_apj(root / '.usv_run' / 'firmware' / 'baseline' / 'ardurover.apj',
                                git_identity='4ad40782', image_size=1457428)
            loit_sha = make_apj(root / '.usv_run' / 'firmware' / 'loiter' / 'ardurover.apj',
                                git_identity='deadbeef', image_size=1460000)

            self.assertEqual(main(['--root', str(root), 'baseline']), 0)
            self.assertEqual(hashlib.sha256((root / 'ardurover.apj').read_bytes()).hexdigest(), base_sha)
            self.assertEqual(json.loads((root / 'ardurover.apj').read_text())['git_identity'], '4ad40782')

            self.assertEqual(main(['--root', str(root), 'loiter']), 0)
            self.assertEqual(hashlib.sha256((root / 'ardurover.apj').read_bytes()).hexdigest(), loit_sha)
            self.assertEqual(json.loads((root / 'ardurover.apj').read_text())['git_identity'], 'deadbeef')
            self.assertEqual(show_status(root), 0)

    def test_rejects_corrupted_sha_without_overwriting_active(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base_sha = make_apj(root / '.usv_run' / 'firmware' / 'baseline' / 'ardurover.apj',
                                git_identity='4ad40782')
            make_apj(root / '.usv_run' / 'firmware' / 'loiter' / 'ardurover.apj',
                     git_identity='deadbeef', corrupt_sha=True)
            switch_profile(root, 'baseline')
            with self.assertRaises(ValueError):
                switch_profile(root, 'loiter')
            self.assertEqual(hashlib.sha256((root / 'ardurover.apj').read_bytes()).hexdigest(), base_sha)

    def test_rejects_wrong_board_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_apj(root / '.usv_run' / 'firmware' / 'baseline' / 'ardurover.apj', board_id=9)
            with self.assertRaises(ValueError):
                switch_profile(root, 'baseline')
            self.assertFalse((root / 'ardurover.apj').exists())


if __name__ == '__main__':
    unittest.main()
