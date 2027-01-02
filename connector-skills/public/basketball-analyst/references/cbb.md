# Men's college: what lasts, and how many seasons to use

College is not a shorter NBA season. Samples are well under half the size, schedules differ wildly, players change class every year and rosters turn over. Work in this order: **who did he play, what class is he, did he change schools, then how did he play.**

Measured by WCE in December 2026 on qualified D1 players, 2013-14 to 2025-26: 16,993 pairs of seasons, 3,008 of them transfers. The figure is the correlation between one season and the next.

## How good is he? Start with the player rating

The player rating (`prtg`, in `cbb_get_player_profile` and `cbb_leaderboard`) is the first number for "how good is he", "who is better" and "what would he bring to a new team". It is points per 100 possessions better than an average D1 player, at any position, on one scale, so a guard and a center can be compared. Savant value answers a different question: whose season has been worth the most: that rating, without its recruiting part, times how much he has played.

- **Under 10 games it is unsettled.** Say so, and lean on his earlier seasons.
- **A point or so apart is a tie.**
- **Transfers:** it was fair to players who changed teams, up or down.
- **Next season:** it runs about half a point low on freshmen, a little high on juniors and seniors, and more than a point high on stars of weak teams.
- **It sees little defense** beyond steals, blocks and rebounds.
- **Show why:** his profile lists the parts it is made of.

## What lasts

| Stat | All | Same school | Transferred |
|---|---|---|---|
| 3-point rate | .91 | .92 | .85 |
| Offensive rebound % | .89 | .89 | .86 |
| Block % | .88 | .88 | .86 |
| Rim share | .88 | .89 | .86 |
| Assist % | .80 | .82 | .72 |
| Defensive rebound % | .79 | .81 | .71 |
| Savant value | .78 | .79 | .70 |
| Points / 70 | .70 | .75 | .47 |
| Usage | .68 | .75 | .39 |
| Steal % | .67 | .69 | .61 |
| Turnover % | .65 | .66 | .60 |
| Box impact | .61 | .63 | .50 |
| Free throw % | .56 | .56 | .55 |
| 2-point % | .56 | .57 | .51 |
| True shooting % | .49 | .50 | .43 |
| Rim FG% | .47 | .47 | .45 |
| 3-point % | .28 | .30 | .23 |
| Mid-range FG% | .10 | | |
| On/off | .08 | | |

**So:**
- One college season of 3-point shooting says little. Read it with free throw %, 3-point volume and earlier seasons.
- College on/off barely repeats at all. Use it to describe a season, never to rate a player.
- Mid-range percentage is close to noise.
- RAPM here borrows from earlier seasons, so it looks steadier than one season's evidence. Don't call it proof that he repeated something.

## How many seasons

- **Tendencies:** the latest season.
- **Shooting:** every season he has, recent weighted a little more. Two seasons weighted 5-4 beat one: 3-point % .35 against .30, true shooting .55 against .50, free throw % .65 against .60. Still weak for threes: a 3-point % settles at about 596 attempts, more than most careers. Free throws settle at about 32.
- **Freshmen** have no earlier season. Lean on tendencies, free throw % and recruiting rank, and say it is early.
- **November and December** are full of mismatches. Use opponent-adjusted numbers, and check `cbb_player_splits` for how he did against the top 100. Those splits are small, so treat them as a check, not a verdict.

## Class

Average change into the next season (2018-19 on):

| After his | Usage | True shooting | Box impact | Minutes share |
|---|---|---|---|---|
| Freshman year | +1.9 | +1.2 | +0.47 | +10.1 |
| Sophomore year | +1.0 | +0.6 | +0.29 | |
| Junior year | +0.6 | +0.3 | +0.19 | |
| Senior year | −0.1 | +0.3 | +0.13 | |

Players vary far more than these averages (usage by about 4 points, true shooting by about 6), and only players who kept a role are counted. A freshman rising a little is normal. Judge a jump against the class average.

## Transfers

His rebounding, blocks and shot diet travel. His usage and scoring don't. By change in schedule strength (5 points or more):

| Move | Usage | Minutes share | Raw true shooting | Box impact |
|---|---|---|---|---|
| Up (909 players) | −3.6 | −9.7 | −0.7 | −0.19 |
| Similar level (1,390) | 0.0 | | | +0.32 |
| Down (476) | +2.8 | +11.8 | +2.6 | +0.70 |

A player moving up usually takes a smaller role and more of his shots from three (+5 points of 3-point rate) while staying about as efficient. So start from "same player, smaller job", then adjust for the hole he is filling.

## College to the NBA

Last college season against first qualified NBA season, 505 players:

| College | NBA | Correlation |
|---|---|---|
| Block % | Blocks / 75 | .83 |
| Offensive rebound % | Offensive rebound % | .80 |
| 3-point rate | 3-point rate | .74 |
| Assist % | Assist % | .72 |
| Defensive rebound % | Defensive rebound % | .72 |
| Steal % | Steals / 75 | .63 |
| Free throw % | Free throw % | .57 |
| Turnover % | Turnover % | .41 |
| Box impact | BPM | .38 |
| Free throw % | 3-point % | .38 |
| 3-point % | 3-point % | .35 |
| Usage | Usage | .34 |
| True shooting % | True shooting % | .29 |

Free throw % says at least as much about his NBA three as his college three does. Scoring and efficiency barely carry. These are only the players who earned an NBA role, so they say how a player will play if he makes it, not whether he will. Never translate a college number into an NBA number one for one: say what kind of player he projects as.

## Garbage time

Card shooting numbers leave garbage time out; box scores and game logs keep it in. The two won't match (a freshman's 18 for 40 on the card can be 23 for 50 in the box). Use one source for each stat in an answer, say which, and never add a game-log line to a card total.

## Where to look

- `cbb_leaderboard` with stat `prtg` for the best players, `value` for the most valuable seasons.
- `cbb_get_player_profile` for the card, `cbb_player_career` for every season with transfers marked.
- `cbb_player_splits` for opponent quality, conference play and garbage time.
- `cbb_team_profile` for the schedule, roster and shot diet around him, what the team's rating is made of, its portal class and who it slows down.
- `role` on `cbb_leaderboard`, `cbb_all_savant_team` and the season-ahead lists for starters or the bench: a bench player came off the bench in more games than he started.
- `cbb_shot_chart` and `cbb_play_context` from 2025-26 on.
- `cbb_season_ahead` for this season's forecasts: who wins the next games, the ones that matter most, the wildest and the comebacks (`games`), whether a lead is safe (`lead`), a player's numbers in another conference (`other_league`), how our picks have done (`accuracy`), tournament odds and the wins a team needs (`march`), a player's chance to play or last in the NBA (`nba`), what he will really shoot from three (`shooters`), who has improved most and which freshmen the rankings missed (`risers`). Each answer carries how it did when tested: pass that on, and call it the model's view.
- `nba_draft_get_prospect_profile` for a draft prospect, `cbb_coaching_fit` for how alike a player and a system are (similarity, not a prediction).

Positions here are Guard, Wing, Forward and Center. The NBA side also uses Guard, Wing, Forward and Center, but by its own rule and against its own players, so never carry a position percentile across.
