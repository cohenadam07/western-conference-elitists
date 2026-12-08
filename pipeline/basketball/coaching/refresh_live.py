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
    a = ap.parse_args()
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
    problems = stints_check(os.path.join(public, "bcs", "data", "stints", f"{season}.json.gz"),
                            os.path.join(public, "bcs", "data", "games", f"{season}.json.gz"))
    if problems:
        for p in problems[:20]:
            print(f"::error::NBA Coaching Savant stints {season}: {p}")
        return 4
    print(f"  Data Room stints {season}: every stints_ok game's stints add up to its final score, five a side")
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
    return 0


def pages_check(public, season, min_lines=0.95):
    """Wave 3 of the Dec 2026 bug squash, held every night. -> a list of problems, empty when it holds.
      * B22: a line (spread) on 95%+ of the season's finals from 2015-16 on. ESPN's game page had none for
        2023-24, 2024-25 and 256 games of 2025-26, and spread, cover and the market stats went quietly empty;
        espn_games.fetch_core_odds fills them from ESPN's core odds feed.
      * B02/B23: every coach's all-time record at least his game-level record. The header read
        Basketball-Reference's record line, a refresh or more behind (Mitch Johnson 95-67 against 113-70).
      * B01/B08: every career percentile in 1..99 with a pool, every career board in percentile order, and
        the career percentile the ranked average of his season percentiles (A-prime, modules.career_season_ranks):
        - about a tenth of career percentiles at 90+ (5-15%; showing the averages unranked put 1.2% there);
        - each career board led by the top place of its pool (99th for 34+ coaches; the averages led at 78-95);
        - no era in it: across ranked coaches, the rank correlation of a trending stat's career percentile
          with the middle year of his career under 0.5 (ranking raw career values: 0.78-0.97 on these seven);
        - in each stat, a higher average season percentile ("avg" on the page) never a lower career percentile."""
    import gzip
    import json
    out = []
    gp = os.path.join(public, "bcs", "data", "games", f"{season}.json.gz")
    if season >= "2015-16" and os.path.exists(gp):
        d = json.loads(gzip.decompress(open(gp, "rb").read()))
        ix = {c: i for i, c in enumerate(d["columns"])}
        rows = [r for r in d["rows"] if r[ix["type"]] in ("RS", "PO", "PI")]
        si = ix.get("spread")                       # a season with no line at all has no spread column (2023-24 before B22)
        lined = 0 if si is None else sum(1 for r in rows if r[si] is not None)
        if rows and lined < min_lines * len(rows):
            out.append(f"lines on {lined} of {len(rows)} team-games ({100 * lined / len(rows):.1f}%; espn_games.py odds {season})")
    ip = os.path.join(public, "bcs", "index.json")
    if not os.path.exists(ip):
        return out + ["no index.json"]
    idx = json.load(open(ip))
    pcts, by_stat = [], {}
    for c in idx["coaches"]:
        p = os.path.join(public, "bcs", "c", f"{c['id']}.json")
        if not os.path.exists(p):
            continue
        page = json.load(open(p))
        car, at = page["career"], page["career"].get("all_time") or {}
        if (at.get("w") or 0) < (car.get("w") or 0) or (at.get("l") or 0) < (car.get("l") or 0):
            out.append(f"{c['id']}: all-time {at.get('w')}-{at.get('l')} behind the games since 1996-97 {car.get('w')}-{car.get('l')}")
        for k, v in car["stats"].items():
            if v.get("pct") is None:
                continue
            if not (1 <= v["pct"] <= 99 and (v.get("pool") or 0) >= 2):
                out.append(f"{c['id']} {k}: career percentile {v['pct']} of pool {v.get('pool')}")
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
    for b in idx["leaders"]:
        rows = b["rows"]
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
