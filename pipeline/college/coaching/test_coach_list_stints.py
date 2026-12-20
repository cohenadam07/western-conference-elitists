"""B202: Lamar's season list names the school for its coach ("Lamar Cardinals"), so its seasons wait for the coach
list. Billy Tubbs's line there gives two stints, 1976 to 1980 and 2003 to 2006, and one W-L for both, 121-89; Mike
Newell, 1990 to 1993 and 42-44, has no row at Lamar, only his Arkansas State card. The registry's own rows and
coach list (Dec 20 2026)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import registry as RG  # noqa: E402

LIST = "https://en.wikipedia.org/wiki/List_of_Lamar_Cardinals_head_basketball_coaches"
PROGRAM = "https://en.wikipedia.org/wiki/Lamar_Cardinals_basketball"
CELLS = {"1976-77": (12, 17, None), "1977-78": (18, 9, None), "1978-79": (23, 9, None), "1979-80": (22, 11, None),
         "1990-91": (15, 13, None), "1991-92": (12, 19, None), "1992-93": (15, 12, None),
         "2003-04": (11, 18, ["2003-11-22", "2004-03-05", 29, 11, 18]), "2004-05": (18, 11, ["2004-11-23", "2005-03-10", 29, 18, 11]),
         "2005-06": (17, 14, ["2005-11-18", "2006-03-09", 31, 17, 14])}
TUBBS = [dict(coach="Billy Tubbs", coach_title="Billy Tubbs", w=121, l=89, interim=False, source_url=LIST, **{"from": 1976, "to": 1980}),
         dict(coach="Billy Tubbs", coach_title="Billy Tubbs", w=121, l=89, interim=False, source_url=LIST, **{"from": 2003, "to": 2006})]
NEWELL = [dict(coach="Mike Newell", coach_title="Mike Newell (basketball)", w=42, l=44, interim=False, source_url=LIST, **{"from": 1990, "to": 1993})]


def setup(lines, extra_cards=(), extra_rows=()):
    unc = {f"2320|{s}": [dict(name="Lamar Cardinals", w=w, l=l, games=g, src=[PROGRAM], confirmed=True, why="names no person")]
           for s, (w, l, g) in CELLS.items()}
    # each man's row at his other school (Oklahoma 1980-81, Arkansas State 1989-90); its record is not needed here
    seasons = {"201|1980-81": [dict(name="Billy Tubbs", coach="billy-tubbs", w=None, l=None, sources=["program", "yearly"])],
               "2031|1989-90": [dict(name="Mike Newell", coach="mike-newell-basketball", w=None, l=None, sources=["program", "yearly"])]}
    for k, r in extra_rows:
        seasons.setdefault(k, []).append(r)
    coaches = {"billy-tubbs": dict(id="billy-tubbs", name="Billy Tubbs", wiki="Billy Tubbs", teams=["201"]),
               "mike-newell-basketball": dict(id="mike-newell-basketball", name="Mike Newell", wiki="Mike Newell (basketball)", teams=["2031"])}
    coaches.update({c["id"]: c for c in extra_cards})
    reg = dict(coaches=coaches, seasons=seasons, uncoached=unc, names={"2320": {"name": "Lamar", "full": "Lamar Cardinals"}},
               cleaned=dict(uncoached_rows=len(unc)))
    return reg, {"2320": dict(coach_list=lines)}


class CoachListStints(unittest.TestCase):
    def test_stints_on_one_line_are_one_tenure(self):
        reg, progs = setup(TUBBS)
        done = RG.coach_list_fill(reg, progs)
        self.assertEqual([k[5:] for k, _ in done], ["1976-77", "1977-78", "1978-79", "1979-80", "2003-04", "2004-05", "2005-06"])
        self.assertEqual({c for _, c in done}, {"billy-tubbs"})
        r = reg["seasons"]["2320|2005-06"][0]
        self.assertEqual((r["coach"], r["w"], r["l"], r["named_by"], r["games"][2:]), ("billy-tubbs", 17, 14, "coach_list", [31, 17, 14]))
        self.assertEqual(reg["coaches"]["billy-tubbs"]["teams"], ["201", "2320"])
        self.assertEqual(len(reg["uncoached"]), 3)                      # Newell's three, his line not given here

    def test_a_man_found_by_his_article(self):
        reg, progs = setup(NEWELL)
        done = RG.coach_list_fill(reg, progs)
        self.assertEqual(done, [("2320|1990-91", "mike-newell-basketball"), ("2320|1991-92", "mike-newell-basketball"),
                                ("2320|1992-93", "mike-newell-basketball")])
        self.assertEqual(reg["coaches"]["mike-newell-basketball"]["teams"], ["2031", "2320"])

    def test_one_stint_alone_does_not_add_up(self):
        reg, progs = setup(TUBBS[1:])                                    # 46-43 is not the line's 121-89
        self.assertEqual(RG.coach_list_fill(reg, progs), [])

    def test_a_season_he_coached_elsewhere_stays(self):
        # a made-up row for Newell at Arkansas State in 1991-92
        reg, progs = setup(NEWELL, extra_rows=[("2031|1991-92", dict(name="Mike Newell", coach="mike-newell-basketball", w=None, l=None))])
        self.assertEqual(RG.coach_list_fill(reg, progs), [])

    def test_two_cards_for_one_article_stay(self):
        # a made-up second card that links the same article
        reg, progs = setup(NEWELL, extra_cards=[dict(id="mike-newell-2", name="Mike Newell", wiki="Mike Newell (basketball)", teams=["9"])])
        self.assertEqual(RG.coach_list_fill(reg, progs), [])


if __name__ == "__main__":
    unittest.main()
