"""
ownpicks.py — each team's own draft picks, from the day they come onto its books until they are traded or used.

The ledger (ledger.py) first sees a pick when it moves: when a trade names it, or on draft day. Until then nothing said
who held it, so a team's own future picks counted for nothing in what a GM inherited and left, and in the picks his
team owns, and trading them away cost nothing there. This lists them.

  which     rounds 1 and 2: the seven drafts ahead (the furthest ahead the league lets a team trade a pick)
  whose     a past draft: the slot's original team (wiki_drafts.json, as the lottery model reads it); where no source
            says, the first team the ledger has giving it up. A draft to come: every team's own.
  until     the pick's first move in the ledger (its trade, a swap, or the draft); from then on the ledger has it. A pick
            that reached another team by a move no source records counts for its original team until the ledger's first
            move of it.
  worth     what the slots that team's pick could land in were expected to bring, as of the day, at the time and as it
            turned out alike (gm5.realized_seasons).
  one each  a trade of a pick that never conveyed is a claim on a pick the team kept and used: the pick used is the
            team's own, once. A pick the league took away before its draft has no slot, and is never listed; one from a
            draft to come is the team's until the ruling (forfeits.json).
"""
import collections

YEARS = 7            # drafts ahead
OPENING = '1979-06-30'      # the day before the books open, so a GM in charge on July 1, 1979 inherits them


def first_moves(events):
    """{pick: its first event} (events in the ledger's order)."""
    out = {}
    for e in events:
        if e['asset'].startswith('pick:'):
            out.setdefault(e['asset'], e)
    return out


def build(assets, events, wiki, draft_dates, teams, next_year):
    """(rows, new): rows = [{'asset', 'team', 'year', 'round', 'from', 'to'}], held on every day after 'from' and up to
    'to' (the start of the day of its first move; None: still held); new = the assets no trade has named, to add.
    draft_dates: {year: day} of every draft held; teams: today's; next_year: the next draft."""
    first = first_moves(events)
    opens = lambda y: draft_dates.get(y - YEARS) or OPENING
    rows, new = [], {}
    used = {}
    for aid in first:
        a = assets.get(aid, {})
        if a.get('overall') and a.get('year') and a.get('round') in (1, 2):
            used.setdefault((a['year'], a['overall']), aid)
    for (y, ov), aid in sorted(used.items()):
        if y not in draft_dates or y < 1980:
            continue
        s = (wiki.get(str(y)) or {}).get('picks', {}).get(str(ov)) or {}
        team = s.get('from') or s.get('team') or first[aid]['from']
        rows.append({'asset': aid, 'team': team, 'year': y, 'round': assets[aid]['round'], 'from': opens(y), 'to': first[aid]['date']})
    ahead = collections.defaultdict(list)
    for aid, a in assets.items():
        if a.get('kind') == 'pick' and (a.get('year') or 0) >= next_year and aid in first:
            ahead[(a['year'], a.get('round') or 1, aid.split(':')[3])].append(aid)
    for y in range(next_year, next_year + YEARS):
        for r in (1, 2):
            for t in sorted(teams):
                named = ahead.get((y, r, t))
                aid = named[0] if named else f'pick:{y}:{r}:{t}'
                if not named:
                    new[aid] = {'id': aid, 'kind': 'pick', 'year': y, 'round': r, 'original_owner': t, 'owner_known': OPENING, 'notes': [], 'own': True}
                rows.append({'asset': aid, 'team': t, 'year': y, 'round': r, 'from': opens(y), 'to': first[aid]['date'] if named else None})
    return rows, new


def off_books(assets, held, teams, next_year):
    """The gate: every first- and second-round pick of the seven drafts ahead is held by exactly one team, or by none if
    the league took it away. held: {team: [assets]} today. -> [(year, round, original team, [holders])] for each that is not. A draft whose picks the source
    has begun to name by player (draft night, before the draft page is read) is not checked."""
    who = collections.defaultdict(list)
    named = {a['year'] for aid, a in assets.items() if aid.startswith('pick:') and ':p=' in aid and (a.get('year') or 0) >= next_year}
    for t, hs in held.items():
        for aid in hs:
            a = assets.get(aid, {})
            if a.get('kind') == 'pick' and a.get('year') and a.get('round') in (1, 2):
                who[(a['year'], a['round'], aid.split(':')[3])].append(t)
    lost = {(a['year'], a['round'], aid.split(':')[3]) for aid, a in assets.items() if a.get('resolved') == 'forfeited'}
    want = {(y, r, t) for y in range(next_year, next_year + YEARS) for r in (1, 2) for t in teams}
    return sorted((*k, who.get(k, [])) for k in want | {k for k in who if k[0] < next_year + YEARS}
                  if k[0] not in named and (k not in want or len(who.get(k, [])) != (0 if k in lost else 1)))


def held_on(rows, day, team):
    """The own picks a team held at the start of a day (rows already limited to the team, or not)."""
    return [r['asset'] for r in rows if r['team'] == team and r['from'] < day and (r['to'] is None or day <= r['to'])]
