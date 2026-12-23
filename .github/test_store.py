"""Exercise the public request boundary without accessing uploaded code or the network."""

import io
import json
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from zipfile import ZipFile

from intake import parse_issue
from store import CATALOG, OFFICIAL, fetch, package, policy, release_page, validate_request, verify_row, version

import signing as sig


class StoreTest(unittest.TestCase):
    release = 'https://github.com/owner/project/releases/tag/v1.2.3'

    asset = 'https://github.com/owner/project/releases/download/v1.2.3/sample.ocha'

    @patch('store.time.sleep')
    @patch('store.build_opener')
    def test_retry_only_transient_errors(self, builder, sleep):
        request = builder.return_value.open
        request.side_effect = [TimeoutError(), io.BytesIO(b'asset')]
        self.assertEqual(fetch(self.asset), b'asset')
        sleep.assert_called_once_with(1)
        request.side_effect = HTTPError(self.asset, 404, 'Not found', {}, None)
        with self.assertRaises(HTTPError):
            fetch(self.asset)
        self.assertEqual(request.call_count, 3)

    def test_form_and_asset(self):
        request = parse_issue(f'### 插件 ID\r\n\r\nsample\r\n### 插件版本\n1.2.3\n### Release 下载直链\n{self.asset}')
        self.assertEqual(validate_request(request), 'sample')
        self.assertEqual(release_page(request['url']), self.release)
        request['url'] = self.asset.replace('.ocha', '.zip')
        self.assertEqual(validate_request(request), 'sample')
        self.assertLess(version('1.2.3'), version('1.12.3'))

    def test_boundaries(self):
        good = dict(id='sample', version='1.2.3', url=self.asset)
        for changed in (dict(id='auto'), dict(id='official'), dict(id='Upper'), dict(source='plugin.cpp'),
                        dict(version='1.2'), dict(version='01.2.3'), dict(url=self.release + '?q=1'),
                        dict(url=self.asset + '.exe'), dict(url='file:///example'),
                        dict(url='https://example.org/owner/project/releases/tag/v1')):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                validate_request(good | changed)
        self.assertEqual(validate_request(dict(id='official', version='1.0.0',
                         release=f'https://github.com/{OFFICIAL}/releases/tag/v1.0.0')), 'official')

    def test_detached_zip(self):
        root = sig.Ed25519PrivateKey.generate()
        key = sig.Ed25519PrivateKey.generate()
        anchor = sig.public(root)
        cert = sig.issue(root, sig.public(key), 'Sample', ['sample'], ['plugin'], 1)
        data = io.BytesIO()
        with ZipFile(data, 'w') as archive:
            archive.writestr('ocha.ini', 'id=sample\nabi=8\nversion=1.2.3\nkind=plugin\nname=Demo\nentry=sample.so')
            archive.writestr('sample.so', b'\x7fELF\x02\x01' + bytes(10) + b'\x03\x00\xb7\x00')
        payload = data.getvalue()
        signed = sig.pack(payload, key, cert, anchor)
        length, = struct.unpack_from('<I', signed, 8)
        url = self.asset.replace('.ocha', '.zip')
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / 'sample.zip').write_bytes(payload)
            with self.assertRaises(FileNotFoundError):
                package('sample', url, anchor, [], tmp)
            (tmp / 'sample.zip.sig').write_bytes(signed[12:12 + length])
            row = package('sample', url, anchor, [], tmp)
            self.assertEqual(verify_row(row, anchor, [])['kind'], 'plugin')
            with self.assertRaises(ValueError):
                verify_row(row | {'sha256': '0' * 64}, anchor, [])

    @unittest.skipUnless(CATALOG.exists(), 'First publication')
    def test_signature_and_revocation(self):
        anchor, _ = policy()
        rows = json.loads(CATALOG.read_bytes())['plugins']
        if not rows:
            self.skipTest('No active plugins')
        row = rows[0]
        info = verify_row(row, anchor, [])
        with self.assertRaises(ValueError):
            verify_row(row, anchor, [info['serial']])
        with self.assertRaises(ValueError):
            verify_row(row | {'ini': row['ini'] + 'name=changed\n'}, anchor, [])
        with self.assertRaises(ValueError):
            verify_row(row | {'version': '999.0.0'}, anchor, [])


if __name__ == '__main__':
    unittest.main()
