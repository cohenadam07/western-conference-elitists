"""
espn_history.py — the play-by-play family (ext_pbp) for finished seasons, from ESPN.

    python3 espn_history.py <cache_dir> <out_dir> 2025-26 2002-03

For each season: fetch every regular-season game from ESPN (espn_source, cached per game),
rebuild stints (espn_tables.parse_game), count (ext_pbp.season_counts), map ESPN player ids to
NBA ids by name and team against the season's players in public/savant-data.json, and write
<out_dir>/<season>.json = {nba id: counters}. ESPN's site API is public and answers cloud
servers, so this runs anywhere; the season in progress is counted by the cloud refresh itself.
"""
import datetime as dt
import gzip
import json
import os
import sys
import time
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import espn_source as S  # noqa: E402
import espn_tables as T  # noqa: E402
import ext_pbp as P  # noqa: E402

sys.path.append(os.path.join(HERE, "coaching"))     # last, so nothing here is shadowed by a coaching module
import misnamed as MN  # noqa: E402

PUBLIC = os.path.join(HERE, "..", "..", "public")


from namematch import Matcher  # noqa: E402
import espn_alias as EA  # noqa: E402


def archive_players(season, data=None):
    data = data or json.load(open(os.path.join(PUBLIC, "savant-data.json")))
    return data["data"].get(season, {}).get("players", [])


# ESPN's team abbreviations in older seasons -> the NBA's for the same franchise-season
OLD = {"NJ": "NJN", "SEA": "SEA", "NO": "NOH", "NOK": "NOK", "CHA": "CHA", "VAN": "VAN", "WSH": "WAS",
       "GS": "GSW", "SA": "SAS", "NY": "NYK", "UTAH": "UTA", "PHX": "PHX", "BKN": "BKN"}


def idmap_for(games, players):
    """{ESPN id: NBA id} for the season: the aliases where the id is on the season's cards, then the
    name match on his first team and, when that finds no one, on his later teams, to an NBA id no other
    ESPN id of the season has (B141, espn_alias), after parting two men the first pass put on one NBA id
    (espn_alias.unmerge, B146). Unlike NBA Coaching it reads no saved ESPN map."""
    m = Matcher(players)
    on_cards = {str(p["id"]) for p in players}
    alias = {e: n for e, n in EA.aliases().items() if str(n) in on_cards}
    pairs, first = {}, {}
    for g in games:
        for pl in g["players"]:
            eid = pl["eid"]
            p = (pl["name"], OLD.get(pl["team"], pl["team"]))
            first.setdefault(eid, f"{pl['name']} ({pl['team']})")
            if p not in pairs.setdefault(eid, []):
                pairs[eid].append(p)
    pass1 = {eid: alias.get(str(eid)) if alias.get(str(eid)) is not None else m.find(*ps[0]) for eid, ps in pairs.items()}
    pass1 = EA.unmerge(pass1, {eid: ps[0][0] for eid, ps in pairs.items()}, {str(p["id"]): p["name"] for p in players},
                       {eid for eid in pairs if alias.get(str(eid)) is not None})
    got = EA.resolve(list(pairs), pass1, lambda e, taken: EA.later_match(m, pairs[e], taken))
    out = {eid: nid for eid, nid in got.items() if nid is not None}
    miss = {first[eid] for eid, nid in got.items() if nid is None}
    return out, sorted(miss)


_season_dates = S.season_dates


def last_day(season):
    """The date of a finished regular season's last game, by our own list (public/bcs/data/games, the site's nba.games):
    Aug 14 2020 for 2019-20, May 16 2021 for 2020-21. None while the season has no play-in or playoff game, or no list."""
    path = os.path.join(PUBLIC, "bcs", "data", "games", f"{season}.json.gz")
    if not os.path.exists(path):
        return None
    d = json.load(gzip.open(path))
    kind, day = d["columns"].index("type"), d["columns"].index("date")
    if all(r[kind] == "RS" for r in d["rows"]):
        return None
    return dt.date.fromisoformat(max(r[day] for r in d["rows"] if r[kind] == "RS"))


def _dates(season):
    """The regular season's calendar, to its last game. B423 (Dec 2026): main() stopped every season at June 30, so 2019-20
    was counted without the 88 seeding games of July 30 to August 14 2020."""
    a, b = _season_dates(season)
    return a, last_day(season) or b


S.season_dates = _dates
# Franchises under their old names: ESPN files the New Jersey Nets as "NJ" and the SuperSonics as
# "SEA", which the season-in-progress filter (modern abbreviations only) would drop.
S.NBA_TEAMS = set(S.NBA_TEAMS) | {"NJ", "NJN", "SEA", "NO", "NOH", "NOK", "CHH", "VAN"}


def main():
    cache, out_dir, first, last = sys.argv[1:5]
    os.makedirs(out_dir, exist_ok=True)
    data = json.load(open(os.path.join(PUBLIC, "savant-data.json")))
    y1, y2 = int(first[:4]), int(last[:4])
    for y in range(y1, y2 - 1, -1):
        season = f"{y}-{str(y + 1)[2:]}"
        dst = os.path.join(out_dir, f"{season}.json")
        if os.path.exists(dst):
            print(f"{season}: done already", flush=True)
            continue
        t0 = time.time()
        try:
            games = S.fetch_season(season, os.path.join(cache, season), log=lambda m: print(m, flush=True))
        except Exception as e:  # noqa
            print(f"{season}: fetch failed {repr(e)[:160]}", flush=True)
            continue
        players = archive_players(season, data)
        idmap, miss = idmap_for(games, players)
        # B488: a man whose plays carry another man's name counts as himself, as NBA Coaching has read him since B471
        counts = P.season_counts([MN.renamed(g) for g in games], T.parse_game)
        out = defaultdict(lambda: defaultdict(float))
        for eid, cnt in counts.items():
            nid = idmap.get(eid)
            if nid is None:
                continue
            for k, v in cnt.items():
                out[nid][k] += v
        json.dump({str(k): {kk: round(vv, 4) for kk, vv in v.items()} for k, v in out.items()},
                  open(dst, "w"), separators=(",", ":"))
        print(f"{season}: {len(games)} games, {len(out)} players mapped, {len(miss)} unmapped "
              f"({', '.join(miss[:6])}{'...' if len(miss) > 6 else ''}) in {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
