"""Build the catalog from verified .ocha release assets. Never execute submitted code."""

import argparse
import io
import json
import re
import struct
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from http.client import IncompleteRead
from pathlib import Path
from urllib.error import HTTPError, URLError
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
DIRECT = re.compile(
    r'https://(github\.com|gitee\.com|codeberg\.org)/([A-Za-z0-9_-]+/[A-Za-z0-9_.-]+)'
    r'/releases/download/([A-Za-z0-9_+.-]+)/([A-Za-z0-9_+.-]+\.(?:ocha|zip))'
)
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
    key = request['id']
    require(sig.ID.fullmatch(key) and key not in ('auto', 'direct'), 'Invalid plugin ID')
    version(request['version'])
    if key == 'official':
        require(set(request) == {'id', 'version', 'release'} and
                request['release'] == f"https://github.com/{OFFICIAL}/releases/tag/v{request['version']}",
                'Expected the official release')
        return key
    require(set(request) == {'id', 'version', 'url'}, 'Expected exactly id, version and url')
    link = request['url']
    require(len(link) <= 500 and DIRECT.fullmatch(link)
            and all(p not in ('.', '..') for p in link.split('/')), 'Expected an HTTPS release asset URL')
    return key


def release_page(url):
    match = DIRECT.fullmatch(url)
    return f'https://{match[1]}/{match[2]}/releases/tag/{match[3]}'


class ReleaseRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urlsplit(newurl)
        require(target.scheme == 'https' and target.netloc in HOSTS, 'Unsupported release redirect')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url, limit=LIMIT):
    request = Request(url, headers={'User-Agent': 'OchaChan-Store/1'})
    for attempt in range(3):
        try:
            with build_opener(ReleaseRedirects()).open(request, timeout=25) as response:
                data = response.read(limit + 1)
            require(len(data) <= limit, 'Asset too large')
            return data
        except (URLError, ConnectionError, TimeoutError, IncompleteRead) as error:
            if isinstance(error, HTTPError):
                error.close()
                if error.code not in (408, 429, 500, 502, 503, 504):
                    raise
            if attempt == 2:
                raise
            print(f'Retrying {url} after {type(error).__name__}', flush=True)
            time.sleep(2 ** attempt)


def policy():
    anchor = Path('root.pub').read_text().strip()
    require(anchor == Path('host/sdk/root.pub').read_text().strip(), 'Unexpected root key')
    channel = sig.verify('channel', json.loads(Path('channel.json').read_bytes()), anchor)
    require(channel['issued'] <= time.time() < channel['expires'], 'Expired channel')
    return anchor, channel


def decode_ini(text):
    fields = {}
    for line in text.removeprefix('\ufeff').splitlines():
        if not line:
            continue
        key, sep, value = line.partition('=')
        require(key and sep and key == key.strip() and key not in fields and key != 'path',
                'Invalid or duplicate ocha.ini field')
        fields[key] = value
    require(fields.get('name'), 'Plugin name required')
    return fields


def package(key, url, anchor, revoked, local=None):
    def download(link, limit):
        return (local / link.rsplit('/', 1)[1]).read_bytes() if local else fetch(link, limit)

    data = download(url, LIMIT)
    if url.endswith('.zip'):
        header = download(url + '.sig', 256 << 10)
        blob = sig.MAGIC + struct.pack('<I', len(header)) + header + data
    else:
        blob = data
    info = sig.unpack(blob, anchor, revoked)
    require(info['id'] == key, f'{key}: wrong package ID')
    version(info['version'])
    offset = 12 + struct.unpack_from('<I', blob, 8)[0]
    with ZipFile(io.BytesIO(blob[offset:])) as archive:
        ini = archive.read('ocha.ini').decode('utf8')
    require(len(ini.encode()) <= 16384, 'Manifest too large')
    return {'id': key, 'version': info['version'], 'url': url, 'size': len(data),
            'sha256': sig.digest(data), 'ini': ini, 'proof': json.loads(blob[12:offset])}


def verify_row(row, anchor, revoked, *, skip_inactive=False):
    key = validate_request({k: row[k] for k in ('id', 'version', 'url')})
    proof = row['proof']
    cert = sig.verify('certificate', proof['certificate'], anchor)
    if skip_inactive and (cert['serial'] in revoked or cert['expires'] <= time.time()):
        return None
    info = sig.verify('package', proof['package'], cert['key'])
    sig.authorize(cert, info, revoked)
    require(info['serial'] == cert['serial'] and 0 < row['size'] <= LIMIT and
            re.fullmatch('[a-f0-9]{64}', row['sha256']), 'Invalid package metadata')
    if row['url'].endswith('.zip'):
        require(row['sha256'] == info['sha256'] and row['size'] == info['size'], 'Mismatched ZIP')
    else:
        require(row['size'] == 12 + len(sig.encode(proof)) + info['size'], 'Mismatched OCHA size')
    require(sig.digest(row['ini'].encode()) == info['files']['ocha.ini'], 'Unsigned plugin metadata')
    fields = decode_ini(row['ini'])
    require(key == info['id'] == fields['id'] and row['version'] == info['version'] == fields['version']
            and info['abi'] == 8 and fields['abi'] == '8' and info['kind'] == fields['kind']
            and fields['entry'] == key + '.so', 'Mismatched plugin metadata')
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
    release = request.get('release')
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
        url = (release.replace('/releases/tag/', '/releases/download/') + '/' + plugin + '.ocha'
               if official else request['url'])
        row = package(plugin, url, anchor, revoked, local)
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
                     f"[{row['version']}]({release_page(row['url'])}) | {escape(fields.get('description', ''))} |")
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
        if verify_row(row, anchor, channel['revoked'], skip_inactive=True):
            active.append(row)
    if not args.check:
        data = json.dumps({'schema': 1, 'plugins': active}, ensure_ascii=False, indent=2) + '\n'
        require(len(data.encode()) <= 4 << 20, 'Catalog exceeds client limit')
        CATALOG.write_text(data, encoding='utf8', newline='\n')
        Path('PLUGINS.md').write_text(render(active), encoding='utf8', newline='\n')
    print(f'Checked {len(active)} active plugins')


if __name__ == '__main__':
    main()
