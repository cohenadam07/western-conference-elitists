"""
process.py — every ESPN game of a season through gamefile.game, with players mapped to NBA ids
and games joined to the NBA's own game ids.

    python3 process.py 2002-03 2025-26        # -> out/bcs/games/<season>.json.gz, one file a season
    python3 process.py 2026-27 --force        # re-read a season (the season in progress, after a slate)

A season file:
  {"season", "generated", "players": {nid: {"name", "team"}}, "unmapped": [names ESPN has that the
   archive does not], "games": [gamefile dicts, with ESPN athlete ids replaced by NBA ids;
   a player the archive doesn't know keeps "e<espn id>"], "nba_ids": games joined}

Ids: namematch.Matcher against the season's players in public/savant-data.json (the season in
progress: public/savant-current.json), the same join espn_history.py uses, so a player here is
the player on his NBA Savant card. The NBA game id comes from LeagueGameLog (the engine's
cache) by date and home franchise, with a one-day tolerance for games played abroad.
"""
import concurrent.futures as cf
import datetime as dt
import gzip
import json
import os
import sys
import time
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, ".."))

import espn_games as G  # noqa: E402
import gamefile as GF  # noqa: E402
import teams as TM  # noqa: E402
from namematch import Matcher  # noqa: E402
import espn_alias as EA  # noqa: E402

PUBLIC = os.path.join(HERE, "..", "..", "..", "public")
OUT = os.environ.get("BCS_OUT") or os.path.expanduser("~/Basketball-Savant/out/bcs")
SAVANT = os.environ.get("BCS_SAVANT") or os.path.expanduser("~/Basketball-Savant")
_archive = {}


def archive_players(season):
    """The season's players as the NBA Savant archive has them: [{id, name, team}]."""
    if season in _archive:
        return _archive[season]
    rows = []
    for name in ("savant-data.json", "savant-current.json"):
        p = os.path.join(PUBLIC, name)
        if not os.path.exists(p):
            continue
        d = json.load(open(p))
        rows = (d.get("data") or {}).get(season, {}).get("players", [])
        if rows:
            break
    _archive[season] = [{"id": p["id"], "name": p["name"], "team": p.get("team") or ""} for p in rows if p.get("id") is not None]
    return _archive[season]


def espn_ids():
    """{ESPN athlete id: NBA person id} as NBA Savant's cloud refresh has matched them
    (pipeline/basketball/seed/espn_ids.json)."""
    p = os.path.join(HERE, "..", "seed", "espn_ids.json")
    try:
        return {str(k): int(v) for k, v in json.load(open(p)).items()}
    except (OSError, ValueError):
        return {}


def nba_game_index(season):
    """{(date, home franchise): (nba game id, season type, away franchise)} from the engine's cached
    LeagueGameLog tables (or the Mac's upload of them in the cloud: registry._log_table, B77). A game is two
    rows there, one per team: the "vs." row is the home side and the "@" row of the same game id the away side.
    The play-in is a season type of its own: until Dec 2026 only the regular season and the playoffs were read,
    so none of the 37 play-in games of 2019-20 to 2025-26 had the NBA's id in the Data Room (B152)."""
    import registry as RG
    import savant_engine as E
    out = {}
    for st in ("Regular Season", "Playoffs", "PlayIn"):
        key = E._key("LeagueGameLog", dict(season=season, season_type_all_star=st, player_or_team_abbreviation="T"), 0)
        df = RG._log_table(key)
        if df is None or not len(df):
            continue
        home, away = {}, defaultdict(list)
        for r in df.itertuples(index=False):
            gid = str(r.GAME_ID).zfill(10)
            fr = TM.FRANCHISES.get(int(r.TEAM_ID)) or TM.franchise(r.TEAM_ABBREVIATION)
            if "vs." in str(r.MATCHUP):
                home[gid] = (str(r.GAME_DATE)[:10], fr)
            else:
                away[gid].append((str(r.GAME_DATE)[:10], fr))
        for gid, (day, fr) in home.items():
            out[(day, fr)] = (gid, st, away[gid][0][1] if away.get(gid) else None)
        # B76 (Dec 2026): the NBA logs its neutral-site games (Mexico City, Paris, Berlin, London, the Cup's Las
        # Vegas rounds) with both teams as visitors, "DEN @ IND" and "IND @ DEN", so the game had no home row and
        # no entry here: the ESPN game never got its NBA id, nor did its stints, and nba.player_game_onoff left
        # game_id null for five regular-season games in each of 2024-25 and 2025-26. Such a game is listed under
        # both teams; join_nba_ids checks the pair either way round, so either finds it.
        for gid, sides in away.items():
            if gid in home or len(sides) != 2:
                continue
            (day, a), (_, b) = sides
            out[(day, a)] = (gid, st, b)
            out[(day, b)] = (gid, st, a)
    return out


def join_nba_ids(games, nba):
    """Give each ESPN game the NBA's id for the same game: the NBA game on the same date between the
    same two teams; failing that, a day before, then a day after (ESPN carries a few games a day late,
    with a placeholder tip-off: POR-DET, Feb 23, 2020, is Feb 24 at 12:00Z on ESPN). The pair is what
    must match, either way round, since the NBA and ESPN can disagree on the home side abroad.

    Until Dec 2026 the first NBA game with EITHER team at home on the same day, then a day after, then
    a day before, won, and the opponent was never looked at, so a game ESPN dates a day late took its
    home team's next game: in 2019-20 POR-DET took POR-BOS's id, LAC-DEN took LAC-PHI's, ATL-POR took
    ATL-MEM's and PHX-GSW took PHX-ATL's, four NBA ids on two ESPN games each (no other season changes). The coaching build read the game for
    an NBA id from that, and stopped on ATL-MEM (KeyError 'MEM') once it kept the game with more stints.
    Returns how many games were joined."""
    joined = 0
    for x in games:
        pair = {x["home"], x["away"]}
        hit = None
        for d in (0, -1, 1):
            day = (dt.date.fromisoformat(x["date"]) + dt.timedelta(days=d)).isoformat()
            for side in (x["home"], x["away"]):
                h = nba.get((day, side))
                if h and {side, h[2]} == pair:
                    hit = h
                    break
            if hit:
                break
        x["nba_gid"] = hit[0] if hit else None
        joined += bool(hit)
    return joined


def nba_finals(season):
    """{(nba game id, franchise): points}, the NBA's final scores, from the same logs as nba_game_index."""
    import registry as RG
    import savant_engine as E
    out = {}
    for st in ("Regular Season", "Playoffs", "PlayIn"):
        df = RG._log_table(E._key("LeagueGameLog", dict(season=season, season_type_all_star=st, player_or_team_abbreviation="T"), 0))
        for r in df.itertuples(index=False) if df is not None and len(df) else ():
            if r.PTS == r.PTS and r.PTS:            # not NaN, not a game still to come
                out[(str(r.GAME_ID).zfill(10), TM.FRANCHISES.get(int(r.TEAM_ID)) or TM.franchise(r.TEAM_ABBREVIATION))] = int(r.PTS)
    return out


def hold_to_final(games, finals):
    """A game whose plays come up more than 2 points short of the NBA's final score is not covered (B408). gamefile holds
    the plays to ESPN's box, but in about 1,000 games ESPN's box is empty and held them to nothing: 83 games of 2012-13 to
    2017-18 with 3 to 22 points missing passed as whole (GSW at NOP, Oct 20 2017: 109-98 in a 128-120 game). Such a game
    keeps its result and gives nothing counted from the plays. Returns their ESPN ids."""
    short = []
    for x in games:
        ends = [(t["stint_pts"], finals.get((x.get("nba_gid"), fr))) for fr, t in x["team"].items()]
        if x["pbp_ok"] and any(f is not None and p < f - 2 for p, f in ends):
            x["pbp_ok"] = x["stints_ok"] = False
            short.append(x["gid"])
    return short


def shared_nba_ids(games):
    """NBA ids carried by two or more ESPN games (each is reported; one real game ESPN lists twice,
    DAL-PHI Jan 4, 2003, is expected)."""
    seen = {}
    for x in games:
        if x.get("nba_gid"):
            seen.setdefault(x["nba_gid"], []).append(x["gid"])
    return {k: v for k, v in seen.items() if len(v) > 1}


def _work(args):
    season, gid = args
    p = os.path.join(G.CACHE_ROOT, season, "games", f"{gid}.json.gz")
    with gzip.open(p, "rt") as fh:
        g = json.load(fh)
    try:
        return gid, GF.game(g), None
    except Exception as e:  # noqa
        return gid, None, repr(e)[:200]


def _remap(x, idmap):
    """ESPN athlete ids -> NBA ids inside one game dict."""
    m = lambda e: idmap.get(str(e), f"e{e}")  # noqa: E731
    # Two ESPN ids on one NBA id (a second id ESPN used for the same man) kept whichever came last until Dec
    # 2026, sometimes a row of no minutes over the real one (Matt Maloney, Dec 17 2002: 0 seconds against 23
    # box minutes). espn_tables.aliases now joins such ids first; if two still meet, the one who played more stays.
    players = {}
    for e, v in x["players"].items():
        k = m(e)
        if k not in players or (v.get("sec") or 0) > (players[k].get("sec") or 0):
            players[k] = v
    x["players"] = players
    for t in x["team"].values():
        t["starters"] = [m(e) for e in t["starters"]]
    for s in x["stints"]:
        s[3] = [m(e) for e in s[3]]
        s[4] = [m(e) for e in s[4]]
    return x


def parser_version():
    """A fingerprint of the code that turns an ESPN game into a season file's game. A season file from
    other code is re-read (B17, Dec 2026: 2002-03's file was built Oct 27, before the parser read threes
    from the play text on Oct 30, and stayed "up to date" on its game count, every three a zero)."""
    import hashlib
    h = hashlib.sha1()
    here = os.path.dirname(os.path.abspath(__file__))
    for f in ("gamefile.py", "misnamed.py", os.path.join("..", "espn_tables.py"), os.path.join("..", "ext_pbp.py")):
        with open(os.path.join(here, f), "rb") as fh:
            h.update(fh.read())
    import inspect                      # the NBA-id join is part of what a season file holds (Dec 2026)
    import espn_source as ES
    # and the box's repeated rows (B148), which live in espn_source with the fetch, not in the files above,
    # and compare names with namematch: all of it, since norm reads its tables (_SUFFIX, _EXTRA)
    for fn in (nba_game_index, join_nba_ids, nba_finals, hold_to_final, ES.box_repeats, ES.without_repeats):
        h.update(inspect.getsource(fn).encode())
    h.update(repr(ES._LINE).encode())
    with open(os.path.join(here, "..", "namematch.py"), "rb") as fh:
        h.update(fh.read())
    return h.hexdigest()[:12]


def fill_core_odds(games, core):
    """The line from ESPN's core odds feed where the game page has none (B22: 2023-24, 2024-25, 256 games of
    2025-26), in place. -> how many games it filled."""
    filled = 0
    for x in games:
        if x.get("odds") is None and core.get(x["gid"]):
            x["odds"] = GF.pick_core_odds(core[x["gid"]])
            filled += x["odds"] is not None
    return filled


def unlined_warning(season, games, n_core):
    """A season from 2015-16 whose finals mostly lack a line and that has no core odds file: the build would
    publish it without lines (wave 3 review, F5). -> the warning, or None."""
    if season < "2015-16" or n_core:
        return None
    fin = [x for x in games if x.get("stype") in (2, 3)]
    miss = sum(1 for x in fin if x.get("odds") is None)
    if fin and miss > 0.05 * len(fin):
        return (f"{season}: {miss} of {len(fin)} games have no line and there is no core odds file; "
                f"run `python3 espn_games.py odds {season}` and process again before building")
    return None


def stale(old, n_games, n_core=0):
    """Must a season file be read again? When ESPN has games it lacks, other parsing code made it, or the core
    odds feed has answered for games it had not (B22)."""
    return old.get("n_games") != n_games or old.get("parser") != parser_version() or old.get("core_odds", 0) != n_core


def map_ids(games, year, players, saved, alias):
    """({ESPN id: NBA id}, {ESPN id: name} for the rest) for one season's parsed games.

    NBA Savant's own ESPN -> NBA id map first (the cloud refresh keeps it), then the aliases
    (seed/espn_aliases.json), each where the id is on one of the season's cards; the name match
    after that. Until Dec 2026 only the name match ran, so a player the cloud had matched but the
    name matcher missed stayed "e<ESPN id>" in the stints and the rotation. The name match tries his
    first team, then his later ones (espn_alias, B141). Where the first-team match puts two ESPN ids on
    one NBA id and one has the card's name, the others go on to their later teams (espn_alias.unmerge,
    B146); an alias is never sent on."""
    matcher = Matcher(players)
    on_cards = {str(p["id"]) for p in players}
    pairs = {}                                    # every (name, team) he plays under, in game order
    for x in games:
        for e, pl in x["players"].items():
            key = TM.franchise(pl["team"])
            p = (pl["name"], TM.nba_abbr(key, year) if key else pl["team"])
            if p not in pairs.setdefault(e, []):
                pairs[e].append(p)
    first, name = {}, {}                          # the rules before B141, in first-appearance order
    for x in games:
        for e, pl in x["players"].items():
            if e in first:
                continue
            name[e] = pl["name"] or f"ESPN {e}"
            nid = next((m for m in (saved.get(str(e)), alias.get(str(e))) if m is not None and str(m) in on_cards), None)
            first[e] = nid if nid is not None else matcher.find(*pairs[e][0])
    aliased = {e for e in first if alias.get(str(e)) is not None and first[e] == alias.get(str(e))}
    first = EA.unmerge(first, name, {str(p["id"]): p["name"] for p in players}, aliased)
    got = EA.resolve(list(first), first, lambda e, taken: EA.later_match(matcher, pairs[e], taken))
    idmap, unmapped = {}, {}
    for e, nid in got.items():
        if nid is not None:
            idmap[str(e)] = int(nid) if str(nid).isdigit() else nid
        else:
            unmapped[str(e)] = name[e]
    return idmap, unmapped


def process(season, workers=6, force=False, log=print):
    os.makedirs(os.path.join(OUT, "games"), exist_ok=True)
    dst = os.path.join(OUT, "games", f"{season}.json.gz")
    G.settle_index(season, log=log)                  # B157: an index written by an older counts()
    idx = G.index_of(season)
    if not idx:
        log(f"{season}: no ESPN games cached")
        return None
    core = G.load_core_odds(season)
    if os.path.exists(dst) and not force:
        try:
            with gzip.open(dst, "rt") as fh:
                old = json.load(fh)
            if not stale(old, len(idx), len(core)):
                log(f"{season}: up to date ({len(idx)} games)")
                return dst
            if old.get("parser") != parser_version():
                log(f"{season}: made by other parsing code ({old.get('parser')}), read again")
        except Exception:  # noqa
            pass
    t0 = time.time()
    gids = sorted(idx, key=lambda g: idx[g][0])
    games, errors = [], []
    with cf.ProcessPoolExecutor(workers) as ex:
        for gid, x, err in ex.map(_work, [(season, g) for g in gids], chunksize=20):
            if err:
                errors.append((gid, err))
                continue
            x["stype"] = idx[gid][1]
            games.append(x)
    filled = fill_core_odds(games, core)
    warn = unlined_warning(season, games, len(core))
    if warn:
        log("WARNING " + warn)
    # ids
    year = int(season[:4])
    idmap, unmapped = map_ids(games, year, archive_players(season), espn_ids(), EA.aliases())
    idmap, unmapped = EA.playoff_only(season, idmap, unmapped)       # B409: no card, his id is on file
    names = {}
    for x in games:
        for e, pl in x["players"].items():
            names[idmap.get(str(e), f"e{e}")] = {"name": pl["name"], "team": TM.franchise(pl["team"]) or pl["team"]}
        _remap(x, idmap)
    # NBA game ids
    joined = join_nba_ids(games, nba_game_index(season))
    short = hold_to_final(games, nba_finals(season))
    if short:
        log(f"{season}: {len(short)} games whose plays stop short of the final score, not counted as covered ({', '.join(short[:12])}{' ...' if len(short) > 12 else ''})")
    for k, v in sorted(shared_nba_ids(games).items()):
        log(f"{season}: NBA game {k} is on {len(v)} ESPN games ({', '.join(v)})")
    out = {"season": season, "generated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
           "n_games": len(idx), "parser": parser_version(), "core_odds": len(core), "core_odds_filled": filled, "players": {str(k): v for k, v in names.items()}, "idmap": idmap,
           "unmapped": sorted(set(unmapped.values())), "errors": errors, "games": games}
    with gzip.open(dst + ".tmp", "wt") as fh:
        json.dump(out, fh, separators=(",", ":"))
    os.replace(dst + ".tmp", dst)
    log(f"{season}: {len(games)} games ({sum(1 for x in games if x['stype'] == 3)} playoff), {len(idmap)} players mapped, "
        f"{len(unmapped)} not, {joined} joined to NBA ids, {filled} lines from the core odds feed, {len(errors)} errors ({time.time() - t0:.0f}s, {os.path.getsize(dst) // 1024} KB)")
    return dst


def _pid(k):
    return int(k) if isinstance(k, str) and k.isdigit() else k


def load(season):
    """A season file, with player ids as ints again (JSON keys come back as strings)."""
    p = os.path.join(OUT, "games", f"{season}.json.gz")
    if not os.path.exists(p):
        return None
    with gzip.open(p, "rt") as fh:
        d = json.load(fh)
    d["players"] = {_pid(k): v for k, v in d["players"].items()}
    for g in d["games"]:
        g["players"] = {_pid(k): v for k, v in g["players"].items()}
    return d


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    force = "--force" in sys.argv
    first = args[0] if args else G.FIRST_SEASON
    last = args[1] if len(args) > 1 else first
    for y in range(int(last[:4]), int(first[:4]) - 1, -1):
        process(G.season_label(y), force=force)
