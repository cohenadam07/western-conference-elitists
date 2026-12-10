"""A 2026 rookie is found by his NBA id, and valued by his draft slot only while he has no NBA season (B65).

grade.FAMILY, the names that find an NBA id, came only from nba_api's offline player list, which is as old as the
pinned release (1.11.4; newest id 1643141). None of the 60 players drafted in 2026 was in it, so every one fell to
"br:<id>", had no seasons, and was valued as an undrafted player's average (45.3 over ten seasons): in the draft
grades, the conserved draft streams and the titles split. NBA Savant's own rows name every player with a game.

    python3 tests_b65.py        (needs out/: the Mac's checkout or the cloud's state)
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import grade as GR  # noqa: E402
from ledger import drafts  # noqa: E402

D = drafts()
CLASS = max(y for y in D if y < GR.NOW_SEASON)           # the newest draft class (2026 in the 2026-27 season)


def picks():
    return [(rnd, ov, team, br, name) for rnd, ov, team, br, name in D[CLASS]['picks'] if br and ov <= 60]


class Ids(unittest.TestCase):
    def test_every_rookie_with_a_game_is_found_by_his_nba_id(self):
        rows = {}
        for r in GR.ROWS:
            if r['y'] == GR.NOW_SEASON and isinstance(r['id'], int):
                rows.setdefault(GR._base(r['name']), set()).add(r['id'])
        found = 0
        for _, ov, _, br, name in picks():
            ids = rows.get(GR._base(name))
            if not ids or len(ids) > 1:
                continue                                  # no game yet, or a name two players share this season
            got = GR.nba_id(br, name)
            self.assertEqual(got, next(iter(ids)), f'{name} (No. {ov}): {got}')
            found += 1
        if not found:            # (the first weeks after the season in progress moves on: no rookie has a game yet)
            self.skipTest(f'no {CLASS} pick has a game in the season in progress yet')

    def test_the_overlap_rule_still_decides_a_shared_name(self):
        # a name NBA Savant's rows add an id to must not take a player whose seasons are another's
        # (Ron Harper Jr. is not his father; Patrick Ewing Jr. is not Patrick Ewing)
        self.assertEqual(GR.nba_id('harpero02', 'Ron Harper Jr.'), 1631199)
        self.assertNotEqual(GR.nba_id('ewingpa02', 'Patrick Ewing Jr.'), GR.nba_id('ewingpa01', 'Patrick Ewing'))


class Slot(unittest.TestCase):
    def test_a_rookie_with_no_nba_season_is_his_slot(self):
        for _, ov, _, br, name in picks()[:5] + picks()[-5:]:
            pid = GR.nba_id(br, name)
            _, snap = GR.pv_player_seasons(pid, GR.TODAY, draft=GR.draft_of(f'player:{br}'))
            self.assertEqual(snap['basis'], f'draft slot {ov} ({CLASS})', name)

    def test_a_better_slot_is_worth_more(self):
        first, last = picks()[0], picks()[-1]
        v = lambda p: GR.career_total(GR.nba_id(p[3], p[4]), CLASS + 1, draft=GR.rookie_draft(CLASS, p[1]))
        self.assertGreater(v(first), v(last))

    def test_only_the_newest_class_takes_the_slot(self):
        self.assertEqual(GR.rookie_draft(CLASS, 12), (CLASS, 12))
        self.assertIsNone(GR.rookie_draft(CLASS - 1, 12))     # last year's class: the slot is this season's rookies' only
        self.assertIsNone(GR.rookie_draft(CLASS - 2, 45))     # a pick who never played since: the undrafted average, as before

    def test_last_years_pick_who_never_played_keeps_the_undrafted_average(self):
        """Q10: an older pick with no NBA game (Thomas Sorber, OKC No. 15 in 2025) is not valued by his slot in the
        draft grades: one more class let in moved ten published 2025 grades (review of #144)."""
        played = {r['id'] for r in GR.ROWS if isinstance(r['id'], int)}
        never = [(br, name) for _, ov, _, br, name in D[CLASS - 1]['picks'] if br and ov <= 60 and GR.nba_id(br, name) not in played]
        if not never:
            self.skipTest(f'every {CLASS - 1} pick has played')
        for br, name in never:
            self.assertIsNone(GR.draft_of(f'player:{br}'), name)
            _, snap = GR.pv_player_seasons(GR.nba_id(br, name), GR.TODAY, draft=GR.draft_of(f'player:{br}'))
            self.assertNotIn('draft slot', snap.get('basis') or '', name)

    def test_a_player_with_a_season_is_never_his_slot(self):
        # the slot is a fallback: a second-year player drafted in the class before keeps his projection
        older = next((br, name) for _, ov, _, br, name in D[CLASS - 1]['picks'] if br and ov <= 10)
        pid = GR.nba_id(*older)
        _, snap = GR.pv_player_seasons(pid, GR.TODAY, draft=(CLASS - 1, 1))
        self.assertNotIn('draft slot', snap['basis'])


if __name__ == '__main__':
    unittest.main()
