"""Checks for the Dec 8 2026 bug squash, wave 3: NBA Coaching Savant's career card, Leaders, record, bio
and tree (B01, B02, B03, B04, B05, B08, B16, B18, B19, B20, B21, B22, B23, B25, B28, B29). Offline: bio blocks
written in Basketball-Reference's shape (BIO, below) and made-up seasons. Each check fails on the bug it
is named for.

    python3 pipeline/basketball/tests_bug_squash_3.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "coaching"))
sys.path.insert(0, os.path.join(HERE, ".."))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))


class B04(unittest.TestCase):
    """One ordinal rule, Python and JavaScript alike: "2nd", "22nd", "92nd", "11th", "111th"."""

    def test_python_table(self):
        from ordinal import ordinal
        want = {1: "1st", 2: "2nd", 3: "3rd", 4: "4th", 11: "11th", 12: "12th", 13: "13th", 21: "21st", 22: "22nd",
                23: "23rd", 92: "92nd", 99: "99th", 101: "101st", 111: "111th", 112: "112th", 113: "113th", 122: "122nd"}
        self.assertEqual({n: ordinal(n) for n in want}, want)
        self.assertEqual(ordinal(None), "—")
        self.assertEqual(ordinal(91.6), "92nd")

    def test_python_and_javascript_agree(self):
        from ordinal import ordinal
        js = subprocess.run(["node", "--input-type=module", "-e",
                             f"import {{ ordinal }} from '{ROOT}/api/_core.js'; console.log(JSON.stringify(Array.from({{length: 250}}, (_, i) => ordinal(i + 1))))"],
                            capture_output=True, text=True, check=True).stdout
        self.assertEqual(json.loads(js), [ordinal(n) for n in range(1, 251)])

    def test_scouting_lines_use_it(self):
        import modules as MD
        import config as CF
        s = next(x for x in CF.STATS if x["key"] == "pace")
        lines = MD.scouting({"pace": (101.0, 300, 3)}, {"pace": 92}, {"pace": 116}, "X")
        self.assertIn("92nd percentile", lines[0]["text"])
        lines = MD.scouting_season({"pace": (101.0, 41)}, {"pace": 2}, {"pace": 30}, "2026-27", 41)
        self.assertIn("2nd percentile", lines[0]["text"])
        self.assertEqual(s["group"], lines[0]["group"])

    def test_no_hand_written_suffix_left(self):
        """The coaching pipeline and connector write no "{p}th" of their own."""
        import re
        for rel in ("pipeline/basketball/coaching/modules.py", "api/_bcoaching.js", "api/_basketball-ext.js", "pipeline/news/wce_line.py",
                    "pipeline/cfb/value.py", "pipeline/college/coaching/build.py"):
            src = open(os.path.join(ROOT, rel)).read()
            self.assertIsNone(re.search(r"\}th\b|\.0f\}th", src), rel)


# Bio blocks written by hand in the shape of a Basketball-Reference coach page's header (#meta, one
# "<strong>Label:</strong>" paragraph per field, the "More coach info" button and its inline menu script, then
# the ad block). The facts are the coaches'; the markup is ours, not copied from the site (the repo is public).
MENU = ('<button id="meta_more_button" class="opener">More coach info</button>\n<script>\n// see sr.menus.js:sr_menus_checkInfoCookie\n'
        'function sr_menus_checkInfoCookie_inline(browserType) { var el = document.getElementById("info"); if (!el) { return; } }\n</script>\n')
BIO = {
    "johnsmi99c": '<div id="meta"><div class="nothumb"><h1><span>Mitch Johnson</span></h1>\n'
                  '<p><strong>Born:</strong> <span id="necro-birth" data-birth="1986-11-29">November 29, 1986</span> in Seattle, Washington</p>\n'
                  + MENU + '</div></div><div class="adblock"></div>',
    "riverdo01c": '<div id="meta"><div><h1><span>Doc Rivers</span></h1>\n<p><strong>Glenn Anton Rivers</strong> (Doc)</p>\n'
                  '<p><strong>Born:</strong> <span id="necro-birth" data-birth="1961-10-13">October 13, 1961</span> in Chicago, Illinois</p>\n'
                  '<p>\n  <strong>\n    High School:\n  </strong>\n    Proviso East in Maywood, Illinois\n</p>\n'
                  '<p><strong>College:</strong> Marquette</p>\n'
                  '<p><strong>Relatives</strong>: Son&nbsp;<a href="/players/r/riverau01.html">Austin&nbsp;Rivers</a></p>\n'
                  '<p><strong>Hall of Fame:</strong> Inducted as Coach in 2026</p>\n'
                  '<p><strong>As Player:</strong> 864 G, 10.9 PPG, 3.0 RPG, 5.7 APG (<a href="/players/r/riverdo01.html">Full Record</a>)</p>\n'
                  + MENU + '</div></div><div class="adblock"></div>',
    "cartefr01c": '<div id="meta"><div class="nothumb"><h1><span>Fred Carter</span></h1>\n'
                  '<p><strong>Born:</strong> <span id="necro-birth" data-birth="1945-02-14">February 14, 1945</span> in Philadelphia, Pennsylvania</p>\n'
                  '<p>\n  <strong>\n    High Schools:\n  </strong>\n    Benjamin Franklin in Philadelphia, Pennsylvania,\n    Temple Prep in Philadelphia, Pennsylvania\n</p>\n'
                  '<p><strong>College:</strong> Mount St. Mary\'s University</p>\n'
                  '<p><strong>As Player:</strong> 611 G, 15.2 PPG, 3.9 RPG, 3.5 APG (<a href="/players/c/cartefr01.html">Full Record</a>)</p>\n'
                  + MENU + '</div></div><div class="adblock"></div>',
}


class B03(unittest.TestCase):
    """The bio reads each labelled paragraph: no menu script, no "Relatives" in a college, no high schools
    in a birthplace."""

    def parse(self, slug):
        import br_coaches as BC
        return BC.parse_coach("<html><body>" + BIO[slug] + "</body></html>", slug)

    def test_mitch_johnson(self):
        c = self.parse("johnsmi99c")
        self.assertEqual(c["birthplace"], "Seattle, Washington")
        self.assertEqual(c["name"], "Mitch Johnson")

    def test_doc_rivers(self):
        c = self.parse("riverdo01c")
        self.assertEqual(c["college"], "Marquette")
        self.assertEqual(c["high_school"], "Proviso East in Maywood, Illinois")
        self.assertEqual(c["birthplace"], "Chicago, Illinois")
        self.assertTrue(c["hof"])
        self.assertEqual(c["player_games"], 864)

    def test_two_high_schools(self):
        c = self.parse("cartefr01c")
        self.assertEqual(c["birthplace"], "Philadelphia, Pennsylvania")
        self.assertTrue(c["high_school"].startswith("Benjamin Franklin in Philadelphia, Pennsylvania"))

    def test_no_page_code_in_any_field(self):
        for slug in ("johnsmi99c", "riverdo01c", "cartefr01c"):
            c = self.parse(slug)
            for k in ("birthplace", "college", "high_school"):
                v = c.get(k) or ""
                for junk in ("More coach info", "sr_menus", "function", "Relatives", "&nbsp;", "High Schools"):
                    self.assertNotIn(junk, v, (slug, k))


class B20(unittest.TestCase):
    """A stat's direction matches its words: "Negative is good" or "Lower is better" ranks low values high,
    and a "how much" stat ranks more of what its label names higher (NBA and college configs)."""

    def check(self, stats):
        import re
        for s in stats:
            w = (s["what"] + " " + s["formula"]).lower()
            says_low = bool(re.search(r"negative is good|lower is better", w))
            if s["kind"] == "much" and s["unit"] != "rank":      # a rank counts down: 1st is the most (class_rank)
                self.assertFalse(s["lower"], f"{s['key']}: a tendency ranks more of it higher")
            elif says_low:
                self.assertTrue(s["lower"], f"{s['key']}: says lower is better but ranks higher values higher")

    def test_nba(self):
        import config as CF
        self.check(CF.STATS)
        self.assertTrue(CF.BY_KEY["run_stop"]["lower"])
        self.assertFalse(CF.BY_KEY["sec_poss"]["lower"])

    def test_college(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("ccfg", os.path.join(ROOT, "pipeline", "college", "coaching", "config.py"))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        self.check(m.STATS)


def seasons_of(rows):
    """[(season, team, coach, games, {key: (value, n)})] -> values, games_of."""
    values, games = {}, {}
    for season, team, coach, g, vals in rows:
        values[(season, team, coach)] = vals
        games[(season, team, coach)] = g
    return values, games


class B01B08(unittest.TestCase):
    """Career percentiles are season by season: a coach at the same place in every season's pool keeps that
    place whatever the league did, where ranking raw career values put the modern coach far above."""

    def league(self):
        # two eras: 1997-98 everyone's pace is 90-94, 2025-26 everyone's is 98-102; "old" and "new" sit in the
        # middle of their seasons (92 and 100), each team 82 games
        rows = []
        for i, p in enumerate([90, 91, 92, 93, 94]):
            rows.append(("1997-98", f"T{i}", "old" if p == 92 else f"o{i}", 82, {"pace": (float(p), 82)}))
        for i, p in enumerate([98, 99, 100, 101, 102]):
            rows.append(("2025-26", f"T{i}", "new" if p == 100 else f"n{i}", 82, {"pace": (float(p), 82)}))
        return seasons_of(rows)

    def test_middle_of_each_season_is_the_middle(self):
        import modules as MD
        values, games = self.league()
        pl = MD.season_placements(values, games)
        first = lambda key: "1996-97"   # noqa: E731
        old = MD.career_season_pct([k for k in values if k[2] == "old"], values, pl, games, first)
        new = MD.career_season_pct([k for k in values if k[2] == "new"], values, pl, games, first)
        self.assertEqual(old["pace"][0], 50)
        self.assertEqual(new["pace"][0], 50)
        # what the old rule did: raw values ranked across the two coaches
        raw = MD.pct_rank([("old", 92.0), ("new", 100.0)])
        self.assertGreater(raw["new"], raw["old"])

    def test_a_full_season_gets_its_season_percentile(self):
        import modules as MD
        values, games = self.league()
        pl = MD.season_placements(values, games)
        sp = MD.season_percentiles({(k[1], k[2]): v for k, v in values.items() if k[0] == "2025-26"},
                                   {(k[1], k[2]): games[k] for k in values if k[0] == "2025-26"})
        for k in values:
            if k[0] == "2025-26":
                self.assertEqual(pl[k]["pace"], sp[(k[1], k[2])]["pace"])

    def test_a_short_stint_is_placed_against_the_season(self):
        import modules as MD
        values, games = self.league()
        values[("2025-26", "T9", "short")] = {"pace": (103.0, 12)}
        games[("2025-26", "T9", "short")] = 12
        pl = MD.season_placements(values, games)
        self.assertEqual(pl[("2025-26", "T9", "short")]["pace"], 99)       # above every full season
        self.assertNotIn(("2025-26", "T9", "short"), [k for k in values if games[k] >= 41 and "short" in k[2]])

    def test_weighted_by_games_inside_the_window(self):
        import modules as MD
        values = {("2001-02", "A", "c"): {"ato": (1.2, 30)}, ("2003-04", "A", "c"): {"ato": (1.0, 60)},
                  ("2004-05", "A", "c"): {"ato": (0.9, 30)}}
        games = {k: 82 for k in values}
        pl = {("2001-02", "A", "c"): {"ato": 99}, ("2003-04", "A", "c"): {"ato": 80}, ("2004-05", "A", "c"): {"ato": 20}}
        got = MD.career_season_pct(list(values), values, pl, games, lambda key: "2002-03")
        self.assertEqual(got["ato"], (round((80 * 60 + 20 * 30) / 90), 2))   # the 2001-02 season is outside, events weight


class B18(unittest.TestCase):
    """3+ seasons and 150+ games inside the stat's own window."""

    def test_window_sample(self):
        import modules as MD
        keys = [("1998-99", "NYK", "c"), ("2001-02", "NYK", "c"), ("2002-03", "NYK", "c"), ("2003-04", "NYK", "c")]
        games = {keys[0]: 50, keys[1]: 82, keys[2]: 82, keys[3]: 39}
        self.assertEqual(MD.window_sample(keys, games, "1996-97"), (4, 253))
        self.assertEqual(MD.window_sample(keys, games, "2002-03"), (2, 121))    # Don Chaney's case: not ranked there

    def test_build_reads_the_window(self):
        src = open(os.path.join(HERE, "coaching", "build.py")).read()
        self.assertIn("stat_ok = {(slug, key) for slug in eligible for key in CF.BY_KEY if in_window(slug, first_of(key))}", src)
        self.assertNotIn("hc_seasons.get(slug, 0) >= CF.MIN_CAREER_SEASONS", src)


class B25(unittest.TestCase):
    """Tempo control is a slope, bounded where a mean of ratios ran to 197%."""

    def test_close_usual_paces_do_not_blow_it_up(self):
        import cts as CT
        rows = [dict(pace=100.0, own_pace_prior=101.0, opp_pace_prior=100.0, tempo_vs_expected=0.0),   # ratio 0
                dict(pace=99.0, own_pace_prior=98.0, opp_pace_prior=97.0, tempo_vs_expected=1.5),     # ratio 2
                dict(pace=90.0, own_pace_prior=100.0, opp_pace_prior=99.0, tempo_vs_expected=-9.5),   # ratio -9
                dict(pace=104.0, own_pace_prior=105.0, opp_pace_prior=95.0, tempo_vs_expected=4.0)]   # ratio 0.9
        t = CT.tempo_control(rows)
        mean_ratio = (0 + 2 - 9 + 0.9) / 4
        self.assertLess(mean_ratio, -1)                      # the old figure: -152%
        self.assertAlmostEqual(t["toward_own"], round((0 * 1 + 2 * 1 - 9 * 1 + 9 * 10) / (1 + 1 + 1 + 100), 3))
        self.assertEqual(t["n"], 4)
        self.assertEqual((t["sxx"], t["sxy"]), (103.0, 83.0))

    def test_no_games_no_figure(self):
        import cts as CT
        self.assertIsNone(CT.tempo_control([])["toward_own"])


class B22(unittest.TestCase):
    """A game with no line on ESPN's game page takes the core odds feed's, chosen the same way."""

    def test_pick_odds(self):
        import gamefile as GF
        core = [{"provider": "ESPN BET - Live Odds", "spread": None}, {"provider": "ESPN BET", "details": "CHI -4.5", "spread": 4.5, "ou": 224.5}]
        self.assertEqual(GF.pick_odds(core), {"provider": "ESPN BET", "home_spread": 4.5, "ou": 224.5})
        self.assertIsNone(GF.pick_odds([]))

    def test_many_books_take_their_median(self):
        """2023-24 lists 11-12 books a game; their median matches the game page's consensus 90% exact, 99% within ½."""
        import gamefile as GF
        books = [{"provider": p, "spread": s, "ou": o} for p, s, o in [("BetfairSportsbook", -4.0, 221.0), ("Caesars Sportsbook (Colorado)", -4.0, 221.5),
                 ("DraftKings", -4.0, 221.0), ("ESPN BET", -3.5, 221.5), ("MGM", -4.5, 221.5), ("Unibet", -2.5, 220.5), ("accuscore", -4.0, 221.0)]]
        self.assertEqual(GF.pick_core_odds(books), {"provider": "median of 7 books", "home_spread": -4.0, "ou": 221.0})
        self.assertEqual(GF.pick_core_odds(books[3:4]), {"provider": "ESPN BET", "home_spread": -3.5, "ou": 221.5})
        self.assertIsNone(GF.pick_core_odds([{"provider": "ESPN BET", "spread": None}]))
        self.assertIn("pick_core_odds(core[", open(os.path.join(HERE, "coaching", "process.py")).read())

    def test_a_season_file_is_read_again_when_the_feed_answers(self):
        import process as P
        old = {"n_games": 1230, "parser": P.parser_version(), "core_odds": 0}
        self.assertFalse(P.stale(old, 1230, 0))
        self.assertTrue(P.stale(old, 1230, 1319))

    def test_core_odds_shape(self):
        import espn_games as G
        real = G.S._get
        try:
            G.S._get = lambda url: {"items": [
                {"provider": {"name": "ESPN Bet - Live Odds", "priority": 1}, "spread": 13.5},
                {"provider": {"name": "ESPN BET", "priority": 0}, "details": "CHI -4.5", "spread": 4.5, "overUnder": 224.5,
                 "homeTeamOdds": {"favorite": False, "moneyLine": 150}, "awayTeamOdds": {"favorite": True, "moneyLine": -175}}]}
            got = G.core_odds("401705008")
        finally:
            G.S._get = real
        self.assertEqual(got, [{"provider": "ESPN BET", "details": "CHI -4.5", "spread": 4.5, "ou": 224.5, "home_fav": False,
                                "away_fav": True, "home_ml": 150, "away_ml": -175}])

    def test_market_stats_need_half_their_games_lined(self):
        import config as CF
        self.assertEqual(set(CF.MARKET_STATS), {"w_spread", "ats", "gap_fav"})
        self.assertEqual(CF.MIN_LINE_SHARE, 0.5)


class B29(unittest.TestCase):
    """The tree: a staff table whose head coach is not of record is left out; the season of a coach's first
    head job counts as served (an in-season promotion); a tie goes to the most recent."""

    def coaches(self):
        return {"borreja99c": dict(name="James Borrego", hc=[dict(season="2014-15", franchise="ORL")], ast=[
                    dict(season="2010-11", franchise="NOP", role="Assistant Coach", lg="NBA"), dict(season="2011-12", franchise="NOP", role="Assistant Coach", lg="NBA"),
                    dict(season="2012-13", franchise="ORL", role="Assistant Coach", lg="NBA"), dict(season="2013-14", franchise="ORL", role="Assistant Coach", lg="NBA"),
                    dict(season="2014-15", franchise="ORL", role="Assistant Coach", lg="NBA")]),
                "willimo01c": dict(name="Monty Williams", hc=[], ast=[]), "vaughja01c": dict(name="Jacque Vaughn", hc=[], ast=[]),
                "silaspa01c": dict(name="Paul Silas", hc=[dict(season="1999-00", franchise="CHA")], ast=[])}

    TEN = [dict(season="2010-11", team="NOP", coach="willimo01c"), dict(season="2011-12", team="NOP", coach="willimo01c"),
           dict(season="2012-13", team="ORL", coach="vaughja01c"), dict(season="2013-14", team="ORL", coach="vaughja01c"),
           dict(season="2014-15", team="ORL", coach="vaughja01c"), dict(season="2014-15", team="ORL", coach="borreja99c"),
           dict(season="1999-00", team="CHA", coach="silaspa01c")]

    def test_borrego(self):
        import modules as MD
        s = MD.suggest_mentors(self.coaches(), self.TEN, {})
        self.assertEqual(s["borreja99c"]["mentor"], "vaughja01c")
        self.assertEqual(s["borreja99c"]["under"][0], ["vaughja01c", 3, ["2012-13", "2013-14", "2014-15"]])

    def test_a_tie_goes_to_the_most_recent(self):
        import modules as MD
        c = self.coaches()
        c["borreja99c"]["ast"] = c["borreja99c"]["ast"][:4]
        c["borreja99c"]["hc"] = [dict(season="2018-19", franchise="CHA")]
        s = MD.suggest_mentors(c, self.TEN[:4], {})
        self.assertEqual(s["borreja99c"]["mentor"], "vaughja01c")       # 2 and 2: Vaughn is the later

    def test_in_his_first_season_only_the_coach_before_him(self):
        """Bob Staak, Washington 1996-97: one game between Jim Lynam (fired Feb 3) and Bernie Bickerstaff (Feb 11)."""
        import modules as MD
        coaches = {"staakbo99c": dict(name="Bob Staak", hc=[dict(season="1996-97", franchise="WAS")],
                                      ast=[dict(season="1996-97", franchise="WAS", role="Assistant Coach", lg="NBA")]),
                   "lynamji99c": dict(name="Jim Lynam", hc=[], ast=[]), "bickebe99c": dict(name="Bernie Bickerstaff", hc=[], ast=[])}
        ten = [dict(season="1996-97", team="WAS", coach="lynamji99c", first="1996-11-01"), dict(season="1996-97", team="WAS", coach="staakbo99c", first="1997-02-05"),
               dict(season="1996-97", team="WAS", coach="bickebe99c", first="1997-02-11")]
        s = MD.suggest_mentors(coaches, ten, {})["staakbo99c"]
        self.assertEqual(s["mentor"], "lynamji99c")
        self.assertFalse(s["tie"])
        self.assertEqual(s["later"], [["bickebe99c", 1, ["1996-97"]]])

    def test_a_staff_table_of_another_season_is_left_out(self):
        import registry as RG
        nba = {"1999-00": {"CHA": [dict(name="Monty Williams", role="Head Coach", head=True, nba_id=1),
                                   dict(name="James Borrego", role="Assistant Coach", head=False, nba_id=2)]},
               "2012-13": {"ORL": [dict(name="Jacque Vaughn", role="Head Coach", head=True, nba_id=3)]},
               "2013-14": {"MEM": [dict(name="David Joerger", role="Head Coach", head=True, nba_id=4)]}}
        coaches = dict(self.coaches(), joergda01c=dict(name="Dave Joerger", hc=[dict(season="2013-14", franchise="MEM")], ast=[]))
        skip = RG.staff_mismatches(nba, coaches, self.TEN)
        self.assertEqual(skip, {("1999-00", "CHA")})                    # Joerger's "David" is the same man
        staff = RG.build_staff(coaches, nba, ["1999-00"], skip)
        self.assertNotIn("CHA", staff.get("1999-00", {}))

    def test_borrego_override_names_its_source(self):
        import coach_tree_nba as TREE
        o = TREE.OVERRIDES["borreja99c"]
        self.assertEqual(o["mentor"], "popovgr99c")
        self.assertTrue(o["source"].startswith("https://"))
        self.assertTrue(o["unconfirmed"])


class Gate(unittest.TestCase):
    """refresh_live.pages_check, the nightly red light for B22, B02/B23 and B01/B08: quiet on a sound build,
    a problem for each planted fault."""

    def public(self, spread=4.5, at=(113, 70), pct=74, order=(75, 25), gseason="2025-26"):
        import gzip
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, "bcs", "c")); os.makedirs(os.path.join(d, "bcs", "data", "games"))
        rows = [["RS", spread if i % 10 else spread, f"g{i}"] for i in range(40)] + [["PO", None if spread is None else 2.5, "p1"]]
        if spread == "few":
            rows = [["RS", 4.5 if i < 30 else None, f"g{i}"] for i in range(40)]
        gzip.open(os.path.join(d, "bcs", "data", "games", f"{gseason}.json.gz"), "wt").write(json.dumps({"columns": ["type", "spread", "gid"], "rows": rows}))
        json.dump({"coaches": [{"id": "johnsmi99c"}], "leaders": [{"id": "pace", "rows": [{"name": "A", "pct": order[0]}, {"name": "B", "pct": order[1]}]}]},   # a pool of 2: 75 and 25
                  open(os.path.join(d, "bcs", "index.json"), "w"))
        json.dump({"seasons": [{"season": "2024-25", "team": "SAS", "g": 77}, {"season": "2025-26", "team": "SAS", "g": 82}, {"season": "2026-27", "team": "SAS", "g": 24}],
                   "career": {"w": 113, "l": 70, "pw": 0, "pl": 0, "all_time": {"w": at[0], "l": at[1], "pw": 0, "pl": 0}, "stats": {"pace": {"v": 100.5, "pct": pct, "pool": 116}}}},
                  open(os.path.join(d, "bcs", "c", "johnsmi99c.json"), "w"))
        return d

    def test_sound(self):
        import refresh_live as RL
        self.assertEqual(RL.pages_check(self.public(), "2025-26"), [])

    def test_lines_missing(self):
        import refresh_live as RL
        got = RL.pages_check(self.public(spread="few"), "2025-26")
        self.assertEqual(len(got), 1)
        self.assertIn("2025-26: lines on 30 of 40 team-games", got[0])
        self.assertEqual(RL.pages_check(self.public(spread="few", gseason="2014-15"), "2026-27"), [])     # no line before 2015-16
        # every season in the build, whatever the refresh season (F5: a full build without the odds fetch)
        self.assertIn("2025-26: lines on 30 of 40", RL.pages_check(self.public(spread="few"), "2026-27")[0])

    def test_a_season_s_first_nights_may_miss_a_few(self):
        import gzip
        import refresh_live as RL
        d = self.public()
        rows = [["RS", 4.5, f"g{i}"] for i in range(16)] + [["RS", None, "g16"], ["RS", None, "g17"]]
        gzip.open(os.path.join(d, "bcs", "data", "games", "2026-27.json.gz"), "wt").write(json.dumps({"columns": ["type", "spread", "gid"], "rows": rows}))
        self.assertEqual(RL.pages_check(d, "2026-27"), [])       # 2 of 18 unlined: under the slack of 4

    def test_no_spread_column_at_all(self):
        """2023-24 before B22: the table writer drops a column that is empty all season."""
        import gzip
        import refresh_live as RL
        d = self.public()
        gzip.open(os.path.join(d, "bcs", "data", "games", "2025-26.json.gz"), "wt").write(json.dumps({"columns": ["type", "gid"], "rows": [["RS", f"g{i}"] for i in range(10)]}))
        self.assertEqual(RL.pages_check(d, "2025-26"), ["2025-26: lines on 0 of 10 team-games (0.0%; espn_games.py odds 2025-26)"])

    def test_record_behind_the_games(self):
        import refresh_live as RL
        got = RL.pages_check(self.public(at=(95, 67)), "2025-26")
        self.assertEqual(len(got), 1)
        self.assertTrue(got[0].startswith("johnsmi99c: all-time 95-67 is not the books' record (w should be 113"), got)

    def test_percentile_out_of_range_and_board_out_of_order(self):
        import refresh_live as RL
        self.assertEqual(len(RL.pages_check(self.public(pct=0), "2025-26")), 1)
        self.assertIn("board pace: row 2", RL.pages_check(self.public(order=(25, 75)), "2025-26")[0])


class Review(unittest.TestCase):
    """The independent review of wave 3 (F1-F6) and the plants it got past every check with."""

    def kerr(self):
        """GSW 2015-16 and 2016-17 in miniature: Walton acting for Kerr (39-4), Brown acting through three rounds
        of 2016-17 (10-0, credited to Kerr), Kerr back for the Finals."""
        S = lambda opp, w, l: dict(opp=opp, w=w, l=l)   # noqa: E731
        R = {("2015-16", "GSW", "walton"): dict(g=43, w=39, l=4, pg=0, pw=0, pl=0, series=[]),
             ("2015-16", "GSW", "kerr"): dict(g=39, w=34, l=5, pg=24, pw=15, pl=9, series=[S("HOU", 4, 1), S("POR", 4, 1), S("OKC", 4, 3), S("CLE", 3, 4)]),
             ("2016-17", "GSW", "kerr"): dict(g=82, w=67, l=15, pg=6, pw=6, pl=0, series=[S("POR", 2, 0), S("CLE", 4, 1)]),
             ("2016-17", "GSW", "brown"): dict(g=0, w=0, l=0, pg=10, pw=10, pl=0, series=[S("POR", 2, 0), S("UTA", 4, 0), S("SAS", 4, 0)])}
        last = {("2015-16", "GSW", "walton"): "2016-01-20", ("2015-16", "GSW", "kerr"): "2016-06-19",
                ("2016-17", "GSW", "kerr"): "2017-06-12", ("2016-17", "GSW", "brown"): "2017-05-22"}
        acting = {("2015-16", "GSW", "walton"): "kerr", ("2016-17", "GSW", "brown"): "kerr"}
        cred = [dict(season="2015-16", team="GSW", coach="walton", g=43, w=39, l=4, pg=0, pw=0, pl=0),
                dict(season="2016-17", team="GSW", coach="brown", g=0, w=0, l=0, pg=10, pw=10, pl=0)]
        return R, last, acting, cred

    def test_f1_a_split_title_run_is_a_title_and_goes_to_the_coach_of_record(self):
        import modules as MD
        R, last, acting, _ = self.kerr()
        tk = {}
        for k in R:
            tk.setdefault((k[0], k[1]), []).append(k)
        ch = MD.champions(tk, R.get, last.get)
        self.assertEqual(ch, {("2016-17", "GSW"): ("2016-17", "GSW", "kerr")})       # 2015-16 lost the Finals
        self.assertFalse(R[("2016-17", "GSW", "kerr")]["series"].__len__() >= 4)      # what "rounds >= 4" read

    def test_f1_the_books_record(self):
        import modules as MD
        R, last, acting, cred = self.kerr()
        kerr = MD.book_record([k for k in R if k[2] == "kerr"], R.get, acting.get, cred, [], 1, None)
        self.assertEqual((kerr["w"], kerr["l"], kerr["seasons"], kerr["titles"]), (34 + 67 + 39, 5 + 15 + 4, 2, 1))
        self.assertEqual((kerr["pw"], kerr["pl"]), (15 + 6 + 10, 9 + 0 + 0))                   # Brown's 10-0 is Kerr's in the books
        self.assertEqual([x["acting"] for x in kerr["acting_in"]], ["walton", "brown"])
        walton = MD.book_record([("2015-16", "GSW", "walton")], R.get, acting.get, [], [], 0, None)
        self.assertEqual((walton["w"], walton["l"], walton["seasons"]), (0, 0, 0))
        self.assertEqual(walton["acting_out"][0]["credited"], "kerr")
        pre = [dict(season="1990-91", g=82, w=50, l=32, pg=17, pw=15, pl=2, remarks="NBA Champions")]
        old = MD.book_record([("2015-16", "GSW", "walton")], R.get, acting.get, [], pre, 0, None)
        self.assertEqual((old["w"], old["titles"], old["before"]), (50, 1, ["1990-91"]))

    def test_f6_playoff_seasons_count_a_finished_season_once_its_finals_are_over(self):
        import modules as MD
        R = {("2024-25", "SAS", "j"): dict(pg=0), ("2025-26", "SAS", "j"): dict(pg=0), ("2026-27", "SAS", "j"): dict(pg=12)}
        keys = list(R)
        made, done = MD.playoff_seasons(keys, R.get, lambda k: None, [], "2026-27", "1996-97")
        self.assertEqual((len(made), len(done)), (0, 2))          # in progress: neither
        made, done = MD.playoff_seasons(keys, R.get, lambda k: None, [], None, "1996-97")
        self.assertEqual((len(made), len(done)), (1, 3))          # its Finals over: finished
        made, done = MD.playoff_seasons(keys, R.get, lambda k: "x" if k[0] == "2024-25" else None, [], None, "1996-97")
        self.assertEqual(len(done), 2)                            # an acting stint is the other man's

    def test_f2_f3_career_over_the_window_and_tempo_as_one_slope(self):
        import modules as MD
        values = {("2001-02", "A", "c"): {"winpct": (50.0, 82), "w_talent": (10.0, 82), "tempo_ctl": (90.0, 82)},
                  ("2003-04", "A", "c"): {"winpct": (50.0, 82), "w_talent": (2.0, 82), "tempo_ctl": (40.0, 82)},
                  ("2004-05", "A", "c"): {"winpct": (50.0, 82), "w_talent": (4.0, 82), "tempo_ctl": (20.0, 82)}}
        first = lambda key: {"w_talent": "2003-04", "tempo_ctl": "2002-03"}.get(key, "1996-97")   # noqa: E731
        sxx = {("2003-04", "A", "c"): 300.0, ("2004-05", "A", "c"): 100.0, ("2001-02", "A", "c"): 900.0}
        cv = MD.career([(k, None) for k in values], values, first, lambda k, key: sxx[k] if key == "tempo_ctl" else None)
        self.assertEqual(cv["w_talent"], (3.0, 164, 2))                       # 2001-02 is outside its window
        self.assertEqual(cv["tempo_ctl"], ((40.0 * 300 + 20.0 * 100) / 400, 164, 2))   # Σxy ÷ Σx², games as the sample
        self.assertEqual(MD.career([(k, None) for k in values], values)["w_talent"], (round(16.0 / 3, 4), 246, 3))   # what F3 found

    def test_f4_a_season_of_mostly_wrong_tables_is_dropped_whole(self):
        import registry as RG
        coaches = {"jackson": {"name": "Phil Jackson", "hc": []}, "drew": {"name": "Larry Drew", "hc": []}, "rivers": {"name": "Doc Rivers", "hc": []},
                   "pop": {"name": "Gregg Popovich", "hc": []}, "cleamons": {"name": "Jim Cleamons", "hc": []}, "carlesimo": {"name": "P.J. Carlesimo", "hc": []},
                   "pop2": {"name": "Gregg Popovich", "hc": []}}
        ten = [dict(season="1999-00", team=t, coach=c) for t, c in (("LAL", "jackson"), ("ATL", "carlesimo"), ("BOS", "cleamons"), ("SAS", "pop"))]
        head = lambda n: [dict(name=n, head=True), dict(name="Someone Else", head=False)]   # noqa: E731
        coaches["riley"] = {"name": "Pat Riley", "hc": []}
        ten.append(dict(season="1999-00", team="MIA", coach="riley"))
        nba = {"1999-00": {"LAL": head("Phil Jackson"), "ATL": head("Larry Drew"), "BOS": head("Doc Rivers"), "SAS": head("Gregg Popovich"), "MIA": head("Erik Spoelstra")},
               "2005-06": {"LAL": head("Phil Jackson"), "ATL": head("Larry Drew"), "BOS": head("Doc Rivers"), "SAS": head("Gregg Popovich")}}
        ten += [dict(season="2005-06", team=t, coach=c) for t, c in (("LAL", "jackson"), ("ATL", "drew"), ("BOS", "rivers"), ("SAS", "pop"))]
        bad = RG.staff_mismatches(nba, coaches, ten)
        self.assertEqual({x for x in bad if x[0] == "1999-00"}, {("1999-00", t) for t in ("LAL", "ATL", "BOS", "SAS", "MIA")})   # 3 of 5 wrong
        self.assertEqual({x for x in bad if x[0] == "2005-06"}, set())

    def test_qualification_holds_the_window_the_settle_point_and_the_lines(self):
        """The second review's plants P5-P7: each condition alone keeps a coach off the stat."""
        import modules as MD
        cv = (3.9, 183, 3)
        self.assertTrue(MD.qualifies_for("w_spread", cv, True, 0.9))
        self.assertFalse(MD.qualifies_for("w_spread", cv, False, 0.9))                  # B18 window
        self.assertFalse(MD.qualifies_for("w_spread", (3.9, 60, 3), True, 0.9))         # settle point: 82 games with a line
        self.assertFalse(MD.qualifies_for("w_spread", cv, True, 0.4))                   # B22: lines on under half his games
        self.assertTrue(MD.qualifies_for("pace", (100.0, 183, 3), True, 0.0))           # not a market stat
        self.assertFalse(MD.qualifies_for("net", (2.0, 27, 1), True, 1.0))              # Lon Kruger's 27 games of 82
        src = open(os.path.join(HERE, "coaching", "build.py")).read()
        self.assertIn("return MD.qualifies_for(key, careers[slug].get(key), (slug, key) in stat_ok,", src)

    def test_a_market_stat_s_sample_is_its_lined_games(self):
        import modules as MD
        values = {("2023-24", "A", "c"): {"winpct": (50.0, 82), "w_spread": (2.0, 40), "ats": (55.0, 40)},
                  ("2024-25", "A", "c"): {"winpct": (50.0, 82), "w_spread": (4.0, 82), "ats": (51.0, 82)}}
        cv = MD.career([(k, None) for k in values], values)
        self.assertEqual(cv["w_spread"][1], 122)                     # not 164 games
        self.assertEqual(cv["ats"][1], 122)

    def test_same_coach_needs_the_first_initial(self):
        import registry as RG
        self.assertTrue(RG.same_coach("David Joerger", "Dave Joerger"))
        self.assertFalse(RG.same_coach("Brett Brown", "Mike Brown"))
        self.assertFalse(RG.same_coach("Jeff Van Gundy", "Stan Van Gundy"))

    def test_f5_core_odds_fill_and_the_warning(self):
        import process as PR
        games = [dict(gid="1", odds=None, stype=2), dict(gid="2", odds={"provider": "ESPN BET", "home_spread": -3.0, "ou": 220.0}, stype=2), dict(gid="3", odds=None, stype=2)]
        core = {"1": [{"provider": "ESPN BET", "spread": -5.5, "ou": 231.5}]}
        self.assertEqual(PR.fill_core_odds(games, core), 1)
        self.assertEqual(games[0]["odds"]["home_spread"], -5.5)
        self.assertEqual(games[1]["odds"]["home_spread"], -3.0)                 # the game page's own line stays
        self.assertIsNone(PR.unlined_warning("2023-24", games, 1))
        w = PR.unlined_warning("2023-24", [dict(gid=str(i), odds=None, stype=2) for i in range(20)], 0)
        self.assertIn("espn_games.py odds 2023-24", w)
        self.assertIsNone(PR.unlined_warning("2014-15", [dict(gid="1", odds=None, stype=2)], 0))
        src = open(os.path.join(HERE, "coaching", "process.py")).read()
        self.assertIn("filled = fill_core_odds(games, core)", src)

    def test_placements_flip_lower_is_better_and_hold_the_settle_sample(self):
        import modules as MD
        values, games = {}, {}
        for i, d in enumerate([100.0, 104.0, 108.0, 112.0]):
            k = ("2010-11", f"T{i}", f"c{i}"); values[k] = {"drtg": (d, 82)}; games[k] = 82
        k = ("2010-11", "T9", "few"); values[k] = {"drtg": (95.0, 30)}; games[k] = 30
        pl = MD.season_placements(values, games)
        self.assertGreater(pl[("2010-11", "T0", "c0")]["drtg"], pl[("2010-11", "T3", "c3")]["drtg"])   # fewer points allowed is better
        self.assertEqual(pl[("2010-11", "T9", "few")]["drtg"], 99)               # placed against the pool
        self.assertEqual(pl[("2010-11", "T0", "c0")]["drtg"], 88)                # but not in it: 4 coaches, not 5
        # the season in progress: 10+ games and a quarter of the settle sample
        live = {("2026-27", f"T{i}", f"c{i}"): {"drtg": (100.0 + i, 12)} for i in range(4)}
        live[("2026-27", "T9", "early")] = {"drtg": (90.0, 5)}
        lg = {k: v["drtg"][1] for k, v in live.items()}
        pl = MD.season_placements(live, lg, "2026-27")
        self.assertEqual(pl[("2026-27", "T0", "c0")]["drtg"], 88)


class GateReview(unittest.TestCase):
    """pages_check against the plants the wave 3 review found no check for, one at a time on a sound build."""

    def plant(self, fn):
        d = Gate().public()
        ip, pp = os.path.join(d, "bcs", "index.json"), os.path.join(d, "bcs", "c", "johnsmi99c.json")
        idx, page = json.load(open(ip)), json.load(open(pp))
        page["bio"] = {"birthplace": "Seattle, Washington", "college": None}
        page["scouting"] = [{"text": "Pace: among the most in the pool (92nd percentile of 116 coaches), over 3 seasons."}]
        page["arrivals"] = [{"team": "SAS", "first_season": "2024-25", "last_season": "2026-27", "seasons": ["2024-25", "2025-26", "2026-27"],
                             "rows": {"net": {"v": [1, 2, 3, 4, 5], "p": [1, 2, 3, 4, 5]}}}]
        page["seasons"][-1]["in_progress"] = True
        page["career"]["stats"]["w_spread"] = {"v": 3.9, "n": 183, "pct": 75, "pool": 2}
        page["career"]["stats"]["pace"]["n"] = 183
        page["career"]["all_time"]["titles"] = 0
        page["records"] = [{"season": "2024-25", "team": "SAS", "lg": "NBA", "w": 32, "l": 45, "remarks": None}]
        idx["stats"] = [{"key": "pace", "thr": 41}, {"key": "w_spread", "thr": 82}]
        idx["coaches"][0].update(all_w=113, all_l=70)
        idx["leaders"] += [{"id": "winpct", "rows": [{"id": "johnsmi99c", "name": "Mitch Johnson", "w": 113, "l": 70}]},
                           {"id": "playoff_rate", "rows": [{"id": "johnsmi99c", "name": "Mitch Johnson", "made": 0, "seasons": 2, "display": "0.0% · 0 of 2"}]}]
        idx["meta"] = {"rules": {"min_career_seasons": 3, "min_career_games": 150}, "fixes": []}
        fn(idx, page)
        json.dump(idx, open(ip, "w")); json.dump(page, open(pp, "w"))
        import refresh_live as RL
        return RL.pages_check(d, "2025-26")

    def test_sound(self):
        self.assertEqual(self.plant(lambda idx, page: None), [])

    def test_each_plant_is_caught(self):
        def set_(path, v):
            def f(idx, page):
                o = {"idx": idx, "page": page}
                for k in path[:-1]:
                    o = o[k]
                o[path[-1]] = v
            return f
        plants = {
            "an acting stint not moved": (lambda idx, page: idx["meta"].update(fixes=[{"season": "2025-26", "team": "SAS", "acting": "johnsmi99c", "credited": "popovgr99c"}]), "acting stint"),
            "the Win % board behind the page": (lambda idx, page: idx["leaders"][1]["rows"][0].update(w=95, l=67), "board winpct"),
            "the index behind the page": (lambda idx, page: idx["coaches"][0].update(all_w=95), "index's all_w"),
            "script text in a bio": (lambda idx, page: page["bio"].update(birthplace="Seattle, Washington More coach info // see sr.menus.js"), "bio birthplace"),
            "a bad ordinal": (lambda idx, page: page["scouting"][0].update(text="Pace: 13rd percentile"), "'13rd'"),
            "an arrival on its first season only": (lambda idx, page: page["arrivals"][0].update(seasons=["2024-25"]), "arrival SAS"),
            "a playoff rate counting the season in progress": (lambda idx, page: idx["leaders"][2]["rows"][0].update(made=1, seasons=3), "board playoff_rate"),
            "a market stat ranked on few lines": (lambda idx, page: page["career"]["stats"]["w_spread"].update(n=60), "w_spread: ranked on lines"),
            "a stat ranked outside the B18 window": (lambda idx, page: page["career"]["stats"]["pace"].update(first="2025-26"), "inside its window"),
            "a stat ranked under its settle point": (lambda idx, page: page["career"]["stats"]["pace"].update(n=30), "under its settle point of 41"),
            "a title on neither his rows nor the books": (lambda idx, page: page["career"]["all_time"].update(titles=1), "1 titles against 0"),
            "a title the books do not have": (lambda idx, page: page["seasons"][0].update(title=True) or page["career"]["all_time"].update(titles=1), "Basketball-Reference's remarks"),
        }
        for name, (fn, want) in plants.items():
            got = self.plant(fn)
            self.assertTrue(any(want in x for x in got), (name, got))


STATS10 = ("pace", "fg3r", "o_fg3r", "ortg", "drtg", "ftr", "mid", "stability", "ato", "halftime")


class B01B08Ranked(unittest.TestCase):
    """Option A-prime (reply 05): the games-weighted average of a coach's season percentiles, ranked among the
    stat's pool. Showing the averages unranked (plain A) pulled them toward 50: 1.2% at 90+, boards led at
    78th-95th. Each test here fails on plain A or on the raw career ranking it replaced."""

    def league(self, n=100, seed=7):
        """n coaches, 3-8 seasons each, every season's placement his level plus noise: the averages bunch."""
        import random
        rnd = random.Random(seed)
        values, games, pl, by = {}, {}, {}, {}
        for i in range(n):
            level = rnd.uniform(25, 75)
            for j in range(rnd.randint(3, 8)):
                k = (f"{2000 + j}-{(j + 1) % 100:02d}", f"T{i}", f"c{i}")
                values[k] = {"pace": (100.0, 82)}; games[k] = 82
                pl[k] = {"pace": int(min(99, max(1, round(level + rnd.uniform(-30, 30)))))}
                by.setdefault(f"c{i}", []).append(k)
        return values, games, pl, by

    def ranks(self, qualifies=lambda slug, key: True):
        import modules as MD
        values, games, pl, by = self.league()
        return MD.career_season_ranks(by, values, pl, games, lambda key: "1996-97", qualifies)

    def test_about_a_tenth_at_90_and_up(self):
        pct, avg, pools = self.ranks()
        got = [d["pace"] for d in pct.values()]
        self.assertEqual(pools["pace"], 100)
        self.assertTrue(8 <= sum(x >= 90 for x in got) <= 12, sorted(got)[-15:])
        self.assertTrue(8 <= sum(x <= 10 for x in got) <= 12)
        self.assertLessEqual(sum(a["pace"] >= 90 for a in avg.values()), 2)     # what plain A showed

    def test_the_leader_is_99th_and_the_last_1st(self):
        pct, avg, _ = self.ranks()
        best = max(avg, key=lambda s: avg[s]["pace"])
        self.assertEqual(pct[best]["pace"], 99)
        self.assertEqual(min(d["pace"] for d in pct.values()), 1)
        self.assertLess(avg[best]["pace"], 90)

    def test_a_higher_average_never_ranks_lower(self):
        pct, avg, _ = self.ranks()
        rows = sorted((avg[s]["pace"], pct[s]["pace"]) for s in pct)
        for (a0, p0), (a1, p1) in zip(rows, rows[1:]):
            if a1 > a0:
                self.assertGreaterEqual(p1, p0)

    def test_ties_share_their_places_and_a_non_qualifier_is_out(self):
        import modules as MD
        k = lambda s, c: (s, "T", c)   # noqa: E731
        keys = {c: [k("2010-11", c)] for c in "abcde"}
        values = {k("2010-11", c): {"pace": (100.0, 82)} for c in "abcde"}
        games = {key: 82 for key in values}
        pl = {k("2010-11", c): {"pace": p} for c, p in zip("abcde", (20, 50, 50, 80, 95))}
        pct, avg, pools = MD.career_season_ranks(keys, values, pl, games, lambda key: "1996-97", lambda slug, key: slug != "e")
        self.assertEqual(pools, {"pace": 4})
        self.assertNotIn("e", pct); self.assertNotIn("e", avg)
        self.assertEqual(pct["b"]["pace"], pct["c"]["pace"])
        self.assertEqual(pct["b"]["pace"], 50)
        self.assertEqual((pct["a"]["pace"], pct["d"]["pace"]), (12, 88))

    def test_the_era_correction_holds(self):
        """Mitch Johnson's case: a modern coach mid-pack in each of his seasons (58th, 57th, 43rd in pace) in a
        league that got faster. Raw careers ranked put him near the top; season first, he is mid-pack."""
        import modules as MD
        values, games, by = {}, {}, {}
        for era, base in (("1998-99", 90.0), ("2003-04", 90.5), ("2008-09", 91.5), ("2024-25", 99.0), ("2025-26", 99.5), ("2026-27", 100.0)):
            for i in range(30):
                for c in (f"{era[:4]}-{i}",):
                    k = (era, f"T{i}", c)
                    values[k] = {"pace": (base + i * 0.2, 82)}; games[k] = 82
                    by.setdefault(c, []).append(k)
        # Johnson: three seasons near the middle of the modern pools, faster than every 1998-99 coach
        for era, i in (("2024-25", 17), ("2025-26", 17), ("2026-27", 13)):
            k = (era, "SAS", "johnson")
            values[k] = {"pace": (values[(era, f"T{i}", f"{era[:4]}-{i}")]["pace"][0] + 0.1, 82)}; games[k] = 82
            by.setdefault("johnson", []).append(k)
        pl = MD.season_placements(values, games)
        pct, avg, _ = MD.career_season_ranks(by, values, pl, games, lambda key: "1996-97", lambda slug, key: True)
        self.assertTrue(40 <= avg["johnson"]["pace"] <= 65, avg["johnson"])
        self.assertTrue(abs(pct["johnson"]["pace"] - avg["johnson"]["pace"]) <= 20, (pct["johnson"], avg["johnson"]))
        raw = MD.pct_rank([(c, sum(values[k]["pace"][0] for k in ks) / len(ks)) for c, ks in by.items()])
        self.assertGreaterEqual(raw["johnson"], 70)          # what ranking raw careers did

    def test_the_build_ranks_the_averages(self):
        src = open(os.path.join(HERE, "coaching", "build.py")).read()
        self.assertIn("MD.career_season_ranks(", src)
        self.assertNotIn("MD.career_percentiles(", src)
        self.assertIn("avg=ca.get(k)", src)


class GateRanked(unittest.TestCase):
    """pages_check's A-prime checks on a 60-coach build: quiet when the careers are ranked averages, a problem
    for plain A (averages shown), for raw careers ranked (an era in it), for an inversion and a weak leader."""

    def public(self, mode="ranked"):
        import modules as MD
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, "bcs", "c"))
        n, coaches, leaders = 60, [], []
        start = {i: 1997 + (i * 7) % 28 for i in range(n)}
        stats = {f"c{i}": {} for i in range(n)}
        for j, key in enumerate(STATS10):
            avg = {f"c{i}": 30 + ((i * (j + 3) * 7919) % 41) for i in range(n)}
            if mode == "old" and key == "fg3r":
                avg = {f"c{i}": 30 + (start[i] - 1997) for i in range(n)}
            pct = MD.pct_rank([(s, a + int(s[1:]) * 1e-3) for s, a in avg.items()])
            if mode == "plain":
                pct = dict(avg)
            if mode == "inverted" and key == "ato":
                lo, hi = min(avg, key=lambda s: (avg[s], s)), max(avg, key=lambda s: (avg[s], s))
                pct[lo], pct[hi] = pct[hi], pct[lo]
            for s in avg:
                stats[s][key] = {"v": 1.0, "n": 999, "seasons": 3, "pct": pct[s], "avg": avg[s], "pool": n, "first": "1996-97"}
            rows = sorted(({"name": s, "pct": pct[s]} for s in pct), key=lambda r: -r["pct"])
            if mode == "weak_leader" and key == "pace":
                rows[0]["pct"] = 88
            leaders.append({"id": key, "rows": rows})
        for i in range(n):
            sl = f"c{i}"
            coaches.append({"id": sl})
            seasons = [{"season": f"{start[i] + t}-{(start[i] + t + 1) % 100:02d}", "g": 82} for t in range(3)]
            json.dump({"seasons": seasons, "career": {"w": 100, "l": 100, "pw": 0, "pl": 0, "all_time": {"w": 100, "l": 100, "pw": 0, "pl": 0}, "stats": stats[sl]}},
                      open(os.path.join(d, "bcs", "c", f"{sl}.json"), "w"))
        json.dump({"coaches": coaches, "leaders": leaders}, open(os.path.join(d, "bcs", "index.json"), "w"))
        return d

    def test_ranked_is_quiet(self):
        import refresh_live as RL
        self.assertEqual(RL.pages_check(self.public(), "2014-15"), [])

    def test_plain_a_is_caught(self):
        import refresh_live as RL
        got = RL.pages_check(self.public("plain"), "2014-15")
        self.assertTrue(any("at 90+" in x for x in got), got)
        self.assertTrue(any(x.startswith("board ") and "the top of a pool of 60 is 99" in x for x in got), got)

    def test_raw_careers_ranked_is_caught(self):
        import refresh_live as RL
        got = RL.pages_check(self.public("old"), "2014-15")
        self.assertTrue(any(x.startswith("career fg3r: rank correlation") for x in got), got)

    def test_an_inversion_and_a_weak_leader_are_caught(self):
        import refresh_live as RL
        self.assertTrue(any(x.startswith("career ato:") and "averages" in x for x in RL.pages_check(self.public("inverted"), "2014-15")))
        self.assertTrue(any(x.startswith("board pace: led at the 88") for x in RL.pages_check(self.public("weak_leader"), "2014-15")))


if __name__ == "__main__":
    unittest.main(verbosity=1)
