"""taxline.py — what each front office's payrolls cost in luxury tax and in lost team-building tools, and what its taxed teams did
(Dec 22, 2026). A line of its own on the card: never part of GM Value Added, a grade, a percentile or a rank of skill.

The bill. From 2005-06 every season has the complete list of who paid and a published bill for each (contracts/data/
reported_taxpayers.json; its season sums are checked against the league's published totals in published_tax_totals.json). A team the
list leaves out paid nothing. Our own payroll times the CBA's rates is NOT used for a bill: it finds the payer but misses the amount,
since the tax falls only on the slice above the line, at $1 to $7 or more a dollar, so half a percent of payroll can be a tenth of
the bill (report: out/taxline_report.txt). The season in progress has no bill yet.

As a share of the cap. A bill is divided by that season's salary cap, so $37 million in 2005-06 (75% of a cap) and $90 million in
2024-25 (64%) can be set side by side.

The aprons (from 2023-24). Where the payroll stood at the last regular-season game against the two lines, the rules in force that
season (APRON_RULES, each with its source), and the first-round pick a second-apron finish freezes (from 2024-25).

One move's tax. For a trade or signing: the season's bill less the bill without it, everything else on the books left as it was. Where the
team paid, the amount over the line is read back from the published bill, so our payroll's error does not enter. Where it did not, our
payroll is used and the answer is given only if it survives that payroll's usual error. Reasons are given for the rest. Extensions are left out: their pay starts in a later season.

    python3 taxline.py        # after grade.py and titles.py -> out/taxline.json, out/taxline_report.txt
"""
import collections, json, os, sys
import numpy as np
import salary_slots as SAL

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'out')
CONTRACTS = os.path.normpath(os.path.join(SAL.DATA, '..'))
sys.path.insert(0, CONTRACTS)
from cba_engine import Engine  # noqa: E402

VERSION = 'taxline-1.0'
FROM = SAL.PRICED_FROM                 # 2005-06
OWN_FROM = 2012                        # our payrolls stand in for a missing bill only from 2011-12 (before: the 2005 amnesty is not in them)
E = Engine()
TH = json.load(open(os.path.join(CONTRACTS, 'cba_thresholds.json')))['seasons']
PAY = json.load(open(os.path.join(SAL.DATA, 'team_payroll_history.json')))['teams']
REP = json.load(open(os.path.join(SAL.DATA, 'reported_taxpayers.json')))['seasons']
ODDS = json.load(open(os.path.join(OUT, 'title_odds.json')))['seasons']
BILLED = {int(s[:4]) + 1 for s, r in REP.items() if r.get('complete_list') and set(r['teams']) == set(r.get('bills') or {})}
VERIFIED = ('two_source', 'rule_confirmed', 'hand_checked')
ERR_PUBLISHED = 100_000                # over the line read back from a bill rounded to $0.1M: never off by more
ERR_ESTIMATE = 1_500_000               # the widest gap found between two published estimates of one team: Boston, 2023-24, $39.1M before the title bonuses and $43.8M after
SHOW_WITHIN = (0.25, 1_000_000)        # a move's tax is given when it is good to a quarter of itself, or $1M

HR = 'https://www.hoopsrumors.com/2025/01/hoops-rumors-glossary-tax-aprons-2.html'
HR23 = 'https://www.hoopsrumors.com/2023/12/hoops-rumors-glossary-hard-cap-3.html'
FREEZE = 'https://www.yardbarker.com/nba/articles/nba_frozen_draft_pick_tracker/s1_14822_44277250'
# what a payroll over each line could not do, by the season the rule was in force ('first' also binds a team over the second)
APRON_RULES = [
    {'from': 2024, 'to': 2024, 'source': HR23, 'first': ['take in a player by sign-and-trade', 'use the bi-annual exception', 'use the full mid-level exception',
                                                         'sign a waived player who had been paid more than the mid-level', 'take back more than 110% of the salary it sent out'],
     'second': ['use any mid-level exception']},
    {'from': 2025, 'to': None, 'source': HR, 'first': ['take in a player by sign-and-trade', 'use the bi-annual exception', 'use the full mid-level exception',
                                                       'sign a waived player who had been paid more than the mid-level', 'take back more salary than it sent out',
                                                       'use a trade exception from the year before'],
     'second': ['use any mid-level exception', 'combine salaries in a trade', 'send cash in a trade', 'use a trade exception made by a sign-and-trade'],
     'freeze': 'its first-round pick seven drafts later cannot be traded'}]


# the same rules in a few words for the card, by (apron, whether from 2024-25); the explainer has the full list
SHUT = {('first', False): 'the full mid-level exception and sign-and-trades for a player', ('first', True): 'the full mid-level exception, sign-and-trades for a player and taking back more salary than it sent out',
        ('second', False): 'every mid-level exception and sign-and-trades for a player', ('second', True): 'every mid-level exception, sign-and-trades for a player, combining salaries in a trade and sending cash'}


def rules(y):
    return next((r for r in APRON_RULES if r['from'] <= y <= (r['to'] or 9999)), None)


def lab(y):
    return f'{y - 1}-{str(y)[2:]}'


def key(team, y):
    return f'{lab(y)}|{SAL._team(team, y)}'


def line(y, f):
    return (TH[lab(y)].get(f) or {}).get('value')


def tax(y, over, repeater):
    """The bill for a payroll `over` dollars above the tax line, at the share the league charged that season."""
    prior = [bool(repeater)] * 4
    return E.luxury_tax(lab(y), line(y, 'tax_level') + max(0, over), prior).value * REP[lab(y)].get('charged_share', 1) if over > 0 else 0.0


def repeats(team, y):
    """Whether a payroll over the line would pay the repeat payer's rate: tax in three of the four seasons before (2014-15: in all three).
    From the lists of payers, since the payroll table marks it only on teams that did pay (B424)."""
    if y < 2015:
        return False
    paid = sum(SAL._team(team, z) in REP[lab(z)]['teams'] for z in range(max(y - 4, 2012), y))
    return paid >= 3


def over_from(y, bill, repeater):
    """Dollars above the line that a published bill answers to (tax() run backwards)."""
    lo, hi = 0.0, 1.5e8
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if tax(y, mid, repeater) < bill else (lo, mid)
    return hi


def bill(team, y):
    """{tax, basis, share of the cap, repeater, what the repeater rate added} for a finished season, or None."""
    r = PAY.get(key(team, y))
    if y not in BILLED or not r or r.get('tax_bill') is None:
        return None
    b, rep = r['tax_bill'], bool(r.get('repeater'))
    out = {'tax': b, 'basis': r['tax_bill_basis'] if b else 'not on the list of payers', 'of_cap': round(b / line(y, 'salary_cap'), 4), 'repeater': rep and b > 0}
    # 2020-21's cut was not one share for everyone, so its bills do not run backwards
    out['repeater_added'] = int(round(b - tax(y, over_from(y, b, True), False))) if out['repeater'] and y != 2021 else 0
    return out


def apron(team, y):
    """Which apron the payroll finished over (from 2023-24): {'over': 'first' | 'second' | None, 'by', 'close', 'frozen_pick'}, or None."""
    r = PAY.get(key(team, y))
    if y < 2024 or y not in BILLED or not r:
        return None
    a1, a2, s = line(y, 'first_apron'), line(y, 'second_apron'), r['team_salary']
    if r['coverage'] != 'complete' and s < a1 and r.get('tax_bill'):
        return None                                                 # a payer short of a salary: it could be over
    over = 'second' if s > a2 else 'first' if s > a1 else None
    near = min((s - a1, s - a2), key=abs)
    return {'over': over, 'by': int(s - (a2 if over == 'second' else a1)) if over else None, 'close': abs(near) < ERR_ESTIMATE,
            'frozen_pick': y + 7 if over == 'second' and (rules(y) or {}).get('freeze') else None}


def chance(team, y):
    """(title chance that season, the average team's, won), from the season simulated."""
    s = ODDS.get(lab(y))
    t = s and s['teams'].get(team)
    return (t['E'], 1 / s['n'], bool(t['won'])) if t else None


def league():
    """The finished seasons on file: what payers' and everyone else's title chances averaged."""
    a = {True: [], False: []}
    tot = collections.Counter()
    for y in sorted(BILLED):
        for t in (ODDS.get(lab(y)) or {'teams': {}})['teams']:
            b, c = bill(t, y), chance(t, y)
            if b and c:
                a[b['tax'] > 0].append((b['of_cap'], c[0], c[2]))
                tot[y] += b['tax']
    f = lambda v: {'team_seasons': len(v), 'title_chance': round(float(np.mean([x[1] for x in v])), 4), 'titles': sum(x[2] for x in v)}
    p = a[True]
    return {'from': lab(min(BILLED)), 'through': lab(max(BILLED)), 'payers': {**f(p), 'of_cap_mean': round(float(np.mean([x[0] for x in p])), 4)}, 'others': f(a[False]),
            'bill_and_chance_r': round(float(np.corrcoef([x[0] for x in p], [x[1] for x in p])[0, 1]), 2), 'tax_by_season': {lab(y): v for y, v in tot.items()}}


# ------------------------------------------------------------------ one front office
def card(row, ss, moves=()):
    """A GM job's tax line, or None when none of its seasons is billed. ss: build_page.spell_seasons(row), [(season, his share of its
    games, ...)]. moves: his decisions' ids with a tax of their own, biggest first."""
    seasons = []
    for y, w, *_ in ss:
        b = bill(row['team'], y)
        if not b:
            continue
        a, c = apron(row['team'], y), chance(row['team'], y)
        seasons.append({'season': lab(y), 'share': round(w, 3), **b, 'title_chance': round(c[0], 4) if c else None, 'won': c[2] if c else None,
                        **({'apron': a['over'], 'apron_by': a['by'], 'apron_close': a['close'], 'frozen_pick': a['frozen_pick']} if a else {})})
    if not seasons:
        return None
    paid = [s for s in seasons if s['tax'] > 0]
    n = lambda v: round(sum(s['share'] for s in v), 2)
    w = sum(s['share'] for s in paid)
    lines = {k: n([s for s in seasons if s.get('apron') in v]) for k, v in (('first', ('first', 'second')), ('second', ('second',)))}
    return {'version': VERSION, 'seasons': seasons, 'share_seasons': n(seasons), 'seasons_taxed': n(paid), 'tax_paid': int(round(sum(s['share'] * s['tax'] for s in seasons))),
            'caps_paid': round(sum(s['share'] * s['tax'] / line(int(s['season'][:4]) + 1, 'salary_cap') for s in seasons), 3),
            'estimated': any(s['basis'] == 'reported (estimate)' for s in paid), 'repeater_seasons': n([s for s in paid if s['repeater']]),
            'repeater_added': int(round(sum(s['share'] * s['repeater_added'] for s in paid))),
            'title_chance_taxed': round(sum(s['share'] * s['title_chance'] for s in paid) / w, 4) if w else None,
            'titles_taxed': [s['season'] for s in paid if s['won']], 'titles_untaxed': [s['season'] for s in seasons if s['won'] and not s['tax']],
            'seasons_over_first_apron': lines['first'], 'seasons_over_second_apron': lines['second'],
            'frozen_picks': [s['frozen_pick'] for s in seasons if s.get('frozen_pick')], 'moves': list(moves)}


def money(v):
    return f'${v / 1e6:.0f}M' if v >= 1e7 else f'${v / 1e6:.1f}M'


def words(c, L):
    """The card's sentences, one idea each: the bill, what it went with, the aprons. Facts beside each other, no verdict."""
    ss, num = c['seasons'], lambda v: f'{v:.1f}'.rstrip('0').rstrip('.')
    span = ss[0]['season'] if len(ss) == 1 else f"{ss[0]['season']} to {ss[-1]['season']}"
    n = num(c['share_seasons'])
    out = []
    if not c['tax_paid']:
        out.append(f"No luxury tax in {span}.")
    else:
        t = f"Paid the luxury tax in {num(c['seasons_taxed'])} of {n} season{'' if n == '1' else 's'} ({span}, by his share of each): {'about ' if c['estimated'] else ''}{money(c['tax_paid'])}, or {100 * c['caps_paid']:.0f}% of one season's salary cap."
        if c['repeater_added'] >= 100_000:
            t += f" {money(c['repeater_added'])} of it came from the higher rate for repeat payers."
        out.append(t)
        if c['title_chance_taxed'] is not None:
            w = c['titles_taxed']
            pct = lambda v: 'under 1%' if v < .01 else f'{100 * v:.0f}%'
            out.append(f"In those taxed seasons his teams' chance of winning the title averaged {pct(c['title_chance_taxed'])}; for every team that paid since {L['from']} it was {pct(L['payers']['title_chance'])}, and for teams that did not, "
                       f"{pct(L['others']['title_chance'])}." + (f" They won it in {' and '.join(w)}." if w else ' They did not win it.'))
    for name in ('second', 'first'):
        hit = [s for s in ss if s.get('apron') == name and s['share'] >= .5]
        if hit:
            t = f"Finished over the {name} apron in {' and '.join(s['season'] for s in hit)}."
            shut = [s['season'] for s in hit if s['apron_close']]
            if shut:
                t += f" {' and '.join(shut)} was a close call, within {money(ERR_ESTIMATE)}."
            when = {int(s['season'][:4]) + 1 > 2024 for s in hit}
            tool = SHUT.get((name, max(when)))
            t += f" {'By 2024-25 that' if len(when) > 1 else 'That'} took away {tool}."
            fr = [s for s in hit if s.get('frozen_pick')]
            if fr:
                t += f" Its {' and '.join(str(s['frozen_pick']) for s in fr)} first-round pick was frozen: it could not be traded."
            out.append(t)
    return out


# ------------------------------------------------------------------ one move
_B = {}


def books():
    """{(season, team): {player: what is counted at the last game}}, the verification of each player's salary, and last games."""
    if not _B:
        import season_end
        from build_history import minimum_amounts
        rows = json.load(open(os.path.join(SAL.DATA, 'salaries_history.json')))['rows']
        se = season_end.tax_team_salaries([r for r in rows if r['season'] >= lab(FROM)], {lab(y) for y in range(FROM, max(BILLED) + 1)},
                                          lambda s: (TH.get(s, {}).get('minimum_scale') or {}).get('yos'), minimum_amounts)
        _B['books'] = {k: v['books'] for k, v in se.items()}
        _B['two_way'] = {(k[0], x['br_id']) for k, v in se.items() for x in v['two_way_excluded']}
        _B['last'] = {k: v['last_game'] for k, v in se.items()}
        _B['ver'] = {(r['br_id'], r['season'], r['team']): r['verification'] for r in rows}
        _B['any'] = {(r['br_id'], r['season']) for r in rows if r['cap_hit']}
    return _B


def own_error():
    """How far our payroll's amount over the line sits from the one the published bill answers to: 90 in 100 are within it."""
    d = []
    for k, r in PAY.items():
        y = int(k[:4]) + 1
        if y >= OWN_FROM and y in BILLED and y != 2021 and r.get('tax_bill'):
            d.append(abs(r['tax_team_salary'] - line(y, 'tax_level') - over_from(y, r['tax_bill'], r.get('repeater'))))
    return float(np.percentile(d, 90)), len(d)


OWN_ERR, OWN_N = own_error()


def signed_out(d):
    """The players a trade sent out by sign-and-trade: free agents, so the team had no salary of theirs to shed."""
    if d['type'] not in ('trade', 'sign-and-trade') or not d.get('out'):
        return set()
    import grade as GR
    out = set()
    for e in GR.BYTX.get(d.get('tx'), []):
        if e['asset'] in d['out'] and e['from'] == d['team'] and e['asset'].startswith('player:'):
            pos = GR.pos_of(e['asset'], d['tx'], e['kind'], e['from'], e['to'], e['date'])
            if pos is not None and GR.signed_and_traded(e['asset'], pos):
                out.add(e['asset'][7:])
    return out


def other_contract(b, u, t, day, y):
    """True when what team u carried for a player t had traded away may be another deal: u had waived him in the three years before
    (John Wall, 2022-23: Houston's $47M buyout, not the $6M contract the Clippers sent back), or signed him itself later that season."""
    import grade as GR
    for date, _, e in GR.EV.get(f'player:{b}', []):
        if e['kind'] in ('waive', 'release') and SAL._team(e['from'], y) == u and f'{int(day[:4]) - 3}{day[4:]}' < date < day:
            return True
        if e['kind'] in ('sign', 're-sign') and SAL._team(e['to'], y) == u and u != t and day <= date <= f'{y}-06-30':
            return True
    return False


def starts_later(d, y):
    """True when a signing on file is an extension whose pay begins after season y (Westbrook, Sept 2017: from 2018-19). By the
    contract's own first season where it is graded, else by a contract with the team from an earlier season that already
    covered y (a player who gave up an option year reads the same way, so he is left out rather than guessed at)."""
    b, g = SAL._pid(d.get('asset')), SAL.contract_grade(d)
    if g:
        return int(g['seasons'][0]['season'][:4]) + 1 > y
    rows = [r for r in SAL._data()['control'].get(b, []) if r['team'] == SAL._team(d['team'], y) and r['date'] < d['agreed'] and r['status'] == 'available'
            and int(r['season'][:4]) + 1 < y]
    return bool(rows) and int(rows[-1]['season'][:4]) + (rows[-1]['seasons_under_contract'] or 0) >= y and not rows[-1].get('two_way_from')


def move(d):
    """The luxury tax one trade or signing added (or saved, below zero) in its season: {'tax', 'low', 'high', 'season', 'payroll', 'basis'},
    or {'note': why not}. None for other kinds of decision."""
    if d['type'] not in ('trade', 'sign-and-trade', 'signing', 're-signing') or d['agreed'] < f'{FROM - 1}-07-01':
        return None
    B, y = books(), SAL._y(d['agreed'])
    t = SAL._team(d['team'], y)
    if y in BILLED and d['agreed'] > (B['last'].get((lab(y), t)) or '9999'):
        y += 1                                                      # after the team's last game: next season's bill
    s = lab(y)
    if y not in BILLED:
        return {'note': 'the season has no tax bill yet'}
    if y == 2021:
        return {'note': 'every 2020-21 bill was cut, not all by one share, so one move\'s part is not known'}
    if d['type'] == 're-signing' and starts_later(d, y):
        return {'note': 'an extension: its pay starts in a later season'}
    mine, derr = B['books'].get((s, t), {}), 0
    free = signed_out(d)
    ids = lambda v: [x for x in (SAL._pid(a) for a in v) if x]
    got, gone = (ids(d.get('in') or []), ids(d.get('out') or [])) if d.get('in') is not None else (ids([d.get('asset')]), [])
    delta = 0
    for b, sign in [(b, 1) for b in got] + [(b, -1) for b in gone if b not in free]:
        on = [(u, x[b]) for (z, u), x in B['books'].items() if z == s and b in x and (u == t) == (sign == 1)]
        if sign == -1 and b in mine:
            return {'note': 'a player it sent out was back on its books by the last game'}
        if not on:
            if SAL.unsigned_rights(f'player:{b}', d['agreed'], d['team']) or (s, b) in B['two_way']:
                continue                                            # draft rights and two-way deals do not count
            return {'note': 'a player it took in was off its books by the last game' if sign == 1 and (b, s) in B['any'] else 'a salary not on file'}
        if len(on) > 1:                                             # a new contract somewhere after the one that was traded
            on = [x for x in on if t in x[1]['listed'] or any(f'{t} to' in str(h) for h in x[1]['how'] or [])]
            if len(on) != 1:
                return {'note': 'which of two contracts was traded is not clear'}
        u, x = on[0]
        if sign == -1 and other_contract(b, u, t, d['agreed'], y):
            return {'note': 'which of two contracts was traded is not clear'}
        if not any(B['ver'].get((b, s, z)) in VERIFIED for z in x['listed']):
            if y < OWN_FROM:
                return {'note': 'a salary with one source, or disputed'}
            derr = OWN_ERR                                          # one source, or disputed: it can be out by no more than whole payrolls are
        delta += sign * x['tax_amount']
    r, now = PAY.get(f'{s}|{t}'), bill(d['team'], y)
    if not r or not now:
        return {'note': 'no bill on file'}
    rep, own = repeats(d['team'], y), r['tax_team_salary'] - line(y, 'tax_level')
    if now['tax']:
        over, err, basis = over_from(y, now['tax'], rep), ERR_ESTIMATE if now['basis'] == 'reported (estimate)' else ERR_PUBLISHED, now['basis']
    elif delta >= 0:
        return {'tax': 0, 'low': 0, 'high': 0, 'season': s, 'payroll': int(delta), 'basis': 'paid no tax'}
    elif y < OWN_FROM or r['coverage'] != 'complete':
        return {'note': 'paid no tax, and how far under the line is not known'}
    else:
        over, err, basis = min(own, 0), OWN_ERR, 'our payroll'
    f = lambda o, x=0: tax(y, o, rep) - tax(y, o - delta - x, rep)
    v = [f(over)] + [f(o, x) for o in (over - err, over + err if now['tax'] else min(0, over + err)) for x in {-derr, 0, derr}]
    lo, hi = min(v), max(v)
    if hi - lo > 2 * max(SHOW_WITHIN[0] * abs(v[0]), SHOW_WITHIN[1]):
        return {'note': 'too close to the line to say'}
    return {'tax': int(round(v[0])), 'low': int(round(lo)), 'high': int(round(hi)), 'season': s, 'payroll': int(delta), 'basis': basis}


def spells():
    """[(gm_spells row, [(season, his share)])], the shares as build_page.spell_seasons makes them."""
    import gm5
    cred = json.load(open(os.path.join(OUT, 'gm_credit.json')))
    last = max(d for t in gm5.G.values() for v in t.values() for d in v)
    out = []
    for r in json.load(open(os.path.join(OUT, 'gm_spells.json'))):
        end = r['end'] or last
        segs = sorted((g['from'], g['to'], p['weight']) for g in cred.get(r['team'], []) for p in g['people']
                      if gm5.TID.get(p['tenure_id'], {}).get('person_id', p['tenure_id']) == r['person_id'] and g['to'] >= r['start'] and g['from'] <= end)
        ss = []
        for y in range(max(FROM, SAL._y(r['start'])), min(SAL._y(end), max(BILLED)) + 1):
            days = gm5.season_games(r['team'], y)
            w = sum(gm5.weight_on(segs, x) for x in days) / len(days) if days and segs else 0
            if w > 0:
                ss.append((y, w))
        out.append((r, ss))
    return out


def main():
    D = json.load(open(os.path.join(OUT, 'gm_decisions.json')))
    M = {}
    for d in D:
        m = move(d)
        if m:
            M[d['decision_id']] = m
    by = collections.defaultdict(list)
    for d in D:
        m = M.get(d['decision_id'])
        if m and m.get('tax'):
            for p in (d.get('credit') or {}).get('people') or []:
                by[p['tenure_id']].append((d['agreed'], d['decision_id'], m['tax'], p['weight']))
    import gm5
    cards = {}
    for r, ss in spells():
        mv = {i: v for t, v in by.items() if gm5.TID.get(t, {}).get('person_id', t) == r['person_id'] and gm5.TID.get(t, {}).get('team', r['team']) == r['team']
              for a, i, v, w in v if r['start'] <= a <= (r['end'] or '9999') and w >= 0.5}
        c = card(r, ss, sorted(mv, key=lambda i: (-abs(mv[i]), i))[:5])
        if c:
            cards[f"{r['person_id']}|{r['team']}|{r['start']}"] = c
    rank = sorted((c['caps_paid'] for c in cards.values()), reverse=True)
    for c in cards.values():
        c['rank'], c['of'] = (rank.index(c['caps_paid']) + 1 if c['caps_paid'] else None), len(rank)
    L = league()
    for c in cards.values():
        c['text'] = words(c, L)
    json.dump({'version': VERSION, 'league': L, 'apron_rules': APRON_RULES, 'freeze_source': FREEZE, 'own_payroll_error': int(OWN_ERR), 'moves': M, 'spells': cards},
              open(os.path.join(OUT, 'taxline.json'), 'w'))
    rep = report(D, M, cards, L)
    open(os.path.join(OUT, 'taxline_report.txt'), 'w').write('\n'.join(rep) + '\n')
    print('\n'.join(rep))


def why_off():
    """Why our own bill misses the published one: [(season, team, ours, published, payroll off, times the tax multiplies it)]."""
    out = []
    for k, r in sorted(PAY.items()):
        y = int(k[:4]) + 1
        if y in BILLED and r.get('tax_bill') and y != 2021:
            own, pub = r['tax_team_salary'] - line(y, 'tax_level'), over_from(y, r['tax_bill'], r.get('repeater'))
            out.append((y, k[8:], (r['tax_owed'] or 0) * REP[lab(y)].get('charged_share', 1), r['tax_bill'], own - pub, own))
    return out


def report(D, M, cards, L):
    W = why_off()
    ok = lambda x: abs(x[2] - x[3]) <= max(.02 * x[3], 150_000)
    rep = [f'{VERSION}: {len(BILLED)} seasons with every bill published, {L["from"]} to {L["through"]}', '']
    for a, b, n in ((2006, 2011, 'before the 2011 agreement (dollar for dollar; the 2005 amnesty is not in our payrolls)'), (2012, 2099, 'from 2011-12')):
        w = [x for x in W if a <= x[0] <= b]
        e = np.array([abs(x[4]) / line(x[0], 'tax_level') for x in w])
        rep.append(f'our own bill, {n}: within 2% of the published one {sum(map(ok, w))} of {len(w)}; the payroll behind it is off by a median {100 * np.median(e):.2f}% (90 in 100 within {100 * np.percentile(e, 90):.2f}%); '
                   f'of the misses, {sum(1 for x, z in zip(w, e) if not ok(x) and z <= .005)} are payrolls within half a percent')
    p, o = L['payers'], L['others']
    rep += ['', f"payers: {p['team_seasons']} team-seasons, average title chance {p['title_chance']:.1%}, {p['titles']} titles; everyone else {o['team_seasons']}, {o['title_chance']:.1%}, {o['titles']}; "
            f"among payers, size of bill against title chance r {L['bill_and_chance_r']}", '',
            f'one move\'s tax: {sum("tax" in m for m in M.values())} of {len(M)} known, {sum(1 for m in M.values() if m.get("tax"))} not zero; our payroll error used {OWN_ERR / 1e6:.2f}M (n {OWN_N})',
            'left out: ' + str(dict(collections.Counter(m['note'] for m in M.values() if 'note' in m))), '', 'most tax, by share of the job (caps):']
    for k, c in sorted(cards.items(), key=lambda x: -x[1]['caps_paid'])[:15]:
        rep.append(f"  {c['caps_paid']:.2f} caps ${c['tax_paid'] / 1e6:.0f}M {k} taxed {c['seasons_taxed']} of {c['share_seasons']}, title chance then {c['title_chance_taxed']:.0%}, repeater +${c['repeater_added'] / 1e6:.0f}M")
    did = {d['decision_id']: d for d in D}
    for lab_, sg in (('moves that added most', -1), ('moves that saved most', 1)):
        rep += ['', lab_ + ':'] + [f"  {m['tax'] / 1e6:+.1f}M ({m['low'] / 1e6:+.1f} to {m['high'] / 1e6:+.1f}) {m['season']} {did[i]['team']} {did[i]['agreed']} payroll {m['payroll'] / 1e6:+.1f}M, {m['basis']}: {(did[i].get('text') or '')[:110]}"
                                   for i, m in sorted(((i, m) for i, m in M.items() if m.get('tax')), key=lambda x: sg * x[1]['tax'])[:14]]
    return rep


if __name__ == '__main__':
    main()
