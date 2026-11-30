# Contract tab — Module 1: thresholds and the rules this tab needs

Branch `contract-tab`, commits `3bd1113`, `c9dd9fc`, `0776e7e`. Code in `pipeline/basketball/contracts/`.
Tests: `python3 -m unittest test_cba` (52 pass). Every heavy step runs `diskguard.guard()` first and stops
cleanly under 15 GB free. balldontlie dropped as you asked.

## A. Why the sources disagree (your ask before Module 1)

Sample: Module 0's 40 hard cases plus **60 players drawn at random** (seed 20261123) from everyone who
played in 2000-01 to 2025-26. The random sample is the one to trust for rates; the hard cases are
reported alongside. Script: `classify_disagreements.py`.

**Agreement to the dollar (random sample):** ESPN vs Bender 63% (2000-01 to 2015-16); ESPN vs BR 61%
before 2016-17 and 75% from 2016-17; BR vs Bender 95% (the copy found in Module 0).

**Causes, random sample** (each disagreement gets the first cause that explains it):

| cause | ESPN vs BR (82) | ESPN vs Bender (52) | how it was told apart |
|---|---|---|---|
| rounding (within $1,000) | 21 | 12 | mechanical |
| small gap under 15% | 20 | 17 | not provable from these sources: bonuses, or cap hit vs base |
| team split / dead money | 13 | 7 | BR adds a row per team, including waived money; ESPN holds the current contract only |
| season filed under the wrong year | 12 | 4 | one source's figure equals the other's for the next or previous season |
| genuine conflict | 11 | 10 | none of the above |
| minimum deal: cash vs cap hit | 4 | 1 | one figure is his minimum, the other the 2-years-of-service minimum |
| contract average | 1 | 0 | one figure equals the average of the other's seasons |
| rookie scale % | 0 | 1 | exactly 80/100/120% of scale on one side only |

**What each source reports, measured:**
1. **ESPN reports cap hits.** In every veteran-minimum disagreement (6 of 6 across both samples), ESPN
   carries the two-years-of-service minimum, which is the cap figure under Art. VII s.3(f). BR and Bender
   carry the player's actual minimum. Example: Hedo Türkoğlu 2014-15 is ESPN $915,243 vs BR and Bender
   $1,448,490.
2. **Bender reports actual (cash) salary.** Her own header says so for minimum players.
3. **BR is a mixture.** Its own footnote says so. Before 2013-14 it is Bender's figure.
4. **Wrong-year filing is ESPN's error.** Where a third source decides (27 cases), ESPN was the odd one
   out 25 times and BR twice. Examples: Curry 2017-18 shows his 2018-19 salary; Tatum 2022-23 repeats
   2021-22.
5. **Contract averages appear in ESPN and Bender together.** Butler 2015-16 is $16,407,500 at both,
   which is the deal's average; BR has the actual $15,260,000. That ESPN and Bender share this suggests a
   common upstream for some seasons. Worth watching in Module 4's independence judgement.

**Proposed: what the tab shows.** The **cap hit** is the headline figure and drives all apron and tax math.
**Cash paid** sits alongside it where a source or a rule gives it. Two cases fix cash by rule: minimum
deals (Art. VII s.3(f)) and the lockout seasons (Bender's paid figure, 1998-99 and 2011-12). Each figure is
tagged with its measure (`cap_hit` / `cash` / `unknown`).

**Proposed: a rule for each cause, so the tags mean one thing:**

| cause | rule | tag |
|---|---|---|
| rounding | If one figure is the other rounded (to $100 or $1,000), or they are within $10, keep the precise figure | `two_source` |
| wrong year | Logged as an error against that source (ESPN), never a dispute. The season is tagged from the remaining sources | from the rest |
| team split / dead money | Compare like with like: each team's row separately, waived money as its own row with its dead-money flag. ESPN's figure can only confirm the current team's row | per row |
| lockout | Two measures by definition: contract (cap) and paid (cash) | each as its own measure |
| minimum deal | If one figure equals his minimum and the other the 2-year minimum, both are rule values: cash and cap hit | `rule_confirmed` on both |
| rookie scale % | The figure at exactly 80/100/120% of his scale is the rule value; the other is held | `rule_confirmed` / `disputed` |
| contract average | An average is not a season salary, so it is not used as a source for that season (logged) | from the rest |
| small gap | Likely cap hit vs cash or bonuses, but unproven. Both are kept. Settled only by a report naming the bonus split | `disputed` (caveat: "probably cap hit vs cash") |
| conflict | Both are kept | `disputed` |

Two sources count as `two_source` only when they agree to the dollar **on the same measure**. Cap hit vs
cash is not a dispute when a rule or a report identifies which figure is which; otherwise it is `disputed`.

## B. Thresholds: `cba_thresholds.json` (43 seasons, 1984-85 to 2026-27)

Every value has a status and a link:
- **published:** the NBA's release. 24 seasons have their own release (pr.nba.com 2010-11 on; the
  original nba.com pages for 2000-01 to 2008-09 via the Wayback Machine). Earlier and missing seasons are
  filled from figures a later release states, flagged as such.
- **cba_text:** printed in the agreement (document plus PDF page).
- **computed:** a formula in the CBA, with its section.
- **did_not_exist:** with the agreement showing it.
- **not_found:** never estimated.

**What surfaced:**
1. **The NBA's July 2000 release lists the cap for every season since 1984-85** ($3.6M in 1984-85). So the
   whole history of the cap is from the NBA, to $0.1 million.
2. **The 2011 CBA fixes the 2011-12 minimum team salary at $46.435 million**, not the 85% that 2012-13
   uses (Art. VII s.2(b)(1)).
3. **The 1995 CBA had a "$1 Million Exception"** (Art. VII s.6(d)), the bi-annual's predecessor. A string
   search for "Bi-annual" would have recorded it as "did not exist".
4. **Tax rates in the 2023 CBA change in 2025-26.** Standard slices go 1.50/1.75/2.50/3.25 → 1.00/1.25/3.50/4.75,
   and repeater 2.50/2.75/3.50/4.25 → 3.00/3.25/5.50/6.75. The CBA's worked examples confirm it.
5. **1999-era tax was conditional.** It was owed only when league salaries overshot by more than 10%. The
   NBA's releases say it was collected for 2002-03 and 2003-04; 2001-02 and 2004-05 are unknown.
6. **Rounding, measured.** The CBA states none. Every published mid-level matches its formula rounded to
   $1,000. Tax, minimum team salary and aprons computed that way land within $1,000 (the league uses the
   unrounded cap). The **2023-24 tax level is $28,000 above 121.5% of the published cap**, which published
   figures can't explain. Published figures always win; computed ones carry the $1,000 tolerance.
7. **Scales.** Rookie and minimum scales are parsed from every agreement in force, and shape-checked.
   1995 and 1999 come from the section transcription because the scans' OCR drops rows. The transcription
   is checked row by row against every legible scan row: 29/29 for most 1999-era seasons, 28/29 for 1996-97,
   and none for 1997-98, which rests on the transcription alone. Later seasons use the agreements' indexing:
   prior × cap growth, and the 2017 CBA's +30%/+45% for 2018-19 and 2019-20. **The 2025-26 No. 1 pick
   computes to $11,521,600, and 120% of it is exactly Cooper Flagg's $13,825,920 at BR.** The NBA's 2004-05
   release prints that season's minimum scale, and it equals the 1999 CBA table on all 11 rows.
8. **The reproduction test passes.** The trade allowance indexed to the cap is $8,527,011 for 2025-26 and
   rounds to $8,527,000. I couldn't find an NBA page publishing $8,527,000, so the test holds it to your figure.
9. **No projected seasons.** No NBA release projects a future cap. Press reports of league memos are not
   used (ground rule 7).

**Not found, 1995-96 on:**

| item | seasons |
|---|---|
| salary cap | 2002-03, 2005-06 |
| maximum salary | 2002-03, 2005-06 (follows from the missing caps) |
| tax level | 2001-02, 2004-05, 2005-06 |
| tax collected (1999-era trigger) | 2001-02, 2004-05 |
| mid-level exception | 2005-06 |
| minimum team salary | 1995-96 to 1999-00, 2001-02, 2002-03, 2005-06 |
| minimum scale | 1997-98 (its formula needs the audited revenue figure, which isn't published) |

The nba.com releases for 2002, 2005 and 2006 exist under URLs Wayback's search timed out on. A retry may
recover them.

**Before 1995-96 nearly everything except the cap is "not found".** The 1983 and 1988 agreements aren't
available, so I don't claim lines "did not exist" without a text. One exception is the luxury tax: the
1999 CBA starts it in 2001-02, and the 1995 CBA has none.

## C. The rules engine (`cba_engine.py`, `cba_rules.py`)

**Built fresh.** Nothing from Front Office. The engine is season-aware: amounts come from the thresholds
table, and rules switch with the agreement in force (1999 / 2005 / 2011 / 2017 / 2023).

**The rule registry.** 50 rules, each with its agreement, article and section, PDF page and a
plain-language statement. A test opens the agreement and fails if the cited page lacks the rule's key
terms; it caught two citations off by a page.

| area | rules (CBA section) |
|---|---|
| Team status | Team Salary (VII s.4: waived, holds, roster charge, two-ways excluded); Apron Team Salary and its ten adjustments (VII s.2(e)(1)); cap, tax and apron levels by era |
| One player's line | Salary matching: standard 100% + $250K, aggregated, expanded (200%+$250K / 100%+$7.5M indexed / 125%+$250K), room + $250K. The $250K drops to $0 over the first apron. Hard caps from the transaction table; the second-apron pick freeze and penalty |
| Trade restrictions | 30 days (draft rookie, two-way); later of 3 months or Dec 15 (Jan 15 for a 120%+ Bird re-sign); 6 months or 1 year after big extensions; aggregation waits 2 months; trade bonus (≤15%, once); no-trade clause eligibility (8 years / 4 with the team); one-year Bird veto; poison pill; last-season deadline |
| Extensions | Veteran (2nd/3rd anniversary, 140%, 5 seasons); rookie-scale window; Higher Max Criteria; designated veteran; extend-and-trade (4 seasons, 120%, 5% raises) |
| Options, free agency | Option deadlines (June 29 / June 25 / Oct 31 rookie options); ETO; RFA vs UFA; qualifying offers (rookie scale with starter criteria; veterans 135% or 125%); Bird / Early Bird / Non-Bird and what each allows |
| Max and min | Tiers 25/30/35%, the 105% clause, the 1999/2005 dollar floors; minimum deals: pay vs cap hit and the league reimbursement |
| For GM Savant | Luxury tax for every season it existed: the 1999 trigger, 2011's flat years, 2013-14 brackets, the 2014-15 repeater test, 2015-16+ "3 of 4", 2023 indexed brackets and the 2025-26 change. Waived salary (as due before 2011-12), stretch (2×+1, summer vs season, 15% limit), set-off (half of new pay above the 1-year minimum, spread over stretched years) |

**Tests: 52, all passing.** Where the CBA prints a worked example, the test uses the CBA's numbers:
- the tax examples ($28.75M, $24M, $51.625M, $18.75M, $29.75M);
- the apron example (tax $162.81M, first apron $169.807M, second apron $180.31M);
- the aggregation example (Nov 20 → Jan 20);
- the pick-freeze example (2024-25 → the 2032 pick).

**Inputs the engine asks for rather than computes:**
1. Estimated Average Player Salary, and last season's average salary, for the Early Bird and the 140%
   extension limit. Neither appears in a release, so the engine says when it needs them.
2. Tax Team Salary at the last regular-season game.
3. Apron Team Salary's adjustments, as a net figure.

## D. Left for the later cap-sheet build (so nothing is forgotten)

1. Exceptions as tracked balances: mid-levels used and remaining, the bi-annual's "not two years running",
   disabled player exception, traded player exceptions and their one-year expiry, the room mid-level's
   switch-off rules, daily reduction from January 10.
2. Sign-and-trade: who can be signed and traded, the 3-4 season length, the receiving team's first-apron cap,
   and the base-year-style rule for a Bird player traded at over 120% (VII s.6(j)(5)).
3. Roster rules: the 13/15 player limits, two-way slots, 10-day and rest-of-season contracts, Exhibit 10,
   summer contracts.
4. Cap holds in full: free-agent amounts (150/190/250/300/130/120%), the rookie-scale hold (120%),
   renouncing and unrenouncing.
5. Renegotiations, signing bonuses, deferred compensation, incentive classification (likely vs unlikely),
   trade bonus interactions with the maximum.
6. Offer sheets and matching (including the "poison pill" offer-sheet averaging, Art. XI s.5(d)).
7. The 1999 and 2005 era equivalents of the trade rules (125% + $100,000 and so on). The engine implements
   2023 trade matching only; earlier seasons' trade lines are not shown until this is built.
8. The 2017-era two-way pay by days, and the 2023 two-way conversion rules in full.

## E. Things for you to decide

1. **The figure policy and the rule per cause in A.** Is the cap hit the headline with cash alongside, and
   is the `two_source` / `disputed` / `rule_confirmed` meaning as stated?
2. **The 2017-era apron (2017-18 to 2022-23) is computed**, not published: tax plus the Tax Apron Amount.
   I found no NBA statement of it. Show it as computed, or look for team-facing NBA documents?
3. **The 2023-24 tax level's $28,000 gap.** Note it on the thresholds page, or say nothing since the
   published figure is what's used?
4. **The $8,527,000 trade-allowance figure.** I couldn't find it on an NBA page. If you have the source,
   I'll add the link.
