"""Download a hosted Data Room table's seasons, as main's catalog names them, under their plain names.

    python3 pipeline/dataroom/fetch.py <sport> <table> <dir> [season ...]     e.g. nba player_games $GM_CACHE/dataroom

Each season is saved as <dir>/<sport>-<table>-<season>.json.gz. Since Dec 4 2026 every upload is a new file
(<sport>-<table>-<season>.<12 hex>.json.gz, maybe in another release; pipeline/dataroom/push.sh), so a pattern
over the release would find old versions beside the live one: the catalog says which is live. A file already
there with the catalog's sha256 is not fetched again. Downloads with gh (GH_TOKEN in a workflow). Exit 1 if any season could not be fetched.

Given seasons, only those (the Parquet builder fetches a season it must read and did not build, pipeline/dataroom/parquet_sources.mjs).
A season the catalog does not list, or lists without a sha256, is a failure then: what was fetched could not be checked.
"""
import gzip
import hashlib
import json
import os
import sys
import subprocess
import tempfile
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
REPO = os.environ.get('GITHUB_REPOSITORY', 'cohenadam07/western-conference-elitists')


def main(sport, table, out, only=()):
    cat = json.load(gzip.open(os.path.join(ROOT, 'public', 'dataroom', 'catalog.json.gz'), 'rt'))
    seasons = ((cat['sports'].get(sport) or {}).get(table) or {}).get('seasons') or {}
    os.makedirs(out, exist_ok=True)
    bad = got = 0
    if only:
        unchecked = [s for s in only if not (seasons.get(s) or {}).get('sha256')]
        for s in unchecked:
            print(f'::warning::{sport} {table} {s}: the catalog has no sha256 for it, so a download could not be checked', file=sys.stderr)
        bad += len(unchecked)
        seasons = {s: e for s, e in seasons.items() if s in only and s not in unchecked}
    for s, e in sorted(seasons.items()):
        dest = os.path.join(out, f'{sport}-{table}-{s}.json.gz')
        if os.path.exists(dest) and e.get('sha256') and hashlib.sha256(open(dest, 'rb').read()).hexdigest() == e['sha256']:
            continue
        rel, name = e.get('release') or 'dataroom', e.get('asset') or f'{sport}-{table}-{s}.json.gz'
        for attempt in range(3):
            try:
                with tempfile.TemporaryDirectory() as tmp:   # gh, as before: the runner's token, and the Mac's certificates
                    r = subprocess.run(['gh', 'release', 'download', rel, '-R', REPO, '-p', name, '-D', tmp], capture_output=True, text=True, timeout=300)
                    if r.returncode or not os.path.exists(os.path.join(tmp, name)):
                        raise RuntimeError(f'{rel}/{name}: ' + (r.stderr.strip()[:200] or 'not in the release'))
                    data = open(os.path.join(tmp, name), 'rb').read()
                if e.get('sha256') and hashlib.sha256(data).hexdigest() != e['sha256']:
                    raise ValueError('not the bytes the catalog names')
                with open(dest + '.part', 'wb') as f:
                    f.write(data)
                os.replace(dest + '.part', dest)
                got += 1
                break
            except Exception as x:  # noqa: BLE001
                if attempt == 2:
                    print(f'::warning::{sport} {table} {s}: {x}', file=sys.stderr)
                    bad += 1
                else:
                    time.sleep(3)
    print(f'{sport} {table}: {len(seasons)} seasons, {got} fetched, {bad} failed')
    return 1 if bad else 0


if __name__ == '__main__':
    if len(sys.argv) < 4:
        print(__doc__.strip().splitlines()[2].strip(), file=sys.stderr)
        sys.exit(2)
    sys.exit(main(*sys.argv[1:4], only=tuple(sys.argv[4:])))
