"""Build the catalog from verified .ocha release assets. Never execute submitted code."""

import argparse
import io
import json
import re
import struct
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zipfile import ZipFile

sys.path.insert(0, str(Path('host/tools').resolve()))
import signing as sig

OFFICIAL = 'ProjectEio/OchaChan-Builtin-Plugins'
OFFICIAL_SERIAL = 'b6942664288fd701ad4796af1cbee402'
CATALOG = Path('manifest.json')
LIMIT = 41 << 20
VERSION = re.compile(r'(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})')
RELEASE = re.compile(r'https://(github\.com|gitee\.com|codeberg\.org)/([A-Za-z0-9_-]+/[A-Za-z0-9_.-]+)/releases/tag/([A-Za-z0-9_+.-]+)')
DIRECT = re.compile(r'https://(github\.com|gitee\.com|codeberg\.org)/([A-Za-z0-9_-]+/[A-Za-z0-9_.-]+)/releases/download/([A-Za-z0-9_+.-]+)/([a-z][a-z0-9_-]{0,59})\.ocha')
HOSTS = {'github.com', 'release-assets.githubusercontent.com', 'objects.githubusercontent.com',
         'gitee.com', 'gitee.cn', 'codeberg.org'}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def version(value):
    match = VERSION.fullmatch(value)
    require(match, 'Expected a version like 1.2.3')
    return tuple(map(int, match.groups()))


def validate_request(request):
    require(set(request) == {'id', 'version', 'release'}, 'Expected exactly id, version and release')
    key = request['id']
    require(sig.ID.fullmatch(key) and key not in ('auto', 'direct'), 'Invalid plugin ID')
    version(request['version'])
    link = request['release']
    require(len(link) <= 500, 'Release URL too long')
    match = RELEASE.fullmatch(link) or DIRECT.fullmatch(link)
    require(match and all(p not in ('.', '..') for p in link.split('/')), 'Expected a public Release URL')
    if key == 'official':
        require(link == f"https://github.com/{OFFICIAL}/releases/tag/v{request['version']}",
                'Invalid official release')
    elif match.re is DIRECT:
        require(match[4] == key, 'Asset filename must match the plugin ID')
    return key


def asset_link(release, key):
    if DIRECT.fullmatch(release):
        return release
    return release.replace('/releases/tag/', '/releases/download/') + '/' + key + '.ocha'


class ReleaseRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urlsplit(newurl)
        require(target.scheme == 'https' and target.netloc in HOSTS, 'Unsupported release redirect')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url, limit=LIMIT):
    request = Request(url, headers={'User-Agent': 'OchaChan-Store/1'})
    with build_opener(ReleaseRedirects()).open(request, timeout=45) as response:
        data = response.read(limit + 1)
    require(len(data) <= limit, 'Asset too large')
    return data


def policy():
    anchor = Path('root.pub').read_text().strip()
    require(anchor == Path('host/sdk/root.pub').read_text().strip(), 'Unexpected root key')
    channel = sig.verify('channel', json.loads(Path('channel.json').read_bytes()), anchor)
    require(channel['issued'] <= time.time() < channel['expires'], 'Expired channel')
    return anchor, channel


def decode_ini(text):
    return dict(line.split('=', 1) for line in text.removeprefix('\ufeff').splitlines() if line)


def package(key, release, anchor, revoked, local=None):
    url = asset_link(release, key)
    blob = (local / (key + '.ocha')).read_bytes() if local else fetch(url)
    info = sig.unpack(blob, anchor, revoked)
    require(info['id'] == key, f'{key}: wrong package ID')
    version(info['version'])
    offset = 12 + struct.unpack_from('<I', blob, 8)[0]
    with ZipFile(io.BytesIO(blob[offset:])) as archive:
        ini = archive.read('ocha.ini').decode('utf8')
    require(len(ini.encode()) <= 16384, 'Manifest too large')
    return {'id': key, 'version': info['version'], 'release': release, 'url': url,
            'size': len(blob), 'sha256': sig.digest(blob), 'ini': ini, 'proof': json.loads(blob[12:offset])}


def verify_row(row, anchor, revoked):
    key = validate_request({k: row[k] for k in ('id', 'version', 'release')})
    require(row['url'] == asset_link(row['release'], key), 'Mismatched asset link')
    proof = row['proof']
    cert = sig.verify('certificate', proof['certificate'], anchor)
    info = sig.verify('package', proof['package'], cert['key'])
    sig.authorize(cert, info, revoked)
    require(info['serial'] == cert['serial'] and 0 < row['size'] <= LIMIT and
            re.fullmatch('[a-f0-9]{64}', row['sha256']), 'Invalid package metadata')
    require(sig.digest(row['ini'].encode()) == info['files']['ocha.ini'], 'Unsigned plugin metadata')
    fields = decode_ini(row['ini'])
    require(key == info['id'] == fields['id'] and row['version'] == info['version'] == fields['version']
            and info['abi'] == 8 and fields['abi'] == '8' and info['kind'] == fields['kind']
            and fields['entry'] == key + '.so' and 'path' not in fields, 'Mismatched plugin metadata')
    return info


def official_ids(release, anchor, local):
    if local:
        return sorted(p.stem for p in local.glob('*.ocha'))
    tag = release.rsplit('/', 1)[1]
    data = fetch(f'https://raw.githubusercontent.com/{OFFICIAL}/{tag}/official.cert', 256 << 10)
    cert = sig.verify('certificate', json.loads(data), anchor)
    require(cert['serial'] == OFFICIAL_SERIAL, 'Unrecognized official signing certificate')
    return cert['ids']


def ingest(request, rows, anchor, channel, local=None):
    key = validate_request(request)
    release = request['release']
    official = key == 'official'
    ids = official_ids(release, anchor, local) if official else [key]
    require(ids and len(ids) == len(set(ids)) and all(sig.ID.fullmatch(i) for i in ids), 'Invalid asset list')
    protected = {p['id'] for p in channel['plugins'] if p['serial'] == OFFICIAL_SERIAL}
    if official:
        require(protected <= set(ids), 'Incomplete official release')
    else:
        require(key not in protected, 'Official IDs must use the official release')
    revoked = channel['revoked']

    def load(plugin):
        row = package(plugin, release, anchor, revoked, local)
        info = verify_row(row, anchor, revoked)
        require((info['serial'] == OFFICIAL_SERIAL) == official, 'Wrong developer certificate')
        if not official:
            require(row['version'] == request['version'], 'Version differs from signed package')
        previous = rows.get(plugin)
        if previous:
            old = version(previous['version'])
            new = version(row['version'])
            require(new >= old, f'{plugin}: version rollback')
            if new == old:
                old_info = verify_row(previous, anchor, [])
                require(official and old_info['files'] == info['files'], f'{plugin}: increase version')
        return plugin, row

    with ThreadPoolExecutor(max_workers=5) as pool:
        rows.update(pool.map(load, ids))
    print(f'Verified {len(ids)} signed release assets')


def render(rows):
    lines = ['# Ocha Chan 插件目录', '', f'共 {len(rows)} 个插件。点击 ID 下载安装包，点击版本查看发行页。', '',
             '| 下载 | 类型 | 名称 | 版本 | 支持范围 |', '| --- | --- | --- | --- | --- |']
    for row in rows:
        fields = decode_ini(row['ini'])
        kind = '引擎' if fields['kind'] == 'engine' else '功能'
        def escape(value):
            text = value.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
            for char in '\\|`*_[]':
                text = text.replace(char, '\\' + char)
            return text
        lines.append(f"| [{row['id']}]({row['url']}) | {kind} | {escape(fields['name'])} | "
                     f"[{row['version']}]({row['release']}) | {escape(fields.get('description', ''))} |")
    return '\n'.join(lines) + '\n'


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument('--request', type=Path)
    cli.add_argument('--local', type=Path, help='Offline verification only')
    cli.add_argument('--check', action='store_true')
    args = cli.parse_args()
    anchor, channel = policy()
    catalog = json.loads(CATALOG.read_bytes()) if CATALOG.exists() else {'schema': 1, 'plugins': []}
    rows = {p['id']: p for p in catalog['plugins']}
    require(catalog['schema'] == 1 and len(rows) == len(catalog['plugins']), 'Duplicate or invalid catalog')
    if args.request:
        ingest(json.loads(args.request.read_bytes()), rows, anchor, channel, args.local)
    active = []
    for key in sorted(rows):
        row = rows[key]
        info = verify_row(row, anchor, [])
        if info['serial'] not in channel['revoked']:
            active.append(row)
    if not args.check:
        data = json.dumps({'schema': 1, 'plugins': active}, ensure_ascii=False, indent=2) + '\n'
        require(len(data.encode()) <= 4 << 20, 'Catalog exceeds client limit')
        CATALOG.write_text(data, encoding='utf8', newline='\n')
        Path('PLUGINS.md').write_text(render(active), encoding='utf8', newline='\n')
    print(f'Checked {len(active)} active plugins')


if __name__ == '__main__':
    main()
