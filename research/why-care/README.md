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

`node tools/why/coach_repeat.mjs`, Dec 28, 2026, seasons through 2025-26, each number taken against that season's average. Same
team, then his next season with a new team.

| | Same team | New team |
|---|---|---|
| NBA wins above talent | .04 (590 pairs) | .03 (127) |
| NBA wins above the market | -.02 | -.03 |
| NBA win % | .63 | .11 |
| NBA stint length, a habit | .82 | .56 |
| CBB wins above the roster | -.04 (3,167) | .09 (239) |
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

## GM Savant (`gm-savant.json`)

`python3 tools/why/gm_savant.py` copies these out of a finished build (Dec 27, 2026, version 2.0.1).

| | |
|---|---|
| Title chances, on seasons not seen (Brier score, lower is better) | .024, against .034 for every team alike and .040 for the best record |
| Seasons the favorite won | 22 of 43 |
| Teams given a 15 to 30% chance | 62, with 13.1 titles expected and 9 won |
| Drafting on the day, a GM's first half against his second | .33 (.07 to .55, 56 GMs) |
| Drafting as it turned out | -.03 (-.21 to .16, 116 GMs) |
| Trades as they turned out | -.08 (-.24 to .09, 143 GMs) |

GMs whose picks or trades turned out well in one half did no better in the other.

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
