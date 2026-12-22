"""deals.py: four small rules the Contract tab reads, kept apart from build_tab.py so they run without its data
(B376 to B378 and B380, Dec 22 2026).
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
