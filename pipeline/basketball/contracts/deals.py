"""deals.py: small rules the Contract tab reads, kept apart from build_tab.py so they run without its data
(B376 to B378 and B380, Dec 22 2026; B502 and B506, Dec 24 2026).
"""
import datetime as dt

CODES = {'BRK': 'BKN', 'CHO': 'CHA', 'PHO': 'PHX'}


def later(season, k=1):
    y = int(season[:4]) + k
    return f'{y}-{str(y + 1)[2:]}'


def season_of(date):
    """The season a signing date belongs to (July 1 on: the season about to start)."""
    y = int(date[:4]) if date[5:7] >= '07' else int(date[:4]) - 1
    return f'{y}-{str(y + 1)[2:]}'


def ranks(order):
    """[(key, salary)] from the highest down -> {key: rank}. Equal salaries share the best rank and the next one
    counts everybody ahead of it: 1, 2, 2, 4 (B378)."""
    out, best, last = {}, 0, None
    for k, (i, v) in enumerate(order, 1):
        if v != last:
            best, last = k, v
        out[i] = best
    return out


def rookie_end(contract, today):
    """Where a rookie-scale deal ends against its fourth season, the one its second team option covers (Art. VIII s.1(a)):
    'fourth', 'declined' (it stops sooner and the deadline for the option on the next season, October 31 before the season
    it would follow, has passed), 'open' (it stops sooner, deadline still ahead) or None: not a rookie-scale deal, its
    signing date is not on file, or it runs on past the fourth season, so another deal is on the record."""
    if contract['type'] != 'rookie_scale' or not contract.get('date_signed'):
        return None
    fourth, last = later(season_of(contract['date_signed']), 3), contract['seasons'][-1]['season']
    if last >= fourth:
        return 'fourth' if last == fourth else None
    # October 31, 2026 was a Saturday, so the deadline was Monday, November 2: three days cover any weekend
    return 'declined' if today > f'{int(last[:4])}-11-03' else 'open'


def extension_starts(contract):
    """The first season an extension covers, from its length and the last season on it; None for any other contract."""
    if contract['type'] != 'extension' or not contract.get('years') or not contract['seasons']:
        return None
    return later(contract['seasons'][-1]['season'], 1 - contract['years'])


def extension_said(contract, reported):
    """(season signed in, first season, years, team) of the tracked extension a current record is, or None. By the season its
    date falls in; a record with no date (Andrew Nembhard's), by its last season."""
    if contract.get('date_signed'):
        s = season_of(contract['date_signed'])
        return (s, *reported[s]) if s in reported else None
    ends = contract['seasons'][-1]['season'] if contract['seasons'] else None
    return next(((s, *v) for s, v in sorted(reported.items()) if later(v[0], v[1] - 1) == ends), None)


def is_extension(contract, reported):
    """Basketball-Reference's note leaves the word out for some (Derrick White, Franz Wagner, Jalen Brunson) or has no note:
    the tracker has an extension of the same length signed in the season its date falls in (B502)."""
    if contract['type'] == 'extension':
        return True
    said = extension_said(contract, reported) if contract['type'] in ('veteran', 'not stated') else None
    return bool(said) and contract.get('years') in (said[2], None)


def extensions_of(contract, reported, before=()):
    """The extensions on a current contract's record, first to last: [{'start', 'years', 'signed', 'signed_in', 'total'}] (B502).
    The date Basketball-Reference gives is the day he signed, not when the deal starts: Brandin Podziemski's of October 10, 2026
    starts in 2027-28, Jaden McDaniels's in 2029-30. Where it starts and how long it runs is Hoops Rumors' tracker's
    (reported: {season signed in: (first season, years, team)}); a record can hold a second, newer one (contract_check: Donovan
    Mitchell's of 2024 and of 2026; Jakob Poeltl's, on the deal of 2023). Without either: its length and the last season on it.
    total: the reported one, else its seasons added up when every one is on file (before: his earlier [(season, salary)])."""
    paid = {**dict(before), **{x['season']: x.get('cap_hit') for x in contract['seasons'] if not x.get('dead_money')}}

    def row(start, years, signed, signed_in, total=None):
        due = [paid.get(later(start, k)) for k in range(years or 0)]
        return {'start': start, 'years': years, 'signed': signed, 'signed_in': signed_in,
                'total': total or (sum(due) if due and all(due) else None), 'reported': bool(total)}
    out, signed, newest = [], contract.get('date_signed'), contract.get('contract_check') or {}
    its = is_extension(contract, reported)
    if its:
        when, first, years, _ = extension_said(contract, reported) or (signed and season_of(signed), None, contract.get('years'), None)
        start = first or (None if newest.get('starts') else extension_starts(contract))
        if start or signed and not newest.get('starts'):
            out.append(row(start or season_of(signed), years, signed, when,
                           (newest.get('reported_total') if start == newest.get('starts') else None) or contract.get('total_value_reported')))
    if newest.get('starts') and newest['starts'] not in [x['start'] for x in out]:
        when = next((k for k, v in reported.items() if v[0] == newest['starts']), None)
        if its or when:
            mine = its and not out and signed                   # the tracker's start for the one deal on the record
            out.append(row(newest['starts'], newest.get('years'), signed if mine else None, season_of(signed) if mine else when, newest.get('reported_total')))
    return out


def follow(rows, events, team, start, until, code=lambda t: t):
    """The seasons ([(season, salary)]) of the deal a team gave him from start on, on to every team it was traded to (B506:
    Donovan Mitchell's Utah extension ran four seasons, three of them paid by Cleveland, and showed as one). rows: his
    salaries ({'season', 'team', 'cap_hit'}); events: the ledger's; until: the day he signed his next deal. A team lists one
    salary a season: in the season he signs again it is the new deal's (Mo Bamba, Utah 2025-26: a camp deal, then two
    10-days), and the old one's only from a team that does not have him on the new one."""
    out, held, s, last = [], {team}, start, max((r['season'] for r in rows), default='')
    while season_starts(s) < until and s <= last:
        ends = season_starts(later(s, 1))
        held |= {code(e['to']) for e in events if e['kind'] in ('trade', 'expansion', 'claim') and season_starts(start) <= e['date'] < min(ends, until)}
        new = {code(e['to']) for e in events if e['kind'] in ('trade', 'expansion', 'claim', 'sign', 're-sign') and until <= e['date'] < ends}
        mine = [r['cap_hit'] for r in rows if r['season'] == s and r['team'] in held - new]
        if mine:                                               # a season missing on file is passed over
            out.append((s, max(mine)))
        s = later(s, 1)
    return out


def season_starts(season):
    return f'{season[:4]}-07-01'


def cut_at_extensions(row, seasons, reported):
    """An earlier deal and the extensions that followed it on the same record, apart (B502): row ({'start', ...}) with its
    seasons ([(season, salary)]) is cut where Hoops Rumors' trackers start an extension. The ledger holds no extensions, so
    without this a deal and the extensions after it show as one long contract. Seasons and total stay what ran and is on file."""
    starts = {v[0]: (k, *v[1:]) for k, v in reported.items()}
    cuts = [s for s, _ in seasons if s in starts and s > row['start']]
    out = []
    for k, s0 in enumerate([row['start'], *cuts]):
        r, end = dict(row), cuts[k] if k < len(cuts) else '9999'
        if k or cuts:
            mine = [v for s, v in seasons if (s0 <= s or not k) and s < end]
            r.update(years=len(mine) or None, total=sum(mine) or None)
        if k:
            r.update(start=s0, signed=None, type='extension')
        if s0 in starts and r['type'] == 'extension':
            when, n, team = starts[s0]
            r.update(signed_in=when, team=team or r['team'], total_basis='its seasons on file, added up'
                     + (f": {r['years']} of the {n} he signed for" if r['years'] and r['years'] < n else ''))
        out.append(r)
    return out


def signing(contract, events):
    """The ledger's record of this contract's signing: the sign or re-sign within 30 days of its date, his present team's
    first, then the nearest. The ledger holds no extensions, so an extension has none."""
    if not contract.get('date_signed') or contract['type'] == 'extension':
        return None
    d = dt.date.fromisoformat(contract['date_signed'])
    near = [(CODES.get(e['to'], e['to']) != contract['team'], abs((dt.date.fromisoformat(e['date']) - d).days), k)
            for k, e in enumerate(events) if e['kind'] in ('sign', 're-sign')]
    near = [x for x in near if x[1] <= 30]
    return events[min(near)[2]] if near else None


def signing_team(contract, events, stints, played):
    """The team he signed the contract with (B377: a trade moves the contract, not the signing). The ledger's signing;
    else the team that held his contract that day (stints: [(team, from, to, ...)]); else the one team he played for
    that season (played: [(season, team)]), or the season before for an extension signed ahead of the first game. None
    when none of them says."""
    if not contract.get('date_signed'):
        if contract.get('signed_on'):                          # a signing reported by this team, days old
            return contract['team']
        # no date on file: the last signing on the ledger, when he has been under contract ever since
        last = next((e for e in reversed(events) if e['kind'] in ('sign', 're-sign')), None)
        if not last or not stints or stints[-1][2] < '9999':
            return None
        t = CODES.get(last['to'], last['to'])
        return None if contract['type'] == 'extension' and t != contract['team'] else t
    e = signing(contract, events)
    if e:
        return CODES.get(e['to'], e['to'])
    d = contract['date_signed']
    held = {x[0] for x in stints if x[1] <= d < x[2]}
    if not held:
        s0 = season_of(d)
        held = {CODES.get(t, t) for s, t in played if s == s0}
        if not held and contract['type'] == 'extension':      # signed before the season began, by the team he was on
            held = {CODES.get(t, t) for s, t in played if s == later(s0, -1)}
    return held.pop() if len(held) == 1 else None
