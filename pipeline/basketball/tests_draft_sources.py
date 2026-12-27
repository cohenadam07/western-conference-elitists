"""How NBA Draft Savant's college rows are matched and checked (B354 to B357, B360).

    python3 -W ignore pipeline/basketball/tests_draft_sources.py

The Barttorvik rows here are made up: only the names and schools are real.
"""
import copy
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import draft_backfill as B          # noqa: E402
import draft_config as C            # noqa: E402
import draft_from_cbb as F          # noqa: E402
import draft_positions as POS       # noqa: E402
import draft_scrape as S            # noqa: E402


def season(*men):
    """{name: [rows]} as draft_scrape.torvik_year returns it."""
    out = {}
    for name, team in men:
        out.setdefault(S.norm_name(name), []).append([name, team] + [""] * 65)
    return out


def match(player, college, tv):
    row = B.match_torvik(dict(player=player, college=college), tv)
    return row and row[1]


class Match(unittest.TestCase):
    def test_a_namesake_at_another_school_is_never_taken(self):
        both = season(("Tristan Thompson", "North Texas"), ("Tristan Thompson", "Texas"))
        self.assertEqual(match("Tristan Thompson", "Texas", both), "Texas")
        self.assertIsNone(match("Tristan Thompson", "Texas", season(("Tristan Thompson", "North Texas"))))

    def test_schools_and_names_spelled_two_ways_still_match(self):
        tv = season(("Kemba Walker", "Connecticut"), ("Wes Johnson", "Syracuse"), ("Dennis Smith, Jr.", "N.C. State"),
                    ("Justin Jackson", "Maryland"), ("Justin Jackson", "North Carolina"), ("James Anderson", "Oklahoma St."))
        for man, college, team in (("Kemba Walker", "UConn", "Connecticut"), ("Wesley Johnson", "Syracuse", "Syracuse"),
                                   ("Dennis Smith Jr.", "NC State", "N.C. State"), ("Justin Jackson", "UNC", "North Carolina"),
                                   ("James Anderson", "Oklahoma State", "Oklahoma St.")):
            self.assertEqual(match(man, college, tv), team, man)

    def test_a_season_keeps_every_man_of_one_name(self):
        rows = [["Kyle Anderson", t] + [""] * 65 for t in ("Delaware", "UCLA")]
        real, S._cached = S._cached, lambda *a, **k: "\n".join(",".join(r) for r in rows)
        try:
            self.assertEqual([r[1] for r in S.torvik_year(2014)["kyle anderson"]], ["Delaware", "UCLA"])
        finally:
            S._cached = real

    def test_no_season_is_no_position(self):
        real, S.br_birthdate = S.br_birthdate, lambda link: None
        try:
            p = B.build_player(dict(player="Rudy Gobert", college="", pick=27, team="DEN", link=""), 2013, {}, {})
        finally:
            S.br_birthdate = real
        self.assertIsNone(p["pos"])


class Gates(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(F.PUBLIC, "data.json")) as fh:
            cls.players = json.load(fh)["players"]

    def run_on(self, pid, **m):
        """The gates on one published card with some numbers put back the way they were typed."""
        players = copy.deepcopy(self.players)
        p = next(x for x in players if x["id"] == pid)
        for k, v in m.items():
            p["m"][k]["v"] = v
        return p, {k: (old, new) for q, k, old, new, _ in F.correct(players, only=("school", "empty", "twop", "ator", "rates", "bpm")) if q is p}

    def test_the_published_file_passes_every_gate(self):
        left = [(p["name"], k) for p, k, *_ in F.correct(copy.deepcopy(self.players), only=("school", "empty", "twop", "ator", "rates", "bpm"))]
        self.assertEqual(left, [("Bryce Hopkins", "season")])      # flagged for a person, never rewritten
        self.assertEqual(POS.apply(copy.deepcopy(self.players)), [])

    def test_a_wrong_number_typed_again_is_replaced(self):
        self.assertEqual(self.run_on("peterson", twop=59.7, rimfg=83.0)[1], {"twop": (59.7, 48.7), "rimfg": (83.0, 59.4)})
        self.assertEqual(self.run_on("boozer", ator=2.9)[1], {"ator": (2.9, 1.64)})

    def test_a_bpm_plus_typed_as_bpm_is_replaced(self):
        self.assertEqual(self.run_on("kessler", bpm=7.4)[1], {"bpm": (7.4, 13.2)})
        self.assertEqual(self.run_on("roddy", bpm=3.8, obpm=3.7, dbpm=0.2)[1], {"bpm": (3.8, 10.4), "obpm": (3.7, 8.1), "dbpm": (0.2, 2.3)})

    def test_a_bpm_that_is_not_its_halves_is_emptied_when_nobody_read_his_page(self):
        p = dict(draft_year=2027, id="nobody", gp=30, m={k: {"v": v, "n": 30} for k, v in dict(bpm=1.2, obpm=5.0, dbpm=2.0).items()})
        got = {}
        F._bpm(p, {}, lambda k, v, n, src, where="m": got.update({k: v}))
        self.assertEqual(got, {"bpm": None, "obpm": None, "dbpm": None})

    def test_a_card_with_only_an_age_is_filled_from_our_games(self):
        # Nique Clifford, Colorado State 2024-25: TS 60.3% and 56.4% on twos in CBB Savant; his card was blank (B528)
        blank = {k: None for k in F.RATES}
        got = self.run_on("clifford", **blank)[1]
        self.assertEqual((got["ts"], got["twop"], got["usg"]), ((None, 0.6026), (None, 56.4), (None, 27.9)))

    def test_one_missing_number_on_a_full_card_stays_missing(self):
        self.assertEqual(self.run_on("dybantsa", ftr=None)[1], {})

    def test_a_games_count_is_filled(self):
        players = copy.deepcopy(self.players)
        p = next(x for x in players if x["id"] == "bones_hyland")
        p["gp"] = None
        F.correct(players, only=("empty",))
        self.assertEqual(p["gp"], 24)

    def test_a_right_number_is_left_alone(self):
        p, changed = self.run_on("dybantsa")
        self.assertEqual((changed, F._v(p, "twop")), ({}, 56.8))

    def test_texas_is_not_north_texas(self):
        G = F.Games()
        self.assertEqual(G.team("Texas", "2010-11")["name"], "Texas")
        self.assertIsNone(G.team("Tex", "2010-11"))

    def test_schedule_strength_is_not_typed(self):
        self.assertFalse([p["name"] for p in C.PROSPECTS if "sos_rank" in p])


if __name__ == "__main__":
    unittest.main()
