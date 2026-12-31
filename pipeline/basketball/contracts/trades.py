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


def released_unmarked(contracts, season, last_trade):
    """B661: a team can go on listing a man it released with no word that it waived him, while his new team lists the deal he
    signed there. Both rows then read as live and their pay was added together on the old team (Gary Trent Jr., Dec 30 2026:
    Milwaukee $15,200,000 and Portland $1,520,330 shown as $16,720,330 from Milwaukee). Nobody signs with a second team while
    the first still has him, so the old row is what a released player is still paid.
    Only when all of it holds: two live rows this season, two teams, two figures; the new team's row has a signing of its own
    and ESPN's roster has him there; ESPN does not have him on the old one; and no trade of his joins the two teams.
    Corrects the rows in place. -> a line for each."""
    def now(c):
        return next((s for s in c['seasons'] if s['season'] == season and not s['dead_money'] and not s['two_way'] and (s['cap_hit'] or 0) > 0), None)
    done, by = [], {}
    for c in contracts:
        if c.get('br_id') and now(c) and c.get('type') != '10-day':
            by.setdefault(c['br_id'], []).append(c)
    for br_id, his in by.items():
        if len(his) != 2:
            continue                                      # three live rows is nothing this rule knows
        new = [c for c in his if c.get('espn_id') and any(e['kind'] in ('minimum', 'contract', 'rest_of_season') for e in c.get('events') or [])
               and not any(e['kind'] == 'traded' for e in c.get('events') or [])]
        old = [c for c in his if not c.get('espn_id')]
        if len(new) != 1 or len(old) != 1 or old[0]['team'] == new[0]['team'] or now(old[0])['cap_hit'] == now(new[0])['cap_hit']:
            continue
        old, new = old[0], new[0]
        tr = (last_trade or {}).get(br_id)
        if tr and {tr['from'], tr['to']} == {old['team'], new['team']}:
            continue
        old.update(type='dead money', type_basis=f"released: {new['team']} has signed him since, and ESPN's roster has him there")
        old['events'] = (old.get('events') or []) + [{'kind': 'waived', 'date': None}]
        for s in old['seasons']:
            if s['season'] >= season:
                s['dead_money'] = True
        done.append(f"{old['player']}: {old['team']} let him go ({now(new)['cap_hit']:,} from {new['team']} now); its list does not say so yet")
    return done


def undated(contracts, since):
    """B661: a one-year deal on this season's lists cannot have been signed before last season ended (Basketball-Reference has
    Trent's with Portland as Dec 25, 2025, a year early). The date is left blank, never corrected by guess. -> the names."""
    out = []
    for c in contracts:
        if c.get('years') == 1 and c.get('date_signed') and c['date_signed'] < since:
            out.append(f"{c['player']} ({c['team']}): {c['date_signed']}")
            for e in c.get('events') or []:
                if e.get('date') == c['date_signed']:
                    e['date'] = None
            c['date_signed'] = None
    return out


def _norm(name):
    import re
    import unicodedata
    s = unicodedata.normalize('NFKD', name or '').encode('ascii', 'ignore').decode().lower()
    return ' '.join(re.sub(r'[^a-z ]', '', re.sub(r'\b(jr|sr|ii|iii|iv)\b', '', s)).split())
