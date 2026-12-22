"""
playtype_shares.py: the share of possessions behind a Synergy play type, when the NBA's own column can't be used.

The NBA's Synergy tables give a row per player (or team) per play type: POSS, and POSS_PCT, that row's share of ALL
his possessions with that team. Two faults came from reading POSS_PCT alone (Dec 2026):

B214  In 2026-27 the NBA sent POSS_PCT 0 beside a real POSS for Golden State and Milwaukee (ten offensive and ten
      defensive team rows, 29 player rows), so the site read pick-and-roll handler 0.0% on 495 possessions. A zero
      beside real possessions is a missing share, not a zero one.
      Team: POSS over the team's own possessions, all eleven types (equal to the NBA's POSS_PCT within its rounding,
      0.0005, on every row that has one). Player: POSS over his total, read from his rows that do have a share.
B217  A traded player has rows for each team, and each POSS_PCT is a share of that team's possessions alone. The
      offense panel added the second team's share to the first's (Doncic 2024-25: 129.5% in all, pick-and-roll 48.8%
      where his teams' own shares are 37.2% and 30.7%); the defense panel averaged them by the play type's own
      possessions. Right: his possessions of the type over all his possessions, each team's total being
      POSS / POSS_PCT.

What can't be known stays None ("not available"), never 0: no row of his with a share, or a team whose table left
out a type he must have run. The NBA lists a player's type from FLOOR possessions, so a type with no row should be
under it; when a team's rows leave more possessions unaccounted for than its unlisted types could hold (the Lakers'
2024-25 rows for Doncic: 268 of 768, no transition or spot-up row at all), the types missing there have no known
combined share.
"""
FLOOR = 10          # the NBA lists a player's play type from this many possessions (extras_engine.PT_NBA_MIN_POSS)
EXPECT = 25         # defense, where only seven of the types are pulled: a type he would be expected to have this many
                    # possessions of (his rate on the other team) and has no row for was left out, not under the floor
TOL = 1.5           # points: a team's eleven shares, each rounded, add to 100 within this
PLAYER_TOL = 5      # a player's: the NBA's own rows can overlap (Precious Achiuwa 2020-21, one team, 103.1%)


def _n(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return 0.0
    return v if v == v else 0.0


def total_poss(rows):
    """All the possessions behind one team's rows [(poss, share 0-1), ...]: POSS / POSS_PCT, pooled over the rows that
    have a share so its rounding evens out. None when none has."""
    have = [(p, s) for p, s in rows if p > 0 and s > 0]
    return sum(p for p, _ in have) / sum(s for _, s in have) if have else None


def _gap(types, total, n_types):
    """Does this team's table leave out more possessions than types under the floor could hold?"""
    left = total - sum(v[0] for v in types.values())
    return left > (FLOOR - 1) * (n_types - len(types)) + 0.01 * total + 3


def player_shares(rows, n_types=None):
    """rows: [(team, play type, POSS, POSS_PCT 0-1, PPP, PERCENTILE 0-1 or None), ...], one player, one side of the
    ball. n_types: how many play types there are when all were asked for (eleven on offense), else None.
    -> {play type: [share % or None, points per possession, percentile 0-100 or None, possessions]}.
    A type run for two teams has no percentile: the NBA ranks each team's row, not the two together."""
    teams = {}
    for team, t, poss, pct, ppp, pc in rows:
        poss = _n(poss)
        if poss > 0:
            teams.setdefault(team, {})[t] = (poss, _n(pct), _n(ppp), None if pc is None or pc != pc else float(pc))
    totals = {k: total_poss([(v[0], v[1]) for v in ts.values()]) for k, ts in teams.items()}
    out = {}
    for t in dict.fromkeys(r[1] for r in rows):
        mine = {k: ts[t] for k, ts in teams.items() if t in ts}
        if not mine:
            continue
        poss = sum(v[0] for v in mine.values())
        one = next(iter(mine.values())) if len(mine) == 1 else None
        if len(teams) == 1 and one[1] > 0:
            share = round(100 * one[1], 1)                      # the NBA's own
        elif any(x is None for x in totals.values()):
            share = None
        else:
            share = round(100 * poss / sum(totals.values()), 1)
            rate = poss / sum(totals[k] for k in mine)
            for k, ts in teams.items():
                if t in ts:
                    continue
                if _gap(ts, totals[k], n_types) if n_types else rate * totals[k] >= EXPECT:
                    share = None
        out[t] = [share, round(one[2] if one else sum(v[0] * v[2] for v in mine.values()) / poss, 3),
                  round(100 * one[3]) if one and one[3] is not None else None, round(poss)]
    return out


def team_shares(rows, n_types=11):
    """rows: {play type: (POSS, POSS_PCT 0-1)}, one team, one side. -> {play type: share % or None}. The total is the
    sum of all eleven types; when a table is missing it is read from the rows that have a share."""
    total = sum(_n(p) for p, _ in rows.values()) if len(rows) >= n_types else total_poss([(_n(p), _n(s)) for p, s in rows.values()])
    return {t: round(100 * _n(s), 1) if _n(s) > 0 else round(100 * _n(p) / total, 1) if total else None
            for t, (p, s) in rows.items()}


# ------------------------------------------------------------------ the refresh gate (cloud_refresh.shares_gate)
def check_teams(teams, n_types=11):
    """The published team blocks (t["pt"][side][type] = [share, ppp, percentile, poss]): a side's shares add to 100, and
    no share is 0 beside real possessions."""
    out = []
    for t in teams:
        for side, name in (("o", "offense"), ("d", "defense")):
            b = (t.get("pt") or {}).get(side) or {}
            if not b:
                continue
            tot = sum(v[0] or 0 for v in b.values())
            if len(b) == n_types and abs(tot - 100) > TOL:
                out.append(f"{t.get('abbr')} {name}: play-type shares add to {tot:.1f}%")
            zero = [k for k, v in b.items() if not v[0] and (v[3] or 0) >= FLOOR]
            if zero:
                out.append(f"{t.get('abbr')} {name}: no share for {', '.join(zero)} despite {FLOOR}+ possessions")
    return out


def check_players(blocks, what):
    """blocks: [(name, {type: [share, ppp, percentile, poss]})]. Nobody's shares add to more than 100, and none is 0
    beside FLOOR possessions unless his total is that large."""
    out = []
    for name, b in blocks:
        b = {k: v for k, v in (b or {}).items() if isinstance(v, list)}
        tot = sum(v[0] or 0 for v in b.values())
        if tot > 100 + PLAYER_TOL:
            out.append(f"{name} {what}: play-type shares add to {tot:.1f}%")
        zero = [k for k, v in b.items() if v[0] == 0 and v[3] >= FLOOR]
        if zero:
            out.append(f"{name} {what}: 0% for {', '.join(zero)} despite {FLOOR}+ possessions")
    return out
