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

## 4c. The market model and the cost-adjusted grade (Nov 25, second version)

`pipeline/basketball/contracts/gm_model.py` (about a minute, 480 MB; reads GM Savant, writes nothing there).
- **Data:** 2,045 negotiated signings since 2005-06 with the value GM Savant projected on the signing day. Fit rows:
  1,561 verified, negotiated contract-seasons, max deals left out.
- **Out-of-sample error** (RMSE of pay as a share of the cap), two ways for every summer from 2008-09:
  - **forecast:** earlier summers only;
  - **grading:** earlier summers plus the same summer's other deals, never the contract itself or anything later.

| model | grading | forecast | 2005-11 | 2011-17 | 2017-23 | 2023-26 | median miss |
|---|---|---|---|---|---|---|---|
| era line (in use until now) | 5.74% | 5.80% | 4.1% | 6.2% | 5.6% | 6.0% | $3.18M |
| comps (5 nearest by projected value, age, length; nearer summers weighted) | 5.52% | 5.51% | 4.2% | 5.7% | 5.6% | 5.9% | $2.58M |
| regression (age, age², length, contract year, summer's own price) | 5.16% | 5.27% | 3.8% | 5.5% | 5.2% | 5.3% | $2.56M |
| regression + position | 5.15% | 5.25% | 3.8% | 5.4% | 5.1% | 5.5% | $2.53M |
| **chosen:** regression + position, summer prices shrunk (λ = 30) | **5.01%** | | | | | | |

- **Position** lowers the error slightly, so it is kept.
- **The ridge penalty** on the summers' own prices is chosen out of sample. λ = 2 let the summer price swing from
  $32,000 to $203,000 a point (2007 vs 2024); λ = 30 gives $85,000-$132,000 at today's cap (2016 summer: $107,000).
- **A squared projection term** (a star premium) was tested and dropped: error 5.09%. The market doesn't pay stars
  more than linearly by these data.
- **The grade:** (predicted pay, uncapped, minus actual pay) ÷ that season's marginal price, summed over the
  contract. "What the market would pay": the same prediction capped at his max and floored at his minimum. The era
  average is gone.
- **Balance:**
  - negotiated, verified seasons: mean −3 points, median +12;
  - minimum and rookie-scale seasons: +38 (cheap productive players);
  - one-source figures: +27;
  - max deals: −169 (stars are paid above what their projections predict).
  - Overall +8 a season, 29% of contracts overpays.
- **Each graded contract keeps its five closest comps** (`contract_grades.json` → `comps`).
- **The two caveats:**
  - **Max deals:** a first season at or within a dollar of the max for his years of service (24 found).
  - **Extension seasons are no longer the signing's:** rookie-deal seasons; a step beyond what one contract allows
    (more than 15%: the CBA's 8% plus room for figures from different sources, so Jokić 2018 keeps five seasons);
    and a same-team re-signing that only extends starts at its extension (Kevin Love's 2018 deal now starts in
    2019-20).
  - LeBron 2018's 2022-23 is still counted: his 2021 extension raised him 8%, within one contract's limits, and no
    record of it is on file.
- **Top 10s:** in the reply of Nov 25; full list in `data/gm_feed/contract_grades.json`.

## 4d. Max deals censored, rookie seasons out, the minimum floor (Nov 25, third version)

- **Max deals as censored observations (Tobit):** a max salary means the market would pay at least that. The 60
  verified max-deal seasons enter the fit as lower bounds; the scored seasons are the same as before.

| model | grading error | forecast error | median miss | max-deal grade (mean / median, 63 seasons) |
|---|---|---|---|---|
| regression (max deals left out) | 5.07% | 5.23% | $2.57M | −169 / −189 |
| **Tobit (max deals censored), chosen** | **5.02%** | **5.22%** | $2.56M | **−154 / −170** |

  The max-deal average stays well below zero, so it is kept as it is. By these data, max-deal players are paid
  more than their projections predict, not merely paid at a ceiling.
- **Rookie-scale seasons** are out of the free-agency and re-signing grades (the draft grade counts them); minimum
  deals stay in.
- **Predicted pay is floored at his minimum.**
- **Average grade by deal type** (points a season): negotiated +8.7 (median +21.4; 2,285 seasons); minimum +37.1
  (+31.8; 402); max −153.6 (−170.2; 63). Contracts graded as overpays: 24%.
- **Known gap:** LeBron James's 2021 extension is not on file and raised him within one contract's limits, so his
  2018 signing's grade counts 2022-23.

## 4e. Are GM Savant's projections too low for stars? No (Nov 25)

Realized minus projected value (Savant points a season, over each contract's seasons through 2025-26; a season out
of the league counts 0, as the projection allows for it). 95% intervals from 2,000 bootstrap resamples of
contracts. Values from GM Savant 1.0.2's rebuild.

| group (projected value at signing) | contracts | projected | realized | mean (interval) | median (interval) | beat it |
|---|---|---|---|---|---|---|
| top 5% (≥106 a season) | 103 | 180 | 167 | −12.7 (−29.4, +4.1) | −24.6 (−49.3, +2.5) | 42% |
| top 10% (≥79) | 205 | 136 | 116 | −20.2 (−30.0, −10.1) | −34.0 (−47.1, −23.7) | 35% |
| 50th-90th percentile | 821 | 35 | 34 | −0.9 (−4.2, +2.4) | −9.5 (−11.5, −6.2) | 41% |
| bottom half | 1,019 | −4 | 3 | +6.9 (+4.9, +9.0) | +1.7 (+0.5, +3.1) | 55% |
| max deals | 24 | 171 | 175 | +4.0 (−30.1, +42.3) | −3.2 (−60.7, +36.8) | 50% |
| all | 2,045 | 26 | 27 | +1.0 (−0.8, +3.1) | −1.6 (−2.7, −0.3) | 47% |

Stars do not beat their projections. The top 10% fall short of them, and the max deals land on them. No
calibration step; the max overpay stands.

For the explainer (free agency, re-signing): "Max deals grade below zero on average because max-deal players are
paid more than their projections predict, not because the projections sell stars short: checked against what the
top 10% went on to produce, the projections run slightly high, and for max-deal players they land on target."

## 5. Waiting on you

1. **Phase B** waits for 1.0.2 to merge and your go. The market price reruns then.
