# Contract tab — Module 6 plan: feed GM Savant (Nov 25 2026)

Planned against `nba-gm-savant-1.0.2` (cd355e4), read through git only. No GM Savant file is edited until 1.0.2 is
merged. The contract between the two sides is the branch's `pipeline/basketball/gm/SALARY_SLOTS.md`:
- `salary_slots.py` is the one reader;
- every salary field already sits, null, in the page files, the Data Room and the connector;
- `ENABLED` is switched on by hand.

Module 6 fills that file's slots and moves the numbers it lists. Nothing downstream changes shape.

## What I found

1. **The field names match.** Our current files carry every field SALARY_SLOTS.md names:
   - `salaries_history.json`: br_id, season, team, cap_hit;
   - `team_payroll_history.json`: team_salary, tax_owed, line, dead_money_rows;
   - `years_of_control.json.gz`: br_id, team, date, season, seasons_left_with_salary;
   - `team_payroll_2026_27.json` and `contracts_current.json`.
2. **Identity is direct.** GM Savant's ledger names players `player:<br_id>`, the key our salaries use, so salaries
   join to decisions without a crosswalk. 1.0.2's id work (`grade.nba_id`: suffixes, shared names, the last 33 by
   minutes) changes which NBA id a player's value comes from. The market-price fit (step 3) must use 1.0.2's
   `nba_id`, so it reruns after the merge.
3. **Two defects on our side, to fix first:**
   - 2005-06: all 30 team-seasons have no cap line (`line` is null).
   - The cap lines don't map one-to-one onto GM Savant's five `APRON_STATUS` values. 2011-12 to 2022-23 have one
     "apron"; 2023-24 on have first and second.
4. **Years of control counts salaries only.** SALARY_SLOTS.md also counts the rights a team holds (restricted free
   agency, the rookie scale). Ours counts consecutive seasons with a salary on file, so it needs the restricted
   free agency rule from the CBA text.
5. **Coverage.** Team-seasons with complete salary coverage are under half before 1999-00, most from 1999-00, and
   25 or more of 30 from 2006-07. A season with only partial coverage would understate payroll, tax and control.

## Phase A: now, contract-tab files only (no GM edits)

1. **Fix 2005-06's cap line.** Then add `apron_status` to every team-season in GM Savant's five values:
   - "taxpayer" becomes "over the tax";
   - 2011-12 to 2022-23's single apron becomes "over the first apron" (the CBAs then had one; text cited);
   - 2023-24 on keep first and second.
2. **Years of control with rights.** For each player, team and date:
   - seasons under contract;
   - plus seasons the team holds him as a restricted free agent, from the CBA text (Art. XI), cited;
   - options marked for current contracts.

   Each row says whether that team's seasons have complete salary coverage. Where they don't, control is "not
   available", not a guess.
3. **Market price of value (spec 6.1),** a study script reading GM Savant's outputs read-only (`out/model_seasons.json`
   values, era-adjusted):
   - each season, dollars per Savant point, fit on verified salaries (tags two_source, rule_confirmed, hand_checked,
     cba);
   - negotiated contracts only, since rookie-scale and minimum salaries are set by rule, not by the market. Both fits
     reported.

   It shows the fit, and its error by CBA era (1984-99, 1999-2005, 2005-11, 2011-17, 2017-23, 2023 on). Output: a
   per-season price file with its interval, for `salary_slots.py`.
4. **Discount rate (spec 6.5),** measured, not applied:
   - the rate at which what teams commit on multi-year contracts best matches the projected value of the later
     seasons at that season's market price, with a bootstrap interval;
   - compared with the 5% in `gm5.RATES`. It doesn't change without your go.
5. **Cap outlook inputs (spec 6.6).** Each team's next three seasons:
   - commitments, with options marked;
   - cap space, tax and apron status, on the set 2026-27 lines, then 2027-28's reported projection (labelled
     projected, from the Contract tab's projection file);
   - "not set yet" beyond.

   Projected tax and apron lines only from a report or the CBA's growth rule, cited. Cap holds aren't modelled, and
   the card says so (full cap sheets come later).
6. **Coverage per GM spell.** Which of his team-seasons have complete salaries, so every salary number can say which
   seasons it covers (spec 6.7). A spell with none is "judged without salaries".

Each step adds to a dry-run report (`research/contract-tab/MODULE6_REPORT.md`) with the numbers it would hand over.

## Phase B: after 1.0.2 merges, in GM Savant's code

Each change runs `conserve.py`, `gm_replay.py` and `test_gm.py`; all must pass before the next.

7. **`salary_slots.py`:** the readers for `decision`, `season`, `spell` and `asset`, per SALARY_SLOTS.md section 2,
   plus the market price. `ENABLED` stays False until the checks pass.
8. **Years of control in the value (spec 6.4).**
   - `gm5.pv_rates`, `gm5.realized_rates` and `build_page.value_of`/`value_to` cap each player at
     `salary_slots.asset()`.
   - The walks-first rule gives way to contract end dates, and `ledger.py`'s inferred lapses are dated by the
     contract's end. 4,702 "left in free agency" decisions; ids stay (`grade.stable_id`).
   - Where control isn't available (coverage), the current rule stays and is labelled.
   - Report the all-time top and bottom 10 for left behind, inherited and GM Value Added, before and after.
     Conservation must still add up.
9. **Free agency and re-signing against cost (spec 6.2).**
   - Grade: value delivered minus cost at that season's market price.
   - Rerun the five repeatability tests on it: gm5's date halves, and repeat6's odd/even, stakes and spell tests plus
     the stakes-weighted version.
   - Re-signing gets a percentile only if it repeats against cost.
10. **Cap management (spec 6.3):** per spell, dead money created, tax paid per point of value, seasons over the
    tax and over each apron, and unused cap space. Complete-coverage seasons only, each with its seasons listed.
11. **Cap outlook card** on active GMs, from step 5's inputs.
12. **Text (spec 6.8):**
    - explainers `cap`, `fa`, `resign`, `left`, `left_fa`, `trades_out`, `style` and `gva`'s limits, plus a new
      value-per-dollar one;
    - `build_page.NOTES`;
    - the connector's "Salaries" line.

    I send you the changed explainers to read before anything else moves.

**STOP** for your go, then Module 7: checks, GM Savant 1.1.0, changelog.

## Decisions for you

1. **Where the GM edits happen.** After 1.0.2 merges: merge main into `contract-tab` and make them there (one branch
   for the tab and GM Savant 1.1.0). The alternative is the gm-savant worktree, which the GM session is using.
   Recommended: contract-tab.
2. **Grades against cost.** SALARY_SLOTS.md says the free agency and re-signing grades "stay value-only, unless
   Adam decides otherwise"; the spec asks for value minus cost. Replace the grade, or show cost-adjusted beside it?
   Recommended: beside it, and use it for the re-signing percentile test.
3. **Coverage rule.** Salary numbers only on team-seasons with complete coverage (most teams from 1999-00), and the
   current rule elsewhere, labelled. Or a cut-off season for everything. Recommended: per team-season.
4. **The pre-2023 apron** as "over the first apron". Recommended: yes, with a note that the CBA then had one.
5. **Heavy jobs.** Phase A's scripts are light (seconds). Phase B rebuilds GM Savant, so it runs only when the GM
   session isn't. Who runs those rebuilds?
