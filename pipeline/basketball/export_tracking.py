"""
export_tracking.py — the Mac's half of the in-season refresh: the NBA tables the cloud can't reach.

    cd ~/Basketball-Savant && PYTHONPATH=<repo>/pipeline/basketball \\
        python3 <repo>/pipeline/basketball/export_tracking.py <out_dir> [season]

stats.nba.com refuses cloud servers, and its tracking (drives, passing, shot defense, gravity,
matchups), Synergy play types and hustle tables have no public twin, so the cloud refresh
(cloud_refresh.py) can't build them. This runs the normal refresh on the Mac (same engine code
as the cloud, from the repo), records every one of those requests, and writes exactly those
responses to <out_dir> under the engine's own cache keys, with a manifest. publish_tracking.sh
pushes them to the tracking-data branch; the next cloud run answers those requests from it, so
everything built on them (play types, matchups, defensive role, Guardometer, weakness comps,
team play types) comes out exactly as on the Mac.

Nothing here publishes to the site: the cloud is the only writer of public/savant-current.json.
"""
import datetime as dt
import gzip
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import savant_config as C  # noqa: E402
import nba_answers as NA  # noqa: E402
import savant_engine as E  # noqa: E402
from espn_shim import UNAVAILABLE, is_mac_table  # noqa: E402

out_dir = os.path.abspath(sys.argv[1])
season = sys.argv[2] if len(sys.argv) > 2 else C.SEASON
seen = {}

_call, _call_frames = E.call, E.call_frames
watch = NA.Watch()


def _note(name, params, frames):
    if is_mac_table(name, params) and (any("season" in k and v == season for k, v in params.items())
                                       or name == "BoxScoreDefensiveV2"):
        for fr in frames:
            seen[E._key(name, params, fr)] = {"name": name, "params": params, "frame": fr}


def call(EndpointClass, params, frame=0, use_cache=True):
    df = _call(EndpointClass, params, frame, use_cache)
    if E._fresh(params):
        watch.after(len(E.STALE_USED))
    _note(EndpointClass.__name__, params, [frame])
    return df


def call_frames(EndpointClass, params, frames, use_cache=True):
    out = _call_frames(EndpointClass, params, frames, use_cache)
    if E._fresh(params):
        watch.after(len(E.STALE_USED))
    _note(EndpointClass.__name__, params, list(frames))
    return out


E.call, E.call_frames = call, call_frames

import refresh_current as R  # noqa: E402

print(f"=== tracking export {season} ({dt.datetime.now():%Y-%m-%d %H:%M}) ===")
if not NA.answers(lambda: NA.season_log(season)):
    NA.stop()
rc = R.main(season)
if rc not in (0,):
    print(f"refresh exited {rc}; nothing exported")
    sys.exit(rc)
try:
    import teams_engine as TE
    os.makedirs(os.path.join("out", "site"), exist_ok=True)
    TE.build_current(os.path.join("out", "site"), season)      # team play types
except Exception as e:  # noqa
    print(f"  teams (team play types): failed ({repr(e)[:100]})")

try:
    # NBA Coaching Savant's team tables for the season (tracking, hustle, Synergy, zone, staffs):
    # the same E.call, so they are recorded above and ride this upload to the cloud
    sys.path.insert(0, os.path.join(HERE, "coaching"))
    import nba_pulls as NP  # noqa: E402
    for fn in (NP.tracking, NP.hustle, NP.synergy, NP.zone, NP.rosters):
        fn([season])
except Exception as e:  # noqa
    print(f"  coaching tables: failed ({repr(e)[:100]})")

_, through = R.game_dates(season)
shutil.rmtree(out_dir, ignore_errors=True)
os.makedirs(out_dir)
n = 0
stale = set(s.split(" ", 1)[0] for s in E.STALE_USED)
for key, rec in seen.items():
    src = os.path.join(C.CACHE_DIR, key + ".json")
    if not os.path.exists(src):
        continue
    with open(src, "rb") as f, gzip.open(os.path.join(out_dir, key + ".json.gz"), "wb") as g:
        shutil.copyfileobj(f, g)
    n += 1
# The NBA's team-game log for the season (LeagueGameLog: regular season, playoffs, play-in), under the engine's own
# keys: NBA Coaching Savant's build reads it as its schedule (coaching/registry.game_logs, which looks here through
# BCS_NBA_TABLES when the cache has none), and the schedule is where the Data Room's nba_gid comes from. The cloud
# can't fetch it, so until Dec 2026 the season in progress had NBA ids only for the games of the Mac's last full
# coaching build: 88 of 410 in 2026-27 (B77). The refresh above already calls it on the Mac; when it didn't, this
# call does. Not a Mac table: the cloud's shim keeps answering LeagueGameLog from ESPN, so NBA Savant is unchanged.
game_log = {}
try:
    from nba_api.stats.endpoints import leaguegamelog as _LGL
    for st in ("Regular Season", "Playoffs", "PlayIn"):
        params = dict(season=season, season_type_all_star=st, player_or_team_abbreviation="T")
        df = E.call(_LGL.LeagueGameLog, params)
        key = E._key("LeagueGameLog", params, 0)
        src = os.path.join(C.CACHE_DIR, key + ".json")
        if df is None or not len(df) or not os.path.exists(src):
            continue
        with open(src, "rb") as f, gzip.open(os.path.join(out_dir, key + ".json.gz"), "wb") as g:
            shutil.copyfileobj(f, g)
        game_log[st] = dict(key=key, games=int(df["GAME_ID"].nunique()), through=str(df["GAME_DATE"].max())[:10])
    print("  game log: " + (", ".join(f"{st} {v['games']} games through {v['through']}" for st, v in game_log.items()) or "none"))
except Exception as e:  # noqa
    print(f"  game log: failed ({repr(e)[:100]})")
# The NBA's PlayerIndex for the season (every player with an NBA id, today's teams): the cloud
# matches ESPN's new players against it (cloud_refresh.known_players), so a player the NBA added
# after the seed was recorded gets his real id the next run, not a stand-in (B11, Dec 2026).
# Its own file, not an engine cache key: the cloud's shim keeps answering PlayerIndex from ESPN.
try:
    from nba_api.stats.endpoints import playerindex as _PI
    pix = E.call(_PI.PlayerIndex, dict(season=season, league_id="00", historical_nullable="1"))
    with gzip.open(os.path.join(out_dir, "player_index.json.gz"), "wt") as g:
        g.write(pix.to_json(orient="split", index=False))
    print(f"  player index: {len(pix)} players ({int((pix.get('STATS_TIMEFRAME') == 'Season').sum())} this season)")
except Exception as e:  # noqa
    print(f"  player index: failed ({repr(e)[:100]})")
json.dump({"season": season, "through": through,
           "generated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
           "stale": sorted(stale & UNAVAILABLE),
           # the NBA game ids behind this season's defensive box scores (the cloud can't list them)
           "defbox_games": sorted({str(r["params"].get("game_id")) for r in seen.values() if r["name"] == "BoxScoreDefensiveV2"}),
           # the NBA's game log above (B77): its key, games and last date per season type
           "game_log": game_log,
           "tables": sorted(seen.values(), key=lambda r: (r["name"], json.dumps(r["params"], sort_keys=True), r["frame"]))},
          open(os.path.join(out_dir, "manifest.json"), "w"), indent=0)
print(f"exported {n} tables (through {through}) to {out_dir}")
