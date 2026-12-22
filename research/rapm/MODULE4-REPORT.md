# RAPM, Module 4 report

*Nov 30, 2026. Branch `rapm`, local only, nothing merged or deployed. Reproduce with `python3 research/rapm/module4.py predict|halves`, then `python3 research/rapm/report.py`.*

> **Dec 21, 2026.** The numbers below were made before two changes, so none of them matches the page to the decimal. (1) Zero
> is now the league's average *possession*, where it was the average *player*: regulars are better than the end of the bench,
> so every total drops by one constant (0.37 in 2025-26 season RAPM, 0.57 in 3-year). Ranks, gaps between players,
> percentiles and ranges are the same. (2) The settings Adam approved: one pair of penalties for every season, 1,500
> possessions on offense and 3,000 on defense, and season weights of 1, 1/2 and 1/4. The keys on the site are `rapm3` and `rapm1`.

**Verdict: ship it, with three changes.** Make 3-year RAPM the headline number, use the start seasons already decided (2003-04 and 2005-06, which Module 5's text predates), and decide how to label the 90% ranges (they're on the wide side). The details follow.

## 1. Stability

**Season RAPM, year to year.** Players with 1,000+ possessions in both seasons, 2003-04 to 2025-26.

| Group | n | Season RAPM | Luck-adj on/off | Savant value rate |
|---|---|---|---|---|
| All | 6,061 | 0.43 | 0.41 (n 5,042) | 0.70 |
| Same team | 3,983 | 0.46 | 0.46 | 0.74 |
| Changed team | 2,078 | 0.27 | 0.24 | 0.56 |

By era, season RAPM's year-to-year r was 0.41 for 2003-10, 0.43 for 2010-16 and 0.45 for 2017-25.

**3-year RAPM, non-overlapping windows.** Each window is compared with the window ending three seasons later, so no seasons are shared. Players have 2,000+ possessions in each window.

| Group | n | 3-year RAPM | Season RAPM, same seasons |
|---|---|---|---|
| All | 5,023 | 0.51 | 0.33 |
| Same team | 1,369 | 0.54 | 0.36 |
| Changed team | 3,654 | 0.45 | 0.27 |

**Settle point: about 2,450 possessions.** This is roughly 1,200 minutes, or about 35 games of starter minutes.
- Two random halves of a season agree at r = 0.43 at 1,882 possessions per half (n = 5,393).
- The settle point is k = n(1 − r)/r, the same formula as the other settle points.
- Below about 2,450 possessions, a season RAPM is more noise than signal. That is the low-sample line.

**In plain words:** RAPM is noisier than Savant value from year to year. That's expected: it uses only the scoreboard, and the box score is steadier. 3-year RAPM fixes most of the noise.

## 2. Does it predict lineups it hasn't seen?

**Setup.**
- Each season is split at its median date. Every predictor gets only first-half or earlier information.
- Each second-half stint is predicted from the home five's sum minus the away five's sum.
- Score: possession-weighted correlation with the stint's margin, after taking out home court.
- Correlation is the fair score here. The predictors sit on different scales, so raw error would favour whichever happens to be scaled right.
- Sample: 21 seasons (2005-06 to 2025-26), 320,362 second-half stints, 1,182,198 possessions.

| Predictor | Mean r | Median r | Beats season RAPM | Players rated |
|---|---|---|---|---|
| **3-year RAPM** (two prior seasons + 1st half) | **0.096** | **0.096** | **21 of 21** | 99% |
| Season RAPM (1st half) | 0.082 | 0.079 | — | 98% |
| Savant value rate (last season) | 0.082 | 0.082 | 11 of 21 | 88% |
| BPM (last season) | 0.081 | 0.083 | 10 of 21 | 88% |
| Luck-adj on/off (last season) | 0.064 | 0.066 | 0 of 21 | 75% |
| Luck-adj on/off (1st half) | 0.049 | 0.048 | 0 of 21 | 98% |
| *Savant value rate (this season, has seen the 2nd half)* | *0.116* | | | |
| *BPM (this season, has seen the 2nd half)* | *0.116* | | | |

The last two rows cheat: those numbers already include the games being predicted. They're shown only as a ceiling.

Single stints are mostly noise, so every r here is small. What matters is the order:
- 3-year RAPM is the best fair predictor, in every season.
- On/off is clearly the worst.

**Next season, players who changed teams.** 1,747 moves with 1,000+ possessions in both seasons. Correlation of this season's number with the player's number on his new team:

| This season's number | vs next season's RAPM | vs next season's on/off |
|---|---|---|
| Savant value rate | 0.34 | 0.29 |
| 3-year RAPM | 0.33 | 0.31 |
| BPM | 0.32 | 0.28 |
| Season RAPM | 0.27 | 0.24 |
| Luck-adj on/off | 0.23 | 0.24 |

**In plain words:**
- RAPM is the best way to read lineups.
- For a player moving teams, it doesn't beat Savant value. 3-year RAPM roughly ties it, and season RAPM trails it.
- That's the case for the later rebuild: box score as the starting point, RAPM to correct it. Neither is enough alone.

## 3. Are the 90% ranges honest?

**Setup.** Each season's games were split into two random halves. Both halves were fit at the season's penalty. 8,537 players had 300+ possessions in each half.

| | Total | Offense | Defense |
|---|---|---|---|
| One half inside the other half's 90% range | 98.0% | 97.4% | 99.1% |
| The gap between halves inside its own 90% band | 99.9% | 99.8% | 100.0% |

The ranges are **not too narrow**: they never claim false certainty. They're **wider than the half-to-half wobble**. The gap between halves runs at about half the spread the ranges imply, and that holds at every sample size.

That's built in, not a bug:
- The range describes where his *true* value could be. That includes how much the penalty may have pulled him toward average.
- A split-half test sees only the sampling noise.
- So this test can show the ranges aren't too narrow. It can't show they're exactly 90%.

**Your call:**
- **(a) Keep them as they are**, labelled "90% range for his true value". This is my recommendation: honest, and on the safe side.
- **(b) Narrow them** to the sampling noise and call it "how much this could move with more games".

## 4. Sanity list

Season RAPM per 100 / 3-year RAPM, and percentile among qualified players that season.

| Player | Seasons | Median | Best | Worst | Below 50th pct |
|---|---|---|---|---|---|
| Jokić | 11 | +4.9 (99th) | 24-25 +6.7 | 18-19 +1.5 | none |
| Curry | 16 | +3.6 (96th) | 14-15 +7.7 | 09-10 +0.7 | none |
| Draymond Green | 13 | +2.6 (89th) | 15-16 +8.2 | 19-20 −1.7 | 19-20 (15th), 25-26 (45th) |
| Gobert | 12 | +2.6 (91st) | 20-21 +5.1 | 22-23 −0.1 | 22-23 (45th) |
| Caruso | 9 | +2.4 (87th) | 25-26 +3.7 | 17-18 +0.3 | none |
| LeBron | 23 | +3.8 (97th) | 09-10 +8.4 | 25-26 −1.1 | 25-26 (21st) |
| Chris Paul | 20 | +3.5 (95th) | 10-11 +7.5 | 23-24 +0.4 | 05-06 (49th) |
| Duncan | 13 | +3.6 (95th) | 04-05 +6.5 | 08-09 +0.4 | 08-09 (49th) |
| Garnett | 12 | +4.2 (96th) | 10-11 +7.9 | 13-14 −1.4 | 13-14 (17th) |
| Nash | 10 | +3.6 (93rd) | 07-08 +6.7 | 12-13 +0.8 | none |
| Giannis | 13 | +3.4 (95th) | 19-20 +6.3 | 14-15 +0.1 | 14-15 (47th) |
| Wembanyama | 3 | +3.8 (96th) | 25-26 +6.9 | 23-24 +2.7 | none |

**Nobody looks wrong.** Every low season has a basketball reason:
- **LeBron 25-26:** age 41. His 3-year is still +0.4.
- **Draymond 19-20:** the 15-win Warriors with Curry out.
- **Garnett 13-14:** the Brooklyn year, age 37.
- **Gobert 22-23:** his first Minnesota year.
- **Rookie Giannis.**

The 3-year number smooths every one of these. For example, Draymond's 19-20 becomes +1.4 and Gobert's 22-23 becomes +2.3.

## 5. Against Savant value

**Correlation with Savant value's rate (qualified players).**
- Mean r: 0.69 for season RAPM, 0.71 for 3-year RAPM.
- By season it runs from 0.53 (06-07) to 0.75. 2025-26 is 0.65, with 349 players.
- So the two agree on most players, but not all.

**The 15 biggest 2025-26 disagreements.** These are ranked by the gap, in standard units, between 3-year RAPM and value rate. They are the players a later value rebuild would move most.

**RAPM higher than value:**
1. **Luke Kornet (SAS):** 3-year +3.6 vs value −1.0. Mostly his Boston years. This season alone he's +0.3 with on/off −6.4, so 2025-26 largely agrees with value.
2. **Jaren Jackson Jr. (UTA):** 3-year +2.0, almost all defense (+2.4), vs value −2.5. Earlier seasons' defense carries it; this season he's −0.1.
3. **Dillon Brooks (PHX):** +1.0 (season +0.4) vs value −3.1, BPM −2.3. The box punishes his shooting; lineups say he's about neutral, held up by defense.
4. **Rudy Gobert (MIN):** +4.4, defense +5.1, vs value +0.2. The clearest case of what the box misses: rim deterrence. On/off (+5.0) sides with RAPM.
5. **Draymond Green (GSW):** +1.0, defense +1.5, vs value −3.0. But this season is 0.0 with on/off −6.2, so he's sliding toward value's view.
6. **Derrick White (BOS):** +4.7 (season +4.1, on/off +7.1) vs value +0.6. Good at both ends without big box numbers. He stays near the top even after a 5-point deduction for strong teammates.
7. **Steven Adams (HOU):** +3.6, on/off +3.6, vs value −0.4. Screens and offensive rebounding the box under-credits. Low sample: 1,456 possessions.
8. **Jordan Clarkson (NYK):** +1.1 (season +2.0) vs value −2.8, BPM −3.3, on/off −0.8. The weakest case; I'd read it as noise (2,581 possessions).

**Value higher than RAPM:**

9. **T.J. McConnell (IND):** value +3.4, BPM +2.5, vs 3-year −0.5 (season −0.9). The box loves his assists and steals; the scoreboard with him on the floor hasn't followed.
10. **Matisse Thybulle (POR):** value +4.5, on/off +9.3, vs +0.9. Both agree on the defense (+3.0); RAPM charges him for the offense (−2.2). Only 1,022 possessions.
11. **Giannis (MIL):** value +8.9, top of the league, vs +5.5. Not a real disagreement: both call him elite, value just more so. 2,128 possessions.
12. **Olivier-Maxence Prosper (MEM):** value +1.7 vs −1.9.
13. **Kobe Brown (IND):** value −0.4 vs −4.0.
14. **Isaiah Collier (UTA):** value −0.4 vs −4.0.
15. **Justin Edwards (PHI):** value +0.6 vs −2.7.

Players 12 to 15 are young players in losing lineups. Value calls them roughly average and RAPM puts them near the bottom. On/off sides with RAPM for three of the four.

## 6. All-Savant preview (report only, nothing changed)

Picked by 3-year RAPM × this season's possessions, under the current rules.

**2025-26 (positionless)**
- 1st team now: Jokić, SGA, Kawhi, Luka, Wembanyama.
- 1st team by RAPM: SGA, Jokić, Wembanyama, **Derrick White**, **Giannis**.
- 2nd team now: Mitchell, Murray, Maxey, Giannis, Duren.
- 2nd team by RAPM: Kawhi, **Gobert**, Luka, **Scottie Barnes**, **Chet Holmgren**.

**2015-16 (G-G-F-F-C)**
- 1st team now: Curry, CP3, LeBron, Draymond, DeAndre Jordan.
- 1st team by RAPM: the same, with **Duncan** for Jordan.
- 2nd team now: Harden, Westbrook, Durant, Kawhi, Jokić.
- 2nd team by RAPM: Harden, **Lowry**, Durant, **Middleton**, **Cousins**.

RAPM alone favours defenders and two-way role players over usage-heavy scorers. That's what it should do, and also why it shouldn't pick the teams on its own.

## 7. Verdict

**Ship it, with three changes.**

1. **Make 3-year RAPM the headline**, with season RAPM next to it.
   - 3-year was the best fair predictor in all 21 seasons and is clearly steadier (0.51 vs 0.43).
   - Flag season RAPM as low sample below about 2,450 possessions.
2. **Start seasons.**
   - Season RAPM starts in 2003-04 and 3-year RAPM in 2005-06, following your Nov 22 call to drop 2002-03 (only 68% of its games passed the gate).
   - Module 5's text still says 2002-03 and 2004-05. I'll use 2003-04 and 2005-06 there.
3. **Pick a label for the ranges**: (a) or (b) in section 3. I recommend (a).

**What this tells the later value rebuild:**
- RAPM is the better lineup signal.
- The box score is the better carry-over signal when a player changes teams.
- So a box-prior blend is the right design, not RAPM alone. Gobert, White and McConnell are the players it would move most.
