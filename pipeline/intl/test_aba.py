"""test_aba.py: the ABA League reader (sources/aba.py). Run with test_intl.py by `npm run check:savant-intl`.

The pages here are made up in the site's own layout: no page or play of the league's is in this repo.
Each test is a way the reader has been wrong, or could be without anyone noticing.
"""
import csv
import datetime as dt
import gzip
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from intl import cloud_intl as CI  # noqa: E402
from intl import crosswalk as X  # noqa: E402
from intl import flags as F  # noqa: E402
from intl import identity as ID  # noqa: E402
from intl import leagues as L  # noqa: E402
from intl import positions as P  # noqa: E402
from intl import rebuild as R  # noqa: E402
from intl import season as SZ  # noqa: E402
from intl.sources import aba  # noqa: E402

HEAD = ["", "Min", "Pts", "%", "M", "A", "%", "M", "A", "%", "M", "A", "%", "D", "O", "T", "Ass", "St", "To", "Fv", "Ag",
        "Cm", "Rv", "Paint", "2ndCh", "FstBr", "+/-", "Val"]
HOME, AWAY = "HOM", "AWY"


def link(n):
    return f"<a href='/player/{n}/25/1/x/' class='p'>Man {n}</a>"


def tr(*c):
    return "<tr>" + "".join(f"<td>{x}</td>" for x in c) + "</tr>"


def box_row(n, mins, two=0, three=0, ft=0, dreb=0, star=False):
    pts = 2 * two + 3 * three + ft
    return tr(n, link(n).replace("</a>", " *</a>" if star else "</a>"), mins, pts, 0, two, two, 100, three, three, 100, ft, ft, 100,
              dreb, 0, dreb, *[0] * 5, 0, 0, 0, 0, 0, 0, pts)


def page(gc=7, sez=25, score_two=2, extra=(), head=HEAD):
    """Home men 1 to 6, away men 11 to 15. Man 6 comes on in the break before the second quarter for man 1."""
    home = [box_row(1, "10:00", two=score_two, star=True)] + [box_row(n, "40:00", star=True) for n in (2, 3, 4)]
    home += [box_row(5, "40:00", three=1, star=True), box_row(6, "30:00", dreb=1), tr(9, link(9), "00:00", "")]
    away = [box_row(11, "40:00", two=1, star=True)] + [box_row(n, "40:00", star=True) for n in (12, 13, 14, 15)]
    tab = "".join("<table>" + tr(*["", "overall"]) + tr(*head) + "".join(t) + "</table>" for t in (home, away))
    q = {1: [("", "game started", "")] + [(f"{link(n)}. in starting lineup", "", "") for n in range(1, 6)]
            + [("", "", f"{link(n)}. in starting lineup") for n in range(11, 16)]
            + [("", "start of 1. quarter", ""), (f"{link(1)}. made 2 points (dunk)", "09:00 2 : 0", ""),
               ("", "08:00 2 : 2", f"{link(11)}. made 2 points (layup)"), (f"{link(1)}. made 2 points (layup)", "07:00 4 : 2", "")]
            + list(extra) + [("", "end of 1. quarter", ""), (f"{link(1)}. substitution (out)", "10:00", ""),
                             (f"{link(6)}. substitution (in)", "10:00", "")],
         2: [("", "start of 2. quarter", ""), ("", "05:00", "(24sec)"), (f"{link(6)}. rebound (defensive)", "04:00", ""),
             ("", "end of 2. quarter", "")],
         3: [("", "start of 3. quarter", ""), ("", "end of 3. quarter", "")],
         4: [("", "start of 4. quarter", ""), (f"{link(5)}. made 3 points (jump shot)", "00:30 7 : 2", ""),
             ("", "end of 4. quarter", ""), ("", "game finished", "")], 5: []}
    pbp = "".join('<table class="table match_table_play_by_play hidden-xs"><tbody>' + "".join(tr(*r) for r in reversed(v))
                  + "</tbody></table>" for v in q.values())
    hid = "".join(f'<input type="hidden" value="{v}" id="match_data_{k}">'
                  for k, v in (("id", gc), ("sez", sez), ("lea", 1), ("home", "Home Club"), ("guest", "Away Club")))
    return (f"{hid}<h1 class=\"main_title\">HOM - AWY</h1><table class='fake_table'></table><a href='/team/91/{sez}/1/h/'>"
            f"</a><a href='/team/101/{sez}/1/a/'></a><div id=\"Boxscore\">{tab}</div>{pbp}")


ROW = {"gameCode": 7, "played": True, "score": (7, 2), "date": "2025-10-06", "round": "ROUND 1", "phase": "RS"}


def read(html, row=ROW, gc=7):
    with mock.patch.object(aba, "_read", return_value=html):
        return aba.normalize("ABA", "25", gc, row, "aba", "2025-26")


class Door(unittest.TestCase):
    """The league's robots.txt closes the shot files. No code path may reach them."""

    def test_closed_paths_are_refused_before_any_request(self):
        for p in ("/live-match/rezultati-1718/shotchart.json", "/stats/get/1", "/stats/get2.php", "/_genius/x", "/player/1/upload/x",
                  "/player/1/userpics/x", "/team/1/25/1/roster/../../../../stats/get/",
                  "/match/1/25/1/userpics/a", "/match/1/25/1/Overview/../../../../stats/get/", "/match/1/25/2/Overview"):
            with mock.patch("urllib.request.urlopen") as net, self.assertRaises(ValueError):
                aba.fetch(p)
            net.assert_not_called()
        self.assertTrue(aba.allowed("/match/15/25/1/Overview") and aba.allowed("/calendar/25/1/"))

    def test_a_changed_robots_file_stops_the_pull(self):
        ok = "User-agent: *\nCrawl-delay: 2\nDisallow: /stats/get/\n"
        self.assertTrue(aba.robots_ok(ok))
        self.assertFalse(aba.robots_ok(ok + "Disallow: /match/\n"))
        self.assertFalse(aba.robots_ok(ok.replace("delay: 2", "delay: 10")))

    def test_a_refusal_is_not_retried(self):
        err = aba.urllib.error.HTTPError("u", 403, "no", {}, None)
        with mock.patch.object(aba, "DELAY", 0), mock.patch("urllib.request.urlopen", side_effect=err) as net:
            with self.assertRaises(RuntimeError):
                aba.fetch("/match/1/25/1/Overview")
        self.assertEqual(net.call_count, 1)

    def test_requests_name_nobody(self):
        self.assertNotIn("@", aba.UA)
        self.assertNotIn("wcehoops", aba.UA.lower())

    def test_a_page_for_another_game_is_never_kept(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(aba.http, "ROOT", d), \
                mock.patch.object(aba, "fetch", return_value=page(gc=8)):
            with self.assertRaises(RuntimeError):
                aba.pull_game("ABA", "25", 7)
            self.assertFalse(os.path.exists(os.path.join(d, aba.game_path("25", 7))))
            with mock.patch.object(aba, "fetch", return_value=page(gc=7)):
                aba.pull_game("ABA", "25", 7)
            with gzip.open(os.path.join(d, aba.game_path("25", 7)), "rt", encoding="utf-8") as f:
                self.assertTrue(aba.is_game(f.read(), "25", 7))
        self.assertIsNone(read(page(gc=8)))


class Game(unittest.TestCase):
    def test_the_box_is_read_under_its_own_headings(self):
        g = read(page())
        p = {x["eid"]: x for x in g["players"]}
        self.assertEqual((p["1"]["min"], p["1"]["pts"], p["1"]["fgm"], p["1"]["fga"], p["1"]["starter"]), (10, 4, 2, 2, True))
        self.assertEqual((p["5"]["pts"], p["5"]["fg3m"]), (3, 1))
        self.assertEqual((p["6"]["dreb"], p["6"]["reb"], p["6"]["starter"], p["6"]["name"]), (1, 1, False, "Man 6"))
        self.assertTrue(p["9"]["dnp"])
        self.assertEqual({t["name"]: t["score"] for t in g["teams"].values()}, {"Home Club": 7, "Away Club": 2})

    def test_a_changed_box_score_layout_stops_the_reader(self):
        with self.assertRaises(ValueError):
            read(page(head=[h for h in HEAD if h != "St"]))
        with self.assertRaises(ValueError):
            read(page(head=HEAD[:23] + HEAD[24:]))            # one advanced column gone: every later stat would shift

    def test_a_change_in_the_break_belongs_to_the_next_quarter(self):
        g = read(page())
        subs = [(x["eid"], x["kind"], x["period"]) for x in g["plays"] if x["kind"] in ("in", "out")]
        self.assertEqual(subs, [("1", "out", 2), ("6", "in", 2)])
        gate = R.rebuild_game(g)["gate"]
        self.assertTrue(gate["seeds_ok"])
        self.assertEqual(gate["minutes_within"], gate["minutes_players"])
        self.assertEqual(gate["box_match"], gate["box_players"])

    def test_quarters_go_by_their_printed_number(self):
        g = read(page().replace(tr("", "start of 1. quarter", ""), ""))
        self.assertEqual([(x["period"], x["kind"]) for x in g["plays"] if x["kind"] in ("period_start", "period_end")],
                         [(1, "period_end"), (2, "period_start"), (2, "period_end"), (3, "period_start"), (3, "period_end"),
                          (4, "period_start"), (4, "period_end")])
        self.assertEqual([x["period"] for x in g["plays"] if x["kind"] == "fg3"], [4])
        ot = read(page().replace("start of 4. quarter", "start of OT1").replace("end of 4. quarter", "end of OT1"))
        self.assertEqual(max(x["period"] for x in ot["plays"]), 5)

    def test_a_starter_logged_in_at_the_tip_is_still_a_starter(self):
        tip = "".join(tr(f"{link(n)}. substitution (in)", "10:00", "") for n in range(1, 6))
        start = tr("", "start of 1. quarter", "")
        for html in (page().replace(start, tip + start), page().replace(start, start + tip)):
            g = read(html)
            gate = R.rebuild_game(g)["gate"]
            self.assertEqual([x["period"] for x in g["plays"] if x["kind"] == "in"], [2])
            self.assertEqual((gate["seeds_ok"], gate["minutes_within"]), (True, gate["minutes_players"]))

    def test_only_a_clock_violation_is_a_team_turnover(self):
        g = read(page(extra=[("(coachTechnical)", "06:00", ""), ("(outofbounds)", "05:30", ""), ("(foul)", "05:00", ""),
                             ("(offensivedeadball)", "04:00", ""), ("(defensive)", "03:00", "")]))
        self.assertEqual(g["team_box"], {HOME: {"oreb": 0, "dreb": 1, "tov": 0}, AWAY: {"oreb": 0, "dreb": 0, "tov": 1}})
        self.assertEqual([x["kind"] for x in g["plays"] if x["subtype"] == "coachTechnical"], ["foul_t"])
        self.assertEqual(g["unknown_kinds"], {})

    def test_a_line_it_does_not_know_is_reported(self):
        g = read(page(extra=[("(somethingnew)", "06:00", ""), (f"{link(2)}. juggled", "05:00", "")]))
        self.assertEqual(g["unknown_kinds"], {"(somethingnew)": 1, "juggled": 1})

    def test_a_game_whose_scores_disagree_is_left_out(self):
        with mock.patch("sys.stderr"):
            self.assertIsNone(read(page(score_two=3)))                     # the box has two points more
            self.assertIsNone(read(page(), dict(ROW, score=(9, 2))))      # the calendar has
            short = read(page().replace("made 2 points (layup)", "missed 2 points (layup)"))
        # the plays miss a basket the box and the calendar both have: his points count, the plays are not used
        self.assertEqual((short["plays"], sum(p["pts"] for p in short["players"])), ([], 9))
        self.assertTrue(read(page())["plays"])

    def test_a_slip_in_the_printed_score_is_not_copied(self):
        g = read(page().replace("07:00 4 : 2", "07:00 4 : 1"))
        self.assertEqual([(x["score_home"], x["score_away"]) for x in g["plays"] if x["made"]], [(2, 0), (2, 2), (4, 2), (7, 2)])


class Calendar(unittest.TestCase):
    def test_played_games_phases_and_dates(self):
        def row(n, score, day):
            return tr(f"<a href='/match/{n}/25/1/Overview/x/'>A - B</a>", score, f"Friday, {day} 18:30 CET")
        html = ('<a aria-controls="#collapse_1">ROUND 1 <i ></i></a>' + row(2, "92 : 88", "03.10.2025") + row(1, "", "04.10.2025")
                + row(3, "0 : 0", "05.10.2025") + '<a aria-controls="#collapse_2">Semi-finals, Round 1 <i ></i></a>'
                + row(9, "70 : 71", "01.06.2026") + row(9, "70 : 71", "01.06.2026"))
        got = [(g["gameCode"], g["played"], g["phase"], g["date"]) for g in aba.parse_calendar(html, "25")]
        self.assertEqual(got, [(1, False, "RS", "2025-10-04"), (2, True, "RS", "2025-10-03"), (3, False, "RS", "2025-10-05"),
                               (9, True, "SF", "2026-06-01")])
        self.assertEqual([g["utcDate"] for g in aba.parse_calendar(html, "25")][1::2], ["2025-10-03T16:30:00Z", "2026-06-01T16:30:00Z"])


def roster(*men):
    head = tr("#", "", "Name", "Position", "Height", "Date of Birth", "Nationality")
    return '<table id="team_roster_table">' + head + "".join(tr("", "", f"<a href='/player/{n}/25/1/x/'>{nm}</a>", *rest) for n, nm, *rest in men) + "</table>"


class People(unittest.TestCase):
    def test_a_roster_row(self):
        got = aba.parse_roster(roster((5, "Uroš Example", "Power Forward", "205", "03.04.2001", "SRB"), (6, "No Date", "", "", "00.00.0000", "")))
        self.assertEqual(got[0], {"code": "5", "name": "Uroš Example", "pos": "Forward", "ht": "205", "bdate": "2001-04-03", "nat": "SRB"})
        self.assertEqual(len(got), 1)                      # every column blank: the head coach

    def test_every_stage_the_calendars_name(self):
        for head, want in (("ROUND 26", "RS"), ("Semifinal", "SF"), ("Semifinal Round 5", "SF"), ("Semi-finals, Round 1", "SF"),
                           ("Final Round 2", "F"), ("Finals Round 4", "F"), ("Quarter-Finals Round 3", "QF"),
                           ("Preliminary Playoffs Round 2", "PO"), ("Top8 - R3", "TS"), ("Play-out - R7", "PT"), ("Play-in R1", "PI")):
            self.assertEqual(aba._phase(head), want, head)
        with self.assertRaises(ValueError):
            aba._phase("Super Final Eight")

    def test_rounds(self):
        self.assertEqual([aba.round_of(x) for x in ("ROUND 13", "Top8 - R3", "Finals, Round 4", "")], [13, "Top8 - R3", "Finals, Round 4", None])

    def test_two_clubs_never_share_a_code(self):
        with mock.patch.object(aba, "_clubs", {}):
            self.assertEqual(read(page())["home"], "HOM")
            with self.assertRaises(ValueError):
                read(page().replace("/team/91/", "/team/55/"))

    def test_country_codes(self):
        self.assertEqual([F.iso(F.from_iso3(c)) for c in ("HRV", "SVN", "SRB", "NGA", "NER", "DEU")], ["hr", "si", "rs", "ng", "ne", "de"])
        self.assertIsNone(F.from_iso3("XXX"))
        self.assertEqual(F.iso(F.from_iso3("USA/NGA")), "us")       # two passports: the first the league lists
        self.assertTrue(all(v in F.MAP and k not in F.MAP for k, v in F.ISO3.items()))

    def test_every_league_is_cut_with_the_same_position_shares(self):
        """NBA Savant split Big into Forward and Center: the shares must not follow it into a missing bucket."""
        share = P.nba_shares()
        self.assertEqual(set(share), {"Guard", "Wing", "Big"})
        self.assertAlmostEqual(sum(share.values()), 1, 6)

    def test_a_changed_roster_table_stops_the_reader(self):
        with self.assertRaises(ValueError):
            aba.parse_roster(roster((5, "A B", "Guard", "190", "03.04.2001", "SRB")).replace("Height", "Weight"))


def window(day, name, ht=200, wide=18):
    d = dt.date.fromisoformat(day).toordinal()
    return {"name": name, "lo": d - wide, "hi": d + wide, "ht": ht}


class OneMan(unittest.TestCase):
    """A man on file from the EuroLeague keeps his id; nobody is joined on a guess."""
    HAVE = {"el1": window("2001-04-03", "Uros Example"), "el2": window("1999-01-01", "Marko Sample"),
            "el3": window("1999-01-05", "Marko Sample"), "el4": window("1995-05-05", "Aleksandar Longname", 205)}

    def one(self, name, day, ht="200", ruled=None):
        found, ask = X.match({"7": {"name": name, "bdate": day, "ht": ht}}, self.HAVE, ruled)
        return found.get("7", (None,))[0], len(ask)

    def test_name_and_birthdate_both_have_to_fit(self):
        self.assertEqual(self.one("Uroš Example", "2001-04-10"), ("el1", 0))
        self.assertEqual(self.one("Uroš Example", "2002-04-03"), (None, 0))       # a namesake
        self.assertEqual(self.one("Petar Example", "2001-04-03"), (None, 1))      # a twin: asked, never joined
        self.assertEqual(self.one("Uroš Example", None), (None, 0))

    def test_two_who_fit_are_a_question_not_an_answer(self):
        self.assertEqual(self.one("Marko Sample", "1999-01-03"), (None, 1))
        self.assertEqual(self.one("Marko Sample", "1999-01-03", ruled={("7", "el3"): "same"}), ("el3", 0))
        self.assertEqual(self.one("Marko Sample", "1999-01-03", ruled={("7", "el3"): "apart"}), ("el2", 0))

    def test_a_near_name_needs_the_height(self):
        self.assertEqual(self.one("Aleksandar Longnam", "1995-05-05", "206"), ("el4", 0))
        self.assertEqual(self.one("Aleksandar Longnam", "1995-05-05", "190"), (None, 1))

    def test_a_nickname_is_asked_and_a_ruling_settles_it(self):
        self.HAVE = dict(self.HAVE, el5=window("1990-02-02", "Nick Longname"))
        self.assertEqual(self.one("Nicholas Alan Longname", "1990-02-02"), (None, 1))
        self.assertEqual(self.one("Nicholas Alan Longname", "1990-02-02", ruled={("7", "el5"): "same"}), ("el5", 0))
        self.assertEqual(self.one("Nicholas Alan Longname", "1990-02-02", ruled={("7", "el5"): "apart"}), (None, 0))

    def test_every_ruling_names_a_man_in_the_file(self):
        with open(os.path.join(os.path.dirname(X.path("aba")), "..", "manual", "aba_same.csv"), newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertTrue(all(r["verdict"] in ("same", "apart", "twice") and r["why"] for r in rows))
        for r in rows:
            if r["verdict"] != "apart":
                self.assertEqual(ID.wid_for("aba", r["code"]), r["wce_intl_id"], r["why"])

    def test_two_codes_for_one_man_are_asked(self):
        m = {"name": "Uroš Example", "bdate": "2001-04-03", "ht": "200"}
        found, ask = X.match({"7": m, "8": m}, self.HAVE)
        self.assertEqual((found, len(ask)), ({}, 2))

    def test_nobody_plays_two_games_on_one_day(self):
        self.assertEqual(X.clashes({"7": ("el1", "name")}, {"7": {"2025-10-06", "2025-10-09"}}, {"el1": {"2025-10-09": "Club"}}),
                         [("7", "el1", "2025-10-09")])
        for ruling, left in (("same", 1), ("twice", 0)):       # only a ruling about that very day lets it through
            found, _ = X.match({"7": {"name": "Uroš Example", "bdate": "2001-04-03", "ht": "200"}}, self.HAVE, {("7", "el1"): ruling})
            self.assertEqual(len(X.clashes(found, {"7": {"2025-10-09"}}, {"el1": {"2025-10-09": "Club"}})), left)

    def test_one_name_and_birthdates_weeks_apart_is_a_second_card(self):
        # Saulius Kuzminskas: the EuroLeague's ages leave a window weeks from the birthdate the ABA League prints
        d = X.dt.date(1982, 3, 30).toordinal()
        men = {"809": {"name": "Saulius Kuzminskas", "bdate": "1982-03-30", "ht": 211}}
        on = lambda lo, hi: {"elBVA": {"name": "Saulius Kuzminskas", "lo": lo, "hi": hi, "ht": 211}}  # noqa: E731
        self.assertEqual(X.match(men, on(d + 20, d + 25))[0], {})                         # not joined without a ruling
        self.assertEqual([t[0] for t in X.twins(men, {}, on(d + 20, d + 25), set())], ["809"])       # and not let through
        self.assertEqual(X.twins(men, {}, on(d + 60, d + 90), set()), [])                 # two men
        self.assertEqual(X.twins(men, {"809": ("elBVA", "ruled")}, on(d + 20, d + 25), set()), [])
        self.assertEqual(X.twins(men, {}, on(d + 20, d + 25), {frozenset(("ab809", "elBVA"))}), [])
        two = {"4526": {"name": "Miloš Milisavljević", "bdate": "1993-09-07"}, "2532": {"name": "Milos Milisavljevic", "bdate": "1993-09-07"}}
        self.assertEqual(len(X.twins(two, {}, {}, set())), 1)                             # two codes of the league's own

    def test_the_file_holds_ids_and_names_only(self):
        if os.path.exists(X.path("aba")):
            with open(X.path("aba"), newline="") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(list(rows[0]), ["source_person_id", "wce_intl_id", "rule", "name"])
            own = [r["wce_intl_id"] for r in rows if r["rule"] not in ("ruled", "twice")]
            self.assertEqual(len(set(own)), len(own))          # two league codes on one man only where someone ruled so
            self.assertFalse(set(own) & {r["wce_intl_id"] for r in rows if r["rule"] in ("ruled", "twice")})
            self.assertEqual(ID.wid_for("aba", rows[0]["source_person_id"]), rows[0]["wce_intl_id"])
        self.assertEqual(ID.wid_for("aba", "999999999"), "ab999999999")
        self.assertEqual(ID.wid_for("euroleague", "000001"), "el000001")


class Nightly(unittest.TestCase):
    def setUp(self):
        CI.DOWN.clear()
        CI._asked.clear()

    def run_current(self, publish):
        with mock.patch.dict(L.LEAGUES["aba"], publish=publish), mock.patch.object(CI.el, "seasons"), \
                mock.patch.object(CI.el, "season_codes", return_value=["E2026"]):
            return [c for c in CI.current() if c[0] == "aba"]

    def test_switched_off_it_asks_the_league_for_nothing(self):
        with mock.patch("urllib.request.urlopen") as net:
            self.assertEqual(self.run_current(False), [])
        net.assert_not_called()

    def test_switched_on_it_reads_the_season_in_progress(self):
        with mock.patch.object(aba, "check_robots"):
            self.assertEqual(self.run_current(True), [("aba", "2026-27", "ABA", "26")])

    def test_a_refusal_leaves_the_other_leagues_running(self):
        with mock.patch.object(aba, "check_robots", side_effect=RuntimeError("closed")), mock.patch("builtins.print"):
            self.assertEqual(self.run_current(True), [])
            self.assertIn("aba", CI.DOWN)
            CI.DOWN.clear()
            CI._asked.clear()
            with mock.patch.object(aba, "games", side_effect=RuntimeError("refused")):
                self.assertEqual(CI.rows_of("aba", "ABA", "26"), [])
        self.assertIn("aba", CI.DOWN)

    def test_the_heartbeat_and_the_season_name_a_game_alike(self):
        self.assertEqual(CI.gid("aba", "25", {"gameCode": 7}), read(page())["gid"])
        self.assertEqual(CI.gid("euroleague", "E2026", {"gameCode": 5}), "E2026_5")

    def test_a_league_that_waits_is_not_asked_again_at_every_look(self):
        now = CI.dt.datetime.now(CI.dt.timezone.utc)
        old = now - CI.dt.timedelta(hours=9)
        with mock.patch.object(CI, "finals", return_value=({"ABA26_9": old, "E2026_3": old}, [])), mock.patch("builtins.print"):
            for hours, down, have, want in ((1, {"aba": "x"}, ["E2026_3"], 0), (6, {"aba": "x"}, ["E2026_3"], 10),
                                            (1, {}, ["E2026_3"], 10), (1, {"aba": "x"}, [], 10)):
                b = {"last_ok": (now - CI.dt.timedelta(hours=hours)).isoformat(), "games": have, "down": down}
                with mock.patch.object(CI, "beat", return_value=b):
                    self.assertEqual(CI.check("."), want, (hours, down, have))
        self.assertTrue(CI.of("ABA9_6", {"aba": 1}))
        self.assertFalse(CI.of("E2026_3", {"aba": 1, "euroleague": 1}))

    def test_no_job_sets_the_preview_switch(self):
        root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
        d = os.path.join(root, ".github", "workflows")
        files = [os.path.join(d, f) for f in os.listdir(d)] + [os.path.join(root, "pipeline", "intl", f) for f in ("cloud_run.sh", "full_build.sh")]
        for f in files:
            with open(f, encoding="utf-8") as fh:
                self.assertNotIn("INTL_PREVIEW", fh.read(), f)


class Registered(unittest.TestCase):
    def test_published_and_no_shots(self):
        lg = L.LEAGUES["aba"]
        self.assertTrue(lg["publish"])                      # Adam's yes, Dec 30 2026
        self.assertIsNone(lg["shots_from"])
        self.assertIs(SZ.ADAPTERS["aba"], aba)
        self.assertEqual((L.tier("aba", "2016-17", "pbp"), L.tier("aba", "2017-18", "pbp"), L.tier("aba", "2025-26", "shots")),
                         ("box", "full", "box"))


class OpensOn(unittest.TestCase):
    def test_a_search_opens_the_card_it_always_did(self):
        from intl import build as B
        s = lambda *x: [{"league": l, "season": y} for l, y in x]  # noqa: E731
        two = s(("aba", "2025-26"), ("euroleague", "2026-27"), ("aba", "2026-27"))
        self.assertEqual(B.opens_on(two), two[1])
        one = s(("euroleague", "2024-25"), ("aba", "2025-26"))
        self.assertEqual(B.opens_on(one), one[1])                          # his latest season is only in the ABA League
        old = s(("euroleague", "2026-27"), ("nextgen", "2026-27"))
        self.assertEqual(B.opens_on(old), old[1])                          # the others as before


class NewestCard(unittest.TestCase):
    """Found in the Dec 30 2026 rehearsal: a man's old Next Gen height beat his EuroCup one, and moved his position."""
    def test_his_newest_card_wins_whatever_the_league(self):
        man = lambda **k: {"players": [dict({"id": "el1", "name": "A", "nat": "SLO", "nat_name": "Slovenia"}, **k)]}  # noqa: E731
        with tempfile.TemporaryDirectory() as root:
            for lg, lbl, card in (("nextgen", "2023-24", man(ht=196, wt=84)), ("eurocup", "2026-27", man(ht=200, wt=90)),
                                  ("euroleague", "2021-22", man(ht=190))):
                os.makedirs(os.path.join(root, lg, lbl))
                with gzip.open(os.path.join(root, lg, lbl, "players.json.gz"), "wt") as f:
                    json.dump(card, f)
            people = {"el1": {"id": "el1", "source": "aba", "code": "9", "seasons": {}, "name": "A.", "ht": 195}}
            ID.as_published(people, root)
        self.assertEqual((people["el1"]["ht"], people["el1"]["wt"], people["el1"]["name"]), (200, 90, "A"))


class NotTracked(unittest.TestCase):
    """B617: older box scores print no starters and 0 for every man's plus-minus."""
    def test_a_season_with_no_starters_has_none_and_not_zero(self):
        import pandas as pd
        from intl import build as B
        df = pd.DataFrame({"eid": ["1", "1", "2"], "starter": [False, False, False]})
        self.assertIsNone(B.starts_of(df))
        df.loc[0, "starter"] = True
        self.assertEqual(B.starts_of(df).to_dict(), {"1": 1, "2": 0})

    def test_fouls_drawn_count_only_the_games_that_have_them(self):
        import pandas as pd
        from intl import build as B, rapm
        cols = ("pts", "ast", "tov", "oreb", "fg3a", "fta", "fga", "rim_m", "dreb", "stl", "blk", "pf")
        t = pd.DataFrame([{**dict.fromkeys(cols, 1.0), "poss": 100.0, "dposs": 100.0, "fd": fd, "fd_poss": fp}
                          for fd, fp in ((6.0, 50.0), (2.0, 50.0), (0.0, 0.0))])
        self.assertEqual(rapm.features(t).fd.tolist(), [12.0, 4.0, 8.0])       # no game with them: the average man's
        df = pd.DataFrame({"gid": [f"g{i}" for i in range(20)], "has_fd": [True] * 19 + [False]})
        self.assertFalse(B.no_fouls_drawn(df))
        df.loc[0, "has_fd"] = False
        self.assertTrue(B.no_fouls_drawn(df))

    def test_the_fouls_drawn_rule_is_the_aba_leagues_alone(self):
        """B636, Dec 30 2026: two Next Gen games with none took the stat off that league's whole season."""
        import pandas as pd
        from intl import aggregate as A, build as B
        df = pd.DataFrame({"gid": ["g1", "g1", "g2", "g2"], "fd": [3, 1, 0, 0]})
        for lg in L.LEAGUES:
            got = A.has_fouls_drawn(df, lg)
            self.assertEqual(got.tolist(), [True, True, False, False] if lg == "aba" else [True] * 4, lg)
            self.assertEqual(B.no_fouls_drawn(df.assign(has_fd=got)), lg == "aba", lg)

    def test_a_game_of_zeros_has_no_plus_minus(self):
        import pandas as pd
        from intl import build as B
        g = pd.DataFrame({"gid": ["g1", "g1", "g2", "g2"], "pm": [0, 0, 5, 0]})
        self.assertEqual(B.without_pm(g), {"g1"})


class LeagueTotals(unittest.TestCase):
    def test_a_total_that_moves_stops_the_build(self):
        from intl import cases as K
        men, cols = K.load("aba")
        self.assertGreaterEqual(len(men), 5)
        self.assertTrue(all(len(m[3]) == len(cols) for m in men))
        season, code, name, want = men[0]
        rows = [dict({k: 0 for k in cols[1:]}, eid=code, min=20.0) for _ in range(want[0])]
        rows[0].update(zip(cols[1:], want[1:]))
        self.assertEqual(K.wrong(men[:1], cols, lambda s: rows), (1, []))
        rows[1]["ast"] = 1
        self.assertEqual(len(K.wrong(men[:1], cols, lambda s: rows)[1]), 1)
        self.assertEqual(K.wrong(men[:1], cols, lambda s: None), (0, []))


if __name__ == "__main__":
    unittest.main()
