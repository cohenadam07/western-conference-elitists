# Flow of the game: results (Dec 29, 2026)
Data: 5,678 D1 games of 2025-26 and 2,180 of 2026-27 (to Dec 23) possession by possession; about 11,100 games of 2023-25 by lineup stint.
Points added up from possessions match the final margin in 99.7% of 2025-26 games and 99.3% of 2026-27; the 32 that do not are left out.
Pregame strength = closing spread, or our own walk-forward prediction where there is no line (most of November 2025).

## 1. Win chance for every game: SHIP (best idea here)
**Question:** "What were the odds right then, and is my lead safe?"
**Definition:** chance = Normal((margin + .47 x ball + 1.44 x pregame edge x T^.87) / sqrt(1.20^2 + 15.65^2 x T)), T = seconds left / 2400
(overtime uses seconds left in that overtime; ball = +1 / -1). One line of code; the page can draw it from the possession files already on the site.
**Test:** fit on 2025-26, tested on 2,180 games of 2026-27. Error is log loss, lower is better:
| | all | last 5 min | last min |
|---|---|---|---|
| ours | **.3215** | .1773 | .1080 |
| textbook random walk with the pregame edge | .3303 | | |
| score and clock only | .4101 | .1847 | .1150 |
| pregame edge only | .4412 | .4564 | .4596 |
| boosted trees, same inputs | .3270 | .2035 | .1515 |
Gain over the textbook .0047 to .0123 (95%, games resampled); over score and clock .078 to .100.
**Second calculation:** same formula fit on another table and other seasons (2023-25 stints) gives nearly the same numbers. On all of
2025-26 it scores .3858 v textbook .3985 (gain .0097 to .0163), mean calibration miss 0.3 points. On 2026-27 the miss is 1.3 points.
**Honest at the edges:** teams that fell under 5% won 4.0% (223 of 5,522) in 2025-26 and 2.9% in 2026-27; under 1%: 0.8% and 0.5%.
**Limits:** 2026-27 so far is mostly mismatches; teams shown at 60-80% won about 3 to 5 points less often than shown. Timeouts,
fouls and who is hurt are not in it. Possession adds little (.0004). "Pregame edge" should be called that, not a betting line.

### 1z. What the page uses: our own prediction only (`ours.py`, `pipeline/college/next_wild.py`)
Same formula with our own walk-forward prediction for every game, so no betting line is used anywhere: s0 1.198, s1 15.6302, a .4627, b 1.4447, c .8579.
| | all | last 5 min | last min |
|---|---|---|---|
| ours, tested on 2,180 games of 2026-27 | .3248 | .1778 | .1081 |
| with the betting line where there is one | .3215 | .1773 | .1080 |
| textbook random walk, same prediction | .3326 | .1884 | .1239 |
Gain over the textbook .0038 to .0115, over score and clock .074 to .098. The betting line is a little better (.0002 to .0062); we chose ours, so the line starts where the Predictions tab says.
Said and happened, 2026-27, by tens: 3 and 3, 15 and 16, 25 and 27, 35 and 36, 45 and 44, 55 and 53, 65 and 61, 75 and 69, 85 and 83, 98 and 98. All 5,678 of 2025-26 (the season it was fitted on): within 1 point in every ten.
Fell under 5% and won: 227 of 5,583 (4.1%) in 2025-26, 70 of 2,149 (3.3%) in 2026-27.
A comeback on the page: the winner was behind, at a point where even an equal team would be under 10%. A long shot that falls behind early is an upset.
**Leads** (the study's first count), every leader by 1 to 25 at 13 times on the clock in both seasons, said and won: 55.5 and 57.2, 65.4 and 64.7, 75.2 and 74.5, 85.2 and 84.1, 92.6 and 92.2, 97.3 and 97.3, 99.9 and 99.9.
Round six: a possession that begins at 0:00 and scores nothing is no longer a move (it made a few swings too big). 2025-26's wildest game is now 401820641; a normal game is still 3.2 and 2.5. The page calls a lead safe when the number it shows is 95%, so between even teams it says 18 at the half, 13 with 10:00 left, 10 with 5:00, 6 with 2:00 and 5 with 1:00 (the table below asks for 95.0% exactly).

### 1y. The end of a game, played out (`ends.py`, `pipeline/college/next_lead.py`; Dec 29, after "seems pretty lazy math")
The formula treats scoring as smooth, and the last seconds aren't. So the last two minutes are solved back from the horn from 153,299 real possessions of the last five minutes and overtime: how long
each took and what it brought, at that second and that score, tilted by who is better. Blended in from 2:00 to 0:30. Learned on one season, scored on the other, both ways:
| 64 spots: clock, lead of 1 to 8, who has the ball | said (formula alone) | said (now) | won | games |
|---|---|---|---|---|
| up 1, last 10 seconds, with the ball | 85.4 | 92.5 | 92.1 | 367 |
| up 3, last 10 seconds, other side has it | 96.4 | 94.7 | 93.9 | 443 |
| up 5, last 30 seconds, other side has it | 99.5 | 98.9 | 98.3 | 1,012 |
| all 64, squared miss against luck alone (1.00) | 2.23 | 1.19 | | |
**Average error does not move:** .3248 before and after on 2026-27; the last 30 seconds gain .00066 (-.0003 to .0017) and .00016 (-.0018 to .0024). It fixes the spots, not the average.
Played out for the whole game instead of the end it ties the formula on 2026-27 (.3249) and is worse on 2025-26 (.3910 against .3854), so the formula keeps the first 38 minutes.
**A second method that agrees:** a model built another way from the same four inputs makes the same average error on 2,180 unseen games (.3249 against .3248).
**Leads**, 121,484 at 16 times on the clock, said and held: 55.5 and 56.8, 65.4 and 66.0, 75.2 and 74.1, 85.3 and 84.6, 92.7 and 92.9, 99.4 and 99.4.
**Tried, no help** (`ends.py factors`; gain x1000 on 2026-27): the two teams' pace -.15 (-.36 to .06), this game's pace .08 (.00 to .15), points from threes so far .05 (-.10 to .19), the last four minutes -.05 (-.11 to .01),
home floor beyond the prediction .23 (-.11 to .58).
**Not on file:** team fouls, the bonus, timeouts left, who has fouled out, who is hurt.

### 1a. Is my lead safe? (`safe-leads.json`)
Chance to win between even teams, and what really happened in both seasons to every leader (all matchups):
| lead | half time | 10 left | 5 left | 2 left | 1 left |
|---|---|---|---|---|---|
| 3 | 61% (355 of 554) | 65% (307 of 454) | 70% (306 of 439) | 79% (310 of 411) | 86% (368 of 428) |
| 5 | 67% (353 of 505) | 74% (315 of 408) | 81% (345 of 439) | 91% (347 of 386) | 97% (396 of 411) |
| 10 | 82% (305 of 349) | 90% (305 of 335) | **96% (316 of 326)** | 99.7% (300 of 303) | 99.9%+ (264 of 265) |
| 15 | 91% (197 of 204) | 97% (210 of 214) | 99.6% (228 of 229) | | |
A 95% lead between even teams: 19 at the half, 13 with 10 left, 10 with 5 left, 7 with 2 left, 5 with 1 left. The file also has favored by 5 and underdog by 5.

### 1b. Wildest games, comebacks (`game-drama-<season>.json`)
Drama = how far the win chance traveled in total (1.00 = from 0 to 100%). A normal game is 3.2 (2025-26) or 2.5 (2026-27 so far).
Comeback = the lowest win chance the winner ever had, with the hole and the clock. Fields: gid, exc, low, low_down, low_left, low_ot, big_down, lc (lead changes), swing.
2026-27 wildest: Arkansas State 118, Rice 115 (3 OT, 11.9); LSU 94, Arizona State 92 (2 OT, 9.8); Arkansas 83, North Carolina 82 (22 lead changes, no overtime, 7.5).
2026-27 comebacks: Eastern Kentucky over Lipscomb Dec 13 (down 12 with 1:27 left in overtime, under 0.1%; read back row by row and against the
stint table); Valparaiso at Purdue (0.3%); Kentucky at Virginia Dec 2 (down 15, 1.0%); NC State at Tennessee (down 13 with 6:14 left, 1.3%); LSU v Gonzaga (down 13 with 8:11 left, 2.2%).
2025-26: New Hampshire over Boston University, down 19 with 4:44 left, won in overtime (0.01%). Duquesne came back from 30 down to beat Richmond.
Say "under 0.1%" for anything smaller: there are too few cases to check it finer.
**Phone:** the win chance line at the top of each game page; under it the low point ("down 13 with 6:14 left: 1 in 80"). One page with
three tabs: Wildest, Comebacks, Is my lead safe (two sliders: lead and time, plus favorite or underdog).

## 2. Who swings games: MYTH (the list of stretches: fun extra)
Win chance added per 70 possessions on the floor, odd games v even games: r = .03 (3,268 players, 2025-26) and -.04 (3,073, 2026-27); season to season .02.
Plain points margin on the floor, same split: .59 and .60. What is left after that margin: .10 (.07 to .14) and .03 (-.01 to .06). Do not rank players on it.
Top of the 2025-26 total is role players on lucky close-game teams. For fun only, `swing-stretches-<season>.json` (top 40 a season, player ids):
Holy Cross v Fordham (one five turned a lost game in the last 4:30, +13 points); NC State at Tennessee (one five, +11 points over the last 4:43, 3% to a win).

## 3. "Who controls games?": MYTH
Average lead and share of time led, against the final margin, as a rating of a team for its later games. Weekly walk-forward, opponent and site
adjusted, scaled on 2023-25, tested on 5,339 later games of 2025-26 and 2026-27. Typical miss in points (rmse):
final margin **11.67**; average lead 11.91 (worse by .17 to .31); share of time led 12.66; margin without garbage time 11.81 (worse).
Adding average lead to final margin gains .007 points (.001 to .014): nothing. Same answer with the preseason roster view included.
Average lead was computed from two tables (r = .999). The story: how you led does not matter, how much you won by does, garbage time included.

## 4. 10-0 runs: MYTH, a good ARTICLE
**Definition:** 10 or more unanswered points by one team, from possessions, across half time. Each unbroken run counts once.
Teams make .47 a game (2025-26); 38% of team-games have one. Teams with a run and none against won 81%, because 10 points is most of a normal margin.
- Season run gap v average margin: r = .90 and .91. It is the margin again.
- After margin, odd v even games: -.04 (-.13 to .06) and .00 (-.10 to .10). Runs made alone .00 and .06; allowed alone -.01 and .07. Nothing repeats.
- Season to season after margin .16 (364 teams), the one hint, and it does not help below.
- Predicting later games: adding runs to margin makes it slightly worse both ways (2026-27: 12.44 v 12.40; 2025-26: 11.61 v 11.60).
- **Best fact:** shuffle each team's own possessions inside each half and you still get 89% of the 10-0 runs (4,738 v 5,346) in 2025-26 and 92% in 2026-27. Real basketball is
  only a bit streakier than luck, and more so for longer runs (15-0: 586 real, 481 shuffled).
Most run gap 2026-27: Illinois (1.75 made, .08 allowed), Texas A&M, Oklahoma State, Vanderbilt, Nebraska. 2025-26: Florida, Michigan, Arizona, Saint Louis, Houston.
Counted twice with different code: 5,346 v 5,333 (2025-26), 2,242 v 2,241 (2026-27).

## 5. Tired legs: ARTICLE
**Question:** "He has been out there forever, should he sit?"
Compared each man with himself, holding the other nine, score, clock, site and how the possession began. 1.0 million possessions.
- **The trap:** raw scoring rises the longer a man stays on (106 per 100 in his first 2 minutes, 112 past 15). Good players stay on longer. That is not freshness.
- **Length of the stretch: no clear cost.** Against his own first two minutes, team offense is +0.6 (.4 to .8) at 2-4 minutes, -0.1 at 8-10, -0.5 (-1.3 to .3) past 15; defense shows no pattern. Men start cold: the first two minutes are his worst scoring stretch until about minute 8.
- **Total minutes today: a real, small cost.** The same man at the same point of the game, on days he has played 10 minutes more than usual by then: his team is **1.3 per 100 worse (0.9 to 1.7)**.
  Same sign in all four seasons, two different tables: -1.4, -0.9, -1.3, -2.4.
- **So what:** the top five are about 2 per 100 better than the next three men on a typical team (2.3 in 2025-26, 2.0 now). A starter would need about 15 extra minutes on his legs before the
  sub is as good. Resting a star for his legs in a close game is usually a losing trade. 1.3 per 100 over 10 minutes is about a quarter of a point.
- **Second night of a back to back:** own offense -0.4 (-2.1 to 1.3), opponent's offense +1.0 (-.7 to 2.7): too small to see here, and long minutes do not hurt more that night.
**Limits:** a simpler version said 1.5, but more than half of its offense part also showed up with shuffled minutes, so it was thrown out. Media timeouts count as playing on.
The clean same-man test was settled on after two rougher ones. Foul trouble and off days are only partly held fixed. No player list: one man's number would be noise.

## 6. End of halves: DROP by team, small ARTICLE on two for ones
- Last minute of the first half, after how the team did the rest of the game: odd v even .01 and -.01, season to season -.03. Nothing.
- First 4 minutes of the second half ("great halftime adjustments"), same test: -.03 and .06, season to season .02 (364 teams, +-.10). **MYTH**, worth one line in an article.
- Two for ones: ball with 38 to 55 seconds left in the half (8,618 cases). Done with 32 or more left: +.69 points to the horn; held longer: +.34. Most of that gap is that quick shots are good shots
  (1.18 v .97 points). The extra possession itself is worth **.13 points (.07 to .20)**. Teams went early 46% of the time; the habit barely repeats (.17, 251 teams).

## Bug to pass on (not part of the ideas)
The `margin` column has the wrong sign for nearly all of two games: McNeese v UAB Nov 2, 2026 (401919014) and South Dakota State v Northern Colorado Nov 14, 2026 (401925889), both neutral site.
19 more games are off by more than 3 on some rows. Anything split by score (clutch, garbage) is wrong there. `base.py` uses the added-up margin instead.

## Files
`make.py` runs all. `wp.py` model and test, `wp_out.py` products, `control.py` 3, `runs.py` 4, `tired2.py` and `tired5.py` 5 (the others are checks), `halves.py` 6, `swing.py` 2. `wp-fit.json` holds the full-precision numbers.
