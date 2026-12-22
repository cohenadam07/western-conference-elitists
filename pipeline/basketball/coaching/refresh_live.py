"""
refresh_live.py — the season in progress, after a slate: fetch the day's new ESPN games, read
them, and rebuild the site's coaching files in merge mode (the other seasons come from their
saved bundles, so the output is what a full build would write).

    python3 refresh_live.py [--season 2026-27] [--public ../../../public] [--out <out dir>] [--tracking <dir>]

Runs in the cloud inside basketball-savant-cloud.yml (cloud_run.sh calls it after the
NBA Savant refresh, continue-on-error) and on the Mac. --tracking points at the Mac's
latest upload of the NBA's tables (branch tracking-data), which nbatables.py reads when a
table is not in the local cache; without it the live season's tracking, hustle, Synergy and
zone rows stay empty until the next upload.

The saved bundles (<out>/bundles/<season>.pkl) must exist for the finished seasons: a full
build writes them. Where they are missing (a fresh cloud runner), the run says so and skips
the rebuild rather than publish pools computed from one season.
"""
import argparse
import datetime as dt
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, ".."))


def season_label(y):
    return f"{y}-{str(y + 1)[2:]}"


def current_season():
    t = dt.date.today()
    return season_label(t.year if t.month >= 10 else t.year - 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--season", default=current_season())
    ap.add_argument("--public", default=os.path.join(HERE, "..", "..", "..", "public"))
    ap.add_argument("--out", default=os.environ.get("BCS_OUT") or os.path.expanduser("~/Basketball-Savant/out/bcs"))
    ap.add_argument("--tracking", default=None)
    ap.add_argument("--standing", action="store_true",
                    help="only the standing check, strict, on --public, and every processed season's fives under --out "
                         "(the Mac, before it commits past seasons' files)")
    a = ap.parse_args()
    if a.standing:
        return standing_cli(a.public, a.out)
    os.environ["BCS_OUT"] = a.out
    if a.tracking:
        os.environ["BCS_NBA_TABLES"] = a.tracking
    import espn_games as G
    import process as P
    bundles = os.path.join(a.out, "bundles")
    have = sorted(f[:7] for f in os.listdir(bundles)) if os.path.isdir(bundles) else []
    if len(have) < 20:
        print(f"refresh_live: only {len(have)} saved bundles under {bundles}; a full build (build.py) must run first. Nothing rebuilt.")
        return 0
    if not os.path.exists(os.path.join(a.out, "registry.json")):
        print("refresh_live: no registry.json; run registry.py first. Nothing rebuilt.")
        return 0
    print(f"=== coaching refresh {a.season} ({dt.datetime.now():%Y-%m-%d %H:%M})", flush=True)
    G.fetch(a.season)
    try:                                          # the line where the game page has none (B22); a failure costs the line, not the refresh
        G.fetch_core_odds(a.season)
    except Exception as e:  # noqa
        print(f"core odds: failed ({repr(e)[:120]})")
    P.process(a.season, force=True)
    # With/Without for the season in progress: failing costs that panel a night, never the refresh.
    try:
        import withwithout as WW
        WW.build_season(a.season, public=a.public)
    except Exception as e:  # noqa
        print(f"with/without: failed ({repr(e)[:120]})")
    # the head coach of the day's games: the registry's schedule comes from the NBA game logs, which
    # the cloud cannot pull; registry.py is a Mac step. Games the registry has not seen yet fall to
    # the tenure that covers the date (the coach of record for the team), see build.pass_one.
    rc = subprocess.call([sys.executable, "-u", os.path.join(HERE, "build.py"), "--public", a.public, "--out", a.out, "--refresh", a.season])
    if rc == 0:
        rc = check_data_room(a.public, a.season)
    print(f"=== coaching refresh done rc={rc}")
    return rc


def newest_date(path):
    """The newest date a Data Room table file covers (its `through` stamp, else the newest `date`
    in its rows), or None."""
    import gzip
    import json
    try:
        d = json.loads(gzip.decompress(open(path, "rb").read()))
        if d.get("through"):
            return d["through"]
        i = d["columns"].index("date")
        return max((r[i] for r in d["rows"] if r[i]), default=None)
    except Exception:  # noqa
        return None


def cards_through(public):
    """The date NBA Savant's season cards (savant-current.json) run through: None when there is no
    file, and an alarm and None when it cannot be read, so the checks after it still run."""
    path = os.path.join(public, "savant-current.json")
    if not os.path.exists(path):
        return None
    try:
        return json.load(open(path)).get("through")
    except (OSError, ValueError) as e:
        print(f"::error::NBA Coaching Savant: cannot read the cards' date in {path}: {e}")
        return None


def game_log(season):
    """(the NBA's regular-season game log for the season as a DataFrame or None, where it was read or why not,
    whether its absence is an error). Read from the Mac's upload (BCS_NBA_TABLES: its manifest's game_log names
    the file) when the cloud has one, else from the engine's cache on the Mac: on its own, not through the build's
    registry.game_logs, so a build that stops reading the log (B77) is caught rather than excused. Its absence is an
    error everywhere but in an upload from before the Mac's export shipped the log (a manifest with no game_log key
    at all): the build then has no NBA id for any game, and the last good coaching files beat that."""
    import gzip
    import io
    import json
    import pandas as pd
    up = os.environ.get("BCS_NBA_TABLES")
    if up:
        try:
            m = json.load(open(os.path.join(up, "manifest.json")))
        except (OSError, ValueError):
            return None, "the Mac's upload has no manifest", True
        if "game_log" not in m:
            return None, "the Mac's upload is from before its export shipped the NBA's game log", False
        key = (m.get("game_log") or {}).get("Regular Season", {}).get("key") if m.get("season") == season else None
        q = os.path.join(up, f"{key}.json.gz") if key else None
        if not q or not os.path.exists(q):
            return None, f"the Mac's upload (season {m.get('season')}) carries no {season} game log", True
        return pd.read_json(io.StringIO(gzip.open(q).read().decode())), "the Mac's upload", True
    import savant_engine as E
    import registry as RG
    key = E._key("LeagueGameLog", dict(season=season, season_type_all_star="Regular Season", player_or_team_abbreviation="T"), 0)
    p = os.path.join(RG.SAVANT, "cache", key + ".json")
    if not os.path.exists(p):
        return None, "no game log in the engine's cache", True
    return pd.read_json(p), "the engine's cache", True


def other_logs(season):
    """B152: {"PO": the NBA's playoff game log, "PI": its play-in log} for the season, each where it is found: in the
    Mac's upload (its manifest's game_log names the files) when the cloud has one, else in the engine's cache. Neither
    is required (a season's play-in and playoffs come in April); a log that is found holds those games to it."""
    import gzip
    import io
    import json
    import pandas as pd
    out = {}
    up = os.environ.get("BCS_NBA_TABLES")
    for st, kind in (("Playoffs", "PO"), ("PlayIn", "PI")):
        try:
            if up:
                m = json.load(open(os.path.join(up, "manifest.json")))
                key = ((m.get("game_log") or {}).get(st) or {}).get("key") if m.get("season") == season else None
                q = os.path.join(up, f"{key}.json.gz") if key else None
                df = pd.read_json(io.StringIO(gzip.open(q).read().decode())) if q and os.path.exists(q) else None
            else:
                import savant_engine as E
                import registry as RG
                key = E._key("LeagueGameLog", dict(season=season, season_type_all_star=st, player_or_team_abbreviation="T"), 0)
                p = os.path.join(RG.SAVANT, "cache", key + ".json")
                df = pd.read_json(p) if os.path.exists(p) else None
        except (OSError, ValueError):
            df = None
        if df is not None and len(df):
            out[kind] = df
    return out


def nba_gids_check(games_path, stints_path, log_df, required=True, others=None):
    """The NBA's game ids in the season's Data Room games and stints. -> (problems, warnings)
    B77: with the NBA's log (log_df), every regular-season team-game dated on or before its last date carries the NBA
    id (the cloud's games had ids for 88 of 410 in 2026-27), and every id is the log's game: on the log's date (a day
    either side, for ESPN's dates abroad) between the same two teams. Without the log, regular-season games before
    the table's newest date that lack the id are an error, or a warning when the log is not required (game_log).
    Always: an id is the NBA's form (00 and eight digits) and sits on exactly the two rows of one ESPN game.
    B76: a game's stints carry the id its games rows have (the neutral-site games the NBA lists with two visitors
    had none there).
    B152: others ({"PO": log, "PI": log}, other_logs) holds the playoff and play-in games to their own logs the same
    way: every one dated on or before its log's last date carries the id, and the id is that log's game. Until Dec
    2026 the build never read the play-in log for ids, and none of the 37 play-in games of 2019-20 to 2025-26 had one."""
    import datetime as dt
    import gzip
    import json
    import re
    from collections import defaultdict
    import teams as TM
    g = json.loads(gzip.decompress(open(games_path, "rb").read()))
    c = g["columns"]
    at = lambda r, k: r[c.index(k)]  # noqa: E731
    rows = [r for r in g["rows"] if at(r, "type") == "RS"]
    problems, warnings = [], []
    bad_form = sorted({str(at(r, "nba_gid")) for r in g["rows"] if at(r, "nba_gid") is not None
                       and not (isinstance(at(r, "nba_gid"), str) and re.fullmatch(r"00\d{8}", at(r, "nba_gid")))})
    if bad_form:
        problems.append(f"{len(bad_form)} id(s) not in the NBA's form (00 and eight digits): {', '.join(bad_form[:8])}")
    on = defaultdict(list)
    for r in g["rows"]:
        if at(r, "nba_gid"):
            on[str(at(r, "nba_gid"))].append(r)
    split = sorted(k for k, rs in on.items() if len(rs) != 2 or len({(str(at(x, "gid")), at(x, "date")) for x in rs}) != 1)
    if split:
        problems.append(f"{len(split)} id(s) not on exactly the two rows of one game: "
                        + ", ".join(f"{k} ({len(on[k])} rows)" for k in split[:8]))
    def against(df, kind, name):
        """The rows of one game type held to the NBA's log of that type: the ids missing, and the ids that are another game."""
        through = str(df["GAME_DATE"].max())[:10]
        log = defaultdict(lambda: [None, set()])
        for r in df.itertuples(index=False):
            e = log[str(r.GAME_ID).zfill(10)]
            e[0] = str(r.GAME_DATE)[:10]
            e[1].add(TM.FRANCHISES.get(int(r.TEAM_ID)) or TM.franchise(r.TEAM_ABBREVIATION))
        miss = sorted({(at(r, "date"), at(r, "gid")) for r in g["rows"] if at(r, "type") == kind
                       and at(r, "date") and at(r, "date") <= through and not at(r, "nba_gid")})
        if miss:
            problems.append(f"{len(miss)} {name} game(s) through {through} without the NBA's id: "
                            + ", ".join(f"{d} {x}" for d, x in miss[:8]))
        wrong = []
        for k, rs in on.items():
            if not any(at(x, "type") == kind for x in rs):
                continue
            e = log.get(k)
            day = at(rs[0], "date")
            near = e and e[0] and day and abs((dt.date.fromisoformat(day) - dt.date.fromisoformat(e[0])).days) <= 1
            if not e or not near or {at(x, "team") for x in rs} != e[1]:
                if e or day <= through:     # an id newer than the log can't be checked against it
                    wrong.append(f"{k} on {day} {'/'.join(sorted(str(at(x, 'team')) for x in rs))}"
                                 + (f" is {e[0]} {'/'.join(sorted(map(str, e[1])))} in the NBA's log" if e else " is not in the NBA's log"))
        if wrong:
            problems.append(f"{len(wrong)} {name} id(s) that are another game in the NBA's log: {', '.join(wrong[:6])}")

    for kind, name in (("PO", "playoff"), ("PI", "play-in")):
        if (others or {}).get(kind) is not None and len(others[kind]):
            against(others[kind], kind, name)
    if log_df is not None and len(log_df):
        against(log_df, "RS", "regular-season")
    else:
        newest = max((at(r, "date") for r in rows if at(r, "date")), default=None)
        miss = sorted({(at(r, "date"), at(r, "gid")) for r in rows if newest and at(r, "date") < newest and not at(r, "nba_gid")})
        if miss:
            (problems if required else warnings).append(f"{len(miss)} regular-season game(s) before {newest} without the NBA's id, and no NBA game log to "
                            f"fill them (B77): " + ", ".join(f"{d} {x}" for d, x in miss[:6]))
    nba_of = {str(at(r, "gid")): at(r, "nba_gid") for r in g["rows"] if at(r, "nba_gid") and at(r, "gid")}
    if os.path.exists(stints_path):
        st = json.loads(gzip.decompress(open(stints_path, "rb").read()))
        sc = st["columns"]
        lost = sorted({str(r[sc.index("gid")]) for r in st["rows"]
                       if str(r[sc.index("gid")]) in nba_of and r[sc.index("nba_gid")] != nba_of[str(r[sc.index("gid")])]})
        if lost:
            problems.append(f"{len(lost)} game(s) whose stints lack the NBA id the games table gives them: {', '.join(lost[:8])}")
    return problems, warnings


def check_data_room(public, season):
    """Did the build publish the games the refresh read? The newest ESPN final processed for the
    season against the newest date in each Data Room table written to public/bcs/data. Until Nov
    2026 the build skipped the season in the cloud without a word (rc=0) and the Data Room sat on
    the Mac's last rows; now that is an error the log and the Control Room can see."""
    import process as P
    proc = P.load(season)
    want = max((g["date"] for g in (proc or {}).get("games", []) if g.get("stype") in (2, 3, 5)), default=None)
    if not want:
        return 0
    # a man ESPN has minutes for and no NBA id: an alarm, published either way (B141). The rotation
    # and units keep him under a stand-in, apart from his own NBA id's rows. Ahead of the Data Room
    # dates, so a night the Data Room is behind still names him
    split = ids_check(proc, cards_through(public))
    for p in split[:20]:
        print(f"::error::NBA Coaching Savant players {season}: {p}")
    if not split:
        print(f"  players {season}: every man with regular-season minutes in the ESPN games has an NBA id (B141)")
    bad = []
    # the games table must reach the newest final; the play-by-play tables may sit a day short
    # (a night whose last game came with no play-by-play has no stints for that date)
    floor = (dt.date.fromisoformat(want) - dt.timedelta(days=1)).isoformat()
    for table in ("games", "stints", "units", "rotation", "decisions"):
        got = newest_date(os.path.join(public, "bcs", "data", table, f"{season}.json.gz"))
        print(f"  Data Room {table} {season}: through {got}")
        if got is None or got < (want if table == "games" else floor):
            bad.append(f"{table} through {got}")
    if bad:
        print(f"::error::NBA Coaching Savant Data Room {season} is behind the ESPN games it read (through {want}): {', '.join(bad)}")
        return 4
    problems = game_ids_check(os.path.join(public, "bcs", "data", "games", f"{season}.json.gz"), proc)
    if problems:
        for p in problems[:20]:
            print(f"::error::NBA Coaching Savant games {season}: {p}")
        return 4
    print(f"  Data Room games {season}: every game id on two rows, one per team, one date; regular season = the ESPN finals read")
    problems, n = finals_check(os.path.join(public, "bcs", "data", "games", f"{season}.json.gz"), season)
    if problems:
        for p in problems[:20]:
            print(f"::error::NBA Coaching Savant finals {season}: {p}")
        return 4
    print(f"  Data Room games {season}: " + (f"every final equals Basketball Savant's settled box ({n} games) (B74)" if n
                                            else "finals not compared, no Basketball Savant copy of the games here"))
    problems = stints_check(os.path.join(public, "bcs", "data", "stints", f"{season}.json.gz"),
                            os.path.join(public, "bcs", "data", "games", f"{season}.json.gz"))
    if problems:
        for p in problems[:20]:
            print(f"::error::NBA Coaching Savant stints {season}: {p}")
        return 4
    print(f"  Data Room stints {season}: every stints_ok game's stints add up to its final score, five a side")
    problems = sides_check(proc)
    if problems:
        for p in problems[:20]:
            print(f"::error::NBA Coaching Savant stints {season}: {p}")
        return 4
    print(f"  stints {season}: every man in a five is one the game's box score lists for that team (B145)")
    problems = repeats_check(proc)
    if problems:
        for p in problems[:20]:
            print(f"::error::NBA Coaching Savant box score {season}: {p}")
        return 4
    print(f"  box score {season}: no man listed twice that the plays cannot settle (B148)")
    problems = points_check(proc)
    if problems:
        for p in problems[:20]:
            print(f"::error::NBA Coaching Savant possessions {season}: {p}")
        return 4
    print(f"  possessions {season}: every one is worth 0 to {POSS_MAX} points (B279)")
    problems = rotation_check(os.path.join(public, "bcs", "data", "rotation", f"{season}.json.gz"),
                              os.path.join(public, "bcs", "data", "stints", f"{season}.json.gz"))
    if problems:
        for p in problems[:20]:
            print(f"::error::NBA Coaching Savant rotation {season}: {p}")
        return 4
    print(f"  Data Room rotation {season}: every team-game's minutes are five men for the length of the game")
    problems = pages_check(public, season)
    if problems:
        for p in problems[:20]:
            print(f"::error::NBA Coaching Savant pages {season}: {p}")
        return 4
    print(f"  pages {season}: lines on the season's finals, every record up with the games, career percentiles 1-99 in board order")
    problems = moves_check(public, season)
    if problems:
        for p in problems[:20]:
            print(f"::error::NBA Coaching Savant coaching moves {season}: {p}")
        return 4
    print(f"  coaching moves {season}: every known hire and firing of the season is in the games (B83)")
    log_df, where, required = game_log(season)
    others = other_logs(season)
    problems, warnings = nba_gids_check(os.path.join(public, "bcs", "data", "games", f"{season}.json.gz"),
                                   os.path.join(public, "bcs", "data", "stints", f"{season}.json.gz"), log_df, required, others)
    for w in warnings:
        print(f"::warning::NBA Coaching Savant NBA game ids {season}: {w}")
    if problems:
        for p in problems[:20]:
            print(f"::error::NBA Coaching Savant NBA game ids {season}: {p}")
        return 4
    print(f"  NBA game ids {season}: " + (f"every regular-season game through the NBA's log ({where}) carries its own NBA id (B77)"
                                          if log_df is not None else f"not checked against the NBA's log, {where}")
          + "".join(f"; every {n} game through the NBA's {n} log too (B152)" for k, n in (("PO", "playoff"), ("PI", "play-in")) if k in others)
          + "; each id on the two rows of one game; every game's stints carry the id its games row has (B76)")
    r = standing_check(public, live=season, minimums=STANDING_MINIMUMS)
    for n in r["notes"]:
        print(f"  standing check: {n}")
    for w in r["warnings"][:20]:                # another season's files: the cloud did not write them and cannot mend them
        print(f"::warning::NBA Coaching Savant standing check (a past season, not this refresh's): {w}")
    if r["problems"]:
        for p in r["problems"][:20]:
            print(f"::error::NBA Coaching Savant standing check: {p}")
        return 4
    print(f"  standing check, every season ({', '.join(f'{v} {k}' for k, v in r['covered'].items())}): transition share, "
          "threes and pace, a coach on every game, challenges, tempo control, Basketball-Reference rows (B09 B14 B17 B24 B25 B26 B28 B92 B94)")
    return 0


# Challenge faults a published season may still carry until it is rebuilt: (season, gid, team, period, clock) -> bug.
# The nine of B92 (one announcement ESPN logged twice) and B94 (an announcement under the wrong team's name) went with
# the Dec 22 2026 rebuild of every past season, so any such fault is a problem again.
KNOWN_CHALLENGE_FAULTS = {}
LIVE_TAIL_DAYS = 14     # how long the season in progress may run past the registry's last coached date (see B26 below)
# What the files held on Dec 10 2026, less a margin: fewer means a column, kind or folder was renamed and a check went
# quiet (review of Dec 10). Held every night with the check, and by tests_standing.Published.
STANDING_MINIMUMS = {"game seasons": 31, "season averages": 24, "challenge seasons": 8, "challenges": 8000,
                     "coach pages": 400, "ranked tempo control": 90, "pre-1996-97 head coaches": 215,
                     "files matched to the games": 75}

# Games the coaching files hold that the season's games file does not: (season, gid) -> bug. The one there was, the 2023
# In-Season Tournament final (B157), went with the same rebuild.
KNOWN_EXTRA_GAMES = {}


def standing_check(public, live=None, known=KNOWN_CHALLENGE_FAULTS, in_progress=None, minimums=None, known_games=KNOWN_EXTRA_GAMES):
    """Item 2a of Phase 3 (Dec 2026): the fixed bugs whose only check was a test run by hand, held on the published
    files of every season. Each bound was measured on the Dec 10 2026 files; the measurement and the bug's own value
    are written beside it.
    -> {"problems", "warnings", "notes", "covered"}. With `live` (the season the cloud refresh just rebuilt), a fault in
    that season or in the coach pages (which every refresh rewrites) is a problem and stops the publish; a fault in
    another season's games or decisions is a warning: the cloud did not write it (past seasons arrive from the Mac's
    full build) and cannot mend it, so stopping would only freeze the season in progress. Without `live` (the Mac,
    before it commits past seasons: `refresh_live.py --standing`; the tests) every fault is a problem. A known case is
    a note, and a known case that is gone is a note saying to take it out. `covered` counts what was checked, so a
    renamed column or kind cannot turn the check into a silent pass.
      * B09/B24: a season's league-average transition share (trans_share; o_trans_share, its mirror) between 0.135
        (0.12 from 2017-18) and 0.21, once it has 300 regular-season team-games. Fixed, 2002-03 to 2016-17: 0.1397 to
        0.1586; 2017-18 to 2026-27: 0.167 to 0.180. The bugs: B09 0.096 (2026-27); B24 0.114 to 0.130 before 2017-18
        (a bound of 0.12 missed 7 of those 15 seasons; review of Dec 10). From 2017-18 B24's values and the fixed ones
        overlap by design, so 0.12 there only catches B09's kind.
      * B17: no team-game with a three-point rate of exactly 0 (a blank is a game without play-by-play); a season's
        average pace between 85 and 110 and at most 2% of its team-games under 80, once it has 300. 2002-03 to
        2026-27: no zero; pace 91.8 to 101.1; at most 18 team-games under 80 (0.7%). The bug, 2002-03: 2,143 zeros
        (regular season and playoffs), average pace 74.4, 528 of 2,378 under 80.
      * B26: every regular-season, play-in and playoff team-game has a coach (1996-97 on) and a game id (2002-03 on).
        None without. The bug: the 6 play-in losers a season from 2020-21, inside dates the other games had coaches
        for. The season in progress (`live`, else `in_progress`, the season of today's date) may have team-games
        without a coach only after the last date any game of it has one, for LIVE_TAIL_DAYS: a game's coach comes
        from the tenures the Mac's registry.py reads, by hand, so a new season has none until it runs (8 team-games
        without on Oct 28 2026, 38 by Nov 1; review of Dec 10: a count of 4 stopped every season's first nights).
        One without inside the covered dates is B26's shape and stops, the night it appears. (The first builds of
        2026-27 held 8 such team-games on Oct 27 and 38 on Oct 27-29, all after Oct 26, the last date with whole rows.)
      * B14, B92, B94: at most two challenges by a team in a game; no announcement twice (two by a team in one period
        within half a second, B92); no challenge without a result on the instant (half a second) of the other team's
        result (B94); at most 2% of a season's challenges with no result, once it has 400. 2019-20 to 2026-27: at
        most two; the known cases; 0.1 to 1.3% without a result. The bugs: 44 doubles in 2024-25; 3.8 to 7.7% with
        no result (up to 124 a season). Not checked, measured and dropped (Dec 10): one challenge per team-game before
        2023-24, when the rule allowed one (9 team-games today carry two with results in ESPN's own text, and which of
        them is wrong cannot be told); the team named in the challenge's text against the row's team (0 mismatches
        today and before the bug squash alike: B14's rows carried the announcing team's own text).
      * B25: every ranked career tempo control (tempo_ctl) between 0 and 100%. 6.0 to 84.8 over 95 ranked coaches
        (unranked small samples run to 175). The bug: Bill Cartwright 197.2, ranked.
      * B28: every head coach whose first season is before 1996-97 has Basketball-Reference season rows before
        1996-97. All 215 do. The bug: Season by season empty for every one of them.
      * B157: every game id in a season's rotation, stints and decisions files (2002-03 on) is a game of that season's
        games file. On Dec 19 2026 all are but one, 75 files: the 2023 In-Season Tournament final (401607495), which
        the NBA does not count and the games file leaves out, in 2023-24's three (Lakers and Pacers with 83 games).
        While the games file has team-games without a game id (B26: the season in progress, before registry.py reads
        its newest nights), as many unmatched games as those are a note."""
    import collections
    import datetime
    import glob
    import gzip
    import json
    problems, warnings, notes = [], [], []
    covered = collections.Counter()
    in_progress = in_progress or current_season()

    def fault(season, msg):
        (warnings if live and season and season != live else problems).append(msg)

    load = lambda p: json.loads(gzip.decompress(open(p, "rb").read()))
    for gp in sorted(glob.glob(os.path.join(public, "bcs", "data", "games", "*.json.gz"))):
        s_ = os.path.basename(gp)[:7]
        d = load(gp)
        ix = {c: i for i, c in enumerate(d["columns"])}
        need = ["type", "date", "team", "coach"] + (["gid", "fg3r", "pace", "trans_share", "o_trans_share"] if s_ >= "2002-03" else [])
        gone = [c for c in need if c not in ix]
        if gone:
            fault(s_, f"{s_}: games file has no {', '.join(gone)} column (renamed?), so it cannot be checked")
            continue
        covered["game seasons"] += 1
        rows = [r for r in d["rows"] if r[ix["type"]] in ("RS", "PO", "PI")]
        covered["team-games"] += len(rows)
        gi = ix.get("gid")                          # no game id column before 2002-03 (no play-by-play)
        bare = [r for r in rows if not r[ix["coach"]] or (gi is not None and not r[gi])]
        tail = []
        if bare and s_ == (live or in_progress):
            whole = [r[ix["date"]] for r in rows if r not in bare]
            last = max(whole) if whole else None    # (on Nov 1 2026 the rows after it had neither coach nor game id)
            tail = [r for r in bare if last is None or r[ix["date"]] > last]
            span = (datetime.date.fromisoformat(max(r[ix["date"]] for r in tail)) -
                    datetime.date.fromisoformat(min(r[ix["date"]] for r in tail))).days if tail else 0
            if span > LIVE_TAIL_DAYS:
                fault(s_, f"{s_}: {len(tail)} team-games without a coach over {span} days after {last or 'the opener'}: "
                          f"has registry.py run for {s_}? (B26)")
            elif tail:
                notes.append(f"{s_}: {len(tail)} team-game(s) after {last or 'the opener'} without a coach or game id until "
                             f"registry.py reads them (the season in progress may run {LIVE_TAIL_DAYS} days)")
            bare = [r for r in bare if r not in tail]
        if bare:
            fault(s_, f"{s_}: {len(bare)} team-game(s) with no coach or game id, e.g. {bare[0][ix['date']]} {bare[0][ix['team']]} "
                      f"({bare[0][ix['type']]}) (B26)")
        if s_ < "2002-03":
            continue                                # no box score before 2002-03
        zero = [r for r in rows if r[ix["fg3r"]] == 0]
        if zero:
            fault(s_, f"{s_}: {len(zero)} team-game(s) with a three-point rate of 0, e.g. {zero[0][ix['date']]} {zero[0][ix['team']]} (B17)")
        rs = [r for r in rows if r[ix["type"]] == "RS"]
        if len(rs) < 300:
            continue
        covered["season averages"] += 1
        floor = 0.135 if s_ < "2017-18" else 0.12
        for k in ("trans_share", "o_trans_share"):
            v = [r[ix[k]] for r in rs if r[ix[k]] is not None]
            if not v or not floor <= sum(v) / len(v) <= 0.21:
                fault(s_, f"{s_}: league-average {k} {round(sum(v) / len(v), 3) if v else None}, outside {floor}-0.21 (B09/B24)")
        pace = [r[ix["pace"]] for r in rs if r[ix["pace"]] is not None]
        if pace and not 85 <= sum(pace) / len(pace) <= 110:
            fault(s_, f"{s_}: league-average pace {sum(pace) / len(pace):.1f}, outside 85-110 (B17)")
        slow = sum(1 for p in pace if p < 80)
        if slow > 0.02 * len(rs):
            fault(s_, f"{s_}: {slow} of {len(rs)} team-games with pace under 80 (more than 2%) (B17)")
    extra_seen = set()
    for gp in sorted(glob.glob(os.path.join(public, "bcs", "data", "games", "*.json.gz"))):
        s_ = os.path.basename(gp)[:7]
        if s_ < "2002-03":
            continue                                # no ESPN game ids before 2002-03
        d = load(gp)
        if "gid" not in d["columns"]:
            continue                                # said above, with the games file's other columns
        gi = d["columns"].index("gid")
        held = {r[gi] for r in d["rows"] if r[gi]}
        bare = sum(1 for r in d["rows"] if not r[gi])  # team-games without a game id yet: B26 says so, and its games
        for kind in ("rotation", "stints", "decisions"):
            p = os.path.join(public, "bcs", "data", kind, f"{s_}.json.gz")
            if not os.path.exists(p):
                continue
            f = load(p)
            if "gid" not in f["columns"]:
                fault(s_, f"{s_}: {kind} file has no gid column (renamed?), so its games cannot be matched (B157)")
                continue
            covered["files matched to the games"] += 1
            fi = f["columns"].index("gid")
            extra = sorted({r[fi] for r in f["rows"]} - held)
            if extra and len(extra) <= bare:      # cannot be told from these (the season in progress, before registry.py)
                notes.append(f"{s_}: {len(extra)} game(s) in the {kind} file, no more than the {bare} team-game(s) the games "
                             f"file holds without a game id, so not matched until it has them (B26)")
                extra = []
            for g in [g for g in extra if (s_, g) in known_games]:
                if (s_, g) not in extra_seen:
                    notes.append(f"known ({known_games[(s_, g)]}): {s_} {g} is in the coaching files and not the games "
                                 f"file (a game the NBA does not count), until {s_} is processed again")
                extra_seen.add((s_, g))
            extra = [g for g in extra if (s_, g) not in known_games]
            if extra:
                fault(s_, f"{s_}: {len(extra)} game(s) in the {kind} file that the season's games file does not hold, e.g. "
                          f"{extra[0]}: a game the NBA does not count, such as a Cup final? (B157)")
    for k in sorted(set(known_games) - extra_seen):
        notes.append(f"{known_games[k]}'s known game {k} is gone: take it out of KNOWN_EXTRA_GAMES")
    seen = set()

    def known_case(k, what):
        if k in known:
            if k not in seen:
                notes.append(f"known ({known[k]}): {k[0]} {k[1]} {k[2]}, period {k[3]} at {k[4]}: {what}, until {k[0]} is rebuilt")
            seen.add(k)
            return True
        return False

    for dp in sorted(glob.glob(os.path.join(public, "bcs", "data", "decisions", "*.json.gz"))):
        s_ = os.path.basename(dp)[:7]
        d = load(dp)
        ix = {c: i for i, c in enumerate(d["columns"])}
        gone = [c for c in ("gid", "team", "kind", "period", "clock", "a") if c not in ix]
        if gone:
            fault(s_, f"{s_}: decisions file has no {', '.join(gone)} column (renamed?), so it cannot be checked")
            continue
        ch = [r for r in d["rows"] if r[ix["kind"]] == "challenge"]
        if not ch:
            continue
        covered["challenge seasons"] += 1
        covered["challenges"] += len(ch)
        per = collections.Counter((r[ix["gid"]], r[ix["team"]]) for r in ch)
        many = [k for k, n in per.items() if n > 2]
        if many:
            fault(s_, f"{s_}: {len(many)} team-game(s) with three or more challenges, e.g. {many[0]} (B14)")
        by = collections.defaultdict(list)
        for r in ch:
            if r[ix["clock"]] is not None:
                by[(r[ix["gid"]], r[ix["period"]])].append((float(r[ix["clock"]]), r[ix["team"]], r[ix["a"]] not in (None, "")))
        for (gid, per_), cl in sorted(by.items()):
            for i, (a, ta, ra) in enumerate(cl):
                for b, tb, rb in cl[i + 1:]:
                    if abs(a - b) > 0.5:
                        continue
                    if ta == tb:
                        if not known_case((s_, gid, ta, per_, a), "one challenge on file twice"):
                            fault(s_, f"{s_}: {gid} {ta} has two challenges in period {per_} at {a} and {b}: one announcement on file twice? (B14/B92)")
                    elif ra != rb:                  # one team's result, the other's bare announcement, one instant
                        t, c = (tb, b) if ra else (ta, a)
                        if not known_case((s_, gid, t, per_, c), "one challenge split between the two teams"):
                            fault(s_, f"{s_}: {gid} {t} has a challenge with no result in period {per_} at {c}, the instant of "
                                      f"the other team's result: one challenge split between the two teams? (B94)")
        nores = sum(1 for r in ch if r[ix["a"]] in (None, ""))
        if len(ch) >= 400 and nores > 0.02 * len(ch):
            fault(s_, f"{s_}: {nores} of {len(ch)} challenges with no result (more than 2%) (B14)")
    for k in sorted(set(known) - seen):
        notes.append(f"{known[k]}'s known case {k} is gone: take it out of KNOWN_CHALLENGE_FAULTS")
    ip = os.path.join(public, "bcs", "index.json")
    if os.path.exists(ip):
        for c in json.load(open(ip))["coaches"]:
            p = os.path.join(public, "bcs", "c", f"{c['id']}.json")
            if not os.path.exists(p):
                continue
            covered["coach pages"] += 1
            page = json.load(open(p))
            t = ((page.get("career") or {}).get("stats") or {}).get("tempo_ctl")
            if isinstance(t, dict) and t.get("pct") is not None and t.get("v") is not None:
                covered["ranked tempo control"] += 1
                if not 0 <= t["v"] <= 100:
                    problems.append(f"{c['id']}: ranked career tempo control {t['v']}%, outside 0-100 (B25)")
            if c.get("hc") and (c.get("first") or "9") < "1996-97":
                covered["pre-1996-97 head coaches"] += 1
                if not any(r["season"] < "1996-97" and r.get("lg") in ("NBA", "BAA") for r in page.get("records") or []):
                    problems.append(f"{c['id']}: first season {c['first']}, and no Basketball-Reference season rows before 1996-97 (B28)")
    else:
        problems.append("no public/bcs/index.json, so the coach pages cannot be checked (B25/B28)")
    for k, n in (minimums or {}).items():
        if covered.get(k, 0) < n:
            problems.append(f"checked {covered.get(k, 0)} {k}, fewer than the {n} the files held on Dec 10 2026: a column, "
                            f"kind or folder renamed, and a check gone quiet?")
    return {"problems": problems, "warnings": warnings, "notes": notes, "covered": dict(covered)}


def _ordinal_ok(n, suffix):
    """The ordinal rule written out again, apart from pipeline/ordinal.py, so a fault there is seen here."""
    return suffix == ("th" if 11 <= n % 100 <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th"))


def _strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from _strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from _strings(v)


def acting_check(pages, fixes):
    """B27 (option C): each acting stint (meta.fixes) stays the head coach of record's. -> problems."""
    out = []
    for fx in fixes:
        ts = (fx["season"], fx["team"])
        cred, act = pages.get(fx["credited"]), pages.get(fx["acting"])
        if cred and ts not in {(r["season"], r["team"]) for r in cred.get("seasons") or []}:
            out.append(f"{fx['credited']}: no {fx['season']} {fx['team']} season on his page, though the {fx['acting']} acting stint's games are his")
        if act and ts in {(r["season"], r["team"]) for r in act.get("seasons") or []} and ts not in {(r["season"], r.get("team")) for r in act.get("records") or []}:
            out.append(f"{fx['acting']}: a {fx['season']} {fx['team']} season on his page from an acting stint (the games are {fx['credited']}'s)")
        for who, pg in ((fx["acting"], act), (fx["credited"], cred)):
            if pg and not any(x["season"] == fx["season"] and x["team"] == fx["team"] and x["acting"] == fx["acting"] and x["credited"] == fx["credited"] for x in pg.get("acting") or []):
                out.append(f"{who}: the {fx['season']} {fx['team']} acting stint ({fx['acting']} for {fx['credited']}) is not listed on his page")
    return out


def pages_check(public, season, min_lines=0.95, slack=4):
    """Wave 3 of the Dec 2026 bug squash, held every night. -> a list of problems, empty when it holds.
      * B22: a line (spread) on 95%+ of the finals of every season from 2015-16 on in the build (not only the
        refresh season: a full build without espn_games.py odds would put 2023-24 back at none, wave 3
        review F5), allowing 4 unlined team-games so a season's first nights do not stop the refresh. ESPN's
        game page had none for 2023-24, 2024-25 and 256 games of 2025-26; espn_games.fetch_core_odds fills
        them from ESPN's core odds feed. A market stat is ranked only on lines for half his games.
      * B02/B23/B19, F1 of the review: the all-time record is the books' record, exactly: Basketball-
        Reference's rows before 1996-97, plus the games, less his acting stints, plus the acting stints the
        books credit to him; the index, the
        search and the Win % board say the same. The header once read Basketball-Reference's record line, a
        refresh or more behind (Mitch Johnson 95-67 against 113-70); the review found Kerr 576-359.
      * B27 (option C): every hand-entered acting stint (meta.fixes) is the head coach of record's: he has the
        team-season on his page, the acting coach has none (unless the books give him one), and both pages list
        the stint under "acting". Until Dec 2026 a one-night fill-in was a head coach of the team (Atkinson,
        Golden State, Feb 12 2024; Adelman, Denver, Jan 17-18 2023), and the GM Savant graded his "hire".
      * B21: each playoff-rate row is his finished seasons since 1996-97, recounted from his page.
      * B03, B04, B05, B18: no menu script or label in a bio; every ordinal on a page or board by the rule;
        each arrival carrying his seasons with the team, its rows as long as those plus the two around them; a ranked
        career stat has 3+ seasons and 150+ games coached inside its window.
      * B01/B08: every career percentile in 1..99 with a pool, every career board in percentile order, and
        the career percentile the ranked average of his season percentiles (A-prime, modules.career_season_ranks):
        - about a tenth of career percentiles at 90+ (5-15%; showing the averages unranked put 1.2% there);
        - each career board led by the top place of its pool (99th for 34+ coaches; the averages led at 78-95);
        - no era in it: across ranked coaches, the rank correlation of a trending stat's career percentile
          with the middle year of his career under 0.5 (ranking raw career values: 0.78-0.97 on these seven);
        - in each stat, a higher average season percentile ("avg" on the page) never a lower career percentile."""
    import glob
    import gzip
    import json
    import re
    out = []
    for gp in sorted(glob.glob(os.path.join(public, "bcs", "data", "games", "*.json.gz"))):
        s_ = os.path.basename(gp)[:7]
        if s_ < "2015-16":
            continue
        d = json.loads(gzip.decompress(open(gp, "rb").read()))
        ix = {c: i for i, c in enumerate(d["columns"])}
        rows = [r for r in d["rows"] if r[ix["type"]] in ("RS", "PO", "PI")]
        si = ix.get("spread")                       # a season with no line at all has no spread column (2023-24 before B22)
        lined = 0 if si is None else sum(1 for r in rows if r[si] is not None)
        if rows and lined < min_lines * len(rows) and len(rows) - lined > slack:
            out.append(f"{s_}: lines on {lined} of {len(rows)} team-games ({100 * lined / len(rows):.1f}%; espn_games.py odds {s_})")
    ip = os.path.join(public, "bcs", "index.json")
    if not os.path.exists(ip):
        return out + ["no index.json"]
    idx = json.load(open(ip))
    thr = {s["key"]: s.get("thr") for s in idx.get("stats") or [] if isinstance(s, dict) and s.get("key")}
    meta = idx.get("meta") or {}
    rules = meta.get("rules") or {}
    pcts, by_stat, pages = [], {}, {}
    ords = re.compile(r"\b(\d+)(st|nd|rd|th)\b")
    for c in idx["coaches"]:
        p = os.path.join(public, "bcs", "c", f"{c['id']}.json")
        if not os.path.exists(p):
            continue
        page = pages[c["id"]] = json.load(open(p))
        car, at = page["career"], page["career"].get("all_time") or {}
        acting_out, acting_in = at.get("acting_out") or [], at.get("acting_in") or []
        before = set(at.get("before") or [])
        for f in ("w", "l", "pw", "pl"):
            want = (sum(r.get(f) or 0 for r in page.get("records") or [] if r["season"] in before and r.get("lg") in ("NBA", "BAA"))
                    + (car.get(f) or 0) - sum(x[f] for x in acting_out) + sum(x[f] for x in acting_in))
            if at.get(f) != want:
                out.append(f"{c['id']}: all-time {at.get('w')}-{at.get('l')} is not the books' record ({f} should be {want}: "
                           f"seasons before 1996-97, the games {car.get('w')}-{car.get('l')}, acting stints out {len(acting_out)} and in {len(acting_in)})")
                break
        # B02/B116: his stints add up to the games on his page. Until Dec 2026 the stints were the registry's (a Mac step,
        # some days old) and every active coach's read a few games short of his header (30 of 195 on Dec 18: Johnson's
        # Spurs 114-70 under 117-70, Daigneault's Thunder 286-219 under 289-219); finished careers always agreed
        st = page.get("stints")
        got = tuple(sum(x.get(f) or 0 for x in st or ()) for f in ("g", "w", "l", "pw", "pl"))
        want = tuple(car.get(f) or 0 for f in ("g", "w", "l", "pw", "pl"))
        if st is not None and got != want:
            out.append(f"{c['id']}: stints {got[1]}-{got[2]} in {got[0]} games (playoffs {got[3]}-{got[4]}) against his games' "
                       f"{want[1]}-{want[2]} in {want[0]} (playoffs {want[3]}-{want[4]})")
        # titles against Basketball-Reference's own remarks, over the seasons it has rows for (a title newer than its
        # scrape is left out of both counts), and the all-time count against the page's rows
        champ = lambda r: (r.get("remarks") or "").startswith(("NBA Champions", "BAA Champions"))   # noqa: E731
        gone = {(x["season"], x["team"]) for x in acting_out}
        rec = {r["season"] for r in page.get("records") or []}
        won = [r["season"] for r in page.get("seasons") or [] if r.get("title") and (r["season"], r["team"]) not in gone]
        pre_t = sum(1 for r in page.get("records") or [] if r["season"] in before and champ(r))
        if pre_t + len(won) != (at.get("titles") or 0):
            out.append(f"{c['id']}: {at.get('titles')} titles against {pre_t + len(won)} on his season rows")
        if sum(1 for r in page.get("records") or [] if champ(r)) != pre_t + sum(1 for s_ in won if s_ in rec):
            out.append(f"{c['id']}: titles on his season rows differ from Basketball-Reference's remarks")
        for f, cf in (("all_w", "w"), ("all_l", "l"), ("titles", "titles")):
            if f in c and c[f] != at.get(cf):
                out.append(f"{c['id']}: the index's {f} {c[f]} against the page's {at.get(cf)}")
        for k2 in ("birthplace", "college", "high_school"):
            v2 = (page.get("bio") or {}).get(k2) or ""
            if re.search(r"sr_menus|More coach info|function\s*\(|Relatives|High Schools?\s*:|College\s*:", v2):
                out.append(f"{c['id']}: bio {k2} carries page text: {v2[:60]!r}")
        for t in _strings([page.get("scouting"), page.get("scouting_season")]):
            for m in ords.finditer(t):
                if not _ordinal_ok(int(m.group(1)), m.group(2)):
                    out.append(f"{c['id']}: '{m.group(0)}' in {t[:60]!r}"); break
        for a in page.get("arrivals") or []:
            his = sorted({r["season"] for r in page.get("seasons") or [] if r["team"] == a["team"] and a["first_season"] <= r["season"] <= (a.get("last_season") or "")})
            if a.get("seasons") is None or a["seasons"] != his:
                out.append(f"{c['id']}: arrival {a['team']} {a['first_season']} carries seasons {a.get('seasons')} against his {his}")
                continue
            for k2, r in (a.get("rows") or {}).items():
                if len(r["v"]) != len(a["seasons"]) + 2:
                    out.append(f"{c['id']}: arrival {a['team']} {k2} has {len(r['v'])} points for {len(a['seasons'])} seasons and the two around them"); break
        lined_g = sum(r.get("g") or 0 for r in page.get("seasons") or [] if r["season"] >= "2015-16")
        for k, v in car["stats"].items():
            if v.get("pct") is None:
                continue
            if not (1 <= v["pct"] <= 99 and (v.get("pool") or 0) >= 2):
                out.append(f"{c['id']} {k}: career percentile {v['pct']} of pool {v.get('pool')}")
            win = [r for r in page.get("seasons") or [] if r["season"] >= (v.get("first") or "1996-97")]
            ns, ng = len({r["season"] for r in win}), sum(r.get("g") or 0 for r in win)
            if ns < (rules.get("min_career_seasons") or 3) or ng < (rules.get("min_career_games") or 150):
                out.append(f"{c['id']} {k}: ranked on {ns} seasons and {ng} games inside its window, from {v.get('first')}")
            if thr.get(k) and (v.get("n") or 0) < thr[k]:
                out.append(f"{c['id']} {k}: ranked on a sample of {v.get('n')}, under its settle point of {thr[k]}")
            if k in ("w_spread", "ats") and (v.get("n") or 0) < 0.5 * lined_g:      # n: his games with a line
                out.append(f"{c['id']} {k}: ranked on lines for {v.get('n')} of {lined_g} games since 2015-16")
            pcts.append(v["pct"])
            ss = [(int(r["season"][:4]), r.get("g") or 0) for r in page.get("seasons") or [] if r["season"] >= (v.get("first") or "1996-97")]
            g = sum(w for _, w in ss)
            by_stat.setdefault(k, []).append((c["id"], v["pct"], v.get("avg"), sum(y * w for y, w in ss) / g if g else None))
    if len(pcts) >= 500:
        hi = sum(1 for x in pcts if x >= 90) / len(pcts)
        if not 0.05 <= hi <= 0.15:
            out.append(f"career percentiles: {100 * hi:.1f}% at 90+ of {len(pcts)} (a ranked pool puts about 10% there)")

    def ranks(xs):
        order = sorted(range(len(xs)), key=lambda i: xs[i])
        r, i = [0.0] * len(xs), 0
        while i < len(order):
            j = i
            while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
                j += 1
            for t in range(i, j + 1):
                r[order[t]] = (i + j) / 2.0
            i = j + 1
        return r
    for k in ("pace", "fg3r", "o_fg3r", "ortg", "drtg", "ftr", "mid"):
        rows = [(pct, mid) for _, pct, _, mid in by_stat.get(k, []) if mid is not None]
        if len(rows) >= 30:
            a, b = ranks([x[0] for x in rows]), ranks([x[1] for x in rows])
            ma, mb = sum(a) / len(a), sum(b) / len(b)
            den = (sum((x - ma) ** 2 for x in a) * sum((y - mb) ** 2 for y in b)) ** 0.5
            r = sum((x - ma) * (y - mb) for x, y in zip(a, b)) / den if den else 0.0
            if abs(r) >= 0.5:
                out.append(f"career {k}: rank correlation {r:+.2f} with the middle year of the career over {len(rows)} coaches (a league trend read as style)")
    for k, rows in by_stat.items():
        rows = sorted((x for x in rows if x[2] is not None), key=lambda x: (x[2], x[1]))
        for i in range(1, len(rows)):
            if rows[i][2] > rows[i - 1][2] and rows[i][1] < rows[i - 1][1]:
                out.append(f"career {k}: {rows[i][0]} averages {rows[i][2]} in his seasons and ranks {rows[i][1]}, below {rows[i - 1][0]} ({rows[i - 1][2]}, {rows[i - 1][1]})")
                break
    out += acting_check(pages, meta.get("fixes") or [])
    for b in idx["leaders"]:
        rows = b["rows"]
        if b["id"] == "winpct":
            for r in rows:
                at = ((pages.get(r["id"]) or {}).get("career") or {}).get("all_time") or {}
                if at and (r.get("w"), r.get("l")) != (at.get("w"), at.get("l")):
                    out.append(f"board winpct: {r['name']} {r.get('w')}-{r.get('l')} against his page's {at.get('w')}-{at.get('l')}"); break
        if b["id"] == "playoff_rate":
            for r in rows:
                pg = pages.get(r["id"])
                if not pg:
                    continue
                at = pg["career"].get("all_time") or {}
                gone = {(x["season"], x["team"]) for x in at.get("acting_out") or []}
                live = {x["season"] for x in pg.get("seasons") or [] if x.get("in_progress")}
                own = [x for x in pg.get("seasons") or [] if (x["season"], x["team"]) not in gone and x["season"] not in live]
                done = {x["season"] for x in own} | {x["season"] for x in at.get("acting_in") or [] if x["season"] not in live}
                made = {x["season"] for x in own if x.get("pg")} | {x["season"] for x in at.get("acting_in") or [] if x["season"] in done and x.get("pg")}
                if (r.get("made"), r.get("seasons")) != (len(made), len(done)):
                    out.append(f"board playoff_rate: {r['name']} {r.get('made')} of {r.get('seasons')} against {len(made)} of {len(done)} finished seasons on his page"); break
        for r in rows:
            for m in ords.finditer(r.get("display") or ""):
                if not _ordinal_ok(int(m.group(1)), m.group(2)):
                    out.append(f"board {b['id']}: '{m.group(0)}' in {r['name']}'s row"); break
        if rows and all(r.get("pct") is not None for r in rows):
            for i in range(1, len(rows)):
                if rows[i]["pct"] > rows[i - 1]["pct"]:
                    out.append(f"board {b['id']}: row {i + 1} ({rows[i]['name']}, {rows[i]['pct']}) above row {i} ({rows[i - 1]['pct']})")
                    break
            n = len(rows)
            top = int(min(99, max(1, round(100.0 * (n - 0.5) / n))))
            if n >= 2 and rows[0]["pct"] != top and rows[1]["pct"] != rows[0]["pct"]:
                out.append(f"board {b['id']}: led at the {rows[0]['pct']} percentile by {rows[0]['name']}; the top of a pool of {n} is {top}")
    return out


def moves_check(public, season, moves=None):
    """B83 (Dec 2026): no known coaching move of the season ahead of the published games. registry.br_behind on the
    tenures the build wrote (coaches.json) and the season's games table: a departure whose man still has games after
    it, or a hire or interim with none. Sacramento fired Doug Christie on Dec 3 2026 and named Mike Woodson interim;
    until build.late_moves every Kings game after it was still Christie's (Dec 18: 25 of 25)."""
    import gzip
    import json
    import registry as RG
    cp = os.path.join(public, "bcs", "data", "coaches.json")
    gp = os.path.join(public, "bcs", "data", "games", f"{season}.json.gz")
    if not (os.path.exists(cp) and os.path.exists(gp)):
        return [f"moves: no {'coaches.json' if not os.path.exists(cp) else 'games table'} for {season}"]
    tenures = [t for t in json.load(open(cp)).get("tenures") or [] if t["season"] == season]
    g = json.loads(gzip.decompress(open(gp, "rb").read()))
    ix = {c: i for i, c in enumerate(g["columns"])}
    logs = {season: [dict(team=r[ix["team"]], date=r[ix["date"]]) for r in g["rows"] if r[ix["type"]] in ("RS", "PO")]}
    return [f"moves: {b['team']} {b['coach']} ({b['move']} {b['date']}): {b['note']}, {b['games_after']} game(s)"
            for b in RG.br_behind(tenures, logs, moves)]


def finals_check(path, season, ref_root=None):
    """B74: every team's final in the games table against the players' points in Basketball Savant's settled copy of the
    same ESPN game (espn_games.ref_game). The fetch has already pulled again any game where the two disagreed, so what
    is left is ESPN itself changing a box after Basketball Savant took it. -> (problems, games compared)."""
    import gzip
    import json
    import espn_games as G
    try:
        d = json.loads(gzip.decompress(open(path, "rb").read()))
    except FileNotFoundError:
        return [], 0
    ix = {c: i for i, c in enumerate(d["columns"])}
    rows = {}
    for r in d["rows"]:
        rows.setdefault(str(r[ix["gid"]]), {})[r[ix["team"]]] = r[ix["pts"]]
    out, n = [], 0
    for gid, mine in sorted(rows.items()):
        ref = G.ref_game(season, gid, ref_root)
        if ref is None:
            continue
        n += 1
        theirs = G.box_points(ref)
        if any(theirs.get(t) != v for t, v in mine.items()):
            out.append(f"{gid} ({ref.get('date')}): {mine} on the coaching pages, {theirs} in Basketball Savant's box "
                       f"(ESPN's final there {ref.get('final')})")
    return out, n


def ids_check(proc, cards_through=None):
    """Men with regular-season minutes in the season's ESPN games and no NBA id (B141).

    NBA Savant's cards hold every man who played (2026-27, Dec 19: 499 with minutes in the NBA's own
    game logs, 499 cards), so a stand-in id ("e<ESPN id>") with minutes is a man the matching missed,
    counted apart from his own NBA id in the rotation, the units and on/off. Games after the cards'
    through date are left out: a man can play before his card is made. Playoff-only men are left out
    too: the cards are the regular season's. On the Mac's file of Dec 9 (made against older cards) it
    names 9, Norchad Omier's 86 minutes the most; the cloud's 2026-27 files of Dec 19 (team files,
    rotation, stints, units) hold no stand-in."""
    secs, games, team = {}, {}, {}
    for g in (proc or {}).get("games", []):
        if g.get("stype") != 2 or (cards_through and g.get("date", "") > cards_through):
            continue
        for pid, pl in g["players"].items():
            if str(pid).startswith("e") and (pl.get("sec") or 0) > 0:
                k = (pl.get("name") or str(pid), str(pid))
                secs[k] = secs.get(k, 0) + pl["sec"]
                games[k] = games.get(k, 0) + 1
                team.setdefault(k, set()).add(pl.get("team") or "?")
    return [f"{n} ({'/'.join(sorted(team[(n, i)]))}, ESPN {i[1:]}): {secs[(n, i)] / 60:.1f} minutes in {games[(n, i)]} game{'s' if games[(n, i)] != 1 else ''} "
            f"and no NBA id, so the rotation counts him apart from his NBA Savant card" for n, i in sorted(secs, key=lambda k: -secs[k])]


def game_ids_check(path, proc):
    """The games table against the ESPN games the refresh read: every ESPN id on exactly two rows
    (one per team, one date), and its regular-season ids exactly the regular-season finals read
    (which are NBA Savant's box scores: the same ESPN finals, the same rule for what counts).
    -> a list of problems, empty when it holds.

    Before Dec 2026 the second of two meetings on consecutive days took the first one's id (B10:
    POR-OKC Nov 10/11, MIN-POR Nov 16/17, 2026), and the Data Room's nba.games dropped all four."""
    import gzip
    import json
    from collections import defaultdict
    d = json.loads(gzip.decompress(open(path, "rb").read()))
    ix = {c: i for i, c in enumerate(d["columns"])}
    rows = defaultdict(list)
    for r in d["rows"]:
        if r[ix["gid"]]:
            rows[str(r[ix["gid"]])].append(r)
    out = []
    for gid, rs in rows.items():
        teams = {r[ix["team"]] for r in rs}
        dates = {r[ix["date"]] for r in rs}
        if len(rs) != 2 or len(teams) != 2 or len(dates) != 1:
            where = ", ".join(sorted("%s %s" % (r[ix["team"]], r[ix["date"]]) for r in rs))
            out.append(f"ESPN id {gid} on {len(rs)} rows ({where})")
    have = {g for g, rs in rows.items() if any(r[ix["type"]] == "RS" for r in rs)}
    want = {str(g["gid"]) for g in (proc or {}).get("games", []) if g.get("stype") == 2}
    for g in sorted(want - have):
        out.append(f"regular-season final {g} has no row")
    for g in sorted(have - want):
        out.append(f"regular-season row {g} is not a final the refresh read")
    return out


def sides_check(proc):
    """Men seated in the other team's five (B145): in each stint with time on it, every man in the home
    five that the game's box score lists is listed for the home team, and so for the away five. A man the
    box leaves out is not judged (B13: ESPN's box sometimes drops a man who played). ESPN's 2012-13 feed
    typed some plays as substitutions with the other team's men in them, which seated a Laker in Dallas's
    five (Oct 30 2012); 104 seats in 23 games of 2012-13, and one 2002-03 playoff game, before the fix,
    none after, and none in any season's parse since 2013-14."""
    out = []
    for g in (proc or {}).get("games", []):
        box = {str(k): v.get("team") for k, v in g.get("players", {}).items()}
        # the box score's teams are ESPN's code of the day (SEA in 2002-03); g["home"] is the franchise's
        espn = {bool(t.get("home")): t.get("espn") for t in (g.get("team") or {}).values()}
        home, away = espn.get(True) or g["home"], espn.get(False) or g["away"]
        for s in g.get("stints") or []:
            if s[1] - s[2] <= 0:
                continue
            for five, side in ((s[3], home), (s[4], away)):
                for pid in five:
                    t = box.get(str(pid))
                    if t is not None and t != side:
                        name = (g["players"].get(str(pid)) or g["players"].get(pid) or {}).get("name") or pid
                        out.append(f"game {g.get('gid')} ({g.get('date')}): {name} ({t}) in {side}'s five, period {s[0]}, {s[1] - s[2]:.0f} seconds")
    return out


def standing_cli(public, out, minimums=STANDING_MINIMUMS):
    """`--standing`: the standing check on the published files and the fives of every processed season, both
    strict. -> 1 when either has a problem, else 0."""
    r = standing_check(public, minimums=minimums)
    for line in r["notes"]:
        print(f"note: {line}")
    for line in r["problems"]:
        print(f"PROBLEM: {line}")
    print(f"standing check: {len(r['problems'])} problem(s); checked {r['covered']}")
    sides, n = sides_all(out)
    for line in sides:
        print(f"PROBLEM: {line}")
    print(f"sides check: {len(sides)} problem(s) over {n} processed season(s) under {out} (B145, B148, B279)")
    return 1 if r["problems"] or sides else 0


def sides_all(out):
    """sides_check, repeats_check (B148) and points_check (B279) on every season the build has processed (<out>/games/<season>.json.gz),
    for `--standing`.
    The nightly refresh checks only the season it rebuilds, and B145 lived in past seasons: the Dec 9 2026
    files held 104 seats in 23 games of 2012-13 and 3 in one 2002-03 playoff game, which only the Mac's full
    build mends. -> (problems, seasons checked). No processed season at all is a problem too: the Mac runs
    this where its build wrote them, so none means a wrong --out, not a clean league."""
    import glob
    import gzip
    import json
    files = sorted(glob.glob(os.path.join(out, "games", "*.json.gz")))
    if not files:
        return [f"no processed season under {os.path.join(out, 'games')}, so no season's fives were checked (B145)"], 0
    problems, checked = [], 0
    for f in files:
        with gzip.open(f, "rt") as fh:
            d = json.load(fh)
        got = sides_check(d)
        rep = repeats_check(d)                  # B148, in the same pass over the file
        pts = points_check(d)                   # B279
        checked += 1
        del d
        s_ = os.path.basename(f)[:7]
        problems += [f"{s_}: {x} (B145)" for x in got[:20]]
        if len(got) > 20:
            problems.append(f"{s_}: and {len(got) - 20} more men in the other team's five (B145)")
        problems += [f"{s_}: {x} (B148)" for x in rep[:20]]
        if len(rep) > 20:
            problems.append(f"{s_}: and {len(rep) - 20} more box repeats the plays cannot settle (B148)")
        problems += [f"{s_}: {x} (B279)" for x in pts[:20]]
        if len(pts) > 20:
            problems.append(f"{s_}: and {len(pts) - 20} more impossible possessions (B279)")
    return problems, checked


def repeats_check(proc):
    """B148: a man ESPN's box lists twice, under two ids with one line, counts once: the row the plays name
    (gamefile; espn_source.box_repeats). A repeat whose plays name neither or both of its ids cannot be settled
    and stays in, his points twice in the box, so the game's play-by-play reads as broken (pbp_ok) and its
    possessions, pace and ratings go blank. Named here. None in 25 seasons: the 29 repeats (2018-19 Isaiah
    Canaan and Corey Brewer, 2019-20 Daryl Macon) are all settled."""
    out = []
    for g in (proc or {}).get("games", []):
        for es in (g.get("box_repeats") or {}).get("undecided") or []:
            out.append(f"game {g.get('gid')} ({g.get('date')}): ESPN ids {', '.join(str(e) for e in es)} have one box line, "
                       "and the plays do not name exactly one of them")
    return out


POSS_MAX = 8        # an and-one missed, rebounded and scored on again is 5 or 6; the most in 25 seasons is 8 (POR v GSW, Dec 29 2018: five free throws on three technicals and a flagrant, then a three)


def points_check(proc):
    """B279: no possession is worth less than nothing or more than a trip can hold, in every game whose play-by-play
    covers it. Until Dec 2026 ESPN's stamped score was read as it came, and 911 games held possessions worth -71 to
    +70: they went into the points after a timeout, at the end of a quarter and after a run."""
    out = []
    for g in (proc or {}).get("games", []):
        if g.get("pbp_ok") is False:
            continue
        for q in g.get("poss") or []:
            if not 0 <= q[4] <= POSS_MAX:
                out.append(f"game {g.get('gid')} ({g.get('date')}): a {q[0]} possession worth {q[4]} points, period {q[1]}")
    return out


def stints_check(stints_path, games_path):
    """B48 (Dec 2026): the stints against the final score. In every game the build says adds up (the
    games table's stints_ok), each side's stint points are its final score (the NBA's), and every stint
    with time on it has five named men a side. Those two together are what make the
    Data Room's nba.player_game_onoff add up: a team's on-court plus-minus is five times its margin.
    -> a list of problems, empty when it holds.

    Before Dec 2026 the stints left out the ones that took no time (a free throw after a dead-ball
    change) and lost a man ESPN's box score left out, and on/off missed the box score's plus-minus in
    627 of 2,472 team-games of 2025-26 (B12, B13). A games table built before stints_ok existed is not
    checked (it has no way to tell a whole game from a broken one): the season in progress is rebuilt
    every night."""
    import gzip
    import json
    from collections import defaultdict
    st = json.loads(gzip.decompress(open(stints_path, "rb").read()))
    gm = json.loads(gzip.decompress(open(games_path, "rb").read()))
    gi = {c: i for i, c in enumerate(gm["columns"])}
    if "stints_ok" not in gi:
        return []
    si = {c: i for i, c in enumerate(st["columns"])}
    final = {}
    for r in gm["rows"]:
        if r[gi["gid"]] and r[gi["stints_ok"]]:
            final[(str(r[gi["gid"]]), r[gi["team"]])] = r[gi["pts"]]
    got = defaultdict(int)
    short = defaultdict(int)
    for r in st["rows"]:
        g = str(r[si["gid"]])
        got[(g, r[si["home"]])] += r[si["pts_home"]] or 0
        got[(g, r[si["away"]])] += r[si["pts_away"]] or 0
        if (r[si["seconds"]] or 0) > 0:
            for k in ("home5", "away5"):
                five = r[si[k]] if isinstance(r[si[k]], list) else json.loads(r[si[k]] or "[]")
                if len([x for x in five if x is not None]) != 5:
                    short[g] += 1
    out = []
    for (g, team), pts in sorted(final.items()):
        if got.get((g, team), 0) != pts:
            out.append(f"game {g} {team}: stints {got.get((g, team), 0)} points, final {pts}")
    whole = {g for g, _ in final}
    for g, n in sorted(short.items()):
        if g in whole:
            out.append(f"game {g}: {n} stint(s) without five named men a side")
    # The flag is computed from the same stints, so a parser that breaks many games only relabels them; the share
    # must hold too (found by the wave 2 review: B12 put back gave 582 of 680 and passed). Measured: 99.4% of
    # 2026-27's first 680 team-games, 99.8% of 2025-26, 96.8-100% of 2016-17 to 2024-25. From 100 team-games on,
    # so one bad game on opening night is not a red light.
    with_stints = {g for g, _ in got}
    rows = [r for r in gm["rows"] if r[gi["gid"]] and str(r[gi["gid"]]) in with_stints]
    ok = sum(1 for r in rows if r[gi["stints_ok"]])
    if len(rows) >= 100 and ok < 0.95 * len(rows):
        out.append(f"only {ok} of {len(rows)} team-games have stints that add up (stints_ok); at least 95% expected")
    return out


def rotation_check(rotation_path, stints_path, tolerance=60.0):
    """B15 (Dec 2026): the rotation table against the stints. Every man who played is in it, so each team-game's
    intervals add up to five men for the length of the game (the stints' seconds), within a minute (a stint
    ESPN leaves a man short in). Until Dec 2026 a man under 100 minutes for his coach was left out of every
    game: OKC's 2026-27 opener listed 9 of the 13 who played. -> a list of problems, empty when it holds."""
    import gzip
    import json
    from collections import defaultdict
    rot = json.loads(gzip.decompress(open(rotation_path, "rb").read()))
    st = json.loads(gzip.decompress(open(stints_path, "rb").read()))
    ri = {c: i for i, c in enumerate(rot["columns"])}
    si = {c: i for i, c in enumerate(st["columns"])}
    length = defaultdict(float)
    for r in st["rows"]:
        length[str(r[si["gid"]])] += r[si["seconds"]] or 0
    have = defaultdict(float)
    for r in rot["rows"]:             # regular season, play-in and playoffs alike
        have[(str(r[ri["gid"]]), r[ri["team"]])] += sum(b - a for a, b in (r[ri["intervals"]] or []))
    out = []
    for (g, team), sec in sorted(have.items()):
        if g in length and abs(sec - 5 * length[g]) > tolerance:
            out.append(f"game {g} {team}: {sec / 60:.1f} minutes on the floor, {5 * length[g] / 60:.1f} in the game (five men)")
    return out


if __name__ == "__main__":
    sys.exit(main())
