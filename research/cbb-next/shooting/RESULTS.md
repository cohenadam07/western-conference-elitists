# Real shooting and lucky teams (shooting/)
Data: D1 v D1 box lines, 2009-10 to Dec 28 2026 (2011-12 and 2012-13 not on file). `python3 make.py` rebuilds everything.

| | Question | Verdict |
|---|---|---|
| A | "He's shooting 47% from three. What is he really?" | **SHIP** (threes and free throws) |
| B1 | A better team rating with shooting luck taken out | **DROP**: the site's forecast already takes out the right amount, and ours adds nothing |
| B2 | "Which teams have been lucky from three?" | **ARTICLE**, or one line on the team page next to the forecast. Never "remove all of it" |

## A. Real percentage. SHIP
**Definition.** The best estimate of what he will make from here:
(makes so far + .83 x last season's makes + .65 x the makes of the two seasons before that + 567 x what a shooter like him makes) / the same in attempts.
"A shooter like him" is a line on five things: his free-throw percentage, the share of his shots that are threes, minutes a game, freshman or not, and the date (the country's percentage before Christmas runs a little low for what follows; by February it does not).
Earlier makes are moved by how the national percentage has moved. Free throws work the same way with 48 attempts instead of 567, plus his threes, height and class.
Everything is fitted on earlier seasons by the makes still to come. One set of numbers serves every date; a fit for each date was no better (within .003 per 1,000).

**Test.** Nine seasons, 2017-18 to 2025-26, each from earlier seasons only. Men with 20+ threes tried so far. "Miss" = typical distance from his true rate the rest of the way, in points, with the coin-flip part of his later makes removed. Intervals resample whole seasons.
| Standing at | Men | His % so far | Career % | Pulled to the mean (about 270 tries) | Career, pulled | Free throws alone | **Real** | Real cuts the squared miss v pulled |
|---|---|---|---|---|---|---|---|---|
| Dec 23 | 14,210 | 7.4 | 4.9 | 2.5 | 2.3 | 2.3 | **1.8** | 49% [42, 57] |
| Jan 20 | 18,211 | 6.4 | 4.6 | 2.5 | 2.3 | 2.3 | **1.9** | 39% [37, 43] |
| Feb 20 | 20,235 | 5.6 | 4.4 | 2.4 | 2.3 | 2.3 | **1.9** | 35% [27, 54] |

- Better than every rival in all 9 seasons at all three dates (log loss too). Against the strongest rival (free throws alone, December): squared miss cut 36% [31, 43]; against career pulled, 38% [30, 46].
- The facts used were chosen on 2017-18 to 2020-21 only. On the five later seasons alone, December: 52% [44, 62] better than pulled, 38% [30, 47] better than free throws alone.
- **Right on average at every level (December).** Said 31.4 / 33.2 / 35.0 / 36.8 / 38.9, did 31.7 / 33.5 / 35.3 / 36.8 / 38.3 (they had been shooting 28.6 / 32.1 / 35.6 / 39.0 / 42.6).
  At the very top it runs a little high: "38+" did 38.3 in December, 38.5 in January, 37.7 in February.
- **A last pull toward the middle, tried Dec 29 and left out.** Learned on earlier seasons' misses (.91 of the way from the country's percentage), 2019-20 to 2025-26, gain per 10,000 threes, whole seasons and then whole teams drawn again: December +.13 [.04, .21] and [.03, .23], January +.14 [.01, .26] and [.01, .27], February -.02 [-.19, .13] and [-.24, .18].
  In December and January it is there but tiny: the typical miss goes from 1.73 to 1.72 and from 1.90 to 1.88, and the top 25 was already right (said 38.5, did 38.3). By February it is gone. Free throws need none (1.01 of the way). Not worth a rule that comes and goes with the date.
- **His range.** The 80% range is 5.2 points wide (typically +/- 2.6). Later makes, coin flips included, landed inside 80.4% of the time (seasons 79 to 82), 80.4% in January, 80.3% in February.
- Works by Dec 1 too: three seasons, miss 1.2 to 2.4 against 2.4 to 3.2 pulled, range held 79 to 81%.

**What a fan would repeat**
- **45% or better on 30+ threes by Dec 23: 864 men at 48.5%. The rest of the way: 36.5% [36.1, 36.9].** Real had said 36.5%.
- 25% or worse: 884 men at 21.8%. The rest of the way: 33.9% [33.6, 34.2]. So 27 points apart in December, under 3 afterward.
- December's top 25 (40+ tries): 50.5%, then 36.9%. Of the 223 who took 20 or more after that, 59 (26%) stayed above 40%, about 6 or 7 a season. 70% still finished the whole season at 40, on the hot start.
- **His free throws say more about his next threes than his threes do.** This season's numbers only, 20+ threes: miss 2.3 from free throws, 2.5 from his own threes pulled back; gap .23 [.14, .30].
- In December, Real runs from 31.4 to 37.5 for nine men in ten. **Nobody in the country is a bet for 40% today**; 33 men are at 38 or better.

**What helped, what did not** (log loss per 1,000 threes lost without it): free throws .11, share of shots from three .10, minutes .03, freshman .01, date .01.
Height, position, attempts per 40 and recruiting rank: nothing once those are in. **Shot types, last season's assisted share and corner share: nothing** (+.000 and +.012 worse on 2025-26, 1,970 men, only three seasons on file). Trees on what is left: nothing for threes; for free throws a small gain (.12 per 1,000), left out to keep it a formula. Shot types so far this season are not dated by game on file, so not tested.
Free throws: December miss 5.2 points against 8.9 for his % so far and 6.1 for career pulled (squared miss cut 29% [27, 32]); range holds 80.5 / 79.5 / 79.2%.

**How it differs from what is on the site.** The settle points say when a stat is half signal (3P% 596 attempts) and pull to one average. Real pulls to a man like him, uses his earlier seasons, gives a range, and is tested on what came next. `next_players.py` uses 3P% pulled by 100 as one input; it is not shown.

**This season, through Dec 28** (1,997 men with 20+ threes; country 33.3%)
| | So far | Real | 80% range |
|---|---|---|---|
| Paul McNeil Jr., NC State | 63 of 139, 45.3% | **39.9%** | 37.8 to 42.0 |
| Milan Momcilovic, Kentucky | 42 of 105, 40.0% | **39.8%** | 37.9 to 41.8 |
| Tyler Lundblade, Tennessee | 17 of 63, **27.0%** | **39.2%** | 37.1 to 41.2 |
| Oziyah Sellers, SMU | 36 of 63, **57.1%** | **38.2%** | 36.0 to 40.4 |
| Dallin Hall, Utah State | 40 of 75, 53.3% | **36.5%** | 34.3 to 38.6 |
| Bruce Branch III, BYU | 14 of 65, 21.5% | **29.8%** | 27.4 to 32.3 |

**Second calculation.** `daily.py` (the site's committed files, plain Python one man at a time) against `real.py` (Data Room, arrays): 5,204 men, same attempts, same answers to .00001. It also replays the December test for three seasons: same miss. The fit by another method (grid and weighted least squares): answers correlate .9999, largest difference .13 points. Five hand cases in `hand.py`.
A first version counted lines with no minutes as games; the second calculation caught it, and everything was rerun.

**Phone.** On the player card, under 3P%: big "39.9%", small "45% so far (63 of 139). Bet on 40%." A bar with the range, his own number as a dot. Words: "Hot start: 57% so far. Bet on 38%." / "Cold start: 27% so far. Bet on 39%." / "About right: 40% so far, 40% real." Footnote: "Best estimate of what he makes from here, from his shots, earlier seasons, free throws and role. 8 times in 10 he is inside the range."
Leaderboards: Best real shooters; Hottest starts that won't last; Buy low. Under 20 threes: "too few to say", never zero.
**Limits.** D1 opponents only. Not adjusted for defenses or shot difficulty. A changed shot or an injury is not seen. Division II, junior college and overseas seasons are not on file, so those men start from "a shooter like him". Class missing: read as not a freshman.
**Files.** `real_shooting-2026-27.json` (2,835 men, 183 KB, 51 KB gzipped); `coefs.json` (the frozen numbers); `daily.py SEASON DATE OUT` applies them, no fitting. Late in a season more men qualify and the file may pass 60 KB gzipped; raise the floor to 30 threes then. Refit once a summer with `freeze.py`.

## B. Lucky teams
**Definition.** Points per 100 possessions from threes and free throws made beyond what those shooters really make (A's percentages), by the team and against it.

**B1. Does taking it out forecast better? The honest answer.** The site's forecast rating (`forecast.py`) frozen on Dec 24, Jan 21 and Feb 21 of 11 seasons, then every game still to come (39,268 / 27,373 / 11,329). Typical miss of the margin, points:
| Luck taken out of each score | Dec | Jan | Feb |
|---|---|---|---|
| None | 11.300 | 11.135 | 11.059 |
| **The site's (45% of threes, 40% of free throws)** | **11.230** | **11.103** | **11.057** |
| All of it | 11.342 | 11.268 | 11.264 |

- The site's amount against none: +.070 [.049, .087] in December, +.032 [.015, .045] in January, +.002 [-.021, .027] in February. Real, small, and already in the forecast. (Those shares were picked on 2018-19 to 2022-23; on 2023-26 alone the gain is .077, .041, .031.)
- **Taking all of it out is worse than taking none out**: -.043 [-.085, -.010] in December, -.133 [-.168, -.103] in January, -.206 [-.258, -.152] in February. A "luck-free record" would mislead.
- Our player-based version on top of the site's: +.0015 [-.0014, +.0051] in December, -.003 [-.011, +.004] January, -.006 [-.021, +.014] February. **Nothing. DROP.**
- By February 30% may beat 45% (+.016 [.008, .024]), but 30% was the best of 7 tried and with refitted scales it is .004 [-.006, .013]. Not a change to make on this.
- Second calculation (the other solver, a different start): 45% beats none by .039 [.021, .055], all of it loses by .098 [.069, .139].

**B2. What lasts** (nine seasons; of each point of a team's gap, how much is there the rest of the way)
| Standing at | Own threes | Opponents' threes | Own free throws | Opponents' free throws |
|---|---|---|---|---|
| Dec 23 | 6% [2, 9] | 11% [8, 16] | 3% [1, 6] | 5% [1, 8] |
| Feb 20 | 11% [8, 16] | 25% [19, 30] | 12% [6, 19] | 15% [9, 19] |

- Far less than the 70% noted earlier for the NBA (that study may measure it differently; not rechecked here). Defending the three is mostly not a December skill here.
- **The 25 luckiest teams each December** were hot by 9.5 per 100. Their raw rating was then 1.6 points a game too high [1.2, 1.9]. The site's forecast was right on them (-.1 [-.6, +.2]). Taking all of it out was 1.7 too low.
- The percentages fade almost entirely, yet the forecast rating should drop by only about a third of the "hot by" number (December: .35 [.27, .44] of a team's own threes, .30 [.22, .38] of opponents'). Not proved why; the rating is already partly held to preseason, and some misses come back as rebounds.

**This season, through Dec 28** (points per 100; what the forecast already takes off)
| | Hot by | Own | Opponents | Own / opp 3P% | Off the rating |
|---|---|---|---|---|---|
| UC Santa Barbara (8-2) | +16.3 | +6.5 | +9.9 | 41.0 / 22.8 | 4.1 |
| Minnesota (9-4) | +15.0 | +7.1 | +7.3 | 40.7 / 26.9 | 5.0 |
| Illinois (11-1) | +13.1 | +5.7 | +7.4 | 38.6 / 27.8 | 5.0, still 1st |
| Marquette (10-4) | +12.0 | +2.0 | +6.7 | 34.9 / 28.6 | 3.3 |
| Oakland (1-13) | -15.3 | -3.9 | -10.4 | 30.1 / 42.0 | gets 4.5 back |

(The rest of "hot by" is free throws.) It is not the site's Luck, which is wins above what the ratings expected, mostly close games; the two correlate .19.
**Phone line, if wanted:** "Opponents are shooting 27% from three against Minnesota. That won't last: our forecast has already taken 5 points off." File: `hot_shooting_teams-2026-27.json` (365 teams, 15 KB).
**Limits.** Possessions are the site's. Opponents' numbers are not adjusted for shot quality. "Off the rating" uses the forecast's own rule (45% and 40%, against the national rate), so it is not a fixed share of the hot number.
