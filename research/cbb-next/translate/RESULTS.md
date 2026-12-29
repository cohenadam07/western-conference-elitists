# What would his numbers be in the Big Ten? (Dec 29, 2026)

Run: `python3 make.py` (about 3 minutes). Page files: `translate.json` (13 KB, all the coefficients), `translate.mjs` (30 lines of
browser code), `portal_list_2026-27.json` (34 KB, top 100). Full tables: `out_*.json`.
Data: 13 pairs of seasons, 2009-10 to 2025-26 (2011-13 not held), plus 2026-27 to date. 5,888 men who changed schools and had 200+ minutes before (7,191 with 2026-27), 21,785
returning seasons as the control. Non-D1 games out. Levels: 1 = ACC, Big Ten, Big 12, Big East, SEC (and the Pac-12 through 2023-24);
2 to 5 = the other leagues by average team rating (cuts at +1, -4.75, -10).

## 1. The translator: SHIP
**Question:** "He scores 15 a game in the MAC. What is that in the Big Ten?" Works up, down or sideways, to any league or team.
**Method:** last season and the one before pulled to the mean by sample; then a line on that, his position, height, class, minutes share,
rating, old league and team, new league and team (ratings only as known before the season). A range from misses on seasons not fitted.
**Test:** choices made on 2021-22 to 2023-24; fit frozen at 2023-24; graded on the 2024-25 and 2025-26 transfer classes (2,100 men).

| Average miss | Same as last year | Last year pulled to the mean | Translator | Smaller miss than pulled to mean (95%) | 80% range held |
|---|---|---|---|---|---|
| Minutes a game | 7.8 | 7.0 | 5.8 | 17% (15 to 19) | 79% |
| Points a game | 4.4 | 4.1 | 3.2 | 23% (21 to 26) | 79% |
| Rebounds a game | 1.53 | 1.46 | 1.13 | 23% (20 to 25) | 81% |
| Assists a game | .75 | .74 | .61 | 18% (15 to 20) | 79% |
| Points per 70 | 3.7 | 3.3 | 2.9 | 13% (11 to 16) | 79% |
| Usage | 4.4 | 4.0 | 3.3 | 17% (14 to 20) | 79% |
| True shooting | 5.5 | 4.3 | 4.2 | 4% (2 to 5) | 80% |
| 3-point % | 6.5 | 4.4 | 4.3 | 1% (0 to 2): no real gain | 80% |
| 2-point % | 6.5 | 5.5 | 5.0 | 10% (8 to 12) | 81% |
| Turnover % | 3.7 | 3.3 | 3.1 | 5% (4 to 6) | 78% |
| Assists per 70 | .82 | .79 | .73 | 7% (5 to 9) | 80% |
| Def. rebound % | 3.3 | 3.1 | 2.6 | 15% (13 to 17) | 81% |
| Off. rebound % | 1.7 | 1.7 | 1.5 | 10% (8 to 12) | 81% |
| Steal % / Block % | .59 / .86 | .52 / .82 | .49 / .74 | 6% (4 to 8) / 10% (7 to 12) | 82% / 78% |
| Fouls per 70 | .85 | .76 | .68 | 11% (8 to 13) | 78% |
| Player rating | 1.85 | 1.75 | 1.67 | 5% (3 to 7) | 80% |

- Men who moved up a real step (805 of them): points a game miss 38% smaller than pulled to the mean, minutes 24%. Range held 80% and 77%.
- Weak spots of the range: big steps down (points 74%, blocks 72%).
- **Knowing where he is going** cuts the miss 10% on points, 9% on minutes and usage, 2% on the rating, and nothing on shooting
  (true shooting 1% worse). Same answer as the player-fit study: the new team tells you his role, not how good he is.
- 2026-27 class so far (part season): points miss 26% smaller than pulled to the mean, minutes 23%, ranges held 80% and 81%. Per-possession
  ranges hold only 68 to 79% (rating 80%) because 12 games are noisy. Do not grade those in December.
- Browser code matches Python on 150 men, every stat, to 0.001.

**Phone:** his card, a league picker, seven lines with "now", "there", and a bar for the likely range. Small print: "likely = 8 of 10".

**Round five (Dec 29): a fit for each date** (`dates.py`). The numbers above come from whole seasons, and the page was putting twelve games and December's league ratings (which run hot: top five 16 to 20, against 12 to 15 as their men add up) through them.
Now there is a fit at each of the four dates the other forecasts use, learned on box lines, ratings and team strengths as they stood that day, and weighted by the date. Points a game, eight transfer classes (2018-19 to 2025-26), each from classes over by then, both versions fed the same lines:
| As of | Men | The same as now | That, pulled to average | Whole-season fit | Fit for the date |
|---|---|---|---|---|---|
| Dec 23 | 4,680 | 4.382 | 4.046 | 3.300 | **3.278** |
| Jan 20 | 5,392 | 4.359 | 4.053 | 3.253 | **3.235** |
| Feb 20 | 5,767 | 4.369 | 4.067 | 3.203 | **3.186** |
| Season's end (unchanged) | 5,169 | 4.376 | 4.107 | 3.105 | 3.105 |
- Gain on points .023 [.007, .050], .018 [.003, .041], .017 [.007, .033]. On the player rating .031 [.024, .042], .019 [.014, .026], .008 [.003, .012]. Rebounds and assists also gain at every date. Usage and true shooting tie. Minutes (5.97 to 5.98) and threes (4.44 to 4.45) tie, and at
  Jan 20 are worse by .015 and .011. The eight lines ship together, because one man's lines share one fit.
- Ranges, on the two newest classes in December: minutes 78 to 81%, points 77 to 79%, assists 76 to 79%, rating 75 to 78% (aimed at 80%). Top tenth of raters: 72 to 80%.
- Learned from 5,368 moves in December and 5,888 at the season's end. The site's own ratings are not kept by day, so the rating is the one his line said he was on pace for, and a team is its men added up. The page feeds it the same two things.

## 2. What moving up costs, and which skills travel: SHIP (table) + ARTICLE
Change against what a returning man with the same line did, so aging and regression to the mean are out. 95% intervals.

| | Up 1 level | Up 2+ levels | Sideways | Down 2+ |
|---|---|---|---|---|
| Points a game | -2.8 (-3.1 to -2.6) | **-5.5 (-5.8 to -5.2)** | -0.6 | +2.7 (2.4 to 3.0) |
| Minutes a game | -4.5 (-4.9 to -4.0) | -7.7 (-8.1 to -7.2) | -1.1 | +3.7 |
| Usage | -2.3 (-2.6 to -2.1) | -4.6 (-4.9 to -4.4) | -0.3 | +3.1 |
| True shooting | -0.3 (-0.7 to 0.0) | -0.7 (-1.0 to -0.4) | 0.0 | +0.7 |
| 3-point % | -0.6 (-1.1 to -0.2) | -0.1 (-0.5 to 0.3) | -0.5 | +0.1 |
| Def. rebound % | -1.1 | -2.2 (-2.4 to -2.0) | -0.1 | +1.3 |
| Fouls per 70 | +0.3 | +0.4 (0.3 to 0.4) | +0.1 | -0.1 |
| Player rating | 0.0 | +0.4 (0.2 to 0.5) | 0.0 | -0.6 |

**Does it travel?** How much of a man's edge over others is still there after moving up, against staying (1 = all of it):
- Travels: offensive rebounding 1.00, free throws .99, turnovers .99, fouls .99, 2-point % .94, assists per 70 .94, threes taken .94, blocks .92.
- Mostly: rebounds per 70 .89, 3-point % .86 (wide: .64 to 1.10), player rating .85, true shooting .84, steals .83.
- Does not: defensive rebound % .76, assists a game .74, minutes .64, points per 70 .56, **usage .51, points a game .46**.
- In one line: bring me your offensive rebounder and your passer; your scorer's points stay home, because the shots do.
- 294 men scored 15+ a game below the top leagues and moved into one. **42 (14%) scored 15+ there.** They went from 17.8 to 9.9. Of 15+
  scorers who stayed, 73% did it again. Lately 36 of 209 made it: Bennett Stirtz, PJ Haggerty, Lamar Wilkerson, Terrence Brown, Keyshawn Hall.
- The rating barely moves because it already counts opponents, and because it hands men on good teams some team credit. Do not read +0.4 as better play.
  A box score line with no team in it (game score per 40) falls 2.3.
**Second calculation:** game logs only, each man against his 5 closest matches who stayed: up 2+ levels -5.7 points, -8.5 minutes, -0.8 true
shooting, -0.6 on threes; sideways -0.9 points; down 2+ +2.7. Same story.

## 3. Does it matter that only wanted men move up? Yes, and part of it cannot be removed
- Men who moved up were better: rating -0.3 against -1.6, 11.4 points against 7.4 (box score and bio tell the two groups apart with AUC .82). The model
  corrects for what the box score shows. Weighted to look like men who did not move up, the cost is smaller in points (-2.8, not -4.5), mostly
  because smaller scorers have fewer points to lose.
- The same man, same season, against opponents 10 points better: true shooting -2.4, threes -1.4, points per 40 -0.8. Moving up faces harder
  schedules, so on schedule alone shooting should fall about 3 to 4 points after a big step. It falls 0.7. The gap is better teammates, easier
  shots in a smaller role, **and** being picked for reasons no box score shows. We cannot split those three.
- 237 returning men on 60 teams that changed leagues (nobody picked them): points -0.6 per 10 points of league strength (-1.3 to 0.0), true shooting -0.4 (-1.5 to 0.5).
  Men who changed schools lose about 2.9 per 10 points of league strength, so most of the lost points looks like lost role, not better defense. True shooting there is too thin to settle it.
- Warning sign: free throws, which nobody guards, also fell 1.4 (0.8 to 1.9) for big steps up. So 1 to 1.5 points on any shooting number is within what
  selection alone can fake.
- Men who moved up and played under 200 minutes (15%, against 10% of returners) count in minutes and points, not in the per-possession rows. Men who left D1 or never played count nowhere.
- **Say on the page:** "Based on men who did move. If nobody at that level wants him, expect less."

## 4. Undervalued up-transfers, 2026-27: SHIP in the spring, as a list with ranges
Definition: outside the top five leagues, team rated below a typical top-five-league school, not a senior, 150+ minutes; ranked by translated player rating at that typical school.
**Past lists** (made after 2016-17 to 2024-25 from earlier moves only; 462 men moved up): "did well" = 20+ minutes a game and a rating at or above
the 3.4 median of men who play that much in those leagues.
- Top 50 on the list: **62% did well** (89 men; 10.8 points, 26 minutes). 51 to 150: 27%. The rest: 9%. Top 50 scorers: 38%.
- On the list's top 100 but not a top 100 scorer: 44% did well. Top 100 scorer but not on the list: 14%. Gap 30 points (17 to 43). Without any team credit (game score per 40): +1.6 (0.6 to 2.5).
- Honest part: last season's player rating alone picks nearly as well (59% for its top 50; rank correlation .54 against .55). The site's rating does
  the picking; the translator adds the line he will post. Few top-50 men moved up before 2020, so most of the proof is from 2020-21 on; the 2023-24 list was weak (32%).
- Hits few saw coming: Tari Eason (6.8 a game at Cincinnati), Danny Wolf (Yale), Quadir Copeland (McNeese), Jake LaRavia (Indiana State), Markquis Nowell (Little Rock). Misses: Achor Achor, Isiaih Mosley.
- December list: 12-game inputs miss by 3.25 points a game against 3.15 with a full season (box stats only, 2023-24 and 2024-25). The list itself was not tested in December, since old ratings by date are not kept.

**Now (through Dec 28), points now -> there (likely range):** Larry Johnson, McNeese 27.2 -> 13.6 (8 to 20). Jake Hall, New Mexico 25.6 -> 15.3 (9 to 22).
Teagan Moore, Western Kentucky 21.5 -> 13.0 (7 to 19). Zayden High, South Florida 15.5 -> 8.8 (4 to 14). Daniel Freitag, Oregon State 18.9 -> 14.5 (9 to 21).
Quiet ones (not top 300 in points): Olivier Rioux, UC Irvine 9.0; Amaël L'Etang, Dayton 10.9; Ian Platteeuw, Davidson 8.7; Emmanuel Kanga, George Mason 9.0; Jase Butler, Colorado State 11.5.

## Limits
- A forecast for a man who plays there, on average. The ranges are wide: a 13-point forecast means 7 to 19.
- 2025-26 scoring rose across D1, so shooting forecasts ran 0.7 to 0.9 low on the test classes. Refit each summer.
- The player rating's own weights were learned on seasons that include some test years. It affects the rating rows and the list slightly, not points or minutes.
- "Not a senior" is the listed class. Extra years and who will really enter the portal are not known.
- The mid-season league ratings run hotter than final ones (top leagues 18.4 now, 16.8 at the end of last season). Rebuild the list in April.
