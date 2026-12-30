"""B531 (Dec 27 2026): a two with no location and no rim play type is in no zone. It is still a shot, so every shot-diet share is
of ALL shots. Where more than UNPLACED_MAX of the twos are unplaced (mostly 2022-23 and 2023-24) nobody knows where the twos came
from: the rim and mid-range shares are blank. Hartford's 2022-23 read 59.4% threes and no mid-range; its box says 40.7% threes.
One rule for players (aggregate.py), teams (build.py) and coaches (coaching/cts.py)."""
import numpy as np

UNPLACED_MAX = 0.10


def placed(in_a_zone, twos):
    """Are enough of the twos in a zone? Numbers or arrays."""
    a, b = np.asarray(in_a_zone, float), np.asarray(twos, float)
    return b - a <= UNPLACED_MAX * b + 1e-9
