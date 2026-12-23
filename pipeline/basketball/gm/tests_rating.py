"""tests_rating.py: the player value under every GM Savant grade (rating.py, model_data.py), worked out again from the published files by other
code, and the forecast's new inputs (proj-1.2, instream-1.2).   python3 tests_rating.py"""
import collections, glob, json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import instream, proj  # noqa: E402

PUB = os.path.join(HERE, '..', '..', '..', 'public')
ROWS = json.load(open(os.path.join(HERE, 'out', 'model_seasons.json')))
AT = {(r['id'], r['y']): r for r in ROWS}
BY = collections.defaultdict(dict)
for _r in ROWS:
    BY[_r['id']][_r['y']] = _r
ERA = json.load(open(os.path.join(HERE, 'out', 'era_scale.json')))
MIX = json.load(open(os.path.join(HERE, '..', 'contract_value', 'mix.json')))


class Values(unittest.TestCase):
    def test_since_2005_06_from_the_value_tabs_own_files(self):
        """Rating = box score this season + lineups beyond it, straight from court/<season>.json; value = that over the 25th percentile at his position."""
        files, n = sorted(glob.glob(os.path.join(PUB, 'contract-value', 'court', '*.json'))), 0
        self.assertGreaterEqual(len(files), 22)
        for f in files:
            y, court = int(os.path.basename(f)[:4]) + 1, json.load(open(f))
            rows = [r for r in ROWS if r['y'] == y]
            for r in rows:
                c = court.get(str(r['id']))
                if c and c[3] is not None:
                    self.assertAlmostEqual(r['rating'], c[3] + (c[1] or 0), delta=0.0011, msg=(r['name'], y))
                    n += 1
            floor = {}
            for r in rows:                                    # one floor a position: read back from any two men, it must be the same
                if r['poss'] > 1000:
                    floor.setdefault((r['pos'] or '')[:1], []).append(r['rating'] - 100 * r['value'] / r['poss'])
            self.assertLessEqual(len({round(v, 2) for vs in floor.values() for v in vs}), 8, y)
        self.assertGreater(n, 10000)

    def test_before_that_from_his_card(self):
        """The box score part again, from the numbers on his NBA Savant card and his rate: 1979-80 to 2004-05."""
        cards, n = json.load(open(os.path.join(PUB, 'savant-data.json')))['data'], 0
        (a, b, c, d), w = MIX['start'], MIX['weights']
        for s in ('1983-84', '1990-91', '1995-96', '2002-03'):
            P = {p['id']: [((p['m'].get(k) or {}).get('season') or {}).get('v') for k in ('obpm', 'dbpm')] for p in cards[s]['players']}
            rows = [r for r in ROWS if r['season'] == s and None not in P[r['id']]]
            tot = sum(r['poss'] for r in rows)
            mo, md, ms = (sum(x * r['poss'] for x, r in zip(v, rows)) / tot for v in ([P[r['id']][0] for r in rows], [P[r['id']][1] for r in rows], [r['savant'] for r in rows]))
            for r in rows:
                if r['poss'] < 3000:
                    continue
                o, q = P[r['id']][0] - mo, r['savant'] - ms
                raw = w['off'] * (a * o + c * q) + w['def'] * (b * (P[r['id']][1] - md) + d * q)
                # 400 possessions of what men with his minutes usually are are mixed in: at most an eighth of the way to there
                self.assertLess(abs(r['rating'] - raw), 0.14 * (abs(raw) + 5), (r['name'], s, raw))
                self.assertLessEqual(abs(r['rating']), abs(raw) + 0.75, (r['name'], s))
                n += 1
        self.assertGreater(n, 600)

    def test_the_league_total_is_the_same_every_season(self):
        G = json.load(open(os.path.join(HERE, 'out', 'games.json')))
        tot = collections.Counter()
        for r in ROWS:
            tot[r['season']] += r['valuer']
        for s, v in tot.items():
            if s != max(tot):
                self.assertAlmostEqual(v / len(G[s]) / ERA['reference_total_per_team_season'], 1, delta=0.001, msg=s)

    def test_it_goes_with_winning(self):
        """Each team's players added up against its average margin: with Savant value alone the correlation was .73 (since 2004-05)."""
        import gm5
        import numpy as np
        k = [k for k in gm5.TEAMVAL if k in gm5.MARGIN and k[1] < 2027]
        r = np.corrcoef([gm5.TEAMVAL[x] - gm5.LEAGUE_AVG[x[1]] for x in k], [gm5.MARGIN[x] for x in k])[0, 1]
        print(f'team value against margin: r {r:.3f} over {len(k)} team-seasons')
        self.assertGreater(r, 0.80)

    def test_no_one_is_missing(self):
        self.assertEqual([(r['name'], r['season']) for r in ROWS if r['y'] >= 2006 and r['poss'] > 500 and r['rating'] is None], [])
        # one man, seven seasons, on the page's own scale: the best seasons on file are the ones anyone would name
        top = [r['name'] for r in sorted((r for r in ROWS if r['y'] < 2027), key=lambda r: -r['valuer'])[:12]]
        self.assertTrue({'Michael Jordan', 'LeBron James', 'Nikola Jokić'} <= set(top), top)


class Forecast(unittest.TestCase):
    def m(self, kind, T):
        return json.load(open(os.path.join(HERE, 'out', 'models', f'{kind}_{T}.json')))

    def test_every_version_reads_what_the_code_gives_it(self):
        for kind, first, n, want in (('proj', 1985, len(proj.NAMES), proj.VERSION), ('instream', 2001, len(proj.NAMES + instream.STD_NAMES + instream.MISS_NAMES + instream.PACE_NAMES), instream.VERSION)):
            for T in range(first, 2027):
                m = self.m(kind, T)
                self.assertEqual((m['version'], m['fit_through_season_end'], {len(k['mu']) for k in m['k'].values()}), (f'{want}@{T}', T, {n}))
        bp = {y: r for y, r in BY[203999].items() if y <= 2025}
        self.assertEqual(len(proj.feats(bp, 2025)), len(proj.NAMES))
        self.assertEqual(len(proj.gap_feats(bp, 2025, 1)), len(proj.GAP_NAMES))

    def test_growth_by_hand(self):
        r = {'usg': 29.0, 'poss82': 5000}
        self.assertEqual(proj.growth(21, 100.0, 180.0, 60.0, r, 3.0), [180.0, 1080.0, 80.0, 480.0, 1.0, 10.0, 60.0, 30.0])
        self.assertEqual(proj.growth(30, 100.0, 180.0, 60.0, r, 3.0)[1:4], [0, 0.0, 0.0])                  # past 27 his best season adds no room to grow
        self.assertEqual(proj.growth(21, 0.0, 0.0, 0.0, {'usg': 29.0, 'poss82': 500}, 0.0)[5], 5.0)       # half a sample, half the word

    def test_only_what_was_known(self):
        """Every later season and every later injury taken out: the numbers on the day are the same."""
        for pid, y in ((203999, 2018), (201142, 2019), (1630175, 2023), (202681, 2024)):
            full = {k: v for k, v in BY[pid].items() if k <= y}
            self.assertEqual(proj.feats(BY[pid], y)[:11], proj.feats(full, y)[:11])
        day = next(d for i, d in proj.injuries()[2019].items() if i == 202691)                            # Klay Thompson, June 13, 2019
        self.assertEqual((proj.is_torn(202691, 2019, '2019-06-13'), proj.is_torn(202691, 2019, '2019-07-06')), (day < '2019-06-13', True))

    def test_a_tear_is_a_share_of_the_healthy_forecast(self):
        import snapshots as SN
        class Flat:                                                                                         # everyone is forecast 100 a season
            def predict(self, x):
                return [1.0], [100.0]
        men = [p for p in proj.injuries()[2019] if 2019 in BY.get(p, {})]
        gave = [BY[p][2019 + k][proj.VKEY] if 2019 + k in BY[p] else 0.0 for p in men for k in (1, 2)]
        old = proj.injuries
        proj.injuries = lambda: {2019: dict.fromkeys(men, '2019-05-01')}
        try:
            got = proj.torn_shares(BY, {1: Flat(), 2: Flat()}, 2021)
            none = proj.torn_shares(BY, {1: Flat(), 2: Flat()}, 2019)
        finally:
            proj.injuries = old
        n = 100 * len(men)
        self.assertEqual(got, [round((sum(g) + proj.TORN_PULL) / (n + proj.TORN_PULL), 4) for g in (gave[::2], gave[1::2])])
        self.assertEqual(none, [1.0, 1.0])                                                                  # nothing had come of any of them yet
        before, after = (SN.project(201142, d)['expected'] for d in ('2019-06-09', '2019-07-07'))           # Kevin Durant tore his Achilles on June 10, 2019
        first, later = self.m('proj', 2019)['torn']
        self.assertLess(first, later)
        for k, (b, x) in enumerate(zip(before[:8], after)):
            self.assertAlmostEqual(x, b * (later if k else first), delta=0.11)

    def test_a_season_sat_out(self):
        import snapshots as SN
        s = SN.project(201142, '2020-11-20')                                                               # Kevin Durant, a season missed
        self.assertEqual((s['basis'], s['origin_season'], s['seasons_out'], s['expected'][0]), ('projection', 2019, 1, None))
        self.assertLess(s['expected'][1], 0.8 * SN.project(201142, '2019-06-01')['expected'][1])
        back = SN.project(201142, '2021-02-10')                                                            # and playing again: read by what he is doing
        self.assertEqual((back['basis'], back['origin_season'], back['seasons_out'], back['inputs']['back']), ('projection with the season so far', 2020, 1, 1.0))
        self.assertGreater(back['expected'][0], s['expected'][1])

    def test_what_he_is_giving_by_hand(self):
        names = proj.NAMES + instream.STD_NAMES + instream.MISS_NAMES
        x = [0.0] * len(names)
        for n, v in (('rate3', 2.0), ('load3', 4.0), ('share', 0.25), ('poss_k', 1.5), ('played', 1.0), ('pts100', 10.0)):
            x[names.index(n)] = v
        w = [1.0, 0.5] + [0.0] * (len(instream.WORTH_COLS) - 1)                                             # 1 + half of 10 points per 100 over the league: 6
        got = instream.pace(x, w)
        for a, b in zip(got, (90.0, 4.0, 10 * 4 * (1.5 + 1) / 0.5, 10 * 4 * 6.0, 10 * 2 * 5.0)):               # 1,500 possessions of 6, 1,500 of the 2 he was
            self.assertAlmostEqual(a, b)
        x[names.index('played')] = 0.0
        self.assertEqual([round(v, 6) for v in instream.pace(x, w)[:2]], [0, 2.0])                         # not played yet: what he was


class SmallSamples(unittest.TestCase):
    def test_little_by_hand(self):
        r = {'poss82': 500.0}
        l, young, pick, years, both = proj.little(r, None, None, 20, 1, 1)
        self.assertEqual((l, young, years), (0.75, 0.75 * 7, 0.0))
        self.assertAlmostEqual(pick, 0.75 * 4.1108739)
        self.assertAlmostEqual(both, 0.75 * 7 * 4.1108739 / 10)
        self.assertEqual(proj.little({'poss82': 2500.0}, None, None, 20, 1, 1), [0.0] * 5)                # enough on file: nothing changes
        self.assertEqual(proj.little(r, r, r, 30, None, 3), [0.25, 0.0, 0.0, 0.5, 0.0])

    def test_a_grade_that_leans_on_one_says_so(self):
        import grade as G
        D = json.load(open(os.path.join(HERE, 'out', 'gm_decisions.json')))
        said = [d for d in D if any(x.startswith('small sample') for x in d['low_confidence'])]
        print(len(said), 'grades lean on a small sample')
        self.assertTrue(said)
        for d in said[:: max(1, len(said) // 40)]:
            mine = [a for a in (d.get('in') or []) + (d.get('out') or []) + [d.get('asset')] if a and a.startswith('player:')]
            day, ok = d.get('date'), 0
            for a in mine:
                n = sum(r['poss82'] for y, r in G.SN.BY.get(G.pid_of(a), {}).items() if G.SN.origin(day) - 3 < y <= G.SN.origin(day))
                ok += n < proj.ENOUGH and abs(G.pv_total(a, day, G.season_of(day))[0]) >= G.LEANS
            self.assertGreater(ok, 0, (d['date'], d['team'], d['low_confidence']))


class RosterOnTheDay(unittest.TestCase):
    """What a team's pick is likely to be reads its roster on the day beside its last record, this season and the next."""

    def test_lebron_goes_home(self):
        import snapshots as SN
        before, after = SN.outlook(2015, '2014-07-10')['CLE'][0], SN.outlook(2015, '2014-07-12')['CLE'][0]
        self.assertLess(before, 0.46)
        self.assertGreater(after, before + 0.08)
        self.assertLess(SN.outlook(2015, '2014-07-10')['MIA'][0], SN.outlook(2015, '2014-06-25')['MIA'][0] - 0.10)        # he opted out: a free agent from June 30

    def test_only_what_was_known(self):
        import snapshots as SN
        self.assertEqual(SN.outlook(2017, '2014-07-12'), {})                                               # two seasons on: the record alone
        self.assertEqual(SN.outlook(1989, '1988-10-01'), {})                                               # too few seasons to learn from
        rows, keep = SN._outlook_rows, [r for r in SN._outlook_rows() if r[0] <= 2010]
        a = SN.outlook_fit(2010, 1)
        SN._outlook_rows = lambda: keep
        SN.outlook_fit.cache_clear()
        try:
            self.assertEqual(SN.outlook_fit(2010, 1), a)
        finally:
            SN._outlook_rows = rows
            SN.outlook_fit.cache_clear()

    def test_it_helps(self):
        """Each season's weights from earlier ones only: the win share a season ahead is missed by less than on the record alone."""
        import numpy as np
        import snapshots as SN
        e = [[], []]
        for y, a, z, r in SN._outlook_rows():
            f = SN.outlook_fit(y - 1, 0)
            q = np.array([(b, s[0] - 0.5) for x, b, _, s in SN._outlook_rows() if x < y])
            if f and r[0] is not None:
                k = float((q[:, 0] @ q[:, 1]) / (q[:, 0] @ q[:, 0]))
                e[0].append((k * a - r[0] + 0.5) ** 2)
                e[1].append((f[0] * a + f[1] * z[0] - r[0] + 0.5) ** 2)
        print(f'win share missed by {np.sqrt(np.mean(e[0])):.4f} on the record, {np.sqrt(np.mean(e[1])):.4f} with the roster, {len(e[0])} team-seasons')
        self.assertLess(np.mean(e[1]), 0.93 * np.mean(e[0]))


class SeasonUnderWay(unittest.TestCase):
    """B482: today's projections left out the season being played, and counted it whole on top of the games already played."""

    @classmethod
    def setUpClass(cls):
        import grade
        cls.G, cls.SN, cls.now = grade, grade.SN, proj.LAST_COMPLETE + 1
        if cls.now not in grade.SN.SEASON_START or grade.TODAY < grade.SN.SEASON_START[cls.now]:
            raise unittest.SkipTest('no season under way')

    def test_it_is_under_way(self):
        SN, y = self.SN, self.now
        self.assertEqual((SN.in_season(SN.SEASON_START[y]), SN.in_season(self.G.TODAY), SN.in_season(f'{y - 1}-09-01')), (y, y, None))
        self.assertEqual((SN.in_season(f'{y - 1}-05-20'), SN.in_season('2016-02-01'), SN.in_season('2016-07-10')), (None, 2016, None))        # a finished one ends at its last game
        days = [d for d in SN.game_days(y) if d < self.G.TODAY]
        self.assertAlmostEqual(SN.season_share(y, self.G.TODAY), len(days) / max(len(SN.game_days(y)), sorted(len(SN.game_days(k)) for k in (y - 3, y - 2, y - 1))[1]))
        self.assertEqual((SN.season_share(2016, '2016-06-01'), SN.season_share(2016, '2015-10-01')), (1, 0))

    def test_todays_forecast_reads_it_and_counts_what_is_left(self):
        G, y = self.G, self.now
        both = [0.0, 0.0]
        for (pid, yy), v in G.VAL.items():
            if yy == y and isinstance(pid, int) and (pid, y - 1) in G.VAL:
                s, snap = G.pv_player_seasons(pid, G.TODAY)
                self.assertEqual(snap['basis'], 'projection with the season so far', pid)
                self.assertAlmostEqual(s[y], snap['expected'][0] * (1 - self.SN.season_share(y, G.TODAY)), places=6)
                both[0] += v + s[y]
                both[1] += G.VAL[(pid, y - 1)]
        print(f'so far and to come {both[0]:.0f}, the same men last season {both[1]:.0f}')
        self.assertLess(abs(both[0] / both[1] - 1), 0.15)                                                 # one season, not one and a third


if __name__ == '__main__':
    unittest.main()
