"""gm_feed.py — Module 6, Phase A: what the Contract tab hands NBA GM Savant beyond Module 3's files (light: seconds).

Reads only this pipeline's outputs (data/, cba_thresholds.json) and writes data/gm_feed/:
  apron_status.json     every team-season's cap line in GM Savant's five values (salary_slots.APRON_STATUS), with the
                        page's own label. 2011-12 to 2022-23 had one apron: shown "over the apron", kept internally
                        as the first-apron status, with a note (Adam, Nov 25 2026).
  control.json.gz       years of control: seasons under contract (Module 3's years_of_control), whether the team could
                        then hold him as a restricted free agent (CBA text by era; only "eligible": whether it made
                        the qualifying offer is not on file), and whether every season it spans has complete salary
                        coverage. Control is "not available" only where the season after it shows him on the
                        team with no salary on file (Adam, Nov 25); there GM Savant keeps today's rule, labelled.
  cap_outlook.json      each team's next three seasons: commitments (options apart), dead money, the cap, tax and
                        apron lines (set, projected with its source, or not set), cap space and status. Cap holds are
                        not modelled (full cap sheets come later).
  coverage.json         which team-seasons have complete salary coverage.

    python3 gm_feed.py
"""
import datetime as dt
import gzip
import json
import os
import shutil
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, 'data')
OUT = os.path.join(DATA, 'gm_feed')
sys.path.insert(0, HERE)
from cba_rules import RULES  # noqa: E402

TH = json.load(open(os.path.join(HERE, 'cba_thresholds.json')))['seasons']
PAY = json.load(open(os.path.join(DATA, 'team_payroll_history.json')))['teams']
TEAMS27 = json.load(open(os.path.join(DATA, 'team_payroll_2026_27.json')))['teams']
PROJ = json.load(open(os.path.join(DATA, 'cap_projections.json')))['seasons']
CUR = json.load(open(os.path.join(DATA, 'contracts_current.json')))
YOC = json.load(gzip.open(os.path.join(DATA, 'years_of_control.json.gz')))
SEASON = '2026-27'
import sys as _sys  # noqa: E402
_sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gm_path  # noqa: E402
GM_OUT = gm_path.out()
LAST_DONE = '2025-26'
FIRST = '1979-80'          # GM Savant's first season
RAISES_FROM = '1999-00'    # a salary jump marks a new contract from here (cba_rules raises_1999)


def nxt(s, k=1):
    y = int(s[:4]) + k
    return f'{y}-{str(y + 1)[2:]}'


def cite(ids):
    return [{'rule': i, 'cba': RULES[i]['cba'], 'section': RULES[i]['section'], 'page': RULES[i]['page']} for i in ids]


def thr(s, f):
    return ((TH.get(s) or {}).get(f) or {}).get('value')


# ------------------------------------------------------------------ 1. apron status
APRON_ONE = 'the CBA then had one apron; it is kept as the first-apron status'
MAP = {'under the cap': ('under the cap', 'under the cap'), 'over the cap': ('over the cap', 'over the cap'),
       'taxpayer': ('over the tax', 'over the tax'), 'first apron': ('over the first apron', 'over the first apron'),
       'second apron': ('over the second apron', 'over the second apron')}


def apron_status():
    out = {}
    for k, v in PAY.items():
        line = v.get('line')
        if line == 'apron':
            st, label, note = 'over the first apron', 'over the apron', APRON_ONE
        elif line in MAP:
            (st, label), note = MAP[line], None
        else:
            st, label, note = None, None, 'no cap line: the season\'s thresholds are not on file'
        out[k] = {'apron_status': st, 'label': label, 'note': note, 'line': line, 'coverage': v.get('coverage')}
    return out


# ------------------------------------------------------------------ 2. coverage and control
def coverage():
    return {k: v.get('coverage') == 'complete' for k, v in PAY.items()}


def rfa_rules(end):
    """The restricted-free-agency rules in force for a contract ending after season `end`."""
    y = int(end[:4])
    if y >= 2023:
        return 'rfa_rookie_2023', 'rfa_three_years_2023'
    if y >= 2005:
        return 'rfa_2005', 'rfa_2005'          # the same text in the 2011 (p.256) and 2017 (pp.310, 312) agreements
    if y >= 1999:
        return 'rfa_1999', 'rfa_1999'
    return None, None                           # not found in the 1995 text


def max_term(s):
    """The longest contract any agreement in force for a signing in season s allows, counted from the signing season
    (Art. IX s.1-2 of each), with its rules; None before 1995-96 (we hold no earlier text; Magic Johnson's 1981 Lakers
    contract ran 25 years). A season two agreements could govern takes the longer: 7 through 2005-06, 6 after."""
    y = int(s[:4])
    if y < 1995:
        return None, []
    if y <= 2005:
        return 7, ['max_term_1995', 'max_term_1999'] if y < 2005 else ['max_term_1999', 'max_term_2005']
    return 6, ['max_term_2005', 'max_term_2011', 'max_term_2017', 'max_term_2023']


def control(T):
    """T: build_tab, for years of service (yos_seasons) and each first-round pick's rookie deal (rookie_deal)."""
    rookie_end = {}
    for b in T.FIRST_PICK:
        hist = sorted({(r['season'], r['team']): r for r in T.HIST_BY.get(b, []) if r['cap_hit']
                       and not (r.get('detail') or {}).get('dead_money')}.values(), key=lambda r: r['season'])
        rk = T.rookie_deal(b, hist)
        if rk and 'seasons' in rk and len(rk['seasons']) == 4:      # both option years run: the route to restricted
            rookie_end[b] = (rk['seasons'][-1][0], rk['seasons'][-1][2], rk['draft'])
    tm = lambda c: {'BRK': 'BKN', 'CHO': 'CHA', 'PHO': 'PHX', 'NJN': 'BKN', 'SEA': 'OKC', 'VAN': 'MEM', 'NOH': 'NOP', 'NOK': 'NOP',
                    'CHH': 'CHA', 'WSB': 'WAS', 'KCK': 'SAC', 'SDC': 'LAC'}.get(c, c)
    played = {b: {(x, tm(y)) for x, y in v} for b, v in T.PLAYED.items()}
    paid = {(r['br_id'], r['season'], r['team']) for r in T.HIST}     # any contract on file, a $0 two-way row too
    paid_any = {(x[0], x[1]) for x in paid}
    paid_by = defaultdict(list)
    for x in paid:
        paid_by[x[0]].append(x)
    # later signings and extensions with the same team end the contract in force (Module 3's count ran on into them:
    # Nikola Jokić, July 2018, showed 8 seasons, his new deal and the 2022 extension after it)
    later = defaultdict(list)
    for e in (e for v in T.LEDGER.values() for e in v):
        if e['kind'] in ('sign', 're-sign') and e['asset'].startswith('player:') and e.get('contract') not in ('10-day', 'two-way'):
            later[(e['asset'][7:], tm(e['to']))].append(e['date'])
    gmd = os.path.join(GM_OUT, 'gm_decisions.json')
    if os.path.exists(gmd):
        for d in json.load(open(gmd)):
            if d['type'] == 'extension' and str(d.get('asset', '')).startswith('player:'):
                later[(d['asset'][7:], tm(d['team']))].append(d['agreed'])
    # dead money is pay for a player who is gone (waived, stretched, retired): not a season of control (Andrew
    # Nicholson, POR, waived and stretched 2017; Tim Duncan, SAS, retired 2016)
    sal = {(r['br_id'], r['season'], r['team']): r['cap_hit'] for r in T.HIST if r['cap_hit'] and not (r.get('detail') or {}).get('dead_money')
           and not (r.get('detail') or {}).get('claimed')}          # nor is the part of a season before a waiver claim (Thomas Robinson, DEN 2015)
    # current contracts' seasons (2026-27 on, options included): the history ends in 2025-26, so a contract running
    # today would otherwise show no control left (active GMs' "left behind" read about 0)
    cur_sal = {}
    for c in CUR['contracts']:
        for x in c['seasons']:
            if x['season'] >= SEASON and x['cap_hit'] and not x['dead_money'] and not x['two_way'] and c.get('br_id'):
                cur_sal[(c['br_id'], x['season'], c['team'])] = x['cap_hit']
    sal.update(cur_sal)
    rookie_seasons = {}
    cur_by = defaultdict(list)                       # a rookie deal still running: its seasons from 2026-27 (Cooper Flagg)
    for (b, x, t), v in cur_sal.items():
        cur_by[b].append({'season': x, 'team': t, 'cap_hit': v})
    for b in T.FIRST_PICK:
        hist = sorted({(r['season'], r['team']): r for r in T.HIST_BY.get(b, []) + cur_by.get(b, []) if r['cap_hit']
                       and not (r.get('detail') or {}).get('dead_money')}.values(), key=lambda r: r['season'])
        rk = T.rookie_deal(b, hist)
        if rk and 'seasons' in rk:
            rookie_seasons[b] = {x for x, _, _ in rk['seasons']}

    def stepped(b, a, c, t, t2=None):
        """A salary change from season a to c beyond one contract's limits: a new contract. Only from 1999-00, the first
        agreement we hold whose raise limit a jump can be read against (raises_1999: 10%, or 12.5% with his prior team;
        15% leaves room for bonuses). The 1995 agreement's 20% Rule allowed more through Banked Room and averaging
        (raises_1995), and we hold no earlier text: before 1999-00 a contract ends only at a recorded signing or a
        rookie term, not at a jump (Magic Johnson's Lakers salaries alternate $1.0M and $2.5M from 1984-85)."""
        v0, v1 = sal.get((b, a, t)), sal.get((b, c, t2 or t))
        return a >= RAISES_FROM and bool(v0) and bool(v1) and abs(v1 / v0 - 1) > 0.15

    # sign-and-trades on GM Savant's record (ESPN's wording; from 2010, and not all of them)
    snt = defaultdict(list)
    if os.path.exists(gmd):
        for d in json.load(open(gmd)):
            if d['type'] == 'sign-and-trade':
                for a in (d.get('in') or []) + (d.get('out') or []):
                    if str(a).startswith('player:'):
                        snt[a[7:]].append(d['agreed'])
    OPENER = {}                                        # each season's first game (a signing after it is in season)
    gp = os.path.join(GM_OUT, 'games.json')
    if os.path.exists(gp):
        for x, t_ in json.load(open(gp)).items():
            OPENER[x] = min(v[0] for v in t_.values() if v)
    days = lambda d: dt.date.fromisoformat(d).toordinal()
    events = {b: sorted(v, key=lambda e: e['date']) for b, v in T.LEDGER.items()}

    def contract_ended(b, hop, prev, x, cur, to):
        """True if a trade between seasons was a sign-and-trade (his contract had ended): a recorded one, a signing in
        that free-agency period, or a first salary with the new team that one contract would not have paid (beyond its
        raise limits, or falling where it had been rising). The last two only from 1999-00, as in stepped()."""
        d, fa = hop['date'], f'{x[:4]}-07-01'
        if d < fa or d >= OPENER.get(x, f'{x[:4]}-10-15'):            # draft night or in season: the contract still ran
            return False
        if any(abs(days(z) - days(d)) <= 3 for z in snt.get(b, [])):
            return True
        if any(e['kind'] in ('sign', 're-sign') and fa <= e['date'] <= d for e in events.get(b, [])):
            return True
        if x in rookie_seasons.get(b, set()):
            return False
        if stepped(b, prev, x, cur, to):
            return True
        v0, v1, vp = sal.get((b, prev, cur)), sal.get((b, x, to)), sal.get((b, nxt(prev, -1), cur))
        return bool(prev >= RAISES_FROM and v0 and v1 and v1 < v0 and not (vp and v0 < vp))

    def chain(b, t, s, date):
        """The contract's seasons from s, [(season, team that paid it)], on through every trade (Adam, Nov 29: a contract
        follows the player; a sign-and-trade, a waiver or a release ends it). The salary history files a season under
        the team he ended it with, so a trade during a season moves that season to the new team."""
        out, cur, last, x = [], t, date, s
        while True:
            if (b, x, cur) in sal:
                out.append((x, cur))
                x = nxt(x)
                continue
            c, l, found, hops = cur, last, None, []
            for e in events.get(b, []):
                if e['date'] < last or e['date'] > f'{int(x[:4]) + 1}-06-30':
                    continue
                if e['kind'] in ('waive', 'release', 'retired', 'lapsed (inferred)') and tm(e['from']) == c and e['date'] > l:
                    break
                if e['kind'] == 'sign' and tm(e['to']) != c and e['date'] > l:
                    break
                if e['kind'] in ('trade', 'sale', 'expansion') and tm(e['from']) == c:
                    c, l = tm(e['to']), e['date']
                    hops.append(e)
                    if (b, x, c) in sal:
                        found = c
                        break
            if not found:
                break
            if out and any(contract_ended(b, h, out[-1][0], x, out[-1][1], found) for h in hops):
                break
            cur, last = found, l
        return out

    # the season an extension starts, as reported: the player -> {the season he signed it in: its first season}. A maximum
    # extension can start with no jump to find it by (Devin Booker, July 2025: it starts in 2028-29, B457)
    starts = defaultdict(dict)
    for e in (CUR.get('reported_terms') or {}).get('extensions', []):
        starts[e['br_id']][e['signed_in']] = e['start']

    def contract_left(b, t, date, seq):
        """How many of the chain's seasons the contract in force on `date` covers."""
        tms = [u for _, u in seq]
        seq = [x for x, _ in seq]
        s, left = seq[0], len(seq)
        cut = left
        rk = rookie_seasons.get(b, set())
        steps = [k for k in range(1, len(seq)) if seq[k] not in rk and stepped(b, seq[k - 1], seq[k], tms[k - 1], tms[k])]
        # a row that is itself a signing whose contract starts later (an extension: Joel Embiid, Oct 10, 2017,
        # while his rookie deal ran): its first step is that contract starting, not ending
        prev = sal.get((b, nxt(s, -1), t))
        cont = prev and tms[0] == t and not stepped(b, nxt(s, -1), seq[0], t)
        # (a rookie's own signing, in his rookie deal's first season, is not one: Myles Turner, IND, July 13, 2015)
        extension_row = date in later.get((b, t), []) and ((seq[0] in rk and seq[0] != min(rk)) or cont)
        if extension_row:
            steps = steps[1:]
        elif seq[0] in rk:                     # a rookie deal ends where its term ends (rookie_term_*)
            cut = min(cut, next((k for k, x in enumerate(seq) if x not in rk), left))
        # any other step beyond one contract's limits starts a new contract, recorded or not (an extension the ledger
        # lacks: Stephen Curry's); steps inside a rookie deal don't count (its option years can rise more)
        if steps:
            cut = min(cut, steps[0])
        for d, u in sorted((x, u) for u in set(tms) for x in later.get((b, u), []) if x > date):
            sy = int(d[:4]) if d[5:7] >= '07' else int(d[:4]) - 1          # the season the signing falls in
            from_s = [k for k, x in enumerate(seq) if int(x[:4]) >= sy]
            after = [k for k, x in enumerate(seq) if f'{x[:4]}-07-01' > d]
            if not from_s:
                continue
            # the new contract starts at the first step beyond one contract's limits from that season on (a
            # re-signing: that season; an extension: a later one), else the first season after the signing
            # (a step while that team still paid him the season before, or within three seasons of the signing: not one
            # seasons after a later trade, Chris Paul, 2013 to 2018)
            told = starts[b].get(f'{sy}-{(sy + 1) % 100:02d}') if b in starts else None
            if told:
                if told in seq[1:]:
                    cut = min(cut, seq.index(told))
                if told >= seq[0]:
                    continue
            step = next((k for k in from_s if k and (tms[k - 1] == u or int(seq[k][:4]) <= sy + 3) and seq[k] not in rk and stepped(b, seq[k - 1], seq[k], tms[k - 1], tms[k])), None)
            if step is None and not after:
                continue
            cut = min(cut, step if step is not None else after[0])
        return cut

    cols = YOC['columns']
    rows, n = [], Counter()
    for raw in YOC['rows']:
        r = dict(zip(cols, raw)) if isinstance(raw, list) else raw
        b, t, s, left = r['br_id'], r['team'], r['season'], r['seasons_left_with_salary']
        if s < FIRST:
            # dated before GM Savant's first season (the 1979 draft and offseason: there are no 1978-79 games to file
            # it by, so it fell in 1978-79): it governs 1979-80 on (Magic Johnson, LAL, June 25, 1979)
            s = FIRST
        seq = chain(b, t, s, r['date'])
        left = contract_left(b, t, r['date'], seq) if seq else 0
        mx, mx_rules = max_term(s)
        too_long = None
        if mx and left > mx:
            # salaries run longer than any one contract could: a signing between them is not on file, so where this
            # contract ends is not known (Tim Duncan, SAS, 2000-01 to 2009-10, salaries rising smoothly through his
            # unrecorded 2003 re-signing). Not available, not a guess at the split.
            too_long = f'salaries with this team run {left} seasons from {s}, longer than the {mx}-season maximum term ' \
                       f'({", ".join(RULES[i]["section"] + " " + RULES[i]["cba"] for i in mx_rules)}); the signing between them is not on file'
        through = nxt(s, left - 1) if left else None
        after = nxt(through) if through else s                       # the season that shows the contract ended
        # unknown only where that season shows him on the team with no salary on file (Adam, Nov 25: the looser rule)
        t1 = seq[left - 1][1] if left else t                         # the team that paid its last season
        unknown = left == len(seq) and after <= LAST_DONE and (after, t1) in played.get(b, set()) and (b, after, t1) not in paid
        traded = None
        if unknown and (b, after) in paid_any:
            # traded during that season: the salary history files a season under the team he ended it with, so his
            # contract ran with this team until the trade (James Wiseman, GSW to DET, Feb 2023)
            y0, y1 = f'{after[:4]}-07-01', f'{int(after[:4]) + 1}-06-30'
            traded = next((e['date'] for e in T.LEDGER.get(b, []) if e['kind'] == 'trade' and tm(e['from']) == t1
                           and y0 <= e['date'] <= y1), None)
            if traded:
                unknown, left, through = False, left + 1, after
        two_way = None
        if unknown:
            y1 = f'{int(after[:4]) + 1}-06-30'
            sg = [e for e in T.LEDGER.get(b, []) if e['kind'] in ('sign', 're-sign') and tm(e['to']) == t and e['date'] <= y1]
            if sg and max(sg, key=lambda e: e['date']).get('contract') == 'two-way':
                # a two-way contract, on the ledger: two-way pay is not in Team Salary, so no salary row (known)
                unknown, two_way = False, max(sg, key=lambda e: e['date'])['date']
        missing = [after] if unknown else []
        rights = None
        if through and through <= LAST_DONE and not traded:          # traded away: any rights are the new team's
            ra, rb = rfa_rules(through)
            served = sum(1 for x in T.yos_seasons(b) if x <= through)
            rk = rookie_end.get(b)
            if ra and rk and rk[0] == through and rk[1] == t1 and (ra != 'rfa_1999' or rk[2] >= 1995):
                rights = {'route': 'end of his rookie-scale contract', 'rules': cite([ra])}
            elif rb and served <= 3 and (rb != 'rfa_1999' or min(T.yos_seasons(b) or ['9999']) >= '1998-99'):
                rights = {'route': f'{served} years of service at the end of his contract', 'rules': cite([rb])}
            if rights:
                rights['label'] = 'eligible for restricted free agency'
                rights['condition'] = 'restricted only if his team made him a qualifying offer, which is not known'
        # draft rights he had not signed on (Hot Rod Williams, CLE, 1985): no contract yet, so the ten-season rule (Adam, Nov 29)
        first = min([x for x, _ in played.get(b, set())] + [x[1] for x in paid_by.get(b, [])] or ['9999'])
        rights_only = not left and first > s and not any(e['kind'] in ('sign', 're-sign') and e['date'] <= r['date'] for e in T.LEDGER.get(b, [])) \
            and any(e['kind'] == 'drafted' and e['date'] <= r['date'] for e in T.LEDGER.get(b, []))
        n['unsigned draft rights'] += rights_only
        status = 'not available' if missing or too_long or rights_only else 'available'
        n['longer than the maximum term'] += bool(too_long)
        n[status] += 1
        n['rights eligible'] += bool(rights)
        rows.append({'br_id': b, 'team': t, 'date': r['date'], 'season': s, 'seasons_under_contract': left,
                     'through': through, 'teams': [u for _, u in seq[:left]], 'traded_during_last': traded, 'two_way_from': two_way, 'rights_after': rights, 'status': status,
                     'unsigned_rights': rights_only or None,
                     'unknown_because': f'{missing[0]}: on the team with no salary on file' if missing else too_long or ('draft rights, not signed' if rights_only else None)})
    # a contract that ends while the same team still pays him the next season: a new contract (an extension) with no
    # row of its own (Nikola Jokic 2023-24, Victor Wembanyama 2026-27). Add one, dated on GM Savant's extension
    # record if there is one, else July 1 before it starts, and as long as that contract runs.
    have = {(r['br_id'], r['team'], r['season']) for r in rows}
    ext_dates = defaultdict(list)
    if os.path.exists(gmd):
        for d in json.load(open(gmd)):
            if d['type'] == 'extension' and str(d.get('asset', '')).startswith('player:'):
                ext_dates[(d['asset'][7:], tm(d['team']))].append(d['agreed'])
    # Seeds: the season after each row's contract ends; and the first season of any run of salaries with this team that
    # no row covers (a row that says no seasons left, then salaries on file later: Magic Johnson's 1979 row, then his
    # Lakers salaries from 1984-85). Never before the team's first row: that would invent a tenure.
    queue = [(r, nxt(r['through'])) for r in rows if r['status'] == 'available' and r['through']
             and (not r['teams'] or r['teams'][-1] == r['team'])]      # a traded contract's next one is on the new team's row
    by_bt = defaultdict(list)
    for r in rows:
        by_bt[(r['br_id'], r['team'])].append(r)
    sal_bt = defaultdict(list)
    for (b, x, t) in sal:
        sal_bt[(b, t)].append(x)
    for (b, t), rs in by_bt.items():
        covered = {nxt(r['season'], k) for r in rs if r['through'] for k in range(r['seasons_under_contract'])
                   if k >= len(r['teams']) or r['teams'][k] == t}
        first = min(r['season'] for r in rs)
        for x in sorted(sal_bt.get((b, t), [])):
            if x > first and x not in covered and (b, nxt(x, -1), t) not in sal and x <= LAST_DONE:
                queue.append(({'br_id': b, 'team': t, 'date': max(r['date'] for r in rs if r['season'] < x) if any(r['season'] < x for r in rs) else '0'}, x))
    added = 0
    while queue:
        r, s1 = queue.pop()
        b, t = r['br_id'], r['team']
        if (b, t, s1) in have or (b, s1, t) not in sal:
            continue
        d0 = f'{s1[:4]}-07-01'
        dd = [x for x in ext_dates.get((b, t), []) if r['date'] < x <= d0]
        date = max(dd) if dd else d0
        seq = chain(b, t, s1, date)
        left = contract_left(b, t, date, seq)
        mx, mx_rules = max_term(s1)
        too_long = mx and left > mx
        # the same test as every other row: the season after it ends shows him on the team with no salary on file, so
        # where this contract ends is not known (Karl Malone, UTA: no 1989-90 salary on file) -- unless he was traded
        # during it (the history files that season under his new team)
        aft = nxt(s1, left) if left else s1
        t1 = seq[left - 1][1]
        gap = left == len(seq) and aft <= LAST_DONE and (aft, t1) in played.get(b, set()) and (b, aft, t1) not in paid
        traded = None
        if gap and (b, aft) in paid_any:
            y0, y1 = f'{aft[:4]}-07-01', f'{int(aft[:4]) + 1}-06-30'
            traded = next((e['date'] for e in T.LEDGER.get(b, []) if e['kind'] == 'trade' and tm(e['from']) == t1
                           and y0 <= e['date'] <= y1), None)
            if traded:
                gap, left = False, left + 1
        new = {'br_id': b, 'team': t, 'date': date, 'season': s1, 'seasons_under_contract': left,
               'through': nxt(s1, left - 1) if left else None, 'teams': [u for _, u in seq[:left]], 'traded_during_last': traded, 'two_way_from': None,
               'rights_after': None, 'status': 'not available' if too_long or gap else 'available',
               'unknown_because': (f'salaries with this team run {left} seasons from {s1}, longer than the {mx}-season maximum term '
                                   f'({", ".join(RULES[i]["section"] + " " + RULES[i]["cba"] for i in mx_rules)}); the signing between them is not on file')
               if too_long else f'{aft}: on the team with no salary on file' if gap else None,
               'event': 'extension (GM Savant record)' if dd else 'new contract (inferred from the salaries)'}
        rows.append(new)
        have.add((b, t, s1))
        added += 1
        n['longer than the maximum term'] += bool(too_long)
        n['inferred rows not available (season after on the team, no salary)'] += bool(gap)
        if new['through'] and not too_long and not gap and t1 == t:
            queue.append((new, nxt(new['through'])))
    rows.sort(key=lambda r: (r['br_id'], r['team'], r['date']))
    n['contract rows added'] = added
    return rows, n


# ------------------------------------------------------------------ 3. cap outlook
def lines(s):
    """The season's cap, tax and apron lines: set, projected (source and date), or not set."""
    if thr(s, 'salary_cap'):
        return {'status': 'set', 'cap': thr(s, 'salary_cap'), 'tax': thr(s, 'tax_level'),
                'first_apron': thr(s, 'first_apron'), 'second_apron': thr(s, 'second_apron')}
    p = PROJ.get(s)
    if not p:
        return {'status': 'not set yet'}
    base = '2023-24'
    k = p['salary_cap'] / thr(base, 'salary_cap')
    return {'status': 'projected', 'cap': p['salary_cap'], 'tax': p.get('tax_level'),
            'first_apron': int(round(thr(base, 'first_apron') * k)), 'second_apron': int(round(thr(base, 'second_apron') * k)),
            'source': p['source'], 'reported': p['reported'], 'basis': p['basis'],
            'aprons_basis': "each apron's 2023-24 level times the projected cap over the 2023-24 cap",
            'rules': cite(['apron_levels_2023', 'cap_growth_limit'])}


def status_of(total, ln):
    if not ln.get('cap'):
        return None
    for f, st in (('second_apron', 'over the second apron'), ('first_apron', 'over the first apron'), ('tax', 'over the tax')):
        if ln.get(f) and total > ln[f]:
            return st
    return 'over the cap' if total > ln['cap'] else 'under the cap'


def at_least(status):
    """The least a team with a salary still to come can be: over a line it is already over, or not settled yet."""
    return None if status is None else 'not settled yet' if status == 'under the cap' else status if status == 'over the second apron' else 'at least ' + status


def cap_outlook(T):
    seasons = [SEASON, nxt(SEASON), nxt(SEASON, 2)]
    by = defaultdict(lambda: {s: Counter() for s in seasons})
    for c in CUR['contracts']:
        status = {y['season']: y['option_status'] for y in T.year_rows(c)}
        for s in c['seasons']:
            if s['season'] not in seasons or not s['cap_hit'] or s['two_way']:
                continue
            # an option already picked up is committed (the season in progress, or past its deadline: build_tab's own status)
            k = 'dead_money' if s['dead_money'] else 'committed' if s.get('option') not in ('player', 'team', 'mutual') \
                or str(status.get(s['season']) or '').startswith('exercised') else f"{s['option']}_option"
            by[c['team']][s['season']][k] += s['cap_hit']
    out = {}
    for team, ss in sorted(by.items()):
        out[team] = []
        for s in seasons:
            ln, c = lines(s), ss[s]
            total = c['committed'] + c['dead_money']           # options not yet exercised are shown apart
            with_opts = total + c['player_option'] + c['team_option'] + c['mutual_option']
            gone = TEAMS27[team]['missing'] if s == SEASON and not TEAMS27[team].get('complete', True) else None
            if gone:                 # a listed player has no salary: no total, no line and no space (complete.py)
                kinds = {x.get('kind') for x in gone}
                out[team].append({'season': s, 'incomplete': True, 'missing': [{k: x.get(k) for k in ('player', 'short', 'reason', 'since')} for x in gone],
                                  # what is on file, and which of the two columns still lacks someone: always read as "at least"
                                  'committed': c['committed'], 'dead_money': c['dead_money'], 'at_least': total,
                                  'partial': [k for k, n in (('committed', kinds - {'left'}), ('dead_money', kinds & {'left'})) if n],
                                  'player_options': c['player_option'], 'team_options': c['team_option'], 'mutual_options': c['mutual_option'],
                                  'total': None, 'total_with_options': None, 'lines': ln, 'cap_space': None, 'over_tax_by': None,
                                  'status': at_least(status_of(total, ln)), 'status_with_options': at_least(status_of(with_opts, ln)),
                                  'note': 'commitments on file only: cap holds, unsigned draft picks and future signings are not '
                                          'counted (full cap sheets come later)'})
                continue
            out[team].append({'season': s, 'committed': c['committed'], 'dead_money': c['dead_money'],
                              'player_options': c['player_option'], 'team_options': c['team_option'], 'mutual_options': c['mutual_option'],
                              'total': total, 'total_with_options': with_opts, 'lines': ln,
                              'cap_space': max(ln['cap'] - total, 0) if ln.get('cap') else None,
                              'over_tax_by': (total - ln['tax']) if ln.get('tax') and total > ln['tax'] else 0 if ln.get('tax') else None,
                              'status': status_of(total, ln), 'status_with_options': status_of(with_opts, ln),
                              'note': 'commitments on file only: cap holds, unsigned draft picks and future signings are not '
                                      'counted (full cap sheets come later)'})
    return out


def main():
    from diskguard import free_gb        # the disks it writes to (this checkout, GM_CACHE), not the home folder's (Dec 18 2026)
    free = free_gb()
    if free < 5:
        sys.exit(f'STOPPED: {free:.1f} GB free')
    import contextlib
    import io
    with contextlib.redirect_stdout(io.StringIO()):
        import build_tab as T
    os.makedirs(OUT, exist_ok=True)
    ap = apron_status()
    json.dump({'note': 'Each team-season\'s cap line in NBA GM Savant\'s five values (salary_slots.APRON_STATUS).',
               'teams': ap}, open(os.path.join(OUT, 'apron_status.json'), 'w'), indent=0)
    rows, n = control(T)
    json.dump({'note': __doc__.split('control.json.gz')[1].split('cap_outlook.json')[0].strip(), 'rows': rows},
              gzip.open(os.path.join(OUT, 'control.json.gz'), 'wt'))
    co = cap_outlook(T)
    json.dump({'as_of': CUR.get('as_of'), 'teams': co}, open(os.path.join(OUT, 'cap_outlook.json'), 'w'), indent=0)
    cov = coverage()
    json.dump({'note': 'team-seasons with complete salary coverage (Module 3)', 'complete': sorted(k for k, v in cov.items() if v),
               'partial': sorted(k for k, v in cov.items() if not v)}, open(os.path.join(OUT, 'coverage.json'), 'w'), indent=0)
    print('apron status:', dict(Counter(v['label'] for v in ap.values())))
    print('control rows:', len(rows), dict(n))
    print('cap outlook teams:', len(co), '| 2027-28 lines:', co[next(iter(co))][1]['lines'].get('status'))
    print('coverage: complete', sum(cov.values()), 'of', len(cov))


if __name__ == '__main__':
    main()
