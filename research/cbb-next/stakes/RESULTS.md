# Stakes: wins needed, biggest games, playing without him (Dec 29, 2026)

Run: `python3 make.py` (about 20 minutes; needs round one's `march/make.py` and `games/` steps first). Season results through Dec 23, 2026. Files for the page: `wins-needed.json` (61 KB), `big-games.json` (137 KB), each from 100,000 runs of round one's season simulator. The simulator's odds are unchanged: `simx.py` runs its text as it is and only copies out each run.

| Idea | Verdict |
|---|---|
| 1. How many wins does my team need? | **SHIP** (the best of the three) |
| 2. Which games matter most? | **SHIP** (arithmetic on the season odds, and it checks out) |
| 3. How much worse are they without him? | **DROP** the number for each star. **ARTICLE** on the average |

## 1. How many wins does my team need? (SHIP)
**Definition.** Of the runs in which the team ends the regular season on exactly N wins over D1 teams, the share in which it makes the field, by any route (at-large or by winning its league tournament). Made to rise with N. The 50% and 90% lines are the first totals that reach them. Totals seen in under 1 run in 1,000 are not shown.

**Test.** Eight seasons (2017-18 to 2025-26, no 2019-20) from the morning of Dec 29, settings from earlier seasons only, 10,000 runs each. Look up the total each team really finished on: 2,869 team seasons.

| Finished | Got in [95%, whole seasons] | We said |
|---|---|---|
| 2 under the 50% line | 22 of 95 = 23% [14, 36] | 21% |
| 1 under | 31 of 91 = 34% [29, 41] | 39% |
| **exactly on it** | **50 of 89 = 56% [48, 65]** | 63% |
| 1 over | 70 of 82 = 85% [77, 94] | 84% |
| 2 over | 65 of 69 = 94% [88, 100] | 93% |
| **exactly on the 90% line** | **53 of 57 = 93% [86, 98]** | 94% |

- Totals we gave 60% (50 to 70%) came in at 50% [43, 58]: a little high there. The rest: said 5 / 18 / 38 / 81 / 95%, was 4 / 16 / 40 / 86 / 93%.
- **Baselines** (Brier score, how much worse than ours): same league and same total in earlier seasons +42% [26, 68]; a fitted line on wins, losses, league record and league strength +16% [10, 23]. Ours better in 8 of 8 seasons against both. The line was even given the league's end-of-season strength, which nobody knows in December. In leagues with three or more real hopes on Dec 29: +94% and +42%.
- **League record adds nothing** once the total is known (-0.1% [-0.7, 0.4]): by Dec 29 nearly all that is left is league play. Not shipped.
- **Second calculation:** round one's separate plain simulator, 4,000 runs: table says 18 / 39 / 59 / 81 / 95%, it got 18 / 39 / 59 / 81 / 95%. Final totals match round one's count for all 2,869. Kentucky and Purdue recounted by loop: same.

**Names** (D1 wins now, 50% line, 90% line, chance to reach the 50% line):
Kentucky 10-3: 18, 20, 64%. Purdue 8-6: 18, 20, 38%. Ohio State 8-6: 18, 20, 49%. Virginia Tech 11-3: 21, 22, 47%. VCU 10-3: 23, 25, 73%. Arkansas 9-4: 19, 20, 49%. George Mason 11-2: 25, 27, 11%.
So 18 wins is a coin flip for Kentucky and 23 is one for VCU. **One win is worth a lot near the line:** Kentucky at 17 / 18 / 19 / 20 wins is 26 / 58 / 85 / 96%.
224 of 365 teams have no likely total that gets them to 50%: for them the page should say "has to win its league tournament".

**Limits.** D1 wins only, before the league tournament; the file has each team's wins over others (`nd1`) so the page can say "19 wins, 18 over D1 teams". The table assumes today's schedule and today's rating, so it must be remade with the odds (weekly at least). No past season had a 76-team field. When `n50` equals `lo`, every likely total gets there (Duke, Kansas): say "any likely finish".

**On a phone:** pick a team; "18 wins makes Kentucky a coin flip. 20 makes it safe." Under it one bar a win total, 14 to 23, with the chance on each, a line at 10-3 so far, and "64% chance to get to 18".

## 2. Which games matter most? (SHIP)
**Definition.** *Swing* = chance to make the field in the runs where the team wins this game, less the chance where it loses. *Expected move* = 2 x chance to win x chance to lose x swing: how far tonight should move the odds. Rank by the move, both teams added; ranking by swing alone puts up games nobody expects to be lost. The same two numbers for finishing first in the league (ties broken at random).

**This is arithmetic on the season odds, not a new forecast.** It also counts what a result tells us about how good the team is. The odds are sound, so it is too:
- **Did the results move the truth as much as we said?** 50,124 past team games (teams above 2%): 1.05 for the field [0.96, 1.14], .94 for the league [.88, .99]; 1 is exact.
- **Do high-stakes games separate who got in?** Swing over 20 points: winners got in 66%, losers 47%, gap 19 points [16, 23], said 23. Swing 3 to 6: 17% and 10%, gap 7 [5, 10], said 8. For finishing first: swing over 30 points, 63% and 23%, gap 40 [26, 53], said 39.
- **A week later:** season odds run again from Jan 5 of each year. Real changes against what our swings said: r .83 (1,761 teams between 2 and 98%), slope .91 [.84, 1.00]. Counting only wins above expected: r .63. The fifth of teams with the biggest expected move really moved 8.4 points, the lowest fifth 1.1.
- **Which of a team's own games matters:** proven only roughly (1.32 [.65, 1.97]), because the differences are small. See next.

**The finding worth a line on the page: for a bubble team every game is worth nearly the same.** For 63 teams between 20 and 80%, a game swings the field odds by 15 points on average; the smallest on the schedule 13, the biggest 17.5. Losing to a bad team hurts about as much more as beating a good one helps. What differs is how open the game is: the expected move runs from 3.5 to 8 points.

**Runs needed.** At 100,000 runs a swing is steady to about 0.3 points (two separate sets of 40,000 differ by 0.6; 19 of their top 20 games agree). 20,000 runs give about 0.6: fine too. 100,000 take 90 seconds.
**Second calculation:** the plain simulator's swings on ours: slope .997, r .985 over 6,328 team games. Two games counted by loop: same as the file.

**Next 7 days (Dec 29 to Jan 4, 331 games), field:** Iowa v Ohio State, Jan 2 (Iowa 66% to win; Iowa 80% in with a win, 61% with a loss; Ohio State 56 and 35). Mississippi State v Alabama (50 / 29 and 85 / 69). Wake Forest v Virginia Tech (29 / 13 and 60 / 39). Xavier v Seton Hall. DePaul v Providence. **Leagues:** Texas v Florida, Jan 2 (Texas 33 / 12% to finish first, Florida 43 / 18), Furman v Tennessee Tech, Princeton v Penn.
**Kentucky:** Arkansas at home Feb 20 moves it most (69% in with a win, 47% with a loss); at Texas Jan 30 the least, only because a loss is expected.

**Limits.** No injuries. A team's top five are close to each other, so do not sell the order. Swings under 1,000 runs on either side are left out of team lists. The 36 games dated Dec 28 were not in the files and are simulated.
**On a phone:** "This week's biggest games": two logos, home win chance, and for each team "win: 80%, lose: 61%". Switch: Tournament / League title. On a team page: its five biggest left.

## 3. How much worse are they without him? (number DROPPED, ARTICLE)
**Definition.** A regular = 12+ minutes a game over all his team's games so far, 4+ played. Out = did not play. His rating that morning is a best guess of the site's player rating from his own earlier games and last season (r .74 with where he ended, slope .97). *Worth* = rating x his share of minutes x possessions. His team's result is judged against the site's forecast rating that morning. 62,130 games since 2015-16, 30,145 with a regular out. Learned to 2020-21, checked on 2021-22 on.

- **On average it is real, and smaller than people think.** Team's best man out (2,104 games with only one side short, forecast within 15 points): 2.5 points worse than forecast [2.0, 3.0]; later seasons 2.4 [1.7, 3.0].
- **For stars it does not hold up.** Best men worth 3+ points a game, later seasons: we said 4.2 worse, it was 1.9, interval -0.4 to 4.1, only 89 games. For men well above their bench (3+ points), one man out, later seasons: gap 3.8, happened 1.5 [-0.1, 3.2], 174 games. So up to half or more seems to come back, but we cannot pin it.
- **Against no adjustment:** squared miss cut by 1.0 of 122 when any regular is out [.6, 1.4]: real, under 1%. When a man 3+ points better than the bench is out: +0.5 [-6.8, 7.7]: nothing shown.
- **His rating adds nothing sure beyond his minutes:** +.15 [-.10, .39]. That is the test the player number had to pass, and it failed. By season its weight ranges from 0 (2024-25) to -.79.
- **Replacements:** the gap between him and the bench shows up at 85% [70, 99] in later seasons over all regulars, so about a seventh comes back; the interval nearly reaches none.
- **With and without splits are noise.** After 4+ games with and without him, the split's r with the next game he misses is .01 (6,760 games) and using it raises the squared miss from 118 to 152. Believe 2% of it [-2, 6]. The site has a With/Without page: this deserves a note there.
- **Second look, the closing line:** it moves the same way and by less, 2.1 points [1.8, 2.4] for best men worth 3+.

**So: no "+40.2 with him, +X without".** A true number would be about 2 to 3 points for almost everyone's best man, with a range as wide as the number.
**Limits.** Keeping only forecasts within 15 points was decided after a first look at all games; in all games later seasons are weaker still (.33 of worth, not .40). We do not know why a man was out. Opponent strength inside a man's game scores is that season's rating.
**Article line:** "Your team lost its best player. How bad is it? About two and a half points a game."

## After the change to one chance a game (Dec 29, 2026)

The season odds now run on the Predictions tab's own margin for every game (see `march/RESULTS.md`). Both tests done again with the same scoring code, eight
seasons, 10,000 runs each, settings from earlier seasons only, on the site's own simulator. Nothing was tuned. The old runs through the same code give the old numbers.

**Wins needed.**

| Finished | Old | New [95%, whole seasons] | We said, new |
|---|---|---|---|
| 2 under the 50% line | 22 of 95 = 23% | 18 of 90 = 20% [11, 32] | 22% |
| 1 under | 31 of 91 = 34% | 35 of 99 = 35% [31, 40] | 39% |
| **exactly on it** | 50 of 89 = 56% | **50 of 87 = 57% [50, 67]** | 64% |
| 1 over | 70 of 82 = 85% | 77 of 87 = 89% [81, 95] | 84% |
| 2 over | 65 of 69 = 94% | 54 of 57 = 95% [90, 99] | 92% |
| **exactly on the 90% line** | 53 of 57 = 93% | **59 of 64 = 92% [86, 98]** | 94% |

- Same league and same total in earlier seasons: +42% worse than ours, as before [26, 67]. The fitted line on record and league: +16%, as before [10, 22]. Ours better in 8 of 8
  seasons against both. In leagues with three or more real hopes: +87% and +39% (were +94% and +42%).
- Totals we gave 60% came in at 54% [46, 63] (was 50%): still a little high there. The rest: said 5 / 18 / 38 / 80 / 95%, was 4 / 16 / 41 / 84 / 91%.
- League record on top of the total: still nothing (+.1% worse with it [-.5, .8]).

**Biggest games.**
- Did results move the truth as much as we said? 50,120 past team games: 1.05 for the field [.95, 1.15] (was 1.05 [.96, 1.14]); **.92 for the league [.85, .98]** (was .94 [.88, .99]), so
  league swings are said about 8% too big.
- Swing over 20 points: winners got in 67%, losers 48%, gap 19 points [14, 24], said 24 (was 19, said 23).
- **Which of a team's own games matters is less sure than we thought:** .60 [.29, .96] (was 1.32 [.65, 1.97]). The differences are small, and what we say of them is likely too big. Do not sell the order.
- **The typical bubble swing is still 15 points:** 14.8 for this season's 69 teams between 20 and 80%, from a smallest of 12.5 to a biggest of 17.6 (old runs, counted the same way: 63 teams,
  15.3, from 13.1 to 18.2). In the eight past seasons 14.7, was 15.1.
- Not done again: the week-later test and the separate simulator, which check the arithmetic and not the odds.

## After the audit (Dec 29, 2026)

The committee now also counts wins over good teams, and a man who sat out is no longer out until April (`march/RESULTS.md`, last section). Both tests again, same code, same seasons, 10,000 runs each.
These are the numbers the page and its cards print (`march/quotes.json`).

**Wins needed.**

| Finished | Got in [95%, whole seasons] | We said |
|---|---|---|
| 2 under the 50% line | 14 of 89 = 16% [6, 27] | 23% |
| 1 under | 29 of 87 = 33% [24, 43] | 38% |
| **exactly on it** | **56 of 89 = 63% [50, 73]** | 64% |
| 1 over | 57 of 70 = 81% [75, 89] | 84% |
| 2 over | 67 of 69 = 97% [94, 100] | 93% |
| **exactly on the 90% line** | **58 of 58 = 100%** | 95% |

- None of 58 missed, where we expected about three. That is luck as much as skill: do not read it as certain.
- Same league and same total in earlier seasons: +44% worse than ours [27, 73]. The fitted line on record and league: +18% [11, 26]. Ours better in 8 of 8 seasons against both.

**Biggest games.** 50,120 past team games: results moved the truth 1.10 for the field [.98, 1.22] and .93 for the league [.87, .98], where 1 is exact. A bubble team's game swings its odds by 14.1 points
on average. Which of a team's own games matters most: .95 [.24, 1.72], so still proven only roughly.
