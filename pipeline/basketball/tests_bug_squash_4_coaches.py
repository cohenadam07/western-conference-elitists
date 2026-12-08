"""Checks for the Dec 8 2026 bug squash, wave 4: coach hires and firings in the GM Savant, and acting coaches in the
Coaching Savant (B27, B34, B35). Offline; every fixture is written by hand here (no fetched page). Each check fails
on the code before the fix (522db5a722).

    python3 -W ignore pipeline/basketball/tests_bug_squash_4_coaches.py

B27: a one-night fill-in was the head coach of the game (Kenny Atkinson, Golden State, Feb 12 2024; David Adelman,
     Denver, Jan 17-18 2023), so the GM Savant graded him as a hire. Option C (REVIEW, decided by Claude (chat) on
     Adam's behalf): the head coach of record keeps the game; acting_coach names the fill-in.
B34: firings came from the coach pages alone, through a pattern that missed "(Parties mutually agreed to part ways.)",
     and those pages list almost nothing after 2021 (Nash 2022, Jenkins and Malone 2025 missing).
B35: a hire was dated on his first game (Mike Brown's Knicks hire on Oct 22, 2025) and a fill-in was graded as a hire.
"""
import ast
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "gm"))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "coaching"))
sys.path.insert(0, os.path.join(HERE, ".."))

TEAMS = {"Brooklyn Nets": "BRK", "New York Knicks": "NYK", "Los Angeles Lakers": "LAL", "Denver Nuggets": "DEN",
         "Golden State Warriors": "GSW", "Memphis Grizzlies": "MEM"}
FR = lambda team, date: team                     # noqa: E731  (the fixtures use one code per club)
BY_NAME = lambda name, date: TEAMS.get(name)     # noqa: E731
NAMES = {"nashst01c": "Steve Nash", "vaughja01c": "Jacque Vaughn", "ollieke99c": "Kevin Ollie", "thiboto99c": "Tom Thibodeau",
         "brownmi99c": "Mike Brown", "fizdada01c": "David Fizdale", "millemi99c": "Mike Miller", "jenkita01c": "Taylor Jenkins",
         "iisaltu99c": "Tuomas Iisalo", "kerrst01c": "Steve Kerr", "atkinke01c": "Kenny Atkinson", "jacksma01c": "Mark Jackson"}


def ten(season, team, coach, first, last, g=82, acting_for=None):
    return dict(season=season, team=team, coach=coach, first=first, last=last, g=g, w=0, l=0, acting_for=acting_for)


def espn(date, team, text):
    return dict(date=date, team=team, team_name=None, text=text, source="https://example.org/espn-transactions")


def brooklyn():
    """Brooklyn 2021-24 in miniature: Nash, three games Vaughn coached for him in Feb 2022 (an acting stint, as the
    registry wrote them before Dec 2026), Nash's departure and Vaughn's appointment on Nov 1 2022, Ollie after Vaughn."""
    tenures = [ten("2021-22", "BRK", "nashst01c", "2021-10-19", "2022-04-25"),
               ten("2021-22", "BRK", "vaughja01c", "2022-02-28", "2022-03-05", g=3, acting_for="nashst01c"),
               ten("2022-23", "BRK", "nashst01c", "2022-10-19", "2022-10-29", g=8),
               ten("2022-23", "BRK", "vaughja01c", "2022-11-02", "2023-04-22", g=74),
               ten("2023-24", "BRK", "vaughja01c", "2023-10-25", "2024-02-15", g=52),
               ten("2023-24", "BRK", "ollieke99c", "2024-02-22", "2024-04-14", g=27)]
    events = [espn("2022-11-01", "BRK", "Parted ways with head coach Steve Nash. Named assistant coach Jacque Vaughn interim head coach."),
              espn("2024-02-19", "BRK", "Fired head coach Jacque Vaughn; named assistant coach Kevin Ollie interim head coach."),
              espn("2022-01-05", "BRK", "Fined head coach Steve Nash $25,000 for criticizing officials.")]
    return tenures, events


def run_moves(tenures, rows, coaches=None, today="2026-12-08"):
    import coach_moves as CM
    ev = CM.espn_events(rows, FR) + CM.br_coach_events(coaches or {}, BY_NAME)
    return CM.moves(CM.spells(tenures, FR), ev, lambda s: NAMES.get(s, s), today), ev


class CoachMoves(unittest.TestCase):
    """gm/coach_moves.py: each change of head coach with one hire and one departure, dated from a source."""

    def test_b34_nash_departure_and_b35_vaughn_hire_on_the_day(self):
        import coach_moves as CM
        mv, _ = run_moves(*brooklyn())
        by = {(m["coach"], m["first"]): m for m in mv}
        nash = by[("nashst01c", "2021-10-19")]
        self.assertEqual((nash["departure"]["date"], nash["departure"]["kind"], nash["departure"]["estimated"]), ("2022-11-01", "mutual", False))
        vaughn = by[("vaughja01c", "2022-11-02")]
        self.assertEqual((vaughn["hire"]["date"], vaughn["hire"]["kind"], vaughn["hire"]["estimated"]), ("2022-11-01", "interim", False))
        self.assertEqual((vaughn["departure"]["date"], vaughn["departure"]["kind"]), ("2024-02-19", "fired"))
        self.assertEqual(CM.check(mv), [])

    def test_b27_an_acting_stint_is_no_spell_and_no_hire(self):
        mv, _ = run_moves(*brooklyn())
        self.assertNotIn(("vaughja01c", "2022-02-28"), {(m["coach"], m["first"]) for m in mv})
        self.assertEqual([m["coach"] for m in mv], ["nashst01c", "vaughja01c", "ollieke99c"])   # Nash's two seasons are one spell

    def test_b35_no_source_means_the_first_game_flagged(self):
        import coach_moves as CM
        tenures = [ten("2024-25", "NYK", "thiboto99c", "2024-10-22", "2025-05-31"),
                   ten("2025-26", "NYK", "brownmi99c", "2025-10-22", "2026-04-12")]
        mv, _ = run_moves(tenures, [espn("2025-06-03", "NYK", "Fired head coach Tom Thibodeau.")])
        brown = mv[1]
        self.assertEqual((brown["hire"]["date"], brown["hire"]["estimated"], brown["hire"]["feed"]), ("2025-10-22", True, None))
        self.assertEqual((mv[0]["departure"]["date"], mv[0]["departure"]["kind"]), ("2025-06-03", "fired"))
        self.assertEqual(CM.check(mv), [])

    def test_b35_a_hire_dated_before_the_predecessor_left(self):
        """Memphis, Mar 28 2025: Jenkins fired and Iisalo named the same day, before Jenkins's last game had a successor."""
        tenures = [ten("2024-25", "MEM", "jenkita01c", "2024-10-23", "2025-03-27", g=73),
                   ten("2024-25", "MEM", "iisaltu99c", "2025-03-29", "2025-04-13", g=9)]
        mv, _ = run_moves(tenures, [espn("2025-03-28", "MEM", "Fired head coach Taylor Jenkins. Named assistant coach Tuomas Iisalo interim head coach.")])
        self.assertEqual((mv[0]["departure"]["date"], mv[0]["departure"]["kind"]), ("2025-03-28", "fired"))
        self.assertEqual((mv[1]["hire"]["date"], mv[1]["hire"]["kind"]), ("2025-03-28", "interim"))

    def test_b34_unsourced_departures_are_not_firings(self):
        import coach_moves as CM
        tenures = [ten("2019-20", "NYK", "fizdada01c", "2019-10-23", "2019-12-05", g=22),
                   ten("2019-20", "NYK", "millemi99c", "2019-12-07", "2020-03-11", g=44)]
        mv, _ = run_moves(tenures, [])
        self.assertEqual((mv[0]["departure"]["kind"], mv[0]["departure"]["estimated"]), ("not sourced", True))
        self.assertNotIn("not sourced", CM.FIRING_KINDS)
        self.assertEqual((mv[1]["hire"]["date"], mv[1]["hire"]["estimated"]), ("2019-12-07", True))

    def test_an_interim_run_ends_when_his_successor_is_hired(self):
        tenures = [ten("2023-24", "BRK", "vaughja01c", "2023-10-25", "2024-02-15", g=52),
                   ten("2023-24", "BRK", "ollieke99c", "2024-02-22", "2024-04-14", g=27),
                   ten("2024-25", "BRK", "nashst01c", "2024-10-23", "2025-04-13")]   # a made-up successor, hired in May
        rows = [espn("2024-02-19", "BRK", "Fired head coach Jacque Vaughn; named assistant coach Kevin Ollie interim head coach."),
                espn("2024-05-01", "BRK", "Hired Steve Nash as head coach.")]
        mv, _ = run_moves(tenures, rows)
        ollie = mv[1]
        self.assertEqual((ollie["departure"]["kind"], ollie["departure"]["date"]), ("interim ended", "2024-05-01"))

    def test_b34_a_mutual_parting_on_a_coach_page(self):
        """The old pattern needed the team name to end the line: "(Parties mutually agreed to part ways.)" fell through."""
        import coach_moves as CM
        coaches = {"jacksma01c": {"transactions": [["2014-05-06", "Fired as Head Coach by the Golden State Warriors. (Parties mutually agreed to part ways.)"],
                                                  ["2011-06-06", "Hired as Head Coach by the Golden State Warriors."]]}}
        ev = CM.br_coach_events(coaches, BY_NAME)
        self.assertEqual(sorted((e["date"], e["kind"], e["team"]) for e in ev), [("2011-06-06", "hired", "GSW"), ("2014-05-06", "mutual", "GSW")])

    def test_espn_clauses(self):
        import coach_moves as CM
        want = {"Fired head coach Taylor Jenkins.": "fired",
                "Parted ways with head coach Steve Nash.": "mutual",
                "Named assistant coach Jacque Vaughn interim head coach.": "interim",
                "Hired Mike Brown as head coach.": "hired",
                "Suspended head coach Ime Udoka for the 2022-23 season.": "suspended",
                "Gregg Popovich stepped down as head coach and will remain president of basketball operations.": "resigned",
                "Fined head coach Steve Kerr $25,000.": None,
                "Named Jim Smith assistant coach.": None,
                "Named Jim Smith head coach of their G League affiliate.": None,
                "Signed head coach Erik Spoelstra to a contract extension.": None,
                "Named Jim Smith associate head coach.": None}
        self.assertEqual({c: CM.espn_kind(c) for c in want}, want)

    def test_owner_line(self):
        """Denver, Apr 8 2025: the coach and the GM fired in one line is the owner's decision (REVIEW)."""
        import coach_moves as CM
        self.assertTrue(CM.owner_line({"line": "Fired head coach Michael Malone and general manager Calvin Booth. Named David Adelman interim head coach."}))
        self.assertFalse(CM.owner_line({"line": "Fired coach Eric Musselman; named Rod Higgins general manager."}))
        self.assertFalse(CM.owner_line({"line": "Fired head coach Randy Wittman; named former vice president of basketball operations Kevin McHale as head coach."}))
        self.assertFalse(CM.owner_line({"text": "Fired head coach Taylor Jenkins."}))

    def test_an_incumbent_is_no_hire_but_an_expansion_coach_is(self):
        tenures = [ten("1996-97", "NYK", "thiboto99c", "1996-11-01", "1997-04-20"),
                   ten("2004-05", "BRK", "nashst01c", "2004-11-04", "2005-04-20")]    # a club whose games begin later
        mv, _ = run_moves(tenures, [])
        by = {m["team"]: m for m in mv}
        self.assertIsNone(by["NYK"]["hire"])
        self.assertEqual((by["BRK"]["hire"]["date"], by["BRK"]["hire"]["estimated"]), ("2004-11-04", True))
        # an opening-season spell after a source has the team losing another coach that offseason (Philadelphia 1996)
        mv, _ = run_moves(tenures, [espn("1996-05-13", "NYK", "Fired head coach John Lucas.")])
        self.assertEqual(({m["team"]: m for m in mv}["NYK"]["hire"] or {}).get("date"), "1996-11-01")

    def test_the_check_finds_a_change_with_no_departure(self):
        import coach_moves as CM
        mv, _ = run_moves(*brooklyn())
        mv[0]["departure"] = None
        mv[1]["hire"]["date"] = "2022-12-01"           # after his first game
        got = CM.check(mv)
        self.assertEqual(len(got), 2, got)
        self.assertTrue(any("no departure" in g for g in got) and any("after his first game" in g for g in got))


class RegistryOptionC(unittest.TestCase):
    """coaching/registry.py: the acting coach's games stay the head coach of record's (B27, option C)."""

    def setUp(self):
        import registry as RG
        self.RG = RG
        self.keep = RG.HC_FIXES, RG.load_br
        RG.load_br = lambda: {"team_orders": {}}
        RG.HC_FIXES = [("2023-24", "GSW", "2024-02-12", "2024-02-12", "atkinke01c", "kerrst01c",
                        "Kenny Atkinson coached the February 12, 2024 game while Steve Kerr was away.", "https://example.org/kerr-away")]

    def tearDown(self):
        self.RG.HC_FIXES, self.RG.load_br = self.keep

    def test_the_head_coach_keeps_the_game(self):
        coaches = {"kerrst01c": {"hc": [dict(franchise="GSW", year=2023, season="2023-24", g=3, w=2, l=1, pg=0, pw=0, pl=0)]}}
        g = lambda gid, date, wl: dict(gid=gid, date=date, team="GSW", type="RS", wl=wl)   # noqa: E731
        logs = {"2023-24": [g("0022300780", "2024-02-10", "W"), g("0022300790", "2024-02-12", "W"), g("0022300800", "2024-02-14", "L")]}
        assign, tenures, issues, acting = self.RG.assign_head_coaches(coaches, logs, log=lambda *a: None)
        self.assertEqual(assign["2023-24"]["0022300790"]["GSW"], "kerrst01c")
        self.assertEqual([(t["coach"], t["g"], t["w"], t["l"]) for t in tenures], [("kerrst01c", 3, 2, 1)])
        self.assertEqual(issues, [])
        self.assertEqual(len(acting), 1)
        a = acting[0]
        self.assertEqual((a["coach"], a["acting_for"], a["g"], a["w"], a["l"], a["gids"]), ("atkinke01c", "kerrst01c", 1, 1, 0, ["0022300790"]))


class BuildActingCoach(unittest.TestCase):
    """coaching/build.py: the games table names the fill-in beside the head coach of record."""

    def test_the_column(self):
        import build as B
        acts = [dict(season="2023-24", team="GSW", coach="atkinke01c", acting_for="kerrst01c", first="2024-02-12", last="2024-02-12")]
        self.assertEqual(B.acting_coach(acts, "2024-02-12", "kerrst01c"), "atkinke01c")
        self.assertIsNone(B.acting_coach(acts, "2024-02-14", "kerrst01c"))
        self.assertIsNone(B.acting_coach(acts, "2024-02-12", "someone99c"))
        self.assertIsNone(B.acting_coach((), "2024-02-12", "kerrst01c"))
        self.assertIn("acting_coach", B.TABLE_DICT["games"])


class Gate(unittest.TestCase):
    """coaching/refresh_live.pages_check: every acting stint is the head coach of record's on the pages."""

    FIX = dict(season="2023-24", team="GSW", first="2024-02-12", last="2024-02-12", acting="atkinke01c", credited="kerrst01c",
               note="n", source="https://example.org/x", confirmed=True)

    def public(self, atkinson_season=False, listed=True):
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, "bcs", "c"))
        json.dump({"coaches": [{"id": "kerrst01c"}, {"id": "atkinke01c"}], "leaders": [], "meta": {"fixes": [self.FIX]}},
                  open(os.path.join(d, "bcs", "index.json"), "w"))
        row = dict(season="2023-24", team="GSW", g=1, w=1, l=0, acting="atkinke01c", credited="kerrst01c")
        kerr = {"seasons": [{"season": "2023-24", "team": "GSW", "g": 82}], "acting": [row] if listed else [],
                "career": {"w": 46, "l": 36, "pw": 0, "pl": 0, "all_time": {"w": 46, "l": 36, "pw": 0, "pl": 0}, "stats": {}}}
        at = {"seasons": [{"season": "2023-24", "team": "GSW", "g": 1}] if atkinson_season else [], "acting": [row] if listed else [],
              "career": {"w": 1 if atkinson_season else 0, "l": 0, "pw": 0, "pl": 0,
                         "all_time": {"w": 1 if atkinson_season else 0, "l": 0, "pw": 0, "pl": 0}, "stats": {}}}
        json.dump(kerr, open(os.path.join(d, "bcs", "c", "kerrst01c.json"), "w"))
        json.dump(at, open(os.path.join(d, "bcs", "c", "atkinke01c.json"), "w"))
        return d

    def test_sound(self):
        import refresh_live as RL
        self.assertEqual(RL.pages_check(self.public(), "2026-27"), [])

    def test_a_fill_in_with_a_season(self):
        import refresh_live as RL
        got = RL.pages_check(self.public(atkinson_season=True), "2026-27")
        self.assertEqual(len(got), 1, got)
        self.assertIn("atkinke01c: a 2023-24 GSW season on his page from an acting stint", got[0])

    def test_the_stint_listed_on_both_pages(self):
        import refresh_live as RL
        got = RL.pages_check(self.public(listed=False), "2026-27")
        self.assertEqual(sorted(g.split(":")[0] for g in got), ["atkinke01c", "kerrst01c"], got)


def grade_functions(names, here):
    """grade.py's own functions `names`, without importing grade.py (it reads the whole built out/ on import)."""
    tree = ast.parse(open(os.path.join(HERE, "gm", "grade.py")).read())
    fns = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    missing = set(names) - {f.name for f in fns}
    if missing:
        raise AssertionError(f"grade.py has no {sorted(missing)}")
    ns = {"json": json, "os": os, "HERE": here}
    exec(compile(ast.Module(body=fns, type_ignores=[]), "grade.py", "exec"), ns)
    return ns


class FrozenGradesCarry(unittest.TestCase):
    """A redated hire has a new decision id (stable_id holds `agreed`): its stored at-the-time grade goes with it."""

    def test_carry_moved(self):
        d = tempfile.mkdtemp()
        json.dump({"moved": {"old1": {"to": "new1"}, "old2": {"to": "new2"}, "old3": {"to": "new3"}}}, open(os.path.join(d, "decision_ids_moved.json"), "w"))
        ns = grade_functions(("moved_ids", "carry_moved"), d)
        F = {"old1": {"at_time": -271.7, "on": "2026-11-25"}, "old2": {"at_time": 1.0, "on": "2026-11-25"}, "new2": {"at_time": 2.0, "on": "2026-12-01"}}
        got = ns["carry_moved"](F, lambda v, old: dict(v, carried_from=old))
        self.assertEqual(got, ["new1"])
        self.assertEqual(F["new1"], {"at_time": -271.7, "on": "2026-11-25", "carried_from": "old1"})
        self.assertEqual(F["new2"]["at_time"], 2.0)                 # an id already graded keeps its own
        self.assertNotIn("new3", F)

    def test_the_moved_hires_are_listed_and_the_merged_ones_regraded(self):
        moved = json.load(open(os.path.join(HERE, "gm", "decision_ids_moved.json")))["moved"]
        mine = {k: v for k, v in moved.items() if v.get("since") == "2026-12-08" and " hiring " in v["why"]}
        self.assertEqual(len(mine), 240)
        self.assertFalse(set(v["to"] for v in moved.values()) & set(moved))          # no chains
        b = json.load(open(os.path.join(HERE, "gm", "at_time_regrade.json")))["batches"]["B35"]
        self.assertEqual(len(b["ids"]), 3)
        self.assertTrue(set(b["ids"]) <= {v["to"] for v in mine.values()})

    def test_titles_dec_carries_them_too(self):
        src = open(os.path.join(HERE, "gm", "titles_dec.py")).read()
        self.assertTrue("carry_moved(" in src, "titles_dec.py does not carry a stored at-the-time titles grade to a moved id")


if __name__ == "__main__":
    unittest.main(verbosity=1)
