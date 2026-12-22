"""
rapm_stints.py — the stints RAPM is fit on, from one ESPN game, repaired.

    pa = attempted(g)              # BEFORE parse_game, which rewrites pointsAttempted in place
    rows(g, parsed, pa) -> {"rows": [...], "check": {...}}
        g       a game normalized by espn_source (espn_games' cache)
        parsed  espn_tables.parse_game(g), which coaching/gamefile.py runs anyway

The published stint table (nba.coaching_stints, coaching/build.py write_stints) is left as it is.
Three things in it are wrong for a regression on every possession, measured Nov 2026 against
the NBA's own team totals (research/rapm/audit_*.py):

  1. Zero-second stints are dropped (gamefile.py keeps only stints with seconds > 0). Those are
     the fives that exist between two free throws when a substitute checks in, so the second
     free throw, its FTA and the possession it ends went with them: ~1% of FTA and 0.15% of
     points in a modern season. Kept here. The NBA's convention stands: a point belongs to the
     five on the floor when it was scored, as in its plus-minus and on/off (and onoffadj).
  2. ESPN's play-by-play is missing plays in places (2002-03: a fifth of the points; 2015-16,
     October to February: 3%), but its running score (score_home / score_away on every play)
     is right. Points here are the change in that score across the stint, not a sum of scoring
     plays, so a game's stints add up to its final score.
  3. Three-point attempts: 2002-03 has none (pointsAttempted is never 3) and 2021-22 misses 9%
     (pointsAttempted is 0). Rebuilt from the play text, the made shot's value and, failing
     both, the shot's coordinates (is_three).

Possessions can't be repaired where plays are missing; the season gate (rapm.py) drops games
whose stints don't cover the clock.

Each row also carries every shooter's threes and free throws in the stint (end-of-quarter
heaves left out: they are not attempts the shooter's percentage describes), which is what the
luck adjustment needs: each attempt is valued at the shooter's season percentage, shrunk toward
league average (rapm.py).

A row: [period, start, end, home5, away5, poss_h, poss_a, pts_h, pts_a, margin_home_start,
        shots_h, shots_a]   shots: [[espn id, 3PA, 3PM, FTA, FTM], ...]
"""
import math

import espn_tables as T

ARC = 23.75          # feet, the NBA's line above the break
CORNER = 22.0        # feet, in the corners (y within 14 feet of the baseline)


def attempted(g):
    """ESPN's own pointsAttempted per play id, taken before espn_tables.parse_game overwrites it
    (it sets 2 on every shot whose text doesn't say three, to repair 2021-22)."""
    att = {p.get("pid"): p.get("pts_att") for p in g["plays"]}
    if not any(v == 3 for v in att.values()):
        return {}          # the feed doesn't fill it in this game (2002-03: 2 on every shot; 2021-22: 0)
    return att


def is_three(p, pa=None):
    """A field-goal attempt from three. Text first (ESPN writes 'three point' on every three it
    labels), then a make's value, then ESPN's pointsAttempted where the feed fills it (not
    2002-03, not 2021-22), then where the shot was taken."""
    text = (p.get("text") or "").lower()
    if "three point" in text or "3-pt" in text or "3pt" in text:
        return True
    if p.get("scoring") and (p.get("value") or 0) in (2, 3):
        return p["value"] == 3          # a make's points say what it was
    att = (pa or {}).get(p.get("pid")) or 0
    if att == 3:
        return True
    if att == 2 or "two point" in text:
        return False
    # Where it was taken. ESPN's coordinates and its written distance are both whole feet, and the
    # distance alone can't tell a 23-foot long two from a 23-foot corner three (2021-22: 5.5% of
    # threes, all misses, went missing that way), so the coordinates go first.
    xy = T.shot_xy(p)
    if xy is not None:
        x, y = xy[0] / 10.0, xy[1] / 10.0
        if y <= 14.0 - 5.25:           # corner: the straight part of the line, 14 ft from the baseline
            return abs(x) >= CORNER - 0.5
        return math.hypot(x, y) >= ARC - 0.5
    d = T.shot_distance(p.get("text"))
    return d is not None and d >= 24


def _score(p):
    h, a = p.get("score_home"), p.get("score_away")
    if h is None or a is None:
        return None
    try:
        return int(h), int(a)
    except (TypeError, ValueError):
        return None


def rows(g, parsed, pa=None):
    home, away = g["home"], g["away"]
    out, last = [], (0, 0)
    neg = 0
    pbp = {home: 0, away: 0}
    sec = 0.0
    not5 = 0
    for s in parsed["stints"]:
        h5, a5 = sorted(s.on.get(home, ())), sorted(s.on.get(away, ()))
        th, ta = s.t.get(home), s.t.get(away)
        if th is None or ta is None:
            continue
        start_score = last
        shots = {home: {}, away: {}}
        for p in s.plays:
            sc = _score(p)
            if sc is not None:
                last = sc
            team = p.get("team")
            if team not in shots or not p.get("ath"):
                continue
            if T.is_ft(p):
                r = shots[team].setdefault(p["ath"][0], [0, 0, 0, 0])
                r[2] += 1
                r[3] += int(bool(p.get("scoring")))
            elif T.is_fg(p) and is_three(p, pa):
                r = shots[team].setdefault(p["ath"][0], [0, 0, 0, 0])
                r[0] += 1
                r[1] += int(bool(p.get("scoring")))
            if p.get("scoring"):
                pbp[team] += int(p.get("value") or 0)
        dh, da = last[0] - start_score[0], last[1] - start_score[1]
        neg += (dh < 0) + (da < 0)
        sec += s.seconds
        not5 += not (len(h5) == 5 and len(a5) == 5)
        out.append([s.period, round(s.start, 1), round(s.end, 1), h5, a5, int(th["poss"]), int(ta["poss"]), dh, da,
                    start_score[0] - start_score[1],
                    [[e] + v for e, v in sorted(shots[home].items())], [[e] + v for e, v in sorted(shots[away].items())]])
    periods = max((s.period for s in parsed["stints"]), default=4)
    # the box score's own points, and the longest stretch of game clock with no play logged at
    # all: in 2002-03 ESPN has games whose first nine minutes are simply absent, running score
    # included, so a clock that "covers" the period proves nothing on its own
    box = [sum(int(p.get("pts") or 0) for p in g["players"] if p.get("team") == t) for t in (home, away)]
    # possessions the box score implies (FGA - OREB + TOV + 0.44 FTA, players only), to find games
    # whose play-by-play lost possessions the running score kept the points of
    box_poss = [round(sum(float(p.get(k) or 0) * w for p in g["players"] if p.get("team") == t
                          for k, w in (("fga", 1), ("oreb", -1), ("tov", 1), ("fta", 0.44))), 1) for t in (home, away)]
    ts = sorted(_abs(p) for s in parsed["stints"] for p in s.plays)
    gaps = [b - a for a, b in zip([0.0] + ts, ts + [float(2880 + 300 * max(0, periods - 4))])]
    return {"rows": out, "check": {"sec": round(sec, 1), "sec_expected": 2880 + 300 * max(0, periods - 4),
                                   "final": list(last), "box": box, "box_poss": box_poss, "poss": [sum(r[5] for r in out), sum(r[6] for r in out)], "pbp_pts": [pbp[home], pbp[away]], "neg": neg, "not5": not5,
                                   "gap_max": round(max(gaps), 1) if gaps else None}}


def _abs(p):
    """Seconds since tip-off."""
    per, clock = int(p["period"]), float(p["clock"])
    if per <= 4:
        return (per - 1) * 720.0 + 720.0 - clock
    return 2880.0 + (per - 5) * 300.0 + 300.0 - clock
