# Contract tab — Module 0: audit and source test

Report only; nothing built. Branch `contract-tab` (worktree `.claude/worktrees/contract-tab`, from
`origin/main` 76ca3a7). Every page fetched is cached under `~/Basketball-Savant/cache_contracts/`
(712 pages; sha1-of-URL files, never in the repo). Probe scripts: `research/contract-tab/module0/`.
Run date: 2026-11-23.

## 1. What exists, and what the Contract tab can reuse

| piece | where | reuse |
|---|---|---|
| Player card | `~/Basketball-Savant/page.template.html` (428 KB) -> `build_page.py` -> `public/basketball-savant.html`. The template lives only in the Basketball-Savant project, not in this repo. | Its section components (`col`, `col-h`, `ctxrow`) and the Breakdowns panel's tab strip (`xp-tabs`, `role="tab"`). |
| Lazy per-player files | `savant-ext/p/<id>.json` (2,859 files, 28 MB), fetched by `extGet()` only when a profile opens | The model for `contracts/p/<nba id>.json`. |
| Player pages | `scripts/lib/player-pages.mjs`, ~8 KB a page, rebuilt each deploy from `savant-data.json` | Add a salary line and a short table; keep inside the size budget in `tools/players/check.mjs`. |
| Connector | `api/mcp.js`, `api/_basketball*.js`, `api/_query.js`; cap in `tools/savant-mcp/check.mjs` (< 90,000 characters of tool names, descriptions and inputs) | `nba_get_player_profile`, `nba_player_career`, `savant_query` / `list_stats`. GM Savant (unmerged) leaves 119 characters, so trims come first. |
| Data Room | `DATA-ROOM.md`, `pipeline/dataroom/catalog.py`, `public/dataroom/dictionary.json`; small tables in `public/`, large ones as `dataroom` release assets | `nba.salaries`, `nba.team_payroll` and `nba.cap_thresholds` are all small enough for `public/`. |
| Identity | `br_crosswalk.canonical_id(br_id, name)` (BR id -> NBA person id via nba_api's static list; ~38 collisions keep `br:<id>`), `namematch.Matcher`, `pipeline/accents.py` | GM Savant already uses `canonical_id`; contracts would do the same. |
| Control Room | `api/_status.js` (POST check-ins, `.github/scripts/control-room.sh`), lights in `connector-freshness.yml` | One new job id and one light. |
| GM Savant ledger | `.claude/worktrees/gm-savant/pipeline/basketball/gm/out/` (`br_tx.json` 29,864 transactions; `ledger_events.json` 41,340 events), keyed on BR ids | Transaction record and identity (section 5). |

## 2. The card

1. **The card has no tab strip.** It is one long stack: Offense/Defense percentiles, Shot chart,
   Value, guard matchups, play types, Breakdowns, with/without, comps, role, rotation. Only
   Breakdowns has tabs. A "Contract tab" needs one of two things: a new top-level tab strip
   (Profile | Contract), a real change to the card, or a Contract section in the stack. This is
   your call at Module 5; nothing in the data work depends on it.
2. **Page data can't grow.** `savant-data.json` is 74 MB, near GitHub's 100 MB file limit, and it
   is the site's main bandwidth cost. Contracts go in their own small files: one per player
   (fetched when the profile opens) plus a league index (salary, % of cap) for the leaderboard.
3. **Which lane carries it.** Contracts change on transactions, not games. The best fit is a
   separate daily job that rebuilds only players whose source records changed. It can run in the
   cloud (ESPN's API and BR both answer from GitHub's runners, as the GM Savant cloud run shows)
   with the Mac as fallback, publishing files and checking in a Control Room light. It should not
   live inside the slate-driven `cloud_run.sh`.

## 3. Source test on 40 players

Thirty current players covering the hard cases: max (Curry, Jokić, Tatum); rookie scale
(Wembanyama, Flagg, Harper, Holland II); rookie extensions (Holmgren, Banchero, J. Williams);
extensions not yet started (Gilgeous-Alexander, Booker, Bridges); mid-season trades (Jaren
Jackson Jr., Harden, Garland, Šarić); waived with dead money (Lillard, Ayton, Clarkson);
two-way and conversions (Austin, Spencer, Jenkins); a minimum (Westbrook); name traps (Butler
III, Pöltl, Herbert Jones); 2026 class (Philon Jr.); veterans (Durant, LeBron). Ten retired:
Jordan, Olajuwon, Stockton, Elie, O'Neal, Bryant, Ben Wallace, Duncan, Nowitzki, Korver.

### Per source

| source | answered? | has the 40 | how far back | fields | full-pull requests |
|---|---|---|---|---|---|
| **HoopsHype** | **402 "Access Restricted"**, stopped | — | — | — | — |
| **Spotrac** | **403**, stopped | — | — | — | — |
| **balldontlie** | 401: `BALLDONTLIE_API_KEY` not set | not tested | — | — | — |
| **ESPN core API** (`sports.core.api.espn.com/.../athletes/<id>/contracts`) | yes | 37 (not Elie, retired 2001; not Austin, a 2026-27 two-way; not Philon Jr., 2026 class) | partial 1996-97 to 1999-00 (Shaq 1996-97, Kobe 1999-00, Duncan only from 2000-01); dependable from 2000-01 | salary (one figure: cap hit or cash isn't stated); incoming/outgoing trade value; poison pill; minimum-exception flag; trade restriction; years and salary remaining. **Option type, Bird status and trade kicker are present but empty in all 383 records.** | ~20,400 (14,569 player-seasons since 1996-97, plus one list and one id lookup per player) ≈ 23 h at 4 s |
| **Basketball-Reference** (checker) | yes | 38 (not Austin, Philon Jr.: no salary table yet); a contract table for 26 of 30 current | 1984-85 for stars (Jordan $550,000) | season salary (its footnote: "a mixture of salaries and cap figures"); per-team rows for traded and waived players (dead money included); current contract with option classes and a free-text note (signing date, kicker) | ~1,260 team-season pages (30 × 42) + 30 contract pages ≈ 1.5 h |
| **Patricia Bender** (`eskimo.com/~pbender`) | yes | 20 (everyone active in her years) | 1988-89, 1990-91 to 2015-16 (**no 1989-90 file; 1994-95 is a top-25 list only**) | salary per player and team; notes (released, minimum, rookie scale); lockout years 1998-99 and 2011-12 carry a second "paid" figure (contract vs cash) | 27 (all fetched) |
| **ShamSports** (Mark Deeks) | yes | 25 of 30 current (no Harden, Westbrook, Šarić, Austin; "Herbet Jones" misspelled) | 2026-27 and future seasons only | cap figures by year; options, guarantees, trade bonus, rookie scale, stretch flags, dead money; **no two-way contracts** | 31 (all fetched) |
| **Hoops Rumors** (signing reports) | yes | trackers checked for 5 of the extensions; all present | per-season trackers (extensions, two-ways, draft-pick signings, non-guaranteed, free agents), each linking the original report | years, total, options, kicker %, start season, partial guarantees, linked story; not year-by-year dollars | ~8 trackers × ~14 seasons ≈ 110 |

### Agreement to the dollar (40 players, 469 player-seasons)

- 433 player-seasons have two or more sources. **349 agree to the dollar; 84 don't.**
- Why the 84 differ:
  - 26 by under 0.1%: $1–$50 rounding (Jokić 2022-23 $33,047,804 vs $33,047,803).
  - 32 by under 6%: cap hit vs cash, incentives, or a % of scale. Flagg 2025-26 is ESPN
    $14,386,320 vs BR $13,825,920. Holmgren, Banchero and J. Williams 2026-27 are $41,500,000
    at ESPN and BR but $41,240,250 at ShamSports, which looks like a cap projection.
  - 7 from mid-season moves and waivers: BR adds every team's row, including dead money; ESPN
    holds only the current team's contract. Westbrook 2022-23: BR $46,791,220, ESPN $495,955.
  - 19 large, mostly ESPN filing a season's figure under the wrong year. Curry 2017-18: ESPN
    $37,457,154 (his 2018-19 figure) vs BR $34,682,550. Tatum 2022-23: ESPN repeats his
    2021-22 figure. Butler and Westbrook show the same pattern. Also two 2026-27 lags: Harden
    is ESPN $42,317,308 vs BR $30,647,619 (a new deal), and Lillard is ESPN $13,398,000 vs BR
    $22,516,603 (BR adds Milwaukee's stretched money).

## Your three questions

### (1) ShamSports' last-updated date

**There is none.** No page carries a modified date, an "as of" line or a timestamp. Judged by
content instead: every standard signing since 2026-07-01 in GM Savant's transaction record whose
player is still with that team.

| signed in | on ShamSports | missing |
|---|---|---|
| July 2026 | 115 | 15 |
| August | 2 | 9 |
| September | 6 | 9 |
| October | 7 | 1 |
| November | 0 | 2 |

Misses include Curry's extension (2026-09-25; ShamSports still shows 2026-27 only, while BR shows
2027-28 $55,700,000 and 2028-29 $60,156,000) and Kuminga's Minnesota signing (2026-09-03;
ShamSports lists him at Atlanta). **Verdict:** an undated mid-2026 snapshot with scattered later
edits. **Not counted as a current source.** At most an undated cross-check, never the second
source on its own.

### (2) Did Basketball-Reference's older salaries come from Bender?

**Yes, through 2012-13 at least.** Whole-league test, BR team pages vs Bender's files:

| season | names both list | equal to the dollar |
|---|---|---|
| 1990-91 | 339 | **338 (99.7%)**, all 338 at Bender's round-thousand figures |
| 1996-97 | 407 | **407 (100%)** |
| 2005-06 | 490 | **490 (100%)** |
| 2013-14 | 413 | 337 (81.6%) |

With ESPN as referee (40 players, 2000-01 to 2015-16): where the three sources don't all agree,
**BR sides with Bender 42 times and with ESPN twice**. Season by season in the sample, BR equals
Bender in every case through 2012-13 (11/11 that year), then 10/11, 10/12 and 11/14 in
2013-14, 2014-15 and 2015-16. Two independent compilations don't agree like that: ESPN and
Bender agree on only 70% of the same player-seasons. **How I judged independence:** sources count
as one if, across a whole league, they agree to the dollar almost everywhere, including one
compiler's rounding and quirks, and side together against a third source. They count as two if
their disagreements are scattered and run both ways.

So, before 2013-14, **BR and Bender are one source.**

### (3) Seasons by number of independent sources (HoopsHype and Spotrac out, ShamSports not counted)

| seasons | independent sources | what they are | note |
|---|---|---|---|
| 1984-85 to 1987-88 | **1** | BR | stars only; BR doesn't say where these came from |
| 1988-89 | **1** | Bender (BR = Bender) | |
| 1989-90 | **1, partial** | BR: an Orlando Sentinel clipping | 64 players at $1M+, per the Sports Reference blog (the blog page refused us, 403; the detail comes from the search engine's summary of it) |
| 1990-91 to 1993-94 | **1** | Bender (BR = Bender) | |
| 1994-95 | **1** | BR (Bender has a top-25 list only) | BR's source for this season isn't stated |
| 1995-96 to 1998-99 | **1** (+ rules for some) | Bender (BR = Bender) | the rule layer verifies 10–28%, see (4) |
| 1999-00 | **1–2** | Bender + ESPN where ESPN has him | ESPN patchy before 2000-01 |
| 2000-01 to 2012-13 | **2** | ESPN + Bender | BR is not a third |
| 2013-14 to 2015-16 | **2, with BR partly a third** | ESPN + Bender + BR | BR 82% equal to Bender |
| 2016-17 to 2025-26 | **2** | ESPN + BR | 89% exact agreement in the sample; misses look like different measures |
| 2026-27 | **2** (+ reports) | ESPN + BR, Hoops Rumors for deal terms | the 2026 class and two-ways: BR only, or none yet |

Two sources existing is not two sources agreeing. Where both exist, they agreed to the dollar on
70% of player-seasons in 2000-01 to 2015-16 and 89% in 2016-17 to 2025-26. The rest are
"disputed" until a third source or a rule settles them.

### (4) What the rule layer alone can verify before 2000

Rules read from the CBA text: a section-by-section transcription at atlhawksfanatic.github.io,
with scans of the 1995 and 1999 agreements in its `research/CBA` folder (the 1999 agreement is
also on ipmall.info).

- **1995 CBA §2.6 minimum:** $225,000 in 1995-96 and $247,500 in 1996-97. From 1997-98 it is the
  prior season's figure times the greater of 1.10 or BRI growth, so **1997-98 needs the audited
  BRI figure, which the text doesn't hold** (an NBA release would fix it).
- **1999 CBA Exhibit C:** minimum by years of service, 1998-99 to 2004-05.
- **Rookie scale:** 1995 CBA Exhibit B (1995-96 to 2000-01 tables) and 1999 CBA Exhibit B (1998-99
  to 2004-05). Each is a per-pick table, but a first-round pick may sign for 80–120% of scale.
  **The rule bounds a rookie salary; it fixes it to the dollar only at exactly 80%, 100% or
  120%.** Whether a salary at exactly 120% earns the `cba` tag is a call for you.
- **No CBA text found for 1988-89 to 1994-95** (the archive starts with 1995).

Bender's salaries that equal a rule value to the dollar (years of service approximated as prior
seasons with a box-score line, flagged):

| season | salaries | = minimum | rookie at exactly 80/100/120% | rookie in the 80–120% band only | verifiable by rule |
|---|---|---|---|---|---|
| 1988-89 to 1994-95 | 1,893 | — | — | — | **0** (no CBA text) |
| 1995-96 | 462 | 44 | 3 | 16 | **47 (10%)** |
| 1996-97 | 418 | 60 | 4 | 24 | **64 (15%)** |
| 1997-98 | 452 | (needs BRI) | 72 | 6 | **72 (16%)** |
| 1998-99 | 441 | 102 | 22 | 47 | **124 (28%)**; lockout, so pay was prorated |
| 1999-00 | 537 | 49 | 76 | 5 | **125 (23%)** |

So **432 pre-2000 salaries (10% of the 4,203 salaries in 1988-89 to 1999-00; 19% of 1995-96 to 1999-00)** can be
tied to a rule. Every one of them is still a Bender number that the rule confirms, not a
second compilation.

### (5) 1990s newspaper salary lists in free archives (tested, not collected)

| tried | result |
|---|---|
| Seattle Times archive, 1990-08-26 (a Peninsula Times Tribune story) | **Free and readable. About 100 players with team and figure for 1990-91.** It disagrees with Bender on 65 of 97 matched players because it prints contract averages, not that season's salary (Perkins $3,166,666 = $19M ÷ 6). Independent, but it confirms deals, not season salaries to the dollar. |
| Deseret News, 1992-12-20 (AP summary of a Dallas Morning News report) | Free; top earners and team payrolls only, not a full list. The Dallas paper itself isn't in a free archive I found. |
| Sports Business Daily, 1997-11-10 (team payrolls, credited to the Detroit News) | Page loads but its figures didn't come through; team totals only. |
| Usenet (rec.sport.basketball.pro on Google Groups) | Readable, but the salary threads are **Bender's own posts**, so they're the same source. Might fill her missing 1989-90 and 1994-95 files; not tested. |
| Orlando Sentinel, LA Times, Chicago Tribune archives | Searches found no full-list pages. The Orlando Sentinel page on newspapers.com is behind a paywall. |

**Verdict:** a free independent second source for 1990s season salaries wasn't found. What's
free gives contract averages or top-earner lists. Full lists may exist in paid archives
(newspapers.com, NewsBank) or library microfilm, and whether to try them is your call.

## 5. The transaction record (GM Savant's ledger)

Covers what contracts need **for dates, teams, identity and contract type in words**:
- 12,418 signings with type (free agent, multi-year, 10-day, two-way, Exhibit 10, rest of season),
  254 extensions, 165 two-way conversions (2017-12 on), 7,097 waivers, 143 claims. Dated (29
  approximate), sourced to BR, BR ids mapped to NBA person ids through `canonical_id`.

**Gaps:**
1. **No dollar figures** (66 transactions state any, all since 2011-12).
2. **Option decisions**: none (the 15 "option" hits are draft-pick wording).
3. **Qualifying offers, offer sheets, matches**: 0 / 1 / 1. RFA status needs another source.
4. **Buyout vs waiver**: not told apart (2 mentions). **Stretch decisions**: none.
5. **Sign-and-trade**: 11 in BR's text; GM Savant found 26 via ESPN wording (missed Grant Hill 2000).
6. **Extensions aren't ledger events** (no asset moves); they sit in `br_tx.json` only.
7. Guarantee dates and partial guarantees: none.
Sources for gaps 2–7: BR contract tables (options, current only), Hoops Rumors trackers (options,
QOs, extensions, non-guaranteed, from about 2012), ESPN's trade-value fields.

## 6. Recommendation

1. **2000-01 on:** ESPN + Bender (to 2015-16), then ESPN + BR (2016-17 on). A season tags
   `two_source` when they agree; otherwise `disputed` with both kept. BR is the checker before
   2013-14 but never the second source there.
2. **1988-89 to 1999-00:** Bender is the single source (BR is the same data). Tag `reported`, or
   `cba` where a rule fixes the number (the 432). The page caveat would read: "one source;
   checked against the CBA where a rule sets the number".
3. **1984-85 to 1987-88, 1989-90, 1994-95:** BR only, partial, origin not stated. These seasons
   would be "reported (one source, origin not stated)" or "not available". This is your call.
4. **Current contract terms** (options, guarantees, kickers, extension starts): BR contract tables
   + Hoops Rumors trackers. ESPN's option, Bird and kicker fields are empty and can't be used.
5. **Not available:** cash vs cap hit for most seasons (except the two lockout years in Bender);
   incentives; signing dates before about 2012 beyond BR's transaction date; two-way salaries
   before ESPN or BR carry them; any salary for the 2026 class until BR or ESPN post it.

## Open questions for you

1. ShamSports: drop it, or keep it as an undated cross-check that never counts as a source?
2. Pre-2000 single-source seasons: show as "reported (one source)", or "not available"?
3. Does a rookie salary at exactly 80/100/120% of scale count as `cba`?
4. Paid newspaper archives for a 1990s second source: try, or leave?
5. `BALLDONTLIE_API_KEY`: set it if you want that source tested.
6. Card layout: a new top-level tab strip, or a Contract section in the stack?

## Sources

- ESPN core API, e.g. https://sports.core.api.espn.com/v2/sports/basketball/leagues/nba/athletes/3975/contracts
- Basketball-Reference, e.g. https://www.basketball-reference.com/players/c/curryst01.html, https://www.basketball-reference.com/teams/ATL/1991.html
- Patricia Bender, https://www.eskimo.com/~pbender/ (misc/salariesNN.txt)
- ShamSports, https://www.shamsports.com/salaries
- Hoops Rumors, https://www.hoopsrumors.com/2025/07/2025-26-nba-contract-extension-tracker.html
- 1995 CBA (transcription), https://atlhawksfanatic.github.io/NBA-CBA-1995/rookie-scales.html, https://atlhawksfanatic.github.io/NBA-CBA-1995/uniform-player-contract.html
- 1999 CBA, https://atlhawksfanatic.github.io/NBA-CBA-1999/minimum-annual-salary-scale.html, https://atlhawksfanatic.github.io/NBA-CBA-1999/rookie-scales.html, https://ipmall.info/sites/default/files/hosted_resources/SportsEntLaw_Institute/1999NBA_NBPA_CBA.pdf
- Scans: https://github.com/atlhawksfanatic/atlhawksfanatic.github.io/tree/master/research/CBA
- Sports Reference blog (403 to us): https://www.sports-reference.com/blog/2017/01/1989-90-nba-salaries-added-to-basketball-reference/
- Seattle Times archive, 1990-08-26: https://archive.seattletimes.com/archive/19900826/1089682/nba-salary-average-1-million----bigger-contracts-mean-more-players-will-want-to-be-taken-care-of
- Deseret News, 1992-12-20: https://www.deseret.com/1992/12/20/19022709/spurs-robinson-leads-nba-in-pay-this-season
- Sports Business Daily, 1997-11-10: https://www.sportsbusinessdaily.com/Daily/Issues/1997/11/10/The-Back-Of-The-Book/CLIP-AND-SAVE-NBA-AND-NHL-TEAM-PAYROLLS.aspx
- Usenet: https://groups.google.com/g/rec.sport.basketball.pro/c/a4E7QLyozG8
