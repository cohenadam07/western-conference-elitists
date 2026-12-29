# March: results (Dec 29, 2026)

Run everything: `python3 make.py`. Data: Data Room tables, the site's own forecast ratings (forecast.py, earlier games only), ESPN's open core feed for the remaining schedule.

| Idea | Verdict |
|---|---|
| 1. Season odds: who's in, and how far do they go | **SHIP** (field and league odds proven; title odds calibrated so far but only 8 champions to judge by) |
| 2. Wins above bubble | **SHIP** (small: one column and one card) |
| 3. What wins in March | **ARTICLE**: 18 of 19 claims show nothing we can tell from luck; one survives, and mostly because results-only ratings forget it |

## 1. Season odds (SHIP)
**Fan's question:** will my team make the tournament, win its league, reach the Final Four?

**What it does.** Plays the rest of 2026-27 20,000 times. Each run: a true strength per team (the site's forecast rating that morning plus an error), which drifts every week; all 3,237 remaining D1 games; every league tournament; a results-only rating and wins above bubble worked out inside that run; the committee's habits pick 44 at-large teams and the seeds; the 76-team bracket is played. (The field grows from 68 to 76 this season, with 12 opening games: ncaa.org, May 7, 2026.)

**Measured, not assumed** (38,841 games after Dec 29 in earlier seasons):
- A late December rating is off by about 2.4 points for the team and 1.8 shared by its whole league. Drift adds a variance of .043 a day, so the team part is about 3.1 points by mid-March. One game's own luck: 10.5 points. Home court 2.9.
- Committee: a logistic on wins above bubble and rating. Left-out seasons: 467 of 507 at-large teams right (92.1%), seeds off by .95 of a line on average.

**Backtest from Dec 29, eight seasons (2017-18 to 2025-26, no 2019-20), every setting and baseline fitted only on earlier seasons.** Plus means the baseline's Brier score is worse than ours; 95% interval by whole seasons.

| Odds | Rating rank | Rating rank + league | AP poll | AP + record + league |
|---|---|---|---|---|
| In the field | +15% [13, 17] | +7% [5, 9] | +27% [24, 31] | +22% [19, 26] |
| League tournament title | +21% [19, 23] | +3% [1, 5] | +24% [21, 27] | +19% [14, 23] |
| Sweet 16 | +2% [-2, 6] | +4% [0, 8] | +11% [4, 16] | +12% [5, 19] |
| Final Four | +6% [-1, 12] | +3% [-2, 7] | +4% [-2, 13] | +6% [-1, 15] |
| National title | +9% [-7, 23] | +11% [-12, 30] | +7% [-1, 14] | +8% [3, 14] |

- Better than all four baselines in 8 of 8 seasons for the field and for league titles. From the Sweet 16 on it is level with a good rating rank: **do not claim more than calibration there.**
- Calibration, making the field (2,869 team seasons): said 9% was 8%, said 21% was 20%, said 39% was 44%, said 59% was 65%, said 77% was 70%, said 90% was 93%, said 99% was 99%.
- Champions' odds on Dec 29: 12, 7, 20, 5, 7, 6, 3 and 22%. Five of eight were in our top four; the lowest was ninth (Florida 2025).
- Regular season wins: typical miss 2.4. By Feb 2 the field right goes from 379 to 410 of 544.

**Second calculation.** A separate simulator (plain loops, one run at a time) agrees: correlation .999 for the field, .995 for the title, gaps the size of sampling noise. Rounds reached recounted from game scores agree for 543 of 544 teams (the other had a walkover in 2021). Brier recomputed without pandas: same.

**Names (data through Dec 23):** title: Illinois 22%, Houston 10%, Duke 7%, UConn 5%, Florida 5%. On the edge: Kentucky 59% in, Arkansas 56%, Virginia Tech 48%, Ohio State 42%, Purdue 39% at 8-6. Indiana is 14-0 but only 1.6% for the title.

**Limits**
- League tournament formats are last season's where the league still fits them, otherwise the usual byes (Pac-12, Mountain West, WCC, Atlantic Sun, UAC). Replace when each league announces. Later matchups pair best with worst, not the exact bracket. Ties in the league table are broken at random.
- Regions are drawn at random inside seed lines. No injuries, no committee bracketing rules. New Haven is treated as ineligible.
- Records count D1 opponents only. The backtest used each season's schedule as it was finally played, that season's tournament formats and its known number of bids.
- No past season had 76 teams, so the last eight bids lean on habits learned at 68. "In" is therefore least sure for teams near 50%.
- Dec 24 to 28 games were not in the site's files yet and are simulated.

**To refresh:** ratings 40 seconds, 20,000 runs about 2 minutes. The schedule cost 3,400 single requests here because the scoreboard address was closed to this machine. The daily job already reads that scoreboard (predictions.py), about 75 requests for the whole season.

**On a phone:** pick your team: three big numbers (makes it, wins the league, wins it all), a bar for each round, projected record with a range, likely seed. Below: a sortable board and a "bubble" list from 25 to 75%. Say "8 seasons tested" beside the title odds. File: `season-odds.json` (33 KB).

## 2. Wins above bubble (SHIP)
**Fan's question:** whose record is worth the most?

**Definition.** Every D1 game before the draw: 1 for a win, 0 for a loss, less the chance that a bubble team (average rating of the teams ranked 40 to 50) would have won it against that opponent at that site. Added up. Rating: final margins only, capped at 30, no preseason. The NCAA itself has a stat by this name on its team sheets; ours uses our rating and will not match theirs exactly.

**14 tournaments, 507 at-large bids: how many does each list get right?**
- Raw wins 326 (64%). Our rating 431 (85%). **Wins above bubble 459 (90.5%, interval 88.7 to 92.2).** That is 2.0 more a year than the rating [1.5, 2.5] and 9.5 more than raw wins [8.3, 10.7]. No fitting is involved in any of the three.
- 2025-26 only (the one season with NET rank in our files): 35 of 37, NET 34, rating 33. One season proves nothing between them.
- Rank correlation with the seed: .94, rating .92, raw wins .57.
- Bid rate by wins above bubble (teams that did not win their league): below -1 almost never, -.5 to 0 24%, 0 to .5 38%, .5 to 1 62%, 1 to 2 86%, above 3 99%. The two biggest "snubs" (Louisville and SMU, 2016) were banned that year, which is a good sign.
- **It says who gets in, not who wins.** With both in one line, the rating carries 6.1 points per standard deviation and wins above bubble .8. Put that on the page.
- Bubble drawn at 30 to 40, 45 or 50 to 60 instead: 454, 459, 460 right. Three teams recounted by hand loop: identical.

**Names (through Dec 23):** Indiana +3.6 (14-0), Houston +3.6 (12-1), LSU +3.4 (13-0), Arizona +3.2 (11-2), USC +3.1 (13-1). Records that flatter: George Mason 11-2 is -.5, Davidson 12-2 is -.2. Record that hides one: Creighton 10-4 is +1.0.

**On a phone:** one column on the team table, one card: "+3.6: a bubble team would have about 10 wins against this schedule, Indiana has 14." File: `wab.json`.

## 3. What wins in March (ARTICLE)
**Fan's question:** which of the things people say every March are true?

**Test.** 933 NCAA tournament games, 14 tournaments (2009-10 to 2025-26; 2011-12 and 2012-13 are not in our data, 2020 was not played). Each trait worked out only from games before the tournament. Question: does the side with more of it beat what the rating gap and the seeds already say? 19 claims, so the bar is corrected for 19 tries (5,000 shuffles). Second way: wins instead of margins.

| Claim | Points a game per standard deviation [95%] | Chance of luck, one try | After 19 tries | Verdict |
|---|---|---|---|---|
| Ranked before the season | +1.0 [0.5, 1.5] | 0.002 | 0.04 | **survives** |
| The hot team wins | +0.7 [-0.0, 1.5] | 0.010 | 0.20 | no edge found |
| Tested by a tough league | +0.8 [-0.3, 1.8] | 0.117 | 0.89 | no edge found |
| Offense beats defense (minus: defense wins championships) | +0.4 [-0.1, 1.0] | 0.119 | 0.87 | no edge found |
| Fast teams | -0.4 [-0.8, 0.0] | 0.120 | 0.90 | no edge found |
| Deep benches win | -0.4 [-0.9, 0.1] | 0.139 | 0.93 | no edge found |
| Good free-throw shooters win | +0.4 [-0.3, 1.1] | 0.184 | 0.97 | no edge found |
| Living by the three | +0.4 [-0.1, 0.8] | 0.185 | 0.98 | no edge found |
| Taking care of the ball | +0.3 [-0.2, 0.8] | 0.361 | 1.00 | no edge found |
| Older teams win | -0.2 [-0.6, 0.2] | 0.368 | 1.00 | no edge found |
| Teams that win close games | -0.3 [-0.6, 0.2] | 0.403 | 1.00 | no edge found |
| Winning your league tournament | -0.3 [-0.9, 0.4] | 0.408 | 1.00 | no edge found |
| Coaches who have won there before | +0.2 [-0.4, 0.7] | 0.627 | 1.00 | no edge found |
| Teams that get to the line win | -0.1 [-0.8, 0.5] | 0.680 | 1.00 | no edge found |
| Guards win in March | -0.1 [-0.6, 0.5] | 0.760 | 1.00 | no edge found |
| Tall teams win | +0.1 [-0.6, 0.6] | 0.818 | 1.00 | no edge found |
| Top 20 in both offense and defense | +0.1 [-0.5, 0.7] | 0.837 | 1.00 | no edge found |
| You need a star | +0.0 [-0.4, 0.5] | 0.904 | 1.00 | no edge found |
| Steady teams | +0.0 [-0.6, 0.5] | 0.957 | 1.00 | no edge found |

**What survived: being ranked before the season.** The side that was in October's AP top 25 does 2.4 points a game better than its results and seed say [1.3, 3.5]. When just one side was ranked in October: won 79%, expected 74% (436 games). With seeds within two lines: won 75% [63, 84], expected 59% (64 games). Same sign in both halves of the data, and it holds for wins. A rating built only on results forgets what we knew in October. The site's forecast rating starts from the preseason, and against it the edge is .9 and no longer clear [-.2, 2.1].

**Good for a chart: "top 20 in both offense and defense".** 75 teams had it and won 7 of 14 titles. Sounds great. The same number of teams picked by rating alone won 12 of 14. Champions outside the top 20 on defense going in: Duke 2015 (33), North Carolina 2017 (21), Villanova 2018 (22), Baylor 2021 (30), Kansas 2022 (43). UConn won twice (2011, 2014) outside the top 20 on offense.

**Limits.** "Myth" here means: no edge beyond how good the team already is. Guards, stars and coaches do make teams good; that is already in the rating. A true edge under about .8 points a game per standard deviation could hide from 933 games. The hot team claim is the closest miss (p .01 alone, .20 after correction, nothing in wins). Class and height are missing for some 2009-10 and 2010-11 players; the 2010-11 preseason poll is not in our files.

**Names (preseason ranked, looks ordinary now):** Kentucky, Arkansas, Michigan, Alabama, Tennessee.
**On a phone:** a myth list, one line each with a tiny bar and "no edge found"; the October poll card last.

## After the change to one chance a game (Dec 29, 2026)

The season odds now run on the Predictions tab's own margin for every game (`pipeline/college/next_march.py`), not on the rating and an average home court.
The test above, done again: the same eight seasons, morning, baselines and scoring code, on the site's own simulator with 10,000 runs a season (4,000 above).
Weights and errors come from seasons before the one tested; 2017-18 has two to learn from. The errors are measured on the same seasons as the weights, as they
were above. What goes into the forecast was not chosen again season by season. Nothing was tuned. The old runs through the same code give the old numbers.

| How much worse than ours (Brier) | Rating rank, old | new | Rating rank + league, old | new | AP poll, old | new | AP + record + league, old | new |
|---|---|---|---|---|---|---|---|---|
| In the field | +15% | +15% [13, 17] | +7% | **+7% [6, 9]** | +27% | **+27% [24, 31]** | +22% | +22% [19, 26] |
| League tournament title | +21% | +22% [20, 24] | +3% | +4% [2, 5] | +24% | +25% [21, 28] | +19% | +19% [15, 24] |
| Sweet 16 | +2% | +3% [-1, 7] | +4% | +5% [-.1, 10] | +11% | +12% [5, 17] | +12% | +13% [5, 20] |
| Final Four | +6% | +8% [1, 15] | +3% | +5% [0, 9] | +4% | +6% [-.4, 14] | +6% | +8% [1, 17] |
| National title | +9% | +12% [-5, 26] | +11% | +14% [-10, 33] | +7% | +9% [2, 17] | +8% | +11% [6, 16] |

- **The field, said and happened, new:** 9 / 8, 21 / 22, 39 / 43, 61 / 63, 77 / 68, 90 / 95, 99 / 98%. Old: 9 / 8, 21 / 20, 39 / 44, 59 / 65, 77 / 70, 90 / 93, 99 / 99%.
  The 77% group (80 team seasons) still comes in low.
- **As good as before, not better:** Brier a season 28.10 old, 28.08 new for the field; 23.01 and 22.85 for league titles. Field right: 379 and 382 of 544. Wins miss by 2.4 both times.
- **Sweet 16 on: still level with a good rating.** Ours is ahead in every row, a little more than before, but against the two rating baselines the intervals for the Sweet 16 and the title include no
  difference. For the Final Four the interval is above zero against the rating alone and starts at zero with the league added. That is 32 teams in eight seasons: claim calibration only.

## The conference race (`race.py`, Dec 29, 2026)
These are the runs from before the change to one chance a game. The page quoted them after the change, which was wrong. What it quotes now is in the last section.
From the morning of December 29 of eight past seasons (4,000 runs each), 2,858 teams in 253 races, against the table that followed.
- Projected league wins: typical miss 1.87. The rating in a straight line 1.91, every team at .500 2.99, the record so far 3.6. Within 1 win 33%, 2 wins 60%, 3 wins 80%. Place: 1.8 off in leagues of 11.7.
- Finish first (a tie split evenly, as the page shows it), said and happened: .5 and .8, 5.1 and 4.8, 16.0 and 17.2, 34.9 and 32.6, 61.7 and 63.5, 84.0 and 65.9 (22 teams). First alone or shared: .5 and .6, 5.2 and 5.4, 16.3 and 15.1, 35.3 and 35.3, 61.0 and 56.1, 83.5 and 80.0.
- Our favorite won or shared 121 of 253, the best rating in the league 129, the best record so far 93. So the odds say how open a race is; they do not pick a better favorite. The favorites were said to win or share 54.9% and did 47.8%, about two standard errors apart.
- Second calculation for 2026-27: the study's own simulator (its older margin) against the page's, 365 teams: league wins r 0.988, typical gap 0.36.

## After the audit (Dec 29, 2026): big wins, and how long a man stays out

Every number the page prints now comes from `quotes.json`, which `quotes.py` makes from the runs of the shipped simulator. `test_next.py` stops when the simulator is no
longer the one those runs came from, and `next.mjs` stops when the page says something else.

**What changed.**
- **Wins over good teams.** The committee's habits had two inputs, wins above bubble and the results rating. They now have four: also wins over the top 30 at home, 50 on a neutral floor
  and 75 away, and over the top 75, 100 and 135 (which includes the first kind), by the results rating of the day. Each run counts its own. Selection Sundays, 14 tournaments, each judged by a fit
  that had not seen it: log loss 15.30 a season before, 12.42 now, a gain of 2.9 [1.9, 3.8].
- **How long a man who sat out stays out.** The forecast takes points off a team for men who missed its last game. The simulator took them off every game to April. In what happened, 1.20 [.77, 1.62] of
  those points showed up in the next seven days, .45 [.14, .75] in the two weeks after and .03 [-.17, .25] later on. So: all of them to day 7, half to day 20, none after.
  This fixes the size of single games. By itself it does not make the odds measurably better, and on margins from February 1 its gain is not proven (from December 29 it is).

**Old against new, weights from earlier seasons only, the same runs scored the same way** (a third simulator, in C; Brier and log loss a season, making the field).

| From | Old | New | Change in Brier |
|---|---|---|---|
| December 29 | 28.09, 92.75 | 27.90, 92.08 | -0.7% [-1.7, .3] |
| February 1 | 23.78, 79.36 | 23.63, 78.75 | -0.6% [-2.1, .6] |

The overall score is about the same. What was wrong is who got the bids: teams outside the six big leagues got 1.7 fewer a season than the old odds said (December -1.74 [-2.95, -.63], February
-1.65 [-2.72, -.63]) and now get what we say (-.01 [-.96, .90] and -.01 [-.90, 1.04]).

**The test again, December 29 of eight seasons, 10,000 runs, the site's own simulator.** How much worse than ours each did (Brier, intervals by whole seasons). The first column is new: a formula
fitted each year on earlier seasons to rating, results so far and league. For league tournaments, the Sweet 16 and on it is a one-line formula on the team's share of its league's or the country's strength.

| Odds | Fitted formula | Rating rank | Rating rank + league | AP poll |
|---|---|---|---|---|
| In the field | **+6% [3, 10]** | +16% [15, 18] | +8% [6, 10] | +28% [25, 32] |
| League tournament title | +1% [0, 2] | +22% [20, 24] | +4% [2, 6] | +25% [21, 28] |
| Sweet 16 | 0% [-2, 2] | +2% [-2, 6] | +4% [0, 9] | +11% [5, 17] |
| Final Four | +3% [0, 6] | +8% [0, 15] | +5% [0, 9] | +6% [0, 14] |
| National title | +7% [-7, 17] | +12% [-5, 27] | +14% [-10, 33] | +9% [2, 16] |

- **The field, said and happened:** 9 / 8, 21 / 21, 39 / 47, 60 / 62, 78 / 68 (78 team seasons), 91 / 92, 99 / 98%. Field right: 386 of 544, was 382.
- **The team we liked most** for the title was given 19% on average and won 2 of 8.
- **Seeds:** 313 teams that we had at 50% or more and that got in. Handed out four to a line, as the page does, they missed by 2.05 lines on average, 65% within two. The order of the ratings does
  the same: 2.02 and 67%. In December they add nothing to a rating.
- **The race** (253 races): finish first, said and happened, 16 / 16, 35 / 34, 60 / 62, 84 / 70 (28 teams). Our favorite won or shared 133, the best-rated team 129. League wins missed by 1.86.
- **Checked** against the C simulator on this season's file, 100,000 runs each: no team more than .6 points apart in any of the odds, .07 in wins.
