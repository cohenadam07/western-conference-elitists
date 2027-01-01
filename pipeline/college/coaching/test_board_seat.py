"""The college board's "does it follow the coach" pairs: a season two ranked coaches shared is neither man's "stayed"."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import board as B  # noqa: E402


def page(i, *seasons):
    return dict(id=i, seasons=[dict(season=s, team=t, ranked=r, pct=p) for s, t, r, p in seasons])


class Seat(unittest.TestCase):
    # Western Kentucky (98), 2011-12: McDonald 16 games, then Harper 19, who kept the job
    HARPER = page("harper", ("2011-12", "98", True, {"dev": 60}), ("2012-13", "98", True, {"dev": 57}))

    def stay(self, *pages):
        return B.NB.pairs(B.ranked_rows(pages, "2026-27"), "dev")[0]

    def test_a_shared_bench_is_not_a_stay(self):
        self.assertEqual(self.stay(page("mcdonald", ("2011-12", "98", True, {})), self.HARPER), [])
        self.assertEqual(self.stay(page("mcdonald", ("2011-12", "98", True, None)), self.HARPER), [])

    def test_an_unranked_short_spell_leaves_the_bench_his(self):
        self.assertEqual(self.stay(page("mcdonald", ("2011-12", "98", False, {})), self.HARPER), [(60, 57)])

    def test_the_season_in_progress_stays_out(self):
        self.assertEqual(self.stay(page("harper", ("2025-26", "55", True, {"dev": 4}), ("2026-27", "55", True, {"dev": 9}))), [])


if __name__ == "__main__":
    unittest.main()
