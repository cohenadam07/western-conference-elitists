# The evidence behind the "why you should care" icons

`public/wce-why.js` makes claims about our own stats. Every number in it has a source in `tools/why/sources.mjs`, and most of
those sources were already in the repo. This folder holds the ones that weren't.

## Savant value, college: next season's teams

Each team's coming season guessed from what the men on its roster did the season before, with weights learned on earlier seasons
only. 3,541 teams, 2016-17 to 2025-26. Typical miss in points per 100 possessions, lower is better. Run Dec 26, 2026 on the
live CBB Savant 1.8.0 files and repeated by a separate script.

| What the guess is built on | Typical miss |
|---|---|
| Last season's team rating alone, no players | 5.67 |
| Savant value | 5.88 |
| Box impact | 6.11 |
| Points, opponent-adjusted | 6.66 |
| Points + rebounds + assists | 6.69 |
| Minutes only | 7.47 |

Savant value beat points, points + rebounds + assists, and minutes in all 10 seasons. It is a little worse than knowing how good
the team was, so the card says so.

## Savant value, NBA: next season's teams

The same test on 688 NBA teams, in points a game: BPM 2.55, Win Shares per 48 2.65, Savant value 2.77, last season's rating 2.88,
PER 2.91, points 3.26. BPM wins. The card says so.

## Savant value, NBA: when a regular sits (`nba-absences.json`)

`node tools/why/nba_absences.mjs DIR` on the Data Room's player games. 2,920 absences and 52,330 games, 1997-98 to 2025-26. A pandas
script that shares no code with it gives the same counts and the same averages. Ranges are 95%, from resampling the absences.

| Worth a game (box-score part) | Men | Team worse without him |
|---|---|---|
| 0 or less | 539 | 0.4 |
| 0 to 2 | 1,585 | 1.3 (1.2 to 1.6) |
| 2 to 4 | 601 | 2.5 (2.2 to 2.8) |
| 4 to 6 | 141 | 3.7 (2.9 to 4.3) |
| more than 6 | 54 | 6.7 (5.5 to 7.9) |

- **Correction, Dec 27, 2026.** The first version of this test (Dec 25-26) gave 4.2 and 7.0 for men worth about 5 and 7. It measured
  "replacement" on the sampled regulars only. The site measures it on every qualified man at the position, and so does this one.
  Use 3.7 and 6.7.
- Against single absences the match is loose (r .24). BPM's is .27, a little better.

## NFL: does one season match the next (`nfl-repeat.json`)

`node tools/why/nfl_repeat.mjs`, from the finished cards the site serves, 2013 to 2025. The Dec 22 notes had pass rush at .31 to
.41 by position. On today's cards it is .43, and plain pressures per pass-play snap repeat at .53 or better.

## College football, International, coaching, GM

Most of those cards cite tests already written up in `research/cfb/BACKTEST.md`, `COLLEGE-FOOTBALL-SAVANT.md`,
`INTERNATIONAL-SAVANT.md`, `pipeline/basketball/coaching/BUILD-NOTES.md` and `pipeline/basketball/gm/`. The rest is below.

The college roster model's own test, copied from the live CBB Coaching Savant 1.2.0 (`meta.fits.roster`, Dec 27, 2026). Each season
is guessed without having seen it. Typical miss on a team's net rating: 6.27 from the roster, 7.04 from last season's team,
4,588 team seasons.

## Coaches: does it show up again (`coach-repeat.json`)

`node tools/why/coach_repeat.mjs`, Dec 30, 2026 (rerun on the rebuilt college seasons), seasons through 2025-26, each number taken against that season's average. Same
team, then his next season with a new team.

| | Same team | New team |
|---|---|---|
| NBA wins above talent | .04 (590 pairs) | .03 (127) |
| NBA wins above the market | -.02 | -.03 |
| NBA win % | .63 | .11 |
| NBA stint length, a habit | .82 | .56 |
| CBB wins above the roster | -.04 (3,162) | .09 (241) |
| CBB adjusted net | .85 | .51 |
| NFL wins above expectation | -.02 (617) | -.15 (59) |
| NFL fourth-down aggression, a habit | .40 | .11 |

Winning more than the roster, the market or the spread said does not repeat from one season to the next, in any of the three
sports. How a coach plays does, and some of it goes with him. So those cards say "looks back", and none is sold as a forecast. One
season is noisy, so this doesn't rule out a small lasting difference between coaches over a whole career.

## UFC rating (`ufc-rating.json`)

`node tools/why/ufc_rating.mjs`, Dec 28, 2026. Ratings as each man walked in, fights since 2010 where both had three UFC fights.
On the 3,361 fights where the two methods could both pick, the rating was right 55.3% of the time and "whoever has won more of his
UFC fights" 57.9%. The rating's odds are well calibrated (said 57.0, won 57.3), but it loses to the plain record. Worth improving.

## Draft signals (`draft-signals.json`)

`python3 tools/why/draft_signals.py DIR`, Dec 28, 2026. First-round picks, 2010 to 2021, against VORP over the five seasons after
the draft. Rank correlation: pick .31, Box Plus/Minus .28, steals .11, blocks .09, age .07, reach .04, wingspan .01.
Age needs Box Plus/Minus beside it, because younger players put up smaller numbers. Holding one still, Box Plus/Minus is .35 and
being young is .25 (.14 to .36), on 301 college players. The card shows those two.

- The page used to say age is "the single biggest predictor" and called all six "the pre-draft stats most correlated with NBA
  success". Among first-rounders that isn't so: Box Plus/Minus comes first and length says little. The page's words were changed.
- It holds up other ways: counting seasons below replacement as they are, plain correlation, best single season, or seasons five to
  eight (age rises to .17 there, BPM is .22). BPM led the six every time.
- First-rounders only, so teams had already used most of this. It says nothing about age or length among all college players.

## The second calculation

`python3 research/why-care/second_look.py DIR` works out the coach, UFC and draft numbers again in pandas and scipy, sharing no
sums with `tools/why/`, and fails if any differ. Dec 28, 2026: all agree.

## NBA teams and lineups: the games after (`nba-teams.json`)

`node tools/why/nba_teams.mjs DIR` on the Data Room's player games and the site's lineup stints, regular season only. Dec 28, 2026.
`second_look.py` repeats it in pandas with the same answers.

**Teams**, first 20 games against the rest, 892 team seasons, 1996-97 to 2025-26:

| After 20 games | Match with the rest (r) | Average miss, points per 100 |
|---|---|---|
| Plain net rating | .738 | 3.08 |
| Luck-adjusted net | .716 | 3.07 |
| Net with 30% of the luck taken out | .739 | 3.02 |
| Opponents' shooting luck, against itself | .122 | |

- **Correction.** NBA Savant's Teams tab said luck-adjusted net was "better than raw net for predicting the rest of the season,
  especially early". It isn't, after 10, 20 or 41 games. The page now says so (B581). A separate run on NBA Coaching Savant's own game
  table (629 team seasons, 2003-04 on, a different count of possessions) says the same: .688 against .719 after 20 games.
- It fits what GM Savant found (`pipeline/basketball/gm/TITLES_FIXES3.md`): only about 30% of the adjustment is worth keeping.
- Wins over 82 games, average miss: the record so far 8.8, wins from points 8.0, expected wins (luck out) 8.0.

**Lineups**, before the season's middle date against after it, 100+ possessions each side. 793 five-man units, 2002-03 to 2025-26
without 2022-23 to 2024-25, the seasons the pull of 843 possessions was measured on. Average miss in points per 100:

| Before | r | Average miss |
|---|---|---|
| Sample-adjusted net | .373 | 7.88 |
| The team's rating alone | .360 | 8.39 |
| Luck-adjusted net | .266 | 9.88 |
| Plain net rating | .263 | 10.25 |

Most of the gain is knowing the team. The unit's own minutes add about half a point on top.

## Team luck, season to season (`team-luck.json`)

`node tools/why/team_luck.mjs`, from CBB Savant's team tables: 4,589 pairs of seasons in a row, 2009-10 to 2025-26. Luck matches
itself at .07, the adjusted rating at .83. EuroLeague teams look the same (428 pairs, .08 and .68).
