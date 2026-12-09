"""
ext_guard.py — before a history build is published, check it has not blanked a stat that the
published files have values for. Run from the repo root, after build_ext.py and before the commit:

    python3 pipeline/basketball/ext_guard.py [--public public] [--allow 2023-24:mhunt,...]

Compares each finished season's file in public/savant-ext/s/ with the same file at HEAD. A stat
that has a value for anyone at HEAD and for no one now is a failure (exit 1, one line per season
and stat), and so is a season file that is gone. The same-age pools are checked the same way: a
stat in a pool at HEAD must still be there. Fewer players with a value is not a failure (a
corrected table can do that); none at all is.

Why: on Dec 9 2026 a full history run (basketball-savant-ext.yml, seasons=all) rebuilt every
finished season with a build that does not make matchup difficulty or isolation targeting, and
published nine seasons with both blank (B84). build_ext.py now keeps what it cannot make
(ext_files.keep_published); this guard is the check that does not depend on that code being right.

To blank a stat on purpose, name each season and key in --allow (or EXT_GUARD_ALLOW).
"""
import argparse
import json
import os
import subprocess
import sys


def at_head(path):
    r = subprocess.run(["git", "show", f"HEAD:{path}"], capture_output=True, text=True)
    return json.loads(r.stdout) if r.returncode == 0 and r.stdout else None


def valued(doc, window="season"):
    """The keys anyone has a value for in this window."""
    keys, have = doc["keys"], set()
    for w in doc["players"].values():
        row = w.get(window)
        if row:
            have.update(keys[i] for i, c in enumerate(row) if c and c[0] is not None)
    return have


def at_head_listing(rel):
    r = subprocess.run(["git", "ls-tree", "--name-only", "HEAD", rel + "/"], capture_output=True, text=True)
    return [os.path.basename(p) for p in r.stdout.split()]


def problems(public, allow=(), head=at_head, live=None, listing=at_head_listing):
    allow = set(allow)
    out = []
    sdir = os.path.join(public, "savant-ext", "s")
    rel = os.path.relpath(sdir)
    names = sorted(set(listing(rel)) | set(os.listdir(sdir) if os.path.isdir(sdir) else []))
    for fn in names:
        season = fn[:-5]
        if not fn.endswith(".json") or season == live:
            continue
        before = head(os.path.join(rel, fn))
        if before is None:
            continue
        path = os.path.join(sdir, fn)
        if not os.path.exists(path):
            out.append(f"{season}: the season file is gone")
            continue
        now = json.load(open(path))
        for k in sorted(valued(before) - valued(now)):
            if f"{season}:{k}" not in allow:
                out.append(f"{season}: {k} had values for {sum(1 for w in before['players'].values() if w.get('season') and k in before['keys'] and (w['season'][before['keys'].index(k)] or [None])[0] is not None)} players and now has none")
    pdir = os.path.join(public, "savant-ext", "panels")
    prel = os.path.relpath(pdir)
    for fn in sorted(set(listing(prel)) | set(os.listdir(pdir) if os.path.isdir(pdir) else [])):
        season = fn[:-5]
        if not fn.endswith(".json") or season == live:
            continue
        before = head(os.path.join(prel, fn))
        path = os.path.join(pdir, fn)
        if before is None or not os.path.exists(path):
            continue
        fields = lambda d: {k for pan in d.get("players", {}).values() for k in pan}
        for k in sorted(fields(before) - fields(json.load(open(path)))):
            if f"{season}:{k}" not in allow:
                n = sum(1 for pan in before["players"].values() if k in pan)
                out.append(f"{season} panels: {k} was set for {n} players and now for none")
    apath = os.path.join(public, "savant-ext", "age", "index.json")
    before = head(os.path.relpath(apath))
    if before and os.path.exists(apath):
        now = json.load(open(apath))
        gone = sorted(set(before.get("keys") or []) - set(now.get("keys") or []))
        gone = [k for k in gone if f"age:{k}" not in allow]
        if gone:
            out.append(f"same-age pools: {', '.join(gone)} dropped from the pools")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--public", default="public")
    ap.add_argument("--allow", default=os.environ.get("EXT_GUARD_ALLOW", ""))
    ap.add_argument("--live", default=None, help="the season in progress (skipped: the nightly refresh owns it)")
    a = ap.parse_args()
    live = a.live
    if live is None:
        cur = os.path.join(a.public, "savant-current.json")
        live = ((json.load(open(cur)).get("seasons") or [None])[0]) if os.path.exists(cur) else None
    bad = problems(a.public, [x.strip() for x in a.allow.split(",") if x.strip()], live=live)
    for b in bad:
        print(f"::error::history build would blank a published stat: {b}")
    if bad:
        print(f"ext_guard: {len(bad)} problem(s); nothing published. To blank one on purpose: --allow season:key")
        return 1
    print("ext_guard: no published stat lost its values")
    return 0


if __name__ == "__main__":
    sys.exit(main())
