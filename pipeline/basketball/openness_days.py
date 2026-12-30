"""
openness_days.py: how open each player's makes and misses were, one game day at a time, on Adam's Mac (Dec 2026).

    PYTHONPATH=<repo>/pipeline/basketball python3 openness_days.py nightly [--season 2026-27] --out DIR
    PYTHONPATH=<repo>/pipeline/basketball python3 openness_days.py add FILE.jsonl [--season 2026-27]

WHY. NBA.com counts a player's shots by how far the closest defender was, for a season or any run of dates, never shot
by shot. Asked for one day, one quarter and one range, the counts are so small that most shots can be told apart:
playmaking.open_labels does that in the cloud, for assists. stats.nba.com refuses cloud servers, so only the Mac can ask.

THE ASK. LeagueDashPlayerPtShot, the same table the card's Closest defender split comes from: every player, one day x one
quarter x four ranges, overtime included. 16 requests for a day, 4 more for each overtime (and 4 to learn there was
none). Asked through tracking_games.ask: one at a time, spaced out, and when NBA.com stops answering the run stops and
says so. It never tries to get around a refusal.

WHERE. <root>/<season>/<YYYY-MM-DD>.json on the WCE SSD, beside the other day tables; the newest REDO game days are asked
again each night, because NBA.com corrects its tracking after a game. `nightly` then writes every saved day into
<out>/openness/<season>.json.gz, which publish_tracking.sh uploads with the rest:

    {"schema", "season", "through", "generated", "days": {day: {quarter: {player id: [[2PM, 3PM, 2PA, 3PA] x 4 ranges]}}}}

Ranges, in order: 0-2 feet, 2-4, 4-6, 6 or more. A day is written only when every request for it was answered.
"""
import argparse
import datetime as dt
import gzip
import json
import os
import sys

import tracking_games as TG

ROOT = os.environ.get("WCE_OPENNESS", "/Volumes/WCE/wce-data/nba-openness")
RANGES = ["0-2 Feet - Very Tight", "2-4 Feet - Tight", "4-6 Feet - Open", "6+ Feet - Wide Open"]
REDO = 3
MAX_OT = 6
COLS = ("FG2M", "FG3M", "FG2A", "FG3A")


def put(day, quarter, rng, rows):
    """rows: (player id, 2PM, 3PM, 2PA, 3PA) for one quarter and range, into the day's {quarter: {player: ...}}."""
    q = day.setdefault(str(quarter), {})
    for pid, *n in rows:
        if any(n):
            q.setdefault(str(int(pid)), [[0, 0, 0, 0] for _ in RANGES])[rng] = [int(v) for v in n]


def fetch_day(season, date):
    day = {}
    for q in range(1, 5 + MAX_OT):
        got = 0
        for i, name in enumerate(RANGES):
            h, rows = TG.result_set(TG.ask("leaguedashplayerptshot", "LeagueDashPlayerPtShot", TG.params_for(
                season, dict(per_mode_simple="Totals", period_nullable=str(q), close_def_dist_range_nullable=name), date)))
            ix = [h.index(c) for c in ("PLAYER_ID",) + COLS]
            put(day, q, i, [[r[k] or 0 for k in ix] for r in rows])
            got += len(rows)
        if q <= 4 and not got:
            raise ValueError(f"{date} quarter {q}: NBA.com answered with no shots; not saved, tried again next run")
        if q > 4 and not got:
            break
    return day


def _path(root, season, date):
    return os.path.join(root, season, date + ".json")


def save(root, season, date, day):
    os.makedirs(os.path.join(root, season), exist_ok=True)
    p = _path(root, season, date)
    with open(p + ".tmp", "w") as g:
        json.dump(day, g, separators=(",", ":"), sort_keys=True)
    os.replace(p + ".tmp", p)


def bundle(root, season, out):
    d = os.path.join(root, season)
    dates = sorted(f[:-5] for f in os.listdir(d) if f.endswith(".json")) if os.path.isdir(d) else []
    if not dates:
        return 0
    doc = {"schema": 1, "season": season, "through": dates[-1], "generated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
           "days": {x: json.load(open(_path(root, season, x))) for x in dates}}
    os.makedirs(os.path.join(out, "openness"), exist_ok=True)
    with gzip.open(os.path.join(out, "openness", season + ".json.gz"), "wt") as g:
        json.dump(doc, g, separators=(",", ":"))
    return len(dates)


def nightly(root, season, out, days=None, today=None):
    if not os.path.isdir(os.path.dirname(root.rstrip("/"))):
        TG.log(f"openness: the SSD folder {os.path.dirname(root.rstrip('/'))} is not there; not updated")
        return 2
    rc, today = 0, today or TG._today()
    try:
        days = [d for d in (days if days is not None else TG.game_days(season)) if d < today]
        todo = [d for d in days if d in days[-REDO:] or not os.path.exists(_path(root, season, d))]
        for d in todo:
            save(root, season, d, fetch_day(season, d))
        TG.log(f"openness: {len(todo)} game days read, {len(days)} in all")
    except Exception as e:  # noqa: the days already saved still go up; the page says how far they reach
        TG.log(f"openness: stopped ({repr(e)[:200]})")
        rc = 3
    n = bundle(root, season, out)
    TG.log(f"openness: {n} days in the upload")
    return rc


def add(root, season, path):
    """Days already read, one line a request ({"d": "1223", "q": 1, "b": 0, "r": [[id, 2PM, 2PA, 3PM, 3PA], ...]}): the
    first season's backfill (Dec 29 2026). Only days with all four ranges of all four quarters are kept."""
    days, seen, y = {}, {}, int(season[:4])
    for line in open(path):
        r = json.loads(line)
        m = int(r["d"][:2])
        date = f"{y if m >= 7 else y + 1}-{r['d'][:2]}-{r['d'][2:]}"
        put(days.setdefault(date, {}), r["q"], r["b"], [(p, m2, m3, a2, a3) for p, m2, a2, m3, a3 in r["r"]])
        seen.setdefault(date, set()).add((r["q"], r["b"]))
    full = [d for d in days if {(q, b) for q in (1, 2, 3, 4) for b in range(4)} <= seen[d]]
    for d in full:
        save(root, season, d, days[d])
    return len(full)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["nightly", "add"])
    ap.add_argument("file", nargs="?")
    ap.add_argument("--season", default="2026-27")
    ap.add_argument("--root", default=ROOT)
    ap.add_argument("--out")
    a = ap.parse_args()
    if a.cmd == "add":
        print(add(a.root, a.season, a.file), "days added")
        sys.exit(0)
    sys.exit(nightly(a.root, a.season, os.path.abspath(a.out)))
