# Single-game studies (games/)
Data: every D1 v D1 box line, 2009-10 to 2026-12-23 (2011-12 and 2012-13 not tracked): 1,643,618 player-games (1,636,615 when the values were fitted; see Limits). Non-D1 games left out. `python3 make.py` rebuilds everything.

| # | Idea | Verdict |
|---|---|---|
| 1 | The best games anyone has played | **SHIP** |
| 2 | Who's heating up, who's cooling off | **SHIP** as "what's real": minutes are, hot shooting is not |
| 3 | Can you count on him? | **MYTH** |
| 4 | Does he show up in big games? | **MYTH** |

## 1. Best games. "How many points better than an average D1 player was he tonight?"  SHIP
**Definition.** Game score = what he did in the box, less what an average D1 man does in the same possessions, in points, after the opponent and the site.
| Made 2 | Made 3 | Miss | Made FT | Missed FT | Assist | Rebound | Steal | Block | Turnover | Foul |
|---|---|---|---|---|---|---|---|---|---|---|
| +0.63 | +1.63 | -0.44 | +0.69 | -0.31 | +0.84 | +0.55 | +1.08 | +0.57 | -0.70 | -0.18 |

A point is a point and a possession used costs 1.03 (D1 average). The rest is fitted on 2009-10 to 2020-21 with two goals of equal weight: a team's men add up to its opponent-adjusted margin, and a man's season average agrees with the site's player rating. Opponent defense is shared by who used the possessions, opponent offense and home court by minutes. Zero is the average D1 man each season.

**Test, 2021-22 to 2026-27, never used in the fit.** (Baseline: the well-known Hollinger game score with the same opponent adjustment.)
- Men's sum v the adjusted team margin, 60,824 team-games: r **.822** [.820, .824], slope 1.01, so one point of game score is one point of margin. Baseline .788 [.785, .791]. A typical miss is 8 points: opponents' shooting is not in his box line.
- Season average per 100 v player rating, 13,228 player-seasons of 400+ minutes: r **.925** [.922, .928]. Baseline .859 [.854, .863]. The rating was one of the two goals, so this shows agreement on new seasons, not independent proof.
- Second calculation: 100 games recomputed from the raw table by separate code, largest difference 0.001.

**How rare:** 5+ is 1 game in 14, 10+ 1 in 116, 15+ 1 in 1,511, 20+ 1 in 32,900 (50 ever).

**Best since 2009-10:** 1. Yaxel Lendeborg, UAB v East Carolina, 3/14/25: 26.1 (30 pts, 20 reb, 8 ast, 5 stl, 4 blk, 0 TO). 2. Norris Cole, Cleveland State v Youngstown State, 2/12/11: 25.4 (41-20-9). 3. Jimmer Fredette, BYU v Arizona, 12/28/09: 24.7 (49 and 9 ast). 4. Khadeen Carrington, Seton Hall v Creighton, 2/15/17: 24.5. 5. Markquis Nowell, Kansas State v Texas, 1/3/23: 23.6. Also: Ben Simmons 43-14-7 (22.5, 8th), Cooper Flagg's 42 (21.7, 19th), Kemba Walker v Syracuse in the 2011 Big East tournament (21.6, 20th), Buddy Hield's 46 at Kansas (20.0, 49th).
**Best NCAA/postseason:** Thomas Walkup, SFA v West Virginia 2016 (22.2); Markquis Nowell v Michigan State 2023, 19 assists (19.4); Josh Hagins, Little Rock v Purdue 2016 (19.4); Zach Edey v Tennessee 2024 (18.7).
**This season:** Paul McNeil Jr., NC State v Murray State 21.9; BJ Davis, Creighton v Gonzaga 20.6 (27-11-11); Motiejus Krivas, Arizona v Northern Illinois 20.0; TJ Power, Penn v Temple 18.7 (46 pts); Braden Frager, Nebraska v Fairleigh Dickinson 18.1 (44 pts in 26 min).

**Surprise worth a post:** Donte DiVincenzo's 31 in the 2018 title game is 11.5, about 6,700th. Points alone miss assists, steals and turnovers.
**Limits.** Box line only: defense beyond steals, blocks and boards is not seen. Offensive and defensive boards are not split in the table. Assists and blocks depend on the home scorer. Opponent strength is that season's rating (to date for this season), so early games can move a little. Games whose box is not on file, or whose men's points do not add up to the score, are not scored: 956 of 83,927, about 1 in 100. It was 1,330 until Dec 29: men listed with no minutes were dropped before the points were added, so one free throw by such a man lost the game for everyone. 374 games came back (Chris Singleton, Florida State v UNC Greensboro, 11/14/10: 22 points, 11 rebounds, 10 steals, 18.3, 152nd of all time). The values were not refitted, and no other game moved by more than .2. Overtime counts: 6% of games and 19 of the all-time top 100. A single game is what happened, not how good he is.
**Phone:** tabs Last night / This week / This season / All time / March. Each row: rank, face, name, line (30-20-8-5-4), opponent and score, one big number. Tap for the breakdown by event. On the player card: "Best game this season".
**Files:** `best-games-2026-27.json` (210 KB, includes each man's average and best), `best-games-alltime.json` (35 KB), `weights.json`.

## 2. Heating up. "Is his hot streak real?"  SHIP, with the pulled-back number
**Test.** After game 10, 15, 20 and 25, predict the next five from the season average, then see whether the last five add anything. Fitted to 2020-21, tested on 2021-22 to 2025-26 (51,439 checks, 95% intervals by player-season). "Extra" = of every point the last five sit above the season average, how much carries over on top of the average.
| | Extra that carries over | Squared error cut |
|---|---|---|
| Minutes | **55%** [53, 56] | **13.2%** [12.4, 13.8] |
| Points | 24% [23, 26] | 2.8% [2.5, 3.0] |
| Shots and possessions used, per 100 | 18% [17, 19] | 1.6% |
| Points per 40, rebounds, assists per 40 | 8 to 9% | 0.3 to 0.4% |
| Game score | 5% [4, 6] | 0.1% |
| True shooting | 3% [2, 4] | 0.05% |
| Three-point % | **1%** [0, 2], no better than nothing | 0.00% |

Windows of 3, 8 and 10 give the same picture (minutes 44%, 68%, 75%; game score 3%, 6%, 8%).
**Headline: the hot hand across games is a coach's decision, not a shooter's.** When a man's numbers jump, what lasts is his minutes and shots.
**The right weight for the last five, after 15 games** (counting every game the same would be 33%): minutes 69%, points 50%, game score 38%.
**The plain check (separate code), after 15 games, 2021-22 to 2025-26:**
- Hottest tenth in points: 8.2 a game, then 14.4 over five, then **11.3**. Half the jump stayed [47, 53].
- Biggest minutes jumps: 17.6, then 27.2, then **24.9**. 76% stayed [73, 78].
- Hottest three-point shooters (506): 27.8%, then 49.2%, then **34.1%**. Coldest (506): 42.6%, then 21.2%, then **34.4%**. The coldest shot as well as the hottest.

**Names, through Dec 23** (last five v before; "really" = what the jump moves his forecast):
- Dylan Bordon (San Francisco): 10.9 to 25.2 points, really +6.8. Ryan Moesch (Syracuse): 8.8 to 20.6, really +5.8, on 9 more minutes. Elliot Cadeau (Michigan): 12.1 to 19.4, really +3.5. TJ Power (Penn): 14.9 to 24.6, really +4.8.
- Cooling: Money Williams (Boston College): 22.6 to 11.2, really -6.0. Rodney Rice (USC): 20.8 to 14.8, really -3.1.

**Limits.** Injuries and who was out are not in the test. Needs 8 games. Early season schedules are uneven: points are not opponent-adjusted, game score is. The weights are averages for all players.
**Phone:** two lists, up and down, with a switch: Minutes / Points / Game score. Each row: before, last five, and a bold "really +3.5".
**File:** `form-2026-27.json`: 3,047 men.

## 3. Consistency. "Can you count on him?"  MYTH
**Test.** Game-to-game swing (standard deviation of game score) for 27,621 player-seasons of 20+ games and 20+ minutes, after his level, minutes and shot diet.
- Swing looks like a trait at first: odd v even games r .38, next season .37. But his level and job explain 57% of it. What is left does not repeat: odd v even **.018** [.006, .031], next season **.011** [-.007, .029], 11,283 pairs.
- His floor (20th percentile game) is 88% explained by the same things; left over next season .003 [-.017, .020]. Share of games above average: 91% explained; left over .039 [.020, .057], too small to use.
- Plain check: the steadiest tenth swung 0.80 less than men like them, and next season 0.00 (standard error 0.015). The streakiest: 0.86 more, then 0.03.
- Swing for points alone keeps a trace (.10 next season [.08, .12]); not enough for a stat.

**Names (2024-25, then 2025-26; swing v men like him).** Steady: Austin Rapp 3.1 v 4.3, then 4.3 v 3.5. Bryce Lindsay 2.7 v 3.8, then 3.8 v 3.8. Streaky: Ahmad Robinson 5.8 v 4.6, then 3.5 v 3.5. John Camden 5.5 v 4.2, then 4.2 v 3.9. Daeshun Ruffin 5.9 v 4.2, then 4.6 v 4.7.
**Say it as:** a good player's bad night is better than an average player's normal one. If you want a high floor, get a better player. No page; one line in an article.

## 4. Big games. "Does he show up against good teams?"  MYTH
**Test.** Gap = average game score (already opponent-adjusted) in those games less his other games. 20+ minutes a game; 5+ games each side (3+ for March).
| Games | Player-seasons | Odd v even, same season | Next season | Spread of gaps: seen / luck alone |
|---|---|---|---|---|
| Top-50 opponents | 9,174 | .014 [-.006, .037] | .020 [-.010, .057] | 1.41 / 1.39 |
| Top-25 opponents | 5,596 | .015 [-.012, .042] | .050 [.001, .099] | 1.51 / 1.50 |
| Road v home | 28,658 | .033 [.022, .046] | .053 [.035, .071] | 1.45 / 1.40 |
| March and April | 17,840 | .038 [.022, .054] | -.006 [-.032, .017] | 1.90 / 1.83 |
| Neutral-site March | 6,605 | .036 [.012, .063] | .018 [-.039, .074] | 1.99 / 1.92 |

- Plain check: the best tenth in big games were 2.64 better than usual; next season 0.28. The worst tenth were 2.24 worse; next season +0.16. Everyone averaged +0.20.
- What does predict a big game is being good: the two averages go together at .73.
- Road and top-25 gaps repeat at about .05, too small to use. If you instead ask how far his big-game average sits above what his other games predict, next-season r is .06 (top-50) and .12 (road); that version is flattered, because a good player whose other games ran cold sits above the line both years.

**Names (2024-25 gap, then 2025-26).** Richie Saunders +2.7, then -2.2. Miles Byrd +2.2, then -0.4. JT Toppin -2.7, then +1.6. Anthony Robinson II -2.4, then +0.9. Some do repeat, as chance allows: Zuby Ejiofor +3.6, then +2.1; Naithan George -3.2, then -3.5.
**Limits.** "Top 50" uses that season's final team rating. Box line only.
**Page:** none. The card already shows splits by opponent; add one line there: "These gaps do not carry over to next season." 3 and 4 make one article: "Clutch, steady, big-game: three labels that don't last."
