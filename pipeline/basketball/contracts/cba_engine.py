"""cba_engine.py — the rules engine behind the Contract tab (Module 1). Built fresh; nothing from Front Office.

Season-aware from the start: every amount comes from cba_thresholds.json for the season asked about, and
the rules switch by the agreement in force (1999, 2005, 2011, 2017, 2023). Every answer is a Result naming
the rule(s) behind it (ids in cba_rules.RULES, each with article, section and page).

    from cba_engine import Engine
    E = Engine()
    E.team_line('2026-27', team_salary=210e6, apron_team_salary=212e6)
    E.luxury_tax('2025-26', tax_team_salary=200e6, over_tax_prior=[True, True, False, True])
    E.max_incoming('2026-27', [20e6], post_trade_apron_salary=190e6)

Amounts are whole dollars. Dates are ISO strings or datetime.date.
"""
import datetime as dt
import json
import os
from dataclasses import dataclass, field

from cba_rules import RULES

HERE = os.path.dirname(os.path.abspath(__file__))


@dataclass
class Result:
    value: object
    rules: list
    detail: dict = field(default_factory=dict)

    def citations(self):
        return [{'rule': r, **{k: RULES[r][k] for k in ('cba', 'section', 'page')}} for r in self.rules]


def D(x):
    return x if isinstance(x, dt.date) else dt.date.fromisoformat(x)


def season_of(date):
    d = D(date)
    y = d.year if d.month >= 7 else d.year - 1
    return f'{y}-{str(y + 1)[2:]}'


def nxt(season, k=1):
    y = int(season[:4]) + k
    return f'{y}-{str(y + 1)[2:]}'


class Engine:
    def __init__(self, path=os.path.join(HERE, 'cba_thresholds.json')):
        self.T = json.load(open(path))['seasons']

    # ---------------- thresholds ----------------
    def v(self, season, key):
        x = self.T[season].get(key) or {}
        return x.get('value')

    def cba(self, season):
        return self.T[season]['cba_in_force']

    def min_salary(self, season, yos):
        sc = self.T[season]['minimum_scale']
        if not sc.get('yos'):
            raise LookupError(f'no minimum scale for {season} ({sc.get("status")})')
        return sc['yos'][str(min(int(yos), 10))]

    def rookie_scale(self, season, pick, year):
        sc = self.T[season]['rookie_scale']
        if not sc.get('picks'):
            raise LookupError(f'no rookie scale for {season} ({sc.get("status")})')
        return sc['picks'][str(pick)][year - 1]

    # ---------------- team salary and team status ----------------
    def team_salary(self, season, items):
        """items: [{'kind': contract|waived|stretched|cap_hold|rookie_hold|exception_hold|two_way, 'amount': $}]
        plus an optional {'kind': 'players_counted', 'n': k, 'offseason': bool} for the incomplete-roster charge."""
        total, rules, parts = 0, ['team_salary'], {}
        for it in items:
            k = it['kind']
            if k == 'two_way':
                rules.append('two_way_excluded')
                continue
            if k == 'players_counted':
                if it.get('offseason') and it['n'] < 12:
                    charge = (12 - it['n']) * self.min_salary(season, 0)
                    parts['roster_charge'] = charge
                    total += charge
                    rules.append('roster_charge')
                continue
            parts[k] = parts.get(k, 0) + it['amount']
            total += it['amount']
        return Result(int(total), sorted(set(rules), key=rules.index), parts)

    def apron_team_salary(self, team_salary, plus=0, minus=0):
        """Team Salary with the s.2(e)(1) adjustments, given as their net additions and removals."""
        return Result(int(team_salary + plus - minus), ['apron_team_salary'])

    def team_line(self, season, team_salary, apron_team_salary=None):
        cap, tax = self.v(season, 'salary_cap'), self.v(season, 'tax_level')
        a1, a2 = self.v(season, 'first_apron'), self.v(season, 'second_apron')
        ats = apron_team_salary if apron_team_salary is not None else team_salary
        rules = ['team_salary']
        if a2 and ats > a2:
            line = 'second apron'
        elif a1 and ats > a1:
            line = 'first apron' if a2 else 'apron'            # 2011-12 to 2022-23 had one apron
        elif tax and team_salary > tax:
            line = 'taxpayer'
        elif cap and team_salary > cap:
            line = 'over the cap'
        else:
            line = 'under the cap'
        if a1:
            rules.append('apron_team_salary' if self.cba(season) == '2023' else 'apron_2017' if self.cba(season) == '2017' else 'apron_2011')
        rules.append('cap_tax_levels')
        return Result(line, rules, {'salary_cap': cap, 'tax_level': tax, 'first_apron': a1, 'second_apron': a2,
                                    'room': max(0, cap - team_salary) if cap else None})

    # ---------------- luxury tax ----------------
    def luxury_tax(self, season, tax_team_salary, over_tax_prior=None):
        """over_tax_prior: booleans for the preceding seasons, most recent LAST (e.g. 4 for the repeater test)."""
        tax = self.v(season, 'tax_level')
        y, cba = int(season[:4]), self.cba(season)
        if y < 2001:
            return Result(0, ['tax_1999'], {'note': 'no tax before 2001-02'})
        if tax is None:
            return Result(None, ['tax_1999' if y <= 2004 else 'tax_2005'], {'note': f'tax level for {season} not found'})
        over = max(0, tax_team_salary - tax)
        prior = list(over_tax_prior or [])
        if y <= 2004:
            collected = (self.T[season].get('tax_collected') or {}).get('value')
            if collected is None:
                return Result(None, ['tax_1999'], {'note': 'tax owed only if the league overshot by more than 10%; not known for this season', 'over': over})
            return Result(int(over) if collected else 0, ['tax_1999'], {'over': over})
        if y <= 2012:
            return Result(int(over), ['tax_2005' if y <= 2010 else 'tax_2011'], {'over': over})
        if y == 2013:
            return Result(self._brackets(over, 5e6, [1.5, 1.75, 2.5, 3.25]), ['tax_2011'], {'over': over})
        if y == 2014:
            rep = len(prior) >= 3 and all(prior[-3:])
        else:
            rep = sum(bool(x) for x in prior[-4:]) >= 3
        if cba in ('2011', '2017'):
            rates = [2.5, 2.75, 3.5, 4.25] if rep else [1.5, 1.75, 2.5, 3.25]
            return Result(self._brackets(over, 5e6, rates), ['tax_2011' if cba == '2011' else 'tax_2017'], {'over': over, 'repeater': rep})
        bracket = self.v(season, 'tax_bracket_amount')
        if y <= 2024:
            rates = [2.5, 2.75, 3.5, 4.25] if rep else [1.5, 1.75, 2.5, 3.25]
        else:
            rates = [3.0, 3.25, 5.5, 6.75] if rep else [1.0, 1.25, 3.5, 4.75]
        return Result(self._brackets(over, bracket, rates), ['tax_2023', 'tax_team_salary'], {'over': over, 'repeater': rep, 'bracket': bracket})

    @staticmethod
    def _brackets(over, size, rates):
        tax, k, left = 0.0, 0, over
        while left > 0:
            r = rates[k] if k < len(rates) else rates[-1] + 0.5 * (k - len(rates) + 1)
            take = min(left, size)
            tax += take * r
            left -= take
            k += 1
        return int(round(tax))

    # ---------------- trades ----------------
    def max_incoming(self, season, outgoing, post_trade_apron_salary, team_salary_before=None):
        """How much salary a team can take back for `outgoing` (list of pre-trade salaries). 2023 CBA."""
        cap = self.v(season, 'salary_cap')
        a1, a2 = self.v(season, 'first_apron'), self.v(season, 'second_apron')
        cushion = 0 if (a1 and post_trade_apron_salary > a1) else 250_000
        out, rules = {}, ['tpe_250k_first_apron'] if cushion == 0 else []
        tot = sum(outgoing)
        if len(outgoing) == 1:
            out['standard'] = outgoing[0] + cushion
            rules.append('tpe_standard')
        if len(outgoing) >= 2:
            out['aggregated'] = None if (a2 and post_trade_apron_salary > a2) else tot + cushion
            rules += ['tpe_aggregated', 'transaction_restrictions']
        if not (a1 and post_trade_apron_salary > a1):
            allowance = self.v(season, 'expanded_tpe_allowance')
            out['expanded'] = max(min(2 * tot + 250_000, tot + allowance), int(1.25 * tot + 250_000))
            rules.append('tpe_expanded')
        if team_salary_before is not None and cap and team_salary_before < cap:
            out['room'] = cap - team_salary_before + 250_000
            rules.append('room_trade')
        best = max((v for v in out.values() if v is not None), default=None)
        return Result(best, rules, out)

    def can_aggregate(self, acquired_via_exception_on, trade_date, deadline):
        """Art. VII s.6(j)(4)(i): two months after acquisition; Dec 16 or earlier acquisitions are free from the day
        before the deadline. Returns the date the player's salary can next be combined (or None if already)."""
        a, t, dl = D(acquired_via_exception_on), D(trade_date), D(deadline)
        two = _add_months(a, 2)
        lifts = two
        s = season_of(a)
        if a <= dt.date(int(s[:4]), 12, 16) and dl - dt.timedelta(days=1) < two:
            lifts = dl - dt.timedelta(days=1)
        return Result(None if t >= lifts else lifts.isoformat(), ['aggregation_wait'], {'lifts': lifts.isoformat()})

    def trade_restriction(self, signed_on, how, prior_salary=None, new_salary=None, over_cap_after=False, bird=False):
        """When a newly signed player can first be traded. how: free_agent | draft_rookie | two_way | extension |
        designated_veteran_extension."""
        s = D(signed_on)
        y = s.year if s.month >= 7 else s.year - 1
        if how in ('draft_rookie', 'two_way'):
            return Result((s + dt.timedelta(days=30)).isoformat(), ['trade_wait_rookie'])
        if how == 'free_agent':
            big_raise = bird and over_cap_after and prior_salary and new_salary and new_salary > 1.2 * prior_salary
            floor = dt.date(y + 1, 1, 15) if big_raise else dt.date(y, 12, 15)
            return Result(max(_add_months(s, 3), floor).isoformat(), ['trade_wait_fa'], {'rule_date': floor.isoformat()})
        if how == 'extension':
            return Result(_add_months(s, 6).isoformat(), ['trade_after_extension'])
        if how == 'designated_veteran_extension':
            return Result(dt.date(s.year + 1, s.month, s.day).isoformat(), ['trade_after_extension'])
        raise ValueError(how)

    def poison_pill(self, current_salary, extension_salaries):
        """Rookie-scale extension not yet started: outgoing for the sender vs incoming for the receiver (s.8(g))."""
        incoming = (current_salary + sum(extension_salaries)) / (1 + len(extension_salaries))
        return Result({'outgoing_for_sender': current_salary, 'incoming_for_receiver': int(round(incoming))}, ['poison_pill'])

    def no_trade_clause_allowed(self, yos, yos_with_team):
        return Result(yos >= 8 and yos_with_team >= 4, ['no_trade_clause'])

    def trade_bonus_cap(self, remaining_base):
        return Result(int(0.15 * remaining_base), ['trade_bonus'])

    def hard_cap_from(self, season, transaction):
        """The apron a transaction caps a team at for the rest of the season."""
        cba = self.cba(season)
        if cba == '2023':
            first = {'bae', 'mle_non_taxpayer', 'receive_sign_and_trade', 'sign_waived_over_mle', 'expanded_tpe', 'standard_tpe_late', 'transition_tpe'}
            second = {'aggregate_salaries', 'send_cash', 'tpe_from_sign_and_trade', 'mle_taxpayer'}
            lvl = 'first apron' if transaction in first else 'second apron' if transaction in second else None
            amt = self.v(season, 'first_apron' if lvl == 'first apron' else 'second_apron') if lvl else None
            return Result(lvl and {'line': lvl, 'amount': amt}, ['transaction_restrictions'])
        if cba in ('2011', '2017') and transaction in ('bae', 'mle_non_taxpayer', 'receive_sign_and_trade'):
            return Result({'line': 'apron', 'amount': self.v(season, 'first_apron')}, ['apron_2011' if cba == '2011' else 'apron_2017'])
        return Result(None, [])

    def pick_freeze(self, second_apron_season):
        y = int(second_apron_season[:4])
        if y < 2024:
            return Result(None, ['draft_pick_freeze'], {'note': 'applies from 2024-25'})
        draft = y + 1 + 7                     # the first draft after the seventh season following
        return Result(draft, ['draft_pick_freeze'], {'frozen_pick': f'{draft} first round',
                                                      'penalty_if_second_apron_in_2_of': [nxt(second_apron_season, k) for k in range(1, 5)]})

    # ---------------- extensions ----------------
    def veteran_extension(self, signed_on, seasons_incl_options, last_salary=None, new_season=None, eaps=None, yos=None,
                          last_season=None, today=None, deemed=None):
        """last_salary: the Regular Salary of the contract's final season (Art. VII s.7(a)(3)(i)(A)); new_season: the first
        season of the extended term; yos: his years of service by then. The first-year limit is 140% of that salary (or of
        the estimated average), and no more than his maximum on July 1 of the new season: 25/30/35% of that season's cap,
        or 105% of the final season's salary if greater (Art. II s.7(c)). The maximum is worked out only where that cap is
        set; else its parts are returned. last_season: its window closes the June 30 after it (extension_through_june_30).
        deemed: the date the contract counts as signed, where it is an extension signed between October 2 and the day
        before the season (October 1: Art. VII s.7(a)(A)). today: for the off-season-only rule."""
        if seasons_incl_options <= 2:
            return Result({'eligible': False, 'reason': 'a contract of one or two seasons cannot be extended'}, ['veteran_extension'])
        s = D(deemed or signed_on)
        years = 2 if seasons_incl_options <= 4 else 3
        opens = dt.date(s.year + years, s.month, s.day)
        limits = {'first_year_max': None, 'max_seasons_from_signing': 5}
        if last_salary:
            cands = [1.4 * last_salary] + ([1.4 * eaps] if eaps else [])
            limits['limit_140'], limits['max_105'] = int(max(cands)), int(round(1.05 * last_salary))
            if yos is not None and new_season:
                limits['tier'] = '25%' if yos < 7 else '30%' if yos < 10 else '35%'
                limits['yos_then'], limits['new_season'] = yos, new_season
                if new_season in self.T and self.v(new_season, 'salary_cap'):
                    limits['first_year_max'] = min(limits['limit_140'], self.max_salary(new_season, yos, last_salary).value)
        rules = ['veteran_extension', 'extension_length', 'maximum_salary_extension']
        if deemed and deemed != signed_on:
            rules.append('extension_anniversary')
        if last_season:
            y = int(last_season[:4]) + 1
            limits['closes'] = dt.date(y, 6, 30).isoformat()
            rules.append('extension_through_june_30')
            # more than a year before the July 1 that starts the new term: only July 1 to the day before the season
            limits['offseason_only_before'] = dt.date(y - 1, 7, 1).isoformat()
            if today and D(today) < dt.date(y - 1, 7, 1):
                limits['offseason_only_now'] = True
                rules.append('extension_offseason_only')
        return Result({'eligible_from': opens.isoformat(), **limits}, rules,
                      {'note': 'needs the Estimated Average Player Salary (104.5% of last season\'s average) when that is higher' if not eaps else None})

    def rookie_extension_window(self, fourth_season_start):
        """Fourth season's first regular-season day -> window (opens end of moratorium that summer)."""
        d = D(fourth_season_start)
        opens = dt.datetime(d.year, 7, 6, 12, 0)
        closes = dt.datetime.combine(d - dt.timedelta(days=1), dt.time(18, 0))
        return Result({'opens': opens.isoformat(), 'closes': closes.isoformat(), 'max_seasons_from_signing': 6}, ['rookie_extension', 'extension_length'])

    def meets_higher_max(self, honors_by_season, through_season):
        """honors_by_season: {season: set of {'all_nba', 'dpoy', 'mvp'}}; the three seasons up to through_season."""
        last3 = [nxt(through_season, -k) for k in range(3)]
        allnba_dpoy = [bool({'all_nba', 'dpoy'} & honors_by_season.get(s, set())) for s in last3]
        ok = allnba_dpoy[0] or sum(allnba_dpoy) >= 2 or any('mvp' in honors_by_season.get(s, set()) for s in last3)
        return Result(ok, ['higher_max_criteria'])

    def max_salary(self, season, yos, prior_salary=None, higher_tier=None):
        """higher_tier: None | '5th_year_30pct' | 'designated_veteran_35pct' (criteria checked by the caller)."""
        ms = self.T[season]['max_salary']
        if not ms.get('value'):
            raise LookupError(f'no maximum for {season} ({ms.get("status")})')
        tier = '0-6' if yos < 7 else '7-9' if yos < 10 else '10+'
        amt = ms['value'][tier]
        rules = ['maximum_salary']
        if higher_tier:
            amt = max(amt, ms['higher_tiers'][higher_tier])
            rules.append('higher_max_criteria' if higher_tier == '5th_year_30pct' else 'designated_veteran')
        if prior_salary:
            amt = max(amt, int(round(1.05 * prior_salary)))
        return Result(int(amt), rules, {'tier': tier})

    # ---------------- options and free agency ----------------
    def option_deadline(self, option_season, kind, would_be_rfa=False):
        y = int(option_season[:4])
        if kind == 'rookie_team_option':
            return Result(dt.date(y - 1, 10, 31).isoformat(), ['rookie_options'], {'note': 'moves to the next business day if a weekend or holiday'})
        if kind in ('player_option', 'team_option', 'eto'):
            d = dt.date(y, 6, 24) if would_be_rfa else dt.date(y, 6, 29)
            return Result(d.isoformat(), ['option_deadlines'], {'time': '5:00 p.m. ET' if not would_be_rfa else 'before June 25'})
        raise ValueError(kind)

    def free_agent_type(self, yos_at_june30, after_rookie_scale_4th_year, finishing_two_way, qo_made, option_declined=False):
        """option_declined: a first-round pick whose first or second rookie-scale option was not exercised, left out of the
        three-years rule by Art. XI s.4(b) (p.343): he is unrestricted."""
        rfa_eligible = not option_declined and (after_rookie_scale_4th_year or yos_at_june30 <= 3 or finishing_two_way)
        return Result('restricted' if (rfa_eligible and qo_made) else 'unrestricted', ['restricted_fa'],
                      {'rfa_eligible': rfa_eligible})

    def bird_type(self, consecutive_seasons_with_team):
        """Seasons under contract with the team, counting only trades/waiver claims as allowed moves."""
        n = consecutive_seasons_with_team
        t = 'Bird' if n >= 3 else 'Early Bird' if n == 2 else 'Non-Bird'
        return Result(t, ['bird_rights'])

    def bird_first_year_limit(self, season, kind, last_salary, yos, average_salary_prior=None):
        if kind == 'Bird':
            return Result(self.max_salary(season, yos, last_salary).value, ['bird_rights', 'maximum_salary'])
        if kind == 'Early Bird':
            c = [1.75 * last_salary] + ([1.05 * average_salary_prior] if average_salary_prior else [])
            return Result(int(min(max(c), self.max_salary(season, yos, last_salary).value)), ['bird_rights'],
                          {'note': None if average_salary_prior else 'needs last season\'s average player salary'})
        return Result(int(max(1.2 * last_salary, 1.2 * self.min_salary(season, yos))), ['bird_rights'])

    def rookie_qualifying_offer(self, scale_season, pick, fourth_year_salary, starter_criteria=None):
        """Art. XI s.1(e)(ii): fourth-year salary raised by the scale's QO percentage; a pick 10-30 who met the
        Starter Criteria gets the 9th pick's QO; a pick 1-14 who did not gets the lesser of his own or the 15th pick's
        (each computed as if that pick earned 120% of his fourth-year scale amount)."""
        tab = self.T[scale_season]['rookie_scale']['picks']

        def y4(p):
            y1, y2, y3, opt, qo = tab[str(p)]
            return y3 * (1 + opt / 100), qo / 100
        own = fourth_year_salary * (1 + y4(pick)[1])
        if starter_criteria is True and pick >= 10:
            a, q = y4(9)
            return Result(int(round(1.2 * a * (1 + q))), ['qualifying_offer'], {'basis': '9th pick'})
        if starter_criteria is False and pick <= 14:
            a, q = y4(15)
            return Result(int(round(min(own, 1.2 * a * (1 + q)))), ['qualifying_offer'], {'basis': 'lesser of own and 15th pick'})
        return Result(int(round(own)), ['qualifying_offer'], {'basis': 'own'})

    def qualifying_offer_veteran(self, season, last_salary, prior_contract_signed_season, yos):
        pct = 1.35 if prior_contract_signed_season >= '2023-24' else 1.25
        return Result(int(max(pct * last_salary, self.min_salary(season, yos) + 200_000)), ['qualifying_offer'])

    # ---------------- minimum deals ----------------
    # one-year (also 10-day / rest-of-season) minimum contracts: the reimbursed part is not Salary. From 2005 the
    # league reimburses what a 3+ YOS player earns above the 2-YOS minimum; under the 1999 CBA, what a 5+ YOS player
    # earns above the 4-YOS minimum. Before 1999-00 there was no reimbursement.
    MIN_CAP = ((2023, 3, 2, 'minimum_cap_hit'), (2017, 3, 2, 'minimum_cap_hit_2017'), (2011, 3, 2, 'minimum_cap_hit_2011'),
               (2005, 3, 2, 'minimum_cap_hit_2005'), (1999, 5, 4, 'minimum_cap_hit_1999'))

    def min_cap_rule(self, season):
        """(years of service from which it applies, the YOS column it counts at, rule id) or None."""
        y = int(season[:4])
        return next(((f, a, r) for start, f, a, r in self.MIN_CAP if y >= start), None)

    def minimum_deal(self, season, yos, one_year=True):
        pay = self.min_salary(season, yos)
        mc = self.min_cap_rule(season)
        if one_year and mc and yos >= mc[0]:
            cap = self.min_salary(season, mc[1])
            return Result({'paid': pay, 'cap_hit': cap, 'league_reimburses': pay - cap}, [mc[2], 'minimum_salary'])
        return Result({'paid': pay, 'cap_hit': pay, 'league_reimburses': 0}, ['minimum_salary'])

    # ---------------- waived and stretched salary ----------------
    def waived_cap_hits(self, waived_on, remaining, stretch=False):
        """remaining: {season: guaranteed salary still owed}, in order, starting with the season of waiver (if it is
        still being paid) or the next one. Returns {season: amount counted on the team's books}."""
        w = D(waived_on)
        s0 = season_of(w)
        seasons = sorted(remaining)
        if not stretch:
            return Result({s: remaining[s] for s in seasons}, ['waived_salary'])
        if int(s0[:4]) < 2011:
            raise ValueError('no stretch before 2011-12 (waived salary counts in the seasons it was due)')
        rule = 'stretch_2023' if int(s0[:4]) >= 2023 else 'stretch_2011'
        summer = w.month in (7, 8)                 # July 1 - Aug 31: the coming season is stretched too
        keep = {} if summer else {s: remaining[s] for s in seasons if s == s0}
        spread = [s for s in seasons if s not in keep]
        total = sum(remaining[s] for s in spread)
        n = 2 * len(spread) + 1
        first = spread[0] if spread else nxt(s0)
        per = total / n if n else 0
        out = dict(keep)
        for k in range(n):
            out[nxt(first, k)] = out.get(nxt(first, k), 0) + int(round(per))
        return Result(out, ['waived_salary', rule], {'seasons_spread': n, 'per_season': int(round(per))})

    def stretch_allowed(self, season, waived_total_future, proposed):
        cap = self.v(season, 'salary_cap')
        ok = waived_total_future + proposed <= 0.15 * cap
        return Result(ok, ['stretch_2023'], {'limit': int(0.15 * cap)})

    def set_off(self, season_waived, new_pay, yos_at_waiver, stretched_over=None):
        """How much the waiving team's liability (and Team Salary) drops when the player earns new_pay elsewhere."""
        base = self.min_salary(season_waived, 0 if yos_at_waiver == 0 else 1)
        cut = max(0, 0.5 * (new_pay - base))
        if stretched_over:
            return Result({s: int(round(cut / len(stretched_over))) for s in stretched_over}, ['set_off'])
        return Result(int(round(cut)), ['set_off'], {'minimum_subtracted': base})


def _add_months(d, m):
    y, mo = d.year + (d.month - 1 + m) // 12, (d.month - 1 + m) % 12 + 1
    import calendar
    return dt.date(y, mo, min(d.day, calendar.monthrange(y, mo)[1]))
