"""Rebuild a Data Room index (catalog.json.gz or parquet.json.gz) when two refreshes both changed it.

    python3 pipeline/dataroom/merge3.py BASE MAIN MINE -o OUT

The three are the file as it was when this run's commit was made (BASE), as main has it now (MAIN) and as
this run wrote it (MINE): in a rebase, git's index stages 1, 2 and 3. The rows are merged, not the bytes:
every key either side left as it was takes the other side's value, recursively, so a refresh of NBA tables
and a refresh of CBB tables that both rewrote the catalog keep both sets of rows. Where both sides changed
the same value differently, nothing is guessed: the script exits 1, the push is abandoned and the live site
and Data Room keep the version main already has (Dec 4 2026: two refreshes both writing catalog.json.gz
had a rebase stop on a binary conflict, which failed the run after its files were already live).

A missing BASE (the file is new on both sides) is an empty object. The output is gzipped JSON in the same
compact form both writers use (catalog.py, parquet.mjs writeManifest).
"""
import gzip
import json
import sys

_GONE = object()


class Conflict(Exception):
    pass


def merge(base, main, mine, path='$'):
    if main == mine:
        return main
    if mine == base:
        return main
    if main == base:
        return mine
    if isinstance(base, dict) and isinstance(main, dict) and isinstance(mine, dict):
        out = {}
        # mine's key order first (the order its writer chose), then keys only main has
        for k in list(mine) + [k for k in main if k not in mine]:
            v = merge(base.get(k, _GONE), main.get(k, _GONE), mine.get(k, _GONE), f'{path}.{k}')
            if v is not _GONE:
                out[k] = v
        return out
    if base is _GONE and isinstance(main, dict) and isinstance(mine, dict):
        return merge({}, main, mine, path)
    raise Conflict(path)


def load(p):
    if not p or p == '-':
        return {}
    with open(p, 'rb') as f:
        raw = f.read()
    if not raw:
        return {}
    return json.loads(gzip.decompress(raw) if raw[:2] == b'\x1f\x8b' else raw)


def main(argv):
    if '-o' not in argv or len(argv) < 5:
        print(__doc__.strip().splitlines()[2].strip(), file=sys.stderr)
        return 2
    i = argv.index('-o')
    out = argv[i + 1]
    base, main_, mine = (load(p) for p in argv[:i][:3])
    try:
        merged = merge(base, main_, mine)
    except Conflict as e:
        print(f'merge3: both sides changed {e.args[0]} differently', file=sys.stderr)
        return 1
    data = json.dumps(merged, separators=(',', ':'), ensure_ascii=False).encode()
    with open(out, 'wb') as f:
        f.write(gzip.compress(data, compresslevel=9, mtime=0))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
