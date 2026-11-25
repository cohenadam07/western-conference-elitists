# Contract tab — Module 4: verification report (Nov 25 2026)

Branch `contract-tab`. The checks are `pipeline/basketball/contracts/module4.py` (writes `out/module4.json`), `taxcheck.py`
and `check_bender_totals.py`. Every rule cited is read from the CBA text (`test_cba`: 52 tests pass). Nothing reaches
the page until you approve this report.

## Your decisions, applied

1. **Finished seasons, and every tax bill, use the team-level figure.** That is Bender's list, or Basketball-Reference's
   from 2016-17, because the tax counts what was earned by season's end.
   - The 2026-27 season uses ESPN's cap hit for the cap and aprons. Basketball-Reference's figure is kept as
     `tax_figure` where the two disagree.
   - Every row says which figure its number is (`figure_basis`), and both figures stay shown.
   - **One exception, from your "calculate what the rules fix" rule:** where one figure is exactly the rookie scale and
     the other isn't, the scale figure wins (44 rows). The 2011 draft class is the case: ESPN's figures are 120% of the
     2011 CBA's Exhibit B (Kyrie Irving 2012-13: $5,375,760), while Bender's carry the old scale's raises
     ($5,530,080). I limited the exception to the rookie scale because it is the only amount the CBA fixes in every
     year of a deal. A maximum fixes only the first year: ESPN's $54,126,450 for Karl-Anthony Towns in 2025-26 is 35% of
     that season's cap, while Basketball-Reference's $53,142,264 is his 2024-25 salary plus 8%. Say if you'd rather drop
     the exception.
2. **Repeater status comes from the reported taxpayer lists.** They are in `data/reported_taxpayers.json`: 14 seasons
   from 2011-12 to 2025-26, each with its source, and the stated repeater payers for 2021-22 to 2025-26.
   - 2020-21 and earlier seasons are computed, and marked "computed".
   - This removed the Clippers' false repeater rate. Their 2021-22 bill went from $118.0M to about $83M.
3. **Hand checks.** The 19 disputed 2026-27 contracts are in `~/Basketball-Savant/contracts_work/hand_check_2026-27.html`,
   with Spotrac and BR links and the evidence the rule checks found (below). Your answers go in `data/hand_checks.json`
   and are tagged `hand_checked`, naming the reference.

## 1. Tags

| tag | meaning |
|---|---|
| `cba` | set by the CBA with no negotiation: two-way pay (99 rows in 2026-27) |
| `rule_confirmed` | one source, equal to the dollar to a CBA amount for his case (rookie scale at 80/100/120%, a minimum, a one-year minimum's counted amount, a full exception) |
| `two_source` | two independent sources within $1,000; shown to the dollar |
| `rule_supported` | 2026-27 disputes where the CBA rule checks (raise limits, reported hard caps) support one figure: Basketball-Reference's is used, with the evidence on the row (12; approved Nov 25) |
| `hand_checked` | your check against a named reference (7 contracts, 8 rows; Nov 25) |
| `reported` | one source |
| `disputed` | the sources differ: quiet under 15% (footnote), flag at 15% or more (visible); both numbers kept with their sources |
| `not_available` | no source has a figure (BR's $0 two-way listings) |

**How independence was judged:**
- **ESPN** is its own contract database. Its history gives cap hits, with bonuses counted as likely, filed by
  contract year and under the player's last team.
- **Bender's lists** (1988-89 to 2015-16) are her own team-by-team compilation, dated per file.
- **Basketball-Reference's team salary tables** before 2016-17 are Bender's figures (Module 0 found them identical),
  so they never count as a second source in those years. From 2016-17 they are BR's own.
- **Evidence the pairs are independent:** they disagree in systematic, explainable ways. ESPN rounds early figures and
  files some 2018-19 salaries under 2017-18; Bender used the old rookie scale for the 2011 class. Two copies of one
  source wouldn't differ like that.

| era | rows | two-source | rule-confirmed / cba | reported | disputed (quiet / flag) | not available |
|---|---|---|---|---|---|---|
| 1984-85 to 1994-95 | 2,816 | 1 | 0 | 2,815 | 0 | 0 |
| 1995-96 to 2015-16 | 10,259 | 4,442 (43%) | 1,587 (15%) | 3,258 (32%) | 598 / 374 | 0 |
| 2016-17 to 2025-26 | 6,078 | 3,467 (57%) | 543 (9%) | 1,376 (23%) | 198 / 200 | 294 |
| 2026-27 | 568 | 272 (48%) | 105 + 99 cba | 70 | 10 / 9 | 3 |
| 2027-28 on (one source until ESPN carries them) | 660 | 0 | 208 (32%) | 452 | 0 | 0 |

By season:

| season | cba | rule confirmed | two source | hand checked | reported | disputed quiet | disputed flag | not available | total |
|---|---|---|---|---|---|---|---|---|---|
| 1984-85 | 0 | 0 | 0 | 0 | 207 | 0 | 0 | 0 | 207 |
| 1985-86 | 0 | 0 | 0 | 0 | 296 | 0 | 0 | 0 | 296 |
| 1986-87 | 0 | 0 | 0 | 0 | 50 | 0 | 0 | 0 | 50 |
| 1987-88 | 0 | 0 | 0 | 0 | 303 | 0 | 0 | 0 | 303 |
| 1988-89 | 0 | 0 | 0 | 0 | 343 | 0 | 0 | 0 | 343 |
| 1989-90 | 0 | 0 | 0 | 0 | 42 | 0 | 0 | 0 | 42 |
| 1990-91 | 0 | 0 | 0 | 0 | 379 | 0 | 0 | 0 | 379 |
| 1991-92 | 0 | 0 | 0 | 0 | 387 | 0 | 0 | 0 | 387 |
| 1992-93 | 0 | 0 | 0 | 0 | 405 | 0 | 0 | 0 | 405 |
| 1993-94 | 0 | 0 | 1 | 0 | 393 | 0 | 0 | 0 | 394 |
| 1994-95 | 0 | 0 | 0 | 0 | 10 | 0 | 0 | 0 | 10 |
| 1995-96 | 0 | 46 | 6 | 0 | 409 | 0 | 0 | 0 | 461 |
| 1996-97 | 0 | 64 | 20 | 0 | 334 | 0 | 0 | 0 | 418 |
| 1997-98 | 0 | 72 | 30 | 0 | 348 | 2 | 0 | 0 | 452 |
| 1998-99 | 0 | 141 | 74 | 0 | 225 | 1 | 1 | 0 | 442 |
| 1999-00 | 0 | 141 | 148 | 0 | 244 | 1 | 2 | 0 | 536 |
| 2000-01 | 0 | 62 | 239 | 0 | 96 | 66 | 18 | 0 | 481 |
| 2001-02 | 0 | 17 | 309 | 0 | 61 | 44 | 30 | 0 | 461 |
| 2002-03 | 0 | 106 | 170 | 0 | 107 | 49 | 33 | 0 | 465 |
| 2003-04 | 0 | 147 | 95 | 0 | 161 | 31 | 31 | 0 | 465 |
| 2004-05 | 0 | 168 | 54 | 0 | 215 | 23 | 24 | 0 | 484 |
| 2005-06 | 0 | 33 | 317 | 0 | 82 | 58 | 8 | 0 | 498 |
| 2006-07 | 0 | 48 | 365 | 0 | 81 | 10 | 18 | 0 | 522 |
| 2007-08 | 0 | 40 | 321 | 0 | 80 | 34 | 20 | 0 | 495 |
| 2008-09 | 0 | 37 | 349 | 0 | 62 | 8 | 20 | 0 | 476 |
| 2009-10 | 0 | 43 | 271 | 0 | 76 | 58 | 29 | 0 | 477 |
| 2010-11 | 0 | 53 | 300 | 0 | 69 | 34 | 21 | 0 | 477 |
| 2011-12 | 0 | 73 | 267 | 0 | 103 | 28 | 21 | 0 | 492 |
| 2012-13 | 0 | 59 | 245 | 0 | 137 | 41 | 32 | 0 | 514 |
| 2013-14 | 0 | 70 | 277 | 0 | 149 | 38 | 15 | 0 | 549 |
| 2014-15 | 0 | 86 | 272 | 0 | 115 | 51 | 34 | 0 | 558 |
| 2015-16 | 0 | 81 | 313 | 0 | 104 | 21 | 17 | 0 | 536 |
| 2016-17 | 0 | 74 | 318 | 0 | 165 | 18 | 35 | 0 | 610 |
| 2017-18 | 0 | 120 | 199 | 0 | 218 | 14 | 28 | 72 | 651 |
| 2018-19 | 0 | 73 | 319 | 0 | 160 | 16 | 13 | 44 | 625 |
| 2019-20 | 0 | 66 | 302 | 0 | 142 | 32 | 20 | 52 | 614 |
| 2020-21 | 0 | 59 | 336 | 0 | 115 | 19 | 26 | 59 | 614 |
| 2021-22 | 0 | 68 | 327 | 0 | 230 | 33 | 22 | 67 | 747 |
| 2022-23 | 0 | 32 | 388 | 0 | 104 | 12 | 17 | 0 | 553 |
| 2023-24 | 0 | 21 | 421 | 0 | 94 | 17 | 11 | 0 | 564 |
| 2024-25 | 0 | 14 | 429 | 0 | 61 | 20 | 19 | 0 | 543 |
| 2025-26 | 0 | 16 | 428 | 0 | 87 | 17 | 9 | 0 | 557 |
| 2026-27 | 99 | 105 | 272 | 0 | 70 | 10 | 9 | 3 | 568 |
| 2027-28 | 0 | 117 | 0 | 0 | 214 | 0 | 0 | 0 | 331 |
| 2028-29 | 0 | 63 | 0 | 0 | 136 | 0 | 0 | 0 | 199 |
| 2029-30 | 0 | 28 | 0 | 0 | 74 | 0 | 0 | 0 | 102 |
| 2030-31 | 0 | 0 | 0 | 0 | 21 | 0 | 0 | 0 | 21 |
| 2031-32 | 0 | 0 | 0 | 0 | 7 | 0 | 0 | 0 | 7 |

## 2. Rule checks (each is a data error until explained)

**Maximum salary** (`maximum_salary`) is checked on a contract's first season only, since later seasons rise by the
raise rule. The limit is the greater of the tier amount and 105% of the prior salary. One case:
- **Joel Embiid, PHI 2026-27:** $58,100,000 from both sources, against a limit of $57,985,752 ($114,248 over).
  **Open.** Probably the prior-salary basis for an extension signed in 2024; needs a source.

**Rookie scale** (`rookie_scale`, 80–120% of the scale amount for his pick, contract years 1–3): 2,756 checked,
103 outside. 77 of the 103 are explained:
- **46 stashes:** signed after his draft season, so checked against that season's scale.
- **16 at the minimum floor:** the scale amount is below the minimum, so it is raised to the minimum
  (`rookie_minimum_floor_2017`, 2017 CBA Art. VIII s.1(d), p.293). The 2023 version wasn't found in the text, so seasons
  from 2023-24 are marked "not yet located".
- **14 free-agent signings:** signed as a free agent after the draft, so not on a scale deal (Travis Knight).
- **1 partial-season amount.**

**26 open:**
- **15 are the 2011 class with only Bender's figure, or both figures off scale.** Kemba Walker, Jimmy Butler, Kenneth
  Faried, Nikola Vučević and Tobias Harris are among them. All are about 2.9% above the 2011 CBA's scale (the old
  scale's raises). These should be "disputed" against the rule rather than "reported"; I'd rather fix them by your
  rule than compute a figure.
- **11 older cases** (1997-98 to 2011-12), for example:
  - Adonal Foyle 1997-98: $1,495,000, against a maximum of $1,478,880.
  - Jay Williams 2004-05: $1,550,551, under 80% of his scale.
  - Pavel Podkolzin 2006-07: $600,000.

  Each needs a look.

The scale table was also wrong for one draft class. The 2017 CBA's Art. VIII s.4 (p.292) gives the 2018 class's years
2–3 the +45% increase, not +30%. Fixed: Trae Young's $6,273,000 in 2019-20 is now exactly 120% of the scale.
I also checked whether our salaries include the 2017 CBA's "Rookie Scale Conforming Increases" (+15/30/45% for
rookie deals signed before 2017). The CBA excludes them from Salary and Team Salary, and both sources report Salary
without them (Karl-Anthony Towns 2017-18: exactly 120% of scale). No change needed.

**Raises** (`raises_2017`, p.215; `raises`, 2023 CBA p.250): a year-to-year change may be at most 5% of the first
year's salary, or 8% with Bird rights. Coverage:
- 145 current contracts signed from July 2017 checked.
- 39 not checkable: the first-year salary with that team isn't on file, usually because the player was traded since.
- Rookie-scale, minimum and two-way deals are excluded (their own scales set them).

17 steps were over 8%; 15 are explained:
- **13 are 2026-27 disputes where ESPN's figure breaks the rule and Basketball-Reference's fits every later season**
  (this evidence is on your checklist).
- **2 are deals stepping onto the minimum scale.**

**Open:**
- **Donovan Mitchell, CLE:** his 3-year extension's seasons on file don't line up with its length. Its 2027-28 season
  is probably missing from Module 2.

**Contract length** (`extension_length`): no contract exceeds its limit.

## 3. Team reconciliation

**2026-27 against reported status.** The source is Hoops Rumors' hard-cap list, updated through the league year.
- **Hard caps:** 21 teams are hard-capped at the first apron and 4 at the second. Every one is under its hard cap on
  our Team Salary except Cleveland.
- **Cleveland:** $220.6M on ESPN's cap hits, $11.6M over a hard cap it can't exceed. On the team-level figures it is
  $208.97M, just under. The difference is almost all James Harden (ESPN $42.3M, BR $30.6M); BR's figure also fits his
  raise rule. This points to ESPN being wrong; your hand check decides it.
- **Tax:** the teams reported to project substantial tax bills (OKC, NYK, ORL) are all over the tax line on our numbers.

| team | Team Salary (ESPN cap hits) | line | reported hard cap |
|---|---|---|---|
| ATL | $198.50M | over the cap | first apron |
| BKN | $154.54M | under the cap | none |
| BOS | $198.72M | over the cap | first apron |
| CHA | $170.58M | over the cap | first apron |
| CHI | $166.44M | over the cap | first apron |
| CLE | $220.64M | over the first apron | first apron |
| DAL | $187.99M | over the cap | first apron |
| DEN | $219.14M | over the first apron | none |
| DET | $192.72M | over the cap | first apron |
| GSW | $218.91M | over the first apron | second apron |
| HOU | $200.41M | over the cap | second apron |
| IND | $206.30M | over the tax | first apron |
| LAC | $184.43M | over the cap | first apron |
| LAL | $201.03M | over the tax | first apron |
| MEM | $161.08M | under the cap | first apron |
| MIA | $206.64M | over the tax | first apron |
| MIL | $191.36M | over the cap | first apron |
| MIN | $215.33M | over the first apron | second apron |
| NOP | $196.56M | over the cap | first apron |
| NYK | $220.40M | over the first apron | none |
| OKC | $225.58M | over the second apron | none |
| ORL | $222.18M | over the second apron | none |
| PHI | $206.64M | over the tax | first apron |
| PHX | $213.78M | over the first apron | second apron |
| POR | $194.86M | over the cap | first apron |
| SAC | $193.82M | over the cap | first apron |
| SAS | $185.24M | over the cap | first apron |
| TOR | $201.19M | over the tax | first apron |
| UTA | $179.41M | over the cap | first apron |
| WAS | $194.46M | over the cap | first apron |

**Past seasons against reported taxpayers and bills** (14 seasons, 2011-12 to 2025-26):
- **Taxpayers:** 85 reported, 83 found, 2 missed, 15 false positives.
- **Bills:** 52 published. 22 are within 2% (or $0.15M) and 36 within 10%; total error $68.1M.
- **Before 2011-12:** checked against Bender's printed team totals only. 579 of 599 are within $1M. Three are over
  $5M, all explained:
  - Phoenix 2011-12: Carter's guarantee.
  - Denver 2011-12: Chandler signed after her roster date.
  - Houston 2012-13: her total counts an amnestied salary.

Every mismatch (ours against reported, $M):

| season | team | kind | ours | reported | our margin over the line |
|---|---|---|---|---|---|
| 2011-12 | BOS | bill off by more than 10% | 8.50 | 7.37 | 8.50 |
| 2011-12 | DAL | bill off by more than 10% | 6.28 | 2.74 | 6.28 |
| 2011-12 | DET | false positive | 0.32 | not a taxpayer | 0.32 |
| 2011-12 | LAL | bill off by more than 10% | 15.36 | 12.56 | 15.36 |
| 2011-12 | SAS | bill off by more than 10% | 3.10 | 2.51 | 3.10 |
| 2012-13 | BOS | bill off by more than 10% | 1.81 | 1.18 | 1.81 |
| 2013-14 | LAC | bill off by more than 10% | 1.00 | 1.33 | 0.67 |
| 2013-14 | LAL | bill off by more than 10% | 7.88 | 8.96 | 5.22 |
| 2013-14 | MEM | false positive | 0.58 | not a taxpayer | 0.38 |
| 2014-15 | LAC | bill off by more than 10% | 11.67 | 4.80 | 7.39 |
| 2014-15 | OKC | bill off by more than 10% | 3.56 | 2.80 | 2.38 |
| 2014-15 | TOR | false positive | 5.87 | not a taxpayer | 3.91 |
| 2015-16 | BKN | false positive | 8.83 | not a taxpayer | 3.53 |
| 2015-16 | CHI | bill off by more than 10% | 3.70 | 4.20 | 2.47 |
| 2015-16 | DET | false positive | 2.94 | not a taxpayer | 1.96 |
| 2015-16 | GSW | bill off by more than 10% | 17.63 | 14.80 | 10.55 |
| 2015-16 | HOU | bill off by more than 10% | 1.42 | 4.90 | 0.94 |
| 2015-16 | SAS | bill off by more than 10% | 3.01 | 4.90 | 2.01 |
| 2018-19 | MEM | false positive | 0.72 | not a taxpayer | 0.48 |
| 2018-19 | MIL | false positive | 2.92 | not a taxpayer | 1.95 |
| 2019-20 | LAC | false positive | 0.11 | not a taxpayer | 0.09 |
| 2019-20 | MIA | false negative | 0.00 | 2.46 | -0.20 |
| 2019-20 | MIL | false positive | 2.09 | not a taxpayer | 1.63 |
| 2019-20 | MIN | false negative | 0.00 | 0.50 | -0.98 |
| 2019-20 | OKC | bill off by more than 10% | 1.34 | 2.10 | 0.63 |
| 2019-20 | ORL | false positive | 0.33 | not a taxpayer | 0.26 |
| 2019-20 | POR | bill off by more than 10% | 6.08 | 5.08 | 4.75 |
| 2021-22 | PHI | bill off by more than 10% | 17.06 | 13.88 | 10.32 |
| 2023-24 | CHI | false positive | 2.84 | not a taxpayer | 1.90 |
| 2024-25 | WAS | false positive | 1.17 | not a taxpayer | 0.78 |
| 2025-26 | BOS | false positive | 1.36 | not a taxpayer | 1.36 |
| 2025-26 | IND | false positive | 0.80 | not a taxpayer | 0.80 |
| 2025-26 | PHI | false positive | 1.34 | not a taxpayer | 1.34 |

What explains them:
- **Near the line:** 15 of the 17 false positives and misses are within $2M of the tax line; only Toronto 2014-15 and
  Brooklyn 2015-16 are further out. A few hundred thousand
  dollars of bonus, a prorated minimum or a 10-day contract decides them.
- **2011-12 runs high for 4 of 6 taxpayers:** Lakers +$2.8M, Dallas +$3.5M, Boston +$1.1M, San Antonio +$0.6M.
  Atlanta is within $35,665. Phoenix's false $9.6M bill was Vince Carter's partly guaranteed contract, now
  fixed and sourced; the Dallas gap is unexplained.
- **2019-20:** reported bills are as charged after the league charged 85.4% of the CBA penalty for the revenue
  shortfall. The check applies that share.
- **The other big gaps:** Clippers 2014-15 ($11.7M against $4.8M), Warriors 2015-16 ($17.6M against $14.8M) and 76ers
  2021-22 ($17.1M against $13.9M). The 2014-15 to 2018-19 bills are rounded to $0.1M, and 2018-19's are end-of-season
  estimates. These three are the first to itemise.

**Verdict on tax:** show our computed bill labelled as computed from the CBA, with the reported bill beside it wherever
one is published.

## 4. Hard cases, in full

1. **Stretched contract: JaVale McGee, DAL**
   - Signed July 9, 2022 (3 years, $17M), waived and stretched Aug 29, 2023.
   - Dead money: $2,208,856 a season in 2026-27 and 2027-28 (Basketball-Reference, "reported"), $4,417,712 left.
   - The stretch is now kept on the waiver event (3 stretched contracts in 2026-27).
2. **Buyout: Klay Thompson, DAL**
   - Signed July 6, 2024 (3 years, $50M), traded the same day, waived with a buyout Aug 21, 2026.
   - Dead money: $7,660,317 in 2026-27 (BR, "reported"). Now marked `buyout` (1 in 2026-27).
3. **Sign-and-trade: Nickeil Alexander-Walker, ATL**
   - Signed July 6, 2025 (4 years, $62M) via sign-and-trade.
   - 2026-27 $14,403,710 (two-source); 2027-28 $15,161,800; 2028-29 $15,919,890 with a player option.
4. **Mid-season trade: Stephon Marbury, 2003-04**
   - Listed under Phoenix in Bender's file dated 1/1/04: $13,500,000, two-source.
   - GM Savant's ledger moves the contract to the Knicks for Team Salary at their last game (traded Jan 5, 2004).
5. **Two-way converted to a standard deal: Pete Nance, MIL**
   - Converted Oct 19, 2026: $2,537,526, rule-confirmed as that season's minimum.
   - How signed: minimum exception, inferred because the amount matches it to the dollar.
6. **Contract with a trade bonus: not available.** No source we use records trade bonuses; I searched all 30 cached
   BR team pages and ESPN's records. The tab will say "not available", and the trade-bonus rule (Art. VII s.3(c)) stays
   unused until there's a sourced figure.
7. **Minimum deal where pay and cap hit differ: Nazr Mohammed, CHI 2012-13**
   - Paid $1,352,181 (Bender); counts $854,389 (`minimum_cap_hit_2011`).
   - Evidence: GM Savant's ledger shows a one-year free-agent signing on July 27, 2012.
   - ESPN's $884,293 is the next season's figure, and is flagged.
8. **Extension that hasn't started: Shai Gilgeous-Alexander, OKC**
   - 2026-27 $40,806,150 (two-source) is the last year of his 2021 extension.
   - The new extension starts in 2027-28: $61,005,000, then $65,885,400, $70,765,800 and $75,646,200 (BR, "reported").
   - Hoops Rumors' extension tracker confirms the 2027-28 start; its total is a projection, so not compared.

## 5. Hand audit (40 at random)

Picked with a fixed seed across eras: 5, 8, 9, 10 and 8 per era. With links:
`~/Basketball-Savant/contracts_work/hand_audit_40.html`. Reply with the numbers that are wrong.

| # | player | season | team | number | tag | sources |
|---|---|---|---|---|---|---|
| 1 | Bob Hansen | 1985-86 | UTA | $80,000 | reported | Basketball-Reference: $80,000 |
| 2 | Kenny Battle | 1990-91 | DEN | $350,000 | reported | Patricia Bender: $350,000 |
| 3 | Hakeem Olajuwon | 1992-93 | HOU | $3,170,000 | reported | Patricia Bender: $3,170,000 |
| 4 | Jaren Jackson | 1992-93 | LAC | $140,000 | reported | Patricia Bender: $140,000 |
| 5 | Tyrone Corbin | 1993-94 | UTA | $1,400,000 | reported | Patricia Bender: $1,400,000 |
| 6 | Gheorghe Mureșan | 1996-97 | WAS | $2,363,000 | reported | Patricia Bender: $2,363,000 |
| 7 | Greg Buckner | 1999-00 | DAL | $47,647 | reported | Patricia Bender: $47,647 |
| 8 | Horace Grant | 2002-03 | ORL | $2,661,538 | two_source | ESPN: $2,662,000; Patricia Bender: $2,661,538 |
| 9 | Matt Harpring | 2004-05 | UTA | $4,690,000 | reported | Patricia Bender: $4,690,000 |
| 10 | Carlos Arroyo | 2003-04 | UTA | $800,000 | reported | Patricia Bender: $800,000 |
| 11 | Mark Blount | 2003-04 | BOS | $944,922 | reported | Patricia Bender: $944,922 |
| 12 | P.J. Brown | 1999-00 | MIA | $5,124,800 | two_source | ESPN: $5,124,000; Patricia Bender: $5,124,800 |
| 13 | Alec Kessler | 1995-96 | MIA | $1,600,000 | reported | Patricia Bender: $1,600,000 |
| 14 | Andre Drummond | 2015-16 | DET | $3,272,091 | two_source | ESPN: $3,272,091; Patricia Bender: $3,272,091 |
| 15 | Luther Head | 2006-07 | HOU | $1,048,800 | two_source | ESPN: $1,048,800; Patricia Bender: $1,048,800 |
| 16 | Kevin Martin | 2006-07 | SAC | $1,002,840 | two_source | ESPN: $1,002,840; Patricia Bender: $1,002,840 |
| 17 | Andrea Bargnani | 2009-10 | TOR | $6,527,491 | two_source | ESPN: $6,527,491; Patricia Bender: $6,527,491 |
| 18 | Mile Ilić | 2006-07 | BKN | $800,000 | two_source | ESPN: $800,000; Patricia Bender: $800,000 |
| 19 | Justin Harper | 2012-13 | ORL | $762,195 | rule_confirmed | Patricia Bender: $762,195 |
| 20 | Pavel Podkolzin | 2005-06 | DAL | $1,141,560 | two_source | ESPN: $1,141,560; Patricia Bender: $1,141,560 |
| 21 | Paul George | 2013-14 | IND | $3,282,003 | two_source | ESPN: $3,282,003; Patricia Bender: $3,282,003 |
| 22 | Jarron Collins | 2010-11 | LAC | $447,298 | reported | Patricia Bender: $643,551 |
| 23 | Chimezie Metu | 2018-19 | SAS | $838,464 | two_source | ESPN: $838,464; Basketball-Reference: $838,464 |
| 24 | DaQuan Jeffries | 2021-22 | MEM | $95,930 | reported | Basketball-Reference: $95,930 |
| 25 | Marko Gudurić | 2019-20 | MEM | $2,625,000 | reported | Basketball-Reference: $2,625,000 |
| 26 | Alex Len | 2020-21 | WAS | $1,265,372 | two_source | ESPN: $1,265,372; Basketball-Reference: $1,265,372 |
| 27 | Aaron Nesmith | 2021-22 | BOS | $3,631,200 | two_source | ESPN: $3,631,200; Basketball-Reference: $3,631,200 |
| 28 | Monte Morris | 2021-22 | DEN | $8,849,071 | disputed (quiet) | ESPN: $8,449,074; Basketball-Reference: $8,849,071 |
| 29 | Ish Smith | 2023-24 | CHA | $2,019,706 | two_source | ESPN: $2,019,706; Basketball-Reference: $2,019,706 |
| 30 | Buddy Hield | 2025-26 | ATL | $9,219,512 | two_source | ESPN: $9,219,512; Basketball-Reference: $9,219,512 |
| 31 | John Collins | 2017-18 | ATL | $1,936,920 | rule_confirmed | ESPN: $2,299,080; Basketball-Reference: $1,936,920 |
| 32 | E'Twaun Moore | 2020-21 | PHX | $1,620,564 | two_source | ESPN: $1,620,564; Basketball-Reference: $1,620,564 |
| 33 | Buddy Hield | 2026-27 | CHI | $9,658,536 | two_source | Basketball-Reference: $9,658,536; ESPN: $9,658,536 |
| 34 | Alex Sarr | 2026-27 | WAS | $12,370,680 | two_source | Basketball-Reference: $12,370,680; ESPN: $12,370,680 |
| 35 | Tyler Herro | 2026-27 | MIL | $33,000,000 | two_source | Basketball-Reference: $33,000,000; ESPN: $33,000,000 |
| 36 | Pelle Larsson | 2027-28 | MIA | $13,392,857 | reported | Basketball-Reference: $13,392,857 |
| 37 | Donovan Clingan | 2027-28 | POR | $9,550,298 | rule_confirmed | Basketball-Reference: $9,550,298 |
| 38 | Nikola Jokić | 2027-28 | DEN | $62,841,702 | reported | Basketball-Reference: $62,841,702 |
| 39 | Pete Nance | 2026-27 | MIL | $2,537,526 | rule_confirmed | Basketball-Reference: $2,537,526 |
| 40 | Derrick White | 2028-29 | BOS | $34,844,000 | reported | Basketball-Reference: $34,844,000 |

## 6. Verdicts per era

| era | verdict | wording on the tab |
|---|---|---|
| 1984-85 to 1994-95 | **ship with a caveat** | "From one source (Patricia Bender; Basketball-Reference before 1988-89), not independently confirmed." Plus "partial list" for 1984-85 to 1987-88, 1989-90 and 1994-95. Team payroll and tax are not shown as totals in partial seasons. |
| 1995-96 to 2015-16 | **ship with a caveat** | "Checked against ESPN. Where the two disagree, both are shown, and we use the team-level list." Tax bills are labelled "computed from the CBA", with the reported bill beside them from 2011-12. The 2011 draft class's 15 open rows show as disputed. |
| 2016-17 to 2025-26 | **ship with a caveat** | The same wording, with Basketball-Reference as the team-level list. Two-way contracts say "two-way: not in Team Salary". |
| 2026-27 | **ship after your 19 hand checks** | Disputed figures show both numbers until checked. Cleveland's apron status depends on Harden's figure, so its apron sentences wait for that check. |
| 2027-28 on | **ship with a caveat** | "Future seasons from one source (Basketball-Reference) until ESPN carries them." Options are marked; there is no option history before 2026-27. |

## Open items

1. Your answers on the 19 disputed 2026-27 contracts and the 40 audit rows.
2. Embiid 2026-27 ($114,248 over the maximum), and the 26 open rookie-scale rows (15 are the 2011 class from Bender only).
3. Mitchell: his extension's 2027-28 season is probably missing.
4. Tax: Dallas 2011-12, Clippers 2014-15, Warriors 2015-16 and 76ers 2021-22 are the big gaps. The 15 near-the-line
   cases are probably beyond what the data can resolve.
5. Trade bonuses have no source.
6. The 2023 CBA's rookie minimum floor isn't located in the text.

## Update, Nov 25 (after approval)

Approved: the rookie-scale exception and the verdicts. 12 of the 19 disputed 2026-27 contracts now use Basketball-Reference's
figure, tagged `rule_supported`, with each row's evidence. I said 13 before; the count is 12. They are Champagnie, Jordan
Miller, Minott, Sharpe, Harden, Hartenstein, Sanders, Horford, Beal, Monk, Dončić and Adebayo. With Harden at BR's figure,
Cleveland is $208.97M, under its first-apron hard cap, and the 2026-27 reconciliation has no mismatch. 7 remain for your hand
check: Kenrich Williams, Jonathan Isaac, Paul Reed, Brook Lopez, Trae Young, Michael Porter Jr. and Kyrie Irving.

## Update, Nov 25: the 7 hand checks, and ESPN's summer staleness

The 7 are applied as `hand_checked`, naming the reference: your check against news reports and contract listings (ESPN,
Hoops Rumors, Spotrac, Salary Swish). Basketball-Reference was right for 6; Isaac was "neither". His BR figure of
$10,449,421 is two contracts added together, so he now has two rows:
- $8,000,000 dead money (waived June 27);
- a one-year minimum, paid $3,524,115 (9 years of service) and counted at $2,449,421 (`minimum_cap_hit`).

GM Savant's ledger agrees with both dates. OKC moves to $218.1M (over the first apron, not the second) and ORL to
$218.1M. The 2026-27 reconciliation still has no mismatch.

**Is ESPN stale elsewhere in 2026-27?** I compared the two sources on every 2026-27 row, split by whether GM Savant's
ledger shows a move between June 15 and Nov 23, 2026 (signing, re-signing, waiver, trade or claim):

| | ESPN = BR | ESPN differs from BR | differ rate |
|---|---|---|---|
| summer move on the ledger | 42 | 21 | 33% |
| no summer move | 230 | 8 | 3% |

All 29 differing rows are resolved: 12 rule-supported, 7 hand-checked, and 10 caught when Module 2 was built ("ESPN
still carries his previous contract", e.g. DeRozan, Kuminga, Caldwell-Pope). None still uses ESPN's figure. The rows that
depend on ESPN alone are 4 with no Basketball-Reference row (Quenton Jackson, Tristan Vukcevic, Micah Potter, Dylan
Cardwell), none with a summer move. Three are rule-confirmed minimums.

**Proposed for the nightly refresh:** treat a disagreement on a player with a move since June 15 as ESPN being stale.
Use Basketball-Reference's figure and note why, rather than waiting for a hand check.
