"""
tracking_games.py: the NBA's camera-tracking and hustle stats one game day at a time, on Adam's Mac.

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
    "pot_ast": ("passing", "POTENTIAL_AST"), "ast_pts": ("passing", "AST_POINTS_CREATED"),
    "sec_ast": ("passing", "SECONDARY_AST"), "ft_ast": ("passing", "FT_AST"),
    # touches and time on the ball
    "touches": ("possessions", "TOUCHES"), "fc_touches": ("possessions", "FRONT_CT_TOUCHES"),
    "poss_min": ("possessions", "TIME_OF_POSS"), "elbow_touches": ("elbowtouch", "ELBOW_TOUCHES"),
    "post_touches": ("posttouch", "POST_TOUCHES"), "paint_touches": ("painttouch", "PAINT_TOUCHES"),
    "elbow_pts": ("elbowtouch", "ELBOW_TOUCH_PTS"), "post_pts": ("posttouch", "POST_TOUCH_PTS"),
    "paint_pts": ("painttouch", "PAINT_TOUCH_PTS"),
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
    "dreb_contest": ("rebounding", "DREB_CONTEST"),
    # speed and distance (miles; average speed in mph)
    "miles": ("speeddistance", "DIST_MILES"), "miles_off": ("speeddistance", "DIST_MILES_OFF"),
    "miles_def": ("speeddistance", "DIST_MILES_DEF"), "speed": ("speeddistance", "AVG_SPEED"),
    # hustle
    "contests": ("hustle", "CONTESTED_SHOTS"), "contests_2": ("hustle", "CONTESTED_SHOTS_2PT"),
    "contests_3": ("hustle", "CONTESTED_SHOTS_3PT"), "deflections": ("hustle", "DEFLECTIONS"),
    "charges": ("hustle", "CHARGES_DRAWN"), "screen_ast": ("hustle", "SCREEN_ASSISTS"),
    "screen_ast_pts": ("hustle", "SCREEN_AST_PTS"), "loose_balls": ("hustle", "LOOSE_BALLS_RECOVERED"),
    "box_outs": ("hustle", "BOX_OUTS"), "box_outs_off": ("hustle", "OFF_BOXOUTS"),
    "box_outs_def": ("hustle", "DEF_BOXOUTS"),
}
# Not sums: a day's value is the game's, and a season's is an average, never a total.
NOT_SUMMED = {"speed"}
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
    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=-5))).date().isoformat()   # ET, no DST needed in season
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
    if not days:
        log(f"no saved days in {folder}; nothing bundled")
        return 1
    missing = {}
    rows = []
    for d in days:
        for pid, tabs in sorted(day_rows(a.root, a.season, d).items()):
            gp = max(int((t.get("GP") or 0)) for t in tabs.values())
            if gp > 1:
                raise SystemExit(f"{d}: player {pid} has {gp} games in one day; a day must be one game")
            base = next(iter(tabs.values()))
            row = [d, pid, base.get("PLAYER_NAME"), base.get("TEAM_ABBREVIATION")]
            for col, (t, src) in COLUMNS.items():
                rec = tabs.get(t)
                if rec is None or src not in rec:
                    if rec is not None:
                        missing[f"{t}.{src}"] = missing.get(f"{t}.{src}", 0) + 1
                    row.append(None)
                else:
                    row.append(rec[src])
            rows.append(row)
    if missing:
        raise SystemExit(f"NBA.com's answers lack columns the bundle expects: {missing}")
    doc = {"schema": 1, "sport": "nba", "table": "tracking_games", "season": a.season, "through": days[-1],
           "columns": ["date", "player_id", "player", "team", *COLUMNS], "rows": rows, "days": len(days)}
    os.makedirs(os.path.join(a.out, "games"), exist_ok=True)
    path = os.path.join(a.out, "games", f"{a.season}.json.gz")
    with open(path, "wb") as f, gzip.GzipFile(fileobj=f, mode="wb", mtime=0, filename="") as g:
        g.write(json.dumps(doc, separators=(",", ":")).encode())
    log(f"bundled {len(rows)} player-games from {len(days)} days (through {days[-1]}) to {path}")
    return 0


def cmd_check(a):
    """Sum of the saved days against NBA.com's season totals, player by player, every counted column."""
    folder = os.path.join(a.root, a.season)
    days = sorted(d for d in os.listdir(folder) if os.path.exists(os.path.join(folder, d, "done.json")))
    every = list(game_days(a.season))
    gaps = [d for d in every if d not in days and d < days[-1]]
    if gaps:
        log(f"not checked: {len(gaps)} game day(s) before {days[-1]} are not saved, e.g. {gaps[:5]}")
        return 1
    sums, games = {}, {}
    for d in days:
        for pid, tabs in day_rows(a.root, a.season, d).items():
            for t, rec in tabs.items():
                games[(t, pid)] = games.get((t, pid), 0) + int(rec.get("GP") or 0)
                for col, (tt, src) in COLUMNS.items():
                    if tt == t and col not in NOT_SUMMED and rec.get(src) is not None:
                        k = (col, pid)
                        sums[k] = sums.get(k, 0) + rec[src]
    bad, n = [], 0
    for name, mod, cls, extra in TABLES:
        h, rows = result_set(ask(mod, cls, params_for(a.season, extra, None) | dict(
            date_to_nullable=_mdy(dt.date.fromisoformat(days[-1])))))
        for r in rows:
            rec = dict(zip(h, r))
            pid = int(rec["PLAYER_ID"])
            if int(rec.get("GP") or 0) != games.get((name, pid), 0):
                bad.append(f"{name} {rec['PLAYER_NAME']}: {rec.get('GP')} games in the season table, {games.get((name, pid), 0)} days saved")
            for col, (t, src) in COLUMNS.items():
                if t != name or col in NOT_SUMMED:
                    continue
                n += 1
                want, got = rec.get(src) or 0, sums.get((col, pid), 0)
                # time and distance come rounded per day; counts must match exactly
                tol = 0.01 * max(1, int(rec.get("GP") or 0)) if isinstance(want, float) else 0
                if abs(want - got) > tol + 1e-9:
                    bad.append(f"{name} {rec['PLAYER_NAME']} {src}: season {want}, days add to {round(got, 3)}")
    log(f"checked {n} player-season totals through {days[-1]} against NBA.com: {len(bad)} off")
    for b in bad[:25]:
        log("  " + b)
    return 1 if bad else 0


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
    ap.add_argument("cmd", choices=["fetch", "bundle", "check", "probe"])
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
    return {"fetch": cmd_fetch, "bundle": cmd_bundle, "check": cmd_check, "probe": cmd_probe}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
