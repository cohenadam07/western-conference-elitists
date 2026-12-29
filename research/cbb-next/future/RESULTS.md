# Where is he headed? (college futures). Tested Dec 29, 2026. Season through Dec 23, 2026.

| # | Idea | Verdict |
|---|---|---|
| 1 | Will he play in the NBA? | **SHIP** (the strongest of the three) plus an **ARTICLE** on what carries it |
| 2 | What will he be next season? | **SHIP** the forecast with its range; **DROP** a "breakout list" sold as a pick; **ARTICLE** on what comes before a breakout |
| 3 | Best for his age | **SHIP** as a fun line on the card; **MYTH**: "what became of the players most like him" is not a forecast |

## 1. Will he play in the NBA? SHIP
**A fan asks:** "Is this guy a pro, or just a good college player?"
**Definition.** Two chances for every D1 player with 20+ minutes: (a) *plays in the NBA*: at least one regular-season minute; (b) *sticks*: 1,000+ career NBA minutes. Both within 8 seasons of this one.
**Inputs.** This season's box line mixed with last season's (a last-season minute counts half), minutes, team strength and schedule, height and weight, recruiting rank, class, age where on file.
**Not known yet, handled honestly.** The model learns the chance year by year (1 to 8 years after a season), so a 2024-25 player counts only for the years already played. Nobody is called a failure early.
**Links.** 1,276 college players matched to NBA minutes, 655 with 1,000+. Checked against every NBA debut since 2010: 7 missed links added by hand, 1 wrong link removed (below).

**Test: stand in each spring from 2018 to 2024, learn only from what was known then, rate everyone, look at what happened by April 2026** (25,948 player-seasons, 50+ minutes; 1,541 later played, 652 stuck).

| Ranked each season by | Top 100: played in NBA | Top 100: stuck | Top 10: stuck | Rank quality (played / stuck; .5 is a coin flip) |
|---|---|---|---|---|
| **This model, full season** | **71%** (67 to 76) | **43%** (38 to 49) | **58 of 70** | **.938 / .954** |
| **This model, at Christmas** | **66%** (61 to 70) | **39%** (34 to 44) | | **.921 / .937** |
| WCE player rating, full season | 64% | 36% | 50 of 70 | .922 / .943 |
| Recruiting rank | 46% | 23% | 44 of 70 | .767 / .787 |
| Points per game | 34% | 20% | 13 of 70 | .820 / .853 |

**The three rivals above are not plain lists:** each is a small model that also knows a man's class. The lists a fan would make do worse, and they are what the page quotes:
| Plain lists, full season | rating **58%** | recruits **44%** | points **31%** |
|---|---|---|---|
| stuck | 32% | 23% | 14% |

Full-season model over the best baseline (our own rating): +7.6 names in the top 100 (95% interval 4.5 to 11.7) for playing, +6.9 (3.9 to 10.1) for sticking. At Christmas it only ties our rating at season's end; it is far ahead of scoring and recruiting rank.
**Do the chances mean what they say?** Raw model was too sure at the top (said 90%, got 61% for sticking at Christmas). Pulled in on the 2018 to 2020 tests, then checked on 2021 to 2024. Christmas, playing: said 16% / 36% / 60% / 87%, was 17% / 41% / 63% / 90%. Sticking: said 15% / 35% / 59% / 88%, was 23% / 44% / 74% / 79% (last two groups are 19 and 14 player-seasons). Sticking ran low by about a fifth: 258 expected, 318 did. The live numbers use all seven test seasons for the pull-in. (Replaced by round six below.)

**What carries it** (odds of *sticking*, one standard step up with all else equal, 95% interval):
team strength x7.2 (5.9 to 9.6; box stats are not opponent-adjusted here, so this also carries the schedule) · minutes x3.0 · 3.3 inches of height x2.8 (2.0 to 5.1) · assists x1.9 · recruiting x1.8 · blocks x1.7 · share of plays used x1.7 · 2-point % x1.7 · rebounds x1.5 · **steals x1.45 (1.2 to 1.7)** · **free throw % x1.4 (1.2 to 1.6)** · **a year older than classmates x0.39 (0.29 to 0.45)**.
**What doesn't:** **3-point % x1.09 (1.00 to 1.27), and it adds nothing on classes the model never saw**; how often he shoots threes does count (x1.4) and so does free throw %. Getting to the line: nothing (x0.98). Weight for height: nothing.
**The age story, plain counts** (seasons to 2019-20): same player rating of 4 to 6, how many stuck: freshmen 40%, sophomores 21%, juniors 18%, seniors 5%.

**Names now (plays / sticks):** Caleb Holt, Arizona Fr, 97 / 94 · Quentin Coleman, Illinois Fr (18th recruit), 97 / 94 · Luigi Suigo, Villanova Fr, 7-3 and unranked, 90 / 74 · Tyler Tanner, Vanderbilt Jr, 6-0 and unranked, 79 / 51 · Motiejus Krivas, Arizona Sr, 83 / 52. Biggest scorer: Larry Johnson, McNeese, 27.2 a game, 36 to play.
**Old calls it made:** Ja Morant 66% to stick as a Murray State sophomore; Tyrese Haliburton 60% as a freshman scoring 6.9. **Misses:** Cassius Winston 94% (137 minutes), Hunter Dickinson 85% as a freshman (42), Kobe Sanders under 1% (1,942). (These use the final pull-in, so they are illustrations, not part of the test.)
**Limits.** The table's tests ran without age; round six measures the version with it. 2026-27 freshmen have no ages on file (1%), so they are judged as typical freshmen; ages would sharpen them. No wingspan, no injuries, no G League or overseas. Show anything above 90 as "90+". Two-way contracts (since 2017-18) lifted "plays in the NBA"; the model has a term for it. 2011-12 and 2012-13 college seasons are missing. Boosted-tree version agrees on 33 of the top 50 names, so ranks inside the top 50 are soft.
**On a phone:** two dials (Plays in the NBA 79%, Sticks 51%), then six short bars for what pushes it up or down (his play, minutes, size, recruiting, level, class and age). Tap: "Of 100 players given about this number, this many made it."
`nba_chance.json`, 156 KB, 3,278 players; those not listed with 20+ minutes are under 0.5%.

### Round six (Dec 29): juniors and seniors at the top, and stand-in ages (`ages.py`)
Seven springs, 2018 to 2024. Everything below was learned without the season it is judged on. Gains are log loss per 10,000 player-seasons, intervals over men.
**1. Older men were called too often to stick.** At Christmas 47 juniors and seniors were given 50% or more: said 62%, 45% did. Freshmen and sophomores were right (said 74%, 72% did). So the pull-in for "sticks" has two more terms, for juniors and seniors.
| Sticks | Dec 23 | Jan 20 | Feb 20 | Season's end |
|---|---|---|---|---|
| Gain | +7.3 [4.9, 9.6] | +6.7 [4.2, 9.0] | +5.8 [3.6, 8.0] | +5.5 [3.4, 7.6] |
| Gain, from earlier seasons only | +5.1 [2.3, 7.9] | +4.6 [1.8, 7.5] | +4.3 [1.7, 6.7] | +4.1 [1.7, 6.6] |

- Better in 6 of 7 seasons at every date, and above zero when whole seasons or whole teams are drawn again. For "plays" the same terms did not clearly help at any date (+1.8 at most, seasons' interval includes 0), so it keeps the old pull-in.
- **What the top is worth now, Christmas.** Sticks: given 75% or better 44 times, said 89%, 80% did; 50 to 75%, 90 times, said 59%, 58% did. Plays: 206 at 75% or better, said 88%, 87% did; 400 at 50 to 75%, said 60%, 58% did. (The page used to say 14 men at 80%: they were men at 75% in four of the seven seasons.)

**2. Two men in five have a stand-in age.** 1,886 of 4,318 men rated this season have an age ending in .30: a birthday made up from the class. 896 have a birthday, 1,536 nothing. The model read stand-ins as birthdays. Three readings, against treating them as not known ("plays"):
| | Dec 23 | Jan 20 | Feb 20 | Season's end |
|---|---|---|---|---|
| **A year or more behind counts, on schedule is not known (shipped)** | +5.5 [.8, 10.1] | +5.1 [.5, 9.2] | +4.5 [-.3, 8.7] | +4.6 [0, 8.7] |

- All as whole years: +1.4 to +4.3, not clear. As birthdays, the old way: +4.4 to +6.7, but the totals ran 6% low. For "sticks" the shipped reading gains .8 to 1.3, not clear and never worse on average.

**3. The version with ages had never been tested.** Men with a birthday, weighted to stand for everyone: the old weights ran low (at Christmas said 1,278, 1,541 played; said 585, 651 stuck) and were no better than no age at all (+6.3 [-15.5, 26.6]). Those weights matched men by season and class, but how likely a man is to have a birthday on file depends on how good he is. Matching by the model's own chance without age:
| Gain on no age | Dec 23 | Jan 20 | Feb 20 | Season's end |
|---|---|---|---|---|
| Plays | +27.3 [11.7, 41.6] | +25.5 [11.3, 40.6] | +22.1 [7.9, 35.9] | +22.4 [7.9, 36.4] |
| Sticks | +14.6 [1.8, 27.1] | +14.2 [1.1, 25.9] | +12.7 [.4, 24.6] | +13.3 [.8, 26.8] |

- Better in 7 of 7 seasons at every date shown, and the totals are right (Christmas: said 1,512 of 1,541 and 656 of 651).
- **This season's total is high.** Added up, the chances say 303 of today's men will play and 140 stick. Past classes with eight years behind them sent 244 to 261, and 110 to 120. There are 12% more men rated now, which explains about half. In the tests the totals came out right, so it is left alone.

### Trap: do not repeat
**An age on file is a giveaway.** Every NBA player's college age is on file; for everyone else only 25% (2017-18) to 61% (2020-21) in the middle seasons. Any model fed age, or "age missing", from those seasons cheats. Here non-NBA players with an age stand in for those like them without one. Age still helps on top of class (rank quality .912 to .916 played, .937 to .940 stuck), checked also on 2022-23 where 99% have one.

## 2. What will he be next season? SHIP the forecast, not the "breakout picks"
**A fan asks:** "He's coming back. How good will he be?"
**Definition.** Player rating next season for a freshman, sophomore or junior who stays in college and plays 300+ minutes, with a range meant to hold 8 times in 10.
**Test** (each season from 2018-19 to 2026-27 forecast from earlier ones only, 15,869 players; 2026-27 is still in progress):
- This year's rating pulled to the mean: average miss 1.62, r .791. **Our forecast 1.55, r .813.** Gain 0.08 (0.07 to 0.09), 5%: real, small.
- **At Christmas: 1.70, r .771** (these two rows: only men who then played 300+; see round five) against 1.75 for his rating so far pulled to the mean. Gain 0.05 (0.04 to 0.06).
- The range held 77% of the time on later seasons (aimed at 80%); it is wide, about 5 points end to end. A rating of 5 is about the top 9% of regulars.
**Who makes the leap** (regulars both years): freshmen +1.25 on average, sophomores +0.76, juniors +0.54, seniors who came back +0.37. Those who left are not in it. Gains of 4+: 8% of freshmen, 4% of juniors.
**What comes before a breakout** (under 3 this season, 5 or better the next: 2.5% of returning players). Players with the same rating, 0 to 3, all seasons since 2009-10:
- **Few minutes at a high rate: yes.** Under 35% of the minutes 10.9%, starters 6.9%: x1.6 (1.3 to 2.0).
- **A hot 3-point year is a warning:** hot shooters 4.6%, cold shooters 11.0%: x0.42 (0.31 to 0.54). Holds before and after 2018. The rating counts makes that don't repeat.
- Young for his class x1.7 (1.2 to 2.3, from 2022-23 on) · top-100 recruit x1.4 (1.1 to 1.8) · strong team x1.5 (1.2 to 2.0).
- **Transferring: no effect, x1.00 (0.83 to 1.22).** A myth worth a line.
**Breakout list: honest failure to beat the obvious.** Top 50 each season: 23% broke out from the full season, 19% if you just take the best ratings under the line (gap -1 to +7 points). At Christmas 20% against 20%. Show the chance (it is calibrated: said 14%, was 14%), never "our breakout picks".
**Highest chances for 2027-28** (100+ minutes, under 3 now, about 3 in 10 each): Sammie Yeanay, California Jr 33% · Abdou Toure, Arkansas Fr 31% (59% to play in the NBA, may leave) · AJ Bates, Utah State Jr 30% · Roman Siulepa, Ole Miss So 30% · Jaylen Alexander, Kansas State Fr 29%.
**Best forecasts if they stay:** Jeremy Fears Jr. 11.6, Quentin Coleman 10.8, Patrick Ngongba II 10.8, Miles Sadler 10.5, Na'jai Hines 10.1.
**Round five (Dec 29): learned from everyone who came back, and one number a man.** The first fit learned only from men who then played 300+ minutes, so the page's "next season" really meant "if he plays a lot".
Now every returner counts, a minute next season being a vote, and the number shown is the average of this model and the roster builder's, which had given the same man another one (Caleb Holt 8.5 here, 11.3 there; now 9.9 on both).
Average miss (`everyone.py`; seasons 2016-17 to 2025-26, freshmen to juniors with 50+ minutes who came back, each season from those over by then):
| As of | Men | Page | His rating so far, pulled to average | As it is | Gain on pulled |
|---|---|---|---|---|---|
| Dec 23 | 17,622 | **1.83** | 1.95 | 1.99 | .12 [.10, .15] |
| Jan 20 | 19,213 | **1.76** | 1.89 | 1.93 | .13 [.11, .16] |
| Feb 20 | 20,132 | **1.71** | 1.83 | 1.87 | .12 [.10, .14] |
| Season's end | 20,463 | **1.67** | 1.75 | 1.72 | .08 [.07, .09] |
- The wider lesson in this model alone: 1.89 to 1.85 in December, 1.83 to 1.78, 1.79 to 1.73, 1.76 to 1.70. Men who did play 300+ gained too (.01). The average beats this model alone by .011 [.005, .017], .008 [.004, .012], .003 [-.001, .006] and
  .016 [.010, .021], and the builder's own rating by .017 to .026: never worse, so both pages use it.
- Range, on later seasons (aimed at 80%): held 79% in December (stayed 80%, changed schools 75%, freshmen 78%, men called +5 or better 73%). Those who then hardly played came in low: the number runs .6 high for everyone who came back, .1 for men who played 300+.

**Limits.** Says nothing on who leaves. Seniors left out. December ratings of past seasons were never saved, so "his rating so far" is re-made from box lines the same way every season (it differs a little from the live rating: Krivas 10.8 against 14.5).
**On a phone:** his rating by season as a line, next season as a dot with a shaded range; one line under it: "Freshmen who come back gain 1.3 on average."
`next_season.json`, 103 KB, 2,513 players.

## 3. Best for his age. SHIP as a line on the card
**A fan asks:** "How rare is this at his age?"
**Definition.** His rating so far against every player with 40%+ of his team's minutes at the same point (through Dec 23) of 2009-10 to 2025-26: rank in his class (always) and within three months of his age (where known). 2011-12 and 2012-13 are missing, so no Anthony Davis: say so on the page.
**Best finished seasons by age (site rating):** 18: Cameron Boozer 16.3, Zion Williamson 15.3, Cooper Flagg 13.7. 19: Karl-Anthony Towns 13.7, Zach Edey 14.6 (nearly 20). 20: Edey 15.5. 21: Edey 17.3. 22: Johni Broome 15.7. 23+: Yaxel Lendeborg 12.8.
**What became of each season's ten best** (to 2021-22, 108 in each class): freshmen 82% played, 67% stuck, 56% have 5,000+ minutes. Seniors 52% and 30%.
**Now (Christmas to Christmas):** Jeremy Fears Jr., 2nd of 9,262 juniors, 2nd at his age · Motiejus Krivas, 3rd at his age, 11th of 13,195 seniors · Malachi Moreno 8th and Na'jai Hines 9th of 6,510 sophomores · Quentin Coleman 16th of 4,109 freshmen (closest: Jalen Suggs, D'Angelo Russell, De'Aaron Fox) · Tyler Tanner 8th at his age (closest: Fred VanVleet, Kemba Walker, Carsen Edwards).
**Myth, tested:** how many of the 25 most similar earlier players made it ranks players no better than his rating alone (.881 against .883; stuck .885 against .896) and worse than the model in 1 (.914). Keep the names as color; the number comes from idea 1.
**Limits.** Almost no current freshman has an age, so freshmen get a class rank only. 5 to 22% of the best players of 2013-14 to 2021-22 also lack one; weights cover it, so an age rank can be off by a few places.
**On a phone:** "2nd best start by a junior since 2009-10", three names with their NBA minutes.
`best_for_age.json`, 2,250 players.

## Second calculation
- Idea 1: who made it recounted from the NBA page's own season lists: same answer on 25,948 of 25,948. Hit rates and rank quality redone with library functions: identical.
- Ideas 2, 3 (`second_check.py`, straight from the season files, no shared code): change by class 1.25 / .76 / .52 / .39; hot against cold threes 4.4% and 8.7%; bench against starters 10.0% and 5.1%; rating repeats at .791; same names on top by class.

## Found on the way (for a bug list; nothing touched)
1. `pro_links` ties Tyler Smith of South Carolina Upstate (5313527) to the NBA's Tyler Smith (1641890), who played in the NBA in 2024-25, before that college season. Wrong man.
2. Moses Brown (4397126): his UCLA line and a 2021-22 Northern Illinois line of 21 minutes share one id, though he was in the NBA by then.
3. Missing from `pro_links`: Greg Smith (Fresno State), Jamaal Franklin, Mychel Thompson, Tyler Bey, David Stockton, Bez Mbeng, Tariq Owens. Ids are in `features.py`.

Run: `python3 make.py`. All numbers: `numbers.json`.
