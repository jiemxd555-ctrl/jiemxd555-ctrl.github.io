#!/usr/bin/env python3
"""Download and verify the frozen public site; output has no runtime host dependency."""
import argparse
from contextlib import contextmanager
from io import BytesIO
from zipfile import ZipFile
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import tempfile
from urllib.error import HTTPError
from urllib.parse import urljoin, urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

ROOT = Path(__file__).resolve().parent
PRODUCTION_BASE = 'https://jie-visual-archive.vercel.app/'
MANIFEST_SHA256 = '5402dc2e822b92d12fd3a1ab14c5930e6bfd831bc60f09fdc2d97c38a8fdb6e9'

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def origin(url):
    parsed = urlparse(url)
    return parsed.scheme, parsed.hostname, parsed.port

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-url', default=PRODUCTION_BASE, help='Production default; only loopback HTTP alternatives are allowed for local verification')
    args = parser.parse_args()
    base = args.base_url.rstrip('/') + '/'
    parsed = urlparse(base)
    require(not parsed.username and not parsed.password and not parsed.query and not parsed.fragment, 'Unexpected base URL credentials or query')
    require(base == PRODUCTION_BASE or (parsed.scheme == 'http' and parsed.hostname in ('localhost', '127.0.0.1', '::1')), 'Alternate bases must be local loopback HTTP')
    expected_origin = origin(base)
    manifest_bytes = (ROOT / 'public-files.sha256.json').read_bytes()
    require(hashlib.sha256(manifest_bytes).hexdigest() == MANIFEST_SHA256, 'Public manifest SHA-256 mismatch')
    manifest = json.loads(manifest_bytes)
    entries = manifest['files']
    require(len(entries) == len({entry['path'] for entry in entries}) == 321, 'Unexpected or duplicate public file list')
    require(sum(entry['bytes'] for entry in entries) == manifest['totalBytes'] == 136103708, 'Unexpected public byte count')
    for entry in entries:
        relative = PurePosixPath(entry['path'])
        require(not relative.is_absolute() and relative.as_posix() == entry['path'], 'Noncanonical public path rejected')
        require(all(part not in ('.', '..') and not part.startswith('.') for part in relative.parts), 'Unsafe public path rejected')
        require('originals' not in relative.parts and 'admin' not in relative.parts, 'Nonpublic path rejected')
    output = ROOT / '_site'
    require(not output.exists() and not output.is_symlink(), 'Output _site already exists; refusing to overwrite')

    class SameOriginRedirects(HTTPRedirectHandler):
        def redirect_request(self, request, response, code, message, headers, destination):
            if origin(destination) != expected_origin:
                raise HTTPError(request.full_url, code, 'Cross-origin redirect rejected', headers, response)
            return super().redirect_request(request, response, code, message, headers, destination)

        def http_error_308(self, request, response, code, message, headers):
            # Python 3.9 compatibility: all requests are GET, preserving 307/308 semantics.
            return self.http_error_302(request, response, 307, message, headers)

    archive_path = ROOT / 'site-update.zip'
    require(hashlib.sha256(archive_path.read_bytes()).hexdigest() == '804ce7dc5fe2e55005a1595a3517ca7e1583296e0aec4ffbca284e73f305e736', 'Site update ZIP SHA-256 mismatch')
    entry_sizes = {entry['path']: entry['bytes'] for entry in entries}
    replacements = {}
    with ZipFile(archive_path) as archive:
        for info in archive.infolist():
            require(info.filename not in replacements and entry_sizes.get(info.filename) == info.file_size, 'Unexpected site update member')
            replacements[info.filename] = archive.read(info)

    @contextmanager
    def open_public_file(entry):
        name = entry['path']
        if name in replacements:
            with BytesIO(replacements[name]) as body:
                yield body
            return
        relative = '' if name == 'index.html' else name
        request = Request(urljoin(base, relative), headers={'Accept-Encoding': 'identity'})
        with build_opener(SameOriginRedirects()).open(request, timeout=30) as response:
            require(response.status == 200, 'Non-200 response for ' + name)
            require(origin(response.url) == expected_origin, 'Unexpected response origin')
            require(response.headers.get('content-encoding') in (None, 'identity'), 'Unexpected encoded response')
            yield response

    staging = Path(tempfile.mkdtemp(prefix='.download-stage-', dir=ROOT))
    try:
        def download(entry):
            destination = staging / entry['path']
            destination.parent.mkdir(parents=True, exist_ok=True)
            checksum = hashlib.sha256()
            size = 0
            with open_public_file(entry) as response:
                with destination.open('xb') as target:
                    for chunk in iter(lambda: response.read(65536), b''):
                        size += len(chunk)
                        require(size <= entry['bytes'], 'Oversized response for ' + entry['path'])
                        checksum.update(chunk)
                        target.write(chunk)
            require(size == entry['bytes'], 'Byte count mismatch for ' + entry['path'])
            require(checksum.hexdigest() == entry['sha256'], 'SHA-256 mismatch for ' + entry['path'])
            destination.chmod(0o644)
            return size

        completed = 0
        byte_count = 0
        with ThreadPoolExecutor(max_workers=4) as executor:
            jobs = [executor.submit(download, entry) for entry in entries]
            try:
                for job in as_completed(jobs):
                    byte_count += job.result()
                    completed += 1
                    if completed % 40 == 0:
                        print(json.dumps({'verified_files': completed, 'bytes': byte_count}), flush=True)
            except BaseException:
                for job in jobs:
                    job.cancel()
                raise
        require(completed == 321 and byte_count == 136103708, 'Incomplete public download')
        actual = sorted(p.relative_to(staging).as_posix() for p in staging.rglob('*') if p.is_file())
        require(actual == sorted(entry['path'] for entry in entries), 'Unexpected output file')
        for parent, directories, _ in os.walk(staging):
            Path(parent).chmod(0o755)
            for directory in directories:
                (Path(parent) / directory).chmod(0o755)
        staging.rename(output)
        staging = None
        print(json.dumps({'verified_files': completed, 'bytes': byte_count, 'output': '_site', 'runtime_external_host_dependency': False}), flush=True)
    finally:
        if staging is not None:
            shutil.rmtree(staging)

if __name__ == '__main__':
    main()
