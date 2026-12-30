# teams/: what a team is made of, twins, home court, conferences (Dec 29, 2026)

Data: 16 seasons, 2009-10 to 2026-27 (2011-12 and 2012-13 are not on the site), D1 games only, this season through Dec 28.
Run `make.py` (needs `../march/snap.py` first). Page files: `roster/<season>.json` (75-90 KB), `twins.json`, `home.json`, `conferences.json`.

## 1a. What is this team made of? SHIP
**Fan's question:** who are these guys: big or small, old or young, new or back, and is it one man?
On the CBB team page none of this exists today (checked: 37 columns, no roster facts). Coaching Savant already has returning, transfer,
freshman minutes and class year **by coach**; height, height at each end, bench, last year's minutes back and star share are new everywhere.
- **Height:** average height, each man weighted by minutes. **Big end / small end:** the tallest and shortest 40% of the minutes (the two biggest
  and two smallest spots). Checked against the five men really on the floor in 2025-26: r 1.00, .998, .999.
- **Experience:** class year weighted by minutes (freshman 1, graduate 5). **Not age: see the bug below.**
- **Returners:** share of this season's minutes by men who were here last season. **Minutes back:** share of last season's minutes whose owner is
  still playing here (not tracked in 2009-10 and 2013-14). **New transfers, freshmen, bench:** shares of minutes (bench = not starting that game).
- **What the rating is made of (the best part):** each man's player rating x his share of the minutes. Added up they give the team's rating:
  r .990 with the site's team rating over 5,683 team-seasons, average gap 0.1, typical gap 1.7 with 5 or more games, within 2 points for 78% (this season through Dec 23: 1.9 and 74%).
  That match is not proof: a man's rating already counts how strong his team is. The page used to hide the miss in "everyone else" (7% of team seasons are off by more than 3). Since Dec 29 everyone else is the men's own total, a miss over 2 has its own row, and teams under 5 games get no card (one or two games miss by up to 15). **Best man's share** = his part over all the
  positive parts, shown only for teams 5 or more points above average.
- **This season's names (net 10+):** tallest Kentucky (6-8.1), Gonzaga; smallest Texas Tech among the majors. Youngest Arkansas (62% of minutes by freshmen).
  Illinois 50% freshmen. Most back: Saint Louis 86%, Iowa 83%, Florida 76%, Purdue 74%. All new: Cincinnati 0% returners, LSU 0%, Pittsburgh 1%.
  One-man teams: UCF (Dior Johnson 58%), Memphis (Jayden Reid 50%), Michigan State (Jeremy Fears Jr. 40%). Spread out: UCLA, Tennessee (18%).
- **Biggest parts since 2009-10:** Zach Edey 2023-24 13.8 and Cameron Boozer 2025-26 13.7, Frank Kaminsky 12.0, Trae Young 11.3, Johni Broome 11.2.
- **On a phone:** one stacked bar, a block a man, adding to the team rating ("+36.1 = Boozer 13.7 + Evans 5.0 + ..."), then six tiles with the D1 rank.
- **Limits:** height and class are ESPN's last listing. Class missing for 8 to 10% of 2009-11 minutes (experience blank under 70% known). Player
  ratings are unsettled before 10 games, so December shares move.

## 1b. How college basketball changed: ARTICLE (strong)
Average D1 team: minutes by returners **70% (2009-10), 54% (2023-24), 33% now**. New transfers' minutes **5%, 26%, 42%**. Minutes back from last season
59% (2010-11) to 26%. Teams are also taller: 6-4.6 to 6-5.5, at both ends. Bench and one-man-ness have not moved in 16 years
(this December's bench share, 36%, is not comparable to full seasons).

## 1c. Does it tell you who gets better, or who wins in March? MYTH (all of it)
Test: freeze every rating on Dec 29, then judge every later game before the postseason; 11 facts, chance measured by shuffling facts among teams of the same season, Holm-corrected.
- **Beyond the site's own forecast ratings** (37,464 games, 11 seasons): experience -0.03 points a game per standard deviation (+-0.11), returners -0.04,
  freshmen +0.04, bench -0.05, best man's share -0.14 (+-0.15). Nothing. Walk-forward with all facts: slightly worse (3 of 7 seasons better).
- **One crumb:** size at the two biggest spots, +0.19 (+-0.12, corrected p .016), holds inside conferences (+0.16) and out of sample (6 of 7 seasons),
  but the gain is .003 points of typical miss. A lead for the forecast, not for the page.
- **Beyond results alone** (no preseason knowledge, 51,031 games, 15 seasons): teams with more returners play **+0.46 a game (+-0.11) better** after Dec 29
  than their results so far say; freshman-heavy teams **-0.27 (+-0.11)**. So "the young team will be better by March" is backwards. Our forecast already counts this.
- **NCAA tournament** (667 games against the forecast, 931 against results, and against seed): no fact clears chance in any of the three. Experience +0.08 (+-0.67) beyond
  the rating, -0.18 (+-0.61) beyond seed. A half-point effect can't be ruled out: too few games.
- Champions look like any top-4 seed: experience 3.1 vs 3.0, height 77.6 in vs 77.6, best man's share 28% vs 29%, bench 30% vs 30%.

## 2. Which old team are they? SHIP as fun, labeled not a forecast
Nearest team-seasons on adjusted offense and defense (weight 3 each) and 14 styles: both sides' four factors, pace, threes taken and allowed, height,
experience, one-man-ness, each against its own season. The page skips the school's own past teams.
- **Test:** 639 tournament teams, 10 seasons, twins from earlier seasons only. Rating plus seed misses NCAA wins by 1.024; the twins' own wins 1.09 to 1.32;
  adding the twins' surprise to the rating makes it **worse** in all 9 versions (r with the team's own surprise -.03 to .05). It says nothing about March.
- **Feels right:** 2016-17 West Virginia = 2013-14 Louisville (press). 2025-26 Duke (Boozer) = 2022-23 Purdue (Edey). 2017-18 Virginia = 2024-25 Houston.
  2025-26 Arizona = 2014-15 Kentucky. 2018-19 Texas Tech = 2025-26 UConn and 2013-14 UConn.
- **Now:** Illinois = 2024-25 Florida (champion). Duke = 2009-10 Kentucky. Houston = 2025-26 Gonzaga. Kansas = 2024-25 Arizona. Florida = 2017-18 Wichita State.
- **How close, and for how long** (Dec 29): the nearest old team is usually 2.2 away. Illinois is the furthest in the country at 4.3. Above 3.2 (15 of 365 teams) the page says nobody is very close. On the 11 of 16 parts that can be rebuilt as of Dec 23, 11% of December's old teams were still there in April and 74% of teams kept none, so the page says the names change.
- **On a phone:** three team cards, "alike in: offensive boards, pace", "biggest difference: ...", how far they went, and one line: "For fun. We tested it: twins don't predict March."

## 3. Toughest places to play: SHIP
Points of home edge a school has over a neutral floor against an average visitor, all seasons at once with every opponent's rating that season, pulled toward the average.
Games expected within 15 points only (buy games flatter strong schools): 70,623 of 83,927.
- Average home court **3.1 points**. Real spread between schools: standard deviation **1.1** (likelihood peak 1.0 to 1.2), so roughly 1 to 5.
- **It lasts:** earlier seasons' edges carry into the next season at .92 (+-0.18) of their size, right sign in 12 of 12 seasons. One season alone is mostly noise
  (season to season r .08), so never rank a single year.
- **Top:** Colorado 5.7, Utah 5.3, South Dakota State 4.9, Arkansas 4.9, Stanford 4.8, New Mexico 4.7. Majors after that: Oklahoma, UCLA, Oregon, Texas Tech, Purdue, West Virginia, Indiana.
  Softest majors: Seton Hall, UConn, Miami (2.9), Michigan 3.0. Each is +-1.6, so only 9 of 349 are surely above average and 3 below: show tiers, not ranks.
  Duke is 3.3 (+-1.7), about average; only 79 of its home games were expected to be close.
- **Second calculation:** home minus away margin against the same conference opponents, no ratings, 18,385 pairs: r .79 with the list. The site model's own building edges: r .81.
- **Why:** altitude (17 schools) +1.0 (+-0.6); long trips (visitor from under 50 miles 0.6 below average, over 1,000 miles 1.1 above); better programs have bigger edges (r .58). Crowd size is not tracked.
- **It is shrinking:** 3.7 points in 2009-10, 3.0 in 2025-26, -0.30 a decade (+-0.24, covid year out). In conference games the home team's extra free throws fell from 2.5 to 1.8 a game.
- The live team ratings use 1.4% (about 2.0 points); the forecast uses 2.2% (3.2) and is right. Use the forecast's.
- **On a phone:** a school's number against the 3.1 average with its band and tier; one map; the 16-season line.
- **Starting from altitude and travel: tried Dec 29, left out** (`home5.py`). Every school's place is on file, so each could start from its altitude (+.6 for the 17 high ones) and its conference visitors' trips instead of the average. 12 seasons, each from earlier ones: squared miss cut by .021 to .027 more, on top of the .212
  the page's method gains, but not clearly: [-.008, .049] and [-.005, .057] over seasons, better in 8 or 9 of 12, worse in 3 of the first 4. The first try, with the weights learned in a step of their own, had looked clear (.023 [.006, .041]); learned in the same fit, as they should be, it is not.
- It is home against away, so a school that travels badly looks tougher at home.

## 4. Which conference is best? ARTICLE plus a small SHIP table
Average team, middle half, top four, and record against the other big conferences. (Averages checked with our own separate ratings: r .997.)
- **Now:** SEC best on average (20.4 vs Big 12 20.3, a tie), Big 12 best in the middle (21.6 vs 20.2), Big Ten best at the top (31.1 vs 30.5). The answer depends on the question: that is the page.
- Best league since 2009-10: SEC 2024-25 (21.7). The Big 12 led on average in 9 of the 15 finished seasons, the Big Ten 4, the SEC 2.
- **The gap broke open.** Big conferences minus everyone else: 17.4 to 19.9 points in all 13 tracked seasons through 2023-24, then **22.3, 22.7, 24.1**. Same schools as 2009-10, wherever they
  moved: 16.7 to 19.4, then 20.8, 21.7, 23.3. December against December, results only: 10.4 to 13.4, then 14.8, 15.5, 17.9. Big schools won 81 to 87% against the rest, now 89, 92, 93%.
- Sweet 16 teams from outside: 5, 5, 4, 2, 1, 1, 3, 2, 4, 3, 5, 2, then **0 and 0**. Top-25 teams from outside: 2 to 7 a year, now 1.
- It lines up with the portal years (1b); that is timing, not proof of cause.

## BUG on the live site: ages
67% of 2025-26 regulars and 66% of 2026-27's have an age ending in exactly .30 (19.3 freshman, 20.3 sophomore, 21.3 junior, 22.3 senior): a stand-in from class, not a birthdate
(1% before 2017-18, where most men have no age at all). Stars have real ages (Dybantsa 19.01, Lendeborg 23.34); Honor Huff 23.3 and Kenyon Giles 22.3 do not.
Player cards, and the forecast, which reads age, should treat x.30 as "not tracked".
