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
