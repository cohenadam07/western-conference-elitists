"""
pickledger.py — for each team, every first- and second-round pick of the next seven drafts that it holds, has sent away or
has lost to a league ruling, and every right to swap: whose the pick is, what it is projected to bring, its terms, and how it moved.

  who holds it    the ledger's holdings today (gm5.holdings; gm5.picks_gate stops the build unless each of the 420 picks
                  has one holder, or none because the league took it)
  worth           the holder's value today (build_page.value_of): the slots the pick could land in, ten seasons, 5% a year.
                  "The less favorable of" and a condition are not in it: the pick is valued as the named team's own. None where
                  the model gives it no value
  whose           the team the source names; where it names none, the first team to send it, marked not sure
  terms           what Basketball-Reference's trade line says of the pick, in plain words (terms()): a protection, "the less
                  favorable of", a condition. Words about another year's pick, or another team's, are left out. The line itself is
                  kept beside them. No line: nothing said, which is not the same as unprotected
  swaps           listed on both sides: worth to the holder what it takes from the team that owes it (swaps.py); None where no source
                  makes the terms clear. Both count in a team's total
"""
import re

CODE = r'[A-Z]{3}'


def _which(n, word, listed, named):
    """'the least favorable of HOU, IND and MIA'; a group the line names in a way _listed cannot read is left to the line."""
    group = 'two' if word in ('more', 'less') else 'a group'
    return f"the {n or ''}{word} favorable of {listed or (group if named else group + ' the source does not name')}"


def _listed(t):
    """'SAS/HOU/IND' or 'Cavaliers, Jazz, Timberwolves (protected top 5) picks' as a list in words; None if it cannot be read as one."""
    t = re.split(r'\bpicks?\b|[();]', re.sub(r'\(protected top (\d+)\)', r'[top-\1 protected]', t))[0].strip(' ,.')
    names = [x.strip() for x in re.split(r'/|,|\bor\b|\band\b', t) if x.strip()]
    if names:
        names[-1] = re.sub(r'^(' + CODE + r') .*', r'\1', names[-1])          # 'OKC New': the line ran on
    if len(names) < 2 or not all(re.fullmatch(r'(?:' + CODE + r'|[A-Z7][a-z6].*?)(?: \[.*\])?', x) for x in names):
        return None
    names = [re.sub(r'\[(.*)\]', r'(\1)', x) for x in names]
    return f"{', '.join(names[:-1])} and {names[-1]}"


def terms(note, year, team):
    """The terms one trade line puts on a pick, in plain words ([] where it states none)."""
    # what the line says of other picks: a clause that names another year, or another team's pick
    own = re.search(r'^\W*(' + CODE + r') own\b', note)
    if own and own.group(1) != team and re.search(r'^\(' + CODE + r' own\) is', note):
        return []
    n = note
    back = re.search(r'becomes a (20\d\d) (unprotected )?1st-rd pick if it does not convey in (20\d\d)', n)
    for m in re.finditer(r'\b(20\d\d)\b', n):
        if int(m.group(1)) != year:
            n = n[:m.start()]
            break
    out = []
    for m in re.finditer(r'\b(two |second-)?(more|least|most|less) favorable(?: least favorable)?(?: (?:of|from) (.*))?', re.sub(r'\bleast favorable(?= least favorable)', '', n)):
        out.append(_which(m.group(1), m.group(2), _listed(m.group(3)) if m.group(3) else None, bool(m.group(3))))
        break
    n = re.sub(r'\([^()]*\(protected top \d+\)[^()]*\)', '', n)       # a protection inside a list is one of the others'
    p = re.search(r'top[- ]?(\d+)[- ]protected', n)
    if p:
        out.append(f'top-{p.group(1)} protected')
    elif re.search(r'protected (\d+)-(\d+)', n):
        a, b = re.search(r'protected (\d+)-(\d+)', n).groups()
        out.append(f'protected {a} to {b}')
    elif re.search(r'\blottery protected\b', n):
        out.append('lottery protected')
    elif re.search(r'\bunprotected\b', n):
        out.append('unprotected')
    elif re.search(r'\bprotected\b', n):
        out.append('protected, the source does not say how far')
    if back and int(back.group(3)) == year:
        out.append(f"becomes a {back.group(1)} first{' with no protection' if back.group(2) else ''} if it does not go over in {year}")
    if re.search(r'\bconditional\b', n):
        out.append('conditional, the source does not say on what')
    return out


def all_terms(a, team):
    """([terms], [[date, the line]]) over every trade line about a pick. "The more favorable of" is taken from the latest
    line that says it: an earlier trade's choice between picks is settled or replaced by the next."""
    out, lines, fav = [], [], None
    for d, note in a.get('notes_dated') or []:
        t = terms(note, a['year'], team)
        if not t:
            continue
        lines.append([d, note.strip(' ;')])
        for x in t:
            if ' favorable of ' in x:
                fav = x
            elif x not in out:
                if 'protected' in x:
                    out = [o for o in out if 'protected' not in o or 'becomes' in o]
                out.append(x)
    if a.get('terms'):                                 # stated in full by a team or RealGM (facts.PICK_IS): those words stand
        return list(a['terms']), [[d, n.strip(' ;')] for d, n in (a.get('notes_dated') or [])[-1:]]
    return ([fav] if fav else []) + out, lines


def words(x, rnd=1):
    """A swap's pick in words (swaps.json): a team's own, one with a condition, or the best or worst of several. The file counts a
    second's slots from 1 to 30; in words they are 31 to 60, as everyone says them."""
    n = 30 * (rnd == 2)
    if isinstance(x, str):
        return 'nothing' if x == 'none' else x
    if isinstance(x, dict):
        return x['team'] + (f" (top-{x['protected'] + n} protected)" if x.get('protected') else '') + (f" (only if in the top {x['only_top'] + n})" if x.get('only_top') else '')
    L = [words(y, rnd) for y in x[1:]]
    return f"the {x[0]} of {', '.join(L[:-1])} and {L[-1]}"


def swap_terms(a):
    if a.get('unpriced'):
        return ['no source makes the terms clear']
    return [f"takes {words(a.get('take') or a['teams'][0], a.get('round'))}, gives {words(a.get('give') or a['teams'][1], a.get('round'))}"] if a.get('take') or a.get('give') else []


FROZEN_FROM, AHEAD, WATCH = 2025, 7, 4       # the first season the rule held at season's end, the pick it froze, the seasons it is then watched for


def frozen(team, year, over):
    """A team that ends a season over the second apron cannot trade its first-round pick seven drafts ahead (2023 labor deal, from 2024-25). Over it again in two
    of the next four seasons, the pick goes to the end of the round; under it in three of them, it is free again. {season, again, clear} while it
    is frozen, else None (Hoops Rumors, 'Tax Aprons', January 2025; its list of September 8, 2026 names the same four picks as this: Boston, Minnesota
    and Phoenix 2032, Cleveland 2033). over: {(season, team): whether it ended that season over the second apron}, finished seasons only."""
    y = year - AHEAD
    if y < FROZEN_FROM or not over.get((y, team)):
        return None
    since = [over[(k, team)] for k in range(y + 1, y + 1 + WATCH) if (k, team) in over]
    again, clear = sum(since), len(since) - sum(since)
    return None if clear >= WATCH - 1 else {'season': f'{y - 1}-{str(y)[2:]}', 'again': again, 'clear': clear}


def freeze_words(f, value, last):
    """What the freeze means for the pick, in a sentence. last: what the last pick of that round would be worth today."""
    lose = f", which would take about {value - last:.0f} points off it" if value and last and value > last else ''
    if f['again'] >= 2:
        return f"moved to the end of the round: over the second apron in {f['season']} and twice since"
    left = {0: 'two', 1: 'one more'}[f['again']]
    n = f['again'] + f['clear']
    return f"frozen: it cannot be traded, because the team ended {f['season']} over the second apron. It goes to the end of the round if they end {left} of the next {WATCH - n} seasons over it{lose}"


def build(assets, events, bytx, held, values, name, worth, forfeits, teams, next_draft, today, years=7, over=None, last=None):
    """{team: {'rows': [...], 'held': total, 'rank': place among the teams, 'owed': total}}. over, last: see frozen() and freeze_words().
    held {team: [assets]}, values {asset: points}, name(asset) its name in words, worth(asset, day) to put a deal's biggest pieces first."""
    span = range(next_draft, next_draft + years)
    where = {a: t for t in teams for a in held[t] if a.startswith(('pick:', 'swap:'))}
    gone = {(f['year'], f['round'], f['original_owner']): f for f in forfeits if f['date'] <= today}
    out = {t: [] for t in teams}

    def moves(aid):
        return [e for _, _, e in events.get(aid, []) if e['kind'] == 'trade' and e['from'] != e['to']]

    def other_side(e, team, coming):
        """What the team sent for it (coming) or got for it, the biggest first: [names], and how many more."""
        L = [x['asset'] for x in bytx.get(e['tx'], []) if x['kind'] == 'trade' and x['asset'] != e['asset'] and (x['from'] if coming else x['to']) == team and x['from'] != x['to']]
        L = sorted(dict.fromkeys(a for a in L if a.startswith(('player:', 'pick:', 'swap:'))), key=lambda a: (-worth(a, e['date']), a))
        return [name(a) for a in L[:3]], max(0, len(L) - 3)

    def row(aid, by, kind, e=None, **k):
        a = assets[aid]
        r = {'id': aid, 'year': a['year'], 'round': a['round'], 'kind': kind, **k}
        if e:
            r['date'], r['tx'] = e['date'], e['tx']
            r['deal'], r['more'] = other_side(e, by, e['to'] == by)
        return r
    for aid, a in assets.items():
        if a.get('year') not in span or a.get('round') not in (1, 2) or not aid.startswith(('pick:', 'swap:')):
            continue
        mv = moves(aid)
        if aid.startswith('swap:'):
            if aid not in where:
                continue
            h, e = where[aid], mv[-1]
            giver = mv[0]['from']
            if h == giver:
                continue
            v, t = None if a.get('unpriced') else values.get(aid) or 0.0, swap_terms(a)
            out[h].append(row(aid, h, 'swap', e, team=giver, value=v, terms=t))
            out[giver].append(row(aid, giver, 'swap against', mv[0], team=h, value=None if v is None else 0 - v, terms=t))
            continue
        whose = aid.split(':')[3]
        t, lines = all_terms(a, whose)
        k = {'value': values.get(aid), 'terms': t, 'lines': lines, 'sure': bool(a.get('original_owner'))}
        path = [[e['date'], e['from'], e['to']] for e in mv]
        h = where.get(aid)
        f = gone.get((a['year'], a['round'], whose))
        if h is None:
            if not f:
                raise SystemExit(f'pick ledger: {aid} has no holder and no ruling')
            lost = {'date': f['date'], 'why': f['why'], 'source': f['source'], 'team': whose, 'terms': [], 'value': None}
            out[f['holder']].append(row(aid, f['holder'], 'taken', **lost))
            if f['holder'] != whose:                       # sent away first, then taken from the team that held it
                out[whose].append(row(aid, whose, 'taken', **lost | {'holder': f['holder']}))
            continue
        z = frozen(whose, a['year'], over or {}) if h == whose and a['round'] == 1 else None
        if z:
            k = k | {'terms': k['terms'] + [freeze_words(z, k['value'], last and last(a['year'], whose, k['value']))], 'frozen': z}
        if h == whose:
            out[h].append(row(aid, h, 'own', mv[-1] if mv else None, team=h, path=path, **k))
        else:
            out[h].append(row(aid, h, 'from', mv[-1], team=whose, via=mv[-1]['from'], path=path, **k))
            out[whose].append(row(aid, whose, 'owed', next((e for e in reversed(mv) if e['from'] == whose), None), team=h, path=path, **k))
    rank = {'own': 0, 'from': 1, 'swap': 2, 'owed': 3, 'taken': 4, 'swap against': 5}
    res = {}
    for t, L in out.items():
        L.sort(key=lambda r: (r['year'], r['round'], rank[r['kind']], -(r.get('value') or 0), r['id']))
        res[t] = {'rows': L, 'held': round(sum(r['value'] or 0 for r in L if r['kind'] in ('own', 'from', 'swap', 'swap against')), 1), 'owed': round(sum(r['value'] or 0 for r in L if r['kind'] == 'owed'), 1)}
    tot = sorted((v['held'] for v in res.values()), reverse=True)
    for v in res.values():
        v['rank'], v['of'] = tot.index(v['held']) + 1, len(tot)
    return res
