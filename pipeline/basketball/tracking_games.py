"""
tracking_games.py: the NBA's camera-tracking and hustle stats one game day at a time, on Adam's Mac.

    PYTHONPATH=<repo>/pipeline/basketball python3 tracking_games.py nightly [--season 2026-27] --out DIR
    PYTHONPATH=<repo>/pipeline/basketball python3 tracking_games.py fetch  [--season 2026-27] [--root DIR]
    PYTHONPATH=<repo>/pipeline/basketball python3 tracking_games.py bundle [--season 2026-27] [--root DIR] --out DIR
    PYTHONPATH=<repo>/pipeline/basketball python3 tracking_games.py check  [--season 2026-27] [--root DIR]
    PYTHONPATH=<repo>/pipeline/basketball python3 tracking_games.py probe YYYY-MM-DD

WHY. NBA.com publishes tracking (drives, touches, passes, catch-and-shoot, pull-ups, rim defense,
rebound chances, speed and distance) and hustle (deflections, contests, screen assists, charges,
loose balls, box outs) as season or date-range totals, never game by game. Its tables take a date
range (DateFrom/DateTo), so asking for one day at a time gives each player's game that day: a
player plays at most one regular-season game a day. Nobody keeps these per game for free, so the
Mac saves every day as it happens. stats.nba.com refuses cloud servers, so only the Mac can do it.

WHERE. Raw answers are kept on the WCE SSD, never on the laptop's own disk (Adam, Dec 18 2026):

    <root>/<season>/<YYYY-MM-DD>/<table>.json.gz   NBA.com's own answer: headers and rows, untouched
    <root>/<season>/<YYYY-MM-DD>/done.json         written last: every table answered, with row counts

A day without done.json is fetched again on the next run. Every game day in the WEEK days before
today, and the newest REDO game days while under four weeks old, are always fetched again, because NBA.com corrects its tracking for
days after a game (Dec 19 2026: a Dec 16 game's drives changed three days on, and the season tables
counted a Dec 14 game differently from that day's own table five days on).

`bundle` joins a season's saved days into one table (one row per player per game day, the columns
in COLUMNS) and writes <out>/games/<season>.json.gz, which publish_tracking.sh uploads with the rest
of the Mac's tables. The cloud refresh turns it into the Data Room's nba.tracking_games table.

`check` asks NBA.com for each table's season totals and compares them with the sum of the saved
days, player by player. Every counted column must match exactly.

THE NEWEST DAY (B150, Dec 2026). NBA.com's season tables count a game day some hours after its day
tables do, and it is still correcting that day meanwhile: the first nightly run (Dec 19 2026, 11:05 ET)
had the passing season table one game short for most players (AJ Dybantsa 734 passes, the days 766,
his Dec 18 game's 32) and failed on 7,412 of 31,285 totals; half an hour later 80 were off, every one of
them in a game from Dec 14 on, while all 31,016 totals through Dec 13 matched. So `nightly` (settle)
checks the season through the newest saved day; when that fails, through the newest settled day (older
than every recent one); when that fails too, NBA.com has corrected an older game: the first day off is
found by bisection, fetched again and the settled day checked again (at most REPAIRS days a night);
otherwise through each recent day, newest first. The bundle stops at the last day that checks out and
names the game days it held back (saved or not), fetched and checked again next run. A settled day that
still fails fails the night: nothing new is published (the last published version stays, and its
`through` says how old it is).

A DAY THAT ALREADY MATCHED (B450, Dec 22 2026). At 5:13 ET every total through Dec 20 matched. At 11:04 the same
days, fetched again, came back with different hustle numbers for Dec 15, 18 and 20 while the season totals
still agreed with the 5:13 rows: 62 totals off from Dec 15 on, and six good days went out of the table. So
the rows of every recent day that passes are kept beside it (PASSED), and when a new check stops short of a day
that has passed before, the days after the stop are gone through in order: the new rows first, then, for
the tables that are off, the rows that passed (keep_passed). Either way the season must match exactly
through that day, so a real correction still wins and an old row never stands on its own word. The cloud
also never replaces the table with one that ends earlier (pipeline/dataroom/nba.py).

TRADED PLAYERS. NBA.com's season tables can list a player once for each team (Dec 19 2026, Terance Mann:
12 games for one, 1 for the other, then a single row of 13 half an hour later), so the check adds a
player's rows together before comparing them with his days.

POLITENESS. One request at a time, SLEEP seconds apart. If NBA.com stops answering (BLOCKED
failures in a row) the run stops and says so; it never tries to get around a refusal.
"""
import argparse
import datetime as dt
import gzip
import json
import os
import random
import shutil
import sys
import time

SEASON_TYPE = "Regular Season"
ROOT = os.environ.get("WCE_TRACKING_GAMES", "/Volumes/WCE/wce-data/nba-tracking-games")
SLEEP = float(os.environ.get("TRACKING_GAMES_SLEEP", "1.2"))
TIMEOUT = 45
TRIES = 4
BLOCKED = 6
REDO = 3
WEEK = 7
PASSED = "passed"    # in a day's folder: its tables as they were when the season last matched through it (B450)
REPAIRS = 3          # older days a night may find off and fetch again (B150)

# The tables asked for each day: (file name, nba_api module, class, extra params)
PT = ["Drives", "Passing", "Possessions", "CatchShoot", "PullUpShot", "Defense", "Rebounding",
      "SpeedDistance", "ElbowTouch", "PostTouch", "PaintTouch"]
TABLES = [(m.lower(), "leaguedashptstats", "LeagueDashPtStats",
           dict(pt_measure_type=m, per_mode_simple="Totals", player_or_team="Player")) for m in PT] + [
    ("hustle", "leaguehustlestatsplayer", "LeagueHustleStatsPlayer", dict(per_mode_time="Totals")),
]

# The bundled table: output column -> (table, NBA.com column). Counts unless noted. Everything
# NBA.com gives as a per-game average is the game's own value here (one game per row).
COLUMNS = {
    # drives
    "drives": ("drives", "DRIVES"), "drive_fgm": ("drives", "DRIVE_FGM"), "drive_fga": ("drives", "DRIVE_FGA"),
    "drive_ftm": ("drives", "DRIVE_FTM"), "drive_fta": ("drives", "DRIVE_FTA"), "drive_pts": ("drives", "DRIVE_PTS"),
    "drive_passes": ("drives", "DRIVE_PASSES"), "drive_ast": ("drives", "DRIVE_AST"), "drive_tov": ("drives", "DRIVE_TOV"),
    "drive_pf": ("drives", "DRIVE_PF"),
    # passing
    "passes": ("passing", "PASSES_MADE"), "passes_recv": ("passing", "PASSES_RECEIVED"),
    "pot_ast": ("passing", "POTENTIAL_AST"), "ast_pts": ("passing", "AST_PTS_CREATED"),
    "sec_ast": ("passing", "SECONDARY_AST"), "ft_ast": ("passing", "FT_AST"),
    # touches and time on the ball (time of possession in minutes, rounded to 0.1 a game by NBA.com)
    "touches": ("possessions", "TOUCHES"), "fc_touches": ("possessions", "FRONT_CT_TOUCHES"),
    "poss_min": ("possessions", "TIME_OF_POSS"),
    "dribbles": ("possessions", lambda r: _times(r, "AVG_DRIB_PER_TOUCH", "TOUCHES")),
    "touch_sec": ("possessions", lambda r: _times(r, "AVG_SEC_PER_TOUCH", "TOUCHES")),
    "elbow_touches": ("elbowtouch", "ELBOW_TOUCHES"), "post_touches": ("posttouch", "POST_TOUCHES"),
    "paint_touches": ("painttouch", "PAINT_TOUCHES"),
    "elbow_pts": ("elbowtouch", "ELBOW_TOUCH_PTS"), "post_pts": ("posttouch", "POST_TOUCH_PTS"),
    "paint_pts": ("painttouch", "PAINT_TOUCH_PTS"),
    "post_fgm": ("posttouch", "POST_TOUCH_FGM"), "post_fga": ("posttouch", "POST_TOUCH_FGA"),
    "paint_fgm": ("painttouch", "PAINT_TOUCH_FGM"), "paint_fga": ("painttouch", "PAINT_TOUCH_FGA"),
    # catch-and-shoot and pull-ups
    "cs_fgm": ("catchshoot", "CATCH_SHOOT_FGM"), "cs_fga": ("catchshoot", "CATCH_SHOOT_FGA"),
    "cs_fg3m": ("catchshoot", "CATCH_SHOOT_FG3M"), "cs_fg3a": ("catchshoot", "CATCH_SHOOT_FG3A"),
    "cs_pts": ("catchshoot", "CATCH_SHOOT_PTS"),
    "pu_fgm": ("pullupshot", "PULL_UP_FGM"), "pu_fga": ("pullupshot", "PULL_UP_FGA"),
    "pu_fg3m": ("pullupshot", "PULL_UP_FG3M"), "pu_fg3a": ("pullupshot", "PULL_UP_FG3A"),
    "pu_pts": ("pullupshot", "PULL_UP_PTS"),
    # rim defense
    "rim_dfgm": ("defense", "DEF_RIM_FGM"), "rim_dfga": ("defense", "DEF_RIM_FGA"),
    # rebounding chances
    "oreb_ch": ("rebounding", "OREB_CHANCES"), "dreb_ch": ("rebounding", "DREB_CHANCES"),
    "reb_ch": ("rebounding", "REB_CHANCES"), "oreb_contest": ("rebounding", "OREB_CONTEST"),
    "dreb_contest": ("rebounding", "DREB_CONTEST"), "reb_ch_defer": ("rebounding", "REB_CHANCE_DEFER"),
    # speed and distance: feet are exact; the miles split and speeds come rounded by NBA.com
    "feet": ("speeddistance", "DIST_FEET"), "miles_off": ("speeddistance", "DIST_MILES_OFF"),
    "miles_def": ("speeddistance", "DIST_MILES_DEF"), "speed": ("speeddistance", "AVG_SPEED"),
    "speed_off": ("speeddistance", "AVG_SPEED_OFF"), "speed_def": ("speeddistance", "AVG_SPEED_DEF"),
    # hustle
    "contests": ("hustle", "CONTESTED_SHOTS"), "contests_2": ("hustle", "CONTESTED_SHOTS_2PT"),
    "contests_3": ("hustle", "CONTESTED_SHOTS_3PT"), "deflections": ("hustle", "DEFLECTIONS"),
    "charges": ("hustle", "CHARGES_DRAWN"), "screen_ast": ("hustle", "SCREEN_ASSISTS"),
    "screen_ast_pts": ("hustle", "SCREEN_AST_PTS"), "loose_balls": ("hustle", "LOOSE_BALLS_RECOVERED"),
    "loose_balls_off": ("hustle", "OFF_LOOSE_BALLS_RECOVERED"), "loose_balls_def": ("hustle", "DEF_LOOSE_BALLS_RECOVERED"),
    "box_outs": ("hustle", "BOX_OUTS"), "box_outs_off": ("hustle", "OFF_BOXOUTS"),
    "box_outs_def": ("hustle", "DEF_BOXOUTS"),
}
# Not summed against the season table: a speed is an average; dribbles and seconds are a game's
# average times its touches (NBA.com gives the average to two decimals), so they are estimates.
NOT_SUMMED = {"speed", "speed_off", "speed_def", "dribbles", "touch_sec"}
# NBA.com rounds these to 0.1 a game, so a season's days add up to its total within 0.05 a game.
ROUNDED = {"poss_min", "miles_off", "miles_def"}


def _times(r, avg, n):
    if r.get(avg) is None or r.get(n) is None:
        return None
    return round(r[avg] * r[n], 1)


def _value(rec, src):
    return src(rec) if callable(src) else rec.get(src)


def _gp(rec):
    return int(rec.get("GP", rec.get("G")) or 0)


KEYS = ("PLAYER_ID", "PLAYER_NAME", "TEAM_ABBREVIATION", "GP", "MIN")


def log(*a):
    print(*a, flush=True)


def _ep(mod, cls):
    import importlib
    return getattr(importlib.import_module(f"nba_api.stats.endpoints.{mod}"), cls)


def _mdy(d):
    return f"{d.month:02d}/{d.day:02d}/{d.year}"


class Blocked(RuntimeError):
    pass


_fails = [0]


def ask(mod, cls, params):
    """One NBA.com request, the raw answer as a dict. Retries; counts failures in a row."""
    last = None
    for attempt in range(TRIES):
        try:
            d = _ep(mod, cls)(timeout=TIMEOUT, **params).get_dict()
            _fails[0] = 0
            time.sleep(SLEEP + random.uniform(0, 0.4))
            return d
        except Exception as e:  # noqa
            last = e
            _fails[0] += 1
            if _fails[0] >= BLOCKED:
                raise Blocked(f"NBA.com did not answer {BLOCKED} requests in a row (last: {repr(e)[:120]}); "
                              f"stopping, not retrying around it")
            time.sleep(min(60, 5 * 2 ** attempt))
    raise RuntimeError(f"{cls} failed after {TRIES} tries: {repr(last)[:160]}")


def result_set(d):
    """The player table out of NBA.com's answer: (headers, rows)."""
    rs = d.get("resultSets") or d.get("resultSet")
    if isinstance(rs, dict):
        rs = [rs]
    if not rs:
        raise ValueError("no resultSets in the answer")
    return rs[0]["headers"], rs[0]["rowSet"]


def game_days(season):
    """Every date with a regular-season game so far, and the number of team-games that day."""
    d = ask("leaguegamelog", "LeagueGameLog", dict(season=season, season_type_all_star=SEASON_TYPE,
                                                    player_or_team_abbreviation="T"))
    h, rows = result_set(d)
    i = h.index("GAME_DATE")
    days = {}
    for r in rows:
        days[r[i][:10]] = days.get(r[i][:10], 0) + 1
    return dict(sorted(days.items()))


def params_for(season, extra, day=None):
    p = dict(season=season, season_type_all_star=SEASON_TYPE, **extra)
    if day:
        p["date_from_nullable"] = p["date_to_nullable"] = _mdy(dt.date.fromisoformat(day))
    return p


def _write_gz(path, obj):
    tmp = path + ".tmp"
    with gzip.open(tmp, "wt") as g:
        json.dump(obj, g, separators=(",", ":"))
    os.replace(tmp, path)


def fetch_day(root, season, day):
    folder = os.path.join(root, season, day)
    os.makedirs(folder, exist_ok=True)
    counts = {}
    for name, mod, cls, extra in TABLES:
        p = params_for(season, extra, day)
        h, rows = result_set(ask(mod, cls, p))
        if not rows:
            raise ValueError(f"{name} {day}: NBA.com answered with no players; not saved, tried again next run")
        _write_gz(os.path.join(folder, name + ".json.gz"),
                  {"endpoint": cls, "params": p, "fetched": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                   "headers": h, "rows": rows})
        counts[name] = len(rows)
    json.dump({"day": day, "season": season, "rows": counts,
               "fetched": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")},
              open(os.path.join(folder, "done.json"), "w"))
    return counts


def _today():
    from zoneinfo import ZoneInfo
    return dt.datetime.now(ZoneInfo("America/New_York")).date().isoformat()   # a day is done once it is over in ET


def recent(days, today):
    """The game days NBA.com may still be correcting, fetched again every run: every one in the WEEK days
    before today, and the newest REDO of them while they are under four weeks old (not all offseason)."""
    t = dt.date.fromisoformat(today)
    since, month = ((t - dt.timedelta(days=n)).isoformat() for n in (WEEK, 4 * WEEK))
    return {d for d in days[-REDO:] if month <= d < today} | {d for d in days if since <= d < today}


def cmd_fetch(a):
    if not os.path.isdir(os.path.dirname(a.root.rstrip("/"))):
        log(f"the SSD folder {os.path.dirname(a.root.rstrip('/'))} is not there (is the WCE drive plugged in?); nothing fetched")
        return 2
    today = getattr(a, "today", None) or _today()
    a.every = list(game_days(a.season))   # one game log a run: the check reads it from here
    days = [d for d in a.every if d < today]
    if a.since:
        days = [d for d in days if d >= a.since]
    redo = recent(days, today)
    todo = [d for d in days if d in redo or not os.path.exists(os.path.join(a.root, a.season, d, "done.json"))]
    if a.limit:
        todo = todo[:a.limit]
    log(f"=== tracking games {a.season}: {len(days)} game days, {len(todo)} to fetch ({dt.datetime.now():%Y-%m-%d %H:%M}) ===")
    bad = 0
    for d in todo:
        try:
            c = fetch_day(a.root, a.season, d)
            log(f"  {d}: {min(c.values())}-{max(c.values())} players a table")
        except Blocked as e:
            log(f"  {d}: {e}")
            return 3
        except Exception as e:  # noqa
            bad += 1
            log(f"  {d}: failed ({repr(e)[:160]})")
    have = sum(os.path.exists(os.path.join(a.root, a.season, d, "done.json")) for d in days)
    log(f"saved {have} of {len(days)} game days in {os.path.join(a.root, a.season)}" + (f"; {bad} failed" if bad else ""))
    return 1 if bad else 0


def _load(path):
    with gzip.open(path, "rt") as g:
        return json.load(g)


def day_rows(root, season, day):
    """{player_id: {table: {col: value}}} for one saved day."""
    out = {}
    for name, *_ in TABLES:
        doc = _load(os.path.join(root, season, day, name + ".json.gz"))
        h = doc["headers"]
        for r in doc["rows"]:
            rec = dict(zip(h, r))
            out.setdefault(int(rec["PLAYER_ID"]), {})[name] = rec
    return out


def cmd_bundle(a):
    folder = os.path.join(a.root, a.season)
    res = getattr(a, "result", None) or {}
    days = saved_days(a.root, a.season)
    if res.get("ok") and res.get("through"):
        days = [d for d in days if d <= res["through"]]     # the days the check covered, no newer (B150)
    if not days:
        log(f"no saved days in {folder}; nothing bundled")
        return 1
    missing = {}
    rows = []
    zero = set(res.get("absent") or {}) if res.get("ok") else set()
    for d in days:
        for pid, tabs in sorted(day_rows(a.root, a.season, d).items()):
            gp = max(_gp(t) for t in tabs.values())
            if gp > 1:
                raise SystemExit(f"{d}: player {pid} has {gp} games in one day; a day must be one game")
            base = next(iter(tabs.values()))
            row = [d, pid, base.get("PLAYER_NAME"), base.get("TEAM_ABBREVIATION")]
            for col, (t, src) in COLUMNS.items():
                rec = tabs.get(t)
                if rec is None:
                    # NBA.com leaves a player out of a day's table when he had none of its events; the
                    # check found the season total counts that day as a game, so it is a zero, not a gap
                    row.append(0 if t in zero and col not in NOT_SUMMED else None)
                elif not callable(src) and src not in rec:
                    missing[f"{t}.{src}"] = missing.get(f"{t}.{src}", 0) + 1
                    row.append(None)
                else:
                    row.append(_value(rec, src))
            rows.append(row)
    if missing:
        raise SystemExit(f"NBA.com's answers lack columns the bundle expects: {missing}")
    doc = {"schema": 1, "sport": "nba", "table": "tracking_games", "season": a.season, "through": days[-1],
           "columns": ["date", "player_id", "player", "team", *COLUMNS], "rows": rows, "days": len(days),
           "check": getattr(a, "result", None) or {"ok": False, "why": "not checked"}}
    os.makedirs(os.path.join(a.out, "games"), exist_ok=True)
    path = os.path.join(a.out, "games", f"{a.season}.json.gz")
    with open(path, "wb") as f, gzip.GzipFile(fileobj=f, mode="wb", mtime=0, filename="") as g:
        g.write(json.dumps(doc, separators=(",", ":")).encode())
    log(f"bundled {len(rows)} player-games from {len(days)} days (through {days[-1]}) to {path}")
    return 0


def saved_days(root, season):
    folder = os.path.join(root, season)
    return sorted(d for d in os.listdir(folder) if os.path.exists(os.path.join(folder, d, "done.json"))) if os.path.isdir(folder) else []


def cmd_check(a, through=None, tables=None):
    """Sum of the saved days against NBA.com's season totals, player by player, every counted column.
    `through`: the last day checked (default the newest saved): the season tables are asked through it,
    and only the days up to it are summed. `tables`: only these (a part of the check, never a pass)."""
    days = [d for d in saved_days(a.root, a.season) if through is None or d <= through]
    if not days:
        log(f"not checked: no saved day{' through ' + through if through else ''}")
        a.result = {"ok": False, "why": "no saved days"}
        return 1
    every = getattr(a, "every", None) or list(game_days(a.season))
    a.every = every                       # one game log a run, however many days are checked
    gaps = [d for d in every if d not in days and d < days[-1]]
    if gaps:
        log(f"not checked: {len(gaps)} game day(s) before {days[-1]} are not saved, e.g. {gaps[:5]}")
        a.result = {"ok": False, "why": f"{len(gaps)} game day(s) before {days[-1]} not saved"}
        return 1
    sums, games, anyday = {}, {}, {}
    for d in days:
        for pid, tabs in day_rows(a.root, a.season, d).items():
            anyday[pid] = anyday.get(pid, 0) + 1
            for t, rec in tabs.items():
                games[(t, pid)] = games.get((t, pid), 0) + _gp(rec)
                for col, (tt, src) in COLUMNS.items():
                    if tt == t and col not in NOT_SUMMED and _value(rec, src) is not None:
                        k = (col, pid)
                        sums[k] = sums.get(k, 0) + _value(rec, src)
    bad, n = [], 0
    absent, off = {}, set()
    for name, mod, cls, extra in TABLES:
        if tables and name not in tables:
            continue
        before = len(bad)
        h, rows = result_set(ask(mod, cls, params_for(a.season, extra, None) | dict(
            date_to_nullable=_mdy(dt.date.fromisoformat(days[-1])))))
        by_player = {}
        for r in rows:
            rec = dict(zip(h, r))
            by_player.setdefault(int(rec["PLAYER_ID"]), []).append(rec)
        for pid, recs in by_player.items():
            rec = recs[0]                 # a traded player's rows, one a team, add up to his season
            gp, here = sum(_gp(x) for x in recs), games.get((name, pid), 0)
            if gp != here:
                # A table that leaves a player out of a day: does the season count that day as a game?
                if gp == anyday.get(pid, 0):
                    absent[name] = absent.get(name, 0) + 1
                else:
                    bad.append(f"{name} {rec['PLAYER_NAME']}: {gp} games in the season table, {here} days saved")
            for col, (t, src) in COLUMNS.items():
                if t != name or col in NOT_SUMMED:
                    continue
                n += 1
                want, got = sum(_value(x, src) or 0 for x in recs), sums.get((col, pid), 0)
                tol = (0.05 * max(1, gp) + 0.1) if col in ROUNDED else (0.01 if col == "feet" else 0)
                if abs(want - got) > tol + 1e-9:
                    bad.append(f"{name} {rec['PLAYER_NAME']} {src}: season {want}, days add to {round(got, 3)}")
        # a player the saved days have and the season table does not list is not checked by the rows above
        for (t, pid), here in sorted(games.items()):
            if t == name and here and pid not in by_player:
                bad.append(f"{name} player {pid}: {here} days saved, not in the season table")
        if len(bad) > before:
            off.add(name)
    if absent:
        log(f"  player-games a table leaves out but its season total counts: {absent} (those days are games with none of that table's events)")
    log(f"checked {n} player-season totals through {days[-1]} against NBA.com: {len(bad)} off")
    for b in bad[:25]:
        log("  " + b)
    a.result = {"ok": not bad and n > 0 and not tables, "through": days[-1], "compared": n, "off": len(bad), "examples": bad[:10],
                "absent": absent, "tables_off": sorted(off), "when": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
    return 1 if bad else 0


def first_off(a, days, tables):
    """The first of `days` (oldest first, the last of them known off) through which the season totals of
    `tables` stop adding up: a bisection, so about log2(len(days)) asks of each of those tables."""
    keep = a.result
    lo, hi = 0, len(days) - 1
    try:
        while lo < hi:
            mid = (lo + hi) // 2
            cmd_check(a, through=days[mid], tables=tables)
            if a.result.get("off"):          # (no gap can be older than a settled day that was compared)
                hi = mid
            else:
                lo = mid + 1
    finally:
        a.result = keep
    return days[lo]


def save_passed(a):
    """After a check that passed: keep a copy of every recent day it covered (B450)."""
    today = getattr(a, "today", None) or _today()
    days = saved_days(a.root, a.season)
    for d in sorted(recent(days, today)):
        if d > a.result["through"]:
            continue
        folder = os.path.join(a.root, a.season, d)
        new, old = os.path.join(folder, PASSED + ".new"), os.path.join(folder, PASSED)
        shutil.rmtree(new, ignore_errors=True)
        os.makedirs(new)
        for name, *_ in TABLES:
            shutil.copyfile(os.path.join(folder, name + ".json.gz"), os.path.join(new, name + ".json.gz"))
        shutil.rmtree(old, ignore_errors=True)
        os.replace(new, old)


def keep_passed(a, days, res):
    """`res` passed, but only through a day before one that has passed on an earlier run. Go through the `days`
    after it, oldest first: check the season through each with its new rows and, when that fails, with the rows that
    passed before for the tables that are off. Stops at the first day neither matches (its new rows stay).
    Returns the last check that passed; `kept` names the days and tables whose earlier rows stand."""
    kept = {}
    for d in days:
        cmd_check(a, through=d)
        if not a.result.get("ok"):
            folder = os.path.join(a.root, a.season, d)
            swap = {}
            for t in a.result.get("tables_off") or []:
                live, old = os.path.join(folder, t + ".json.gz"), os.path.join(folder, PASSED, t + ".json.gz")
                if os.path.exists(old) and _load(old)["rows"] != _load(live)["rows"]:
                    with open(live, "rb") as f:
                        swap[t] = f.read()
                    shutil.copyfile(old, live)
            if swap:
                cmd_check(a, through=d)
            if not a.result.get("ok"):
                for t, raw in swap.items():
                    with open(os.path.join(folder, t + ".json.gz"), "wb") as f:
                        f.write(raw)
                break
            kept[d] = sorted(swap)
            log(f"  {d}: NBA.com's new rows ({', '.join(kept[d])}) do not add up to its season totals; the rows that passed before do, and stand")
        res = a.result
    return dict(res, kept=kept) if kept else res


def settle(a):
    """nightly's check (B150): the newest day first. When that fails, the newest settled day (older than
    every recent one): if that fails too, NBA.com has corrected an older game, so the first day off is
    found, fetched again and the settled day checked again, at most REPAIRS times (not when the day comes back
    unchanged); a settled day that still fails fails the night (a newer day could pass only by errors
    cancelling), and the result names the day. Then each recent day before
    the newest, newest first. The result names the game days held back, saved or not."""
    today = getattr(a, "today", None) or _today()
    if not getattr(a, "every", None):
        a.every = list(game_days(a.season))
    days = saved_days(a.root, a.season)
    if not days:
        cmd_check(a)
        return a.result
    new = sorted(recent(days, today), reverse=True) or [days[-1]]
    older = [d for d in days if d < new[-1]]
    past = [d for d in a.every if d < today]

    def passed(cut, res):
        after = [d for d in reversed(new) if d > cut]
        if any(os.path.isdir(os.path.join(a.root, a.season, d, PASSED)) for d in after):
            res = keep_passed(a, after, res)
            cut = res["through"]
        held = [d for d in past if d > cut]
        if held:
            unsaved = [d for d in held if d not in days]
            why = first.get("why") or f"{first.get('off')} totals off through {days[-1]}"
            log(f"  checked through {cut}; held back {', '.join(held)}: "
                + (f"not saved ({', '.join(unsaved)}); " if unsaved else "")
                + f"the newest check failed ({why}); fetched and checked again next run")
        return dict(res, held=held)

    cmd_check(a, through=new[0])
    first = a.result
    if first.get("ok"):
        return passed(new[0], first)
    settled, tried = None, []
    if older:
        cmd_check(a, through=older[-1])
        while not a.result.get("ok") and a.result.get("tables_off") and len(tried) < REPAIRS:
            day = first_off(a, older, a.result["tables_off"])
            if day in tried:
                break
            tried.append(day)
            log(f"  {day}: the season totals through it no longer add up to the saved days "
                f"({', '.join(a.result['tables_off'])}); fetching it again")
            before = day_rows(a.root, a.season, day)
            fetch_day(a.root, a.season, day)
            if day_rows(a.root, a.season, day) == before:
                log(f"  {day}: NBA.com's table for the day is unchanged; its season totals count that day differently")
                break
            cmd_check(a, through=older[-1])
        if not a.result.get("ok"):
            log(f"  not published: the days through {older[-1]} do not add up to NBA.com's season totals"
                + (f"; first off {tried[-1]}, fetched again and still off" if tried else ""))
            return dict(first, settled=a.result, first_off=tried[-1] if tried else None)
        settled = a.result
    for cut in new if tried else new[1:]:        # after a repair the newest day is checked again
        cmd_check(a, through=cut)
        if a.result.get("ok"):
            return passed(cut, a.result)
    return passed(older[-1], settled) if settled else first


def cmd_nightly(a):
    """The Mac's nightly step (publish_tracking.sh): save the new days on the SSD, check the season
    against NBA.com's totals, and bundle it for the upload with the check's result. The cloud
    publishes the table only when the check passed (pipeline/dataroom/nba.py write_tracking_games)."""
    rc = cmd_fetch(a)
    if rc in (2, 3):
        return rc
    a.result = {"ok": False, "why": "not checked"}
    try:
        a.result = settle(a)
    except Exception as e:  # noqa
        a.result = {"ok": False, "why": f"check failed: {repr(e)[:160]}"}
        log(f"  check failed ({repr(e)[:160]})")
    if a.result.get("ok"):
        try:
            save_passed(a)
        except OSError as e:
            log(f"  the days that passed were not kept for the next run ({repr(e)[:160]})")
    return cmd_bundle(a) or (0 if a.result.get("ok") else 1)


def cmd_probe(a):
    """Ask for one day of each table and print the columns and a sample (no files written)."""
    for name, mod, cls, extra in TABLES:
        h, rows = result_set(ask(mod, cls, params_for(a.season, extra, a.day)))
        log(f"{name}: {len(rows)} players; columns {h}")
        if rows:
            log(f"   e.g. {dict(zip(h, rows[0]))}")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["nightly", "fetch", "bundle", "check", "probe"])
    ap.add_argument("day", nargs="?")
    ap.add_argument("--season", default=None)
    ap.add_argument("--root", default=ROOT)
    ap.add_argument("--out")
    ap.add_argument("--since")
    ap.add_argument("--limit", type=int)
    a = ap.parse_args(argv)
    if not a.season:
        import savant_config as C
        a.season = C.SEASON
    return {"nightly": cmd_nightly, "fetch": cmd_fetch, "bundle": cmd_bundle, "check": cmd_check, "probe": cmd_probe}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
