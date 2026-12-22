# NBA: what lasts, and how many seasons to use

Measured by WCE in December 2026 on qualified players, 2010-11 to 2025-26. The figure is the correlation between one season and the next: 1.00 repeats perfectly, 0 tells you nothing.

## What lasts

| Stat | Next season, all | Same team | New team |
|---|---|---|---|
| 3-point attempt rate | .94 | .94 | .92 |
| Offensive rebound % | .94 | | |
| Defensive rebound % | .93 | .93 | .90 |
| Assists / 75 | .91 | .93 | .87 |
| Shot quality (expected eFG%) | | .89 | .81 |
| Blocks / 75 | .90 | | |
| Usage | .88 | .90 | .78 |
| Turnovers / 75 | .84 | | |
| Stocks / 75 | .83 | .84 | .81 |
| BPM | .78 | .80 | .62 |
| Free throw % | .75 | | |
| True shooting % | .64 | .68 | .55 |
| Shot-making over expected | | .60 | .48 |
| Rim FG% | .60 | .62 | .47 |
| 3-point % | .52 | .54 | .38 |
| Defended FG% vs expected | .43 | | |
| On/off net | .34 | .39 | .16 |
| Mid-range FG% | .23 | | |

Blank means not measured that way. The first column covers players with four straight qualified seasons, so it is a little kinder than the full league.

**So:** where he shoots from, how much he creates and how he rebounds are who he is. How the shots fell this year is only half who he is. On/off is mostly who he played with, above all after a trade.

## How many seasons

Last season alone against three seasons weighted 5-4-3:

- **One season is enough** for shot diet, usage, assists, rebounding, blocks and BPM. Older seasons add about .01 and can hide a role change.
- **Use three** for shooting. 3-point % goes from .52 to .62, free throw % .75 to .79, true shooting .64 to .68, rim FG% .60 to .65, defended FG% .43 to .49, on/off .34 to .40. Mid-range goes from .23 to .34, which is still weak.
- **Restart the clock** after a major injury, a new role or a new team: weight the seasons since.
- **Season in progress:** blend with last season by sample, using the settle points below.

## Settle points

Attempts or possessions at which his own number counts for half. First figure pulls toward the position average (no last season); second pulls toward his last season.

| Stat | No last season | With last season | Counted in |
|---|---|---|---|
| 3-point % | 94 | 133 | 3-point attempts |
| Free throw % | 38 | 67 | free throw attempts |
| True shooting % | 282 | 422 | shooting attempts |
| 2-point % | 150 | 237 | 2-point attempts |
| Usage | 112 | 422 | possessions |
| Points / 75 | 188 | 631 | possessions |
| Assists / 75 | 188 | 596 | possessions |
| Turnovers / 75 | 398 | 1,000 | possessions |
| Defensive rebound % | 316 | 841 | possessions |
| Offensive rebound % | 266 | 708 | possessions |
| Steals / 75 | 750 | 1,496 | possessions |
| Blocks / 75 | 335 | 841 | possessions |

Example: he shot 36.0% from three last year and is at 44.0% on 100 attempts now. (100 × 44.0 + 133 × 36.0) / 233 = 39.4%. Better, not a 44% shooter.

## Age

Average change into the next season, players qualified in both:

| Age | BPM | Usage | True shooting |
|---|---|---|---|
| Under 23 | +0.95 | +1.1 | +.013 |
| 23 to 26 | +0.14 | +0.3 | +.001 |
| 27 to 30 | −0.17 | −0.4 | .000 |
| 31 to 33 | −0.48 | −0.6 | −.004 |
| 34 and up | −0.60 | −1.1 | −.005 |

Players who fell out of the league are missing, so real decline is steeper than this. Improvement under 23 is expected: say whether he beat the average for his age, not only that he rose. For a young player, ask for the `same_age_position` pool.

## Usage and efficiency

Across 3,725 year-to-year pairs, players whose usage rose by 4 or more points gained .002 in true shooting on average, about the same as everyone else. Don't dock a player's efficiency by rule because his role grew. This is what happened to players teams chose to give more to, so it is not proof that anyone could take more.

## Where to look

- `nba_get_player_profile` for the card, `nba_player_career` with up to six stats for the arc.
- `nba_player_splits` for `months`, `play_types`, `shot_splits`, `with_without`, `clutch`.
- `nba_team_profile` and `nba_team_rankings` for the team around him.
- `nba_injury_report` before explaining a dip or a missing player.

Play types and player tracking don't reach every season. Not tracked is not zero.
