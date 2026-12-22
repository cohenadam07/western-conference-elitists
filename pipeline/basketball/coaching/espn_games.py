"""
espn_games.py — every NBA game ESPN has, 2002-03 on, regular season and playoffs, cached per game.

    python3 espn_games.py fetch 2002-03 2025-26        # fill the cache (safe to re-run; only new games are fetched)
    python3 espn_games.py odds 2015-16 2025-26         # the line from ESPN's core odds feed where the game page has none (B22)
    python3 espn_games.py status                      # games cached per season and type

NBA Coaching Savant reads the same ESPN summaries the NBA Savant cloud refresh
does (espn_source.normalize, cache VERSION 3), so one parser (espn_tables.parse_game) serves
both. Differences from espn_source.fetch_season, which only knows the regular season in
progress:

  * the calendar runs to June 30 (October 2020 for the bubble, July 2021 for 2020-21), so the
    playoffs are in. Each game's index row carries ESPN's season type: 2 regular season,
    3 playoffs, 5 play-in (ESPN files the play-in under its own type from 2020-21).
  * franchises under their old names are kept: the New Jersey Nets ("NJ"), the SuperSonics
    ("SEA"), the New Orleans/Oklahoma City Hornets ("NOK"). The All-Star Weekend games and the
    NBA Cup final are left out, as the NBA leaves them out.

Cache layout (BCS_ESPN_CACHE, default ~/Basketball-Savant/espn-cache):
    <season>/days.json          scoreboard per day (final-only days are never re-pulled)
    <season>/games/<gid>.json.gz   one normalized game
    <season>/index.json         {gid: [date, season type, home, away]}
    <season>/odds_core.json     {gid: [lines]} from the core odds feed, for games whose summary has none
                                (its own root with BCS_ODDS_CACHE)
"""
import concurrent.futures as cf
import datetime as dt
import gzip
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))

try:  # the framework Python on the Mac has no root certificates of its own
    import certifi
    os.environ.setdefault("SSL_CERT_FILE", certifi.where())
except ImportError:
    pass

import espn_source as S  # noqa: E402

CACHE_ROOT = os.environ.get("BCS_ESPN_CACHE") or os.path.expanduser("~/Basketball-Savant/espn-cache")
CACHE_VERSION = "3c"         # espn_source's "3" plus `extra` (venue, odds, attendance, tip-off), see extras()
OLD_TEAMS = {"NJ", "SEA", "NOK", "NO", "NOH", "CHH", "VAN"}
# Basketball Savant's own copy of the same ESPN games, in the cloud $ESPN_CACHE_ROOT/<season>/games (cloud_publish.py).
# It takes a game 20 minutes after the final, once ESPN's box has settled, and holds every team's players' points to
# ESPN's final score (cloud_refresh.box_gate). This cache takes a game the moment it is final and never pulled it
# again, so a box ESPN was still correcting stayed here: Brooklyn 115 for 114 on Nov 4 2026 (401909925), Utah 106 for
# 108 on Nov 11 (401909973), on every coaching page and Data Room row since (B74). Off the cloud it is not there.
REF_ROOT = os.environ.get("BCS_REF_CACHE") or os.environ.get("ESPN_CACHE_ROOT")
FIRST_SEASON = "2002-03"     # ESPN's play-by-play begins here
PLAY_IN_TYPE = 5


def season_label(y):
    return f"{y}-{str(y + 1)[2:]}"


def season_window(season, today=None):
    """Every calendar day the season (playoffs included) could cover."""
    y = int(season[:4])
    start, end = dt.date(y, 10, 1), dt.date(y + 1, 6, 30)
    if season == "2019-20":
        start, end = dt.date(2019, 10, 1), dt.date(2020, 10, 15)      # the bubble
    elif season == "2020-21":
        start, end = dt.date(2020, 12, 1), dt.date(2021, 7, 31)
    today = today or dt.date.today()
    return start, min(end, today)


def cache_dir(season):
    d = os.path.join(CACHE_ROOT, season)
    os.makedirs(os.path.join(d, "games"), exist_ok=True)
    vfile = os.path.join(d, "games", "VERSION")
    if not os.path.exists(vfile) or open(vfile).read().strip() != CACHE_VERSION:
        for f in os.listdir(os.path.join(d, "games")):
            if f.endswith(".json.gz"):
                os.remove(os.path.join(d, "games", f))
        open(vfile, "w").write(CACHE_VERSION)
    return d


def season_events(season, refetch_days=3, workers=6, log=print):
    """[(gid, date, status, season type)] for every day of the season's window. A day whose
    games were all final is cached; the last `refetch_days` days are always re-pulled."""
    d = cache_dir(season)
    idx = os.path.join(d, "days.json")
    seen = json.load(open(idx)) if os.path.exists(idx) else {}
    start, end = season_window(season)
    today = dt.date.today()
    days = []
    day = start
    while day <= end:
        key = day.isoformat()
        if key not in seen or (today - day).days < refetch_days:
            days.append(day)
        day += dt.timedelta(days=1)

    def one(day):
        sb = S.scoreboard(day)
        evs = []
        for e in sb.get("events", []):
            if not e.get("id"):
                continue
            status = e.get("status") or ((e.get("competitions") or [{}])[0].get("status")) or {}
            st = (status.get("type") or {}).get("name")
            stype = (e.get("season") or {}).get("type")
            evs.append([e["id"], day.isoformat(), st, stype])
        return day.isoformat(), evs

    if days:
        with cf.ThreadPoolExecutor(workers) as ex:
            for key, evs in ex.map(one, days):
                if all(st == "STATUS_FINAL" for _, _, st, _ in evs):
                    seen[key] = evs
                else:
                    seen.pop(key, None)
                    seen["_live_" + key] = evs
        json.dump({k: v for k, v in seen.items() if not k.startswith("_live_")}, open(idx, "w"))
    out = []
    for key in sorted(seen):
        out.extend(tuple(x) for x in seen[key])
    return out


def counts(g):
    """Does the NBA count this game? Real franchises only (old names included), no All-Star
    Weekend, no NBA Cup final. B157 (Dec 2026): the first final, Dec 9 2023 (Lakers-Pacers,
    401607495), is "NBA In-Season Tournament Championship" in ESPN's note, before the event was
    renamed the NBA Cup; matching only "cup championship" let it into the 2023-24 index as a
    regular-season game, so both teams had 83 in NBA Coaching's rotation, stints and decisions
    (espn_source.counts_in_season had the same gap, B101)."""
    teams = S.NBA_TEAMS | OLD_TEAMS
    if g["home"] not in teams or g["away"] not in teams:
        return False
    note = (g.get("note") or "").lower()
    if "cup championship" in note or "in-season tournament championship" in note:
        return False
    return True


def settle_index(season, log=print):
    """B157: hold a season's saved index to counts() without fetching anything. A finished season's index is
    written once, by fetch(), so a game let in by an older counts() stayed in it (the 2023 In-Season Tournament
    final). Reads each indexed game's saved file, drops the games counts() refuses, and writes index.json again
    only if one was dropped. A game file that is missing or unreadable is kept, as fetch() would have it.
    Touches no game file. -> the game ids dropped."""
    p = os.path.join(CACHE_ROOT, season, "index.json")
    if not os.path.exists(p):
        return []
    idx = json.load(open(p))
    drop = []
    for g in sorted(idx):
        path = os.path.join(CACHE_ROOT, season, "games", f"{g}.json.gz")
        try:
            with gzip.open(path, "rt") as fh:
                n = json.load(fh)
        except Exception:  # noqa
            continue
        if not counts(n):
            drop.append(g)
    if drop:
        for g in drop:
            idx.pop(g)
        with open(p + ".tmp", "w") as fh:
            json.dump(idx, fh)
        os.replace(p + ".tmp", p)
        log(f"{season}: {len(drop)} game(s) the NBA does not count taken out of the saved index: {', '.join(drop[:5])} (B157)")
    return drop


def extras(summary):
    """What espn_source.normalize leaves out and the coaching build needs: where the game was
    played, the betting lines ESPN carries (the consensus line from about 2015-16, named books
    later), attendance, tip-off time and the season type."""
    comp = (summary.get("header") or {}).get("competitions", [{}])[0]
    gi = summary.get("gameInfo") or {}
    venue = gi.get("venue") or {}
    addr = venue.get("address") or {}
    odds = []
    for o in summary.get("pickcenter") or []:
        h, a = o.get("homeTeamOdds") or {}, o.get("awayTeamOdds") or {}
        odds.append({"provider": (o.get("provider") or {}).get("name"), "details": o.get("details"),
                     "spread": o.get("spread"), "ou": o.get("overUnder"),
                     "home_fav": h.get("favorite"), "away_fav": a.get("favorite"),
                     "home_ml": h.get("moneyLine"), "away_ml": a.get("moneyLine")})
    return {"venue": venue.get("fullName"), "city": addr.get("city"), "state": addr.get("state"),
            "attendance": gi.get("attendance"), "neutral": comp.get("neutralSite"),
            "start": comp.get("date"), "stype": ((summary.get("header") or {}).get("season") or {}).get("type"),
            "odds": odds}


# ---- the line where the game page has none (B22) ----------------------------------------------------
# ESPN's game summary (pickcenter) carries no line for 2023-24, 2024-25 or 256 games of 2025-26, so spread,
# cover and over/under were empty there. ESPN's core odds feed has them (Dec 8 2026: 1,319 of 1,320 games in
# 2023-24, 1,322 of 1,324 in 2024-25, 252 of 256 in 2025-26). Same source, same terms as the summary this file
# already reads; one request per game, only for games with no line. Which of its books to read is
# gamefile.pick_core_odds, measured against the summary where both exist.
CORE_ODDS = "https://sports.core.api.espn.com/v2/sports/basketball/leagues/nba/events/{gid}/competitions/{gid}/odds?limit=50"
ODDS_ROOT = os.environ.get("BCS_ODDS_CACHE") or CACHE_ROOT


def core_odds_path(season):
    return os.path.join(ODDS_ROOT, season, "odds_core.json")


def load_core_odds(season):
    """{gid: [odds in extras()' shape]} fetched from the core feed; [] where it had no line either."""
    p = core_odds_path(season)
    return json.load(open(p)) if os.path.exists(p) else {}


def core_odds(gid):
    """The core feed's pre-game lines for one game, every book, in extras()' shape (live odds dropped). ESPN's
    priority puts no book first in 2023-24 (all equal; the list comes alphabetical), so no order is implied."""
    d = S._get(CORE_ODDS.format(gid=gid))
    out = []
    for o in sorted(d.get("items") or [], key=lambda o: (o.get("provider") or {}).get("priority", 99)):
        name = (o.get("provider") or {}).get("name") or ""
        if "live" in name.lower():
            continue
        h, a = o.get("homeTeamOdds") or {}, o.get("awayTeamOdds") or {}
        out.append({"provider": name, "details": o.get("details"), "spread": o.get("spread"), "ou": o.get("overUnder"),
                    "home_fav": h.get("favorite"), "away_fav": a.get("favorite"), "home_ml": h.get("moneyLine"), "away_ml": a.get("moneyLine")})
    return out


def has_line(odds):
    return any(o.get("spread") is not None for o in odds or [])


def fetch_core_odds(season, workers=4, log=print):
    """Fill odds_core.json for the season's cached games whose summary has no line. A game asked once is
    not asked again (an empty list records that the core feed had none either)."""
    d = os.path.join(CACHE_ROOT, season, "games")
    have = load_core_odds(season)
    todo = []
    for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if not f.endswith(".json.gz"):
            continue
        gid = f[:-8]
        if gid in have:
            continue
        with gzip.open(os.path.join(d, f), "rt") as fh:
            n = json.load(fh)
        if not has_line((n.get("extra") or {}).get("odds")):
            todo.append(gid)
    if not todo:
        return have

    def one(gid):
        try:
            return gid, core_odds(gid), None
        except Exception as e:  # noqa
            return gid, None, repr(e)[:80]
    t0, failed = time.time(), []
    with cf.ThreadPoolExecutor(workers) as ex:
        for i, (gid, odds, err) in enumerate(ex.map(one, todo), 1):
            if err:
                failed.append((gid, err))
            else:
                have[gid] = odds
            if i % 250 == 0:
                log(f"  {season}: core odds {i}/{len(todo)} ({time.time() - t0:.0f}s)")
    p = core_odds_path(season)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump(have, open(p + ".tmp", "w"), separators=(",", ":"))
    os.replace(p + ".tmp", p)
    log(f"{season}: core odds for {len(todo) - len(failed)} games with no line on the game page, "
        f"{sum(1 for g in todo if has_line(have.get(g)))} with one; {len(failed)} failed")
    return have


def box_points(n):
    """{team: players' points} of one normalized game."""
    out = {}
    for p in n.get("players") or ():
        out[p["team"]] = out.get(p["team"], 0) + (p.get("pts") or 0)
    return {t: int(v) for t, v in out.items()}


def ref_game(season, gid, ref_root=None):
    """Basketball Savant's settled copy of one game, or None (not there yet, not a regular-season game, off the cloud)."""
    ref_root = REF_ROOT if ref_root is None else ref_root
    if not ref_root:
        return None
    p = os.path.join(ref_root, season, "games", f"{gid}.json.gz")
    if os.path.abspath(p) == os.path.abspath(os.path.join(CACHE_ROOT, season, "games", f"{gid}.json.gz")) or not os.path.exists(p):
        return None
    try:
        with gzip.open(p, "rt") as fh:
            return json.load(fh)
    except Exception:  # noqa
        return None


def unsettled(season, gids, ref_root=None):
    """[(gid, here, there)]: cached games whose players' points differ from Basketball Savant's settled copy (B74)."""
    d = os.path.join(CACHE_ROOT, season, "games")
    out = []
    for g in gids:
        ref = ref_game(season, g, ref_root)
        path = os.path.join(d, f"{g}.json.gz")
        if ref is None or not os.path.exists(path):
            continue
        try:
            with gzip.open(path, "rt") as fh:
                mine = box_points(json.load(fh))
        except Exception:  # noqa
            continue
        theirs = box_points(ref)
        if mine != theirs:
            out.append((g, mine, theirs))
    return out


def fetch(season, workers=8, log=print, ref_root=None):
    d = cache_dir(season)
    evs = season_events(season, log=log)
    finals = [(g, day, stype) for g, day, st, stype in evs if st == "STATUS_FINAL" and stype in (2, 3, PLAY_IN_TYPE, None)]
    todo = [(g, day, os.path.join(d, "games", f"{g}.json.gz")) for g, day, _ in finals
            if not os.path.exists(os.path.join(d, "games", f"{g}.json.gz"))]
    # a game taken before ESPN's box settled is pulled again once Basketball Savant's settled copy says otherwise (B74)
    again = unsettled(season, [g for g, _, _ in finals], ref_root)
    for g, here, there in again:
        log(f"  {season} {g}: players' points {here} here, {there} in Basketball Savant's settled copy: fetched again (B74)")
    redo = {g for g, _, _ in again}
    todo += [(g, day, os.path.join(d, "games", f"{g}.json.gz")) for g, day, _ in finals if g in redo]

    def one(item):
        g, day, path = item
        try:
            raw = S._get(f"{S.BASE}/summary?event={g}")
            n = S.normalize(raw, g, day)
            n["extra"] = extras(raw)
        except Exception as e:  # noqa
            return g, repr(e)[:80]
        with gzip.open(path + ".tmp", "wt") as fh:
            json.dump(n, fh)
        os.replace(path + ".tmp", path)
        return g, None

    failed = []
    t0 = time.time()
    if todo:
        with cf.ThreadPoolExecutor(workers) as ex:
            for i, (g, err) in enumerate(ex.map(one, todo), 1):
                if err:
                    failed.append((g, err))
                if i % 200 == 0:
                    log(f"  {season}: {i}/{len(todo)} fetched ({time.time() - t0:.0f}s)")
    index = {}
    for g, day, stype in finals:
        path = os.path.join(d, "games", f"{g}.json.gz")
        if not os.path.exists(path):
            continue
        try:
            with gzip.open(path, "rt") as fh:
                n = json.load(fh)
        except Exception:  # noqa
            os.remove(path)
            continue
        if not counts(n):
            continue
        index[g] = [day, stype, n["home"], n["away"]]
    json.dump(index, open(os.path.join(d, "index.json"), "w"))
    log(f"{season}: {len(index)} games ({sum(1 for v in index.values() if v[1] == 2)} regular season, "
        f"{sum(1 for v in index.values() if v[1] == 3)} playoffs, {sum(1 for v in index.values() if v[1] == PLAY_IN_TYPE)} play-in); "
        f"{len(todo)} newly fetched, {len(failed)} failed ({time.time() - t0:.0f}s)")
    if failed:
        # Dec 2026: four 2025-26 playoff games failed on Oct 27 and were left out of the index with only a count
        # here; a finished season is not fetched again by itself, so they stayed out (build.py now stops on it)
        log(f"::warning::{season}: {len(failed)} ESPN game(s) not fetched, run fetch {season} again: "
            + ", ".join(f"{g} ({err})" for g, err in failed[:10]))
    return index, failed


def index_of(season):
    p = os.path.join(CACHE_ROOT, season, "index.json")
    return json.load(open(p)) if os.path.exists(p) else {}


def load(season, types=(2,)):
    """Normalized games of the given ESPN season types, in date order."""
    idx = index_of(season)
    rows = sorted(((v[0], g) for g, v in idx.items() if v[1] in types or (None in types and v[1] is None)))
    for day, g in rows:
        with gzip.open(os.path.join(CACHE_ROOT, season, "games", f"{g}.json.gz"), "rt") as fh:
            yield json.load(fh)


def seasons_cached():
    if not os.path.isdir(CACHE_ROOT):
        return []
    return sorted(s for s in os.listdir(CACHE_ROOT) if os.path.exists(os.path.join(CACHE_ROOT, s, "index.json")))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd in ("fetch", "odds"):
        first = sys.argv[2] if len(sys.argv) > 2 else FIRST_SEASON
        last = sys.argv[3] if len(sys.argv) > 3 else season_label(dt.date.today().year if dt.date.today().month >= 10 else dt.date.today().year - 1)
        for y in range(int(last[:4]), int(first[:4]) - 1, -1):
            if cmd == "fetch":
                fetch(season_label(y))
            if y >= 2015:                      # the line begins in 2015-16; earlier seasons have none anywhere
                fetch_core_odds(season_label(y))
    else:
        for s in seasons_cached():
            idx = index_of(s)
            print(s, len(idx), "games;", sum(1 for v in idx.values() if v[1] == 3), "playoff")
