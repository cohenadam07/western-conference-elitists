# Freshman classes, recruits, the portal, most improved. Tested Dec 29, 2026. Season through Dec 23, 2026.

| # | Idea | Verdict |
|---|---|---|
| 1 | Re-rank the freshman class | **SHIP** |
| 2 | What a recruit is worth | **SHIP** the table, **ARTICLE** on freshmen since the portal opened |
| 3 | Who won the portal? | **SHIP** as a look back; **MYTH** that some schools are good at beating expectation |
| 4 | Most improved, for real | **SHIP** |

Two words used below. **Rating** = the site's player rating without its recruiting part: that part gives thin-sample recruits credit for their ranking (Quentin Coleman 1.55 of 12.7), which would
make a re-rank circular. **On pace for** = what his box line so far says he will rate at season's end, from a model fitted on earlier seasons only (past December ratings were never saved, so all
seasons are re-made the same way; .97 with the site's rating today; .91 with the final rating in past years). No ages are used or shown (bug B584).

## 1. Re-rank the freshman class: SHIP
**A fan asks:** "Which freshmen have actually been the best, and who was missed?"
**Definition.** Freshmen in their first season on file, ranked by Savant value (rating x possessions / 100), beside their recruiting rank. Past classes: at the end of year one, and by best college season on file.
**How well does the ranking order the top 100?** (1.00 perfect, 0 a coin flip) .45 with freshman value (95% interval .40 to .50; 1,128 men, 13 classes), .46 with freshman rating. Against their best college season only .24 (.16 to .30), classes to 2022-23.
Of the 25 best freshmen of a class, 43% were top-25 recruits, 10% ranked 51 to 100, 28% outside the top 100 or unranked.
**Test: December against the ranking** (fitted on earlier classes, graded on 2017-18 to 2025-26):

| Rank agreement | Recruiting rank | December re-rank | Both | Both less December (95%) |
|---|---|---|---|---|
| Season-end value, all freshmen (6,469) | .49 | .83 | .83 | -.003 to .001 |
| Season-end value, top-100 recruits (790) | .44 | .85 | .85 | -.011 to .001 |
| Games after Dec 23 only, top 100 | .40 | .71 | .71 | -.011 to .004 |
| Next season, men who stayed, all | .43 | .58 | **.60** | **.010 to .023** |
| Next season, men who stayed, top 100 | .18 | .54 | .51 | -.050 to .001 |
| Plays in the NBA (classes 2017 to 2021; .50 is a coin flip) | .84 | .87 | **.88** | **.012 to .029** |

- **Best blend:** for this season, December alone; the ranking adds nothing by Christmas. For next season: .82 x points added so far + .33 x ln(700 / recruiting rank) + 2.40, a small gain, all outside the top 100.
- Finds 18 of the season's 25 best freshmen; the recruiting ranking finds 11. Of a December top 25, 74% finish there.
- **Do slow starters come round?** Top-25 recruits outside the class top 75 at Christmas: 62 of 289. Two (3%) finished in the top 25, 11% in the top 50. **Yet half (51%) reached the NBA** (classes to 2021-22).
- **Do steals last?** Men outside the top 100 who were in the December top 25: 60% finished there, 84% in the top 50.
**Now (class rank, recruiting rank):** 1 Quentin Coleman, Illinois (18th) · 2 Caleb Holt, Arizona (2nd) · 3 Miles Sadler, West Virginia (19th) · 12th Tyran Stokes, Kansas (1st).
**Steals:** 4 Ryan Moesch, Syracuse (172nd) · 5 Ethan Brown, Illinois (206th) · 8 Michael Ruzic, LSU (unranked) · 9 Luigi Suigo, Villanova (unranked).
**Slow starts among the top 25:** Abdou Toure, Arkansas (14th, value -1.1) · Jaxon Richardson, Alabama (25th) · Anthony Thompson, Ohio State (9th) · Deron Rippey Jr., Duke (13th) · JJ Andrews, Arkansas (17th).
**Last year's biggest find:** Keaton Wagler, recruited 263rd, 2nd in the class by value.
**Limits.** Next-season rows leave out men who went pro. Box score only (no team, no opponent, no rating) says the same: .68 against .40 for the top 100. Classes of 2011 and 2012 are missing. Value counts minutes, so a good
reserve sits low (Cameron Williams, Duke, 8.1 rating, 70th). "Freshman" is the listed class; some foreign rookies are older.
**On a phone:** one list, two numbers a man: "4 now, was 172". Arrows up and down, tabs for Steals and Slow starts, a season picker. `freshmen.json` (146 KB, 14 classes).

## 2. What a recruit is worth: SHIP
**A fan asks:** "We just signed the No. 40 recruit. What do we have?"
**Definition.** Freshman columns: classes 2021-22 to 2025-26. Career columns: classes 2013-14 to 2021-22, through today. All-league level = a season among the 15 best ratings in the ACC, Big East, Big Ten, Big 12, SEC or old Pac-12 with
40% of the minutes. Rating shown as middle man (8 of 10 fall in the range), men with 200+ minutes.

| Rank | Starts half his team's games | Under 200 minutes | Freshman rating | All-league level, ever | Plays in the NBA | 1,000+ NBA minutes |
|---|---|---|---|---|---|---|
| 1-10 | 78% (64 to 88) | 0% | 5.5 (0.1 to 8.9) | 53% (42 to 65) | 95% (87 to 98) | 73% |
| 11-25 | 56% (44 to 67) | 4% | 3.1 (-0.3 to 6.7) | 39% (31 to 48) | 74% (66 to 81) | 53% |
| 26-50 | 27% (19 to 36) | 21% | 1.0 (-2.0 to 5.4) | 33% (27 to 40) | 46% (40 to 53) | 21% |
| 51-100 | 18% (13 to 24) | 37% | 0.5 (-2.3 to 3.6) | 22% (18 to 27) | 28% (24 to 33) | 15% |
| 101+ (any school) | 15% (13 to 18) | 43% | -1.2 (-4.1 to 2.6) | 8% (7 to 9) | 9% (8 to 10) | 4% |
| Unranked, top-league school | 5% (3 to 8) | 79% | 0.0 (-2.7 to 3.3; 62 men) | 4% (3 to 6) | 3% (2 to 4) | 2% |

Group sizes: freshman columns 45, 72, 111, 216, 814, 294; career columns 73, 119, 207, 367, 2,397, 565. **The steep drop is after 25, not after 100.**
**Has a top-100 freshman lost value since the portal opened (2021-22)?** In playing time yes, in quality not proven.

| Top-100 freshmen | 2013-14 to 2020-21 | 2021-22 to 2025-26 | Change (95%) |
|---|---|---|---|
| Share of his team's minutes | 45% | 39% | -2 to -11 points |
| Started half the games | 43% | 32% | -3 to -19 |
| Same, share of minutes, ranked 1-25 | 58% | 56% | -8 to +4: not settled |
| Same, ranked 26-100 | 41% | 33% | -3 to -13 |
| Rating | 2.3 | 1.9 | -1.1 to +0.4: not settled |

- **The stars still play; the 26th to 100th man lost a fifth of his minutes.**
- The drop began in 2020-21, was worst in 2021-22 to 2024-25, and a third to a half of it is back: at Christmas 46% on average before 2020, 37% in 2023 and 2024, 41% last season, 40% now. Transfers' share of top-league minutes kept climbing all along (8% in 2013-14, 29% in
  2021-22, 46% last season, 49% now). Men listed as graduate students held 22 to 27% in 2021-22 to 2024-25 and 12% last season. So the extra covid year fits the dip better than the portal does. That is a pattern in time, not proof.
- **After year one** a top-100 freshman now transfers 29% of the time, against 6% before; 14% go to the NBA, against 9%.
**Names, 26th to 50th:** Marcis Ponder, Florida State (45th) has 48% of the minutes; Davion Thompson, Arkansas (50th) 73%. For the top line: Caleb Holt (2nd) 73%. For the long shots: Ryan Moesch (172nd), Ethan Brown (206th).
**Limits.** Only recruits who played D1 (some go pro elsewhere or are hurt). The ranking source tied 83 to 93 of each top 100 to a player, 98 this season; the rest are missing or sit in "unranked". Ranks past about 300 were only given in some years.
Career numbers for 2021-22 can still rise.
**On a phone:** type a rank or a name, get one card: "Ranked 26 to 50: 27 of 100 start as freshmen, 33 become all-league players, 46 play in the NBA." `recruit_worth.json` (9 KB).

## 3. Who won the portal? SHIP as a look back
**A fan asks:** "Whose transfers have delivered?"
**Definition.** Each man's published player rating x his share of the minutes. Over a roster these add up to the team's own rating (.99 agreement, slope 1.00), so the unit is points per 100 of team rating. **Expected** = the translator's lines fitted to this product on moves of earlier summers.
**Test (7,494 moves, 2017-18 to 2025-26):** average miss .92 against 1.04 for "same as at his old school" and .99 for that pulled to the mean; agreement .66 against .60. By school: December ranking against season's end .93, 7 of the top 10 hold.
The gain in season is where he should finish (what he has done counts .86, the spring forecast .26) less the forecast: December's ten biggest gains averaged 4.6 and finished at 5.0.
**Does beating expectation repeat for a school?** **No: .01 (95% -.05 to .07; 1,324 pairs of classes);** by ranks -.01, inside what shuffled schools give (-.06 to .05). Classes of 3+ men since 2021-22: .05 (-.04 to .14). What a class adds in total does repeat (.59): strong schools get strong men.
**Men lost:** how they beat expectation elsewhere repeats at .09 (.04 to .15). Real but next to nothing.
**Most added so far (points; expected in spring):** Indiana 25.9 (10.5) · LSU 18.9 (12.7) · Texas Tech 17.7 (12.1) · Cincinnati 17.4 (20.0) · Louisville 17.4 (18.5) · Pittsburgh 17.1 (7.7).
**Biggest gain over expectation, on pace:** Indiana +9.2, Pittsburgh +7.4, Northern Illinois +7.2, San Diego State +6.9, Tennessee Tech +6.6. Indiana's come from Aiden Sherrell, Darren Harris (23% of Duke's minutes, now 72%), Jaeden Mustaf, Markus Burton. **Best classes since 2021-22:** Michigan 2025-26 +27.9 added, +15.0 over expected; Wake Forest 2023-24 +10.5 over.
**Most lost:** men who left Kentucky add 21.8 points elsewhere, North Carolina 19.2, Northwestern 17.6 (Jayden Reid alone 7.9 for Memphis).
**Limits.** Only men from another D1 school who have played for the new one: no junior college men, none hurt all year. The rating gives men on good teams some team credit. Say on the page: "Beating expectation has not carried over from one class to the next."
**On a phone:** his school, three bars (at their old schools, expected, delivered), then each man; a switch for "men we lost". `portal_classes.json` (333 KB for six seasons; men listed for 2026-27 only).

## 4. Most improved, for real: SHIP
**A fan asks:** "Who made the leap, and not just the leap in minutes?"
**Definition.** 300+ minutes last season and 40% of the minutes now (1,302 men). Gain = rating he is on pace for less what men with his rating, minutes, class, size, team and move came back with in earlier seasons.
**Does it reward bench men?** 22% of its top 25s were under 40% of the minutes the year before (17% of everyone eligible); the points-per-game list has 46%.
**Is it real?** The season after, the top 25s still had **63% (56 to 70)** of the gain over expectation (200 men who came back).
**Does December's list stand?** Top 25 at Christmas, 2017-18 to 2025-26: **8 of 25 are in the final top 25, 17 in the top 100 of about 1,380.** The average gain goes from 4.6 to 3.7. In games after Dec 23 alone it is 2.7 (2.5 to 3.0), and 92% are above expectation. The biggest jumps in points per
game keep 1.3, and 3 of 25 stay on the list. So: sound as a group, order loose. Call it "most improved so far".
**Round five (Dec 29): the gain shown is cooled.** Part of a gain so far is luck, and the page printed all of it. Now it prints a + b x gain, learned at each date on earlier seasons (December .04 + .78 x). Every regular, 2017-18 to 2025-26, average miss of the gain he ended on, and the top 25's gain said and real:
| As of | Miss, before and now | Better by | Said before | Said now | Was |
|---|---|---|---|---|---|
| Dec 23 | 1.115, 1.069 | .046 [.036, .059] | 4.6 | 3.7 | 3.7 |
| Jan 20 | .883, .860 | .023 [.014, .031] | 4.8 | 4.2 | 4.2 |
| Feb 20 | .629, .623 | .007 [.003, .010] | 5.0 | 4.7 | 4.6 |
| Season's end | .467, .464 | .003 [.001, .006] | 5.1 | 5.0 | 4.9 |
The order of the list does not change. The list leans on rising teams: the top 25's teams were 6.8 points better than the year before (everyone's: .4), and ten points of team rise goes with about 1 of gain.
**Second way:** each man against his 60 nearest men of earlier seasons: .94 agreement, 18 of 25 names shared.
**Now (rating last season, expected, on pace for; site rating without recruiting today):** Max Weisbrod, Northern Illinois 0.8, -0.5, 6.2 (7.8) · Baye Ndongo, Pittsburgh 3.1, 3.8, 8.9 (8.4) · Jayden Reid, Memphis 3.2, 2.1, 6.9 (9.1) · Brady Koehler, Notre Dame 0.8, 2.2, 6.5 (7.7) · Motiejus Krivas, Arizona 10.2, 10.2, 14.4 (15.0) ·
Mercy Miller, Houston 2.2, 3.9, 7.9 (8.4). **Past lists:** Tyler Tanner, Vanderbilt 2025-26 (+6.5); Thomas Haugh, Florida 2024-25 (+7.2).
**Limits.** The rating holds some team credit, so a rising team helps a little; taking it out changes the kept share by .02. Low-league names are many: offer a league filter.
**On a phone:** name, a dot for last season, a tick for expected, a dot for now. `most_improved.json` (21 KB; top 100 now, top 25 for past seasons).

## Second calculations
Savant value against the page's own code: 14,155 player-seasons, none off by more than a rounding step. Starts and NBA columns recounted from the Data Room tables: same whole numbers in the four top-100 bands. All-league recounted with the published rating, which does credit recruiting: 1-10 55%, 11-25 45%, 26-50 35%, 51-100 24%, 101+ 8% (a little higher, same shape).
Freshman minutes from game lines: 18.1 a team game before, 15.5 after.
**Run:** `python3 make.py` (about 12 minutes). It uses the round-one code in `../future` and `../translate` and their working files in /tmp/w. The JSON files need a nightly rebuild to stay current.
