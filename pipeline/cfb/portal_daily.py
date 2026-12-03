"""The bowl portal rule's list, once a day from Dec 1 to the title game (Adam, Dec 2 2026).

    python -m pipeline.cfb.portal_daily pull      # one CFBD call (counted in the ledger), then derive
    python -m pipeline.cfb.portal_daily derive    # rebuild portal.json from the cached CFBD file, no call
    python -m pipeline.cfb.portal_daily show      # what the current list holds and how old it is

Run on the Mac by pipeline/cfb/portal_daily.sh (launchd com.wcehoops.cfb-portal, 4:12am ET). The CFBD response stays in the
Mac's cache (raw/cfbd/player_portal__year-<season+1>.json), outside git like every CFBD row. What leaves the Mac is
portal.json, three facts per man this site already holds or derives: his ESPN id, his team's ESPN id, and the date
he entered the portal. No name, no destination, nothing else of CFBD's. The script force-pushes it as one parentless
commit to the data branch cfb-portal (no package.json, so Vercel skips it), and the cloud refresh fetches it into
$CFB_HOME/portal.json (cloud_run.sh). avail_live._portal_live reads it from there on both machines; a missed day
means the last list is used, and the rule says how old it is.
"""
import sys
import json
import pandas as pd
from .paths import RAW, WORK, HOME
from . import config as C
from . import cfbd

PORTAL = HOME / "portal.json"


def _nm(s):
    from .avail_live import _nm as f
    return f(s)


def window(today=None):
    """Dec 1 of the season through the national title game (its ET date), from the season's schedule.
    Before the title game is on the schedule, through Jan 31."""
    y = C.CURRENT
    t = (today or pd.Timestamp.now(tz="America/New_York")).date()
    start = pd.Timestamp(f"{y}-12-01").date()
    end = pd.Timestamp(f"{y + 1}-01-31").date()
    g = pd.read_parquet(WORK / "games.parquet", columns=["season", "season_type", "date"])
    post = g[(g.season == y) & (g.season_type == 3)]
    if len(post):
        end = pd.Timestamp(post.date.max()).tz_convert("America/New_York").date()
    return start <= t <= end, start, end


def derive(pulled=None):
    """portal.json from the cached CFBD file: every entry whose school is an FBS team this season and whose name
    matches exactly one man on that team's ESPN roster."""
    y = C.CURRENT
    f = RAW / "cfbd" / f"player_portal__year-{y + 1}.json"
    if not f.exists():
        print(f"no {f.name} yet: nothing to derive")
        return None
    pj = json.loads(f.read_text())
    g = pd.read_parquet(WORK / "games.parquet", columns=["season", "home", "away", "home_team", "away_team"])
    g = g[g.season == y]
    tname = dict(zip(g.home, g.home_team)) | dict(zip(g.away, g.away_team))
    ro = pd.read_parquet(RAW / "espn_cfb_rosters" / f"cfb_rosters_{y}.parquet", columns=["team_id", "athlete_id", "athlete_display_name"])
    fbs = set(pd.to_numeric(ro.team_id, errors="coerce").dropna().astype(int))
    teams = set(tname)                 # every school on the schedule, so "Miami" can tell itself from "Miami (OH)"
    idx = {}
    for t, a, n in zip(ro.team_id, ro.athlete_id, ro.athlete_display_name):
        try:
            idx.setdefault((int(t), _nm(n)), set()).add(int(a))
        except (TypeError, ValueError):
            pass
    rows, other_school, unmatched = [], 0, 0
    for e in pj:
        org = e.get("origin") or ""
        cand = [t for t in teams if str(tname.get(t, "")).startswith(org + " ")]
        if len(cand) > 1:          # "Miami" also opens "Miami (OH)": the plain location wins
            cand = [t for t in cand if not str(tname[t])[len(org) + 1:].startswith("(")]
        if len(cand) != 1:
            other_school += 1
            continue
        t = cand[0]
        if t not in fbs:               # an FCS opponent: not on the FBS rosters this site keeps
            other_school += 1
            continue
        ids = idx.get((t, _nm(f"{e.get('firstName', '')} {e.get('lastName', '')}")), set())
        if len(ids) != 1 or not e.get("transferDate"):
            unmatched += 1
            continue
        rows.append([next(iter(ids)), int(t), str(pd.Timestamp(e["transferDate"]).date())])
    rows = sorted({tuple(r) for r in rows})
    if pulled is None:
        led = cfbd._ledger()
        mine = [r for r in led.get("log", []) if len(r) > 2 and r[2] == "portal-daily"]
        pulled = mine[-1][0] if mine else pd.Timestamp(f.stat().st_mtime, unit="s", tz="UTC").isoformat(timespec="seconds")
    out = {"season": y, "pulled": pulled,
           "about": "Men on FBS rosters who have entered the transfer portal: ESPN athlete id, ESPN team id, date "
                    "entered. Derived on the Mac from CollegeFootballData's portal list; none of its rows are kept here.",
           "rows": [list(r) for r in rows]}
    tmp = PORTAL.with_suffix(".tmp")
    tmp.write_text(json.dumps(out, separators=(",", ":")))
    tmp.replace(PORTAL)
    print(f"portal.json: {len(rows)} men on FBS rosters (pulled {pulled[:16]} UTC); "
          f"{other_school} entries from other schools (FCS and below), {unmatched} FBS entries not matched to exactly one man")
    return out


def pull():
    ok, start, end = window()
    if not ok:
        print(f"outside the bowl window ({start:%b %-d} to the title game, {end:%b %-d}): nothing to do")
        return 0
    y = C.CURRENT
    try:
        d = cfbd.get("/player/portal", fresh=True, job="portal-daily", year=y + 1)
        led = cfbd._ledger()
        print(f"CFBD /player/portal {y + 1}: {len(d)} entries | meter left {led['meter_left']} | "
              f"this job's calls {led['jobs']['portal-daily']['calls']} of {cfbd.JOBS['portal-daily']}")
    except cfbd.BudgetExhausted as e:
        print(f"no call: {e}; deriving from the cached list")
    except RuntimeError as e:
        print(f"pull failed: {e}; the last list stands")
        return 1
    derive()
    return 0


def age(today=None):
    """(the list, its age in whole days) or (None, None)."""
    if not PORTAL.exists():
        return None, None
    d = json.loads(PORTAL.read_text())
    t = (today or pd.Timestamp.now(tz="UTC"))
    return d, (t.normalize() - pd.Timestamp(d["pulled"]).tz_convert("UTC").normalize()).days


def show():
    d, a = age()
    if d is None:
        print("no portal.json")
        return
    print(f"season {d['season']}, pulled {d['pulled']} ({a} days old), {len(d['rows'])} men")


if __name__ == "__main__":
    sys.exit({"pull": pull, "derive": lambda: derive() and 0, "show": show}[sys.argv[1]]() or 0)
