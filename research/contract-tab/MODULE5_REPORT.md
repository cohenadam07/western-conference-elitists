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

## Open, for you to decide or for later modules

1. **Projected caps.** Future seasons show "cap not set yet" rather than a share of a projected cap; the spec asks for
   projections marked as such. A projection would need a source: an NBA release, or a reported league projection.
   Which would you accept?
2. **Contract history.** Earlier contracts come from GM Savant's ledger signings. Extensions are not in the ledger,
   so a rookie deal and its extension show as one row (Isaac 2017: "9 seasons"). The tab says so.
3. **Veteran extension windows.** They show when the window opens; the closing rule is not in the rules engine yet.
4. **Trade bonuses** have no source, as before.
5. **The 2026-27 trade deadline** is not on file, so the aggregation wait's deadline exception isn't applied (the
   sentence says so).
6. **Years of service** are estimated from seasons played (said on the tab).
7. **The salary stats have no explainer yet,** and version numbers and What's New are not done. Module 7, unless you
   want them now.
8. **Data:** the per-player and per-season files (about 25 MB, 3,300 files) are committed under `public/contracts`;
   the refresh rewrites only what changed.
