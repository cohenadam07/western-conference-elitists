# Contract tab — Module 3 report: salary history (Nov 25 2026)

Branch `contract-tab`, commit `e560723`. Builder: `pipeline/basketball/contracts/build_history.py` (about 1.5 s).
Checks: `check_bender_totals.py`, `taxcheck.py`, `test_cba` (52 tests pass).

## 1. The pulls

| source | what | outcome |
|---|---|---|
| ESPN contract records | 2,653 players active 1999-00 to 2025-26 | finished Nov 25 05:08: 0 unresolved, 2,130 with contract seasons. One 504 (Nov 24 05:25) before the retry rule; no 403 or 429. Parsed fields only (748 KB); no raw pages kept. |
| Basketball-Reference team pages | 2016-17 to 2025-26, 300 pages at 10 s | finished Nov 24 22:37: all 300 answered 200, 6,175 salary rows, no block. 1990-91 to 2015-16 skipped for good. |
| Patricia Bender | 1988-89 to 2015-16 (cached) | unchanged |

Caches on disk: `~/Basketball-Savant/cache_contracts` 568 MB (BR and Bender pages; outside the repo). In the repo:
`data/salaries_history.json` 9.0 MB, `team_payroll_history.json` 2.0 MB, `years_of_control.json.gz` 0.2 MB. Facts
and source links only.

## 2. Tags (19,153 player-season-team rows)

| era | two-source | rule-confirmed | reported | disputed | not available |
|---|---|---|---|---|---|
| 1984-85 to 1994-95 | 1 | 0 | 2,815 (100%) | 0 | 0 |
| 1995-96 to 2015-16 (ESPN + Bender) | 4,442 (43%) | 1,587 (15%) | 3,258 (32%) | 972 (9%): 598 quiet, 374 flag | 0 |
| 2016-17 to 2025-26 (ESPN + BR) | 3,467 (57%) | 532 (9%) | 1,387 (23%) | 398 (7%): 198 quiet, 200 flag | 294 (5%) |

The 294 not available are BR's $0 listings: 280 are two-way contracts (not in Team Salary) and 14 have no figure.
Before 1995-96 there is no independent second source, so everything stays "reported" (and BR's stars-only lists
for 1984-85 to 1987-88, 1989-90 and 1994-95 say "partial list").

## 3. By season

| season | two-source | rule-confirmed | reported | disputed | not available | players with a salary | missing | two-way, no figure | team-seasons complete |
|---|---|---|---|---|---|---|---|---|---|
| 1984-85 | 0 | 0 | 207 | 0 | 0 | 206/320 | 114 | 0 | 0 of 23 |
| 1985-86 | 0 | 0 | 296 | 0 | 0 | 287/325 | 38 | 0 | 2 of 23 |
| 1986-87 | 0 | 0 | 50 | 0 | 0 | 49/335 | 286 | 0 | 0 of 17 |
| 1987-88 | 0 | 0 | 303 | 0 | 0 | 296/332 | 36 | 0 | 5 of 23 |
| 1988-89 | 0 | 0 | 343 | 0 | 0 | 311/353 | 42 | 0 | 3 of 25 |
| 1989-90 | 0 | 0 | 42 | 0 | 0 | 42/381 | 339 | 0 | 0 of 16 |
| 1990-91 | 0 | 0 | 379 | 0 | 0 | 335/387 | 52 | 0 | 3 of 27 |
| 1991-92 | 0 | 0 | 387 | 0 | 0 | 341/386 | 45 | 0 | 4 of 27 |
| 1992-93 | 0 | 0 | 405 | 0 | 0 | 343/390 | 47 | 0 | 5 of 27 |
| 1993-94 | 1 | 0 | 393 | 0 | 0 | 329/403 | 74 | 0 | 0 of 27 |
| 1994-95 | 0 | 0 | 10 | 0 | 0 | 9/407 | 398 | 0 | 0 of 7 |
| 1995-96 | 6 | 46 | 409 | 0 | 0 | 390/429 | 39 | 0 | 8 of 29 |
| 1996-97 | 20 | 64 | 334 | 0 | 0 | 388/441 | 53 | 0 | 5 of 29 |
| 1997-98 | 30 | 72 | 348 | 2 | 0 | 399/439 | 40 | 0 | 8 of 29 |
| 1998-99 | 74 | 141 | 225 | 2 | 0 | 392/440 | 48 | 0 | 5 of 29 |
| 1999-00 | 148 | 141 | 244 | 3 | 0 | 426/439 | 13 | 0 | 15 of 29 |
| 2000-01 | 239 | 62 | 96 | 84 | 0 | 435/441 | 6 | 0 | 25 of 29 |
| 2001-02 | 309 | 17 | 61 | 74 | 0 | 424/440 | 16 | 0 | 16 of 29 |
| 2002-03 | 170 | 106 | 107 | 82 | 0 | 414/428 | 14 | 0 | 18 of 29 |
| 2003-04 | 95 | 147 | 161 | 62 | 0 | 419/442 | 23 | 0 | 13 of 29 |
| 2004-05 | 54 | 168 | 215 | 47 | 0 | 436/464 | 28 | 0 | 9 of 30 |
| 2005-06 | 317 | 33 | 82 | 66 | 0 | 445/458 | 13 | 0 | 18 of 30 |
| 2006-07 | 365 | 48 | 81 | 28 | 0 | 453/458 | 5 | 0 | 25 of 31 |
| 2007-08 | 321 | 40 | 80 | 54 | 0 | 447/451 | 4 | 0 | 26 of 31 |
| 2008-09 | 349 | 37 | 62 | 28 | 0 | 443/445 | 2 | 0 | 27 of 30 |
| 2009-10 | 271 | 43 | 76 | 87 | 0 | 436/442 | 6 | 0 | 25 of 30 |
| 2010-11 | 300 | 53 | 69 | 55 | 0 | 448/452 | 4 | 0 | 26 of 31 |
| 2011-12 | 267 | 73 | 103 | 49 | 0 | 468/478 | 10 | 0 | 20 of 31 |
| 2012-13 | 245 | 59 | 137 | 73 | 0 | 459/469 | 10 | 0 | 21 of 31 |
| 2013-14 | 277 | 70 | 149 | 53 | 0 | 478/482 | 4 | 0 | 26 of 30 |
| 2014-15 | 272 | 86 | 115 | 85 | 0 | 490/492 | 2 | 0 | 28 of 30 |
| 2015-16 | 313 | 81 | 104 | 38 | 0 | 471/476 | 5 | 0 | 25 of 30 |
| 2016-17 | 318 | 74 | 165 | 53 | 0 | 484/486 | 2 | 0 | 28 of 30 |
| 2017-18 | 199 | 120 | 218 | 42 | 72 | 483/540 | 1 | 56 | 29 of 30 |
| 2018-19 | 319 | 73 | 160 | 29 | 44 | 484/530 | 4 | 42 | 26 of 30 |
| 2019-20 | 302 | 62 | 146 | 52 | 52 | 480/529 | 4 | 45 | 26 of 30 |
| 2020-21 | 336 | 52 | 122 | 45 | 59 | 484/540 | 5 | 51 | 25 of 30 |
| 2021-22 | 327 | 68 | 230 | 55 | 67 | 562/605 | 2 | 41 | 28 of 30 |
| 2022-23 | 388 | 32 | 104 | 29 | 0 | 490/539 | 2 | 47 | 28 of 30 |
| 2023-24 | 421 | 21 | 94 | 28 | 0 | 499/572 | 4 | 69 | 26 of 30 |
| 2024-25 | 429 | 14 | 61 | 39 | 0 | 495/569 | 3 | 71 | 27 of 30 |
| 2025-26 | 428 | 16 | 87 | 26 | 0 | 502/582 | 1 | 79 | 29 of 30 |

"Missing" means Savant player-seasons with no salary from any source (two-way players with no figure counted
apart). A team-season is complete when every player who played for it has a salary on file that season (traded
players counted wherever their row is; two-way players with no figure left out).

## 4. Team-seasons (1,168)

- **Complete:** 683 in all. 272 of 300 from 2016-17, 389 of 626 for 1995-96 to 2015-16, 22 of 242 before.
- **Partial:** 485. 224 of them have 90% or more of the roster.
- **Tax:** 191 taxpaying team-seasons.
  - Team Salary is taken at each team's last regular-season game. 425 contracts are moved there by GM Savant's
    ledger, and 208 two-way contracts are excluded.
  - 297 tax-only adjustments for 0–1-year minimums.
- **Excluded salaries:** 42 amnestied and 2 career-ending (Bosh, 2017-18 and 2018-19) are paid but not counted.

## 5. Checks against independent figures

**Bender's printed team totals (599 team-seasons, 1988-89 to 2015-16):**

| | exact | within $1,000 | within $1M | over $5M |
|---|---|---|---|---|
| figures as used | 158 | 221 | 564 | 2 |
| Bender's own figure on every row she lists | 228 | 311 | 563 | 2 |

The two over $5M are both explained:
- **Denver 2011-12:** Wilson Chandler re-signed in March 2012, after Bender's 3/10/12 roster date.
- **Houston 2012-13:** Bender's total includes Scola's amnestied salary.

Exact matches are lower than before the full ESPN pull (254). The extra ESPN figures differ from Bender's:
- ESPN gives cap hits, Bender gives salaries;
- ESPN rounds early figures to $1,000 or $100 (now resolved to the exact figure);
- quiet disputes use ESPN's figure by rule.

**Reported tax bills (34 team-seasons, $M):**

| season | team | ours | reported |
|---|---|---|---|
| 2012-13 | Lakers / Heat / Nets / Knicks / Bulls / Celtics | 30.05 / 12.74 / 12.70 / 9.86 / 3.97 / 1.81 | 29.26 / 13.35 / 12.88 / 9.96 / 3.93 / 1.18 |
| 2012-13 | Clippers (false positive) | 0.13 | 0 |
| 2013-14 | Knicks / Heat / Lakers / Nets / Clippers | 34.31 / 14.43 / 7.88 / 90.08 / 0.97 | 36.3 / 14.4 / 8.9 / 90.57 / 1.3 |
| 2013-14 | Grizzlies (false positive) | 0.58 | 0 |
| 2016-17 | Cavaliers / Clippers | 24.65 / 3.75 | 24.8 / 3.6 |
| 2017-18 | Cavaliers / Warriors / Thunder / Wizards | 50.74 / 32.34 / 25.39 / 8.14 | 50.7 / 32.3 / 25.4 / 7.0 |
| 2017-18 | Clippers (false positive) | 1.85 | 0 |
| 2018-19 | Thunder / Warriors / Raptors / Blazers / Celtics | 61.31 / 46.49 / 21.38 / 14.11 / 3.72 | 61.6 / 51.5 / 21.4 / 15.1 / 3.9 |
| 2018-19 | Bucks, Grizzlies (false positives) | 2.92, 0.71 | 0 |
| 2021-22 | Warriors / Nets / Clippers / Bucks | 170.33 / 102.23 / 118.03 / 60.63 | 170.33 / 97.71 / 83.11 / 52.04 |
| 2023-24 | Warriors / Clippers / Suns | 181.48 / 132.03 / 68.16 | 176.9 / 142.4 / 68.2 |

Every reported taxpayer is found. The worst miss, the Clippers in 2021-22, is the repeater rate: our small 2017-18
and 2019-20 bills (the team $738,226 and $87,502 over the line) make them a repeater, which they were not. Sources
for each season are in `taxcheck.py`; most are end-of-season estimates (Hoops Rumors, ESPN's Bobby Marks), not the
league's audited figures.

## 6. Years of control

22,092 ledger events. The count is consecutive seasons with a salary on file for that team, starting with the event's
season, or the next one for an event after the regular season, such as draft night. Draft picks with control (2000-01
to 2021-22) have a median of 3 seasons. Options are marked only for current contracts: "option history not available
before 2026-27".

## 7. Fixed in this rebuild

1. BR's $0 two-way listings were tagged "reported" with no figure; now "not available", marked two-way.
2. Completeness counted two-way players and traded players as gaps: 2016-26 complete went from 14 to 272 of 300.
3. Fourteen Bender rows under variant names (Kanter/Freedom, J.J./Jose Juan Barea, Wes/Wesley Matthews, Schröder)
   double-counted beside ESPN; merged.
4. Two-source agreements show the figure matching a CBA rule, else the one given to the dollar.
5. The one-year-minimum rule was skipped whenever ESPN had a figure, even one that lost the dispute. Nazr Mohammed's
   $1,352,181 now counts at $854,389 (Bulls 2012-13: $4.47M to $3.97M against $3.93M reported).
6. Bosh: 2017 CBA Art. VII s.4(h), p.211, sourced to Hoops Rumors (Heat waive Bosh, July 2017). Miami's false
   $15.7M and $70.5M bills are gone.
7. Years of control for draft picks started a season early (draft night is in June).
8. ESPN files some 2018-19 salaries under 2017-18 (258 wrong-year filings caught in all); BR's figure is used.

## 8. Open items and decisions for Adam

1. **Quiet disputes (gaps under 15%).**
   - The Module 1 rule uses ESPN's figure.
   - Against reported tax bills, the other source's figure is closer in 15 team-seasons and ESPN's in 7 (12 the same),
     with total error $66M against $83M. In 2016-26 it removes the Clippers' 2017-18 false positive and brings the
     Bucks' 2021-22 bill to $52.46M (reported $52.04M).
   - Likely reason: ESPN's figure includes bonuses counted as likely at the start of the season, while the tax uses
     what was earned at season's end.
   - Proposal: use the team-level list's figure (Bender, then BR) for quiet disputes, keep both shown.
2. **Repeater status.** A false positive near the line can make a team a repeater. Proposal: decide repeater status
   from reported taxpayer lists where one exists (sourced per season), computed only where none does.
3. **Small false positives:** the Grizzlies in 2013-14 (prorated minimums) and 2018-19, the Bucks in 2018-19 and the
   Clippers in 2012-13. All are under $3M and within about $1M of the line.
4. **Name rows:** 313 Bender rows are still under a name with no Savant player, mostly dead money for players who
   never appeared.
5. **ESPN unplaced:** 158 figures are kept but not counted on a team (ESPN's record names his last team and matches
   none of his rows).
6. **Minimums:** 95 left as paid (no one-year signing on the ledger).
7. **Coverage gaps:** 1989-90 and 1994-95 have no Bender file and only BR's partial list (42 and 9 players).
   1979-80 to 1983-84 have no salaries.
