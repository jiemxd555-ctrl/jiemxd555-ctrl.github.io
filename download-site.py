#!/usr/bin/env python3
"""Restore a verified Tier A GitHub Pages release from this checkout."""
import hashlib
import json
from io import BytesIO
from pathlib import Path
import re
import tempfile
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
MANIFEST_SHA256 = '9611e316079e05c28565af2bd25ebe7109d64d8f15fa528f82a97e6122f9f5ad'
PARTS = {'site-update.zip': 'c135b4ffb25774ed8008259e18be954014ce2490e11ac219fb588f77e3b38677', 'site-update-02.zip': 'cd7a646574e29424cf12d1c6f7363c97de4251f013854706b89783066b2025cf', 'site-update-03.zip': '841e2ecd23c217e9468719370ac5d2b7b5611e3261731772a90e744bad0ba9ed', 'site-update-04.zip': '3d8ccecf48207774a15a1680fc7d1672be6ed49bd4139e0fe7c20d84cd40aa4f'}
ENTRIES = {'index.html', 'robots.txt', 'app.js', 'content.js', 'photo-loading.js',
           'album-overlay.js', 'style.css', 'assets/favicon.svg'}


def checked_file(path, expected):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f'Missing or invalid package file: {path.name}')
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f'Checksum mismatch: {path.name}')
    return data


def main():
    manifest = json.loads(checked_file(ROOT / 'public-files.sha256.json', MANIFEST_SHA256))
    if manifest.get('tier') != 'A' or manifest.get('schemaVersion') != 2 or not PARTS:
        raise ValueError('Expected a Tier A release')
    entries = {row['path']: row for row in manifest['files']}
    if len(entries) != len(manifest['files']) or not ENTRIES.issubset(entries):
        raise ValueError('Invalid manifest entries')
    if any(name not in ENTRIES and not re.fullmatch(r'assets/display/[a-f0-9]{24}\.(webp|jpg)', name) for name in entries):
        raise ValueError('Unexpected public path')
    output = ROOT / '_site'
    if output.exists() or output.is_symlink():
        raise FileExistsError('Use a clean checkout with no existing _site')
    seen = set()
    with tempfile.TemporaryDirectory(dir=ROOT, prefix='.restore-') as temp:
        staged = Path(temp) / '_site'
        staged.mkdir(mode=0o755)
        for part, checksum in PARTS.items():
            with ZipFile(BytesIO(checked_file(ROOT / part, checksum))) as archive:
                for member in archive.infolist():
                    name = member.filename
                    if name in seen or name not in entries or member.file_size != entries[name]['bytes']:
                        raise ValueError(f'Unexpected archive member: {name}')
                    data = archive.read(member)
                    if hashlib.sha256(data).hexdigest() != entries[name]['sha256']:
                        raise ValueError(f'File checksum mismatch: {name}')
                    target = staged / name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with target.open('xb') as out:
                        out.write(data)
                    seen.add(name)
        if seen != set(entries):
            raise ValueError('Incomplete release')
        staged.rename(output)
    print(json.dumps({'output': '_site', 'verifiedFiles': len(seen), 'verifiedBytes': manifest['totalBytes']}))


if __name__ == '__main__':
    main()
