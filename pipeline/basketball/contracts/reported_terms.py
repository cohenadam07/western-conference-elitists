"""reported_terms.py: options and guarantees that Basketball-Reference's notes leave out (B456).

Its notes name most options and few guarantees. On Dec 22, 2026 they missed 35: Kevin Durant's $46.1M player option for
2027-28 read as money owed. Three sources fill them in, every night:

  lists       Hoops Rumors' free-agent lists, one a summer: every player whose next season is a player, team or mutual
              option, by his Basketball-Reference id, with that season's salary
  trackers    Hoops Rumors' two extension trackers: each extension's length, first season, options and guarantees
  the file    data/reported_terms.json: guarantees reported one deal at a time, each with its link

  parse_list() and parse_tracker() read a page and stop at a line they cannot read.
  apply() marks the seasons in place. It never touches dead money, two-way deals or rookie-scale seasons (rookie_options.py
  has those), and never overrules an option Basketball-Reference names: the two are listed under 'held' for a person.
  An option on a season an extension has already settled (it starts that season or later) is over, so the mark comes off:
  Donovan Mitchell's old 2027-28 player option ended when he signed through 2030-31.
  A salary on the lists that is not ours goes under 'salary_differs'; nothing here changes a salary."""
import html
import json
import os
import re
import sys

sys.path.insert(1, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import namematch  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(HERE, 'data', 'reported_terms.json')
# the season the options cover -> that summer's list (Hoops Rumors starts a new one each fall)
LISTS = {'2027-28': 'https://www.hoopsrumors.com/2025/09/2027-nba-free-agents.html',
         '2028-29': 'https://www.hoopsrumors.com/2026/11/2028-nba-free-agents.html'}
SECTIONS = {'Player Options': 'player', 'Team Options': 'team', 'Mutual Options': 'mutual'}
FEWEST = 10                                              # a list with fewer options than this was not read whole
WORDS = {'One': 1, 'Two': 2, 'Three': 3, 'Four': 4, 'Five': 5, 'Six': 6}
NTH = {'first': 1, 'second': 2, 'third': 3, 'fourth': 4, 'fifth': 5, 'sixth': 6}
PARTLY, NOT = 'partially guaranteed', 'not guaranteed'


def _text(x):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', x))).strip()


def _man(li):
    a = re.search(r'<a [^>]*basketball-reference\.com/players/./([a-z]+\d\d)\.html[^>]*>(.*?)</a>', li, re.S)
    return (a.group(1), _text(a.group(2))) if a else None


def plus(season, k):
    y = int(season[:4]) + k
    return f'{y}-{str(y + 1)[2:]}'


def money(x):
    """'5MM', '1.65MM', '908,878' -> dollars."""
    m = re.fullmatch(r'\$?([\d,.]+)\s*(MM|M|K)?', x.strip())
    return round(float(m.group(1).replace(',', '')) * {'MM': 1e6, 'M': 1e6, 'K': 1e3, None: 1}[m.group(2)])


def parse_list(page, season):
    """One summer's list -> [{br_id, player, option, figure, team}], the three option sections only."""
    if f"{int(season[:4]) - 1}/{season[2:4]} season" not in _text(page):
        raise ValueError(f'the page is not the list of the summer before {season}')
    out, seen = [], set()
    for name, body in re.findall(r'<h3[^>]*>(.*?)</h3>(.*?)(?=<h3|$)', page, re.S):
        kind = SECTIONS.get(_text(name))
        if not kind:
            continue
        seen.add(kind)
        for li in re.findall(r'<li\b[^>]*>(.*?)</li>', body.split('<hr')[0], re.S):
            who, said = _man(li), _text(li)
            if said == 'None':
                continue
            m = re.search(r'\((\d\d)\) [—–] \$([\d,]+) \(([^)]+)\)', said)
            if not m:
                raise ValueError(f'a line it cannot read: {said[:120]}')
            who = who or (None, said[:m.start()].strip())            # a name with no link: apply() goes by the name
            out.append({'br_id': who[0], 'player': who[1], 'option': kind, 'figure': int(m.group(2).replace(',', '')), 'team': m.group(3)})
    if seen != set(SECTIONS.values()) or len(out) < FEWEST:
        raise ValueError(f'only {len(out)} options read, in {len(seen)} of 3 sections')
    twice = {r['player'] for r in out if sum(x['player'] == r['player'] for x in out) > 1}
    if twice:
        raise ValueError(f'listed twice: {sorted(twice)}')
    return out


def _terms(said, start, years):
    """({season: option}, {season: guarantee}) from the sentences after an extension's length."""
    options, guarantee = {}, {}
    for s in re.split(r'(?<=[.)])\s+(?=[A-Z])', said):
        if re.search(r'\b(exercised|declined|opted)\b|^Projected value', s, re.I) or not re.search(r'option|guarantee', s, re.I):
            continue
        read = False
        for n, kind in re.findall(r'(\w+)-year (player and team|player|team|mutual) options?', s, re.I):
            options[plus(start, NTH[n.lower()] - 1)] = 'mutual' if kind.lower() == 'player and team' else kind.lower()
            read = True
        for n, amt in re.findall(r'(\w+) year (?:of extension |is )*partially guaranteed (?:for |\()\$([\d.,]+(?:MM|M|K)?)', s, re.I):
            guarantee[plus(start, NTH[n.lower()] - 1)] = (PARTLY, money(amt.rstrip('.,')))
            read = True
        for n in (x for m in re.findall(r'((?:\w+ and )?\w+) years? (?:of extension |is |are )*non-guaranteed', s, re.I) for x in m.split(' and ')):
            guarantee[plus(start, NTH[n.lower()] - 1)] = (NOT, 0)
            read = True
        m = re.search(r'(?:Both|All \w+) seasons partially guaranteed \(\$([\d.,]+(?:MM|M|K)?) apiece\)', s)
        if m:
            guarantee.update({plus(start, k): (PARTLY, money(m.group(1))) for k in range(years)})
            read = True
        if not read:
            raise ValueError(f'a term it cannot read: {s[:160]}')
    late = [k for k in {**options, **guarantee} if k > plus(start, years - 1)]
    if late:
        raise ValueError(f'a term past the last season ({late}): {said[:120]}')
    return options, guarantee


def parse_tracker(page):
    """An extension tracker -> {br_id (the name, when he has no link): {player, start, years, options, guarantee}}."""
    out = {}
    for li in re.findall(r'<li\b[^>]*>(.*?)</li>', page, re.S):
        who, said = _man(li), re.sub(r'\s+([).:,;])', r'\1', re.sub(r'\(\s+', '(', _text(li)))
        m = re.search(r'\): (One|Two|Three|Four|Five|Six) years?, (.*)', said)
        if not m:
            continue
        who = who or (None, re.split(r' \(', said)[0].strip())        # no link: apply() goes by the name
        st = re.search(r'tarts in (\d{4})/(\d{2})', m.group(2))
        if not st:
            raise ValueError(f'an extension with no first season: {said[:120]}')
        start, years = f'{st.group(1)}-{st.group(2)}', WORDS[m.group(1)]
        options, guarantee = _terms(m.group(2), start, years)
        out[who[0] or who[1]] = {'player': who[1], 'start': start, 'years': years, 'options': options, 'guarantee': guarantee}
    if len(out) < FEWEST:
        raise ValueError(f'only {len(out)} extensions read')
    return out


def load(path=FILE):
    return json.load(open(path))['deals']


def said(kind, amount):
    return f'{kind} (${amount:,})' if kind == PARTLY and amount else kind


def apply(contracts, lists, trackers, deals, season):
    """lists: {season: (url, rows)}; trackers: [(url, {br_id: extension})]; deals: load(). season: the one being played.
    Marks the contracts in place. -> {added, guarantees, settled, held, salary_differs, not_ours, extensions, guarantee_gap}."""
    rep = {'added': [], 'guarantees': [], 'settled': [], 'held': [], 'salary_differs': [], 'not_ours': [], 'extensions': []}
    before = {id(c): guaranteed_here(c, season) for c in contracts}
    mine, by_name = {}, {}
    for c in contracts:
        who = c.get('br_id') or namematch.norm(c['player'])
        by_name.setdefault(namematch.norm(c['player']), set()).add(who)
        if c['type'] not in ('rookie_scale', 'two-way'):
            for s in c['seasons']:
                if not s['dead_money'] and not s['two_way'] and s['season'] > season:
                    mine.setdefault(who, {})[s['season']] = (c, s)

    def find(br, name):
        """His key in mine: the id, else the one man on file with the name (some new players have no id here, or no link there)."""
        named = by_name.get(namematch.norm(name), set())
        return br if br in mine else next(iter(named)) if len(named) == 1 else None

    def note(s, url):
        s['detail'] = {**(s['detail'] or {}), 'terms_reported': sorted({*(s['detail'] or {}).get('terms_reported', []), url})}

    def option(br, name, k, kind, url):
        c, s = mine.get(find(br, name), {}).get(k, (None, None))
        if not s:
            return rep['not_ours'].append(f'{name} {k}: a {kind} option, and that season is not on file')
        if s['option'] and s['option'] != kind:
            return rep['held'].append(f"{c['player']} {k}: Basketball-Reference says {s['option']} option, Hoops Rumors {kind}")
        if not s['option']:
            s['option'] = kind
            note(s, url)
            rep['added'].append({'player': c['player'], 'team': c['team'], 'season': k, 'option': kind, 'salary': s['cap_hit']})

    def guarantee(br, name, k, kind, amount, url):
        c, s = mine.get(find(br, name), {}).get(k, (None, None))
        if not s:
            return rep['not_ours'].append(f'{name} {k}: {kind}, and that season is not on file')
        if s['guarantee'] and not s['guarantee'].startswith(kind):
            return rep['held'].append(f"{c['player']} {k}: Basketball-Reference says {s['guarantee']}, the report {kind}")
        s['guarantee'], s['guaranteed'] = said(kind, amount), amount
        note(s, url)
        rep['guarantees'].append({'player': c['player'], 'team': c['team'], 'season': k, 'guarantee': s['guarantee']})

    for url, ext in trackers:
        signed = re.search(r'(\d{4}-\d{2})-nba-contract-extension', url)
        for br, e in ext.items():
            if signed and find(br, e['player']):
                rep['extensions'].append({'br_id': find(br, e['player']), 'player': e['player'], 'signed_in': signed.group(1), 'start': e['start'], 'years': e['years']})
            for k, (c, s) in mine.get(find(br, e['player']), {}).items():
                if k <= e['start'] and s['option'] and k not in e['options']:
                    rep['settled'].append({'player': c['player'], 'team': c['team'], 'season': k, 'option': s['option']})
                    s['option'] = None
                    s['detail'] = {**(s['detail'] or {}), 'option_settled': f"settled when he signed the extension that starts in {e['start']}"}
                    note(s, url)
            for k, kind in e['options'].items():
                if k > season:
                    option(br, e['player'], k, kind, url)
            for k, (kind, amount) in e['guarantee'].items():
                if k > season:
                    guarantee(br, e['player'], k, kind, amount, url)
    for k, (url, rows) in lists.items():
        for r in rows:
            option(r['br_id'], r['player'], k, r['option'], url)
            c, s = mine.get(find(r['br_id'], r['player']), {}).get(k, (None, None))
            # a maximum off the newest cap (splits.py) is ours to price; a round figure on the list is a rounded one
            priced = s and (s['detail'] or {}).get('maximum_priced_on') or (s and s['verification'] == 'cba')
            near = 50_000 if r['figure'] % 100_000 == 0 else 1
            if s and s['cap_hit'] and not priced and abs(s['cap_hit'] - r['figure']) > near:
                rep['salary_differs'].append({'player': c['player'], 'br_id': c.get('br_id'), 'season': k, 'ours': s['cap_hit'], 'listed': r['figure']})
    for d in deals:
        for k, amount in d['guaranteed'].items():
            if k > season:
                guarantee(d['br_id'], d['player'], k, PARTLY if amount else NOT, amount, d['source'])
    rep['guarantee_gap'] = guarantee_gap(contracts, season, before)
    return rep


def guaranteed_here(c, season):
    """What our seasons of a contract add up to in guaranteed money, by Basketball-Reference's rule: the season being
    played and a rookie's exercised options count, other options do not."""
    ours = 0
    for s in c['seasons']:
        used = s['option'] == 'team' and c['type'] == 'rookie_scale' and s['season'] == plus(season, 1)      # picked up by Oct 31, or declined_options has taken it off
        if s['season'] == season or used:
            ours += s['cap_hit'] or 0
        elif not s['option']:
            ours += (s.get('guaranteed') or 0) if (s['guarantee'] or 'guaranteed') != 'guaranteed' else s['cap_hit'] or 0
    return ours


def guarantee_gap(contracts, season, before, slack=0.02):
    """A second check: Basketball-Reference totals the money guaranteed to each player. It should match our seasons, either
    as its own notes have them (before: {id(contract): guaranteed_here()}, an option it does not know of counted) or with the
    reported terms in. Where neither does, an option or a guarantee is still missing. Listed for a person to look up, never
    filled in from the total: it does not say whether a season is a team option or only not guaranteed (Jalen Suggs, 2029-30)."""
    out = []
    for c in contracts:
        br = c.get('guaranteed_remaining')
        if c['type'] in ('two-way', 'dead money') or not br or any(s['dead_money'] or s['two_way'] for s in c['seasons']):
            continue
        after = guaranteed_here(c, season)
        if min(abs(after - br), abs(before[id(c)] - br)) > max(500_000, slack * br):
            out.append({'player': c['player'], 'team': c['team'], 'ours': after, 'basketball_reference': br})
    return out
