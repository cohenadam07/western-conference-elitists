"""cloud_intl.py — one refresh of the seasons in progress (GitHub Actions). Step 13.

    python3 cloud_intl.py check <site>       exit 10 if a new final has settled, 0 if not
    python3 cloud_intl.py pending <site>     exit 10 while today has games not yet final
    python3 cloud_intl.py refresh <site>     pull, rebuild, merge into public/intl, write the heartbeat
    python3 cloud_intl.py bundle <dir>       the Mac's working files the cloud needs (WCE-derived only)

The seasons in progress are every published league's seasons for CURRENT_YEAR; Next Gen's tournaments
are irregular, so each run re-reads the competition's season list. Raw files live only in the Actions
cache (.intl-raw, the season in progress), the way CBB does; the finished seasons come from the
intl-bundles branch (the Mac's full build: models, links, positions and the stints and player-game rows
RAPM's pools need — derived numbers, never raw play-by-play, shot rows or birthdates).

Heartbeat: data/intl-refresh.json {last_ok, games, through, per league, rate stats}.
"""
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from intl import config as C  # noqa: E402
from intl import crosswalk as CW  # noqa: E402
from intl import identity as ID  # noqa: E402
from intl import leagues as L  # noqa: E402
from intl import net  # noqa: E402
from intl import season as SZ  # noqa: E402
from intl.sources import aba  # noqa: E402
from intl.sources import euroleague as el  # noqa: E402

BEAT = "data/intl-refresh.json"
SETTLE_MINUTES = 20
GAME_HOURS = 2.25
RETRY_HOURS = 5


def beat(site):
    try:
        return json.load(open(os.path.join(site, BEAT)))
    except (OSError, ValueError):
        return {}


SOURCES = {"euroleague": el, "aba": aba}
DOWN = {}                      # {adapter: why} for a source that refused or failed tonight: its league waits


def current():
    """[(league, label, comp, code)] for the seasons in progress (refreshing the season lists). A league that is not
    published is not asked for: the ABA League's nightly run is written and stays off until leagues.py publishes it."""
    out = []
    for l in L.published():
        src = SOURCES.get(l["adapter"])
        if src is None or l["adapter"] in DOWN:
            continue
        if src is el:
            el.seasons(l["competition"], refresh=True)
        elif not robots(l["adapter"], src):
            continue
        lbl = L.label(C.CURRENT_YEAR)
        for code in src.season_codes(l["competition"], C.CURRENT_YEAR):
            out.append((l["key"], lbl, l["competition"], code))
    return out


_asked = {}


def robots(name, src):
    """A source with rules of its own is asked once a run whether they still let us in. A no, or no answer, leaves that
    league as it is tonight, says so, and never stops the others."""
    if name not in _asked:
        try:
            src.check_robots()
            _asked[name] = True
        except (RuntimeError, OSError) as e:
            _asked[name] = False
            down(name, e)
    return _asked[name]


def down(name, e):
    DOWN[name] = str(e)[:200]
    print(f"::warning::{name}: {DOWN[name]}; its league keeps last night's numbers")


def rows_of(lg, comp, code, refresh=False):
    """A season's game list. The EuroLeague engine's failures stop the run, as before; another source's do not."""
    name = L.LEAGUES[lg]["adapter"]
    if SOURCES[name] is el:
        return el.games(comp, code, refresh=refresh)
    try:
        return SOURCES[name].games(comp, code, refresh=refresh)
    except (RuntimeError, OSError) as e:
        down(name, e)
        return []


def finals():
    """{gid: utcDate} of played games in the seasons in progress, game lists refreshed."""
    out, upcoming = {}, []
    now = dt.datetime.now(dt.timezone.utc)
    for lg, lbl, comp, code in current():
        for g in rows_of(lg, comp, code, refresh=True):
            t = g.get("utcDate")
            start = dt.datetime.fromisoformat(t.replace("Z", "+00:00")) if t else None
            if g.get("played"):
                out[gid(lg, code, g)] = start
            elif start and start.date() <= now.date():
                upcoming.append(start)
    return out, upcoming


def gid(lg, code, g):
    """The game's id as its adapter's normalize() writes it: 'E2026_5', 'ABA26_5'."""
    return f"{'' if SOURCES[L.LEAGUES[lg]['adapter']] is el else L.LEAGUES[lg]['competition']}{code}_{g['gameCode']}"


def of(g, names):
    """Is this game id from a league of one of these adapters? The EuroLeague engine's never wait, so they are not asked."""
    return any(l["adapter"] in names and SOURCES.get(l["adapter"]) not in (None, el) and re.match(rf"{l['competition']}\d+_", g)
               for l in L.LEAGUES.values())


def check(site):
    b = beat(site)
    have = set(b.get("games", []))
    done, _ = finals()
    now = dt.datetime.now(dt.timezone.utc)
    new = [g for g in done if g not in have]
    # a league that had to wait at the last refresh is tried again hours later, not at every look of tonight's watcher
    if b.get("down") and now - dt.datetime.fromisoformat(b["last_ok"]) < dt.timedelta(hours=RETRY_HOURS):
        new = [g for g in new if not of(g, b["down"])]
    ready = [g for g in new if not done[g] or now - done[g] > dt.timedelta(hours=GAME_HOURS, minutes=SETTLE_MINUTES)]
    print(f"{len(done)} finals, {len(new)} new, {len(ready)} settled")
    return 10 if ready else 0


def pending(site):
    _, upcoming = finals()
    print(f"{len(upcoming)} of today's games not final")
    return 10 if upcoming else 0


def refresh(site):
    t0 = time.time()
    cur = current()
    pairs = sorted({(lg, lbl) for lg, lbl, _, _ in cur})
    failed = set()
    for lg, lbl, comp, code in cur:
        src = SOURCES[L.LEAGUES[lg]["adapter"]]
        games = rows_of(lg, comp, code, refresh=True)
        if src is el:
            el.people(comp, code, refresh=True)
        for g in games:
            if L.LEAGUES[lg]["adapter"] in DOWN:
                break
            if g.get("played"):
                # the last three days' games are fetched again: the league corrects box scores
                start = g.get("utcDate") or ""
                recent = start[:10] >= (dt.date.today() - dt.timedelta(days=3)).isoformat()
                try:
                    src.pull_game(comp, code, g["gameCode"], L.year_of(lbl) >= L.LEAGUES[lg]["pbp_from"], refresh=recent)
                except RuntimeError as e:
                    failed.add(gid(lg, code, g))
                    if src is not el:
                        down(L.LEAGUES[lg]["adapter"], e)
                        break
                    # one game the API won't answer in JSON stays pending (nothing is cached, so `pending`
                    # and the freshness job still see it); the rest of the night publishes
                    print(f"::warning::{code} game {g['gameCode']}: {str(e)[:160]}")
        if src is not el and L.LEAGUES[lg]["adapter"] not in DOWN:
            try:
                src.people(comp, code, refresh=dt.date.today().weekday() == 0, fetch_missing=True)     # rosters: Mondays
            except (RuntimeError, OSError) as e:
                down(L.LEAGUES[lg]["adapter"], e)
    pairs = [(lg, lbl) for lg, lbl in pairs if L.LEAGUES[lg]["adapter"] not in DOWN]
    gates = {}
    for lg, lbl in pairs:
        gates[f"{lg}/{lbl}"] = SZ.run(lg, lbl)
    py = sys.executable
    run = lambda *a: subprocess.run([py, *a], check=True, cwd=os.path.join(site, "pipeline"))  # noqa: E731
    for lg, lbl in pairs:
        if SOURCES[L.LEAGUES[lg]["adapter"]] is not el:
            try:                                           # a man new to this league may be on file from another
                run("intl/crosswalk.py", lg, "--add")
            except subprocess.CalledProcessError as e:
                if e.returncode != CW.HOLD:
                    raise
                down(L.LEAGUES[lg]["adapter"], "one man would get two cards: rule on him in pipeline/intl/manual")
    pairs = [(lg, lbl) for lg, lbl in pairs if L.LEAGUES[lg]["adapter"] not in DOWN]
    run("intl/identity.py", "--current")
    for lg, lbl in pairs:
        run("intl/positions.py", "--apply", lg, lbl)
        try:
            run("intl/rapm.py", lg, lbl)
            run("intl/lineups.py", lg, lbl)
        except subprocess.CalledProcessError as e:
            print(f"::warning::{lg} {lbl}: rapm/lineups failed ({e}); the season publishes without them")
    args = ["intl/build.py", "--merge"]
    for lg, lbl in pairs:
        args += [lg, lbl]
    run(*args)
    twins = ID.same_man_public(os.path.join(site, "public", "intl"))
    if twins:
        raise SystemExit(f"::error::one name and one birthdate under two ids: {twins}. Nothing is published until each "
                         "pair is ruled on in pipeline/intl/manual/same_player.csv (same or apart)")
    done, _ = finals()
    idx = json.load(__import__("gzip").open(os.path.join(site, "public", "intl", "index.json.gz")))
    b = {"last_ok": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
         # a pending game is tried again next run; a league that waits keeps the games it had
         "games": sorted({g for g in done if g not in failed and not of(g, DOWN)} | {g for g in beat(site).get("games", []) if of(g, DOWN)}),
         "through": idx.get("through"), "seasons": {k: {x: v.get(x) for x in ("games", "pass_box", "pass_court", "pass_shotfile")}
                                                    for k, v in gates.items()},
         **({"down": DOWN} if DOWN else {}), "requests": net.stats(), "minutes": round((time.time() - t0) / 60, 1)}
    os.makedirs(os.path.join(site, "data"), exist_ok=True)
    with open(os.path.join(site, BEAT), "w") as f:
        json.dump(b, f, indent=1)
    print(json.dumps({k: v for k, v in b.items() if k != "games"}))


BUNDLE = ["positions/*-report.json", "settle/*.json", "xfg/model.json", "adjust/test.json", "identity/links.json", "identity/carry.json",
          "rapm/*", "lineups/_meta.json"]


def bundle(dest):
    """The finished seasons' working files the cloud needs. Never shots.json.gz (raw shot rows), never
    identity/people.json (birthdates), never anything from intl-raw."""
    import glob
    os.makedirs(dest, exist_ok=True)
    n = 0
    for pat in BUNDLE:
        for p in glob.glob(os.path.join(SZ.OUT, pat)):
            rel = os.path.relpath(p, SZ.OUT)
            os.makedirs(os.path.dirname(os.path.join(dest, rel)), exist_ok=True)
            if os.path.isfile(p):
                shutil.copy(p, os.path.join(dest, rel))
                n += 1
    # RAPM pools: the four seasons before the current one, stints and player-game rows only
    for l in L.published():
        for y in range(C.CURRENT_YEAR - 4, C.CURRENT_YEAR):
            lbl = L.label(y)
            for name in ("stints", "rows", "team", "games", "game_gates"):
                p = os.path.join(SZ.OUT, l["key"], lbl, f"{name}.json.gz")
                if os.path.exists(p):
                    d = os.path.join(dest, l["key"], lbl)
                    os.makedirs(d, exist_ok=True)
                    shutil.copy(p, d)
                    n += 1
            g = os.path.join(SZ.OUT, l["key"], lbl, "gates.json")
            if os.path.exists(g):
                shutil.copy(g, os.path.join(dest, l["key"], lbl))
    banned = [p for p in glob.glob(os.path.join(dest, "**", "*"), recursive=True)
              if os.path.basename(p) in ("shots.json.gz", "people.json") or "intl-raw" in p]
    assert not banned, banned
    print(f"bundle: {n} files in {dest}")


if __name__ == "__main__":
    cmd, arg = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else ".")
    if cmd == "check":
        sys.exit(check(arg))
    if cmd == "pending":
        sys.exit(pending(arg))
    if cmd == "refresh":
        refresh(arg)
    elif cmd == "bundle":
        bundle(arg)
