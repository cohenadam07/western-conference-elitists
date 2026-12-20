"""Phase 3, item 2a (Dec 2026): the standing check on the published coaching files (refresh_live.standing_check, held
every night in the cloud refresh, and by `refresh_live.py --standing` before the Mac commits past seasons), B92 (the
challenge announcement ESPN logged twice) and B94 (one challenge split between the two teams).

    python3 -W ignore pipeline/basketball/tests_standing.py

Each planted case is the bug's own shape, made small; the published files are checked as they are. On the files
published before the bug squash (c551c09d3e^) the check finds problems in all seven groups (the PR lists them)."""
import gzip
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(HERE, "coaching"))
import refresh_live as R  # noqa: E402

GAMES = ["type", "coach", "gid", "date", "team", "fg3r", "trans_share", "o_trans_share", "pace"]
DECS = ["gid", "date", "team", "opp", "kind", "period", "clock", "a"]


def write_gz(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with gzip.open(path, "wt") as fh:
        json.dump(obj, fh)


def tags(lines):
    return sorted({p.rsplit("(", 1)[1].rstrip(")") for p in lines})


class Planted(unittest.TestCase):
    """A small league that holds, then each bug put back into it."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.pub = self.tmp.name
        # 2024-25: 400 regular-season team-games and 4 play-in, all as they should be
        self.games = [["RS", "Coach A", f"g{i}", "2025-01-01", "BOS", 0.40, 0.17, 0.17, 99.0] for i in range(400)]
        self.games += [["PI", "Coach B", f"p{i}", "2025-04-15", "MIA", 0.38, 0.16, 0.16, 97.0] for i in range(4)]
        self.other = {}                         # more seasons' games files: season -> rows
        # 2024-25 challenges: 420, one a team in a game, all with a result (in the games file's games, B157)
        self.decs = [[f"g{i}", "2025-01-01", "BOS", "NYK", "challenge", 2, 100.0, "overturned"] for i in range(400)]
        self.decs += [[f"g{i}", "2025-01-01", "NYK", "BOS", "challenge", 2, 300.0, "overturned"] for i in range(200, 220)]
        self.coaches = [dict(id="old01c", hc=True, first="1970-71"), dict(id="new01c", hc=True, first="2010-11")]
        self.pages = {"old01c": dict(records=[dict(season="1970-71", lg="NBA")], career=dict(stats={"tempo_ctl": dict(v=40.0, pct=50)})),
                      "new01c": dict(records=[], career=dict(stats={"tempo_ctl": dict(v=150.0, pct=None)}))}   # unranked: may run past 100

    def tearDown(self):
        self.tmp.cleanup()

    def run_check(self, known=None, live=None, columns=GAMES, in_progress="2099-00", minimums=None, known_games=None):
        write_gz(os.path.join(self.pub, "bcs", "data", "games", "2024-25.json.gz"), dict(columns=columns, rows=self.games))
        for s, rows in self.other.items():
            write_gz(os.path.join(self.pub, "bcs", "data", "games", f"{s}.json.gz"), dict(columns=GAMES, rows=rows))
        write_gz(os.path.join(self.pub, "bcs", "data", "decisions", "2024-25.json.gz"), dict(columns=DECS, rows=self.decs))
        os.makedirs(os.path.join(self.pub, "bcs", "c"), exist_ok=True)
        json.dump(dict(coaches=self.coaches), open(os.path.join(self.pub, "bcs", "index.json"), "w"))
        for k, v in self.pages.items():
            json.dump(v, open(os.path.join(self.pub, "bcs", "c", f"{k}.json"), "w"))
        return R.standing_check(self.pub, live=live, known=known or {}, in_progress=in_progress, minimums=minimums,
                                known_games=known_games or {})

    def tags(self, **kw):
        return tags(self.run_check(**kw)["problems"])

    def test_clean_and_what_it_covered(self):
        r = self.run_check()
        self.assertEqual((r["problems"], r["warnings"], r["notes"]), ([], [], []))
        self.assertEqual(r["covered"], {"game seasons": 1, "team-games": 404, "season averages": 1, "challenge seasons": 1,
                                        "challenges": 420, "coach pages": 2, "ranked tempo control": 1,
                                        "pre-1996-97 head coaches": 1, "files matched to the games": 1})

    def test_b09_transition_share(self):
        for r in self.games:
            r[6] = r[7] = 0.096                 # the 2026-27 feed before the fix
        self.assertEqual(self.tags(), ["B09/B24"])

    def test_b24_before_2017_18_has_its_own_floor(self):
        # B24's seasons before 2017-18 read 0.114-0.130 before the fix and 0.140-0.15 after: 0.128 held a 0.12 floor
        self.other["2010-11"] = [["RS", "Coach A", f"h{i}", "2011-01-01", "BOS", 0.30, 0.128, 0.128, 92.0] for i in range(400)]
        self.assertEqual(self.tags(), ["B09/B24"])
        for r in self.other["2010-11"]:
            r[6] = r[7] = 0.142
        self.assertEqual(self.tags(), [])
        for r in self.games:                    # 2017-18 on, 0.128 is inside the band (B24's own values overlap there)
            r[6] = r[7] = 0.128
        self.assertEqual(self.tags(), [])

    def test_b17_threes_and_pace(self):
        self.games[0][5] = 0                    # a three-point rate of 0
        self.assertEqual(self.tags(), ["B17"])
        self.games[0][5] = None                 # a blank is a game without play-by-play, not a fault
        self.assertEqual(self.tags(), [])
        for r in self.games[:20]:
            r[8] = 74.4                         # 20 of 400 under 80 (5%); the average stays above 85
        self.assertEqual(self.tags(), ["B17"])

    def test_b26_a_coach_on_every_game(self):
        self.games[-1][1] = None                # a play-in loser with no coach
        self.assertEqual(self.tags(), ["B26"])

    def test_b26_the_season_in_progress_may_run_past_the_registry(self):
        # its newest nights, before the Mac's registry.py reads them: neither coach nor game id (Nov 1 2026: 38
        # team-games on Oct 27-29, after Oct 26)
        for i, r in enumerate(self.games[:38]):
            r[1], r[2], r[3] = None, None, f"2025-05-{1 + i % 3:02d}"
        r = self.run_check(live="2024-25")
        self.assertEqual(r["problems"], [])
        self.assertIn("38 team-game(s) after 2025-04-15", " ".join(r["notes"]))
        self.assertEqual(tags(self.run_check(in_progress="2024-25")["problems"]), [])     # the strict paths too, on today's season
        self.assertEqual(self.tags(), ["B26"])  # a finished season: none allowed

    def test_b26_inside_the_covered_dates_stops_the_first_night(self):
        self.games[-1][1] = None                # a play-in loser, on a night the other games have coaches
        self.games[-1][3] = "2025-01-01"
        self.assertEqual(tags(self.run_check(live="2024-25")["problems"]), ["B26"])

    def test_b26_the_registry_may_lag_two_weeks_and_no_more(self):
        for i, r in enumerate(self.games[:30]):
            r[1], r[3] = None, f"2025-05-{1 + i:02d}"                # May 1 to May 30, after the play-in (Apr 15): 29 days
        self.assertEqual(tags(self.run_check(live="2024-25")["problems"]), ["B26"])
        for i, r in enumerate(self.games[:30]):
            r[3] = f"2025-05-{1 + i % 15:02d}"                         # May 1 to May 15: 14 days
        self.assertEqual(tags(self.run_check(live="2024-25")["problems"]), [])

    def test_b14_challenges(self):
        self.decs.append(["g0", "2025-01-01", "BOS", "NYK", "challenge", 2, 100.3, None])   # its announcement again
        self.assertEqual(self.tags(), ["B14/B92"])
        self.decs[-1][6] = 40.0                 # a second challenge later in the period: allowed
        self.assertEqual(self.tags(), [])
        self.decs.append(["g0", "2025-01-01", "BOS", "NYK", "challenge", 4, 10.0, "stands"])  # a third in one game
        self.assertEqual(self.tags(), ["B14"])
        self.decs.pop()
        for r in self.decs[:9]:
            r[7] = None                         # 9 of 421 with no result (2.1%)
        self.assertEqual(self.tags(), ["B14"])

    def test_b14_no_result_waits_for_400(self):
        del self.decs[390:]
        for r in self.decs[:9]:
            r[7] = None                         # 9 of 390: early in a season, noise (review of Dec 10)
        self.assertEqual(self.tags(), [])

    def test_b94_one_challenge_split_between_the_teams(self):
        # Mar 2 2021: "Clippers Coach's Challenge" on the instant of the Celtics' result
        self.decs.append(["g0", "2025-01-01", "NYK", "BOS", "challenge", 2, 100.0, None])
        self.assertEqual(self.tags(), ["B94"])
        self.decs[-1][6] = 98.0                 # two seconds apart: two challenges, left alone
        self.assertEqual(self.tags(), [])
        self.decs[-1][6] = 100.0
        self.decs[-1][7] = "stands"             # both with results on one instant: both teams challenged
        self.assertEqual(self.tags(), [])

    def test_known_cases_are_notes_and_say_when_they_are_gone(self):
        self.decs.append(["g0", "2025-01-01", "BOS", "NYK", "challenge", 2, 100.0, None])
        self.decs.append(["g1", "2025-01-01", "NYK", "BOS", "challenge", 2, 100.0, None])
        known = {("2024-25", "g0", "BOS", 2, 100.0): "B92", ("2024-25", "g1", "NYK", 2, 100.0): "B94"}
        r = self.run_check(known=known)
        self.assertEqual(r["problems"], [])
        self.assertEqual(sorted(n.split(")")[0] for n in r["notes"]), ["known (B92", "known (B94"])
        del self.decs[-2:]
        r = self.run_check(known=known)
        self.assertEqual(r["problems"], [])
        self.assertEqual(len([n for n in r["notes"] if "is gone: take it out" in n]), 2)

    def test_b25_ranked_tempo_control(self):
        self.pages["old01c"]["career"]["stats"]["tempo_ctl"]["v"] = 197.2     # Cartwright before the fix
        self.assertEqual(self.tags(), ["B25"])

    def test_b28_basketball_reference_rows(self):
        self.pages["old01c"]["records"] = []    # Season by season empty
        self.assertEqual(self.tags(), ["B28"])

    def test_the_cloud_stops_only_for_what_it_wrote(self):
        # a past season's games file (the Mac's, committed by hand) with a fault: a warning to the refresh of 2024-25,
        # which did not write it and cannot mend it; a problem without a live season (the Mac's own check)
        self.other["2023-24"] = [["RS", "Coach A", f"q{i}", "2024-01-01", "BOS", 0.40, 0.17, 0.17, 99.0] for i in range(400)]
        self.other["2023-24"][0][5] = 0
        r = self.run_check(live="2024-25")
        self.assertEqual((r["problems"], tags(r["warnings"])), ([], ["B17"]))
        self.assertEqual(self.tags(), ["B17"])
        self.pages["old01c"]["records"] = []    # the pages every refresh rewrites: always a problem
        self.assertEqual(tags(self.run_check(live="2024-25")["problems"]), ["B28"])

    def test_fewer_checked_than_the_files_held_is_a_problem(self):
        r = self.run_check(minimums={"challenges": 420, "ranked tempo control": 2})
        self.assertEqual(len(r["problems"]), 1)
        self.assertIn("checked 1 ranked tempo control, fewer than the 2", r["problems"][0])

    def test_a_renamed_column_is_a_problem_not_a_silent_pass(self):
        cols = list(GAMES)
        cols[cols.index("pace")] = "poss_pace"
        r = self.run_check(columns=cols)
        self.assertEqual(len(r["problems"]), 1)
        self.assertIn("no pace column", r["problems"][0])

    def test_the_command_the_mac_runs(self):
        # it holds the real files' minimums too, which a league this small cannot meet: those, and only those, at first
        self.run_check()
        # --out: one clean processed season, so the fives check (B145, tests_b145.EverySeason) has nothing to say
        out = os.path.join(self.pub, "_out")
        os.makedirs(os.path.join(out, "games"))
        with gzip.open(os.path.join(out, "games", "2025-26.json.gz"), "wt") as fh:
            json.dump({"games": []}, fh)
        cmd = [sys.executable, "-W", "ignore", os.path.join(HERE, "coaching", "refresh_live.py"), "--standing", "--public", self.pub,
               "--out", out]
        p = subprocess.run(cmd, capture_output=True, text=True)
        found = [line for line in p.stdout.splitlines() if line.startswith("PROBLEM:")]
        self.assertEqual((p.returncode, len(found)), (1, len(R.STANDING_MINIMUMS)))
        self.assertTrue(all("fewer than" in line for line in found))
        self.pages["old01c"]["records"] = []
        self.run_check()
        p = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(p.returncode, 1)
        self.assertIn("(B28)", p.stdout)


class Published(unittest.TestCase):
    """The files this checkout publishes hold, every season, strictly (the Mac's check; the nightly refresh makes the
    same one and stops for its own season and the pages). The counts are what the Dec 10 2026 files hold, so a renamed
    column or kind shows here instead of turning the check into a silent pass."""

    @unittest.skipUnless(os.path.isdir(os.path.join(ROOT, "public", "bcs", "data", "games")), "no published coaching files")
    def test_published_files_hold(self):
        r = R.standing_check(os.path.join(ROOT, "public"), minimums=R.STANDING_MINIMUMS)
        self.assertEqual(r["problems"], [])
        self.assertEqual(set(R.STANDING_MINIMUMS) - set(r["covered"]), set())


def challenges_of(gid):
    import gamefile as GF
    g = GF.game(json.load(gzip.open(os.path.join(HERE, "coaching", "fixtures", "espn", f"{gid}.json.gz"), "rt")))
    return sorted((c["team"], c["per"], c["clock"], c["result"]) for c in g["challenges"])


class B92(unittest.TestCase):
    """ESPN logged "Warriors Coach's Challenge" twice beside its one result (401307471, Mar 25 2021, 2:29 of the 4th)."""

    def test_one_challenge(self):
        self.assertEqual(challenges_of("401307471"), [("GSW", 4, 149.0, "overturned")])


class B94(unittest.TestCase):
    """One challenge split between the two teams: an announcement under the wrong team's name, or a result whose text
    names no team, on one instant."""

    def test_the_announcement_named_the_wrong_team(self):
        # Mar 2 2021, 0:28.2 of the 4th: "Clippers Coach's Challenge" beside "[Celtics] ... REPLAY SUPPORTS CALL".
        # The Clippers' own challenge was at 1:33 (overturned): one each, in a season that allowed one.
        self.assertEqual(challenges_of("401267697"), [("BOS", 4, 28.2, "supported"), ("LAC", 4, 93.0, "overturned")])

    def test_a_result_its_own_team_announced_stays_its_own(self):
        # the guard on the move above: had the Rockets announced at 0:53.9 too, the result is theirs, and the Lakers'
        # announcement is the stray one (round 2 of the review planted its removal: it moved 2 real challenges of 2)
        import gamefile as GF
        g = json.load(gzip.open(os.path.join(HERE, "coaching", "fixtures", "espn", "401242802.json.gz"), "rt"))
        i, lal = next((i, p) for i, p in enumerate(g["plays"]) if p["tid"] in (213, "213") and p["team"] == "LAL")
        g["plays"].insert(i, dict(lal, seq=lal["seq"] - 0.5, team="HOU", text="Rockets Coach's Challenge"))
        got = sorted((c["team"], c["per"], c["clock"], c["result"]) for c in GF.game(g)["challenges"])
        self.assertEqual(got, [("HOU", 1, 332.0, "supported"), ("HOU", 3, 53.9, "overturned")])

    def test_the_result_named_no_team(self):
        # Sep 6 2020, 0:53.9 of the 3rd: "Lakers Coach's Challenge (Blocking Foul Overturned)" beside "Russell
        # Westbrook loose ball foul", which the play's team had made Houston's (Houston's own was at 5:32 of the 1st)
        self.assertEqual(challenges_of("401242802"), [("HOU", 1, 332.0, "supported"), ("LAL", 3, 53.9, "overturned")])


if __name__ == "__main__":
    unittest.main()
