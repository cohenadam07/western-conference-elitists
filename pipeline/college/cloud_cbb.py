"""
cloud_cbb.py — one refresh of the season in progress (GitHub Actions; the Mac for rung 2).

    python3 cloud_cbb.py check <site>       exit 10 if a new final has settled, 0 if not
    python3 cloud_cbb.py refresh <site>     pull, rebuild, merge into public/cbb, write the heartbeat
    python3 cloud_cbb.py pending <site>     exit 10 while today's slate has games in play
    python3 cloud_cbb.py overdue <site>     exit 3 while any final's re-fetch is overdue (the publish gate)
    python3 cloud_cbb.py bundle <dir>       the finished seasons' working files, for cbb-bundles
    python3 cloud_cbb.py ages <dir>         the Mac's weekly ages for the season in progress

The ladder, §2. Rung 1 is ESPN from here. A 403 or a timeout counts one failed run in the heartbeat;
at two in a row `espn_cloud_blocked` is set and the run reads the raw files the Mac pushed to the
cbb-data branch (rung 2). If those stop too, CBBD (rung 3), then NCAA.com (rung 4). The heartbeat
records where each game came from, play-by-play coverage, the clean-lineup and coordinate rates, the
CBBD calls this month and the day's NCAA-vs-ESPN count, and the freshness alarm reads it.

The raw copies (Dec 2026): each refresh asks ESPN again for the finals the re-fetch rule says are due
(espn_cbb.due: under a week old every run, unfinished ones daily, the rest weekly; CBB_REFETCH names more),
and writes every final's fingerprint to data/cbb-raw-manifest.json (MANIFEST: hashes only, no raw), which
the Mac compares with its own copies every morning (mac_copies.py). While any re-fetch is overdue
(espn_cbb.overdue) the run does not publish (cloud_run.sh audit_gate).
"""
import datetime as dt
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cbbd_client as CC  # noqa: E402
import config as C  # noqa: E402
import confrec as CR  # noqa: E402
import espn_cbb as E  # noqa: E402

SEASON = os.environ.get("CBB_SEASON") or C.CURRENT
SETTLE_MINUTES = 20
BEAT = "data/cbb-refresh.json"
MANIFEST = "data/cbb-raw-manifest.json"


def beat(site):
    try:
        return json.load(open(os.path.join(site, BEAT)))
    except (OSError, ValueError):
        return {}


def game_day():
    from zoneinfo import ZoneInfo
    return (dt.datetime.now(ZoneInfo("America/New_York")) - dt.timedelta(hours=6)).date()


def check(site):
    have = set(map(str, beat(site).get("games", [])))
    seen = E.sweep(SEASON)
    new = [e for e in E.finals(seen) if e["id"] not in have]
    if not new:
        print(f"{len(E.finals(seen))} finals, all published")
        return 0
    now = dt.datetime.now(dt.timezone.utc)
    ready = [e for e in new if not e.get("start") or now - dt.datetime.fromisoformat(e["start"].replace("Z", "+00:00")) > dt.timedelta(hours=2, minutes=30 + SETTLE_MINUTES)]
    print(f"{len(new)} new final(s), {len(ready)} settled")
    return 10 if ready else 0


def pending(site):
    have = set(map(str, beat(site).get("games", [])))
    left = []
    for e in E.sweep(SEASON).get(game_day().isoformat(), []):
        if e["status"] in ("STATUS_POSTPONED", "STATUS_CANCELED", "STATUS_SUSPENDED"):
            continue
        if e["status"] != E.FINAL or e["id"] not in have:
            left.append(e["id"])
    print(f"{len(left)} game(s) of today's slate not yet published")
    return 10 if left else 0


def overdue(site):
    """The publish gate's first question: is every final's copy as fresh as the rule requires?"""
    p = os.path.join(E.ROOT, SEASON, "days.json")
    if not os.path.exists(p):
        print("no days.json here: nothing to judge")
        return 0
    late = E.overdue(SEASON, json.load(open(p)))
    if not late:
        print("every final's copy is within its re-fetch window")
        return 0
    for g, why, h in late[:20]:
        print(f"  {g}: {why}, {h} h since it was fetched" if why != "asked for" else f"  {g}: asked for {h} h ago, not fetched since")
    print(f"{len(late)} final(s) overdue for a re-fetch from ESPN: {' '.join(g for g, _, _ in late[:12])}")
    return 3


def run(*a):
    r = subprocess.run([sys.executable, "-W", "ignore"] + list(a), cwd=HERE)
    if r.returncode:
        raise SystemExit(f"step failed: {' '.join(a)}")


LOST_OK = 3      # ESPN now and then drops a game or gives it a new id


def lost(b, finals):
    """Games the site already shows that this copy of the season does not have."""
    have = {str(e["id"]) for e in finals}
    return sorted(g for g in map(str, b.get("games") or []) if g not in have)


def keep_games(b, finals):
    """A refresh may not take games off the site. Dec 29 2026: a Mac copy missing three days (151 games) passed every
    other gate, because each of them judges only the games it is given."""
    if b.get("season") != SEASON:
        return
    gone = lost(b, finals)
    if gone:
        print(f"::warning::{len(gone)} published game(s) not in this copy: {' '.join(gone[:12])}")
    if len(gone) > LOST_OK:
        raise SystemExit(f"stopped: this copy lacks {len(gone)} games the site already shows")


def refresh(site):
    b = beat(site)
    source, fails = "espn-cloud", int(b.get("espn_fails") or 0)
    try:
        seen = E.sweep(SEASON)
        keep_games(b, E.finals(seen))
        # finals already held are asked again by the rule (espn_cbb.due), and any named in CBB_REFETCH
        E.pull_summaries(SEASON, seen, wanted=(os.environ.get("CBB_REFETCH") or "").replace(",", " ").split())
        E.write_manifest(os.path.join(site, MANIFEST), SEASON, E.manifest(SEASON, seen))
        CR.refresh(SEASON)           # ESPN's standings, for the conference records (B319); a failure keeps the last copy
        fails = 0
    except Exception as ex:  # noqa
        fails += 1
        print(f"::warning::ESPN failed from the cloud ({type(ex).__name__}); {fails} in a row")
        if fails < 2:
            write_beat(site, b, source, fails, None)
            return
        source = "cbb-data" if use_mac_branch() else "cbbd"
    subprocess.run([sys.executable, "torvik.py", SEASON], cwd=HERE)   # weekly at most; a failure keeps the last copy
    run("season.py", SEASON)
    run("identity.py", SEASON)
    run("heads.py", SEASON)
    run("ratings.py", "build", SEASON)
    run("bpi_pull.py", SEASON)
    subprocess.run([sys.executable, "-W", "ignore", "ap_poll.py", SEASON], cwd=HERE)   # daily at most; a failure keeps the last copy
    if dt.date.today().month in (12, 1, 2, 3, 4):
        subprocess.run([sys.executable, "-W", "ignore", "netrank.py", SEASON], cwd=HERE)
    run("positions.py", SEASON)
    run("rapm.py", "build", SEASON)
    run("build.py", "--public", os.path.join(site, "public"), "--merge", SEASON, *C.SEASONS)
    write_beat(site, b, source, fails, E.finals(json.load(open(os.path.join(E.ROOT, SEASON, "days.json")))))


def use_mac_branch():
    """Rung 2: raw files the Mac pushed, unpacked into the cache by cloud_run.sh."""
    return os.path.isdir(os.path.join(E.ROOT, SEASON, "from-mac"))


def write_beat(site, b, source, fails, finals):
    g = {}
    p = os.path.join(CC.HOME, "rebuilt", SEASON, "gates.json")
    if os.path.exists(p):
        g = json.load(open(p))
    now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    count = None
    try:
        import fallback as F
        count = F.count((dt.date.today() - dt.timedelta(1)).isoformat())
    except Exception:  # noqa
        pass
    doc = {"last_ok": now if finals is not None else b.get("last_ok"), "last_try": now, "season": SEASON, "source": source, "espn_fails": fails, "espn_cloud_blocked": fails >= 2,
           "games": sorted(e["id"] for e in finals) if finals is not None else b.get("games", []), "pbp_rate": g.get("pbp_rate"), "lineup_rate": g.get("lineup_ok_rate_of_d1"), "coord_rate": g.get("coord_rate"),
           "cbbd_calls_month": CC.calls_this_month(), "ncaa_count": count}
    os.makedirs(os.path.join(site, "data"), exist_ok=True)
    json.dump(doc, open(os.path.join(site, BEAT), "w"), indent=1)
    print(json.dumps({k: v for k, v in doc.items() if k != "games"}))


def bundle(out):
    """What the cloud needs to merge a night: derived files only. No CBBD row, no birthdate, no raw.
    Only from tables that pass the on/off audit (audit_onoff.py, every season with lineup tables here):
    otherwise nothing is written and the exit is 3, so there is no bundle to push."""
    import shutil
    if subprocess.run([sys.executable, "-W", "ignore", os.path.join(HERE, "audit_onoff.py")]).returncode != 0:
        print("bundle not written: these tables fail the on/off audit (npm run check:audit-cbb-onoff)")
        return 3
    os.makedirs(out, exist_ok=True)
    for s in C.SEASONS:
        if s == C.CURRENT:
            continue
        d = os.path.join(out, "rebuilt", s)
        os.makedirs(d, exist_ok=True)
        for f in ("stints.json.gz", "side-stints.json.gz", "gates.json"):
            p = os.path.join(CC.HOME, "rebuilt", s, f)
            if os.path.exists(p):
                shutil.copy(p, d)
    for sub in ("ratings", "impact", "positions"):
        src = os.path.join(CC.HOME, sub)
        if os.path.isdir(src):
            shutil.copytree(src, os.path.join(out, sub), dirs_exist_ok=True)
    # identity: ages only. This branch is public; recruiting rows and birthdates stay on the Mac.
    os.makedirs(os.path.join(out, "identity"), exist_ok=True)
    for s in C.SEASONS:
        p = os.path.join(CC.HOME, "identity", f"{s}.json")
        if s != C.CURRENT and os.path.exists(p):
            json.dump({e: {"age": v.get("age")} for e, v in json.load(open(p)).items()}, open(os.path.join(out, "identity", f"{s}.json"), "w"), separators=(",", ":"))
    for f in ("settle.json", "adjust-test.json", "heads.json"):
        p = os.path.join(CC.HOME, f)
        if os.path.exists(p):
            shutil.copy(p, out)
    print("bundle", out)


def ages_failure(season, matched, players):
    """The red line for a refused ages push, in words that say which case it is. When T-Rank simply has no
    birthdates yet for the season, the line says "waiting on", and mac_pull.sh reports it to the Control Room as a
    warning (amber, Dec 2026, Adam's approval in reply 18); any other refusal stays red. Either way nothing is
    pushed: cbb-bundles keeps the ages it has, so no published age is blanked, and players without one stay blank
    and labelled."""
    p = os.path.join(CC.HOME, "torvik", f"{season}.json")
    rows = json.load(open(p)) if os.path.exists(p) else []
    with_dob = sum(1 for r in rows if len(r) > 2 and r[-1])
    if not with_dob:
        return (f"ages push failed: waiting on T-Rank birthdates (none listed for {season} yet); {players - matched:,} of "
                f"{players:,} players without an age; cbb-bundles keeps its last ages")
    return (f"ages push failed: {matched:,} ages of {players:,} players, under half; cbb-bundles keeps its last ages, "
            "so none already published is blanked")


def ages(out):
    """The Mac's weekly step: this season's ages, from T-Rank and the players ESPN has now. Ages only."""
    import identity as I
    import torvik as T
    T.fetch([SEASON])
    d = json.load(open(os.path.join(CC.HOME, "rebuilt", SEASON, "ids.json")))
    pg = __import__("pandas").read_pickle(os.path.join(CC.HOME, "rebuilt", SEASON, "pg.pkl"))
    main = pg.groupby(["eid", "team"])["min"].sum().reset_index().sort_values("min", ascending=False).drop_duplicates("eid").set_index("eid")["team"].to_dict()
    players = {e: {"name": d["names"].get(e, ""), "team": t} for e, t in main.items()}
    dob, _ = I.match_torvik(SEASON, players)
    res = {e: I.age_on_feb1(v, SEASON) for e, v in dob.items()}
    res = {e: a for e, a in res.items() if a is not None and 16 <= a <= 27}
    # B53 (Dec 2026): an ages file covering almost no one was pushed over the good one (2026-27: {}).
    # A normal week matches ~97% (2024-25 4,977 of 5,124; 2025-26 4,888 of 5,023). Under half: refuse,
    # cbb-bundles keeps its last ages, and mac_pull.sh stops before the push: red, or amber when T-Rank simply has
    # no birthdates yet (ages_failure says which).
    if len(res) < 0.5 * len(players):
        print(ages_failure(SEASON, len(res), len(players)))
        return 1
    os.makedirs(out, exist_ok=True)
    json.dump(res, open(os.path.join(out, f"ages-{SEASON}.json"), "w"), separators=(",", ":"))
    print(len(res), "ages of", len(players))


if __name__ == "__main__":
    # Line by line: under Actions stdout is a pipe, and block buffering held this process's own lines
    # (the sweep, the summaries) back until exit, so the log showed them after the build they precede.
    sys.stdout.reconfigure(line_buffering=True)
    cmd, arg = sys.argv[1], os.path.abspath(sys.argv[2])
    sys.exit({"check": check, "pending": pending, "refresh": refresh, "overdue": overdue, "bundle": bundle, "ages": ages}[cmd](arg))
