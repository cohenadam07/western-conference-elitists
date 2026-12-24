"""The Data Room's release files against main's index: the nightly check, and the clean-up after a publish.

    python3 pipeline/dataroom/live.py check              every file main's index names is in its release with
                                                         the bytes the index says (GitHub's sha256 digest);
                                                         so is every file the live deployment names. Exit 1 if
                                                         not, and the Control Room's dataroom-live light is red
    python3 pipeline/dataroom/live.py cleanup --staged F  after a publish has been pushed: the old versions of
                                                         the tables it published that nothing can still read

THE INDEX. public/dataroom/catalog.json.gz names the release file of every hosted JSON season and
public/dataroom/parquet.json.gz every Parquet copy: `asset` (and `release`, when not "dataroom"); a season
written before Dec 4 2026 has no `asset` and is still under its old name, <sport>-<table>-<season>.json.gz or
.parquet, replaced in place by every refresh. Since then every upload is a new name (pipeline/dataroom/push.sh).

WHAT CAN STILL BE READ. Main's index is not the only one in use: the site deploys the data bots' commits in
batches, at most every four hours (deploy-batch.yml), and a function already running keeps the index it read.
A file is kept while any of these names it: main as it is now, the deployment Vercel serves as Production (and
every Production deployment of the last 24 hours), and every version of the index committed to main in the
last 24 hours. If any of them cannot be read, nothing is deleted. The clean-up looks only at the tables and
seasons its own run published (one workflow writes each, and runs of a workflow never overlap), and leaves
any file younger than 30 minutes.

Needs gh (GH_TOKEN in a workflow).
"""
import datetime as dt
import gzip
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
REPO = os.environ.get('GITHUB_REPOSITORY', 'cohenadam07/western-conference-elitists')
RELEASES = (os.environ.get('DATAROOM_RELEASES') or os.environ.get('PARQUET_RELEASES') or 'dataroom dataroom-2 dataroom-3 dataroom-4').split()
CATALOG = 'public/dataroom/catalog.json.gz'
MANIFEST = 'public/dataroom/parquet.json.gz'
KEEP_HOURS = float(os.environ.get('DATAROOM_KEEP_HOURS', '24'))
MIN_AGE_MIN = float(os.environ.get('DATAROOM_MIN_AGE_MIN', '30'))
FULL = int(os.environ.get('DATAROOM_RELEASE_FULL', '980'))   # GitHub refuses the 1,001st file of a release
NAME = re.compile(r'^(?P<sport>[a-z]+)-(?P<table>[a-z0-9_]+)-(?P<season>[0-9]{4}(?:-[0-9]{2})?|all)(?:\.(?P<v>[0-9a-f]{12}))?\.(?P<ext>parquet|json\.gz)$')


class Unreadable(Exception):
    pass


def gh(*args, raw=False):
    r = subprocess.run(['gh', *args], capture_output=True)
    if r.returncode:
        raise Unreadable(f"gh {' '.join(args)}: {r.stderr.decode(errors='replace').strip()[:200]}")
    return r.stdout if raw else r.stdout.decode()


def gh_json(*args):
    out = gh('api', *args)
    return json.loads(out) if out.strip() else None


def _doc(raw):
    if not raw:
        return {}
    return json.loads(gzip.decompress(raw) if raw[:2] == b'\x1f\x8b' else raw)


def at(sha, path):
    """The file as it was at a commit: from the local history if it has it, else from GitHub."""
    r = subprocess.run(['git', 'show', f'{sha}:{path}'], cwd=ROOT, capture_output=True)
    if r.returncode == 0:
        return _doc(r.stdout)
    try:
        return _doc(gh('api', '-H', 'Accept: application/vnd.github.raw', f'repos/{REPO}/contents/{path}?ref={sha}', raw=True))
    except Unreadable as e:
        if 'Not Found' in str(e) or '404' in str(e):
            return {}
        raise


def local(path):
    p = os.path.join(ROOT, path)
    if not os.path.exists(p):
        return {}
    with open(p, 'rb') as f:
        return _doc(f.read())


def named(catalog, manifest):
    """{(release, name): (sha256 or None, bytes or None, 'sport.table season')} for every release file an index names.
    Seasons uploaded before Nov 2026 have no sha256 in the Parquet manifest; for those the size is held instead."""
    out = {}
    for sport, tables in ((catalog or {}).get('sports') or {}).items():
        for t, v in (tables or {}).items():
            if (v or {}).get('hosting') != 'release':
                continue
            for s, e in (v.get('seasons') or {}).items():
                out[(e.get('release') or 'dataroom', e.get('asset') or f'{sport}-{t}-{s}.json.gz')] = (e.get('sha256'), e.get('bytes'), f'{sport}.{t} {s} (JSON)')
    for key, v in ((manifest or {}).get('tables') or {}).items():
        sport, t = key.split('.', 1)
        for s, e in (v.get('seasons') or {}).items():
            out[(e.get('release') or 'dataroom', e.get('asset') or f'{sport}-{t}-{s}.parquet')] = (e.get('file_sha256'), e.get('bytes'), f'{key} {s} (Parquet)')
    return out


def production():
    """The commits behind Production: the one Vercel serves now, and every Production deployment of the last day."""
    deps = gh_json(f'repos/{REPO}/deployments?environment=Production&per_page=30') or []
    since = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=KEEP_HOURS)
    shas, live = [], None
    for d in deps:   # newest first
        made = dt.datetime.fromisoformat(d['created_at'].replace('Z', '+00:00'))
        if made >= since:
            shas.append(d['sha'])
        if live is None:
            st = gh_json(f"repos/{REPO}/deployments/{d['id']}/statuses?per_page=1") or []
            if st and st[0].get('state') == 'success':
                live = d['sha']
        if live and made < since:
            break
    if not live:
        raise Unreadable('no successful Production deployment found')
    return [live] + [s for s in shas if s != live]


def recent(path):
    since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=KEEP_HOURS)).strftime('%Y-%m-%dT%H:%M:%SZ')
    return [c['sha'] for c in gh_json(f'repos/{REPO}/commits?sha=main&path={path}&since={since}&per_page=100') or []]


def readable():
    """Every (release, name) a reader may still ask for. Raises Unreadable if any index could not be read."""
    keep = dict(named(local(CATALOG), local(MANIFEST)))
    shas = production()
    for path in (CATALOG, MANIFEST):
        shas += recent(path)
    seen = set()
    for sha in shas:
        if sha in seen:
            continue
        seen.add(sha)
        for k, v in named(at(sha, CATALOG), at(sha, MANIFEST)).items():
            keep.setdefault(k, v)
    return keep, shas[0]


def assets():
    """{release: [asset, ...]} for every Data Room release that exists."""
    out = {}
    for rel in RELEASES:
        try:
            rid = gh_json(f'repos/{REPO}/releases/tags/{rel}')['id']
        except Unreadable as e:
            if 'Not Found' in str(e) or '404' in str(e):
                continue
            raise
        rows = []
        for line in gh('api', '--paginate', f'repos/{REPO}/releases/{rid}/assets?per_page=100', '-q',
                       '.[] | [.id, .name, (.digest // ""), .created_at, .size] | @tsv').splitlines():
            if line.strip():
                i, n, d, c, z = line.split('\t')
                rows.append({'id': i, 'name': n, 'digest': d, 'created_at': c, 'size': int(z)})
        out[rel] = rows
    return out


def age_min(a):
    return (dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(a['created_at'].replace('Z', '+00:00'))).total_seconds() / 60


def cleanup(staged):
    tables = set()
    if staged and os.path.exists(staged):
        for line in open(staged):
            f = line.rstrip('\n').split('\t')
            if len(f) >= 4:
                tables.add((f[1], f[2], f[3]))
    if not tables:
        print('Data Room clean-up: nothing was published under a new name')
        return 0
    try:
        keep, _ = readable()
        have = assets()
    except Unreadable as e:
        print(f'::warning::Data Room clean-up skipped, nothing deleted: {e}')
        return 0
    gone, kept = [], 0
    for rel, rows in have.items():
        for a in rows:
            m = NAME.match(a['name'])
            if not m or (m['sport'], m['table'], m['season']) not in tables:
                continue
            if (rel, a['name']) in keep or age_min(a) < MIN_AGE_MIN:
                kept += 1
                continue
            try:
                gh('api', '-X', 'DELETE', f"repos/{REPO}/releases/assets/{a['id']}")
                gone.append(f"{rel}/{a['name']}")
            except Unreadable as e:
                print(f"::warning::could not delete {rel}/{a['name']}: {e}")
    print(f'Data Room clean-up: {len(tables)} table-seasons, {len(gone)} old versions deleted, {kept} kept (named by main, the live deployment or the last {KEEP_HOURS:g} hours)')
    for g in gone:
        print(f'  deleted {g}')
    return 0


def check():
    problems, notes = [], []
    try:
        main = named(local(CATALOG), local(MANIFEST))
        keep, live = readable()
        live_names = named(at(live, CATALOG), at(live, MANIFEST))
        have = assets()
    except Unreadable as e:
        problems.append(f'could not read: {e}')
        return report(problems, notes)
    by = {(rel, a['name']): a for rel, rows in have.items() for a in rows}
    for who, refs in (('main', main), ('the live deployment', live_names)):
        for (rel, name), (sha, size, what) in sorted(refs.items()):
            a = by.get((rel, name))
            if a is None:
                problems.append(f'{what}: {rel}/{name}, named by {who}, is not in the release')
            elif sha and a['digest'] and a['digest'] != f'sha256:{sha}':
                problems.append(f'{what}: {rel}/{name} is not the file {who} names (sha256 {a["digest"][7:19]}…, index {sha[:12]}…)')
            elif (not sha or not a['digest']) and size is not None and a['size'] != size:
                problems.append(f'{what}: {rel}/{name} is {a["size"]:,} bytes, {who} says {size:,}')
    orphans = [k for k in by if k not in keep and NAME.match(k[1])]
    for rel, rows in have.items():
        if len(rows) >= FULL:
            problems.append(f'the {rel} release holds {len(rows)} files; GitHub refuses the 1,001st')
    print(f'Data Room live check: {len(main)} files named by main, {len(live_names)} by the live deployment ({live[:10]}); '
          f"{sum(len(r) for r in have.values())} in the releases ({', '.join(f'{k} {len(v)}' for k, v in have.items())}); "
          f'{len(orphans)} named by nothing recent')
    if orphans:
        notes.append(f'{len(orphans)} files no index of the last {KEEP_HOURS:g} hours names (a failed push leaves them; the next publish of their table deletes them): ' + ', '.join(f'{r}/{n}' for r, n in sorted(orphans)[:10]))
    return report(problems, notes)


def report(problems, notes):
    for n in notes:
        print(f'note: {n}')
    for p in problems[:50]:
        print(f'::error::{p}')
    ok = not problems
    detail = 'Every Data Room file matches main\'s index' if ok else f"{len(problems)} problem{'s' if len(problems) != 1 else ''}: " + '; '.join(problems[:5])
    if os.environ.get('GITHUB_ACTIONS'):
        subprocess.run(['bash', '.github/scripts/control-room.sh', 'dataroom-live', 'success' if ok else 'failure', detail[:900]], cwd=ROOT)
    print(detail)
    return 0 if ok else 1


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[:1] == ['check']:
        sys.exit(check())
    if a[:1] == ['cleanup']:
        sys.exit(cleanup(a[a.index('--staged') + 1] if '--staged' in a else None))
    print(__doc__.split('\n\n')[1])
    sys.exit(2)
