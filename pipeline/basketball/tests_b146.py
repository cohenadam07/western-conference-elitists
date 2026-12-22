"""B146: two men on one NBA id.

On his first team the name match takes the one teammate with his surname before it tries first names.
ESPN's Steve Smith of 2004-05 (ESPN 781; 758 minutes in 53 games with 3 playoff games, Charlotte then Miami) became Theron Smith
(2604), his Charlotte teammate with his own ESPN id (2181), so NBA Coaching and NBA Savant's play-by-play
history counted both men under 2604. espn_alias.unmerge sends the one whose name is not the card's on to
his later teams; on Miami he is Steven Smith (120).

    python3 pipeline/basketball/tests_b146.py
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "coaching")]

import espn_alias as EA  # noqa: E402
import espn_history as H  # noqa: E402
import process as P  # noqa: E402

ARCHIVE_0405 = [dict(id=2604, name="Theron Smith", team="CHA"), dict(id=120, name="Steven Smith", team="MIA"),
                dict(id=693, name="Joe Smith", team="MIN"), dict(id=9, name="Emeka Okafor", team="CHA")]
STEVE = ("781", "Steve Smith")
THERON = ("2181", "Theron Smith")


def game(*players):
    return {"players": {e: {"name": n, "team": t} for e, n, t in players}}


def hist_game(*players):
    return {"players": [{"eid": e, "name": n, "team": t} for e, n, t in players]}


SEASON = [game((*STEVE, "CHA"), (*THERON, "CHA"), ("8", "Emeka Okafor", "CHA")),
          game((*THERON, "CHA"), ("8", "Emeka Okafor", "CHA")),
          game((*STEVE, "MIA"))]
HIST = [hist_game((*STEVE, "CHA"), (*THERON, "CHA"), ("8", "Emeka Okafor", "CHA")),
        hist_game((*THERON, "CHA")), hist_game((*STEVE, "MIA"))]


class Unmerge(unittest.TestCase):
    CARDS = {"2604": "Theron Smith", "120": "Steven Smith"}

    def test_the_man_without_the_cards_name_is_sent_on(self):
        out = EA.unmerge({"781": 2604, "2181": 2604, "8": 9}, {"781": "Steve Smith", "2181": "Theron Smith", "8": "Emeka Okafor"},
                         self.CARDS)
        self.assertEqual(out, {"781": None, "2181": 2604, "8": 9})

    def test_one_man_under_two_ids_keeps_both(self):
        # 2018-19: ESPN's box repeats Isaiah Canaan under 4412182 and 2490589
        out = EA.unmerge({"4412182": 203477, "2490589": 203477}, {"4412182": "Isaiah Canaan", "2490589": "Isaiah Canaan"},
                         {"203477": "Isaiah Canaan"})
        self.assertEqual(out, {"4412182": 203477, "2490589": 203477})

    def test_names_compare_as_the_matcher_reads_them(self):
        # 2005-06: "Boniface Napos;Dong" and "Boniface N'Dong" are one man, the card's Boniface Ndong
        out = EA.unmerge({"2874": 101238, "2841": 101238}, {"2874": "Boniface Napos;Dong", "2841": "Boniface N'Dong"},
                         {"101238": "Boniface Ndong"})
        self.assertEqual(out, {"2874": 101238, "2841": 101238})

    def test_no_one_with_the_cards_name_moves_no_one(self):
        out = EA.unmerge({"1": 5, "2": 5}, {"1": "Mike Smith", "2": "Michael Smith"}, {"5": "Mikey Smith"})
        self.assertEqual(out, {"1": 5, "2": 5})

    def test_an_alias_is_never_moved(self):
        out = EA.unmerge({"3058": 200835, "77": 200835}, {"3058": "Walter Herrmann Heinrich", "77": "Walter Herrmann"},
                         {"200835": "Walter Herrmann"}, keep={"3058"})
        self.assertEqual(out, {"3058": 200835, "77": 200835})

    def test_a_single_id_is_left_alone(self):
        self.assertEqual(EA.unmerge({"781": 2604}, {"781": "Steve Smith"}, self.CARDS), {"781": 2604})


class UnmergeEdges(unittest.TestCase):
    """The reviewer's survivors (Dec 19): each of these passed a planted error the tests above let through."""

    def test_every_merge_in_a_season_is_parted(self):
        # 2004-05 has two: Steve Smith on Theron Smith, Courtney Alexander on Cory Alexander
        out = EA.unmerge({"781": 2604, "2181": 2604, "7": 724, "6": 724},
                         {"781": "Steve Smith", "2181": "Theron Smith", "7": "Courtney Alexander", "6": "Cory Alexander"},
                         {"2604": "Theron Smith", "724": "Cory Alexander"})
        self.assertEqual(out, {"781": None, "2181": 2604, "7": None, "6": 724})

    def test_the_cards_name_is_read_as_the_matcher_reads_it(self):
        # ESPN's "Toni Kukoc" is the card's "Toni Kukoč" (174 ESPN ids match their card only after norm)
        out = EA.unmerge({"446": 1, "9": 1}, {"446": "Toni Kukoc", "9": "Mario Kukoc"}, {"1": "Toni Kukoč"})
        self.assertEqual(out, {"446": 1, "9": None})

    def test_a_group_of_four(self):
        # two rows ESPN gives one man, and two other men on his id
        out = EA.unmerge({"a": 1, "b": 1, "c": 1, "d": 1},
                         {"a": "Isaiah Canaan", "b": "Isaiah Canaan", "c": "Ike Canaan", "d": "Ian Canaan"}, {"1": "Isaiah Canaan"})
        self.assertEqual(out, {"a": 1, "b": 1, "c": None, "d": None})

    def test_the_callers_map_is_left_as_it_was(self):
        first = {"781": 2604, "2181": 2604}
        EA.unmerge(first, {"781": "Steve Smith", "2181": "Theron Smith"}, {"2604": "Theron Smith"})
        self.assertEqual(first, {"781": 2604, "2181": 2604})

    def test_an_alias_with_the_cards_name_still_parts_the_other(self):
        out = EA.unmerge({"3058": 200835, "77": 200835}, {"3058": "Walter Herrmann", "77": "Walter Heinrich"},
                         {"200835": "Walter Herrmann"}, keep={"3058"})
        self.assertEqual(out, {"3058": 200835, "77": None})


HERRMANN = [dict(id=200835, name="Walter Herrmann", team="DET")]


class ReadersKeepTheAlias(unittest.TestCase):
    # one man under two ESPN ids, one spelled the alias's way (espn_alias: 3058 is 200835): the alias is not sent on
    GAMES = [("3058", "Walter Herrmann Heinrich", "CHA"), ("77", "Walter Herrmann", "CHA")]

    def test_the_alias_is_there(self):
        self.assertEqual(EA.aliases().get("3058"), 200835)

    def test_coaching_keeps_the_alias(self):
        idmap, unmapped = P.map_ids([game(*self.GAMES), game(("3058", "Walter Herrmann Heinrich", "DET"))], 2007, HERRMANN, {}, EA.aliases())
        self.assertEqual((idmap, unmapped), ({"3058": 200835, "77": 200835}, {}))

    def test_history_keeps_the_alias(self):
        got = H.idmap_for([hist_game(*self.GAMES), hist_game(("3058", "Walter Herrmann Heinrich", "DET"))], HERRMANN)
        self.assertEqual(got, ({"3058": 200835, "77": 200835}, []))

    def test_coaching_keeps_no_alias_that_is_off_the_cards(self):
        # 3058's alias (200835) has no card this season, so his name match is only a name match
        archive = [dict(id=5, name="Walter Heinrich", team="CHA")]
        idmap, unmapped = P.map_ids([game(("3058", "Walter Herrmann Heinrich", "CHA"), ("55", "Walter Heinrich", "CHA"))],
                                    2007, archive, {}, EA.aliases())
        self.assertEqual((idmap, unmapped), ({"55": 5}, {"3058": "Walter Herrmann Heinrich"}))


class Coaching(unittest.TestCase):
    def test_steve_smith_2004_05(self):
        idmap, unmapped = P.map_ids(SEASON, 2004, ARCHIVE_0405, {}, {})
        self.assertEqual(idmap, {"781": 120, "2181": 2604, "8": 9})
        self.assertEqual(unmapped, {})

    def test_on_main_it_was_one_man(self):
        # the first-team match on its own: what main did
        from namematch import Matcher
        self.assertEqual(Matcher(ARCHIVE_0405).find("Steve Smith", "CHA"), 2604)

    def test_a_man_sent_on_with_nowhere_to_go_stays_himself(self):
        idmap, unmapped = P.map_ids(SEASON[:2], 2004, ARCHIVE_0405, {}, {})
        self.assertEqual(idmap, {"2181": 2604, "8": 9})
        self.assertEqual(unmapped, {"781": "Steve Smith"})

    def test_the_saved_map_is_parted_too(self):
        # NBA Savant's saved map can hold the merge as well; the card's name decides, not where it came from
        idmap, _ = P.map_ids(SEASON, 2004, ARCHIVE_0405, {"781": 2604}, {})
        self.assertEqual(idmap["781"], 120)

    def test_the_build_uses_it(self):
        src = open(os.path.join(HERE, "coaching", "process.py")).read()
        i = src.index("def map_ids(")
        body = src[i:src.index("\ndef ", i + 1)]
        self.assertLess(body.index("EA.unmerge("), body.index("EA.resolve("))


class History(unittest.TestCase):
    def test_steve_smith_2004_05(self):
        self.assertEqual(H.idmap_for(HIST, ARCHIVE_0405), ({"781": 120, "2181": 2604, "8": 9}, []))

    def test_a_man_sent_on_with_nowhere_to_go_is_a_miss(self):
        self.assertEqual(H.idmap_for(HIST[:2], ARCHIVE_0405), ({"2181": 2604, "8": 9}, ["Steve Smith (CHA)"]))


if __name__ == "__main__":
    unittest.main()
