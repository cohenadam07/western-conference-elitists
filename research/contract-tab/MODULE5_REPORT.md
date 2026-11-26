# Contract tab — Module 5: the tab, player pages, Leaderboard Builder, connector, Data Room, refresh (Nov 25 2026)

Branch `contract-tab` (main merged in first, a91c395), commits 833bde4 to cf1c3ec. Nothing merged or deployed.
Local preview: `cd public && python3 -m http.server 8788`, then
http://127.0.0.1:8788/basketball-savant.html?p=1629029&tab=contract.

## Before the module: your audit answers

All done and committed (59fe68b):
- **New Orleans 2002-13:** its rosters were filed under NOH/NOK, apart from its salaries; fixed.
- **Team names and codes** are now those of the season (New Jersey Nets, Seattle SuperSonics...).
- **Shown numbers:** every one now equals a source or carries its reason. Jarron Collins shows Bender's counted amount
  as its own source, with the rule beside it.
- **Labels:**
  - Kessler and 1,162 others are labelled dead money.
  - Buckner is marked partial.
  - Morris is hand-checked.
- **The audited 40 are frozen**, so their numbers keep pointing at the same rows.
- **The nightly rule** has your guards, and its own tag: `auto_switched`.

## What is built

1. **The tab.** A Profile / Contract tab strip on the player card; Profile is the card as it was.
   - **Loading:** the Contract tab loads one small file per player (3,214 players, 5.9 KB on average) when it is
     opened, and follows the card when the player changes.
   - **Sections, top to bottom:**
     - headline: salary, share of the cap, league and position rank, years and dollars left, free agency, with the
       earlier summer if an option is declined;
     - year by year: options with their status and deadline, guarantee, dead money and two-way labels; a future
       season's share says "cap not set yet";
     - apron implications: his team's line drawn against the cap, tax and aprons, then the engine's sentences;
     - extension eligibility;
     - next summer's free agency and Bird rights, when the deal ends this season;
     - dead money elsewhere;
     - contracts;
     - salary history, with "not available" for seasons before the first verified one;
     - a credit line linking every threshold and its source.
   - **Verification:** every salary carries its tag. Tapping it shows which figure it is, each source with its link,
     any reason it differs, and the date checked. Every rule sentence opens its CBA section and page.
   - **No contract:** a retired or unsigned player gets his history only (Michael Jordan).
   - **Phone:** checked at the narrowest width Chrome allows (500 px). No page-level side scroll, tables scroll in
     their own panel with the season pinned, 40 px tap targets, no console errors.
2. **Apron sentences, from the rules engine:**
   - whether his salary can be combined (and from when, after a trade);
   - how much can come back, tested on Team Salary after the trade. The expanded exception and the $250,000 cushion
     only up to the first apron; a team over it takes back only what it sends; a hard cap below that.
   - any hard cap and the move that triggered it (from Hoops Rumors' list, stored as facts);
   - any trade wait and when it lifts;
   - the poison-pill amounts for an unstarted rookie-scale extension (Wembanyama: $44,861,374).
3. **Player pages:** 431 pages under contract carry this season's salary, share of the cap and a short table, linking
   to `?tab=contract`. The average page went from 8,813 to 8,868 bytes (budget 9,500). The checks pass (10).
4. **Leaderboard Builder:** Salary and Share of cap can be ranked on, shown as columns and filtered (a $M range).
   - **Colour:** neutral, since they are context, not quality.
   - **Data:** loaded per season only when used (43 files, 0.5 MB).
5. **Connector:**
   - **Player tools:** `nba_get_player_profile` (groups all and context) and `nba_player_career` return a `contract`
     block:
     - the contract, year by year, each with its tag and sources;
     - the team line;
     - the apron sentences, each with its CBA section;
     - extension eligibility;
     - the salary history.
   - **savant_query:** `salary` and `cap_share` fields (filter, sort, group, sum), listed by `list_stats`.
   - **Size:** up-front text 81,380 → 81,548 characters (+168). No trims were needed: main is far under both the
     90,000 in your spec and today's 91,000 cap.
   - **Checks:** 21/21, query 22/22, coverage and exam pass.
6. **Data Room:** `nba.salaries` (player-season-team, 1984-85 to 2031-32, 20,381 rows), `nba.team_payroll`
   (1,193 team-seasons) and `nba.cap_thresholds` (43 seasons, each line with its source). Every column is in the
   dictionary with what, unit, source and first season. Site-hosted like GM Savant's tables (5.5 MB). Catalog,
   coverage and a connector check updated; the Data Room checks pass (10).
7. **Refresh:** `refresh.sh` / `refresh.py`, a Mac job (Basketball-Reference refuses the cloud).
   - **When it runs:** it wakes every three hours and runs once a day, or every wake in the draft, free-agency and
     trade-deadline windows.
   - **One run:**
     - Basketball-Reference's 30 contract pages at 10 s a page. A 403 or 429 writes a hold file and stops reading
       BR until you delete it.
     - ESPN rosters, and future seasons only for contracts that changed.
     - Module 2 rebuilt, with the nightly ESPN rule.
     - The changes listed player by player.
     - Module 4's checks re-run, naming any new finding on a changed contract.
     - The tab's files rebuilt, pushed to main, a status line written and a Control Room check-in.
   - **Control Room:** `contracts-refresh` is in the feed with its schedule, on the map and on the timeline; its
     light's time is its last check.
   - **Tested** end to end from the cache (no requests): a due run, a not-due run and the low-disk failure path.
   - **The launchd job is written but not installed** (`launchd/com.wcehoops.contracts-refresh.plist`); it does
     nothing until the tab is on main.

## Fixed on the way (outside the tab)

- **The Control Room check was failing on main:** GM Savant's launch left four of its jobs off the timeline. They are
  now on it, and `gm-mac-pull` is on the map. The /wce mod keeps its own copy of draw.ts, which needs the same two
  lines (I did not touch the mod).
- **The shared fetcher** now has a `fresh_only` option, so a refetch that fails reports its own status instead of
  silently returning the cached page. Without it the refresh could never see a 429.

## Your Module 5 decisions (Nov 25), in code: 1ab649d and after; not rebuilt yet

1. **Projected caps:** 2027-28 uses the league's projection of $176,000,000, reported Sept 13, 2026 (The Athletic,
   via [NBC Sports](https://www.nbcsports.com/nba/news/nba-informs-teams-of-slight-increase-in-salary-cap-projection-for-2027-28-season-to-176-million);
   it was $174M on June 30). The share is labelled projected and shown with the share at the 10%-a-year ceiling,
   $181,457,100 (`cap_growth_limit`, 2023 Art. VII s.2(a)(6), p.199). No projection was found for 2028-29 on, so
   those seasons still say "cap not set yet". Stored in `data/cap_projections.json`.
2. **Rookie deal vs extension:** split by the rookie-scale term in the CBA texts. These differ from "2 + 2 from 1999":
   - 1995-97 drafts: 3 seasons (`rookie_term_1995`, 1995 CBA p.107).
   - 1998-2004 drafts: 3 seasons plus a team option for the 4th (`rookie_term_1999`, 1999 CBA p.93).
   - 2005 drafts on: 2 seasons plus two team options (`rookie_term_2005`, 2005 CBA p.231; the same in the 2023 CBA,
     p.314).

   Each season must fit the scale for his pick (80-120%, or from 2017-18 the minimum it is raised to); otherwise it
   says "not available". Isaac 2017 now shows a 4-season rookie deal and a 5-season, $92.2M extension.
3. **Trade deadline:** Thursday, Feb 11, 2027, 3:00 p.m. ET, from
   [Hoops Rumors' report of the league's key-dates list](https://www.hoopsrumors.com/2026/10/key-in-season-nba-dates-deadlines-for-2026-27.html)
   (`data/calendar_2026_27.json`). It is used in the aggregation sentence and the refresh's busy window (Feb 4-11).
4. **Years of service vs minimum salaries (revised):** checked only on minimum deals: a contract Basketball-Reference's
   note calls a minimum, or one reported as signed with the minimum exception (`data/signings_reported.json`).
   - Sion James and Ryan Kalkbrenner (33rd and 34th picks, 2025) signed four years, about $9.97M, with the
     second-round exception. Their salaries only equal minimum amounts, so they are not checked. Module 2 now takes
     how a contract was signed from that file ahead of the salary-amount guess, so they stop being typed "minimum"
     at the next rebuild.
   - Mo Bamba: the salary was wrong, not his years of service (your hand check: Salary Swish, Fanspo). Hand-checked
     at $3,506,659 for 2026-27 (the 8-year minimum) with a $3,700,320 team option for 2027-28. Both equal the
     2026-27 scale (8-year row, year 1; 9-year row, year 2). Hand checks can now set an option.
   - Only 2 current contracts qualify today (both agree). Most minimum deals are typed from the salary amount alone,
     because Basketball-Reference's notes rarely name the exception.
4b. **Basketball-Reference-only minimum figures vs the scale:** 86 current minimum deals; for 52, the 2026-27 figure
   comes from Basketball-Reference alone. Each figure, 84 counting later seasons, was priced against its first
   season's scale (Art. II s.6(a), p.57), at his years of service that season and his contract year. A mid-season
   signing is prorated (new rule `minimum_prorated`, Art. I s.1(kk)(ii), p.29). Mismatches:
   - Mo Bamba 2026-27 and 2027-28: the 7- and 8-year rows, one row low in both seasons. Fixed by your hand check.
   - Jonathan Isaac 2026-27: $10,449,421, two contracts added together. Already hand-checked. (Our count says 7 years
     against his 9: the estimate misses 2020-21 and 2021-22, injured seasons with no box-score line.)

   Mason Plumlee's $2,139,724 looked wrong and is right: the 2-year amount for 152 of 174 days (signed Nov 11).
   Module 2 now has prorated minimums, so it will be `rule_confirmed` after the rebuild.
4c. **Season dates (found on the way):** Module 2 read ESPN's season start as Oct 19 (a flat 8-hour shift on a UTC
   stamp; October is Pacific daylight time). It is Oct 20, which is 174 days. This affected 15 mid-season two-way
   prorations (denominator 175), and the tab's rookie-extension window would have closed a day early. Both now use
   the Pacific date or the sourced calendar.
4d. **Years of service, recounted (your rule):** a season before 2026-27 counts if he played a game, or a salary for
   that team and season is on file that is neither dead money nor two-way pay, and GM Savant's ledger doesn't show him
   off that team for the whole regular season (signed after it, or a camp cut, buyout or retirement before it).
   - **Two-way contracts** count only through games. A two-way player is on the Active or Inactive List only while
     he provides services to the NBA team (`two_way_roster`, Art. XXIX s.3(a), p.454), and a year needs one day on
     one of those lists (`years_of_service`, Art. I s.1(iiii), p.37). A two-way player who was active but never
     played is missed: game-by-game actives aren't on file. The February 2 test on p.108 is for benefits only.
   - **What the guards caught:**
     - A trade of draft rights is not a roster spot (Krejčí 2020-21).
     - A 10-day with no salary on file doesn't count (Nance 2022-23); his minimum says it wasn't credited.
     - GM Savant's inferred lapses ("no games") are not proof he left (Collins, POR 2020-21).
     - Retirement ends a stint like a waiver (Rubio).
   - **Changes:** 24 of 533 current players, every one an injured season under contract: Simmons 7→9, Embiid
     10→12, Klay Thompson 13→15, Isaac 7→9, and one each for 20 others. Full list:
     `/private/tmp/claude-501/-Users-adamcohen-western-conference-elitists/4c156e4e-720f-42ed-9fbd-8399174c7ced/scratchpad/yos_audit.txt`.
   - **Minimum check rerun:** 81 minimum deals (the 86 less 5 extension records whose "minimum" was an amount guess:
     Queta, Walsh, Larsson, Ighodaro, Shead). 138 figures checked, with Bamba's hand-checked figures; 1 mismatch:
     Dominick Barlow (PHI) 2026-27 $3,415,000, from two sources, which is no minimum amount, though Basketball-
     Reference's note calls his Feb 5, 2026 signing a minimum. Probably a newer deal the note doesn't show; for a
     hand check.
   - **Barlow (your answer):** $3,415,000 is right; the "minimum" label was wrong. He signed 2 years, $6,830,000 on
     Feb 5, 2026, and the 2026-27 team option was exercised June 29, 2026 (PhillyVoice / The Athletic; Salary
     Swish). Tagged hand_checked with the option shown as exercised on that date. He is now a reported non-minimum
     signing, so Module 2 types him as a veteran deal with its length and total, and he is out of the minimum
     check. Our years of service: 4 (2022-23 to 2025-26, all played), the same as Salary Swish. Rerun: 80 deals,
     137 figures, 0 mismatches.
   - **Also fixed:**
     - Retirement now labels later pay as dead money in Module 3 (Rubio, CLE 2024-25 on).
     - Module 2 types his $424,672 as dead money, not a current contract.
     - Module 2 no longer guesses how an extension was signed from the season before it.
5. **Veteran extension window:**
   - Opens: as before (s.7(a)(1), p.274-275).
   - Closes: no sentence in the CBA closes the window. The season-counting rule (s.9(a)(1), p.290) provides for an
     extension signed "from the end of a Season through the immediately following June 30", so the window is read
     as closing June 30 after his final season. The rule's wording on the tab says so.
   - More than a year before the new term: off-season only (July 1 to the day before the season; s.7(a)(1), p.274).
6. **Trade bonuses:** unsourced, as agreed. **Hold file:** GM Savant's fetch.py is untouched; the GM session adds
   the check in 1.0.2.
7. **Hartenstein 2026-27:** hand-checked ($23,148,148; OKC declined the $28.5M team option and re-signed him for 3 years, $75M; [Hoops Rumors](https://www.hoopsrumors.com/2026/06/thunder-isaiah-hartenstein-agree-to-three-year-deal-2.html)). Rule-supported rows: 12 → 11.
8. **Nightly rule:** a new guard. If Basketball-Reference's figure still equals the previous run's figure for a
   contract signed before the window, the row is held for a hand check.

## Still open

1. **The salary stats' explainer, version numbers and What's New:** Module 7.
2. **Data:** the per-player and per-season files (about 25 MB, 3,300 files) are committed under `public/contracts`;
   the refresh rewrites only what changed. They carry the items above only after the next rebuild.
