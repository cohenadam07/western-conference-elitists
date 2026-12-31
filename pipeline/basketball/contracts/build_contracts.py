"""build_contracts.py — Module 2: every 2026-27 contract (standard, two-way, dead money), one row per contract
with a child row per season, each salary tagged and sourced. Facts and links only.

Sources (fetch_current.py): Basketball-Reference team contract pages (every season, options, notes incl.
waived/dead money and signing terms); ESPN team rosters (2026-27 cap hit) and per-player contract seasons
(2027-28 on); GM Savant's transaction ledger (signing dates and types); cba_thresholds.json for the rules.

Tags (Adam, Nov 23 2026):
  two_source      ESPN and BR agree to the dollar, or within $1,000 (rounding counts as agreement)
  rule_confirmed  one source + an exact match to a CBA value (rookie scale 80/100/120%, the minimum for his
                  years of service and contract year, the two-years minimum cap hit, the maximum, two-way pay)
  cba             computed by rule with no source at all, or a maximum the lists still price off an old cap (max_deals.py)
  reported        one source
  not_available   no source carries it, or ESPN alone does and its figure is another team's dead money (espn_dead_money.py)
  disputed        sources differ; gap < 15% -> marker 'quiet' (footnote); >= 15% -> marker 'flag'
ESPN filing a season's figure under the wrong year is logged as an ESPN error, never a dispute; team splits and
dead money are separate rows, never disputes. Measures: ESPN reports the cap hit (Module 1), BR a mixture.

    python3 build_contracts.py      -> data/contracts_current.json, data/team_payroll_2026_27.json, out/module2_report.txt
"""
import datetime as dt
import gzip
import json
import os
import re
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..'))
sys.path.insert(0, os.path.join(HERE, '..', '..'))
from diskguard import guard  # noqa: E402
from releases import get  # noqa: E402
import namematch  # noqa: E402
import espn_dead_money  # noqa: E402
import reported_terms  # noqa: E402
import rookie_options  # noqa: E402
import splits  # noqa: E402
import charges  # noqa: E402
import rulings  # noqa: E402
import br_crosswalk  # noqa: E402
import max_deals  # noqa: E402
import trades  # noqa: E402
import follow_trades  # noqa: E402

SEASON = '2026-27'
RAW = os.path.join(HERE, 'out', 'current_raw.json')
TH = json.load(open(os.path.join(HERE, 'cba_thresholds.json')))['seasons']
CURRENT = os.path.join(HERE, '..', '..', '..', 'public', 'savant-current.json')
import sys as _sys  # noqa: E402
_sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gm_path  # noqa: E402
GM = gm_path.out()
DATA = os.path.join(HERE, 'data')
AS_OF = dt.date.today().isoformat()

BR2NBA = {'BRK': 'BKN', 'CHO': 'CHA', 'PHO': 'PHX'}
ESPN2NBA = {'GS': 'GSW', 'NO': 'NOP', 'NY': 'NYK', 'SA': 'SAS', 'UTAH': 'UTA', 'WSH': 'WAS', 'BKN': 'BKN', 'PHX': 'PHX', 'CHA': 'CHA'}
MONTHS = {m: i for i, m in enumerate(['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'], 1)}


def nba_team(code, src):
    return (BR2NBA if src == 'br' else ESPN2NBA).get(code, code)


def season_of(d):
    y = d.year if d.month >= 7 else d.year - 1
    return f'{y}-{str(y + 1)[2:]}'


def plus(s, k):
    y = int(s[:4]) + k
    return f'{y}-{str(y + 1)[2:]}'


def date_in(text):
    m = re.search(r'([A-Z][a-z]+) (\d{1,2}), (\d{4})', text)
    return dt.date(int(m.group(3)), MONTHS[m.group(1)], int(m.group(2))) if m and m.group(1) in MONTHS else None


def parse_notes(notes):
    """BR payroll notes -> structured facts."""
    f = {'options': {}, 'guarantee': {}, 'events': []}
    for n in notes:
        d = date_in(n)
        m = re.match(r'Signed (\d+)-yr/\$([\d.]+)([MK]) (rookie scale |veteran )?(contract extension|contract|extension)', n)
        if m:
            total = float(m.group(2)) * (1e6 if m.group(3) == 'M' else 1e3)
            kind = 'extension' if 'extension' in m.group(5) else ('rookie_scale' if m.group(4) == 'rookie scale ' else 'contract')
            f['events'].append({'kind': kind, 'years': int(m.group(1)), 'total_reported': int(total), 'date': d and d.isoformat(),
                                'sign_and_trade': 'immediately traded' in n})
            continue
        if n.startswith('Signed rookie scale contract'):
            f['events'].append({'kind': 'rookie_scale', 'date': d and d.isoformat()})
        elif n.startswith('Signed two-way'):
            f['events'].append({'kind': 'two_way', 'date': d and d.isoformat()})
        elif re.match(r'Signed \S+ minimum', n):
            f['events'].append({'kind': 'minimum', 'date': d and d.isoformat(), 'years': 1 if '1-yr' in n else (2 if '2-yr' in n else None)})
        elif n.startswith('Signed for remainder of season'):
            f['events'].append({'kind': 'rest_of_season', 'date': d and d.isoformat()})
        elif re.match(r'Signed (veteran )?extension', n):
            f['events'].append({'kind': 'extension', 'date': d and d.isoformat()})
        elif n.startswith('Waived'):
            f['events'].append({'kind': 'waived', 'date': d and d.isoformat(),
                                **({'stretched': True} if re.search(r'stretch', n, re.I) else {}),
                                **({'buyout': True} if re.search(r'buyout|bought out', n, re.I) else {})})
        elif n.startswith('Traded from'):
            f['events'].append({'kind': 'traded', 'date': d and d.isoformat()})
        for s, kind in re.findall(r'(\d{4}-\d{2}) is an? (player|team|mutual) option', n):
            f['options'][s] = kind
        for a, b, kind in re.findall(r'(\d{4}-\d{2}) and (\d{4}-\d{2}) are (player|team) options', n):
            f['options'][a] = f['options'][b] = kind
        for s in re.findall(r'(\d{4}-\d{2}) is not guaranteed', n):
            f['guarantee'][s] = 'not guaranteed'
        for s in re.findall(r'(\d{4}-\d{2}) is partially guaranteed', n):
            f['guarantee'][s] = 'partially guaranteed'
        for a, b in re.findall(r'(\d{4}-\d{2}) and (\d{4}-\d{2}) are not guaranteed', n):
            f['guarantee'][a] = f['guarantee'][b] = 'not guaranteed'
    return f


def yos_box(br_id):
    """Seasons before 2026-27 with a box-score line (an approximation of Years of Service, flagged)."""
    if not hasattr(yos_box, 'idx'):
        idx = Counter()
        for y in range(1980, 2027):
            p = os.path.join(GM, 'facts', f'totals_{y}.json.gz')
            if os.path.exists(p):
                for brid, *_ in json.load(gzip.open(p)):
                    idx[brid] += 1
        yos_box.idx = idx
    return yos_box.idx.get(br_id, 0)


SUFFIX = re.compile(r'\s+(jr|sr|ii|iii|iv)\.?$', re.I)


def slug(name):
    import unicodedata
    s = unicodedata.normalize('NFD', name)
    s = ''.join(ch for ch in s if unicodedata.category(ch) != 'Mn').lower()
    return re.sub(r'[^a-z0-9]+', '-', re.sub(r"['.]", '', s)).strip('-')


def movement_ids():
    """NBA.com player-movement (cached by GM Savant): PLAYER_SLUG -> PLAYER_ID, for players who have not played yet."""
    rows = json.load(gzip.open(os.path.join(GM, 'facts', 'nba_movement.json.gz')))
    idx = defaultdict(set)
    for r in rows:
        if r.get('PLAYER_ID') and r.get('PLAYER_SLUG'):
            idx[r['PLAYER_SLUG']].add(int(r['PLAYER_ID']))
    for k in list(idx):                                  # also key 'jimmy-butler' for 'jimmy-butler-iii'
        base = re.sub(r'-(jr|sr|ii|iii|iv)$', '', k)
        if base != k:
            idx.setdefault(base, set()).update(idx[k])
    return {k: v.pop() for k, v in idx.items() if len(v) == 1}


_LEDGER = None
_FIRST = None


def first_round_all():
    """Every first-round pick who became a player, any draft year (GM Savant's ledger assets)."""
    global _FIRST
    if _FIRST is None:
        _FIRST = {a['became'] for a in json.load(open(os.path.join(GM, 'ledger_assets.json'))).values()
                  if a.get('kind') == 'pick' and a.get('round') == 1 and a.get('became')}
    return _FIRST


def rookie_scale_signing(br_id, signed, team):
    """A first-round pick's first NBA contract, signed with the team holding his draft rights then (GM Savant's ledger:
    drafted, then any trades of his rights): the rookie scale applies, the summer he was drafted or years later
    (draft-and-stash). Returns the basis in words, or None."""
    global _LEDGER
    if _LEDGER is None:
        _LEDGER = defaultdict(list)
        for e in json.load(open(os.path.join(GM, 'ledger_events.json'))):
            if e['asset'].startswith('player:'):
                _LEDGER[e['asset'][7:]].append(e)
    ev = sorted(_LEDGER.get(br_id, []), key=lambda e: e['date'])
    drafted = next((e for e in ev if e['kind'] == 'drafted'), None)
    if not drafted or drafted['date'] > signed:
        return None
    # (the day he signed counts: a deal struck at the draft often becomes official that day, and he signs with the team it
    # sent him to: Joshua Jefferson, Minnesota to Brooklyn, July 10, 2026, B541)
    before = [e for e in ev if e['date'] <= signed and e is not drafted]
    fix = {'BRK': 'BKN', 'CHO': 'CHA', 'PHO': 'PHX'}
    same = lambda e: fix.get(e['to'], e['to']) == team and abs((dt.date.fromisoformat(signed) - dt.date.fromisoformat(e['date'])).days) <= 30
    if any(e['kind'] in ('sign', 're-sign', 'claim') and not same(e) for e in before):
        return None                                   # he signed an NBA contract before this one (the ledger's record of
                                                      # this same signing, a day or two off BR's date, does not count)
    holder = drafted['to']
    for e in before:
        if e['kind'] == 'trade' and e['from'] == holder:
            holder = e['to']
    if fix.get(holder, holder) != team:
        return None
    later = signed[:4] != drafted['date'][:4]
    return ("a first-round pick's first contract, with the team holding his draft rights (GM Savant's ledger)"
            + (f', signed after he was stashed (drafted {drafted["date"][:4]})' if later else '') + ': the rookie scale')


def extension_unnoted(sign, check, seasons):
    """B376: Basketball-Reference's notes hold only his rookie contract, while the seasons it lists run into the extension
    Hoops Rumors' tracker reports (Keyonte George: a rookie deal to 2026-27, then 2027-28 to 2031-32). Such a record is
    an extension, as it is for a player whose note names one. -> the basis in words, or None."""
    if sign.get('kind') == 'rookie_scale' and check and seasons and seasons[0] < check['starts'] <= seasons[-1]:
        return f"Hoops Rumors' extension tracker (starts {check['starts']}); Basketball-Reference's notes have only his rookie contract"
    return None


def draft_picks():
    out = {}
    for a in json.load(open(os.path.join(GM, 'ledger_assets.json'))).values():
        if a.get('kind') == 'pick' and a.get('round') == 1 and a.get('became') and a['year'] >= 2022:
            out[a['became']] = (a['year'], a['overall'])
    return out


def season_days(season):
    """Regular season first and last day (ESPN's league calendar), for two-way proration."""
    y = int(season[:4]) + 1
    url = f'https://sports.core.api.espn.com/v2/sports/basketball/leagues/nba/seasons/{y}/types/2'
    c, b = get(url, delay=4)
    d = json.loads(b)
    # ESPN stamps dates in UTC at midnight Pacific (2026-10-20T07:00Z to 2027-04-12T06:59Z): the calendar day is the
    # Pacific date, in daylight time in October and April. A flat 8 hours put the start on Oct 19 (175 days, not 174).
    from zoneinfo import ZoneInfo
    la = ZoneInfo('America/Los_Angeles')
    s0 = dt.datetime.fromisoformat(d['startDate'].replace('Z', '+00:00')).astimezone(la).date()
    s1 = dt.datetime.fromisoformat(d['endDate'].replace('Z', '+00:00')).astimezone(la).date()
    return s0, s1, url


def espn_record_team(aid, espn_teams):
    """The team on ESPN's own 2026-27 contract record for a player (one cached request)."""
    c, b = get(f'https://sports.core.api.espn.com/v2/sports/basketball/leagues/nba/athletes/{aid}/contracts/2027', delay=4)
    if c != 200:
        return None
    m = re.search(r'/teams/(\d+)', (json.loads(b).get('team') or {}).get('$ref', ''))
    return nba_team(espn_teams.get(m.group(1), ''), 'espn') if m else None


# ---------------- layer one: what the CBA fixes ----------------
def rule_values(season, p, ev, picks, s0s1):
    """{label: amount} the CBA fixes for this player-season, each exact to the dollar."""
    out = {}
    sc = TH.get(season, {}).get('minimum_scale', {})
    if True:
        signed = next((e for e in ev if e['kind'] in ('minimum', 'contract') and e.get('date')), None)
        # signing season known: that scale only; unknown: any start in the last five seasons (labelled with it)
        starts = [season_of(dt.date.fromisoformat(signed['date']))] if signed else [plus(season, -k) for k in range(5)]
        for start in starts:
            k = int(season[:4]) - int(start[:4])
            if 0 <= k < 5 and TH.get(start, {}).get('minimum_scale', {}).get('contract_years'):
                cy = TH[start]['minimum_scale']['contract_years']
                for yos, cols in cy.items():
                    if k < len(cols):
                        out.setdefault(f'minimum ({yos} years of service, contract year {k + 1}, {start} scale)', cols[k])
        if sc.get('yos'):
            out['minimum cap hit (two years of service)'] = sc['yos']['2']
        mn = next((e for e in ev if e['kind'] == 'minimum' and e.get('date')), None)
        if mn and s0s1 and sc.get('yos'):
            # signed after the season started: prorated by days left over the season's days (minimum_prorated,
            # Art. I s.1(kk)(ii)); Mason Plumlee, Nov 11: 2,449,421 x 152/174 = 2,139,724
            d = dt.date.fromisoformat(mn['date'])
            s0, s1 = s0s1
            if s0 < d <= s1:
                days, tot = (s1 - d).days + 1, (s1 - s0).days + 1
                for yos, v in sc['yos'].items():
                    out[f'minimum prorated ({yos} years of service, {days} of {tot} days)'] = int(round(v * days / tot))
                out[f'minimum cap hit prorated (two years of service, {days} of {tot} days)'] = int(round(sc['yos']['2'] * days / tot))
    if p.get('br_id') in picks:
        dy, pick = picks[p['br_id']]
        first = f'{dy}-{str(dy + 1)[2:]}'
        k = int(season[:4]) - dy
        rs = TH.get(first, {}).get('rookie_scale', {}).get('picks', {}).get(str(pick))
        if rs and 0 <= k <= 2:
            for pct in (0.8, 1.0, 1.2):
                out[f'rookie scale {int(pct * 100)}% (pick {pick}, {first} scale, year {k + 1})'] = int(round(rs[k] * pct))
        y3 = p.get('seasons', {}).get(plus(season, -1), {}).get('amount')
        if rs and k == 3 and y3 and rs[3]:
            out[f'rookie scale 4th-year option ({rs[3]}% over year 3, Art. VIII s.1(c)(iii))'] = int(round(y3 * (1 + rs[3] / 100)))
    # Maximum contracts with maximum raises: first season = 25/30/35% of that season's cap; each later season adds
    # 8% (Bird) or 5% of the first (Art. II s.7(a); Art. VII s.5(a)).
    for f0, amt0 in sorted(p.get('seasons', {}).items()):
        if f0 >= season or f0 not in TH:
            continue
        c0 = TH[f0]['salary_cap']['value']
        if c0 and any(abs(amt0['amount'] - round(c0 * q)) <= 1 for q in (0.25, 0.30, 0.35)):
            k = int(season[:4]) - int(f0[:4])
            for r in (0.08, 0.05):
                out[f'maximum contract from {f0}, {int(r * 100)}% raises (year {k + 1})'] = int(round(amt0['amount'] * (1 + r * k)))
        break
    if season not in TH:
        return out
    for f, label in (('mle_non_taxpayer', 'non-taxpayer mid-level'), ('mle_taxpayer', 'taxpayer mid-level'),
                     ('mle_room', 'room mid-level'), ('bae', 'bi-annual exception')):
        v = (TH[season].get(f) or {}).get('value')
        if v:
            out[f'{label}, full amount ({season})'] = v
    cap = TH[season]['salary_cap']['value']
    for pct in (0.25, 0.30, 0.35):
        out[f'maximum {int(pct * 100)}% of the {season} cap'] = int(round(cap * pct))
    tw = next((e for e in ev if e['kind'] == 'two_way'), None)
    if tw:
        full = int(round(0.5 * TH[season]['minimum_scale']['yos']['0']))
        out['two-way, full season (50% of the rookie minimum)'] = full
        if tw.get('date') and s0s1:
            d = dt.date.fromisoformat(tw['date'])
            s0, s1 = s0s1
            if d > s0:
                days = (s1 - d).days + 1
                tot = (s1 - s0).days + 1
                out[f'two-way, prorated ({days} of {tot} days)'] = int(round(full * 2 * 0.5 * days / tot))
    return out


def hr_extensions(raw):
    """Hoops Rumors' extension trackers (reporting each signing): name -> years, total or 'maximum', start, link."""
    from releases import text_of
    out = {}
    words = {'One': 1, 'Two': 2, 'Three': 3, 'Four': 4, 'Five': 5, 'Six': 6}
    for k in ('extensions', 'extensions_2025'):
        c, b = get(raw['hr'][k]['url'], offline=True)
        t = text_of(b)
        for m in re.finditer(r"([A-Z][\w.'’-]+(?: [A-Z][\w.'’-]+){1,3}) \( ([A-Za-z ]+) \): ([A-Z][a-z]+) years?, (\$[\d,]+|maximum salary)(?=(.{0,400}))", t):
            st = re.search(r'Starts in (\d{4})/(\d{2})', re.split(r'\) : |\): [A-Z][a-z]+ years', m.group(5))[0])
            pv = re.search(r'Projected value of \$([\d,]+)', re.split(r'\): [A-Z][a-z]+ years', m.group(5))[0])
            out[namematch.norm(m.group(1))] = {'years': words.get(m.group(3)), 'url': raw['hr'][k]['url'],
                                               'total': int(m.group(4)[1:].replace(',', '')) if m.group(4) != 'maximum salary' else None,
                                               'projected': int(pv.group(1).replace(',', '')) if pv else None,
                                               'starts': f'{st.group(1)}-{st.group(2)}' if st else None}
    return out


def declined_options(contracts, raw):
    """B410: rookie-scale options turned down for next season leave their contracts. Stops the refresh (nothing is published,
    the Control Room's contracts-refresh light goes red) if the tracker is missing, unreadable or names an unknown player."""
    season = plus(SEASON, 1)
    url = rookie_options.TRACKERS.get(season)
    if not url:
        print(f'rookie options: no tracker on file for {season} (rookie_options.py TRACKERS)')
        return None
    c, b = get(url, offline=True)
    if c != 200:
        sys.exit(f"STOPPED: the {season} rookie-option tracker has not been read (B410; last answer {raw['hr'].get('rookie_options', {}).get('status')}): {url}")
    try:
        rep = rookie_options.apply(contracts, raw['br'], rookie_options.parse(b.decode('utf8', 'replace'), season), season, url)
    except ValueError as e:
        sys.exit(f'STOPPED: rookie options (B410): {e}')
    print(f"rookie options {season}: {len(rep['declined'])} declined, {sum(x['was_listed'] for x in rep['declined'])} still listed by Basketball-Reference and taken off"
          + ''.join(f"; {k.replace('_', ' ')}: {', '.join(rep[k])}" for k in ('held', 'open', 'not_on_tracker') if rep[k]))
    return rep


def reported_options(contracts, raw):
    """B456: the options and guarantees Basketball-Reference's notes leave out. Stops the refresh if a page is missing or a
    line cannot be read, as declined_options does: an option shown as money owed is a wrong payroll."""
    def page(url):
        c, b = get(url, offline=True)
        if c != 200:
            sys.exit(f'STOPPED: a page of options and guarantees has not been read (B456): {url}')
        return b.decode('utf8', 'replace')
    try:
        lists = {s: (u, reported_terms.parse_list(page(u), s)) for s, u in reported_terms.LISTS.items() if s > SEASON}
        trackers = [(u, reported_terms.parse_tracker(page(u))) for u in (raw['hr'][k]['url'] for k in ('extensions', 'extensions_2025'))]
    except ValueError as e:
        sys.exit(f'STOPPED: options and guarantees (B456): {e}')
    if plus(SEASON, 1) not in lists:
        print(f'options: no free-agent list on file for {plus(SEASON, 1)} (reported_terms.py LISTS)')
    rep = reported_terms.apply(contracts, lists, trackers, reported_terms.load(), SEASON)
    print(f"options and guarantees Basketball-Reference leaves out: {len(rep['added'])} options, {len(rep['guarantees'])} guarantees; "
          f"{len(rep['settled'])} old options settled by an extension"
          + ''.join(f"; {k.replace('_', ' ')}: {', '.join(rep[k])}" for k in ('held', 'not_ours') if rep[k])
          + ''.join(f"; {x['player']} {x['season']}: ours {x['ours']:,}, listed {x['listed']:,}" for x in rep['salary_differs'])
          + ''.join(f"; {x['player']}: {x['ours']:,} guaranteed here, {x['basketball_reference']:,} on Basketball-Reference" for x in rep['guarantee_gap']))
    return rep


def tag(espn, br, rules, espn_shift, espn_stale=False):
    """-> (tag, chosen cap hit, cash, marker, detail)."""
    hits = [k for k, v in rules.items() if v in (espn, br)]
    if espn is not None and br is not None:
        if abs(espn - br) <= 1000:
            return 'two_source', espn, None, None, {'rule_match': hits or None}
        if espn_stale:
            return ('rule_confirmed' if br in rules.values() else 'reported'), br, None, None, {'espn_error': 'ESPN still carries his previous contract (waived, declined option or an earlier team)', 'rule_match': [k for k, v in rules.items() if v == br] or None}
        if espn_shift:
            return ('rule_confirmed' if hits and br in rules.values() else 'reported'), br, None, None, {'espn_error': 'season filed under the wrong year', 'rule_match': hits or None}
        min2 = rules.get('minimum cap hit (two years of service)')
        mins = {v for k, v in rules.items() if k.startswith('minimum (')}
        if espn == min2 and br in mins:
            return 'rule_confirmed', espn, br, None, {'measures': 'ESPN cap hit (two-years minimum), BR cash (his minimum)', 'rule_match': hits}
        gap = abs(espn - br) / max(espn, br)
        br_rule = [k for k, v in rules.items() if v == br]
        pick = br if (br_rule and espn not in rules.values()) else espn      # a CBA value outranks an unexplained figure
        return 'disputed', pick, None, ('quiet' if gap < 0.15 else 'flag'), {'gap': round(gap, 4), 'rule_match': hits or None,
                                                                             'used_for_totals': 'BR (matches a CBA value)' if pick == br else 'ESPN (cap hit)'}
    one = espn if espn is not None else br
    if one is None:
        return 'not_available', None, None, None, {'note': 'no source carries this salary yet'}
    if hits:
        return 'rule_confirmed', one, None, None, {'rule_match': hits}
    return 'reported', one, None, None, {}


def main():
    guard('build_contracts.py')
    raw = json.load(open(RAW))
    cur = json.load(open(CURRENT))['data'][SEASON]['players']
    matcher = namematch.Matcher([{'id': p['id'], 'name': p['name'], 'team': p['team']} for p in cur])
    picks = draft_picks()
    moves = movement_ids()
    hrx = hr_extensions(raw)
    try:
        s0, s1, cal_url = season_days(SEASON)
        s0s1 = (s0, s1)
    except Exception as e:  # noqa: BLE001
        s0s1, cal_url = None, None
        print('season calendar not read:', e)
    espn_by_team = defaultdict(dict)
    for tid, r in raw['espn'].items():
        team = nba_team(r['abbr'], 'espn')
        for a in r.get('athletes', []):
            espn_by_team[team][namematch.norm(a['name'])] = a
            espn_by_team[team].setdefault(namematch.norm(SUFFIX.sub('', a['name'])), a)
    from cba_engine import Engine
    E = Engine()
    contracts, unmatched, errors, notes_only = [], [], [], []
    old_rows = defaultdict(list)          # br_id -> [(team, amount)] for waived (dead money) rows on any team
    for code, t in raw['br'].items():
        for p in t.get('players', []):
            nf = parse_notes(t.get('notes', {}).get(p['br_id'] or p['name'], {}).get('notes', []))
            if any(e['kind'] == 'waived' for e in nf['events']) and p.get('br_id'):
                old_rows[p['br_id']].append((nba_team(code, 'br'), p['seasons'].get(SEASON, {}).get('amount')))
    seen_espn = set()
    # B104: the teams each player is listed on, by ESPN's rosters and by Basketball-Reference's lists (not as dead money)
    espn_teams_of = defaultdict(set)
    for tm, by_name in espn_by_team.items():
        for nm in by_name:
            espn_teams_of[nm].add(tm)
    br_teams_of = defaultdict(set)
    for code, t in raw['br'].items():
        for p in t.get('players', []):
            nf = parse_notes(t.get('notes', {}).get(p['br_id'] or p['name'], {}).get('notes', []))
            if p.get('br_id') and not any(e['kind'] == 'waived' for e in nf['events']):
                br_teams_of[p['br_id']].add(nba_team(code, 'br'))
    # B624: the ledger takes its trades from Basketball-Reference, so when that lags the B104 rule below had nothing to go on
    # and the refresh stopped itself (Anthony Davis, Dec 29 2026). ESPN's transactions with ESPN's and Sleeper's rosters stand in.
    listed = [(p['br_id'], p['name'], nba_team(code, 'br'), p['seasons'].get(SEASON, {}).get('amount')) for code, t in raw['br'].items()
              for p in t.get('players', []) if p.get('br_id') and nba_team(code, 'br') in br_teams_of[p['br_id']]]
    on_espn = lambda name: espn_teams_of[namematch.norm(name)] | espn_teams_of[namematch.norm(SUFFIX.sub('', name))]  # noqa: E731
    waiting_trades = add_reported_trades(listed, on_espn)
    for code, t in raw['br'].items():
        notes = t.get('notes', {})
        rows = {p['br_id'] or p['name']: p for p in t.get('players', [])}
        keys = list(rows) + [k for k in notes if k not in rows]          # two-ways have notes but no salary row
        for key in keys:
            team = nba_team(code, 'br')                                   # each row starts on its list's team (B104 may move it)
            p = rows.get(key) or {'name': notes[key]['name'], 'br_id': key if re.match(r'^[a-z]+\d\d$', key) else None, 'seasons': {}}
            nf = parse_notes(notes.get(key, {}).get('notes', []))
            ev = nf['events']
            waived = any(e['kind'] == 'waived' for e in ev)
            # this team claimed him off waivers after that waiver (by another team): the contract is its own now, and no one
            # owes dead money (Micah Potter: IND waived him July 8, 2026, POR claimed him July 10). Nor does a team owe what
            # another team claimed.
            cl = claim_after(p.get('br_id'), [e.get('date') for e in ev if e['kind'] == 'waived'])
            if waived and cl and nba_team(cl['to'], 'br') == team:
                waived = False
                ev = [e for e in ev if e['kind'] != 'waived'] + [{'kind': 'claimed', 'date': cl['date'], 'from_waivers_of': nba_team(cl['waived_by'], 'br'), 'source': cl.get('source')}]
            elif waived and cl and cl['waived_by'] and nba_team(cl['waived_by'], 'br') == team:
                errors.append(f"{p['name']} ({team}): listed as waived, but {cl['to']} claimed him {cl['date']}: not dead money, left out")
                continue
            ret = RETIRED.get(p.get('br_id') or '')
            retired_basis = None
            if not waived and ret and nba_team(ret[0], 'br') == team and ret[1] < WINDOW_START:
                waived = True
                retired_basis = f'GM Savant ledger: retired from {team} {ret[1]}; still paid'
                ev = ev + [{'kind': 'retired', 'date': ret[1], 'source': 'GM Savant ledger'}]
            two_way = any(e['kind'] == 'two_way' for e in ev) and not p['seasons']
            if p['name'] in ('Player', 'Notes'):
                continue
            if not waived and p.get('br_id'):
                # B104: traded since Basketball-Reference's list was read; counted once, on the team that has him
                nms = (namematch.norm(p['name']), namematch.norm(SUFFIX.sub('', p['name'])))
                now, why = trades.placed(team, LAST_TRADE.get(p['br_id']), espn_teams_of[nms[0]] | espn_teams_of[nms[1]],
                                         br_teams_of.get(p['br_id'], set()))
                if why:
                    TRADE_MOVES.append(f"{p['name']}: {why}")
                if now is None:
                    continue
                if now != team:
                    tr = LAST_TRADE[p['br_id']]
                    ev = ev + [{'kind': 'traded', 'date': tr['date'], 'from': team, 'to': now, 'source': tr.get('source') or 'GM Savant ledger'}]
                    team = now
            nba_id = matcher.find(p['name'], team)
            how = 'season roster (namematch)' if nba_id else None
            if p.get('br_id'):
                # his Basketball-Reference id is surer than a name on the roster: Jordan Miller (LAC), who had not played
                # this season, took his teammate Baba Miller's id
                c = br_crosswalk.canonical_id(p['br_id'], p['name'])
                if isinstance(c, int) and c != nba_id:
                    nba_id, how = c, 'nba_api name (br_crosswalk)'
            if not nba_id:
                for cand in (slug(p['name']), slug(SUFFIX.sub('', p['name']))):
                    if cand in moves:
                        nba_id, how = moves[cand], 'NBA.com player movement (slug)'
                        break
            if not nba_id:
                unmatched.append(f"{p['name']} ({team}, BR {p.get('br_id')})")
            ea = None if waived else (espn_by_team[team].get(namematch.norm(p['name'])) or espn_by_team[team].get(namematch.norm(SUFFIX.sub('', p['name']))))
            if not waived and not ea:                         # 'Ron Holland' (BR) = 'Ronald Holland II' (ESPN)
                m = namematch.Matcher([{'id': a['espn_id'], 'name': a['name'], 'team': team} for a in espn_by_team[team].values()]).find(p['name'], team)
                ea = next((a for a in espn_by_team[team].values() if a['espn_id'] == m), None) if m else None
            if ea:
                seen_espn.add(ea['espn_id'])
            fut = raw.get('espn_future', {}).get(ea['espn_id'], {}) if ea else {}
            seasons = []
            for s in sorted(set(p['seasons']) | ({SEASON} if (ea or two_way) else set()) | set(fut)):
                brv = p['seasons'].get(s, {}).get('amount')
                ev_ = (ea['contract'].get('salary') if (ea and s == SEASON) else (fut.get(s) or {}).get('salary'))
                ev_ = ev_ or None
                if two_way and s == SEASON:
                    ev_ = None                                   # ESPN carries two-ways at $0
                shift = bool(ev_ and brv and any(abs(ev_ - (p['seasons'].get(plus(s, k), {}).get('amount') or -1e9)) <= 1000 for k in (-1, 1)))
                if shift:
                    errors.append(f"ESPN {p['name']} {s}: {ev_:,} = BR's {plus(s, -1)} or {plus(s, 1)} figure")
                rv = rule_values(s, p, ev, picks, s0s1 if s == SEASON else None)
                stale = bool(s == SEASON and ev_ and p.get('br_id') and not waived and
                             any(tm != team and amt and abs(amt - ev_) <= 1000 for tm, amt in old_rows.get(p['br_id'], [])))
                if s == SEASON and ev_ and brv and abs(ev_ - brv) > 1000 and not stale and ea:
                    et = espn_record_team(ea['espn_id'], raw['espn_teams'])
                    stale = bool(et and et != team)
                if stale:
                    errors.append(f"ESPN {p['name']} {s}: {ev_:,} is his waived contract (another team's dead money), not his {team} deal")
                tg, cap_hit, cash, marker, det = tag(ev_, brv, rv, shift, stale)
                if tg in (None, 'not_available') and two_way and s == SEASON:
                    full = [v for k, v in rv.items() if k.startswith('two-way')]
                    tg, cap_hit, det = 'cba', None, {'two_way_pay': full[-1] if full else None, 'note': 'two-way pay never counts on the cap (Art. VII s.4(j))'}
                src = []
                if brv is not None:
                    src.append({'source': 'Basketball-Reference', 'value': brv, 'url': t['url']})
                if ev_ is not None:
                    src.append({'source': 'ESPN', 'value': ev_, 'url': (fut.get(s) or {}).get('url') or raw['espn'][next(k for k, v in raw['espn'].items() if nba_team(v['abbr'], 'espn') == team)]['url']})
                cls = p['seasons'].get(s, {}).get('class', '')
                seasons.append({'season': s, 'team': team, 'cap_hit': 0 if two_way else cap_hit, 'cash': cash,
                                'option': nf['options'].get(s) or {'salary-pl': 'player', 'salary-tm': 'team'}.get(cls),
                                'guarantee': nf['guarantee'].get(s), 'dead_money': waived, 'two_way': two_way,
                                'verification': tg, 'marker': marker, 'sources': src, 'detail': {k: v for k, v in det.items() if v},
                                'as_of': AS_OF})
                seasons[-1].update(figure_labels(seasons[-1], ev_, brv))
                rs = SUPPORTED.get(s, {}).get(p.get('br_id') or '')
                if rs and seasons[-1]['verification'] == 'disputed':   # the rule checks support BR's figure (Adam, Nov 25)
                    seasons[-1].update({'verification': 'rule_supported', 'marker': None, 'cap_hit': rs['figure'], 'tax_figure': rs['figure'],
                                        'figure_basis': 'Basketball-Reference team list (supported by the CBA rule checks)'})
                    seasons[-1]['detail']['rule_supported'] = {'evidence': rs['evidence'], 'was': {'ESPN': ev_, 'Basketball-Reference': brv, 'gap': det.get('gap')}}
                hc = HAND.get(s, {}).get(p.get('br_id') or '')
                if hc:                      # Adam checked it by hand against a named reference: that figure is used
                    seasons[-1].update({'verification': 'hand_checked', 'marker': None, 'cap_hit': hc['figure'],
                                        'tax_figure': hc['figure'], 'figure_basis': f"hand-checked ({hc['reference']})",
                                        **({'cash': hc['cash']} if hc.get('cash') else {}),
                                        **({'option': hc['option']} if hc.get('option') else {})})
                    seasons[-1]['detail']['hand_checked'] = {**hc, 'was': {'ESPN': ev_, 'Basketball-Reference': brv,
                                                                           'tag': tg, 'gap': det.get('gap')}}
                # the nightly rule runs last: Adam's own answers (rule_supported, hand_checked) take precedence
                if seasons[-1]['verification'] == 'disputed' and s == SEASON and brv is not None and ev_ is not None:
                    auto_switch(seasons[-1], p, team, ev, ev_, brv)
            hx = hrx.get(namematch.norm(p['name'])) or hrx.get(namematch.norm(SUFFIX.sub('', p['name'])))
            check = None
            if hx and hx['starts'] and hx['years']:
                span = [plus(hx['starts'], k) for k in range(hx['years'])]
                if all(s in p['seasons'] for s in span):
                    br_sum = sum(p['seasons'][s]['amount'] for s in span)
                    ref = hx['total'] or hx['projected']
                    check = {'source': 'Hoops Rumors', 'url': hx['url'], 'years': hx['years'], 'starts': hx['starts'],
                             'reported_total': hx['total'], 'projected_total': hx['projected'], 'br_sum': br_sum,
                             'agree': bool(hx['total'] and abs(br_sum - hx['total']) <= 1000 * hx['years']),
                             'note': None if hx['total'] else 'reported as a maximum; the projected value is a projection, not compared'}
                    for srow in seasons:
                        if srow['season'] in span:
                            srow['contract_total_confirmed'] = check['agree']
            sign = next((e for e in ev if e['kind'] in ('contract', 'extension', 'rookie_scale', 'minimum', 'two_way', 'rest_of_season')), {})
            unnoted = extension_unnoted(sign, check, [r['season'] for r in seasons])
            if unnoted:
                sign = {'kind': 'extension'}          # its date is not on file
            if not seasons:                               # a BR note with no money owed: not a contract (reported separately)
                notes_only.append({'player': p['name'], 'team': team, 'nba_id': nba_id, 'events': ev, 'url': t['url']})
                continue
            converted = any(e['kind'] == 'two_way' for e in ev) and not two_way
            kind = 'dead money' if waived else 'two-way' if two_way else 'two-way converted to standard' if converted else sign.get('kind')
            cur_row = next((r for r in seasons if r['season'] == SEASON), {})
            rm = (cur_row.get('detail') or {}).get('rule_match') or []
            how_signed = next((lab for key, lab in (('rookie scale', 'rookie scale exception'), ('minimum (', 'minimum player salary exception'),
                                                    ('non-taxpayer mid-level', 'non-taxpayer mid-level (full amount)'),
                                                    ('taxpayer mid-level', 'taxpayer mid-level (full amount)'),
                                                    ('room mid-level', 'room mid-level (full amount)'), ('bi-annual', 'bi-annual exception (full amount)'))
                               if any(r.startswith(key) for r in rm)), None)
            if kind == 'extension':
                how_signed = None       # this season belongs to the contract before the extension: its amount says nothing
                #                         about how the extension was signed (Neemias Queta, Pelle Larsson...)
            how_basis = 'inferred: the salary equals that exception\'s amount to the dollar' if how_signed else None
            rep = REPORTED_SIGNING.get(p.get('br_id') or '')
            if not (rep and rep['team'] == team and sign.get('date')
                    and abs((dt.date.fromisoformat(sign['date']) - dt.date.fromisoformat(rep['signed'])).days) <= 30):
                rep = None                                # reported for another signing: not this contract
            sign_years, sign_total = sign.get('years'), sign.get('total_reported')
            if rep:
                # how it was signed, as reported: a salary can equal an exception's amount by coincidence (Sion James),
                # and a note can call a deal a minimum that is not one (Dominick Barlow: 2 years, $6,830,000)
                how_signed, how_basis = rep['how_signed'], 'reported: ' + rep['sources'][0]
                if rep.get('minimum_deal') is False and kind == 'minimum':
                    kind = rep.get('contract') or 'veteran'
                sign_years, sign_total = rep.get('years') or sign_years, rep.get('total') or sign_total
            amount_guess = False
            if kind == 'contract':
                kind = 'minimum' if how_signed == 'minimum player salary exception' else 'veteran'
                amount_guess = kind == 'minimum' and not rep
            rookie_basis = None
            if kind == 'veteran' and p.get('br_id') in first_round_all() and sign.get('date') and any(r['option'] == 'team' for r in seasons):
                rs = rookie_scale_signing(p['br_id'], sign['date'], team)
                if rs:
                    # a first-round pick's first contract, with the team holding his rights: the rookie scale, whatever
                    # the note's wording ("Signed 4-yr/$54M contract": Cameron Boozer) and however long after the draft
                    kind, rookie_basis = 'rookie_scale', rs
            if not kind:                                  # not stated: the rules pin it down only where the salary does
                kind = {'minimum player salary exception': 'minimum', 'rookie scale exception': 'rookie_scale'}.get(
                    how_signed, 'veteran (exception amount)' if how_signed else 'not stated')
                type_basis = 'inferred from the salary (CBA amount)' if how_signed else None
            else:
                type_basis = retired_basis or rookie_basis or unnoted or ('inferred from the salary (CBA amount)' if amount_guess else
                                              how_basis if rep and how_basis and how_basis.startswith('reported') else 'Basketball-Reference note')
            for r in seasons:                                     # option deadlines from the engine (Art. XII s.4, VIII s.1(a))
                if r['option'] in ('player', 'team'):
                    rookie = kind == 'rookie_scale' and r['option'] == 'team'
                    r['option_deadline'] = E.option_deadline(r['season'], 'rookie_team_option' if rookie else f"{r['option']}_option").value
            contracts.append({'player': p['name'], 'nba_id': nba_id, 'id_matched_by': how, 'br_id': p.get('br_id'),
                              'guaranteed_remaining': int(re.sub(r'[^\d]', '', p['guaranteed'])) if p.get('guaranteed') else None,
                              'how_signed': how_signed and {'value': how_signed, 'basis': how_basis},
                              'espn_id': ea['espn_id'] if ea else None, 'team': team,
                              'type': kind, 'type_basis': type_basis,
                              'date_signed': sign.get('date'), 'years': sign_years, 'total_value_reported': sign_total,
                              'sign_and_trade': bool(sign.get('sign_and_trade')), 'events': ev, 'seasons': seasons,
                              'contract_check': check})
    # ESPN players with no BR row on that team: kept as ESPN-only contracts (none dropped)
    espn_only = []
    for r in raw['espn'].values():
        team = nba_team(r['abbr'], 'espn')
        for a in r.get('athletes', []):
            if a['espn_id'] in seen_espn:
                continue
            held = trades.same_contract(a['name'], team, a['contract'].get('salary'), waiting_trades, let_go)
            if held:                                      # B624: one contract, still counted where Basketball-Reference has it
                TRADE_MOVES.append(held)
                trades.keep_espn_id(contracts, a['name'], team, a['espn_id'])
                continue
            espn_only.append(f"{a['name']} ({team})")
            # the NBA's own record of his signing first: the roster match took Drew Peterson (CHI, his first day there) for
            # Darryn Peterson, the only Peterson who had played this season (B452)
            nba_id = moves.get(slug(a['name'])) or moves.get(slug(SUFFIX.sub('', a['name']))) or matcher.find(a['name'], team)
            if not nba_id:
                unmatched.append(f"{a['name']} ({team}, ESPN {a['espn_id']})")
            sal = a['contract'].get('salary') or None
            p = {'name': a['name'], 'br_id': None}
            rv = rule_values(SEASON, p, [], picks, None)
            tg, cap_hit, cash, marker, det = tag(sal, None, rv, False)
            contracts.append({'player': a['name'], 'nba_id': nba_id, 'id_matched_by': 'season roster / NBA.com movement', 'br_id': None,
                              'espn_id': a['espn_id'], 'team': team, 'type': 'not stated', 'date_signed': None, 'years': None,
                              'total_value_reported': None, 'sign_and_trade': False, 'events': [],
                              'seasons': [{'season': SEASON, 'team': team, 'cap_hit': cap_hit, 'cash': cash, 'option': None, 'guarantee': None,
                                           'dead_money': False, 'two_way': False, 'verification': tg, 'marker': marker,
                                           'sources': [{'source': 'ESPN', 'value': sal, 'url': r['url']}] if sal else [],
                                           'detail': {k: v for k, v in det.items() if v} | {'note': 'not yet on Basketball-Reference\'s team page'},
                                           'as_of': AS_OF}]})
    split_hand_checks(contracts)
    rulings.apply(contracts, AS_OF, SEASON)
    for m in max_deals.apply(contracts, TH, SEASON):               # B448: maximums off a projected cap, trade bonuses
        print(f"maximum deals: {m['player']} ({m['team']}) {m['season']}: {m['was']:,} -> {m['now']:,} ({m['why']})")
    for m in splits.apply(contracts, TH):                           # B449: published year-by-year salaries, maximums on the newest cap
        print(f"published salaries: {m['player']} ({m['team']}) {m['season']}: {m['was']:,} -> {m['now']:,} ({m['why']})")
    for m in splits.later_seasons(contracts):
        print(f"later seasons added: {m['player']} ({m['team']}): {', '.join(m['seasons'])}")
    for m in charges.apply(contracts, AS_OF):                        # B451: waived players' charges, contracts that ended
        print(f"reported charges: {m['player']} ({m['team']}): {m['was'] or 0:,} -> {m['now']:,}")
    for m in trades.released_unmarked(contracts, SEASON, LAST_TRADE):   # B661
        TRADE_MOVES.append(m)
        print(f'released, not marked: {m}')
    for m in trades.undated(contracts, WINDOW_START):
        print(f'signing date before this deal could start, left blank: {m}')
    guessed = splits.estimated(contracts, AS_OF)
    print(f"yearly split only estimated: {len(guessed)} ({', '.join(guessed)})")
    options_rep = declined_options(contracts, raw)
    terms_rep = reported_options(contracts, raw)
    ESPN_DEAD.extend(espn_dead_money.apply(contracts))
    switch_status()
    os.makedirs(DATA, exist_ok=True)
    json.dump({'season': SEASON, 'as_of': AS_OF, 'calendar': cal_url and {'url': cal_url, 'regular_season': [s0.isoformat(), s1.isoformat()]},
               'contracts': contracts, 'notes_only': notes_only, 'espn_errors': errors, 'trade_moves': TRADE_MOVES, 'rookie_options': options_rep, 'reported_terms': terms_rep,
               'last_trades': {k: {x: v[x] for x in ('from', 'to', 'date')} for k, v in LAST_TRADE.items()}, 'unmatched_names': unmatched, 'espn_without_br_row': espn_only},
              open(os.path.join(DATA, 'contracts_current.json'), 'w'), indent=1)
    team_totals(contracts)
    report(contracts, unmatched, errors, espn_only)
    # B104 gate: one contract counted on two teams makes both payrolls wrong (NOP $256.4M, Dec 15 2026). The refresh
    # stops here: nothing is published and the Control Room's contracts-refresh light goes red.
    twice = trades.counted_twice(contracts, SEASON, LAST_TRADE)
    if twice:
        sys.exit('STOPPED: a contract counted on two teams (B104): ' + '; '.join(twice))
    old_cap = max_deals.stale(contracts, TH)
    if old_cap:
        sys.exit('STOPPED: priced off a cap the league has replaced (B448): ' + '; '.join(old_cap))


# ---- nightly rule (Adam, Nov 25 2026): ESPN lags summer moves. A 2026-27 dispute on a player with a move in this
# season's window switches to BR's figure only when BR's figure fits that move (BR's own note records it, and the
# amount is consistent with it); otherwise the row is held for a hand check. Own tag: auto_switched.
_GMOUT = gm_path.out()


def _window():
    """From the day after last season's final regular-season game (GM Savant's game log) through today."""
    import datetime as _dt
    g = json.load(open(os.path.join(_GMOUT, 'games.json')))
    prev = f'{int(SEASON[:4]) - 1}-{SEASON[2:4]}'
    last = max(d for ds in g[prev].values() for d in ds)
    return (_dt.date.fromisoformat(last) + _dt.timedelta(days=1)).isoformat(), last


WINDOW_START, PREV_LAST_GAME = _window()
_MOVES = defaultdict(list)
# B104: each player's latest trade this season (GM Savant's ledger, NBA codes), and what the build did with it
LAST_TRADE, TRADE_MOVES = {}, []
for _e in sorted(json.load(open(os.path.join(_GMOUT, 'ledger_events.json'))), key=lambda e: e['date']):
    if _e['asset'].startswith('player:') and _e['date'] >= WINDOW_START and _e['kind'] == 'trade':
        LAST_TRADE[_e['asset'][7:]] = {**_e, 'from': nba_team(_e['from'], 'br'), 'to': nba_team(_e['to'], 'br')}
for _e in json.load(open(os.path.join(_GMOUT, 'ledger_events.json'))):
    if _e['asset'].startswith('player:') and _e['date'] >= WINDOW_START and _e['kind'] in ('sign', 're-sign', 'claim', 'waive', 'release'):
        _MOVES[_e['asset'][7:]].append(_e)


def add_reported_trades(listed, on_espn, read=follow_trades.reported):
    """B624: adds to LAST_TRADE the trades ESPN and Sleeper agree on and the ledger lacks. listed: [(br_id, name, team, amount)],
    Basketball-Reference's live rows. -> the rows ESPN has on another team and no trade explains yet. A source that cannot be
    read adds nothing: the B104 gate still stops a double count."""
    ask = [x for x in listed if on_espn(x[1]) and x[2] not in on_espn(x[1]) and not (LAST_TRADE.get(x[0], {}).get('from') == x[2] and LAST_TRADE[x[0]]['to'] in on_espn(x[1]))]
    try:
        found, waiting = read([x[:3] for x in ask], on_espn)
    except Exception as e:  # noqa: BLE001
        found, waiting = {}, [f'trades not checked: {e}']
    LAST_TRADE.update(found)
    for w in waiting:
        print(f'trade waiting: {w}')
    return [x for x in ask if x[0] not in found]


def let_go(br_id):
    """His latest move on GM Savant's ledger is a waiver: a new team listing him is a new deal, not a trade still to be confirmed."""
    evs = sorted(_MOVES.get(br_id or '', []), key=lambda e: e['date'])
    return bool(evs) and evs[-1]['kind'] in ('waive', 'release')


def claim_after(br_id, waived_dates):
    """The waiver claim (GM Savant's ledger) that ended his latest waiver this offseason or season: within ten days of it,
    with no signing between, or None."""
    evs = sorted(_MOVES.get(br_id or '', []), key=lambda e: e['date'])
    for i in range(len(evs) - 1, -1, -1):
        if evs[i]['kind'] != 'claim':
            continue
        w = next((e for e in reversed(evs[:i]) if e['kind'] in ('waive', 'release')), None)
        after = [e for e in evs[i + 1:] if e['kind'] in ('waive', 'release')]
        if w and not after and (dt.date.fromisoformat(evs[i]['date']) - dt.date.fromisoformat(w['date'])).days <= 10 \
                and (not any(waived_dates) or any(d and abs((dt.date.fromisoformat(d) - dt.date.fromisoformat(w['date'])).days) <= 3 for d in waived_dates)):
            return {**evs[i], 'waived_by': w['from']}
        return None
    return None


SWITCHED, HELD, ESPN_DEAD = [], [], []          # ESPN_DEAD: figures only ESPN has that are another team's dead money
# a player whose last move on GM Savant's ledger is retiring from a team: what that team still pays him is dead money
# (Ricky Rubio, retired from CLE Jan 4, 2024; Basketball-Reference still lists $424,672 a year)
RETIRED = {}
for _e in sorted(json.load(open(os.path.join(_GMOUT, 'ledger_events.json'))), key=lambda e: e['date']):
    if _e['asset'].startswith('player:'):
        RETIRED[_e['asset'][7:]] = (_e['from'], _e['date']) if _e['kind'] == 'retired' else None


def _min_amounts():
    from cba_engine import Engine as _E
    ms = _E().T[SEASON]['minimum_scale']
    return set(ms['yos'].values()) | {v for cols in ms.get('contract_years', {}).values() for v in cols}


def br_fits(events, brv, row):
    """Does BR's figure fit the player's latest move? -> (True/False, why). BR's own note must record a move dated in
    the window; the amount must then be consistent with it."""
    recent = sorted([e for e in events if (e.get('date') or '') >= WINDOW_START and e['kind'] != 'traded'], key=lambda e: e['date'])
    if not recent:
        return False, "Basketball-Reference's notes record no move since the window opened, so its figure may be the old contract too"
    e = recent[-1]
    if e['kind'] in ('minimum', 'rest_of_season', 'two_way'):
        ok = brv in _min_amounts()
        return ok, f"BR's note: {e['kind'].replace('_', ' ')} signing on {e['date']}; its figure {'is' if ok else 'is not'} a minimum-scale amount"
    if e['kind'] == 'waived':
        return bool(row['dead_money']), f"BR's note: waived {e['date']}; the row {'is' if row['dead_money'] else 'is not'} dead money"
    if e['kind'] in ('contract', 'extension') and e.get('years') and e.get('total_reported') and e['kind'] == 'contract':
        n, avg = e['years'], e['total_reported'] / e['years']
        lo, hi = avg / (1 + 0.08 * (n - 1) / 2), avg / max(1 - 0.08 * (n - 1) / 2, 0.01)
        ok = lo - 1000 <= brv <= hi + 1000
        return ok, (f"BR's note: {n}-year, ${e['total_reported']:,} contract signed {e['date']}; a first year of ${brv:,} "
                    f"{'fits' if ok else 'does not fit'} that total under the 8% raise limit (${int(lo):,} to ${int(hi):,})")
    return False, f"BR's note: {e['kind']} on {e['date']}, which this test cannot check against the figure"


_PREV = None


def prev_figure(br_id, team, season):
    """His figure for that season in the last refresh's contracts (out/refresh_prev_contracts.json), with the record's
    signing date: what his old contract said before this season's move."""
    global _PREV
    if _PREV is None:
        f = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'out', 'refresh_prev_contracts.json')
        _PREV = {}
        if os.path.exists(f):
            for c in json.load(open(f))['contracts']:
                for s in c['seasons']:
                    _PREV[(c.get('br_id'), s['team'], s['season'])] = (s['cap_hit'], c.get('date_signed'))
    return _PREV.get((br_id, team, season))


def auto_switch(row, p, team, events, espn, brv):
    mv = _MOVES.get(p.get('br_id') or '', [])
    old = prev_figure(p.get('br_id'), team, row['season'])
    if old and old[0] is not None and abs(old[0] - brv) <= 1000 and (old[1] or '') < WINDOW_START:
        item = {'player': p['name'], 'team': team, 'espn': espn, 'br': brv,
                'move': (mv[-1]['kind'] + ' ' + mv[-1]['date']) if mv else 'none on the ledger',
                'test': f"Basketball-Reference still shows his old contract's figure ({brv:,}, signed {old[1]}): held for a hand check"}
        row['detail']['held_for_hand_check'] = {**item, 'window_start': WINDOW_START}
        HELD.append(item)
        return
    br_recent = [e for e in events if (e.get('date') or '') >= WINDOW_START and e['kind'] != 'traded']
    if not mv and not br_recent:
        return                                       # no move this season: an ordinary dispute
    ok, why = br_fits(events, brv, row)
    move = (mv[-1]['kind'] + ' ' + mv[-1]['date']) if mv else (br_recent[-1]['kind'] + ' ' + br_recent[-1]['date'])
    item = {'player': p['name'], 'team': team, 'espn': espn, 'br': brv, 'move': move, 'test': why}
    if ok:
        row.update({'verification': 'auto_switched', 'marker': None, 'cap_hit': brv, 'tax_figure': brv,
                    'figure_basis': 'Basketball-Reference team list (ESPN predates his move; BR\'s figure fits it)'})
        row['detail']['auto_switched'] = {**item, 'window_start': WINDOW_START}
        SWITCHED.append(item)
    else:
        row['detail']['held_for_hand_check'] = {**item, 'window_start': WINDOW_START}
        HELD.append(item)


REPORTED_SIGNING = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'signings_reported.json')))['signings']
SUPPORTED = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'rule_supported.json')))['seasons']
if os.environ.get('CT_NO_OVERRIDES'):           # test: what the nightly rule alone would do
    SUPPORTED = {}
HAND = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'hand_checks.json')))['seasons']
if os.environ.get('CT_NO_OVERRIDES'):
    HAND = {}


def switch_status():
    """Every auto-switch and every hold, listed in the nightly status (contracts_work/status.txt) and out/."""
    import datetime as _dt
    out = {'as_of': AS_OF, 'window_start': WINDOW_START, 'switched': SWITCHED, 'held_for_hand_check': HELD, 'espn_dead_money': ESPN_DEAD}
    json.dump(out, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'out', 'auto_switches.json'), 'w'), indent=1)
    if os.environ.get('CT_NO_OVERRIDES'):
        return
    st = os.path.expanduser('~/Basketball-Savant/contracts_work/status.txt')
    line = (f"{_dt.datetime.now().isoformat(timespec='seconds')}  m2    {len(SWITCHED)} auto-switched to BR"
            + (': ' + '; '.join(f"{x['player']} ({x['team']}) {x['espn']:,} -> {x['br']:,}" for x in SWITCHED) if SWITCHED else '')
            + f" | {len(HELD)} held for a hand check" + (': ' + '; '.join(f"{x['player']} ({x['team']})" for x in HELD) if HELD else '')
            + f" | {len(ESPN_DEAD)} ESPN-only figures equal to another team's dead money, not used"
            + (': ' + '; '.join(f"{x['player']} ({x['team']}) {x['espn']:,} = {x['owed_by']}'s" for x in ESPN_DEAD) if ESPN_DEAD else ''))
    open(st, 'a').write(line + '\n')
    print(line)


def split_hand_checks(contracts):
    """A hand check can find one listed figure is two contracts added together (Isaac 2026-27: BR's $10,449,421 = the
    $8,000,000 guaranteed when Orlando waived him + his new one-year minimum). The dead money gets its own record."""
    for c in list(contracts):
        for s in c['seasons']:
            sp = ((s['detail'].get('hand_checked') or {}).get('split'))
            if not sp:
                continue
            hc = s['detail']['hand_checked']
            contracts.append({'player': c['player'], 'nba_id': c['nba_id'], 'id_matched_by': c['id_matched_by'], 'br_id': c['br_id'],
                              'espn_id': c.get('espn_id'), 'team': s['team'], 'type': 'dead money', 'type_basis': 'hand check',
                              'date_signed': None, 'years': None, 'sign_and_trade': False, 'how_signed': None,
                              'total_value_reported': None, 'guaranteed_remaining': sp['dead_money'],
                              'events': [{'kind': 'waived', 'date': sp['waived']}], 'contract_check': None,
                              'seasons': [{'season': s['season'], 'team': s['team'], 'cap_hit': sp['dead_money'], 'cash': sp['dead_money'],
                                           'option': None, 'guarantee': 'guaranteed', 'dead_money': True, 'two_way': False,
                                           'verification': 'hand_checked', 'marker': None, 'sources': [], 'as_of': AS_OF,
                                           'figure_basis': f"hand-checked ({hc['reference']})", 'tax_figure': sp['dead_money'],
                                           'detail': {'hand_checked': {k: v for k, v in hc.items() if k != 'split'},
                                                      'note': 'the guaranteed money left when he was waived'}}]})


def figure_labels(row, espn, br):
    """Adam, Nov 25 2026: the season in progress counts ESPN's cap hit (with bonuses counted as likely, what counts
    against the aprons now); every tax bill counts the team-level list's figure (BR), what is earned by season's end.
    Both are kept, and the row says which number is which."""
    v = row['cap_hit']
    if v is None or row['two_way']:
        return {'figure_basis': None, 'tax_figure': None}
    who = [n for n, x in (('ESPN cap hit', espn), ('Basketball-Reference team list', br)) if x is not None and abs(x - v) <= 1000]
    basis = ' = '.join(who) if who else ('CBA rule' if row['verification'] in ('cba', 'rule_confirmed') else 'reported figure')
    tax = br if (row['verification'] == 'disputed' and br is not None) else v
    return {'figure_basis': basis, 'tax_figure': tax,
            **({'tax_figure_basis': 'Basketball-Reference team list (what the tax counts at season end)'} if tax != v else {})}


def team_payroll(contracts, missing=None):
    """Each team's 2026-27 Team Salary and the line it is on. A team with a listed player who has no salary is incomplete
    (Adam, Nov 29 2026): no total and no line, only what is known so far (known_salary), with the missing players named.
    `missing`: {team: entries} from complete.py (with reasons and days), which also has players no row stands for."""
    from cba_engine import Engine
    E = Engine()
    out = {}
    by = defaultdict(lambda: {'contracts': 0, 'dead_money': 0, 'players': 0, 'unverified': 0, 'missing_cap_hit': []})
    for c in contracts:
        for s in c['seasons']:
            if s['season'] != SEASON or s['two_way']:
                continue
            b = by[s['team']]
            if s['cap_hit'] is None:
                b['missing_cap_hit'].append(c['player'])
                continue
            b['dead_money' if s['dead_money'] else 'contracts'] += s['cap_hit']
            b['team_salary_team_level'] = b.get('team_salary_team_level', 0) + (s.get('tax_figure') if s.get('tax_figure') is not None else s['cap_hit'])
            b['players'] += 0 if s['dead_money'] else 1
            b['unverified'] += s['verification'] in ('reported', 'disputed')
    for team, b in sorted(by.items()):
        ts = b['contracts'] + b['dead_money']
        line = E.team_line(SEASON, ts)
        gone = (missing or {}).get(team) or [{'player': p} for p in b['missing_cap_hit']]
        if gone:
            out[team] = {'complete': False, 'team_salary': None, 'known_salary': ts, **b, 'team_salary_team_level': None,
                         'line': 'incomplete', 'floor_line': line.value, 'missing': gone, 'missing_cap_hit': [x['player'] for x in gone], 'rules': ['team_salary'], 'vs': None,
                         'note': 'Incomplete: a listed player has no salary on file, so there is no total and no cap, tax or apron line. '
                                 'known_salary is what is on file: the payroll is at least that, and floor_line is the least it can be.'}
            continue
        out[team] = {'complete': True, 'team_salary': ts, **b, 'line': line.value, 'rules': line.rules,
                     'vs': {k: ts - v for k, v in line.detail.items() if k in ('salary_cap', 'tax_level', 'first_apron', 'second_apron') and v},
                     'figures': 'team_salary = ESPN cap hits (the aprons, now); team_salary_team_level = the team-level list where the two disagree (the tax, at season end)',
                     'note': 'Team Salary here = 2026-27 cap hits plus dead money. Apron Team Salary adjustments (unlikely bonuses, incentives) are not known yet, so the apron line is placed on Team Salary.'}
    return out


def team_totals(contracts, missing=None):
    json.dump({'season': SEASON, 'as_of': AS_OF, 'teams': team_payroll(contracts, missing)},
              open(os.path.join(DATA, 'team_payroll_2026_27.json'), 'w'), indent=1)


def report(contracts, unmatched, errors, espn_only):
    c = Counter()
    for k in contracts:
        for s in k['seasons']:
            if s['season'] == SEASON:
                c[s['verification']] += 1
                c['rule:' + ('yes' if s['detail'].get('rule_match') else 'no')] += 1
    lines = [f'contracts: {len(contracts)}', f'2026-27 season rows by tag: {dict(c)}', f'ESPN wrong-year errors: {len(errors)}',
             f'unmatched names: {len(unmatched)} {unmatched}', f'ESPN players with no BR row: {len(espn_only)} {espn_only}',
             f"ESPN-only figures equal to another team's dead money (not available): {len(ESPN_DEAD)} {ESPN_DEAD}"]
    open(os.path.join(HERE, 'out', 'module2_report.txt'), 'w').write('\n'.join(lines))
    print('\n'.join(x[:600] for x in lines))


if __name__ == '__main__':
    main()
