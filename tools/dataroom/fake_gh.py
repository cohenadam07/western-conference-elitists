#!/usr/bin/env python3
"""A stand-in for the gh CLI, for tools/dataroom/publish_order.test.sh: GitHub releases, their assets (with GitHub's
sha256 digest), Production deployments and the commits API, kept in a folder ($FAKE_GH_HOME) instead of on GitHub.
Only the calls pipeline/dataroom/push.sh and live.py make. The commits and contents calls read the test's bare origin
($FAKE_GH_ORIGIN). `-q` is handed to jq, as gh does. FAKE_GH_FAIL_UPLOAD=N fails the first N uploads (after the
bytes have landed, the way a dropped connection can)."""
import datetime as dt
import fnmatch
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

HOME = os.environ['FAKE_GH_HOME']
ORIGIN = os.environ.get('FAKE_GH_ORIGIN', '')
STATE = os.path.join(HOME, 'state.json')
FILES = os.path.join(HOME, 'files')


def load():
    if os.path.exists(STATE):
        return json.load(open(STATE))
    return {'releases': {}, 'next': 1, 'deployments': [], 'uploads': 0}


def save(s):
    json.dump(s, open(STATE, 'w'), indent=1)


def now():
    return dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def out(obj, q):
    text = json.dumps(obj)
    if q is None:
        sys.stdout.write(text + '\n')
        return 0
    r = subprocess.run(['jq', '-r', q], input=text.encode(), capture_output=True)
    sys.stdout.write(r.stdout.decode())
    return r.returncode


def fail(msg, code=1):
    sys.stderr.write(msg + '\n')
    sys.exit(code)


def git(*a):
    return subprocess.run(['git', '-C', ORIGIN, *a], capture_output=True)


def api(args):
    method, q, raw, paths = 'GET', None, False, []
    i = 0
    while i < len(args):
        a = args[i]
        if a == '-X':
            method = args[i + 1]; i += 2; continue
        if a == '-q':
            q = args[i + 1]; i += 2; continue
        if a == '-H':
            raw = 'raw' in args[i + 1]; i += 2; continue
        if a == '--paginate':
            i += 1; continue
        paths.append(a); i += 1
    path = paths[0]
    s = load()
    m = re.fullmatch(r'repos/[^/]+/[^/]+/releases/tags/([^/?]+)', path)
    if m:
        r = s['releases'].get(m[1])
        if not r:
            fail('gh: Not Found (HTTP 404)')
        return out({'id': r['id'], 'tag_name': m[1]}, q)
    m = re.fullmatch(r'repos/[^/]+/[^/]+/releases/(\d+)/assets(\?.*)?', path)
    if m:
        for r in s['releases'].values():
            if r['id'] == int(m[1]):
                return out(r['assets'], q)
        fail('gh: Not Found (HTTP 404)')
    m = re.fullmatch(r'repos/[^/]+/[^/]+/releases/assets/(\d+)', path)
    if m and method == 'DELETE':
        for r in s['releases'].values():
            for a in list(r['assets']):
                if a['id'] == int(m[1]):
                    r['assets'].remove(a)
                    if os.path.exists(os.path.join(FILES, str(a['id']))):
                        os.remove(os.path.join(FILES, str(a['id'])))
                    save(s)
                    return 0
        fail('gh: Not Found (HTTP 404)')
    m = re.fullmatch(r'repos/[^/]+/[^/]+/deployments\?(.*)', path)
    if m:
        return out(sorted(s['deployments'], key=lambda d: (d['created_at'], d['id']), reverse=True), q)
    m = re.fullmatch(r'repos/[^/]+/[^/]+/deployments/(\d+)/statuses(\?.*)?', path)
    if m:
        d = [d for d in s['deployments'] if d['id'] == int(m[1])]
        return out([{'state': d[0]['state']}] if d else [], q)
    m = re.fullmatch(r'repos/[^/]+/[^/]+/commits\?(.*)', path)
    if m:
        p = dict(x.split('=', 1) for x in m[1].split('&'))
        r = git('log', p.get('sha', 'main'), f"--since={p['since']}", '--format=%H', '--', p['path'])
        return out([{'sha': x} for x in r.stdout.decode().split()], q)
    m = re.fullmatch(r'repos/[^/]+/[^/]+/contents/([^?]+)\?ref=(\w+)', path)
    if m:
        r = git('show', f'{m[2]}:{m[1]}')
        if r.returncode:
            fail('gh: Not Found (HTTP 404)')
        if raw:
            sys.stdout.buffer.write(r.stdout)
            return 0
        return out({'path': m[1]}, q)
    fail(f'fake gh: no such call: api {path}', 2)


def release(args):
    sub, rest = args[0], [a for a in args[1:]]
    if '-R' in rest:
        i = rest.index('-R'); del rest[i:i + 2]
    s = load()
    tag = rest[0]
    if sub == 'view':
        if tag not in s['releases']:
            fail('release not found')
        return 0
    if sub == 'create':
        if tag in s['releases']:
            fail('a release with the same tag name already exists')
        s['releases'][tag] = {'id': s['next'], 'assets': []}
        s['next'] += 1
        save(s)
        return 0
    if sub == 'upload':
        r = s['releases'].get(tag)
        if not r:
            fail('release not found')
        clobber = '--clobber' in rest
        for f in [x for x in rest[1:] if not x.startswith('--')]:
            name = os.path.basename(f)
            old = [a for a in r['assets'] if a['name'] == name]
            if old and not clobber:
                fail(f'asset under the same name already exists: {name}')
            for a in old:
                r['assets'].remove(a)
            data = open(f, 'rb').read()
            aid = s['next']; s['next'] += 1
            os.makedirs(FILES, exist_ok=True)
            shutil.copyfile(f, os.path.join(FILES, str(aid)))
            r['assets'].append({'id': aid, 'name': name, 'size': len(data), 'created_at': now(), 'state': 'uploaded',
                                'digest': 'sha256:' + hashlib.sha256(data).hexdigest()})
        s['uploads'] = s.get('uploads', 0) + 1
        save(s)
        if s['uploads'] <= int(os.environ.get('FAKE_GH_FAIL_UPLOAD', '0')):
            fail('connection reset by peer')
        return 0
    if sub == 'download':
        # gh release download <tag> -p <name> -D <dir> [--clobber]: the asset's bytes as the release holds them
        # (pipeline/dataroom/fetch.py; FAKE_GH_DOWNLOADS counts the calls, for the tests)
        r = s['releases'].get(tag)
        if not r:
            fail('release not found')
        pat = rest[rest.index('-p') + 1]
        dest = rest[rest.index('-D') + 1] if '-D' in rest else '.'
        hits = [a for a in r['assets'] if fnmatch.fnmatchcase(a['name'], pat)]
        if not hits:
            fail(f'no assets match the file pattern {pat}')
        os.makedirs(dest, exist_ok=True)
        for a in hits:
            shutil.copyfile(os.path.join(FILES, str(a['id'])), os.path.join(dest, a['name']))
        n = os.environ.get('FAKE_GH_DOWNLOADS')
        if n:
            with open(n, 'a') as f:
                f.write(f'{tag} {pat}\n')
        return 0
    fail(f'fake gh: no such call: release {sub}', 2)


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[:1] == ['api']:
        sys.exit(api(a[1:]))
    if a[:1] == ['release']:
        sys.exit(release(a[1:]))
    fail(f'fake gh: no such call: {a}', 2)
