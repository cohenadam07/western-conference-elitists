"""
rapm_stints.py — the stints RAPM is fit on, from one ESPN game as espn_tables.parse_game reads it.

    rows(g, parsed) -> {"rows": [...], "check": {...}}
    record(g, parsed) -> the same with the game's id, date, teams and whether the floor was neutral
        g       the normalized ESPN game (espn_source), its box without repeated rows
        parsed  espn_tables.parse_game(g)

The parser's fives, possessions and shot values are used as they are, so RAPM stands on the same
stints as every other NBA Savant play-by-play stat. Three things are RAPM's own:

  1. Points. ESPN's plays leave baskets out in places (2015-16, October to February: 3% of all points;
     1,317 of its 2,460 team-games don't add up to the box). Where a team's scoring plays add up to its
     box score, a stint has the points of its plays, so a free throw belongs to the five on the floor
     when it was shot. Where they don't, a stint has the change in ESPN's running score, which has the
     baskets the plays lack. Measured Dec 2026 on five seasons: the plays match the box and the running
     score doesn't in 45 team-games, the other way round in 991, nearly all of 2015-16.
  2. Every shooter's threes and free throws in the stint, which the luck adjustment (rapm.py) needs.
     End-of-quarter heaves are left out: they are not attempts his percentage describes.

  3. Points and possessions stay together (place(), Dec 22 2026). A sub who checks in between a foul and its
     free throws, or between two of them, splits one possession over two fives: the parser counts the possession
     where it ends and the points where they went in, so the first five could have points with no possession, and
     a rate per possession drops them (0.7% to 0.9% of all points a season), while the men who checked in were
     charged a whole possession for the last free throw. Here a trip to the line belongs to the five on the floor
     when the foul was called, its possession with it, the way the public possession trackers do it. Anything else
     a five scored or shot without a possession ending goes to the five its possession ended with.

A stint of no seconds counts if it holds anything: the five between two free throws, when a sub checks in.

A row: [period, start, end, home5, away5, poss_h, poss_a, pts_h, pts_a, margin_home_start,
        shots_h, shots_a]   shots: [[espn id, 3PA, 3PM, FTA, FTM], ...]
"""
import espn_tables as T


def _score(p):
    h, a = p.get("score_home"), p.get("score_away")
    if h is None or a is None:
        return None
    try:
        return int(h), int(a)
    except (TypeError, ValueError):
        return None


def _abs(p):
    """Seconds since tip-off."""
    per, clock = int(p["period"]), float(p["clock"])
    if per <= 4:
        return (per - 1) * 720.0 + 720.0 - clock
    return 2880.0 + (per - 5) * 300.0 + 300.0 - clock


def _foul(p):
    """A foul that can send a man to the line. Technicals are shot by whoever is on the floor."""
    return "foul" in (p.get("type") or "").lower() and "technical" not in p["type"].lower() and int(p["tid"] or 0) not in T.BENCH_IDS


def _called_in(stints, j, clock):
    """The stint the foul was called in: the nearest one back from j, at the same clock, that logged one. None: none did."""
    i = j - 1
    while i >= 0 and stints[i].period == stints[j].period:
        if any(_foul(p) and abs(p["clock"] - clock) < 0.01 for p in stints[i].plays):
            return i
        if stints[i].start > clock + 0.01:
            return None
        i -= 1
    return None


def _missed_to(stints, j, at, team):
    """The last free throw missed: the stint holding the defense's rebound that ended the possession, or None."""
    for k in range(j, len(stints)):
        if stints[k].period != stints[j].period:
            return None
        for p in stints[k].plays[at + 1 if k == j else 0:]:
            tid = int(p["tid"] or 0)
            if tid == T.DREB_ID and p.get("team") != team:
                return k
            if tid == T.OREB_ID or T.is_fg(p) or T.is_ft(p) or T.is_turnover(tid) or tid in T.END_PERIOD_IDS:
                return None
    return None


def place(stints, out, sides):
    """Move points and possessions to the five they belong to, in place (point 3 above). Totals don't change.
    -> [free throws moved, possessions moved, points that went with a possession that ended later, points left with none]"""
    n = [0, 0, 0, 0]
    shots = [[{e: v for e, *v in r[10 + i]} for i in (0, 1)] for r in out]

    def shift(a, b, i, e, v):
        v = list(v)                            # v may be the very list being emptied
        for k, d in ((a, -1), (b, 1)):
            x = shots[k][i].setdefault(e, [0, 0, 0, 0])
            for q in range(4):
                x[q] += d * v[q]

    for j, s in enumerate(stints):
        for at, p in enumerate(s.plays):
            tid = int(p["tid"] or 0)
            if abs(p["clock"] - s.start) > 0.01 or _foul(p) or T.is_fg(p) or T.is_turnover(tid):
                break                          # play went on with this five: what follows is theirs
            if not T.is_ft(p) or tid in T.FT_TECH_IDS or p.get("team") not in sides:
                continue
            i = _called_in(stints, j, p["clock"])
            if i is None:
                break
            side, made = sides.index(p["team"]), int(bool(p.get("scoring")))
            out[i][7 + side] += made
            out[j][7 + side] -= made
            n[0] += 1
            if p.get("ath"):
                shift(j, i, side, p["ath"][0], [0, 0, 1, made])
            if T.FT_LAST.get(tid) and tid not in T.FT_KEEP_BALL:
                k = j if made else _missed_to(stints, j, at, p["team"])
                if k is not None and out[k][5 + side] > 0:
                    out[k][5 + side] -= 1
                    out[i][5 + side] += 1
                    n[1] += 1
                break                          # the trip is over
    for side in (0, 1):
        for j, r in enumerate(out):
            mine = {e: v for e, v in shots[j][side].items() if any(v)}
            if r[5 + side] > 0 or not (r[7 + side] or mine):
                continue
            same = [k for k in range(len(out)) if out[k][0] == r[0] and out[k][5 + side] > 0]
            to = next((k for k in same if k > j), same[-1] if same else None)
            if to is None:
                n[3] += r[7 + side]
                continue
            n[2] += r[7 + side]
            out[to][7 + side] += r[7 + side]
            r[7 + side] = 0
            for e, v in mine.items():
                shift(j, to, side, e, v)
    for r, sh in zip(out, shots):
        r[10], r[11] = ([[e] + v for e, v in sorted(x.items()) if any(v)] for x in sh)
    return n


def rows(g, parsed):
    home, away = g["home"], g["away"]
    sides = (home, away)
    stints = [s for s in parsed["stints"] if s.t.get(home) is not None and s.t.get(away) is not None]
    box = [sum(int(p.get("pts") or 0) for p in g["players"] if p.get("team") == t) for t in sides]

    last, out, moved = (0, 0), [], []            # moved: the running score's change across each stint
    for s in stints:
        start, shots = last, {home: {}, away: {}}
        for p in s.plays:
            sc = _score(p)
            if sc is not None:
                last = sc
            team = p.get("team")
            if team not in shots or not p.get("ath"):
                continue
            ft = T.is_ft(p)
            if not ft and not (T.is_fg(p) and (p.get("pts_att") or 0) == 3):
                continue
            r = shots[team].setdefault(p["ath"][0], [0, 0, 0, 0])
            r[2 if ft else 0] += 1
            r[3 if ft else 1] += int(bool(p.get("scoring")))
        moved.append((last[0] - start[0], last[1] - start[1]))
        h5, a5 = ([x for x in s.on.get(t, ()) if x is not None] for t in sides)
        out.append([s.period, round(s.start, 1), round(s.end, 1), sorted(h5), sorted(a5),
                    int(s.t[home]["poss"]), int(s.t[away]["poss"]), 0, 0, 0,
                    [[e] + v for e, v in sorted(shots[home].items())], [[e] + v for e, v in sorted(shots[away].items())]])

    final, used = [], []
    for i, t in enumerate(sides):
        plays = [int(s.t[t]["pts"]) for s in stints]
        by_plays = sum(plays) == box[i] or sum(plays) == last[i]
        pts = plays if by_plays else [m[i] for m in moved]
        used.append("plays" if by_plays else "score")
        final.append(sum(pts))
        for r, v in zip(out, pts):
            r[7 + i] = v
    margin = 0
    for r in out:
        r[9] = margin
        margin += r[7] - r[8]
    placed = place(stints, out, sides)

    secs = sum(s.seconds for s in stints)
    periods = max((s.period for s in stints), default=4)
    end = float(2880 + 300 * max(0, periods - 4))
    # The longest stretch of game clock with no play logged: in 2002-03 ESPN has games whose first nine
    # minutes are simply absent, running score included, so stints that cover the clock prove nothing alone.
    ts = sorted(_abs(p) for s in stints for p in s.plays)
    gap = max(b - a for a, b in zip([0.0] + ts, ts + [end]))
    not5 = sum(1 for s, r in zip(stints, out) if s.seconds > 0 and not (len(r[3]) == 5 and len(r[4]) == 5))
    out = [r for r, s in zip(out, stints) if s.seconds > 0 or r[5] or r[6] or r[7] or r[8] or r[10] or r[11]]
    return {"rows": out, "check": {"sec": round(secs, 1), "sec_expected": end, "final": final, "box": box, "points": used,
                                   "poss": [sum(r[5] for r in out), sum(r[6] for r in out)],
                                   "neg": sum((r[7] < 0) + (r[8] < 0) for r in out), "not5": not5, "gap_max": round(gap, 1),
                                   "placed": placed}}


def neutral(g):
    """No home court: ESPN's own flag, and every game of the 2020 bubble (July 30 to August 14, all of them at
    Disney World), which ESPN files with an ordinary home team."""
    return bool(g.get("neutral") or (g.get("extra") or {}).get("neutral")) or "2020-07-01" <= g["date"] <= "2020-10-31"


def record(g, parsed):
    """One normalized ESPN game -> its RAPM record, players still under ESPN ids."""
    return {"gid": str(g["gid"]), "date": g["date"], "home": g["home"], "away": g["away"], "neutral": neutral(g), **rows(g, parsed)}


def remap(x, idmap):
    """ESPN ids -> NBA ids, in place; a man with no NBA id keeps "e<ESPN id>"."""
    m = lambda e: idmap.get(str(e), f"e{e}")  # noqa: E731
    for r in x["rows"]:
        r[3], r[4] = [m(e) for e in r[3]], [m(e) for e in r[4]]
        for sh in r[10] + r[11]:
            sh[0] = m(sh[0])
    return x
