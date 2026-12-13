"""Verified, local-only installation of the official portable reel editing kit.

The release builder embeds the public file table. Use the SHA-256 printed by
the library to verify this entire file before running it with python3 -I.
No archive paths are extracted, no subprocesses, credentials or uploads.
"""
import argparse
import base64
import contextlib
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import ssl
import stat
import sys
import tempfile
import time
import unicodedata
import urllib.request
import zlib

# The build substitutes this marker, including the quotes, in the published copy.
PAYLOAD = '__PORTABLE_RELEASE_DATA__'
ORIGIN = 'https://seitai-reel-library.ryo60129109.chatgpt.site/'
BASE = ORIGIN + 'assets/reel-kit/'
SKILL = '.agents/skills/reference-video-edit-library/'
VERSION_FILE = '配布版.json'
INDEX = '配布ファイル一覧.json'
SIDE = '.reel-official'
MAX_FILE = 80 * 1024 * 1024


def sha(data):
    return hashlib.sha256(data).hexdigest()


def vtuple(version):
    if not isinstance(version, str) or not re.fullmatch(r'[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}', version):
        raise ValueError('配布版の番号を確認できません。')
    return tuple(map(int, version.split('.')))


def check_path(root, name):
    parts = name.split('/')
    if ('\\' in name or ':' in name or any(p in ('', '.', '..') or p.endswith((' ', '.')) for p in parts)
            or any(ord(ch) < 32 for ch in name)):
        raise ValueError('Invalid path')
    path = root
    for part in parts:
        path = path / part
        try:
            info = path.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
            raise ValueError('リンクを経由するため変更できません。' + name)
    return path


def fingerprint(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode):
        raise ValueError('通常ファイルではありません。' + path.name)
    if info.st_size > MAX_FILE:
        return 'oversize'
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def validate_catalog(data):
    vtuple(data['version'])
    seen = set()
    for name, entry in data['files'].items():
        key = unicodedata.normalize('NFC', name).casefold()
        if key in seen or not (name in {INDEX, VERSION_FILE, 'AGENTS.md', 'はじめに.md'}
                               or name.startswith(('requests/', SKILL))):
            raise ValueError('Invalid release target')
        if not 0 <= entry['size'] <= MAX_FILE:
            raise ValueError('File too large')
        seen.add(key)
    for part in data['parts']:
        if not re.fullmatch('reel-editing-kit-' + re.escape(data['version']) + r'\.part\d+', part['path']):
            raise ValueError('Invalid package name')
        if not 0 < part['size'] <= 25 * 1024 * 1024:
            raise ValueError('Invalid package size')
    for name in (INDEX, VERSION_FILE, SKILL + 'SKILL.md'):
        if name not in data['files']:
            raise ValueError('Incomplete release')


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise ValueError('Unexpected redirect')


def download(name):
    url = BASE + name
    ctx = ssl.create_default_context()
    # Standalone macOS Python may have no configured CA file. Keep TLS verification on.
    if sys.platform == 'darwin' and Path('/etc/ssl/cert.pem').is_file():
        ctx.load_verify_locations(cafile='/etc/ssl/cert.pem')
    client = urllib.request.build_opener(NoRedirect, urllib.request.HTTPSHandler(context=ctx))
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={'Accept-Encoding': 'identity', 'Cache-Control': 'no-cache'})
            with client.open(req, timeout=60) as response:
                if response.status != 200 or response.geturl() != url:
                    raise ValueError('Unexpected response')
                return response.read(25 * 1024 * 1024 + 1)
        except OSError:
            if attempt == 2:
                raise
            time.sleep(attempt + 1)


class Parts:
    """Read only the compressed file spans needed, checking each whole part."""
    def __init__(self, catalog, fetch):
        self.parts = catalog['parts']
        self.fetch = fetch
        self.cache = {}
        self.total = 0

    def unpack(self, entry):
        start = entry['offset']
        end = start + entry['length']
        buf = bytearray()
        offset = 0
        for info in self.parts:
            next_offset = offset + info['size']
            if start < next_offset and offset < end:
                name = info['path']
                if name not in self.cache:
                    raw = self.fetch(name)
                    if len(raw) != info['size'] or sha(raw) != info['sha256']:
                        raise ValueError('配布データの照合に失敗しました。' + name)
                    self.cache[name] = raw
                    self.total += len(raw)
                buf.extend(self.cache[name][max(0, start-offset):min(end,next_offset)-offset])
            offset = next_offset
        stream = zlib.decompressobj(-15)
        data = stream.decompress(buf, entry['size'] + 1)
        if (len(buf) != entry['length'] or not stream.eof or stream.unused_data or
                len(data) != entry['size'] or sha(data) != entry['sha']):
            raise ValueError('ファイルの照合に失敗しました。')
        return data


def snapshot(root, entries):
    return {name: fingerprint(check_path(root, name)) for name in entries}


def installed(root, catalog):
    marker = check_path(root, VERSION_FILE)
    index = check_path(root, INDEX)
    if not marker.is_file() or marker.stat().st_size > 32768 or not index.is_file():
        raise ValueError('解凍した「動画編集セット」を開いてください。')
    meta = json.loads(marker.read_text(encoding='utf-8-sig'))
    ver = meta.get('libraryVersion')
    if (meta.get('formatVersion') != 1 or meta.get('skillEntry') != SKILL + 'SKILL.md'
            or meta.get('libraryUrl') != ORIGIN or vtuple(ver) > vtuple(catalog['version'])):
        raise ValueError('対象外のフォルダか、依頼文より新しい版です。古い版には戻しません。')
    approved = catalog['history'].get(ver)
    if ver == catalog['version']:
        approved = catalog['files'][INDEX]['sha']
    actual = fingerprint(index)
    # Recover if interrupted between the final two atomic renames.
    if (approved and actual == catalog['files'][INDEX]['sha'] and ver != catalog['version']
            and catalog.get('markerHashes', {}).get(ver) == fingerprint(marker)):
        current = {name: item['sha'] for name, item in catalog['files'].items()}
        current[VERSION_FILE] = fingerprint(marker)
        return ver, current
    if not approved or actual != approved:
        raise ValueError('配布ファイル一覧を照合できないため、既存ファイルは変更していません。')
    obj = json.loads(index.read_text(encoding='utf-8'))
    if obj['libraryVersion'] != ver:
        raise ValueError('版と一覧が一致しません。')
    return ver, {**{i['path']: i['sha256'] for i in obj['files']}, INDEX: approved}


def commit(root, stage, names, before, expected):
    """On any write / post-check failure restore the previous regular files."""
    applied = []
    try:
        for name in names:
            dest = check_path(root, name)
            if fingerprint(dest) != before[name]:
                raise ValueError('更新中に変更されました。' + name)
            dest.parent.mkdir(parents=True, exist_ok=True)
            prior = stage / 'prior' / name
            if before[name] is not None:
                prior.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(dest, prior)
                if fingerprint(prior) != before[name]:
                    raise ValueError('更新中に変更されました。' + name)
            os.replace(stage / 'new' / name, dest)
            applied.append(name)
        if snapshot(root, expected) != expected:
            raise ValueError('更新後の照合に失敗しました。')
    except BaseException as error:
        for name in reversed(applied):
            dest = check_path(root, name)
            if fingerprint(dest) != expected[name]:
                raise RuntimeError('同時変更を検出しました。復旧用ファイルを保管しました。' + str(stage)) from error
            if before[name] is None:
                dest.unlink()
            else:
                os.replace(stage / 'prior' / name, dest)
        raise


@contextlib.contextmanager
def exclusive(root):
    # Use an OS-backed lock, released even if the process is interrupted.
    lock = check_path(root, '.reel-update.lock')
    with lock.open('a+b') as stream:
        if os.name == 'nt':
            import msvcrt
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def update(root, fetch=download):
    data = json.loads(zlib.decompress(base64.b64decode(PAYLOAD)))
    validate_catalog(data)
    root = Path(root).expanduser().resolve(strict=True)
    ver, original = installed(root, data)
    version = data['version']
    files = data['files']
    expected = {name: entry['sha'] for name, entry in files.items()}
    result = dict(status='current', previous=ver, version=version, bytes=0, changed=0,
                  activeRoot=str(root), conflicts=[])
    with exclusive(root):
        if installed(root, data)[0] != ver:
            raise ValueError('別の更新が先に完了しました。再確認してください。')
        before = snapshot(root, files)
        diff = [n for n in files if before[n] != expected[n]]
        if not diff:
            return result
        conflicts = [n for n in diff if before[n] is not None and before[n] != original.get(n)]
        side = None
        if conflicts:
            side = check_path(root, SIDE + '/' + version)
            result.update(activeRoot=str(side), conflicts=conflicts)
            if side.exists():
                if snapshot(side, files) == expected:
                    return result
                raise ValueError('保護用の別フォルダにも変更があります。元の設定を維持します。')
        parts = Parts(data, fetch)
        stage = Path(tempfile.mkdtemp(prefix='.reel-stage-', dir=str(root)))
        new = stage / 'new'
        keep = False
        try:
            # Check every input and prepare every replacement before the first write.
            for name, entry in files.items():
                if name not in diff and side is None:
                    continue
                out = new / name
                out.parent.mkdir(parents=True, exist_ok=True)
                if name in diff:
                    out.write_bytes(parts.unpack(entry))
                else:
                    shutil.copyfile(check_path(root, name), out)
                if fingerprint(out) != entry['sha']:
                    raise ValueError('展開結果の照合に失敗しました。')
            if side is not None:
                side.parent.mkdir(exist_ok=True)
                if check_path(root, SIDE + '/' + version).exists():
                    raise ValueError('保護用の別フォルダが既に存在します。')
                new.rename(side)
                result['status'] = 'isolated'
            else:
                names = sorted(diff, key=lambda n: (n == VERSION_FILE, n == INDEX))
                try:
                    commit(root, stage, names, before, expected)
                except BaseException:
                    keep = (stage / 'prior').exists() and any(p.is_file() for p in (stage / 'prior').rglob('*'))
                    raise
                result['status'] = 'updated'
            result.update(bytes=parts.total, changed=len(diff))
            return result
        finally:
            if not keep:
                shutil.rmtree(stage)


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument('--root', type=Path, required=True)
    args = cli.parse_args()
    try:
        out = update(args.root)
    except (ValueError, OSError, RuntimeError, zlib.error) as error:
        print(json.dumps({'status':'error', 'reason':str(error)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
