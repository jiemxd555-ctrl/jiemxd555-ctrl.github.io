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
MANIFEST_SHA256 = 'a7460e7fec6a26aa9bd045c61bcb78fc8bd1cf2c94dd6cd0f3bfbbbef8d15cdb'
PARTS = {'site-update.zip': '52c06f95cc60e1625f4b2848e275fd9d3c8b6883b8f248dddab8b5466f0e26fc', 'site-update-02.zip': '1c23e8d1f758ef8a86d96dbc635c0dc281a32eb489acb4cbd0e834a84428e27b', 'site-update-03.zip': '828b521cabe22a4137f9d9c954a0bcbd232152b1d42409e09a4426f27bf86e67', 'site-update-04.zip': '31de03cd862e8f3443d9a562225b6f683acbbbe0409acd0f8b6cbd881e98ef77'}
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
