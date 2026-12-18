"""trades.py — where a traded player's contract belongs while Basketball-Reference's team list lags (B104, B103).

Basketball-Reference's team contract pages can keep a traded player on the team that traded him for days. ESPN's
rosters move him at once. The build used to key each contract by (player, team), so for those days he was on both
teams: Michael Porter Jr. at $81,712,300 (BKN's row plus NOP's), Terance Mann at $31.0M on Brooklyn, and New Orleans'
payroll $256.4M with Trey Murphy III and Jordan Poole never taken off (Dec 11 2026 trade, seen Dec 15).

A row moves only when two independent facts agree: GM Savant's ledger records the trade (from the NBA's player
movement feed) and ESPN's roster lists him on the new team and not the old one. One fact alone holds the row where it
is and says so. No figure is changed: only the team the contract is counted on.
"""


def placed(team, trade, espn_teams, br_teams):
    """The team this Basketball-Reference row's contract belongs to now.

    team        the team whose Basketball-Reference list carries the row
    trade       his latest trade this season in GM Savant's ledger, {'from', 'to', 'date'} in NBA codes, or None
    espn_teams  the teams ESPN's rosters list him on
    br_teams    the teams whose Basketball-Reference lists carry him, not as dead money

    Returns (team, note): team None means drop the row (the new team's list already carries the contract);
    note is None when nothing changed."""
    if not trade or trade['from'] != team or trade['to'] == team:
        return team, None
    to, when = trade['to'], trade['date']
    if to not in espn_teams or team in espn_teams:
        return team, (f"held on {team}: the ledger has him traded to {to} {when}, but ESPN's roster "
                      f"{'still lists him on ' + team if team in espn_teams else 'does not list him on ' + to}")
    if to in br_teams:
        return None, f"left out on {team}: traded to {to} {when}, and {to}'s Basketball-Reference list already carries him"
    return to, f"counted on {to}: traded from {team} {when} (ledger and ESPN roster agree); Basketball-Reference's {team} list not yet updated"


def counted_twice(contracts, season, last_trade):
    """The refresh gate (B104): players whose one contract is counted on two teams this season. A player can be
    paid by two teams in a season (a ten-day, then a deal elsewhere; a waived contract is dead money), so this
    flags only the duplicate's two shapes: the same cap hit on both teams, or two teams his latest trade joins.
    contracts: the build's rows; last_trade: br_id -> {'from', 'to', 'date'}. Returns lines, empty when clean."""
    by = {}
    for c in contracts:
        for s in c['seasons']:
            if s['season'] == season and not s['dead_money'] and not s['two_way'] and (s['cap_hit'] or 0) > 0:
                by.setdefault(c['nba_id'] or c['player'], []).append((c['player'], s['team'], s['cap_hit'], c.get('br_id')))
    out = []
    for key, rows in by.items():
        teams = {r[1] for r in rows}
        if len(teams) < 2:
            continue
        figs = [r[2] for r in rows]
        tr = next((last_trade.get(r[3]) for r in rows if r[3] and last_trade.get(r[3])), None)
        same = len(set(figs)) < len(figs)
        joined = bool(tr and {tr['from'], tr['to']} <= teams)
        if same or joined:
            out.append(f"{rows[0][0]}: counted on {', '.join(sorted(teams))} ({', '.join(f'{r[1]} {r[2]:,}' for r in rows)})"
                       + (f"; traded {tr['from']} to {tr['to']} {tr['date']}" if joined else ''))
    return sorted(out)
