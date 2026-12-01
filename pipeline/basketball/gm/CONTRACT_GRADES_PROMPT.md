# NBA GM Savant 1.2.0: contract grades fixed — build prompt

*For Claude Code, opened in `/Users/adamcohen/western-conference-elitists`. Written Dec 1, 2026, after a WCE post on X (since taken down) said "the market would have paid Julian Champagnie $30.1 million" for his 2023 Spurs deal. Goes with `claude/gm-savant-build-prompt.md` (Module 6, contracts against cost) and `claude/salary-cap-build-prompt.md`.*

---

## What went wrong

On Dec 1 the X card for Brian Wright's Spurs showed three contracts against "what the market would have paid." Two of the three were wrong, and the third was right but wasn't the contract people meant. The causes:

1. **The market model is mispriced at the bottom and the top** (`pipeline/basketball/contracts/gm_model.py`).
   - It is fit only on negotiated contract-seasons. Minimum and rookie-scale seasons are left out, so the only cheap, low-value players it learns from are the ones teams overpaid. Champagnie was projected at 17, 25 and 29 Savant points for 2023-24 to 2025-26, less than one win a season. That was a fair projection. The model still priced him at $8.9M, $9.9M and $11.3M. The contracts nearest his in the data are Gary Trent Jr. ($17.4M), Marvin Bagley III ($12.5M), Coby White ($12M) and Talen Horton-Tucker ($10.3M).
   - The price line is too flat. Contract-seasons 2021-22 to 2025-26, median pay against the model's "market would pay":

     | Projected points a season | Deal type | Real median pay | Model says |
     |---|---|---|---|
     | 0 to 35 | minimum | $2.1M | $3.8M |
     | 0 to 35 | negotiated | $5.2M | $6.5M |
     | 35 to 70 | negotiated | $10.2M | $12.6M |
     | 70 to 110 | negotiated | $14.0M | $16.1M |
     | 160 and up | negotiated | $34.9M | $28.2M |

   - The result: every minimum deal grades as a bargain (+30 points a season on average) and every max deal as a bust (−155). A model of "the market" should grade the average contract near zero.
   - Worst cases at signing among players projected under 35 points a season: John Konchar MEM 2020 (paid $9.0M, "market" $43.0M), Champagnie SAS 2023 ($9.0M vs $30.1M), Nick Richards CHA 2023 ($15.0M vs $35.1M), Dean Wade CLE 2022 ($18.5M vs $38.1M).

2. **Contracts run past their end** (`gm_market.signed_seasons` and `follow()`, and the control feed behind `years_of_control`).
   - Tre Jones signed for 2 years, $19M with the Spurs in July 2023 ($9,895,833 and $9,104,167). GM Savant books it as 3 years, $27M, because `follow()` carried it into his 2025-26 season with Chicago. `follow()` checks the step in pay but never checks for the player's next signing, and the Bulls' $8M was within a legal step of $9.1M. The control feed also says the Spurs controlled him 3 seasons.
   - So Chicago's 2025-26 season is credited to Brian Wright, and it is counted twice: it is also in the Bulls' July 2025 re-signing row.

3. **Grades stop at 2025-26** (`LAST_DONE` in `gm_market.py`).
   - A contract still running is graded only on the seasons played. Poeltl's 2023 Raptors deal (4 years, $78M) shows as $58.5M. A contract that starts later gets no grade at all: Poeltl's July 2025 Raptors extension (3 seasons from 2027-28, $84,084,000) is invisible. The worst contracts in the league today can't show up.

4. **The decision ledger mislabels and misgrades re-signings** (`pipeline/basketball/gm/grade.py`, about lines 1010 to 1040, the rows built from transaction text).
   - A team's own draft pick signing his rookie-scale contract is listed as a "re-signing": Wembanyama, Castle, Harper, Sochan, Vassell, Branham and others on Brian Wright's list alone.
   - Re-signings and extensions are still graded as value retained over ten seasons, ignoring the contract's length and pay, with the flag "pending the Contract tab: value retained, not value over what he was paid." The Contract tab shipped in 1.1.0, so the flag is stale. This is why Champagnie's re-signing (+849) outranks Wembanyama's (+698) on Wright's list.

## Ground rules

1. **Check what exists first and build on it.** Read `gm_model.py`, `gm_market.py`, `build_tab.py`, `gm/salary_slots.py`, `gm/grade.py`, `gm/gm5.py`, `gm/gm5_detail.py`, `gm/repeat6.py` and how `years_of_control.json.gz` / `control.json.gz` are built before changing anything.
2. **Work in a new worktree from `origin/main`**, branch `gm-contract-grades`. Another Claude Code session may be running on this Mac (merging PRs #105 and #106 and running Savant refreshes). Don't touch its worktrees, its PRs or the 10:40 PM contracts job. Any Basketball-Reference job goes through `gm/mac_lock.sh`. One heavy job at a time on the 8 GB Mac. Stop if free disk drops below 7 GB.
3. **Rewrite what's broken; don't patch around it.** If a function is wrong at its core, replace it and say so.
4. **Point-in-time honesty.** The at-the-time grade uses only what was known on the signing day. No input may use anything later.
5. **Gate every model choice on out-of-sample error and calibration** (the two protocols `gm_model.py` already has: forecast and grading). The players named in this prompt are a smell test, not a target. Don't tune anything to make one of them look right.
6. **Everything stays self-updating.** The nightly jobs (the Mac lane and the cloud) must produce the new grades with no hand step.
7. **Old grades are kept beside new for this release**, the way the 1.0.2 id fixes were, with a changelog line.

## Module 1: Contract boundaries (one function, rewritten)

1. **One function decides every contract's seasons**, and everything uses it: the market model, the cost grades, `salary_cost`, `years_of_control`, the control feed and the Contract tab's links to GM Savant. A contract:
   - starts in its first season;
   - runs its length as signed, where the contract record has it (years, options, guarantees), else as the salary history shows;
   - ends at the earliest of: its signed length; a declined option (the option season isn't part of it); the player's next signing with **any** team; a waiver or release (what's left becomes dead money on the waiving team, not playing seasons);
   - follows the player through a trade for the seasons still left on it (Adam's Nov 29 rule: the team that signed it chose all of it).
2. **An extension adds seasons after the current contract.** It never shortens the one it extends.
3. **Invariants, tested on every contract since 1984-85:** no team-season salary row belongs to more than one contract; a contract's seasons are consecutive; where a contract total is on file, its seasons add up to it.
4. **Exact tests** (figures from the Contract tab's own salaries):
   - Tre Jones, SAS, July 2023: 2 seasons, 2023-24 and 2024-25, $19,000,000.
   - Tre Jones, CHI, July 2025: 3 seasons from 2025-26, $24,000,000, 2027-28 a team option.
   - Julian Champagnie, SAS, July 2023: signed 4 years, $12M; the 2026-27 option was declined, so 3 seasons, $9,000,000.
   - Julian Champagnie, SAS, June 2026: 3 seasons from 2026-27, $45,000,000.
   - Jakob Poeltl, SAS, Nov 2020: 3 seasons, $26,250,000.
   - Jakob Poeltl, TOR, July 2023: 4 seasons, 2023-24 to 2026-27, $78,000,000.
   - Jakob Poeltl, TOR, July 2025 extension: 3 seasons from 2027-28, $84,084,000.
   - Keep the existing cases passing: Kevin Love CLE July 2018 (an extension starting at the step), Blake Griffin LAC July 2017 (following the contract through a trade).
5. **Report:** how many contracts changed length, how many player-seasons were counted in two contracts before, and the ten biggest changes in `salary_cost`.

## Module 2: The market model, refit

1. **Minimum-salary seasons go into the fit, censored from below.** A minimum says the market would pay at most that, the mirror of max deals, which are already censored from above (Adam, Nov 25). Rookie-scale and two-way seasons stay out: the CBA sets those, not the market. Fit the two-sided Tobit.
2. **Candidate inputs**, each kept only if it lowers out-of-sample error under both protocols, and each known on the signing day:
   - what he was paid before (his previous contract as a share of the cap);
   - how he came in (two-way, undrafted, 10-day, waiver claim);
   - restricted or unrestricted free agent; years of service;
   - the squared projection term and position (already tested; retest with the new rows).
3. **Calibration gate (new; it must pass before anything ships).** Out of sample, grouped by deal type (minimum, negotiated, max) and by projection decile, the average grade a season must sit within ±10 points of zero. Show the actual numbers for every group, before and after. If a group can't pass, stop and tell me why rather than forcing it.
4. **"What the market would pay"** stays the same prediction floored at his minimum and capped at his maximum. A player whose real market was the minimum should read close to the minimum.
5. **Report:** the chosen model, its out-of-sample error by era against the current one, which inputs were kept, and the table above (real median pay against model, by projection band and deal type) redone with the new model.

## Module 3: Grade the whole contract, including seasons not played yet

1. **At the time:** every season of the contract is graded from the signing-day projection, which is already point-in-time, including seasons after 2025-26. For a future season, use the Contract tab's cap projection for the cap and the signing summer's price per point.
2. **As it turned out:** played seasons use what he produced; 2026-27 uses GM Savant's in-season value the way its in-season model already blends it; later seasons use today's projection. Mark the grade "in progress" until the contract ends, and say on the page what that means.
3. **`salary_cost`, `years_of_control` and `market_would_pay`** cover the whole contract.
4. **Report:** the 25 best and 25 worst contracts still running, by each grade. Poeltl's 2025 extension should be in the worst list. If it isn't, explain why.

## Module 4: The decision ledger

1. **A team's own draft pick signing his rookie-scale contract is not a re-signing.** Label it "signed draft pick", give it no separate grade (the draft grade already counts it), and carry the change through the page, the connector, the Data Room and every skill number.
2. **Signings, re-signings and extensions with a contract on file (2005-06 on):** the headline grades become the cost grades: value over what he was paid, over the contract's seasons, at the time and as it turned out. Value retained stays as a secondary column, renamed so it can't be read as a grade. Remove the stale "pending the Contract tab" flags wherever the contract is on file.
3. **Before 2005-06, or no contract on file:** as now, labeled "judged without salaries."
4. **Rerun the five repeatability tests** for free agency and re-signing on the new grades. A skill gets a percentile only if it repeats (the existing rule).
5. **GM Value Added:** re-signings are "shown, not added", so GVA should move only where Module 1 changed control years. Confirm it, and list any GM whose GVA rank moves more than 5 places, with the reason.

## Module 5: Report (nothing ships until Adam approves)

Write `pipeline/basketball/gm/CONTRACT_GRADES_REPORT.md` and end your session with a short version of it.

1. **Tre Jones, Julian Champagnie and Jakob Poeltl:** every contract each signed, before and after: seasons, total, market would pay, both grades.
2. **Smell test** (don't tune to it). For each, before and after, both grades, and say which still look wrong and why:
   Champagnie SAS 2023; John Konchar MEM 2020; Jalen Brunson NYK 2022 and his 2024 extension; Bradley Beal WAS 2022; Jordan Poole GSW 2022 extension; Tobias Harris PHI 2019; Zach LaVine CHI 2022; Rudy Gobert UTA 2020 extension; Mikal Bridges PHX 2021 extension; Nikola Jokić DEN 2022 extension; Jaylen Brown BOS 2023 extension; Paul George PHI 2024; Derrick White BOS 2024 extension; Poeltl TOR 2025 extension.
3. **Before and after:** the calibration table; the 20 best and 20 worst contracts all-time by each grade; Brian Wright's re-signing list.
4. **What changed where:** every page element, connector tool and Data Room column, and `CHANGED_EXPLAINERS.md` text for every changed stat, copied to `/Users/adamcohen/Basketball-Savant/contracts_work/` for Adam to read.
5. **The card note** "provisional while contract values finish loading": keep it only if it is still true, with the reason.
6. Open a PR from `gm-contract-grades`. **Don't merge it.**

**STOP.**

## Module 6: Release (only after Adam's go)

1. **Version: NBA GM Savant 1.2.0** (new: contracts still running are graded; fixed: the market model, contract lengths, rookie deals listed as re-signings). Changelog line. Old grades kept beside new for this release.
2. **Connector:** stay inside the 90,000-character cap in `tools/savant-mcp/check.mjs` (trim existing descriptions first and show what you cut); update `coverage.json`.
3. **Data Room:** `gm_decisions` columns and dictionary entries updated; add the contract's last season and an in-progress flag.
4. **Nightly jobs** (Mac lane and cloud) produce the new grades; the control room (`/control`) light still goes green.
5. Merge, deploy, and verify live: `nba_gm_decisions` for Brian Wright (re-signings), and the three players' rows through `savant_sql` on `nba.gm_decisions`.
