"""Verify and split the host's plugins.zip without extracting arbitrary paths."""

import csv
import hashlib
import io
import re
from pathlib import Path
from zipfile import ZipFile


def digests(text):
    result = {}
    for line in text.splitlines():
        digest, _, name = line.partition('  ')
        if not name or name in result or not re.fullmatch('[a-f0-9]{64}', digest):
            raise ValueError('Malformed or duplicate checksum')
        result[name] = digest
    return result


def verify(folder):
    with (folder / 'plugins.zip').open('rb') as bundle:
        expected = digests((folder / 'SHA256SUMS.txt').read_text('ascii'))
        if hashlib.file_digest(bundle, 'sha256').hexdigest() != expected['plugins.zip']:
            raise ValueError('Wrong plugins.zip checksum')

    with ZipFile(folder / 'plugins.zip') as archive:
        hashes = digests(archive.read('SHA256SUMS.txt').decode('ascii'))
        names = archive.namelist()
        if len(names) != len(hashes) + 1 or set(names) != {*hashes, 'SHA256SUMS.txt'}:
            raise ValueError('Duplicate, missing or unexpected entries')
        catalog = io.StringIO(archive.read('plugins.csv').decode('utf-8-sig'))
        plugins = [row['插件包'] for row in csv.DictReader(catalog)]
        if not plugins or len(set(plugins)) != len(plugins) or not all(
            re.fullmatch(r'[a-z][a-z0-9_-]{0,59}\.zip', name) for name in plugins
        ):
            raise ValueError('Invalid plugin names in catalog')
        if set(hashes) != {*plugins, 'plugins.csv', 'remaining.csv'}:
            raise ValueError('The plugin inventory differs from the archive')

        output = folder / 'assets'
        output.mkdir()
        for name, digest in hashes.items():
            data = archive.read(name)
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError(f'Checksum mismatch for {name}')
            (output / name).write_bytes(data)
        (output / 'SHA256SUMS.txt').write_bytes(archive.read('SHA256SUMS.txt'))
        print(f'Verified {len(plugins)} plugin ZIPs and both CSV files')


if __name__ == '__main__':
    verify(Path.cwd())
