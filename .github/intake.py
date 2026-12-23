"""Read exactly one declarative request. Fork content is never checked out or run."""

import argparse
import base64
import json
import os
import subprocess
from pathlib import Path

from store import validate_request, version

REPOSITORY = 'ProjectEio/OchanChan-Plugin'
REQUEST = Path('submission.json')


def api(path, method='GET', **body):
    command = ['gh', 'api', '--method', method, f'repos/{REPOSITORY}/{path}']
    if body:
        command.extend(['--input', '-'])
    result = subprocess.check_output(command, input=json.dumps(body).encode() if body else None)
    return json.loads(result)


def check(condition, message):
    if not condition:
        raise ValueError(message)


def parse_issue(text):
    headings = {'插件 ID': 'id', '插件版本': 'version', 'Release 链接': 'release'}
    result = {}
    for section in text.replace('\r', '').split('### '):
        label, _, value = section.partition('\n')
        if label in headings:
            field = headings[label]
            check(field not in result, 'Duplicate submission field')
            result[field] = value.strip()
    check(result.get('id') != 'official', 'Reserved for the official release PR')
    return result


def read_pr(event):
    number = int(event['number'])
    pr = api(f'pulls/{number}')
    head = pr['head']['sha']
    check(pr['state'] == 'open' and not pr['draft'] and pr['base']['ref'] == 'main'
          and head == event['pull_request']['head']['sha'] and pr['changed_files'] == 1,
          'Expected an open one-file PR to main at the submitted revision')
    file, = api(f'pulls/{number}/files')
    check(file['status'] in ('added', 'modified'), 'Only add or update one manifest')
    tree = api(f'git/trees/{head}?recursive=1')
    check(not tree.get('truncated'), 'Cannot inspect a truncated tree')
    entry, = [item for item in tree['tree'] if item['path'] == file['filename']]
    check(entry['mode'] == '100644' and entry['size'] <= 2048 and entry['sha'] == file['sha'],
          'Expected a small regular JSON file')
    blob = api('git/blobs/' + entry['sha'])
    return json.loads(base64.b64decode(blob['content'])), file['filename']


def prepare(event):
    if 'pull_request' in event:
        request, submitted_path = read_pr(event)
    else:
        request, submitted_path = parse_issue(event['issue']['body']), None
    key = validate_request(request)
    path = Path(f'releases/{key}.json')
    if submitted_path:
        check(path.as_posix() == submitted_path, 'Only releases/<id>.json may be changed')
    if path.exists():
        previous = json.loads(path.read_bytes())
        check(version(request['version']) > version(previous['version']), 'Increase the release version')
    REQUEST.write_text(json.dumps(request, indent=2) + '\n', encoding='utf8')


def publish(event):
    # The merge is pinned to the exact head checked by read_pr. The catalog
    # commit is non-forcing and only contains files generated on trusted main.
    request = json.loads(REQUEST.read_bytes())
    key = validate_request(request)
    base = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
    check(api('git/ref/heads/main')['object']['sha'] == base, 'Store changed. Retry validation.')
    files = {name: Path(name).read_text(encoding='utf8') for name in ('manifest.json', 'PLUGINS.md')}
    if 'pull_request' in event:
        result = api(f"pulls/{int(event['number'])}/merge", 'PUT', merge_method='squash',
                     sha=event['pull_request']['head']['sha'],
                     commit_title=f"Register {key} {request['version']}")
        check(result['merged'], 'Could not merge verified submission')
        base = result['sha']
    else:
        files[f'releases/{key}.json'] = REQUEST.read_text(encoding='utf8')
    parent = api('git/commits/' + base)
    entries = [{'path': path, 'mode': '100644', 'type': 'blob', 'content': content}
               for path, content in files.items()]
    tree = api('git/trees', 'POST', base_tree=parent['tree']['sha'], tree=entries)
    commit = api('git/commits', 'POST', tree=tree['sha'], parents=[base],
                 message=f"Publish {key} {request['version']} to the plugin store")
    api('git/refs/heads/main', 'PATCH', sha=commit['sha'], force=False)
    print('Published catalog commit', commit['sha'])


if __name__ == '__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('operation', choices=('prepare', 'publish'))
    args = cli.parse_args()
    event = json.loads(Path(os.environ['GITHUB_EVENT_PATH']).read_bytes())
    check(os.environ['GITHUB_REPOSITORY'] == REPOSITORY, 'Unexpected target')
    if args.operation == 'prepare':
        prepare(event)
    else:
        publish(event)
