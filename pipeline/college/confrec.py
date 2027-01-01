"""
confrec.py — conference records, and which games are conference games (B319, Dec 22 2026).

The record under a team's name counted every game flagged a conference game: the conference tournament (Duke 2024-25
read 22-1 where it went 19-1) and, since ESPN began flagging every game in Nov 2026, two Big 12 teams meeting at
Players Era (Kansas read 1-1 before a conference game had been played).

  records(season)      {team id: [wins, losses]} as ESPN's own standings have them. A finished season's are in the
                       repo, seed/conference_records.json, so no build needs ESPN for them. The season in progress is
                       asked for on every cloud refresh (refresh()) and kept in <ESPN cache>/<season>/standings.json; a
                       copy over MAX_AGE_H old is not used, and the records then read as not tracked, never as a count.
  kinds(G, rec)        {gid: 0 not a conference game, 1 conference, 2 conference tournament}. ESPN's flag and the same
                       conference (espn_cbb.conf_game) say which games might count; the standings say which did. A game
                       goes when the winner has more wins and the loser more losses than ESPN gives them, earliest
                       first: Maui, the Battle 4 Atlantis, a series two members booked outside the league schedule.
                       Games against a team the standings leave out (left_out) stay as flagged and judge nobody.
  disagree(G, k, rec)  the gate: teams whose games marked 1 do not add up to ESPN's record.

  leagues(season, ids) the league each team was in that season, put right in {team id: {conf: ...}}. ESPN's team table
                       for 2009-10 and 2010-11 has no Ohio Valley, Southland, Big South or Great West, so 40 team-seasons
                       read as a league the school joined later, or as one it never was in (Murray State, MEAC). ESPN's
                       own standings for the same seasons have all four (B675, Jan 1 2027): seed/conference_leagues.json.

    python3 confrec.py leagues                      ask ESPN's standings for those two seasons' leagues again
    python3 confrec.py seed 2009-10 2010-11 ...     write those finished seasons' records into the repo's file
"""
import json
import os
import re
import sys
import time
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import espn_cbb as E  # noqa: E402

SEED = os.path.join(HERE, "seed", "conference_records.json")
LEAGUES = os.path.join(HERE, "seed", "conference_leagues.json")
URL = "https://site.api.espn.com/apis/v2/sports/basketball/mens-college-basketball/standings?season={}&group=50"
MAX_AGE_H = 36
MIN_TEAMS = 300              # D1 has had 346 to 365 teams since 2009-10: a shorter answer is a broken one
TOURNEY = re.compile(r"TOURNAMENT|CHAMPIONSHIP|\bCHAMP\b|\bTR\b|PLAYOFFS?\b|\bROUND\b|QUARTERFINAL|SEMIFINAL|\bFINAL\b", re.I)
# The gate. Every season, Dec 22 2026: no team disagrees in twelve of sixteen, 13 of 358 at most (2021-22: ESPN gives
# each of them more results than it has games for them). In progress a refresh can hold a night the standings do not.
MAX_SHARE = 0.04
SLACK = {False: 0, True: 2}
# Listed 0-0 with this many league games played: left out, not waiting for its first (an event has 3 games at most, and
# a refresh can be a night or two ahead of the standings)
OMITTED_MIN = 6


def parse(doc):
    """ESPN's standings answer -> {team id: [conference wins, conference losses]}."""
    out = {}

    def walk(node):
        for e in (node.get("standings") or {}).get("entries") or []:
            s = next((x.get("summary") or x.get("displayValue") for x in e.get("stats") or [] if x.get("type") == "vsconf"), None)
            m = re.fullmatch(r"(\d+)-(\d+)", s or "")
            if m:
                out[str(e["team"]["id"])] = [int(m.group(1)), int(m.group(2))]
        for c in node.get("children") or []:
            walk(c)
    walk(doc or {})
    return out


def parse_leagues(doc):
    """ESPN's standings answer -> {team id: conference id}. Six leagues list their teams under divisions, which have ids of
    their own: the league is the one right under Division I."""
    out = {}

    def walk(node, league):
        for e in (node.get("standings") or {}).get("entries") or []:
            out[str(e["team"]["id"])] = league
        for c in node.get("children") or []:
            walk(c, league or str(c["id"]))
    walk(doc or {}, None)
    return out


def leagues(season, teams):
    """Put each team's league right in ids.json's {team id: {"conf": ...}}, for the seasons ESPN's team table gets wrong."""
    with open(LEAGUES) as fh:
        was = json.load(fh)["seasons"].get(season) or {}
    for t, c in was.items():
        if t in teams:
            teams[t]["conf"] = c
    return teams


def seed_leagues(seasons=("2009-10", "2010-11")):
    doc = {"source": "ESPN's standings by conference, a team's league that season (confrec.py leagues)", "seasons": {}}
    for s in seasons:
        m = parse_leagues(E.get(URL.format(E.season_year(s))))
        if len(m) < MIN_TEAMS or None in m.values():
            raise SystemExit(f"{s}: ESPN's standings hold {len(m)} teams; nothing written")
        doc["seasons"][s] = dict(sorted(m.items(), key=lambda x: int(x[0])))
    with open(LEAGUES, "w") as fh:
        fh.write(json.dumps(doc, indent=0, separators=(",", ":")).replace(",\n\"", ",\"") + "\n")


def ask(season):
    rec = parse(E.get(URL.format(E.season_year(season))))
    if len(rec) < MIN_TEAMS:
        raise RuntimeError(f"ESPN's {season} standings hold {len(rec)} teams")
    return rec


def _live(season):
    return os.path.join(E.ROOT, season, "standings.json")


def refresh(season, log=print):
    """The season in progress, asked for now. A failure keeps the last copy and its time."""
    try:
        rec = ask(season)
    except Exception as ex:  # noqa
        log(f"::warning::ESPN's standings for {season} failed ({type(ex).__name__}: {ex}); the last copy stands for {MAX_AGE_H} hours")
        return False
    p = _live(season)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + ".tmp", "w") as fh:
        json.dump({"fetched": time.time(), "season": season, "teams": rec}, fh, separators=(",", ":"))
    os.replace(p + ".tmp", p)
    return True


def records(season, log=print):
    with open(SEED) as fh:
        seed = json.load(fh)["seasons"]
    if season in seed:
        return seed[season]
    try:
        with open(_live(season)) as fh:
            d = json.load(fh)
    except (OSError, ValueError):
        d = {}
    if d.get("teams") and time.time() - d.get("fetched", 0) <= MAX_AGE_H * 3600:
        return d["teams"]
    log(f"::warning::{season}: no ESPN standings under {MAX_AGE_H} hours old; conference records are not tracked in this build")
    return {}


def _sides(r):
    """(winner, loser)."""
    return (r.home, r.away) if r.hs > r.as_ else (r.away, r.home)


def _count(rows):
    w, l_ = Counter(), Counter()
    for r in rows:
        a, b = _sides(r)
        w[a] += 1
        l_[b] += 1
    return w, l_


def left_out(rows, rec):
    """Teams whose league games ESPN's standings do not count, for them or for the team across from them: not listed at
    all, or listed 0-0 over a league schedule (UC San Diego, 2020-21 and 2021-22). Judging anybody by a count that holds
    their games threw out real ones (UC Santa Barbara v Cal State Fullerton, Jan 1 and 2, 2021)."""
    n = Counter(t for r in rows for t in (r.home, r.away))
    return {t for t in n if t not in rec or (list(rec[t]) == [0, 0] and n[t] >= OMITTED_MIN)}


def _judged(rows, rec):
    out = left_out(rows, rec)
    return [r for r in rows if r.home not in out and r.away not in out]


def kinds(G, rec):
    end = int(str(G.date.min())[:4]) + 1 if len(G) else 0          # the spring the season ends in
    out = dict.fromkeys(G.gid, 0)
    # ESPN has flagged every game since Nov 2026, the NCAA tournament's too: no postseason game is a conference game
    c = G[(G.non_d1 == 0) & G.confgame.astype(bool) & (G.stype == 2)].sort_values(["date", "gid"])
    t = c.note.fillna("").str.contains(TOURNEY) & (c.date >= f"{end}-02-20")
    out.update(dict.fromkeys(c.gid[t], 2))
    rows = list(c[~t].itertuples())
    out.update((r.gid, 1) for r in rows)
    if not rec:                    # nothing to judge by: a named event at a neutral site before January is not one
        out.update((r.gid, 0) for r in rows if r.neutral and r.note and str(r.date)[5:7] in ("11", "12"))
        return out
    rows = _judged(rows, rec)
    w, l_ = _count(rows)
    for r in rows:
        a, b = _sides(r)
        if w[a] > rec[a][0] and l_[b] > rec[b][1]:
            out[r.gid] = 0
            w[a] -= 1
            l_[b] -= 1
    return out


def shown(G, kind, rec):
    """The records a page may show: a left-out team's 0-0 is not its record, so it reads as not tracked."""
    out = left_out([r for r in G.itertuples() if kind.get(r.gid) == 1], rec)
    return {t: v for t, v in rec.items() if t not in out}


def disagree(G, kind, rec, live):
    """[(team, our games marked conference, ESPN's record)] beyond SLACK."""
    w, l_ = _count(_judged([r for r in G.itertuples() if kind.get(r.gid) == 1], rec))
    return [(t, f"{w[t]}-{l_[t]}", f"{v[0]}-{v[1]}") for t, v in sorted(rec.items()) if max(abs(w[t] - v[0]), abs(l_[t] - v[1])) > SLACK[live]]


def seed(seasons):
    doc = json.load(open(SEED)) if os.path.exists(SEED) else {"seasons": {}}
    doc = {"source": "ESPN's men's college basketball standings, Division I, one call a season: {team id: [conference wins, conference losses]}. Written by pipeline/college/confrec.py seed.",
           "seasons": doc["seasons"]}
    for s in seasons:
        rec = ask(s)
        doc["seasons"][s] = {t: rec[t] for t in sorted(rec, key=int)}
        print(s, len(rec), "teams")
    body = ",\n".join(f'  "{s}": {json.dumps(doc["seasons"][s], separators=(",", ":"))}' for s in sorted(doc["seasons"]))
    with open(SEED, "w") as fh:
        fh.write('{"source": %s,\n "seasons": {\n%s\n}}\n' % (json.dumps(doc["source"]), body))


if __name__ == "__main__":
    if sys.argv[1] == "leagues":
        seed_leagues()
    elif sys.argv[1] == "seed":
        seed(sys.argv[2:])
