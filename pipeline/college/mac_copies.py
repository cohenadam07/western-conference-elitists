"""
mac_copies.py — every morning, the Mac's ESPN copies of the season in progress against the cloud's (Dec 2026).

The cloud writes every final's fingerprint to data/cbb-raw-manifest.json on main at each refresh
(cloud_cbb.py, copies.py); this compares the Mac's own (espn_cbb.manifest) with it. For each game where they
differ, ESPN is asked once:
  * ESPN's copy equals the cloud's: the Mac's is replaced (espn_cbb.keep, never with one that holds less);
  * it equals the Mac's: the cloud is told to ask again (the workflow, mode=once, refetch=<the ids>);
  * it equals neither: both.
A game that differs on two mornings running is the alarm: the run exits 1 naming it, and the Control Room's
cbb-copies goes red (mac_copies.sh). It runs at 7:17am ET, after the cloud's daily 5:29am ET rebuild, so the
two copies it compares were both taken that morning.

    python3 mac_copies.py MANIFEST.json [--dry]    --dry: compare and ask ESPN; change nothing, start nothing
State, between mornings: ~/Basketball-Savant/logs/cbb-copies.json (the ids that differed, and when).
"""
import concurrent.futures as cf
import datetime as dt
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import config as C  # noqa: E402
import copies as CP  # noqa: E402
import espn_cbb as E  # noqa: E402

STATE = os.path.expanduser("~/Basketball-Savant/logs/cbb-copies.json")
SITE = os.environ.get("SITE") or os.path.expanduser("~/western-conference-elitists")
WORKFLOW = "college-basketball-savant-cloud.yml"
MAX_ASK = 400            # ESPN requests a morning, at most (4 at a time)
SETTLE_DAYS = 2          # a game only one side holds counts once it is this old


def compare(season, cloud, mine, seen, today):
    """{gid: what} where the two copies differ: "differ", "Mac only" or "cloud only" (the last two only
    for games old enough that both sides should hold them)."""
    date = {e["id"]: e["date"] for e in E.finals(seen)}
    old = lambda g: g in date and (today - dt.date.fromisoformat(date[g])).days >= SETTLE_DAYS  # noqa: E731
    out = {g: "differ" for g in set(cloud) & set(mine) if cloud[g] != mine[g]}
    out.update({g: "Mac only" for g in set(mine) - set(cloud) if old(g)})
    out.update({g: "cloud only" for g in set(cloud) - set(mine) if old(g)})
    return out


def settle(season, diff, cloud, mine, dry, log=print):
    """Ask ESPN once for each differing game and act. Returns {gid: outcome} and the ids the cloud must
    ask again."""
    sd = E.season_dir(season)
    meta = CP.load_meta(sd)
    ids = sorted(diff)[:MAX_ASK]
    out, tell = {}, []
    with cf.ThreadPoolExecutor(4) as ex:
        got = dict(zip(ids, ex.map(E.summary, ids)))
    for g in ids:
        raw = got[g]
        if raw is None:
            out[g] = "ESPN failed"
            continue
        now, _ = CP.fingerprint(CP.loads(raw))
        p = E.raw_path(season, g)
        if now == cloud.get(g) and g in mine:
            out[g] = "Mac updated" if dry else E.keep(season, meta, g, raw, log)
            out[g] = "Mac updated" if out[g] == "changed" else out[g]
        elif now == cloud.get(g):                         # the Mac lacks it
            if not dry:
                E._write(p, raw)
                CP.record(meta, g, CP.loads(raw), p)
            out[g] = "Mac fetched"
        elif now == mine.get(g):
            out[g] = "cloud asked again"
            tell.append(g)
        else:
            if g in mine and not dry:
                E.keep(season, meta, g, raw, log)
            elif not dry:
                E._write(p, raw)
                CP.record(meta, g, CP.loads(raw), p)
            out[g] = "neither: both asked again"
            tell.append(g)
    if not dry:
        CP.save_meta(sd, meta)
    return out, tell


def main():
    path, dry = sys.argv[1], "--dry" in sys.argv[2:]
    season = C.CURRENT
    doc = json.load(open(path))
    if doc.get("season") != season:
        print(f"the cloud's manifest is for {doc.get('season')}, not {season}: nothing compared")
        return 0
    cloud = doc["games"]
    seen = json.load(open(os.path.join(E.ROOT, season, "days.json")))
    mine = E.manifest(season, seen)
    today = dt.datetime.now(E._ET).date() if E._ET else dt.date.today()
    diff = compare(season, cloud, mine, seen, today)
    print(f"{season}: {len(mine)} finals here, {len(cloud)} in the cloud's manifest (written {doc.get('generated')}); {len(diff)} differ")
    out, tell = settle(season, diff, cloud, mine, dry) if diff else ({}, [])
    counts = {}
    for v in out.values():
        counts[v] = counts.get(v, 0) + 1
    if out:
        print("  " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    if tell and not dry:
        r = subprocess.run(["gh", "workflow", "run", WORKFLOW, "--ref", "main", "-f", "mode=once", "-f", "refetch=" + " ".join(tell)],
                           cwd=SITE, capture_output=True, text=True)
        print(f"  cloud asked to fetch {len(tell)} again" if r.returncode == 0 else f"  dispatch failed: {r.stderr.strip()[:200]}")
        if r.returncode:
            return 1
    elif tell:
        print(f"  dry run: would ask the cloud to fetch {len(tell)} again: {' '.join(tell[:20])}")
    # the alarm: a game that differed yesterday morning as well
    prev = {}
    try:
        prev = json.load(open(STATE))
    except (OSError, ValueError):
        pass
    now = dt.datetime.now(dt.timezone.utc)
    recent = prev.get("at") and now - dt.datetime.fromisoformat(prev["at"]) < dt.timedelta(hours=36)
    again = sorted(set(diff) & set(prev.get("differ", []))) if recent else []
    if not dry:
        os.makedirs(os.path.dirname(STATE), exist_ok=True)
        json.dump({"at": now.isoformat(timespec="seconds"), "season": season, "differ": sorted(diff), "outcomes": out}, open(STATE, "w"), indent=1)
    if again:
        print(f"copies differ two mornings running: {len(again)} game(s): {' '.join(again[:15])}")
        return 1
    print("copies agree" if not diff else "differences handled; none from yesterday")
    return 0


if __name__ == "__main__":
    sys.exit(main())
