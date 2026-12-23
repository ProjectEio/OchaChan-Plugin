"""Read exactly one declarative request. Fork content is never checked out or run."""

import argparse
import base64
import hashlib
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
    headings = {'插件 ID': 'id', '插件版本': 'version', 'Release 下载直链': 'url'}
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
    run = event['workflow_run']
    check(run['event'] == 'pull_request' and run['conclusion'] == 'success', 'Not a successful PR check')
    head = run['head_sha']
    prs = api(f'commits/{head}/pulls')
    pr, = [p for p in prs if p['state'] == 'open' and p['base']['ref'] == 'main' and
           p['base']['repo']['full_name'] == REPOSITORY and p['head']['sha'] == head]
    number = int(pr['number'])
    pr = api(f'pulls/{number}')
    check(pr['state'] == 'open' and not pr['draft'] and pr['base']['ref'] == 'main'
          and head == pr['head']['sha'] and pr['changed_files'] == 1,
          'Expected an open one-file PR to main at the submitted revision')
    file, = api(f'pulls/{number}/files')
    check(file['status'] in ('added', 'modified'), 'Only add or update one manifest')
    tree = api(f'git/trees/{head}?recursive=1')
    check(not tree.get('truncated'), 'Cannot inspect a truncated tree')
    entry, = [item for item in tree['tree'] if item['path'] == file['filename']]
    check(entry['mode'] == '100644' and entry['size'] <= 2048 and entry['sha'] == file['sha'],
          'Expected a small regular JSON file')
    blob = api('git/blobs/' + entry['sha'])
    return json.loads(base64.b64decode(blob['content'])), file['filename'], number


def prepare(event):
    if 'workflow_run' in event:
        request, submitted_path, _ = read_pr(event)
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
    latest = api('releases/latest')
    if latest['tag_name'] != 'v1.0.0':
        check(latest['tag_name'].startswith('index-'), 'Expected a store index')
        subprocess.run(['gh', 'release', 'download', latest['tag_name'], '-R', REPOSITORY,
                        '--pattern', 'manifest.json'], check=True)
    else:
        check(key == 'official' and not path.exists(), 'Bootstrap the official catalog first')


def publish(event):
    # Only merge the verified head. Generated indexes live on Releases, never in Git.
    request = json.loads(REQUEST.read_bytes())
    key = validate_request(request)
    base = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
    check(api('git/ref/heads/main')['object']['sha'] == base, 'Store changed. Retry validation.')
    if 'workflow_run' in event:
        current, path, number = read_pr(event)
        check(request == current and path == f'releases/{key}.json', 'Submission changed')
        result = api(f'pulls/{number}/merge', 'PUT', merge_method='squash',
                     sha=event['workflow_run']['head_sha'],
                     commit_title=f"Register {key} {request['version']}")
        check(result['merged'], 'Could not merge verified submission')
        base = result['sha']
    else:
        name = f'releases/{key}.json'
        issue = api(f"issues/{int(event['issue']['number'])}")
        check(issue['state'] == 'open' and issue['title'].startswith('[上架]') and
              parse_issue(issue['body']) == request, 'Issue changed or closed during verification')
        previous = api('contents/' + name) if Path(name).exists() else {}
        args = {'sha': previous['sha']} if previous else {}
        result = api('contents/' + name, 'PUT', branch='main',
                     message=f"Register {key} {request['version']}",
                     content=base64.b64encode(REQUEST.read_bytes()).decode(), **args)
        base = result['commit']['sha']
    publish_index(base)


def publish_index(commit):
    tag = f"index-{os.environ['GITHUB_RUN_ID']}-{os.environ['GITHUB_RUN_ATTEMPT']}"
    rows = json.loads(Path('manifest.json').read_bytes())['plugins']
    check(rows, 'Refusing to publish an empty store')
    notes = Path('PLUGINS.md')
    if notes.stat().st_size > 110000:
        notes = Path('summary.md')
        notes.write_text(f'共 {len(rows)} 个插件。完整目录见附件 PLUGINS.md。', encoding='utf8')
    files = [Path('manifest.json'), Path('PLUGINS.md')]
    command = ['gh', 'release']
    repo = ['--repo', REPOSITORY]
    subprocess.run([*command, 'create', tag, *repo, '--target', commit, '--draft',
                    '--title', f'插件索引 · {len(rows)} 个插件', '--notes-file', notes, *files], check=True)
    release = json.loads(subprocess.check_output([*command, 'view', tag, *repo, '--json', 'databaseId']))
    assets = api(f"releases/{release['databaseId']}/assets")
    actual = {a['name']: a['digest'] for a in assets if a['state'] == 'uploaded'}
    expected = {p.name: 'sha256:' + hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    check(actual == expected, 'Uploaded catalog checksum mismatch')
    subprocess.run([*command, 'edit', tag, *repo, '--draft=false', '--latest'], check=True)
    print('Published index', tag)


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
