"""b43_from_cache.py — step 12 (B43): the past seasons' play-by-play counters, counted again under today's rules
(ext_pbp: a transition window of 7 s after a steal and 10 s after an opponent's miss), from the ESPN games already
on the Mac. Reads only; fetches nothing; deletes nothing.

    python3 tools/b43_from_cache.py <espn cache> <out dir> 2025-26 2002-03

Why not espn_history.py as the runbook first wrote it: the cache on the Mac (~/Basketball-Savant/espn-cache) is NBA
Coaching Savant's, at version "3c" (coaching/espn_games.py: espn_source's "3" plus venue, odds, attendance and
tip-off). espn_source.fetch_season expects "4" since wave 1 (Dec 8 2026, ESPN's final score for the box-score gate)
and, finding "3c", deletes every cached game and fetches all of them again: 31,305 games, 3.8 GB, from
site.api.espn.com under a browser-style name. Version 4 adds only `final`, which ext_pbp and espn_tables never read,
so the "3c" games count exactly as a "4" would.

This keeps espn_history.py's own loop, id mapping and output: it only swaps the fetch for a read of the cache, with
the same filter (final, regular season, games the NBA counts), and makes any network read raise.
"""
import gzip
import json
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import espn_source as S  # noqa: E402
import espn_history as H  # noqa: E402


def _no_network(url, *a, **k):
    raise RuntimeError(f'b43_from_cache: no network reads ({url[:80]})')


def cached_season(season, cache_dir, through=None, log=print, **_):
    """espn_source.fetch_season's result, from the cache alone. A final game missing from the cache is an error."""
    # The season's games from the cache's index.json ({gid: [date, season type, home, away]}): coaching/espn_games.py
    # writes every final game it holds there, already filtered by the NBA's own count (All-Star Weekend and the NBA
    # Cup final left out). days.json can't be walked alone: it keeps only days whose every game was final, so a day
    # with a postponement is missing from it (2020-21: 84 days; 15 of 24 seasons have at least one). days.json is
    # still read, to check that every final regular-season game it lists is in the index.
    import datetime as dt
    end = min(S.season_dates(season)[1], through or dt.date.today()).isoformat()
    index = json.load(open(os.path.join(cache_dir, 'index.json')))
    evs = [(g, v[0], 'STATUS_FINAL', v[1]) for g, v in index.items() if v[0] <= end]
    days = json.load(open(os.path.join(cache_dir, 'days.json')))
    listed = {e[0] for evs_ in days.values() for e in evs_ if e[2] == 'STATUS_FINAL' and e[3] in (2, None) and e[1] <= end}
    absent = listed - set(index)
    if absent:
        log(f'  note: {len(absent)} final games on days.json are not in index.json (the NBA does not count them?): '
            f'{", ".join(sorted(absent)[:5])}')
    finals = [(g, d) for g, d, st, stype in evs if st == 'STATUS_FINAL' and stype in (2, None)]
    missing = [g for g, _ in finals if not os.path.exists(os.path.join(cache_dir, 'games', f'{g}.json.gz'))]
    if missing:
        raise RuntimeError(f'{season}: {len(missing)} final games not in the cache ({", ".join(missing[:5])})')
    games = []
    for g, _ in finals:
        with gzip.open(os.path.join(cache_dir, 'games', f'{g}.json.gz'), 'rt') as fh:
            games.append(json.load(fh))
    skipped = [g for g in games if not S.counts_in_season(g)]
    games = [g for g in games if S.counts_in_season(g)]
    log(f'  cache: {len(games)} final games, 0 fetched' + (f"; {len(skipped)} the NBA doesn't count left out" if skipped else ''))
    games.sort(key=lambda r: (r['date'], r['gid']))
    return games


if __name__ == '__main__':
    S._get = _no_network
    S.fetch_season = cached_season
    H.S = S
    H.main()
