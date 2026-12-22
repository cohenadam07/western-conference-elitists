"""
determinism.py — one season built twice under different hash seeds must publish byte-identical files.

Python gives every process its own hash seed for strings (PYTHONHASHSEED), so a set or a dict of player ids
iterated where its order decides something (which of two equally likely men a repair moves, the order of a
list written out) gives different files from one run to the next with the same inputs. PR #61's lineup
repair did (Dec 3 2026): one game a season came out differently by seed. This builds a season twice from the
same inputs and compares every published file byte for byte.

    python3 determinism.py SEASON [--seeds A B] [--parallel] [--work DIR] [--keep]

Each build runs season.py (into its own rebuilt/SEASON) and then build.py --merge SEASON (into its own copy of
the committed public/cbb, `git archive HEAD`), with one --generated stamp for both. Its home is COLLEGE_HOME
with rebuilt/SEASON and tmp-teams of its own (the only things season.py and build.py write there) and every
other entry linked, read only. Scope: season.py and build.py. The steps a refresh runs between them
(identity, ratings, positions, RAPM) write into COLLEGE_HOME, so they are not run here: both builds read
what the real run left. Everything is written in a new folder of its own (inside --work, or the system's
temporary folder), removed afterwards unless --keep.

Exit 0: identical. 4: the builds differ (the files are listed). 1: a build failed.
Run by cloud_run.sh's gate for the season in progress, and by full_build.sh.
"""
import argparse
import filecmp
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
STAMP = "2000-01-01T00:00:00+00:00"   # the same --generated for both builds: only the hash seed differs
DIFFERS, FAILED = 4, 1


def home_copy(real, dst, season):
    """A home whose rebuilt/<season> and tmp-teams are its own; everything else links to the real one."""
    os.makedirs(os.path.join(dst, "rebuilt"))
    for name in sorted(os.listdir(real)):
        src = os.path.join(real, name)
        if name == "rebuilt":
            for s in sorted(os.listdir(src)):
                if s != season:
                    os.symlink(os.path.join(src, s), os.path.join(dst, "rebuilt", s))
        elif name == "tmp-teams":
            shutil.copytree(src, os.path.join(dst, name))
        else:
            os.symlink(src, os.path.join(dst, name))


def public_copy(dst):
    """The committed public/cbb (HEAD), as the build starts from it."""
    os.makedirs(dst)
    arc = subprocess.run(["git", "-C", REPO, "archive", "HEAD", "public/cbb"], capture_output=True, check=True).stdout
    subprocess.run(["tar", "-x", "-C", dst], input=arc, check=True)


def build(season, seed, home, public, log):
    """season.py then build.py --merge, as the refresh runs them, under one hash seed. Returns the Popen chain's
    exit code and its log path."""
    import config as C  # noqa: E402  (only for the season list build.py --merge is given)
    env = dict(os.environ, COLLEGE_HOME=home, PYTHONHASHSEED=str(seed))
    py = [sys.executable, "-W", "ignore"]
    script = (f"{' '.join(py)} season.py {season} && "
              f"{' '.join(py)} build.py --public {public} --generated {STAMP} --merge {season} {' '.join(C.SEASONS)}")
    fh = open(log, "w")
    return subprocess.Popen(["bash", "-c", script], cwd=HERE, env=env, stdout=fh, stderr=subprocess.STDOUT), fh


def tree(root):
    out = {}
    for d, _, files in os.walk(root):
        for f in files:
            p = os.path.join(d, f)
            out[os.path.relpath(p, root)] = p
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("season")
    ap.add_argument("--seeds", nargs=2, type=int, default=[1, 2])
    ap.add_argument("--parallel", action="store_true", help="both builds at once (the cloud); the Mac runs them one after the other")
    ap.add_argument("--work", default=None)
    ap.add_argument("--keep", action="store_true")
    a = ap.parse_args()
    sys.path.insert(0, HERE)
    import cbbd_client as CC  # noqa: E402
    t0 = time.time()
    if a.work:
        os.makedirs(a.work, exist_ok=True)
    work = tempfile.mkdtemp(prefix="cbb-determinism-", dir=a.work)   # always a fresh folder of its own: only it is removed
    runs = []
    try:
        for seed in a.seeds:
            h, p = os.path.join(work, f"home-{seed}"), os.path.join(work, f"public-{seed}")
            home_copy(CC.HOME, h, a.season)
            public_copy(p)
            runs.append((seed, h, os.path.join(p, "public"), os.path.join(work, f"build-{seed}.log")))
        procs = []
        for seed, h, p, log in runs:
            procs.append(build(a.season, seed, h, p, log))
            if not a.parallel:
                procs[-1][0].wait()
        bad = []
        for (seed, _, _, log), (pr, fh) in zip(runs, procs):
            pr.wait()
            fh.close()
            if pr.returncode != 0:
                bad.append(seed)
                print(f"build under PYTHONHASHSEED={seed} failed ({pr.returncode}); the end of its log:")
                print("".join(open(log).readlines()[-8:]))
        if bad:
            print(f"DETERMINISM FAILED TO RUN ({a.season})")
            return FAILED
        ta, tb = tree(os.path.join(runs[0][2], "cbb")), tree(os.path.join(runs[1][2], "cbb"))
        only = sorted(set(ta) ^ set(tb))
        differ = sorted(k for k in set(ta) & set(tb) if not filecmp.cmp(ta[k], tb[k], shallow=False))
        print(f"{a.season}: {len(ta)} published files under PYTHONHASHSEED={a.seeds[0]} and {len(tb)} under {a.seeds[1]}; "
              f"{len(differ)} differ, {len(only)} in one build only ({time.time() - t0:.0f}s)")
        for k in (only + differ)[:30]:
            print("  ", k)
        if only or differ:
            print(f"DETERMINISM FAIL ({a.season}): the same inputs gave different files under two hash seeds")
            return DIFFERS
        print(f"DETERMINISM PASS ({a.season})")
        return 0
    finally:
        if not a.keep:
            shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
