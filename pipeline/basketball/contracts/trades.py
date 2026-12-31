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


def same_contract(name, team, salary, waiting, let_go=lambda br_id: False):
    """B624: ESPN lists him on a new team, Basketball-Reference still on the old one, and no trade is confirmed yet. When the two
    salaries are the same money it is one contract, so ESPN's row is left out and he counts once, where he was. A different
    salary can be a new deal after a waiver, so that row stays. ESPN with no salary at all (B660: Kristaps Porzingis, Dec 30 2026)
    says nothing against the contract already on the old team's list, so he is held there too, unless a waiver is on record.
    waiting: [(br_id, name, team, amount)]; let_go: br_id -> his latest move on record is a waiver. -> a line, or None."""
    for br_id, n, old, amount in waiting:
        if _norm(n) == _norm(name) and old != team and amount and not salary and not let_go(br_id):
            return f'{name}: held on {old}: ESPN lists him on {team} without a salary, but no trade is confirmed yet'
        if _norm(n) == _norm(name) and old != team and salary and amount and abs(salary - amount) <= 1000:
            return f'{name}: held on {old}: ESPN lists him on {team} at the same salary, but no trade is confirmed yet'
    return None


def keep_espn_id(contracts, name, team, espn_id):
    """A held player's row stays on his old team, and ESPN's roster for that team no longer names him: it keeps ESPN's id for him,
    which follow_trades.py looks him up by when the trade is confirmed (B660)."""
    for c in contracts:
        if c.get('br_id') and not c.get('espn_id') and c['team'] != team and _norm(c['player']) == _norm(name):
            c['espn_id'] = espn_id


def counted_twice(contracts, season, last_trade):
    """The refresh gate (B104): players whose one contract is counted twice this season. A player can be paid by
    two teams in a season (a ten-day, then a deal elsewhere; a waived contract is dead money), so this flags only
    the duplicate's shapes: the same cap hit twice (on two teams, or twice on one), two rows on one team, or two
    teams his latest trade joins. Rows are matched by NBA id, Basketball-Reference id and name alike, so a twin
    without an id is still found (the reviewer's plants d1 and d2, Dec 18 2026).
    contracts: the build's rows; last_trade: br_id -> {'from', 'to', 'date'}. Returns lines, empty when clean."""
    if last_trade is None:
        return ['no record of this season\'s trades reached the gate, so a traded player counted twice cannot be ruled out']
    rows = []
    for c in contracts:
        for s in c['seasons']:
            if s['season'] == season and not s['dead_money'] and not s['two_way'] and (s['cap_hit'] or 0) > 0:
                rows.append((c['player'], s['team'], s['cap_hit'], c.get('br_id'), c.get('nba_id')))
    groups = {}
    for n, r in enumerate(rows):
        for key in (('nba', r[4]), ('br', r[3]), ('name', _norm(r[0]))):
            if key[1]:
                groups.setdefault(key, set()).add(n)
    out = set()
    for members in groups.values():
        if len(members) < 2:
            continue
        rs = [rows[n] for n in sorted(members)]
        teams = {r[1] for r in rs}
        figs = [r[2] for r in rs]
        tr = next((last_trade.get(r[3]) for r in rs if r[3] and last_trade.get(r[3])), None)
        same = len(set(figs)) < len(figs)
        one_team = len(teams) < len(rs)
        joined = bool(tr and {tr['from'], tr['to']} <= teams)
        if same or one_team or joined:
            out.add(f"{rs[0][0]}: counted {len(rs)} times ({', '.join(f'{r[1]} {r[2]:,}' for r in rs)})"
                    + (f"; traded {tr['from']} to {tr['to']} {tr['date']}" if joined else ''))
    return sorted(out)


def _norm(name):
    import re
    import unicodedata
    s = unicodedata.normalize('NFKD', name or '').encode('ascii', 'ignore').decode().lower()
    return ' '.join(re.sub(r'[^a-z ]', '', re.sub(r'\b(jr|sr|ii|iii|iv)\b', '', s)).split())
