"""Which games Pro Football Reference has charted for the defenders, decided once for everything that reads its weekly file.

The file lists a game before anybody has charted it: the sacks and tackles are there, and not one man has a target, a
hurry or a hit. Read plainly, that says nobody was thrown at all day. It is not only a wait: the 2023, 2024 and 2025
files never gained 16 of their regular-season games, most of them on Thanksgiving weekend, and five of 2026's were the
same at week 15 (B534).

So a game in which no defender has a target, a hurry or a hit is not charted, and is left out of the counts and of the
games and snaps they are divided by. The quietest charted game of 2018 to 2026 has 32 of the three, so nothing but a game
nobody charted can be left out.
"""
import os

import pandas as pd

SEEN = ['def_targets', 'def_times_hurried', 'def_times_hitqb']


def uncharted_games(d):
    """The game ids in PFR's weekly file for defenders with nothing charted, sorted."""
    n = d[SEEN].apply(pd.to_numeric, errors='coerce').fillna(0).sum(axis=1)
    by_game = n.groupby(d.game_id).sum()
    return sorted(by_game.index[by_game == 0])


def charted_only(d, label):
    """The file without its uncharted games, naming them in the log."""
    out = uncharted_games(d)
    if not out:
        return d
    print('%s%s: %d game%s in the PFR file but not charted, left out (not zero): %s'
          % ('::warning title=PFR charting::' if os.environ.get('GITHUB_ACTIONS') else 'NOTE ',
             label, len(out), '' if len(out) == 1 else 's', ', '.join(out)), flush=True)
    return d[~d.game_id.isin(out)]
