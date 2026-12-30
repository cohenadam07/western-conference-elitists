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

The review of Dec 8 2026 (class Review): the GM grades read acting stints as the head coach's whichever Coaching Savant
build is published; a hand-entered, sourced table dates the moves since 2019-20 no feed dates; "released" is not a
firing on any feed, and any source calling a parting mutual makes it mutual; an owner's decision is read from every
source's lines for the team that day. Those checks fail on the code before the review (382c18fdd2).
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


def grade_functions(names, here, **extra):
    """grade.py's own functions `names`, without importing grade.py (it reads the whole built out/ on import)."""
    tree = ast.parse(open(os.path.join(HERE, "gm", "grade.py")).read())
    fns = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    missing = set(names) - {f.name for f in fns}
    if missing:
        raise AssertionError(f"grade.py has no {sorted(missing)}")
    ns = dict({"json": json, "os": os, "HERE": here}, **extra)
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

    def test_the_moved_hires_are_listed_and_carried_unchanged(self):
        """Review of Dec 8 2026: with acting stints read as the head coach's, the three hires the B35 batch re-graded
        (Drew, Vaughn, Prunty) come back to their stored grade, so no batch: every moved grade is carried as stored."""
        moved = json.load(open(os.path.join(HERE, "gm", "decision_ids_moved.json")))["moved"]
        mine = {k: v for k, v in moved.items() if v.get("since") == "2026-12-08" and " hiring " in v["why"]}
        self.assertEqual(len(mine), MOVED_HIRES)
        self.assertFalse(set(v["to"] for v in moved.values()) & set(moved))          # no chains
        self.assertNotIn("B35", json.load(open(os.path.join(HERE, "gm", "at_time_regrade.json")))["batches"])

    def test_titles_dec_carries_them_too(self):
        src = open(os.path.join(HERE, "gm", "titles_dec.py")).read()
        self.assertTrue("carry_moved(" in src, "titles_dec.py does not carry a stored at-the-time titles grade to a moved id")


MOVED_HIRES = 266          # 240 redated from a feed or merged (B35) and 26 from the hand-entered table (review)


def page(cid, *rows):
    return {"id": cid, "name": cid, "seasons": [dict(season=se, team=t, g=g, w=w, exp=dict(w_talent=wt)) for se, t, g, w, wt in rows]}


def golden_state(build):
    """Golden State 2015-16 in miniature, as each Coaching Savant build publishes it. Before Dec 2026: Luke Walton's 43
    acting games (39-4) are a season on his page and an acting_for tenure; Kerr has his own 39 (34-5). From Dec 2026:
    Kerr's season holds all 82 (73-9), at his roster's expected 60.0 wins per 82, and Walton has no 2015-16 season."""
    kerr_exp82 = 60.0
    walton_lal = ("2017-18", "LAL", 82, 35, -4.0)
    if build == "old":
        tenures = [dict(season="2015-16", team="GSW", coach="kerrst01c", g=39, w=34),
                   dict(season="2015-16", team="GSW", coach="waltolu01c", acting_for="kerrst01c", g=43, w=39)]
        pages = [page("kerrst01c", ("2015-16", "GSW", 39, 34, round(82 * 34 / 39 - kerr_exp82, 2))),
                 page("waltolu01c", ("2015-16", "GSW", 43, 39, round(82 * 39 / 43 - 55.0, 2)), walton_lal)]
    else:
        tenures = [dict(season="2015-16", team="GSW", coach="kerrst01c", g=82, w=73)]
        pages = [page("kerrst01c", ("2015-16", "GSW", 82, 73, round(73 - kerr_exp82, 2))), page("waltolu01c", walton_lal)]
    d = tempfile.mkdtemp()
    os.makedirs(os.path.join(d, "public", "bcs", "c"))
    os.makedirs(os.path.join(d, "public", "bcs", "data"))
    json.dump({"tenures": tenures, "coaches": {}}, open(os.path.join(d, "public", "bcs", "data", "coaches.json"), "w"))
    for p in pages:
        json.dump(p, open(os.path.join(d, "public", "bcs", "c", p["id"] + ".json"), "w"))
    return d


class Review(unittest.TestCase):
    """The review of Dec 8 2026 (items 1-4). Each fails on 382c18fdd2."""

    def pages(self, build):
        import collections
        from functools import lru_cache
        names = ("coach_pages", "acting_games", "season_values")
        tree = ast.parse(open(os.path.join(HERE, "gm", "grade.py")).read())
        have = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
        ns = grade_functions([n for n in names if n in have], HERE, REPO=golden_state(build), lru_cache=lru_cache, collections=collections,
                             franchise=lambda team, date: team)
        # (to a hundredth of a win: the pages give w_talent to two decimals, so the expected wins backed out of one carry that)
        return {k: {t: (round(v, 2), round(g, 4)) for t, (v, g) in seas.items()} for k, (c, seas) in ns["coach_pages"]().items()}

    def test_1_acting_games_are_the_head_coachs_whichever_build_is_published(self):
        """Walton's Lakers firing (2019) was graded with his 39-4 for Kerr counted as his record on the old pages."""
        old, new = self.pages("old"), self.pages("new")
        self.assertNotIn(("GSW", 2016), old["waltolu01c"])
        self.assertEqual(old, new)
        self.assertEqual(old["kerrst01c"][("GSW", 2016)], (13.0, 1.0))          # 73 wins against 60.0 expected, 82 games

    def test_2_the_hand_entered_table(self):
        import coach_moves as CM
        kinds = set(CM.HIRE_KINDS) | set(CM.DEPART_KINDS)
        for d, t, c, k, src, what in CM.MOVES:
            self.assertRegex(d, r"^20(19|2\d)-\d\d-\d\d$")
            self.assertIn(k, kinds)
            self.assertTrue(src.startswith("https://") and "basketball-reference" not in src, src)
            self.assertTrue(0 < len(what) <= 160 and '"' not in what, what)          # our words, short, no quotation
        self.assertEqual(len({(d, t, c, k in CM.HIRE_KINDS) for d, t, c, k, *_ in CM.MOVES}), len(CM.MOVES))

    def test_2_named_repro_cases(self):
        """B34: Mike Brown (Sacramento, Dec 2024), Budenholzer (Phoenix, Apr 2025), Willie Green (New Orleans, Nov 2025)
        were "not sourced"; B35: Brown's Knicks hire (July 2025) was dated on his first game."""
        import coach_moves as CM
        tenures = [ten("2024-25", "SAC", "brownmi99c", "2024-10-24", "2024-12-26", g=31),
                   ten("2024-25", "SAC", "chrisdo01c", "2024-12-28", "2025-04-13", g=51),
                   ten("2024-25", "PHO", "budenmi99c", "2024-10-23", "2025-04-13"),
                   ten("2025-26", "PHO", "ottjo99c", "2025-10-22", "2026-04-12"),
                   ten("2025-26", "NOP", "greenwi01c", "2025-10-22", "2025-11-14", g=12),
                   ten("2025-26", "NOP", "borreja99c", "2025-11-16", "2026-04-12", g=70),
                   ten("2024-25", "NYK", "thiboto99c", "2024-10-22", "2025-05-31"),
                   ten("2025-26", "NYK", "brownmi99c", "2025-10-22", "2026-04-12")]
        mv = CM.moves(CM.spells(tenures, FR), CM.table_events(), lambda s: NAMES.get(s, s), "2026-12-08")
        by = {(m["team"], m["coach"]): m for m in mv}
        got = {k: (m["departure"]["date"], m["departure"]["kind"], m["departure"]["hand"]) for k, m in by.items() if m["departure"]}
        self.assertEqual(got[("SAC", "brownmi99c")], ("2024-12-27", "fired", True))
        self.assertEqual(got[("PHO", "budenmi99c")], ("2025-04-14", "fired", True))
        self.assertEqual(got[("NOP", "greenwi01c")], ("2025-11-15", "fired", True))
        h = by[("NYK", "brownmi99c")]["hire"]
        self.assertEqual((h["date"], h["estimated"], h["hand"]), ("2025-07-07", False, True))
        self.assertEqual((by[("SAC", "chrisdo01c")]["hire"]["date"], by[("SAC", "chrisdo01c")]["hire"]["kind"]), ("2024-12-27", "interim"))

    def test_2_a_table_row_outranks_a_feed(self):
        """A feed refreshed later must not redate a hand-entered move (its id holds the date)."""
        import coach_moves as CM
        tenures = [ten("2024-25", "PHO", "budenmi99c", "2024-10-23", "2025-04-13"), ten("2025-26", "PHO", "ottjo99c", "2025-10-22", "2026-04-12")]
        ev = CM.table_events() + CM.espn_events([espn("2025-04-13", "PHO", "Fired head coach Mike Budenholzer.")], FR)
        mv = CM.moves(CM.spells(tenures, FR), ev, lambda s: {"budenmi99c": "Mike Budenholzer"}.get(s, s), "2026-12-08")
        self.assertEqual((mv[0]["departure"]["date"], mv[0]["departure"]["feed"]), ("2025-04-14", "table"))

    def test_3_released_is_not_a_firing_on_any_feed(self):
        import coach_moves as CM
        self.assertEqual(CM.espn_kind("Released head coach Wes Unseld Jr."), "released")
        self.assertNotIn("released", CM.FIRING_KINDS)
        self.assertEqual(CM.espn_kind("Relieved head coach Mike Brown of his duties."), "fired")

    def test_3_mutual_if_any_source_says_so(self):
        """Atlanta, Apr 25 2018: the coach page says fired, ESPN says mutually agreed."""
        import coach_moves as CM
        coaches = {"budenmi99c": {"transactions": [["2018-04-25", "Fired as Head Coach by the Atlanta Hawks."]]}}
        tenures = [ten("2017-18", "ATL", "budenmi99c", "2017-10-18", "2018-04-11"), ten("2018-19", "ATL", "piercll01c", "2018-10-17", "2019-04-10")]
        ev = CM.br_coach_events(coaches, lambda n, d: "ATL") + CM.espn_events(
            [espn("2018-04-25", "ATL", "Mutually agreed to part ways with head coach Mike Budenholzer.")], FR)
        mv = CM.moves(CM.spells(tenures, FR), ev, lambda s: {"budenmi99c": "Mike Budenholzer"}.get(s, s), "2026-12-08")
        dp = mv[0]["departure"]
        self.assertEqual((dp["date"], dp["kind"], dp["feed"]), ("2018-04-25", "mutual", "br_coach"))

    def test_4_every_sources_lines_every_sentence(self):
        import coach_moves as CM
        bkn = "Fired coach Lionel Hollins. Reassigned general manager Billy King. Named assistant coach Tony Brown interim head coach."
        self.assertTrue(CM.owner_line({"line": bkn}))
        page_line = {"date": "2016-01-10", "text": "Fired as Head Coach by the Brooklyn Nets."}           # the coach page's line, chosen to date it
        self.assertFalse(CM.owner_line(page_line, "BRK", {}))
        self.assertTrue(CM.owner_line(page_line, "BRK", {("BRK", "2016-01-10"): [bkn]}))
        self.assertTrue(CM.owner_line(page_line, "BRK", {("BRK", "2016-01-10"): ["The Brooklyn Nets reassigned General Manager Billy King."]}))
        den = {"date": "2025-04-08", "text": "Fired as Head Coach by the Denver Nuggets."}
        self.assertTrue(CM.owner_line(den, "DEN", {("DEN", "2025-04-08"): [
            "Fired head coach Michael Malone and general manager Calvin Booth. Named David Adelman interim head coach."]}))
        self.assertFalse(CM.owner_line(den, "DEN", {("DEN", "2025-04-09"): ["Fired general manager Calvin Booth."]}))   # another day
        self.assertFalse(CM.owner_line(den, "DEN", {("DEN", "2025-04-08"): ["Named Jim Smith general manager."]}))
        idx = CM.line_index([espn("2016-01-10", "BRK", bkn)], [dict(date="2016-01-10", text="The Brooklyn Nets reassigned General Manager Billy King.")],
                            FR, BY_NAME)
        self.assertEqual(len(idx[("BRK", "2016-01-10")]), 2)



class Reply08(unittest.TestCase):
    """Reply 08 (Dec 9 2026). Each fails on 55ff528aaf.
    2. "Not retained" is listed as a firing, flagged with what the source says (Brooks 2021, Silas 2023).
    3. Sacramento named Mike Woodson interim the day it fired Doug Christie (Dec 3 2026)."""

    def moves(self, tenures, extra=()):
        import coach_moves as CM
        ev = CM.table_events() + CM.espn_events(list(extra), lambda team, date: team)
        names = {"brooksc01c": "Scott Brooks", "unselwe02c": "Wes Unseld Jr.", "silasst01c": "Stephen Silas", "udokaim01c": "Ime Udoka",
                 "chrisdo01c": "Doug Christie", "woodsmi01c": "Mike Woodson"}
        return CM.moves(CM.spells(tenures, FR), ev, lambda c: names.get(c, c), "2026-12-08"), ev, CM

    def not_retained(self):
        return self.moves([ten("2020-21", "WAS", "brooksc01c", "2020-12-23", "2021-06-02", g=77),
                           ten("2021-22", "WAS", "unselwe02c", "2021-10-20", "2022-04-10"),
                           ten("2022-23", "HOU", "silasst01c", "2022-10-19", "2023-04-09"),
                           ten("2023-24", "HOU", "udokaim01c", "2023-10-25", "2024-04-14")])

    def test_2_not_retained_is_a_firing(self):
        mv, ev, CM = self.not_retained()
        self.assertIn("not retained", CM.FIRING_KINDS)
        got = {m["coach"]: (m["departure"]["date"], m["departure"]["kind"], m["departure"].get("why")) for m in mv if m["departure"]}
        self.assertEqual(got["brooksc01c"], ("2021-06-16", "not retained", "contract not renewed"))   # "will not extend the contract"
        self.assertEqual(got["silasst01c"], ("2023-04-10", "not retained", "option declined"))        # "not to pick up his option"

    def test_2_listed_and_flagged(self):
        import collections
        mv, ev, CM = self.not_retained()
        pages = {c: ({"name": c}, {(t, y): (v, 82.0) for t, y, v in rows}) for c, rows in {
            "brooksc01c": [("WAS", 2020, 1.0), ("WAS", 2021, 0.5)], "unselwe02c": [("WAS", 2022, -2.0)],
            "silasst01c": [("HOU", 2021, -3.0), ("HOU", 2022, -2.0), ("HOU", 2023, -1.0)], "udokaim01c": [("HOU", 2024, 2.0)]}.items()}
        ns = grade_functions(("coach_firings", "season_of", "w", "_season", "stable_id"), HERE, collections=collections,
                             coach_moves_loaded=lambda: (mv, ev, CM), coach_pages=lambda: pages, np=__import__("numpy"),
                             credit=lambda team, d: {"people": [{"person": "GM " + team, "weight": 1.0}]}, TODAY="2026-12-08",
                             POINTS_PER_WIN=31.7, HORIZON=10, DISCOUNT=0.0, KEPT={}, FIRING_NOTE="not graded on its own")
        out = {d["coach_id"]: d for d in ns["coach_firings"]()}
        self.assertEqual(out["brooksc01c"]["low_confidence"], ["contract not renewed", CM.HAND_NOTE])
        self.assertEqual(out["silasst01c"]["low_confidence"], ["option declined", CM.HAND_NOTE])
        self.assertEqual((out["silasst01c"]["date"], out["silasst01c"]["credit"]["people"][0]["person"]), ("2023-04-10", "GM HOU"))
        self.assertEqual((out["silasst01c"]["at_time"], out["silasst01c"]["turned_out"], out["silasst01c"]["turned_out_note"]),
                         (None, None, "not graded on its own"))               # B461: the next coach's wins count once, in his own hire
        self.assertEqual(out["silasst01c"]["replacement"], "udokaim01c")

    def test_3_woodson_interim_the_day_christie_was_fired(self):
        mv, ev, CM = self.moves([ten("2026-27", "SAC", "chrisdo01c", "2026-10-21", "2026-12-02", g=21),
                                 ten("2026-27", "SAC", "woodsmi01c", "2026-12-04", "2026-12-07", g=3)],
                                [espn("2026-12-03", "SAC", "Fired head coach Doug Christie.")])
        h = next(m for m in mv if m["coach"] == "woodsmi01c")["hire"]
        self.assertEqual((h["date"], h["kind"], h["estimated"], h["hand"]), ("2026-12-03", "interim", False, True))
        self.assertTrue(h["source"].startswith("https://www.nba.com/news/kings-fire-coach-doug-christie"))
        dp = next(m for m in mv if m["coach"] == "chrisdo01c")["departure"]
        self.assertEqual((dp["date"], dp["kind"]), ("2026-12-03", "fired"))


class B64(unittest.TestCase):
    """Dec 2026: the card's Win % (the games from 1996-97) carried the header's explainer (1946-47, Basketball-
    Reference), so a coach with seasons before 1996-97 read two numbers under one; the Most wins board said "the
    games he coached" after B27 had credited an acting coach's games to the head coach of record."""

    def test_no_card_stat_claims_seasons_before_the_game_level_data(self):
        import re
        import config as CF
        src = open(os.path.join(HERE, "coaching", "modules.py")).read()
        computed = set(re.findall(r'v\["([a-z0-9_]+)"\]\s*=', src))
        self.assertIn("winpct", computed)
        early = [s["key"] for s in CF.STATS if s["key"] in computed and s["first"] < "1996-97"]
        self.assertEqual(early, [], "a card stat computed from the coach-team-seasons (1996-97 on) says it starts earlier")
        w = CF.BY_KEY["winpct"]
        self.assertNotIn("Basketball-Reference", w["source"])
        self.assertIn("1996-97", w["what"])

    def test_most_wins_says_how_it_credits(self):
        src = open(os.path.join(HERE, "coaching", "build.py")).read()
        i = src.index('board("most_wins"')
        line = src[i:src.index("\n", i)]
        self.assertNotIn("in the games he coached", line)
        self.assertIn("acting coach", line)

if __name__ == "__main__":
    unittest.main(verbosity=1)
