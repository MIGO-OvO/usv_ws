"""Switch active Pixhawk 6C ardurover.apj between archived baseline and loiter builds."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

EXPECTED_MAGIC = 'APJFWv1'
EXPECTED_BOARD_ID = 56
PROFILES = ('baseline', 'loiter')


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def parse_sha256_file(path):
    content = path.read_text(encoding='utf-8').strip()
    if not content:
        raise ValueError(f'Empty sha256 file: {path}')
    digest = content.split()[0].lower()
    if len(digest) != 64 or any(c not in '0123456789abcdef' for c in digest):
        raise ValueError(f'Invalid sha256 digest in {path}: {digest}')
    return digest


def load_and_verify_apj(apj_path, sha_path=None, build_json_path=None):
    if not apj_path.is_file():
        raise FileNotFoundError(f'Firmware file not found: {apj_path}')
    raw = apj_path.read_bytes()
    actual_sha = sha256_bytes(raw)
    try:
        meta = json.loads(raw.decode('utf-8'))
    except Exception as exc:
        raise ValueError(f'Invalid APJ JSON in {apj_path}: {exc}') from exc

    if meta.get('magic') != EXPECTED_MAGIC:
        raise ValueError(f"Unexpected magic '{meta.get('magic')}' in {apj_path}; expected '{EXPECTED_MAGIC}'")
    board_id = meta.get('board_id')
    if board_id is None or int(board_id) != EXPECTED_BOARD_ID:
        raise ValueError(f'Unexpected board_id={board_id} in {apj_path}; expected {EXPECTED_BOARD_ID} (Pixhawk6C)')
    image_size = int(meta.get('image_size') or 0)
    if image_size <= 0:
        raise ValueError(f'Invalid image_size={image_size} in {apj_path}')
    image_maxsize = meta.get('image_maxsize')
    if image_maxsize and image_size > int(image_maxsize):
        raise ValueError(f'image_size={image_size} exceeds image_maxsize={image_maxsize} in {apj_path}')

    if sha_path is not None and sha_path.is_file():
        expected_sha = parse_sha256_file(sha_path)
        if actual_sha != expected_sha:
            raise ValueError(f'SHA-256 mismatch for {apj_path}: actual={actual_sha}, recorded={expected_sha}')

    build_meta = {}
    if build_json_path is not None and build_json_path.is_file():
        build_meta = json.loads(build_json_path.read_text(encoding='utf-8'))
        recorded_sha = str(build_meta.get('artifact_sha256', '')).lower()
        if recorded_sha and actual_sha != recorded_sha:
            raise ValueError(f'build.json SHA-256 mismatch for {apj_path}: actual={actual_sha}, json={recorded_sha}')

    return {
        'raw': raw,
        'sha256': actual_sha,
        'board_id': int(board_id),
        'git_identity': str(meta.get('git_identity', '')),
        'image_size': image_size,
        'build_meta': build_meta,
    }


def atomic_write_bytes(target_path, data):
    target_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=target_path.name + '.tmp-', dir=str(target_path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, 'wb') as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(str(tmp_path), str(target_path))
    finally:
        if tmp_path.exists():
            tmp_path.unlink()


def archive_dir(root, profile):
    return root / '.usv_run' / 'firmware' / profile


def inspect_archives(root):
    archives = {}
    for profile in PROFILES:
        adir = archive_dir(root, profile)
        apj = adir / 'ardurover.apj'
        if apj.is_file():
            try:
                archives[profile] = load_and_verify_apj(
                    apj, adir / 'ardurover.apj.sha256', adir / 'ardurover.apj.build.json'
                )
            except Exception as exc:
                archives[profile] = {'error': str(exc)}
        else:
            archives[profile] = None
    return archives


def print_fallback_guide(archives):
    base_id = (archives.get('baseline') or {}).get('git_identity', '4ad40782')
    loit_id = (archives.get('loiter') or {}).get('git_identity', '<loiter-commit>')
    print('')
    print('Field quick-fallback methods:')
    print('  1) Waterborne no-flash hot fallback (QGC Parameters):')
    print('     Set LOIT_USV_MODE = 0 -> immediate fallback to legacy ArduRover LOITER (next 400Hz tick).')
    print('     Set LOIT_USV_MODE = 1 -> re-enable USV smooth skid-boat LOITER.')
    print('  2) Shore USB clean firmware flash (QGC Vehicle Setup -> Firmware -> Custom firmware file...):')
    print(f'     Flash ardurover.apj and verify git_identity in QGC: baseline={base_id}, loiter={loit_id}')


def show_status(root):
    archives = inspect_archives(root)
    active_apj = root / 'ardurover.apj'
    active_sha_path = root / 'ardurover.apj.sha256'
    active_build_path = root / 'ardurover.apj.build.json'

    if not active_apj.is_file():
        print(f'Active firmware: MISSING ({active_apj})')
    else:
        info = load_and_verify_apj(
            active_apj,
            active_sha_path if active_sha_path.is_file() else None,
            active_build_path if active_build_path.is_file() else None,
        )
        matched = [
            name for name, rec in archives.items()
            if isinstance(rec, dict) and 'sha256' in rec and rec['sha256'] == info['sha256']
        ]
        profile_label = ','.join(matched) if matched else 'custom/unarchived'
        print(f'Active firmware : {active_apj}')
        print(f'  profile       : {profile_label}')
        print(f'  board_id      : {info["board_id"]}')
        print(f'  git_identity  : {info["git_identity"]}')
        print(f'  image_size    : {info["image_size"]}')
        print(f'  sha256        : {info["sha256"]}')

    print('')
    print('Archived profiles:')
    for profile in PROFILES:
        rec = archives.get(profile)
        if rec is None:
            print(f'  - {profile:8s}: (missing)')
        elif 'error' in rec:
            print(f'  - {profile:8s}: INVALID ({rec["error"]})')
        else:
            print(f'  - {profile:8s}: git_identity={rec["git_identity"]} size={rec["image_size"]} sha256={rec["sha256"][:16]}...')

    print_fallback_guide(archives)
    return 0


def switch_profile(root, profile):
    adir = archive_dir(root, profile)
    src_apj = adir / 'ardurover.apj'
    src_sha = adir / 'ardurover.apj.sha256'
    src_json = adir / 'ardurover.apj.build.json'
    info = load_and_verify_apj(src_apj, src_sha, src_json)

    dst_apj = root / 'ardurover.apj'
    dst_sha = root / 'ardurover.apj.sha256'
    dst_json = root / 'ardurover.apj.build.json'

    atomic_write_bytes(dst_apj, info['raw'])
    atomic_write_bytes(dst_sha, f"{info['sha256']}  ardurover.apj\n".encode('utf-8'))

    build_meta = dict(info['build_meta'])
    build_meta.setdefault('profile', profile)
    build_meta['artifact'] = 'ardurover.apj'
    build_meta['artifact_sha256'] = info['sha256']
    build_meta['image_size'] = info['image_size']
    build_meta['git_identity'] = info['git_identity']
    atomic_write_bytes(dst_json, (json.dumps(build_meta, indent=2) + '\n').encode('utf-8'))

    verified = load_and_verify_apj(dst_apj, dst_sha, dst_json)
    if verified['sha256'] != info['sha256']:
        raise RuntimeError('Post-write verification hash mismatch')

    archives = inspect_archives(root)
    print(f'Switched active firmware to [{profile}]: {dst_apj}')
    print(f'  board_id      : {verified["board_id"]}')
    print(f'  git_identity  : {verified["git_identity"]}')
    print(f'  image_size    : {verified["image_size"]}')
    print(f'  sha256        : {verified["sha256"]}')
    print_fallback_guide(archives)
    return 0


def choose_interactive(root):
    show_status(root)
    print('')
    choice = input('Select target [1=baseline, 2=loiter, s=status, q=quit]: ').strip().lower()
    if choice in ('1', 'baseline'):
        return 'baseline'
    if choice in ('2', 'loiter'):
        return 'loiter'
    if choice in ('s', 'status', ''):
        return 'status'
    return None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', nargs='?', choices=('status', 'baseline', 'loiter'),
                        help='Target profile to activate, or status')
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[2],
                        help='Workspace root directory (defaults to usv_ws root)')
    args, _unknown = parser.parse_known_args(argv)
    root = args.root.resolve()

    action = args.action
    if action is None:
        if sys.stdin.isatty():
            action = choose_interactive(root)
            if action is None or action == 'status':
                return 0
        else:
            action = 'status'

    if action == 'status':
        return show_status(root)
    return switch_profile(root, action)


if __name__ == '__main__':
    raise SystemExit(main())
