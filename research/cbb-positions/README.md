# CBB Savant positions: listed guards 6'5" or shorter

Readers said Caleb Holt (Arizona, 6'5", listed G) is not a wing. The score in `pipeline/college/positions.py` made Holt
one (-0.05; Guard is -0.40 or lower), mostly for rebounding: 13.8% of available rebounds, garbage time in, against a
median of 8.1% for listed guards of that height. This season 519 of the 1,696 qualified players ESPN lists as G were
Wings (data through December 23, 2026; listings read from ESPN on December 24).

## Test against the NBA

328 qualified college players since 2009-10 whose last college season has a G listing went on to qualify on NBA Savant.
Their label there is the one they have carried in most of their qualified NBA seasons.

| Rule for a listed guard | Same side of "Guard" as NBA Savant |
|---|---|
| The score alone | 81% |
| and 6'4" or shorter is a Guard | 83% |
| **and 6'5" or shorter is a Guard** | **86%** |
| and 6'6" or shorter is a Guard | 89% |
| Every listed guard is a Guard | 85% |

The 6'5" rule beats the score alone in both halves: 88% to 91% through 2017-18, 74% to 80% after. Of the 95 the score
called Wings, 55 are NBA Guards.

Read it with care: it tests NBA jobs, not college ones, and a player usually guards smaller men after moving up. That
is why the line is 6'5" and not 6'6". At 6'6" this season would keep 566 wings against 1,560 guards; at 6'5" it is
747 and 1,379. It was 942 and 1,184.

## What moves

`compare.py` prints it: 104 to 241 qualified players a season, every one Wing to Guard. The national All-Savant Teams
change in 13 of 16 seasons, and the 2016-17 Player of the Year goes from Frank Mason III (425.7 before, 420.8 after) to
Sindarius Thornwell (394.8 as a Wing, 426.0 as a Guard).
