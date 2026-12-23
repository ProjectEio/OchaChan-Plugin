"""Exercise the public request boundary without accessing uploaded code or the network."""

import json
import unittest

from intake import parse_issue
from store import CATALOG, OFFICIAL, asset_link, policy, validate_request, verify_row, version


class StoreTest(unittest.TestCase):
    release = 'https://github.com/owner/project/releases/tag/v1.2.3'

    def test_form_and_asset(self):
        request = parse_issue(f'### 插件 ID\r\n\r\nsample\r\n### 插件版本\n1.2.3\n### Release 链接\n{self.release}')
        self.assertEqual(validate_request(request), 'sample')
        request['release'] = asset_link(request['release'], 'sample')
        self.assertEqual(request['release'], 'https://github.com/owner/project/releases/download/v1.2.3/sample.ocha')
        self.assertEqual(validate_request(request), 'sample')
        self.assertLess(version('1.2.3'), version('1.12.3'))

    def test_boundaries(self):
        good = dict(id='sample', version='1.2.3', release=self.release)
        for changed in (dict(id='auto'), dict(id='official'), dict(id='Upper'), dict(source='plugin.cpp'),
                        dict(version='1.2'), dict(version='01.2.3'), dict(release=self.release + '?q=1'),
                        dict(release=asset_link(self.release, 'different')), dict(release='file:///example'),
                        dict(release='https://example.org/owner/project/releases/tag/v1')):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                validate_request(good | changed)
        self.assertEqual(validate_request(dict(id='official', version='1.0.0',
                         release=f'https://github.com/{OFFICIAL}/releases/tag/v1.0.0')), 'official')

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
