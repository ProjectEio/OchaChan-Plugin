"""Verify channel updates and optionally compare every listed release asset."""

import hashlib
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, 'host/tools')
import signing

anchor = Path('root.pub').read_text().strip()
if anchor != Path('host/sdk/root.pub').read_text().strip():
    raise ValueError('The store key differs from the host SDK')
channel = signing.verify('channel', json.loads(Path('channel.json').read_bytes()), anchor)
if not channel['issued'] <= time.time() < channel['expires']:
    raise ValueError('Expired channel')
if not re.fullmatch(r'v[0-9]+\.[0-9]+\.[0-9]+(?:-[a-z0-9.]+)?', channel['tag']):
    raise ValueError('Invalid release tag')
ids = {p['id'] for p in channel['plugins']}
if len(ids) != len(channel['plugins']) or not all(signing.ID.fullmatch(key) for key in ids):
    raise ValueError('Duplicate or invalid IDs')
print(f"Verified {channel['tag']}: {len(ids)} entries")
if '--assets' in sys.argv:
    for row in channel['plugins']:
        if row['serial'] in channel['revoked']:
            continue
        blob = (Path('assets') / (row['id'] + '.ocha')).read_bytes()
        if len(blob) != row['size'] or hashlib.sha256(blob).hexdigest() != row['sha256']:
            raise ValueError('Asset mismatch: ' + row['id'])
        info = signing.unpack(blob, anchor, channel['revoked'])
        if any(row[k] != info[k] for k in ('id', 'abi', 'kind', 'serial', 'version')):
            raise ValueError('Wrong manifest: ' + row['id'])
    print('Verified all active release packages')
else:
    Path('release-tag.txt').write_text(channel['tag'], encoding='ascii')
