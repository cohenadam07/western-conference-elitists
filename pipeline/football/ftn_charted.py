"""Which games in an FTN file have been charted, decided once for everything that reads it.

FTN posts a game's play list before anybody has charted it. Until the charting lands, every
row of that game is there with an empty alignment, an empty read, zero men in the box and
FALSE in every flag, and read plainly that says nothing was catchable, nobody went in motion
and no play was a play-action. In December 2026 two Week 15 games (CHI at BUF, SEA at PHI)
sat like that for days and pulled Caleb Williams' catchable rate from 71.7% to 64.4% (B324).

So a game with nothing at all in any charting column is not charted yet: its rows are left
out, and it reads like a game the file does not have. One charted value anywhere keeps the
whole game, so this can never drop a game somebody has worked on.
"""
import os

import pandas as pd

# What a charter fills in. is_no_huddle is left out on purpose: it arrives with the play list
# (8 of the 170 rows of the empty CHI at BUF game had it), so it says nothing about charting.
TEXT = ['starting_hash', 'qb_location', 'read_thrown']
COUNTS = ['n_offense_backfield', 'n_defense_box', 'n_blitzers', 'n_pass_rushers']
FLAGS = ['is_motion', 'is_play_action', 'is_screen_pass', 'is_rpo', 'is_trick_play',
         'is_qb_out_of_pocket', 'is_interception_worthy', 'is_throw_away', 'is_catchable_ball',
         'is_contested_ball', 'is_created_reception', 'is_drop', 'is_qb_sneak', 'is_qb_fault_sack']


def uncharted_games(ftn, game='nflverse_game_id'):
    """The game ids with nothing in any charting column, sorted."""
    seen = pd.Series(False, index=ftn.index)
    for c in TEXT + COUNTS + FLAGS:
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
