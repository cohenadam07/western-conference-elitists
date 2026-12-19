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

A day without done.json is fetched again on the next run. The newest REDO days are always fetched
again, because NBA.com corrects its tracking for a day or two after a game.

`bundle` joins a season's saved days into one table (one row per player per game day, the columns
in COLUMNS) and writes <out>/games/<season>.json.gz, which publish_tracking.sh uploads with the rest
of the Mac's tables. The cloud refresh turns it into the Data Room's nba.tracking_games table.

`check` asks NBA.com for each table's season totals and compares them with the sum of the saved
days, player by player. Every counted column must match exactly.

POLITENESS. One request at a time, SLEEP seconds apart. If NBA.com stops answering (BLOCKED
failures in a row) the run stops and says so; it never tries to get around a refusal.
"""
import argparse
import datetime as dt
import gzip
import json
import os
import random
import sys
import time

SEASON_TYPE = "Regular Season"
ROOT = os.environ.get("WCE_TRACKING_GAMES", "/Volumes/WCE/wce-data/nba-tracking-games")
SLEEP = float(os.environ.get("TRACKING_GAMES_SLEEP", "1.2"))
TIMEOUT = 45
TRIES = 4
BLOCKED = 6
REDO = 3
BACK = 2   # nightly: how many days the check may step back when NBA.com's season totals trail
REFETCH_TABLES = 3   # nightly: a failed check asks again, for every saved day, for at most this many tables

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


def cmd_fetch(a):
    if not os.path.isdir(os.path.dirname(a.root.rstrip("/"))):
        log(f"the SSD folder {os.path.dirname(a.root.rstrip('/'))} is not there (is the WCE drive plugged in?); nothing fetched")
        return 2
    from zoneinfo import ZoneInfo
    today = dt.datetime.now(ZoneInfo("America/New_York")).date().isoformat()   # a day is done once it is over in ET
    days = [d for d in game_days(a.season) if d < today]
    if a.since:
        days = [d for d in days if d >= a.since]
    redo = set(days[-REDO:])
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
    days = sorted(d for d in os.listdir(folder) if os.path.exists(os.path.join(folder, d, "done.json"))) if os.path.isdir(folder) else []
    res = getattr(a, "result", None) or {}
    if res.get("ok") and res.get("through"):
        # only the days the check covered: a newer day NBA.com's season totals don't hold yet waits
        days = [d for d in days if d <= res["through"]]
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


def cmd_check(a, through=None):
    """Sum of the saved days against NBA.com's season totals, player by player, every counted column.
    A traded player is added up across teams on both sides: NBA.com's season table may give him one
    row per team or put every game under his new team (Terance Mann, Dec 2026), while the days saved
    keep the team of the day. through: check only the saved days up to that date."""
    folder = os.path.join(a.root, a.season)
    days = sorted(d for d in os.listdir(folder) if os.path.exists(os.path.join(folder, d, "done.json")))
    if through:
        days = [d for d in days if d <= through]
    every = list(game_days(a.season))
    gaps = [d for d in every if d not in days and d < days[-1]]
    if gaps:
        log(f"not checked: {len(gaps)} game day(s) before {days[-1]} are not saved, e.g. {gaps[:5]}")
        return 1
    sums, games, anyday = {}, {}, {}
    for d in days:
        for pid, tabs in day_rows(a.root, a.season, d).items():
            pt = pid
            anyday[pt] = anyday.get(pt, 0) + 1
            for t, rec in tabs.items():
                games[(t, pt)] = games.get((t, pt), 0) + _gp(rec)
                for col, (tt, src) in COLUMNS.items():
                    if tt == t and col not in NOT_SUMMED and _value(rec, src) is not None:
                        k = (col, pt)
                        sums[k] = sums.get(k, 0) + _value(rec, src)
    bad, n = [], 0
    absent, tables_off = {}, {}
    for name, mod, cls, extra in TABLES:
        h, rows = result_set(ask(mod, cls, params_for(a.season, extra, None) | dict(
            date_to_nullable=_mdy(dt.date.fromisoformat(days[-1])))))
        season = {}
        for r in rows:
            rec = dict(zip(h, r))
            pid = int(rec["PLAYER_ID"])
            if pid not in season:
                season[pid] = dict(rec)
                continue
            # a second row for the same player (one per team): add it in
            tot = season[pid]
            for k in ("GP", "G", *{src for t, src in COLUMNS.values() if t == name and isinstance(src, str)}):
                if k in rec and rec[k] is not None:
                    tot[k] = (tot.get(k) or 0) + rec[k]
        nbad = len(bad)
        for pt, rec in season.items():
            gp, here = _gp(rec), games.get((name, pt), 0)
            if gp != here:
                # A table that leaves a player out of a day: does the season count that day as a game?
                if gp == anyday.get(pt, 0):
                    absent[name] = absent.get(name, 0) + 1
                else:
                    bad.append(f"{name} {rec['PLAYER_NAME']}: {gp} games in the season table, {here} days saved")
            for col, (t, src) in COLUMNS.items():
                if t != name or col in NOT_SUMMED:
                    continue
                n += 1
                want, got = _value(rec, src) or 0, sums.get((col, pt), 0)
                tol = (0.05 * max(1, gp) + 0.1) if col in ROUNDED else (0.01 if col == "feet" else 0)
                if abs(want - got) > tol + 1e-9:
                    bad.append(f"{name} {rec['PLAYER_NAME']} {src}: season {want}, days add to {round(got, 3)}")
        if len(bad) > nbad:
            tables_off[name] = len(bad) - nbad
    if absent:
        log(f"  player-games a table leaves out but its season total counts: {absent} (those days are games with none of that table's events)")
    log(f"checked {n} player-season totals through {days[-1]} against NBA.com: {len(bad)} off" + (f" {tables_off}" if tables_off else ""))
    for b in bad[:25]:
        log("  " + b)
    a.result = {"ok": not bad and n > 0, "through": days[-1], "compared": n, "off": len(bad), "examples": bad[:10], "absent": absent,
                "tables_off": tables_off,
                "when": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
    return 1 if bad else 0


def _check_back(a):
    """Check through the newest saved day; if that fails, through the day before, then the one
    before that. NBA.com's season totals can trail its day-by-day answers by hours (Dec 19 2026:
    the season table through Dec 18 did not hold Dec 18 yet). The bundle then stops at the day that
    checked and the newer days wait for the next run; every day published matches NBA.com exactly.
    a.result ends as the passing check, or the newest day's check when none passes."""
    folder = os.path.join(a.root, a.season)
    saved = sorted(d for d in os.listdir(folder) if os.path.exists(os.path.join(folder, d, "done.json"))) if os.path.isdir(folder) else []
    first = None
    for through in saved[::-1][:BACK + 1]:
        try:
            cmd_check(a, through)
        except Exception as e:  # noqa
            a.result = {"ok": False, "why": f"check failed: {repr(e)[:160]}"}
            log(f"  check failed ({repr(e)[:160]})")
            return
        first = first or a.result
        if a.result.get("ok"):
            if through != saved[-1]:
                a.result["held"] = [d for d in saved if d > through]
                log(f"  publishing through {through}; {a.result['held']} wait until NBA.com's season totals hold them")
            return
    if first:
        a.result = first


def refetch_tables(root, season, names):
    """Ask NBA.com again for the named tables on every saved day and replace those files. A day
    whose answer comes back empty keeps its old file and stops the refetch."""
    folder = os.path.join(root, season)
    days = sorted(d for d in os.listdir(folder) if os.path.exists(os.path.join(folder, d, "done.json")))
    for d in days:
        for name, mod, cls, extra in TABLES:
            if name not in names:
                continue
            p = params_for(season, extra, d)
            h, rows = result_set(ask(mod, cls, p))
            if not rows:
                raise ValueError(f"{name} {d}: NBA.com answered with no players; old file kept")
            _write_gz(os.path.join(folder, d, name + ".json.gz"),
                      {"endpoint": cls, "params": p, "fetched": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                       "headers": h, "rows": rows})
    return len(days)


def cmd_nightly(a):
    """The Mac's nightly step (publish_tracking.sh): save the new days on the SSD, check the season
    against NBA.com's totals, and bundle it for the upload with the check's result. The cloud
    publishes the table only when the check passed (pipeline/dataroom/nba.py write_tracking_games)."""
    rc = cmd_fetch(a)
    if rc in (2, 3):
        return rc
    a.result = {"ok": False, "why": "not checked"}
    _check_back(a)
    off = a.result.get("tables_off") or {}
    if not a.result.get("ok") and off and len(off) <= REFETCH_TABLES:
        # NBA.com revises a past game's tracking now and then (Dec 2026: a few drive counts moved by
        # 1 to 4 after the day was saved), and the nightly fetch only asks again for the newest days.
        # Ask again for every saved day of the tables that are off, then check once more.
        try:
            n = refetch_tables(a.root, a.season, sorted(off))
            log(f"  asked NBA.com again for {sorted(off)} on {n} saved days; checking again")
        except Blocked as e:
            log(f"  refetch stopped: {e}")
            return cmd_bundle(a) or 1
        except Exception as e:  # noqa
            log(f"  refetch failed ({repr(e)[:160]})")
            return cmd_bundle(a) or 1
        _check_back(a)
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
