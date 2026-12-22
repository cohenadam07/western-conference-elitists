"""Which games in an FTN file have been charted, decided once for everything that reads it.

FTN posts a game's play list before anybody has charted it. Until the charting lands, every
row of that game is there with an empty alignment, an empty read, zero men in the box and
FALSE in every flag, and read plainly that says nothing was catchable, nobody went in motion
and no play was a play-action. In December 2026 two Week 15 games (CHI at BUF, SEA at PHI)
sat like that for days and pulled Caleb Williams' catchable rate from 71.7% to 64.4% (B324).

FTN charts a play in two passes: the look before the snap, then the throw. BAL at TB in Week 7
of 2024 got a look on 37 of its 181 plays and no throw at all, 69 attempts read as 69 uncatchable
balls, and took Baker Mayfield's season from 78.4% catchable to 72.2% (B349).

So a game without a single charted throw is not charted: its rows are left out, and it reads like
a game the file does not have. One charted throw keeps the whole game. Every other game of 2022
to 2026 has at least 30, so nothing but a game nobody finished can be left out.
"""
import os

import pandas as pd

# The second pass: what a charter fills in about a throw.
THROW = ['read_thrown', 'is_catchable_ball', 'is_contested_ball', 'is_created_reception', 'is_drop',
         'is_interception_worthy', 'is_throw_away']


def uncharted_games(ftn, game='nflverse_game_id'):
    """The game ids with no throw charted, sorted."""
    seen = pd.Series(False, index=ftn.index)
    for c in THROW:
        if c in ftn.columns:
            # blank, 0 and FALSE are what an uncharted cell holds, in any of the file's spellings
            s = ftn[c].astype(object).where(ftn[c].notna(), '').astype(str).str.strip().str.upper()
            seen |= ~s.isin(['', '0', '0.0', 'FALSE', 'NAN', 'NONE', 'NA'])
    by_game = seen.groupby(ftn[game]).any()
    return sorted(by_game.index[~by_game])


def charted_only(ftn, label, game='nflverse_game_id'):
    """The file without its uncharted games, naming them in the log so nobody has to guess
    why a game has no charting. Under GitHub Actions the line is a warning on the run."""
    waiting = uncharted_games(ftn, game)
    if not waiting:
        return ftn
    print('%s%s: %d game%s in the FTN file but not charted yet, left out (not zero): %s'
          % ('::warning title=FTN charting::' if os.environ.get('GITHUB_ACTIONS') else 'NOTE ',
             label, len(waiting), '' if len(waiting) == 1 else 's', ', '.join(waiting)), flush=True)
    return ftn[~ftn[game].isin(waiting)]
