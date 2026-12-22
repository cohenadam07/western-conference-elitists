"""rookie_options.py: rookie-scale options a team turned down (B410).

Basketball-Reference goes on listing the salary of a rookie-scale option after the team has declined it, so the season
stayed on the contract and read as exercised. An option the team does not pick up by the deadline is gone (Art. VIII
s.1; October 31, or the next business day), and that season leaves the contract when two sources agree:
  1. Hoops Rumors' tracker of the season's rookie-scale options marks it Declined (each man by his Basketball-Reference id);
  2. Basketball-Reference's own notes record no pick-up of it. They date every pick-up ("Option exercised October 30,
     2026."), so silence means something only while they do: a pick-up on the tracker that the notes lack stops the build.
If the notes do record a pick-up, the sources disagree: the contract is left alone and the man is listed as held.
A man on the tracker who is not that player on Basketball-Reference stops the build, as does a line it cannot read."""
import datetime as dt
import html
import os
import re
import sys

sys.path.insert(1, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import namematch  # noqa: E402

# the season the options cover -> that fall's tracker (a new one each September)
TRACKERS = {'2027-28': 'https://www.hoopsrumors.com/2026/09/decisions-on-2027-28-rookie-scale-team-options.html'}
DECISIONS = ('Exercised', 'Declined', 'Waived')          # Waived: the option went with the contract (dead money, no option season)
SUFFIX = re.compile(r'\s+(jr|sr|ii|iii|iv)\.?$', re.I)
NOTE = re.compile(r'Option (exercised|declined) ([A-Z][a-z]+ \d{1,2}, \d{4})')


def _text(x):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', x))).strip()


def parse(page, season):
    """The tracker's rows: [{br_id, player, figure, decision}], decision None while it is open."""
    if f'{season[:4]}/{season[5:]}' not in _text(page):
        raise ValueError(f'the page is not the {season} tracker')
    out = []
    for li in re.findall(r'<li\b[^>]*>(.*?)</li>', page, re.S):
        m = re.search(r'\((?:third|fourth) year, \$([\d,]+)\)(.*)', li, re.S)
        if not m:
            continue
        a = re.search(r'<a [^>]*basketball-reference\.com/players/./([a-z]+\d\d)\.html[^>]*>(.*?)</a>', li, re.S)
        said = _text(m.group(2)).lstrip(': ') or None
        if not a or (said and said not in DECISIONS):
            raise ValueError(f'a line it cannot read: {_text(li)[:120]}')
        out.append({'br_id': a.group(1), 'player': _text(a.group(2)), 'figure': int(m.group(1).replace(',', '')), 'decision': said})
    if not out:
        raise ValueError('no option on the page')
    return out


def settled(page, season):
    """Every decision is in: the page need not be read again."""
    try:
        return all(r['decision'] for r in parse(page, season))
    except ValueError:
        return False


def _norm(name):
    return namematch.norm(SUFFIX.sub('', name))


def noted(notes, season):
    """What Basketball-Reference's notes say was decided about that season's option: (word, date) or None. The decision
    falls between July 1 and November of the summer before the season it precedes (2027-28: July to November 2026)."""
    y = str(int(season[:4]) - 1)
    for n in notes or []:
        m = NOTE.search(n)
        if m:
            d = dt.datetime.strptime(m.group(2), '%B %d, %Y').date().isoformat()
            if f'{y}-07-01' <= d <= f'{y}-11-30':
                return m.group(1), d
    return None


def apply(contracts, br, rows, season, url):
    """Takes the declined seasons off their contracts in place. br: the raw team pages. -> what was done."""
    names, notes, pages = {}, {}, {}
    for t in br.values():
        for p in t.get('players', []):
            names.setdefault(p.get('br_id'), p['name'])
        for k, n in t.get('notes', {}).items():
            names.setdefault(k, n['name'])
            pages[k] = t['url']
            notes.setdefault(k, []).extend(n['notes'])
    lost = [f"{r['player']} ({r['br_id']})" for r in rows if _norm(names.get(r['br_id']) or '') != _norm(r['player'])]
    if lost:
        raise ValueError('on the tracker but not that player on Basketball-Reference: ' + ', '.join(lost))
    said = {r['br_id']: noted(notes.get(r['br_id']), season) for r in rows}
    mine = {c['br_id']: c for c in contracts if c.get('br_id') and c['type'] == 'rookie_scale'}
    has = {i for i, c in mine.items() if any(s['season'] == season and s['option'] == 'team' for s in c['seasons'])}
    rep = {'season': season, 'url': url, 'declined': [], 'held': [], 'open': [r['player'] for r in rows if not r['decision']],
           'not_on_tracker': sorted(mine[i]['player'] for i in has - {r['br_id'] for r in rows})}
    silent = [r['player'] for r in rows if r['decision'] == 'Exercised' and r['br_id'] in has and (said[r['br_id']] or [''])[0] != 'exercised']
    for r in rows:
        c = mine.get(r['br_id'])
        if r['decision'] != 'Declined' or not c:
            continue
        note = said[r['br_id']]
        if note and note[0] == 'exercised':
            rep['held'].append(f"{c['player']}: Hoops Rumors says declined, Basketball-Reference says exercised {note[1]}")
            continue
        if not note and silent:
            raise ValueError("Basketball-Reference's notes no longer record every pick-up, so their silence says nothing about "
                             f"{c['player']}: no note for {', '.join(silent)}")
        c['seasons'] = [s for s in c['seasons'] if s['season'] < season]
        c['option_declined'] = {'season': season, 'figure': r['figure'], 'date': note and note[1], 'sources': [url] + [pages[r['br_id']]] * (r['br_id'] in pages),
                                'basis': 'Hoops Rumors: declined; Basketball-Reference: ' + (f'declined {note[1]}' if note else 'no pick-up recorded')}
        rep['declined'].append({'player': c['player'], 'team': c['team'], 'was_listed': r['br_id'] in has})
    return rep
