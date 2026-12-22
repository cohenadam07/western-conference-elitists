"""B101: ESPN's regular-season list carries the NBA Cup final, which the NBA does not count, under two names."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import espn_source as S  # noqa: E402


def game(note, home='LAL', away='IND'):
    return {'home': home, 'away': away, 'note': note}


class CupFinal(unittest.TestCase):
    def test_the_2023_final_under_its_first_name_is_left_out(self):
        self.assertFalse(S.counts_in_season(game('NBA In-Season Tournament Championship')))

    def test_the_cup_final_is_left_out(self):
        self.assertFalse(S.counts_in_season(game('Emirates NBA Cup Championship', 'OKC', 'MIL')))

    def test_tournament_group_and_knockout_games_still_count(self):
        for note in ('NBA In-Season Tournament - West Group A', 'NBA In-Season Tournament - Semifinals',
                     'Emirates NBA Cup - Quarterfinals', None, ''):
            self.assertTrue(S.counts_in_season(game(note)), note)

    def test_all_star_teams_are_left_out(self):
        self.assertFalse(S.counts_in_season(game('All-Star Game', 'EAST', 'WEST')))


if __name__ == '__main__':
    unittest.main()
