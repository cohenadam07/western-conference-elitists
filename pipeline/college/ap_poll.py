"""
ap_poll.py — the AP Top 25 week by week, for the card's "vs AP top 25" split (1.7.0).

One CBBD call per season (/rankings) plus one for the team directory (/teams, cached), through
cbbd_client.py and its monthly budget. Only the AP poll is kept, as ESPN team ids: no CBBD field
reaches public/ (check.mjs's banned list); the split's label and rates are WCE's.

Written to <COLLEGE_HOME>/ap/<season>.json: [[poll date YYYY-MM-DD, ESPN team id, rank], ...]
A game counts as "vs AP top 25" when the opponent was ranked in the last poll released on or
before the game's date. A season with no file shows no such split (not tracked, never zero).

    python3 ap_poll.py 2025-26 2024-25 ...      fetch (skips a finished season already on file, and the
                                                season in progress fetched in the last 20 hours)
"""
import bisect
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cbbd_client as CC  # noqa: E402
import config as C  # noqa: E402

DIR = os.path.join(CC.HOME, "ap")
TEAMS = os.path.join(CC.HOME, "ref", "teams.json")


def path(season):
    return os.path.join(DIR, f"{season}.json")


def espn_ids():
    if not os.path.exists(TEAMS):
        rows, _ = CC.get("/teams")
        os.makedirs(os.path.dirname(TEAMS), exist_ok=True)
        json.dump(rows, open(TEAMS, "w"))
    return {x["id"]: str(x["sourceId"]) for x in json.load(open(TEAMS)) if x.get("sourceId")}


def fetch(season):
    # a finished season once; the season in progress at most once every 20 hours (polls come out weekly)
    if os.path.exists(path(season)) and (season != C.CURRENT or time.time() - os.path.getmtime(path(season)) < 20 * 3600):
        return json.load(open(path(season)))
    ids = espn_ids()
    rows, _ = CC.get("/rankings", season=int(season[:4]) + 1)
    out = sorted({(str(r["pollDate"])[:10], ids[r["teamId"]], int(r["ranking"])) for r in rows
                  if str(r.get("pollType", "")).lower().startswith("ap") and r.get("ranking") and r.get("teamId") in ids and r.get("pollDate")})
    old = json.load(open(path(season))) if os.path.exists(path(season)) else []
    if len(out) < len(old):               # polls are only ever added: a short answer is the feed's, not the season's
        print(f"::warning::{season}: CBBD gave {len(out)} AP poll rows where {len(old)} are on file; keeping the file")
        return old
    if not out:
        print(f"::warning::{season}: CBBD gave no AP polls")
        return out
    os.makedirs(DIR, exist_ok=True)
    with open(path(season) + ".tmp", "w") as fh:
        json.dump([list(x) for x in out], fh)
    os.replace(path(season) + ".tmp", path(season))
    weeks = sorted({x[0] for x in out})
    print(f"{season}: {len(weeks)} AP polls, {len(out)} rows")
    # every poll has 25 teams (ties can add one), and polls come weekly: a gap means CBBD lacks a week,
    # and the games in it are read against the poll before
    import datetime as dt
    for w in weeks:
        n = sum(1 for x in out if x[0] == w)
        if not 25 <= n <= 27:
            print(f"::warning::{season}: the AP poll of {w} has {n} teams")
    for a, b in zip(weeks, weeks[1:]):
        if (dt.date.fromisoformat(b) - dt.date.fromisoformat(a)).days > 8:
            print(f"::warning::{season}: no AP poll between {a} and {b}")
    return out


def ranker(season):
    """-> f(team, date) = AP rank in the last poll on or before date, or None. None when no file."""
    if not os.path.exists(path(season)):
        return None
    polls = {}
    for d, t, r in json.load(open(path(season))):
        polls.setdefault(d, {})[t] = r
    dates = sorted(polls)

    def f(team, date):
        i = bisect.bisect_right(dates, str(date)[:10]) - 1
        return polls[dates[i]].get(str(team)) if i >= 0 else None
    return f


if __name__ == "__main__":
    for s in sys.argv[1:]:
        fetch(s)
