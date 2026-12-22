"""build_thresholds.py — cba_thresholds.json, one row per season 1984-85..2026-27 (Module 1).

Every value carries a status and its source:
    published      the NBA's own release (pr.nba.com, or the original nba.com page via the Wayback Machine)
    cba_text       printed in the collective bargaining agreement (document + PDF page)
    computed       a formula written in the CBA (article + section) applied to published inputs
    did_not_exist  the line did not exist that season (with the agreement that shows it)
    not_found      it existed, but no CBA text or NBA release giving it has been found (never estimated)

Rounding. The CBA states no rounding for amounts derived from the cap. Every published exception and apron
figure equals its CBA formula rounded to the nearest $1,000 (checked in test_cba.py for every season both
exist), so computed cap-derived amounts are rounded the same way and say so. Scale tables are chained season
to season at the precision the agreement prints them: rookie scale to $100, minimum scale to $1.

No projections: no NBA release projects a future season's cap. Press reports of league memos are not used
(ground rule 7), so there are no projected rows.

    python3 build_thresholds.py      -> cba_thresholds.json (numbers + links only)
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from diskguard import guard  # noqa: E402
import releases as REL  # noqa: E402
from releases import get  # noqa: E402

OUT = os.path.join(HERE, 'cba_thresholds.json')
TABLES = os.path.join(HERE, 'out', 'cba_tables.json')
SEASONS = [f'{y}-{str(y + 1)[2:]}' for y in range(1984, 2027)]
CBA_URL = {}   # filled from cba_tables.json


def in_force(season):
    y = int(season[:4])
    return '2023' if y >= 2023 else '2017' if y >= 2017 else '2011' if y >= 2011 else '2005' if y >= 2005 \
        else '1999' if y >= 1998 else '1995' if y >= 1995 else None


def cite(cba, where, page=None):
    return {'cba': cba, 'section': where, 'pdf_page': page, 'url': CBA_URL.get(cba)}


def rnd(x, to):
    return int(round(x / to) * to)


# ---------------- NBA releases: one targeted pattern per figure, read from the page text ----------------
def release_text(season):
    url, kind = REL.SOURCES[season]
    c, b = get(url, offline=True)
    assert c == 200, f'release for {season} not cached: {url}'
    return url, kind, REL.text_of(b).replace('\u2011', '-').replace('\u2013', '-')   # 2024-25 release: non-breaking hyphen


M = r'\$\s?([\d,]+(?:\.\d+)?)\s*(million)?'


def amount(m, i=1):
    v = float(m.group(i).replace(',', ''))
    return int(round(v * 1e6)) if (m.group(i + 1) or v < 1000) else int(v)


def grab(text, pattern):
    m = re.search(pattern + r'[^$]{0,120}?' + M, text, re.I)
    return amount(m, m.re.groups - 1) if m else None


PATTERNS = {
    'salary_cap': [r'Salary Cap for (?:the )?(?:{s}|[\d-]+ season)[^$]{{0,40}}(?:set at|will be|is|jumps to)', r'salary cap for the {s} season',
                   r'the Salary Cap will be'],
    'tax_level': [r'(?<!previous )tax level for the {s} season', r'Tax Level for the {s} season', r'Tax Level will be'],
    'minimum_team_salary': [r'minimum team salary[^.$]{{0,60}}(?:is|will be)', r'team minimum salary has been set at',
                            r'Minimum Team Salary is'],
    'first_apron': [r'First Apron Level'],
    'second_apron': [r'Second Apron Level'],
    'mle_non_taxpayer': [r'non-taxpayer mid-level'],
    'mle_taxpayer': [r'(?<!non-)taxpayer mid-level'],
    'mle_room': [r'mid-level for a team with room under the salary cap (?:is|will be)'],
    'mle': [r'mid-level exception (?:is|will be)'],
}


def from_release(season):
    """{field: (value, url, kind)} for the season's own release."""
    if season not in REL.SOURCES:
        return {}
    url, kind, t = release_text(season)
    if kind == 'release_states_prior':     # 2011-12: the 2012-13 release says cap and tax were unchanged
        assert re.search(r'unchanged from 2011-12', t), 'expected "unchanged from 2011-12" in the 2012-13 release'
        nxt = from_release('2012-13')
        return {k: (v[0], url, 'NBA release (states the figure was unchanged from 2011-12)')
                for k, v in nxt.items() if k in ('salary_cap', 'tax_level')}
    s_long = season.replace('-', '-(?:20)?') if season != '1999-00' else '1999-2000'
    out = {}
    for f, pats in PATTERNS.items():
        for p in pats:
            v = grab(t, p.format(s=s_long))
            if v:
                out[f] = (v, url, {'release': 'NBA release', 'ap_on_nba_com': 'AP story on nba.com (not an NBA release)'}[kind])
                break
    if season == '2001-02':                # interim figure only; the final cap comes from the 2002-03 release
        out.pop('salary_cap', None)
    return out


def prior_season_statements():
    """Figures a release states for an earlier season: {season: {field: (value, url, note)}}."""
    out = {}

    def put(s, f, v, url, note):
        out.setdefault(s, {})[f] = (v, url, note)
    # 2002-03 release: its own cap, last season's final cap, and "No Tax for 2001-02".
    url, _, t = release_text('2002-03')
    m = re.search(r'Salary cap set at \$([\d.]+) million for 2002-03', t)
    put('2002-03', 'salary_cap', int(round(float(m.group(1)) * 1e6)), url, 'NBA release')
    m = re.search(r'Last season, the salary cap was \$([\d.]+) million', t)
    put('2001-02', 'salary_cap', int(round(float(m.group(1)) * 1e6)), url, 'NBA release (states the prior season\'s final cap; an interim $35,956,000 was announced July 2001)')
    assert 'No Tax for 2001-02 Season' in t
    put('2001-02', 'tax_collected', False, url, 'NBA release: "No Tax for 2001-02 Season"')
    # The 2000-01 release's history table: every cap since 1984-85 (to $0.1 million).
    url, _, t = release_text('2000-01')
    tab = t[t.find('NBA Salary Cap Year'):]
    for a, b, v in re.findall(r'(\d{4})-(\d{2,4}) \$([\d.]+) million', tab):
        put(f'{a}-{b[-2:]}', 'salary_cap', int(round(float(v) * 1e6)), url, 'NBA release, history table (to $0.1 million)')
    # 2003-04 release: last season's tax line; mid-level and $1 Million Exception since 1998-99.
    url, _, t = release_text('2003-04')
    m = re.search(r'For last season, a tax will be collected from teams equal to the amount by which their payrolls exceeded \$([\d.]+) million', t)
    put('2002-03', 'tax_level', int(round(float(m.group(1)) * 1e6)), url, 'NBA release (states the prior season; to $0.1 million)')
    put('2002-03', 'tax_collected', True, url, 'NBA release: "a tax will be collected"')
    for key, field in (('Mid-Level Exception since', 'mle'), ('$1 Million Exception increases', 'bae')):
        seg = t[t.find(key):][:600]
        for a, b, v in re.findall(r'(\d{4})-(\d{2,4}): \$([\d.]+) million', seg):
            put(f'{a}-{b[-2:]}', field, int(round(float(v) * 1e6)), url, 'NBA release, history list')
    # 2004-05 release: 2003-04 tax line; the 2004-05 mid-level from its list (to $0.1 million).
    url, _, t = release_text('2004-05')
    m = re.search(r'2004-05: \$([\d.]+) million', t[t.find('mid-level exception since'):])
    put('2004-05', 'mle', int(round(float(m.group(1)) * 1e6)), url, 'NBA release, history list (to $0.1 million)')
    m = re.search(r'For the 2003-04 season, a tax will be collected from teams equal to the amount by which their payrolls exceeded \$([\d.]+) million', t)
    put('2003-04', 'tax_level', int(round(float(m.group(1)) * 1e6)), url, 'NBA release (states the prior season; to $0.1 million)')
    put('2003-04', 'tax_collected', True, url, 'NBA release: "a tax will be collected"')
    # 2007-08 release: 2006-07 cap, tax and mid-level.
    url, _, t = release_text('2007-08')
    m = re.search(r'For the 2006-07 season, the Salary Cap was set at \$([\d.]+) million, the tax level was \$([\d.]+) million and the mid-level exception was \$([\d.]+) million', t)
    for f, g in (('salary_cap', 1), ('tax_level', 2), ('mle', 3)):
        put('2006-07', f, int(round(float(m.group(g)) * 1e6)), url, 'NBA release (states the prior season)')
    return out


# ---------------- scales ----------------
def scales(tables, caps):
    """Rookie and minimum scales for every season, printed or computed by the CBA's indexing rule."""
    rook, mins = {}, {}
    for k, v in tables['rookie'].items():
        if not k.endswith('baseline'):
            rook[k] = {'picks': {int(p): x for p, x in v['picks'].items()}, 'status': 'cba_text',
                       'source': cite(v['cba'], 'Exhibit B (Rookie Scale)', v['pdf_page']) | ({'transcription': v['transcription'], 'rows_checked_against_scan': v['rows_checked_against_scan']} if v.get('transcription') else {})}
    for k, v in tables['minimum'].items():
        if not k.endswith('baseline'):
            mins[k] = {'yos': {int(y): a for y, a in v['yos'].items()}, 'status': 'cba_text', 'source': cite(v['cba'], 'Exhibit C (Minimum Annual Salary Scale)', v['pdf_page'])}
            if v.get('contract_years'):
                mins[k]['contract_years'] = {int(y): a for y, a in v['contract_years'].items()}

    def grow(prev, s0, s1, to, extra=1.0):
        r = caps[s1] / caps[s0]
        return {p: [rnd(a * r * extra, to) for a in x[:3]] + x[3:] for p, x in prev.items()}

    # 2017 CBA: 2018-19 and 2019-20 = Exhibit B-2 baseline grown with the cap, then +30% / +45% (Art. VIII s.4);
    # 2020-21..2022-23 = prior scale x cap growth (Art. I s.1, "Rookie Scale Amounts").
    b = tables['rookie']['2017-18 baseline']
    base = {int(p): x for p, x in b['picks'].items()}
    for s0, s1, bump in (('2017-18', '2018-19', 1.30), ('2018-19', '2019-20', 1.45)):
        if s0 in caps and s1 in caps:
            base = grow(base, s0, s1, 100)
            # "the foregoing 45% increase ... for the 2019-20 Salary Cap Year would be applied in both the 2018-19 and
            # 2019-20 Rookie Salary Scales" (p.292): the 2018-19 scale's years 2-3 (paid 2019-20 on) take +45%
            bumps = [1.30, 1.45, 1.45] if s1 == '2018-19' else [bump] * 3
            rook[s1] = {'picks': {p: [rnd(a * k, 100) for a, k in zip(x[:3], bumps)] + x[3:] for p, x in base.items()}, 'status': 'computed',
                        'source': cite('2017', 'Art. VIII s.4: Exhibit B-2 baseline x cap growth, then +30% (2018-19) / +45% (2019-20 on)' if s1 == '2018-19' else f'Art. VIII s.4: Exhibit B-2 baseline x cap growth, then +{round((bump - 1) * 100)}%', b['pdf_page']),
                        'precision': 100}
    for s0, s1 in (('2019-20', '2020-21'), ('2020-21', '2021-22'), ('2021-22', '2022-23')):
        rook[s1] = {'picks': grow(rook[s0]['picks'], s0, s1, 100), 'status': 'computed', 'precision': 100,
                    'source': cite('2017', 'Art. I s.1 "Rookie Scale Amounts" (iii): prior scale x cap growth')}
    # 2023 CBA: 2023-24 = Exhibit B baseline x (2023-24 cap / 2022-23 cap); then prior x cap growth (Art. I s.1(iii)).
    b = tables['rookie']['2023 baseline']
    prev, s0 = {int(p): x for p, x in b['picks'].items()}, '2022-23'
    for y in range(2023, 2027):
        s1 = f'{y}-{str(y + 1)[2:]}'
        prev = grow(prev, s0, s1, 100)
        rook[s1] = {'picks': prev, 'status': 'computed', 'precision': 100,
                    'source': cite('2023', 'Art. I s.1(iii) "Rookie Scale Amounts": Exhibit B baseline, then prior scale x cap growth', b['pdf_page'])}
        s0 = s1
    # Minimum scale: 2017 CBA Art. II s.6(a) and 2023 CBA Art. I s.1(jj): prior scale x cap growth.
    def mgrow(prev, s0, s1):
        r = caps[s1] / caps[s0]
        return {y: rnd(a * r, 1) for y, a in prev.items()}

    def ygrow(prev, s0, s1):                  # the Year 1..5 columns grow with the same cap factor
        r = caps[s1] / caps[s0]
        return {y: [rnd(a * r, 1) for a in xs] for y, xs in prev.items()}
    for y in range(2018, 2023):
        s0, s1 = f'{y - 1}-{str(y)[2:]}', f'{y}-{str(y + 1)[2:]}'
        mins[s1] = {'yos': mgrow(mins[s0]['yos'], s0, s1), 'status': 'computed', 'precision': 1,
                    'source': cite('2017', 'Art. II s.6(a): prior scale x cap growth')}
        if mins[s0].get('contract_years'):
            mins[s1]['contract_years'] = ygrow(mins[s0]['contract_years'], s0, s1)
    m = tables['minimum']['2023 baseline']
    prev, s0 = {int(y): a for y, a in m['yos'].items()}, '2022-23'
    yrs = {int(y): a for y, a in m['contract_years'].items()}
    for y in range(2023, 2027):
        s1 = f'{y}-{str(y + 1)[2:]}'
        prev, yrs = mgrow(prev, s0, s1), ygrow(yrs, s0, s1)
        mins[s1] = {'yos': prev, 'contract_years': yrs, 'status': 'computed', 'precision': 1,
                    'source': cite('2023', 'Art. I s.1(jj): Exhibit C baseline (Year 1-5 columns), then prior scale x cap growth', m['pdf_page'])}
        s0 = s1
    for s, a in (('1995-96', 225000), ('1996-97', 247500)):          # one figure, no years-of-service scale
        mins[s] = {'yos': {y: a for y in range(11)}, 'status': 'cba_text', 'source': cite('1995', 'Art. II s.6 Minimum Annual Salary'),
                   'note': 'single minimum for every player; no years-of-service scale in the 1995 CBA'}
    return rook, mins


# ---------------- assembly ----------------
# The 2005 CBA states the 2005-06 amounts itself (Module 6, Nov 25 2026: no NBA release was found for that season;
# the archived nba.com pages timed out).
CBA_TEXT_AMOUNTS = {
    ('2005-06', 'salary_cap'): (49_500_000, 'Art. VII s.2(a)', 134, 'the Charlotte Bobcats: $37.125 million'),
    ('2005-06', 'minimum_team_salary'): (37_125_000, 'Art. VII s.2(b)', 135, 'the Charlotte Bobcats: $27.844 million'),
    ('2005-06', 'tax_level'): (61_700_000, 'Art. VII s.12 (Tax Level definition, (vii))', 214, None),
}


def val(v, status, source, **kw):
    return {'value': v, 'status': status, 'source': source, **kw}


def main():
    guard('build_thresholds.py')
    tables = json.load(open(TABLES))
    CBA_URL.update(tables['docs'])
    own = {s: from_release(s) for s in SEASONS}
    prior = prior_season_statements()
    rows = {s: {'cba_in_force': in_force(s)} for s in SEASONS}

    def published(s, f):
        if (s, f) in CBA_TEXT_AMOUNTS:                 # amounts an agreement states itself (no NBA release found)
            v, where, page, note = CBA_TEXT_AMOUNTS[(s, f)]
            return val(v, 'cba_text', cite('2005', where, page), note=note)
        if f in own[s]:
            v, url, note = own[s][f]
            return val(v, 'published', {'url': url, 'kind': note})
        if f in prior.get(s, {}):
            v, url, note = prior[s][f]
            return val(v, 'published', {'url': url, 'kind': note})
        return None

    caps = {}
    for s in SEASONS:
        r = rows[s]
        r['salary_cap'] = published(s, 'salary_cap') or val(None, 'not_found', None)
        if r['salary_cap']['value']:
            caps[s] = r['salary_cap']['value']
    rook, mins = scales(tables, caps)
    for s in SEASONS:
        r, y, cba, cap = rows[s], int(s[:4]), in_force(s), caps.get(s)
        # Tax level: first provided by the 1999 CBA, from 2001-02 (Art. VII s.12(a)), and then only if the league's
        # Overage exceeded 10% (s.12(g)); none in the 1995 CBA.
        if y < 2001:
            r['tax_level'] = val(None, 'did_not_exist', cite('1999', 'Art. VII s.12(a): escrow and tax take effect beginning with 2001-02'),
                                 note=None if y >= 1995 else 'earlier agreements (1983, 1988) not found; the 1995 CBA has no tax')
        else:
            r['tax_level'] = published(s, 'tax_level') or val(None, 'not_found', None)
        if 2001 <= y <= 2004:
            r['tax_condition'] = val('tax owed only if the league Overage exceeded 10% of Total Salaries and Benefits', 'cba_text',
                                     cite('1999', 'Art. VII s.12(g)(1)'))
            tc = prior.get(s, {}).get('tax_collected')
            r['tax_collected'] = val(tc[0], 'published', {'url': tc[1], 'kind': tc[2]}) if tc else val(None, 'not_found', None)
        # Minimum team salary.
        r['minimum_team_salary'] = published(s, 'minimum_team_salary') or mts(s, y, cba, cap)
        # Aprons.
        tax = r['tax_level'].get('value')
        if y < 2011:
            r['first_apron'] = val(None, 'did_not_exist', cite('2011', 'first hard-cap line: Tax Level plus $4 million, Art. VII s.6(d)(1), 6(e)(1)'))
        elif y < 2017:
            r['first_apron'] = val(tax + 4_000_000 if tax else None, 'computed' if tax else 'not_found',
                                   cite('2011', 'Art. VII s.6(d)(1), 6(e)(1): Tax Level plus $4 million'), label='Tax Level plus $4 million (the "apron")')
        elif y < 2023:
            amt = 6_000_000
            for yy in range(2018, y + 1):            # Tax Apron Amount grows by half the cap's percentage change
                s0, s1 = f'{yy - 1}-{str(yy)[2:]}', f'{yy}-{str(yy + 1)[2:]}'
                amt = amt * (1 + 0.5 * (caps[s1] / caps[s0] - 1))
            r['first_apron'] = val(rnd(tax + amt, 1000) if tax else None, 'computed',
                                   cite('2017', 'Art. VII s.6(m)(3): Tax Level plus the Tax Apron Amount ($6 million in 2017-18, then +half the cap growth)'),
                                   rounding='nearest $1,000', tax_apron_amount=round(amt))
        else:
            r['first_apron'] = published(s, 'first_apron') or val(None, 'not_found', None)
        r['second_apron'] = (published(s, 'second_apron') or val(None, 'not_found', None)) if y >= 2023 else \
            val(None, 'did_not_exist', cite('2023', 'Art. VII s.2(a)(4)(iii)(B): Second Apron Level, first set for 2023-24'))
        # Mid-level exceptions.
        if y < 1998:
            r['mle'] = val(None, 'did_not_exist' if y >= 1995 else 'not_found', cite('1999', 'Mid-Level Exception first listed for 1998-99 (NBA 2003-04 release)') if y >= 1995 else None)
        elif y < 2011:
            r['mle'] = published(s, 'mle') or val(None, 'not_found', None)
        else:
            for f, pct, sec in (('mle_non_taxpayer', 0.0912, 's.6(e)(1): 9.12%'), ('mle_taxpayer', None, 's.6(f)(1)'), ('mle_room', 0.05678, 's.6(g)(1): 5.678%')):
                p = published(s, f)
                if not p and s == '2011-12':
                    p = val({'mle_non_taxpayer': 5_000_000, 'mle_taxpayer': 3_000_000, 'mle_room': 2_500_000}[f], 'cba_text',
                            cite('2011', {'mle_non_taxpayer': 'Art. VII s.6(e)(1)', 'mle_taxpayer': 'Art. VII s.6(f)(1)', 'mle_room': 'Art. VII s.6(g)(1)'}[f]))
                if not p and cba == '2017' and cap:
                    prev = f'{y - 1}-{str(y)[2:]}'
                    pv = rows[prev][f]['value']
                    p = val(rnd(pv * cap / caps[prev], 1000), 'computed',
                            cite('2017', {'mle_non_taxpayer': 'Art. VII s.6(e)(1)', 'mle_taxpayer': 'Art. VII s.6(f)(1)', 'mle_room': 'Art. VII s.6(g)(1)'}[f] + ': prior season x cap growth'),
                            rounding='nearest $1,000')
                if not p and cba == '2023' and cap:
                    v = rnd(cap * pct, 1000) if pct else rnd(5e6 * cap / caps['2023-24'], 1000)
                    p = val(v, 'computed', cite('2023', f'Art. VII {sec} of the Salary Cap' if pct else 'Art. VII s.6(f)(1): $5 million x cap / 2023-24 cap'), rounding='nearest $1,000')
                r[f] = p or val(None, 'not_found', None)
        # Bi-annual exception.
        r['bae'] = bae(s, y, cap, caps, prior)
        # Maximum salary tiers (the floor that a player's 105%-of-prior-salary can exceed is player-specific).
        r['max_salary'] = max_salary(s, y, cba, cap)
        # Scales.
        r['rookie_scale'] = rook.get(s) or (val(None, 'did_not_exist', cite('1995', 'Art. VIII: rookie scale applies beginning with the 1995 Draft')) if y < 1995 else val(None, 'not_found', None))
        r['minimum_scale'] = mins.get(s) or val(None, 'not_found', None,
                                                note='1997-98: the 1995 CBA sets it as the prior minimum x the greater of 1.10 or BRI growth (Art. II s.6); the BRI figure is not in the text' if s == '1997-98' else None)
        # Two-way salary.
        if y < 2017:
            r['two_way_salary'] = val(None, 'did_not_exist', cite('2017', 'Art. II s.11: Two-Way Contracts first provided for in the 2017 CBA'))
        elif cba == '2023':
            r['two_way_salary'] = val(rnd(0.5 * mins[s]['yos'][0], 1), 'computed', cite('2023', 'Art. II s.11: 50% of the zero-years Minimum Annual Salary (full season)'))
        else:
            nbadl = {2017: 75000, 2018: 77250, 2019: 79568, 2020: 81955, 2021: 84414, 2022: 86946}[y]
            r['two_way_salary'] = val({'g_league_annual': nbadl, 'nba_days': 'zero-years minimum, prorated for each day with the NBA team'},
                                      'cba_text', cite('2017', 'Art. II s.11: Two-Way Annual NBADL Salary table, plus NBA days at the minimum'),
                                      note='no single figure: pay depends on days with the NBA team')
        # Trade allowance, tax brackets.
        if cba == '2023' and cap:
            r['expanded_tpe_allowance'] = val(rnd(7.5e6 * cap / caps['2023-24'], 1000), 'computed',
                                              cite('2023', 'Art. VII s.6(j)(1)(iv)(B): $7.5 million x cap / 2023-24 cap'),
                                              exact=round(7.5e6 * cap / caps['2023-24']), rounding='nearest $1,000')
            r['tax_bracket_amount'] = val(rnd(5e6 * cap / caps['2023-24'], 1000), 'computed', cite('2023', 'Art. VII s.2(d)(1)(ii): $5 million x cap / 2023-24 cap'),
                                          exact=round(5e6 * cap / caps['2023-24']), rounding='nearest $1,000')
    reported_crosscheck(rows)
    out = {'meta': {
        'built_from': 'NBA releases (releases.py) and the 1995-2023 CBAs (cba_tables.py)',
        'statuses': ['published', 'reported', 'cba_text', 'computed', 'did_not_exist', 'not_found'],
        'reported': 'Hoops Rumors reporting the NBA announcement (reported_sources.json). A computed value it matches is tagged reported, formula kept; a published value it matches gets the link as also_reported',
        'methodology_line': 'Published figures always win; values computed from a CBA formula can differ slightly from the league\'s own.',
        'rounding': ('cap-derived amounts to the nearest $1,000. Measured against 2023-24 to 2026-27: the exceptions match '
                     'their published figures exactly; tax level, minimum team salary and aprons computed this way can be '
                     '$1,000 off (the league uses the unrounded cap), and the 2023-24 tax level is $28,000 above 121.5% of '
                     'the published cap. Published figures always win. Rookie scale to $100; minimum scale to $1.'),
        'projections': 'none: no NBA release projects a future season',
        'cba_documents': tables['docs'], 'cba_publishers': tables['publisher'], 'superseded_tables': tables['not_in_force']},
        'seasons': rows}
    json.dump(out, open(OUT, 'w'), indent=1, sort_keys=False)
    summary(rows)


def mts(s, y, cba, cap):
    """Minimum Team Salary where no release states it, from the agreement's own rule."""
    if s == '2011-12':
        return val(46_435_000, 'cba_text', cite('2011', 'Art. VII s.2(b)(1): $46.435 million for 2011-12'))
    pct, sec = {'2005': (0.75, 'Art. VII s.2(b)(1): 75%'), '2017': (0.90, 'Art. VII s.2(b)(1): 90%'),
                '2023': (0.90, 'Art. VII s.2(a)(4)(i): 90%')}.get(cba, (None, None))
    if cba == '2011':
        pct, sec = (0.85, 'Art. VII s.2(b)(1): 85% for 2012-13') if s == '2012-13' else (0.90, 'Art. VII s.2(b)(1): 90% after 2012-13')
    if pct and cap:
        return val(rnd(cap * pct, 1000), 'computed', cite(cba, sec + ' of the Salary Cap'), rounding='nearest $1,000')
    return val(None, 'not_found', None)


def reported_crosscheck(rows):
    rep = json.load(open(os.path.join(HERE, 'reported_sources.json')))['seasons']
    mism = []
    for s, x in rep.items():
        for f, v in x['fields'].items():
            cur = rows[s].get(f)
            src = {'url': x['url'], 'kind': 'Hoops Rumors, reporting the NBA announcement'}
            if not cur:
                continue
            if cur.get('value') != v:
                mism.append((s, f, cur.get('value'), v))
                cur['reported_mismatch'] = {'value': v, **src}
            elif cur['status'] == 'computed':
                cur.update(status='reported', formula=cur['source'], source=src)
            elif cur['status'] in ('published', 'cba_text'):
                cur['also_reported'] = src
    print('Hoops Rumors cross-check mismatches:', mism or 'none')


def bae(s, y, cap, caps, prior):
    if 1995 <= y <= 1997:
        return val(1_000_000, 'cba_text', cite('1995', 'Art. VII s.6(d): "$1 Million Exception", up to $1 million'), label='"$1 Million Exception"')
    if y < 1995:
        return val(None, 'not_found', None, note='earlier agreements (1983, 1988) not found')
    if s == '2004-05':
        return val(1_600_000, 'cba_text', cite('1999', 'Art. VII s.6(d)(1)(vii): $1.6 million for 2004-05 (the extension year)'), label='"$1 Million Exception"')
    if s in prior and 'bae' in prior[s]:
        v, url, note = prior[s]['bae']
        return val(v, 'published', {'url': url, 'kind': note}, label='"$1 Million Exception"')
    t05 = {'2005-06': 1.67, '2006-07': 1.75, '2007-08': 1.83, '2008-09': 1.91, '2009-10': 1.99, '2010-11': 2.08}
    t11 = {'2011-12': 1.900, '2012-13': 1.957, '2013-14': 2.016, '2014-15': 2.077, '2015-16': 2.139, '2016-17': 2.203}
    if s in t05:
        return val(int(round(t05[s] * 1e6)), 'cba_text', cite('2005', 'Art. VII s.6(d)(1)'))
    if s in t11:
        return val(int(round(t11[s] * 1e6)), 'cba_text', cite('2011', 'Art. VII s.6(d)(1)'))
    if 2017 <= y < 2023:
        v = 3.29e6
        for yy in range(2018, y + 1):
            v *= caps[f'{yy}-{str(yy + 1)[2:]}'] / caps[f'{yy - 1}-{str(yy)[2:]}']
        return val(rnd(v, 1000), 'cba_text' if y == 2017 else 'computed',
                   cite('2017', 'Art. VII s.6(d)(1): $3.290 million in 2017-18, then x cap growth'), rounding='nearest $1,000')
    if y >= 2023 and cap:
        return val(rnd(cap * 0.0332, 1000), 'computed', cite('2023', 'Art. VII s.6(d)(1): 3.32% of the Salary Cap'), rounding='nearest $1,000')
    return val(None, 'not_found', None)


# The maximums themselves. From 2005-06 to 2016-17 they were worked out on a smaller cap than the one the league
# published (48.04% of projected basketball income, not 49.5 to 51%; the 2011 agreement kept a separate figure), so 25/30/35%
# of the published cap overstates them by 3 to 12 percent (B427). 2000-01 also differs from the published cap's percentages.
MAX_PUBLISHED = {
    '2000-01': (9_658_000, 11_589_000, 14_000_000), '2005-06': (12_000_000, 14_400_000, 16_800_000),
    '2006-07': (12_455_000, 14_946_000, 17_437_000), '2007-08': (13_041_250, 15_649_500, 18_257_750),
    '2008-09': (13_758_000, 16_509_600, 19_261_200), '2009-10': (13_520_500, 16_224_600, 18_928_700),
    '2010-11': (13_603_750, 16_324_500, 19_045_250), '2011-12': (12_922_194, 15_506_632, 18_091_071),
    '2012-13': (13_668_750, 16_402_500, 19_136_250), '2013-14': (13_701_250, 16_441_500, 19_181_750),
    '2014-15': (14_746_000, 17_695_200, 20_644_400), '2015-16': (16_407_500, 19_689_000, 22_970_500),
    '2016-17': (22_116_750, 26_540_100, 30_963_450)}
MAX_URL = 'https://basketball.realgm.com/nba/info/salary_cap'


def max_salary(s, y, cba, cap):
    if s in MAX_PUBLISHED:
        a, b, c = MAX_PUBLISHED[s]
        also = '; the same figures in the Salary Cap FAQ (cbafaq.com/salarycap05.htm)' if '2005-06' <= s <= '2010-11' else ''
        return val({'0-6': a, '7-9': b, '10+': c}, 'reported', {'url': MAX_URL, 'kind': 'RealGM salary cap history' + also},
                   higher_tiers={'5th_year_30pct': b} if cba == '2011' else None,
                   note='worked out on a different cap figure from the published Salary Cap; a player can exceed his tier at 105% of '
                        'his prior salary (player-specific; in cba_engine)')
    if y < 1998:
        return val(None, 'did_not_exist' if y >= 1995 else 'not_found',
                   cite('1999', 'Art. II s.7: maximum salary first provided for in the 1999 CBA') if y >= 1995 else None,
                   note=None if y >= 1995 else 'the 1995 CBA has no maximum; earlier agreements not found')
    if not cap:
        return val(None, 'not_found', None, note='needs the season\'s Salary Cap')
    floors = {'0-6': 9e6, '7-9': 11e6, '10+': 14e6} if cba in ('1999', '2005') else {'0-6': 0, '7-9': 0, '10+': 0}
    tiers = {k: int(max(round(cap * p), floors[k])) for k, p in (('0-6', 0.25), ('7-9', 0.30), ('10+', 0.35))}
    higher = {}
    if cba in ('2011', '2017', '2023'):
        higher['5th_year_30pct'] = round(cap * 0.30)
    if cba in ('2017', '2023'):
        higher['designated_veteran_35pct'] = round(cap * 0.35)
    sec = 'Art. II s.7(a): greater of 25/30/35% of the cap, 105% of prior salary, or $9/$11/$14 million' if cba in ('1999', '2005') \
        else 'Art. II s.7(a): greater of 25/30/35% of the cap or 105% of prior salary'
    return val(tiers, 'computed', cite(cba, sec), higher_tiers=higher or None,
               note='a player can exceed his tier at 105% of his prior salary (player-specific; in cba_engine)')


def summary(rows):
    from collections import Counter
    c = Counter()
    for s, r in rows.items():
        for f, v in r.items():
            if isinstance(v, dict) and 'status' in v:
                c[(f, v['status'])] += 1
    fields = sorted({f for f, _ in c})
    for f in fields:
        print(f'{f:24}', {st: c[(f, st)] for st in ('published', 'reported', 'cba_text', 'computed', 'did_not_exist', 'not_found') if c[(f, st)]})


if __name__ == '__main__':
    main()
