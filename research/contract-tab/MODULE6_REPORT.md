# Contract tab — Module 6, Phase A results (Nov 25 2026)

Phase A only: this pipeline's files. GM Savant's outputs were read, never written, and no GM Savant code changed.
Scripts:
- `pipeline/basketball/contracts/gm_feed.py`: apron status, control, cap outlook, coverage (under 1 s, 191 MB);
- `pipeline/basketball/contracts/gm_market.py`: market price, discount rate (22 s, 323 MB).

Output: `pipeline/basketball/contracts/data/gm_feed/`.

## 1. The market price of a Savant point (refit, Nov 25)

Your review: price each salary against the value projected for that season on the day he signed, not the value he
went on to produce. Max deals are handled apart. Method:
- Each verified, negotiated salary season goes to its signing on GM Savant's ledger.
- It is priced against the projection GM Savant made for that signing day (`snapshots.project`: it reads its stored
  models and writes nothing; checked against the stored snapshots, 193 of 202 agree, and the 9 others are
  mid-season signings, where the signing day knows more games).
- salary as a share of the cap = floor + price × projected value.
- Max deals (first season at a maximum amount) are left out. No price before 1999-00 (your decision 2).
- Intervals: 400 bootstrap resamples. Error: RMSE of salary as a share of the cap.

| era | old: realized value, n | old $/point at the 2026-27 cap | old error | new: projected, n | new $/point, pooled by era | 95% interval | new error | new R² | with max deals |
|---|---|---|---|---|---|---|---|---|---|
| 1984-99 | 83 | $83,717 | 9.3% | not priced | — | — | — | — | — |
| 1999-2005 | 579 | $74,550 | 9.7% | 102 | $191,717 | $82,615-$257,877 | 6.4% | 0.44 | $175,908 |
| 2005-11 | 1,192 | $75,136 | 7.5% | 331 | $100,455 | $77,969-$126,742 | 4.1% | 0.43 | $102,697 |
| 2011-17 | 1,155 | $53,692 | 7.8% | 544 | $119,260 | $107,593-$132,612 | 5.8% | 0.45 | $119,260 |
| 2017-23 | 1,056 | $85,693 | 8.0% | 565 | $117,606 | $99,936-$134,833 | 6.4% | 0.33 | $135,326 |
| 2023-26 | 650 | $83,398 | 8.4% | 233 | $137,508 | $96,741-$169,271 | 5.8% | 0.28 | $180,687 |

- **You were right about the bias.** On projected value a point costs $100,000-$140,000 at today's cap, against
  $54,000-$86,000 on realized value. The fit is tighter: errors of 4-6% of the cap against 7.5-10%, and R² up to
  0.43-0.45 in 2005-17.
- **Pooled by era, not season by season.** Per-season fits leave seasons with fewer than 25 priced player-seasons
  unpriced (1999-2005 has only two). The pooled fit prices every season from 1999-00 and agrees with the per-season
  medians from 2005 on.
- **1999-2005 is weak:** 102 player-seasons and an interval of -57% to +35%.
- **Max deals push the price up in the recent eras** (2017-23 $135,000, 2023-26 $181,000), not down. Their
  projections are lower than their pay, so leaving them out is the safer price.
- **Fewer player-seasons than before.** Only seasons that belong to a signing on the ledger with a projection count.
  Extensions aren't on the ledger, so a season after a salary jump of more than 25% (an extension starting) is cut.
- It reruns after 1.0.2 merges (the values and ids change), as planned.

## 2. The discount rate: 5% stays (your decision)

Measured from 211 multi-year contracts: not identifiable (148 two-year deals; projections move together). The best
fit, -35%, is implausible; 5% fits within 10% of it. The study is kept (`GM_DISCOUNT=1 python3 gm_market.py`) and
not rerun. No cap growth paths tried.

## 3. Apron status, years of control, cap outlook

- **Apron status** for every team-season, in GM Savant's five values. 2011-12 to 2022-23 are shown "over the apron"
  (47 team-seasons), kept as the first-apron status, with the note "the CBA then had one apron". 2005-06 has no
  line yet (item 5).
- **Years of control** (your looser rule): 22,073 rows; 18,493 available, 3,580 unknown.
  - Unknown only where the season after a contract shows him on the team with no salary on file.
  - Two cases that looked unknown are known:
    - A mid-season trade: the salary history files the season under the team he ended it with. 1,430 contracts now
      run through the trade (James Wiseman, GSW until Feb 9, 2023).
    - A two-way contract on the ledger: two-way pay isn't in Team Salary. 507 rows.
  - Available by decade: 1970s 214/496, 1980s 1,814/3,369, 1990s 2,117/3,275, 2000s 3,084/3,538, 2010s
    5,728/5,848, 2020s 5,536/5,547.
  - 3,336 contract ends are labelled "eligible for restricted free agency", with "restricted only if his team made
    him a qualifying offer, which is not known". The rules are cited by era. A contract traded away carries no
    rights for the team that traded it.
- **Cap outlook:** each team's next three seasons.
  - Commitments, with player and team options apart, and dead money.
  - 2026-27 on its set lines.
  - 2027-28 projected: the reported $176M cap and $213M tax (The Athletic, via NBC Sports, Sept 13, 2026). The
    aprons come from the CBA's rule (2023-24 level × cap ratio, Art. VII s.2(a), p.195).
  - 2028-29 "not set yet". Cap holds are not modelled.
- **GM tenures:** 77 of 291 have complete salaries for every season, 117 for some, 83 for none (14 have no completed
  season). Active GMs: 16 of 28 fully covered, 11 partly, 1 not at all: Austin Ainge, whose one season (Utah 2025-26) is
  partial, is judged without salaries under the strict rule.

## 3b. The 2005-06 rebuild (your OK, 8 GB floor, after the GM rebuild finished)

- **Rebuilt:** thresholds, then Module 3, the Module 4 checks, the tab, the feed and the market price, one at a time.
  Nothing else was building.
- **2005-06 now has its lines:** 17 teams over the cap, 11 taxpayers, 2 under. Tax owed is computed for 13: it is
  measured on salary at the last game, so two more than the 11 listed taxpayers. No reported taxpayer list goes back
  that far (the lists start in 2011-12), so it is unchecked.
- **Module 4 unchanged:** tax history 83 of 85 found, 15 false positives, 2026-27 reconciliation 0 mismatches.
- **The tab:** 2005-06 rows now show their share of the cap (794 player files changed).

## 4. Fixed or found on the way

- **The 2005-06 cap, tax and minimum team salary** were missing: no NBA release was found, and the archived nba.com
  pages timed out. The 2005 CBA states them itself: cap $49.5M (Charlotte $37.125M), Art. VII s.2(a), p.134;
  minimum team salary $37.125M (Charlotte $27.844M), s.2(b), p.135; tax level $61.7M, s.12, p.214. They are in
  the threshold builder; a dry run changes only 2005-06.
- **New cited rules:** restricted free agency (1999, 2005, 2023), apron growth (2023), and the 1999 CBA's "no year
  of service for a season of only 10-day contracts" (p.23). The later texts don't say this, so the current count
  stands for today's players. 85 cited rules; the CBA tests pass.

## 4b. Your answers (Nov 25), in code

- **Cost-adjusted grades start in 2005-06.** 1999-2005's price is treated as noise; seasons before 2005-06 are
  "judged without salaries" (`market_price.json` → `price_by_season`: each season from 2005-06 at its era's pooled
  price, max deals left out).
- **Expected cost for Phase B** (`gm_market.expected_cost`): the market line on the value projected at signing,
  capped at that season's maximum for his years of service, for every deal (so near-max deals too). I also floored
  it at his minimum salary, since the CBA allows nothing lower. Say if you don't want that.
- **Tested on first seasons from 2005-06:**
  - 2,151 priced; in 12 the line runs above his maximum and the cap binds.
  - 57 are max or within 10% of it. The biggest overpays against expected cost: Bradley Beal 2022-23 (+$29.8M),
    Tobias Harris 2019-20 (+$22.1M), Pascal Siakam 2024-25 (+$20.2M), Zach LaVine 2022-23 (+$19.4M).
- **One thing to settle before Phase B.** With the cap, a max deal for a star projected above the max comes out
  exactly "fair" in dollars: Durant, Westbrook, Harden 2016-17 and LeBron 2014-15 are each within $1.7M of the
  capped expected cost. The surplus you want shows on the value side instead: what he was projected to produce,
  minus the points his pay buys at the market price. Recommended: the cost-adjusted grade is value minus the points
  the pay buys, and the capped expected cost is shown beside it as the market's dollar expectation.

## 4c. The cost-adjusted grade (your decision, Nov 25), coded

- **Grade:** per season, the value projected at signing minus the Savant points his pay buys (pay ÷ price,
  uncapped), summed over the contract. Beside it, context only: "what the market would pay" (the capped line,
  floored at his minimum). Decisions before July 1, 2005 are judged without salaries.
- **The price in pay ÷ price is the era's average:** total pay ÷ total projected value on the same deals as the line.
  - The line's slope would charge every contract its floor, 8-9% of the cap, in points it never bought: the average
    season graded −58 points and 80% of contracts came out as overpays.
  - A fit through the origin still left −25 points and 68% overpays.
  - With the average, a season averages +0.5 points and 51% of contracts are overpays, so a grade reads "better or
    worse than the average deal of his era".
  - The average is $306,000-$319,000 per point at the 2026-27 cap in every era from 2005. It is higher than the
    line's slope because it includes the floor.
- **2,080 contracts graded.** Top 10 surplus: Chris Paul (LAC 2013, +901), Dwyane Wade (MIA 2010, +815), James
  Harden (HOU 2016, +780), Nikola Jokić (DEN 2018, +772), Kawhi Leonard (SAS 2015, +556), LeBron James (LAL 2018,
  +496), Draymond Green (GSW 2015, +440), DeAndre Jordan (LAC 2015, +403), Kevin Durant (GSW 2016, +397), Russell
  Westbrook (OKC 2017, +380). Top 10 overpay: Harrison Barnes (SAC 2019, −701), Tobias Harris (PHI 2019, −620), Klay
  Thompson (GSW 2019, −511), LaMarcus Aldridge (SAS 2017, −360), Bradley Beal (WAS 2016, −333), Kevin Love (CLE
  2018, −325), Tristan Thompson (CLE 2015, −323), Khris Middleton (MIL 2019, −318), Evan Turner (POR 2016, −301),
  Julius Randle (NYK 2019, −299). Full list: `data/gm_feed/contract_grades.json`.
- **Caveats:**
  - Extensions are not on the ledger, so a few contracts take a season that isn't theirs: LeBron's 2022-23 (an
    extension), Kevin Love's 2018-19 (the old deal; the ledger dates his extension as a signing).
  - The max-deal flag needs the first season to equal a max amount exactly, so it misses some (Jokić 2018).

## 5. Waiting on you

1. **The price in pay ÷ price** (section 4c): the era's average (recommended), since the line's slope charges
   every deal its floor?
2. **Phase B** waits for 1.0.2 to merge and your go. The market price reruns then.
