# International Savant 1.0.0

Build notes for Adam's review (Dec 2, 2026). Branch `international-savant`, draft PR, not merged.
Preview: see the PR (Vercel posts the link there); the page is at `/international-savant`.

**Not for betting.** Sportradar holds exclusive EuroLeague betting-data rights through 2031.
International Savant data must never feed Edge Lab or any betting feature.

## What shipped

- **The page.** `/international-savant` (aliases `/intl-savant`, `/international-savant.html`) shows EuroLeague,
  EuroCup and Next Gen U18 profiles in Baseball Savant's style, with a league picker. It is dark, from
  Adam's reference image. Views: front (latest round per league), player, players, teams, team, leaders and
  country. It is assembled from `tools/savant-intl/page-src/` by `assemble.py`, with its theme in
  `tools/themes/intl/`.
- **A league is data, not code.** Each league is one registry entry in `pipeline/intl/leagues.py` plus one
  adapter in `pipeline/intl/sources/`. `public/intl/index.json` is the only list of leagues that the page, the
  connector, search, the tile and the Data Room read.
- **History.**
  - EuroLeague 2000-01 to 2026-27, EuroCup 2002-03 to 2026-27, and Next Gen 2002-03 to 2026-27: 77
    league-seasons and 13,186 games.
  - Every season has box scores. Play-by-play families appear where the season passes its gates (table below).
- **Models.** Each one is measured against a baseline before its output is used (results under "Review list"):
  - team ratings (ridge, fitted home edge);
  - schedule adjustment (the regression method won);
  - positions (BPM estimate, height and listing, matched to NBA Savant's shares);
  - settle points;
  - xFG by era;
  - RAPM with a box-impact prior, fitted jointly for EuroLeague and EuroCup;
  - lineups.
- **Identity.**
  - One WCE id per person (`el` + the league's person code).
  - Links to NBA Savant (1,034), CBB Savant (1,330) and Draft Savant (124).
  - Draft Savant prospect cards get an International Savant block from `/intl/draft.json`.
- **Movers table.** `public/intl/movers.json` covers 3,741 players with seasons in two or more of EuroLeague,
  EuroCup, Next Gen, NBA and D1. This is the next build's training set.
- **Connector.**
  - 11 `intl_` tools (`api/_intl.js`), server 3.10.0 → 3.11.0.
  - Coverage, instructions and the founder tool listing are updated.
  - Connector changes need Adam's approval before merging.
- **Data Room.** `intl.*` tables (`pipeline/dataroom/intl_tables.mjs`). The Parquet copies are uploaded by the
  first cloud refresh after merge (see judgment calls).
- **Cloud.**
  - `international-savant-cloud.yml`: game nights, a daily rebuild, and a dry run on pull requests.
  - `international-savant-freshness.yml` and the connector-freshness light.
  - Control Room nodes and lights.
  - Seed files on the `intl-bundles` branch.
- **Site.** Nav entry, home tile, search (minors excluded), SEO entry, What's New lines (International Savant
  1.0.0, NBA Draft Savant 1.2.0).
- **Dormant FIBA LiveStats adapter.** Three sample games, seam test passing, nothing published.

### Review fixes (Dec 2, evening)

- **On/off and luck-adjusted on/off** now have settle points, measured like every other stat. On/off does not
  settle inside a season, so it is always hatched (§8, settle points).
- **Ages.** The implausible ages were rechecked against careers and game-time names: mostly placeholder
  birthdates, plus four codes that held two people, now split. 984 played player-seasons show "age not
  available" and are out of the same-age pools (§5, identity).
- **Under-18 safety with an untrusted birthdate.** A withheld birthdate decides nothing. A player with a
  youth-competition season in the last three is treated as a minor: no headshot, not indexed, `under_18` in
  the connector. That affects no current Next Gen player: all 187 who have played in 2026-27 have a
  birthdate the check trusts. The one recent junior with an untrusted date is Mohamed Dabone (Next Gen
  through 2025-26, on Barcelona's EuroLeague roster), and he stays a minor. `check:savant-intl` now holds it.
- **The cloud gets what it cannot recompute** (`identity/carry.json`, in the bundle; never a birthdate). The
  nightly identity step sees only this season's people list, so the full build carries:
  - who has a withheld age (it can't recount a placeholder date or see an impossible age in an earlier season);
  - each man's latest youth-competition season (so a junior with an untrusted date stays a minor after he
    moves to a pro club);
  - this season's ages to 0.1, each one's under-18 verdict, and the bio fields the build reads (name, height,
    weight, nationality).
  The last item fixes a gap that predates this round. Five EuroCup 2026-27 players (Tessitori, De
  Nicolao, Candi, Maretto, Bowman) are missing from this season's people list, and the full build fills them
  from older seasons. Without the carry, every nightly refresh would have dropped their age, height,
  nationality and position bucket. That would have shifted EuroCup percentiles and, through the same-age
  pools, rewritten 33 historical files. The earlier merge check missed it because it ran with the full
  people file.
- **Merge vs full, as the cloud runs it.** A simulated refresh (season rebuild, `identity.py --current`,
  positions, RAPM and lineups for the three current seasons, then `build.py --merge`) reproduces the full
  build byte for byte over all 2,217 public files.
- **`intl-bundles` regenerated and pushed** (still public): 132 files, 8.7 MB. Rows and stints were unchanged
  in content. Settle (on/off), RAPM and the new `carry.json` changed. The privacy sweep found no birthdate field, no
  shot rows and no people file.
- **RAPM depended on what the previous build left behind** (pre-existing, not fixed). Each season's fit reads
  last season's box-impact files of both competitions, and EuroLeague runs before EuroCup. So EuroLeague's
  fits read EuroCup files from the build before. The earlier bundle came from such an unsettled state, so its
  EuroLeague RAPM differed by a few hundredths (league average 111.3 vs 110.5). A second EuroLeague pass now
  changes nothing. A full build from an empty output folder would need two RAPM passes to settle; worth
  fixing by fitting the box-impact prior once per season before either competition reads it.
- **Connector:** `intl_leagues` says "Latest round (round N)" with its dates (`latest_round`, was
  `this_week`); `intl_team_rankings` no longer prints the net rating twice.
- **In-page controls kept the view.** Every dropdown and toggle used to send you to the front page: the
  handlers rebuilt the URL from KEEP and dropped view, p, team, country, stat, lpos, lmin and lsz. They now
  carry the whole state and change only what was picked. A new competition on a team page goes to that
  competition's teams; a new season on a team page clears the With/Without pair. KEEP is unchanged for
  links to other views. `tools/savant-intl/controls.py` (Playwright, run by `check:savant-intl`) changes every
  control on every view and checks the view, the ids, the other settings, Back and Forward.

### Deliberate design changes

- **Gold CONTEXT bars.**
  - NBA Savant draws its CONTEXT rows (usage, minutes share, pace, shot diet, the league's PIR) in the same
    blue → red percentile scale as skill rows. It relies on the CONTEXT label to say "how much, not how good".
  - On the dark ground that reads as a quality judgment at a glance. So International Savant draws CONTEXT
    rows in the brand's gold (`--tend`, `#C2A263`, dark ink on it at 7.9:1).
  - Kept on purpose (Adam, Dec 2): colour then means quality only on skill rows.
- **Hero headline "International Savant"** in Inter Tight 800 on two lines, from Adam's reference image (which
  read "International Basketball"). The version and the leagues sit in the small line under the button.
- **"Latest round" in place of "this week"** on the front.
  - Each league's leaders come from its newest round: the games that share the newest game's round number,
    in that game's competition.
  - The section shows the round's dates. A league between rounds says when it last played instead of
    showing an old week.
- **Scale stops moved** from the spec's starting points (#3A78C9, #6B7079, #E0533F, where neither light nor
  dark ink reaches 4.5:1) to #4F86D6, #7D838C, #E8604A. Measured contrast is in
  `tools/savant-intl/page-src/README.md`.
- **A dropped season says why.**
  - On a season that failed a gate, the affected rows read "Dropped for 2015-16 (failed a data check)" instead
    of "Not tracked before 2007-08".
  - A line under the pool states the gate and the share, e.g. "the season's play-by-play matched the official
    box on 98.8% of player-games (the gate is 99%)".
  - The connector gives the same reason.

## Checks and results

| Check | Result |
|---|---|
| `check:savant-intl` (new) | **18/18**, including the browser walk of every control (26 changes, 0 failed) and the youth-minors test. 2,658,984 published percentiles recomputed from the contract: 2,658,973 exact, 11 one point off (file rounding), 0 off by more |
| `check:themes` | 5/5 |
| `check:page-src` | 11/11 |
| `check:savant-draft` | 18/18 |
| `check:dataroom` | 25/25 |
| `check:search` | 6/6 |
| `check:whats-new` | 9/9 |
| `check:control-room` | 23/23 |
| `check:connector-coverage` | 1/1 |
| savant-mcp instructions + coverage, savant-site | 30/30 |
| `check:tiles` | 9/10. The one failure is the UFC tile (empty cards, PR #111), pre-existing |
| `check:seo` | 4/6, the same two failures as on main |
| `npm run check:savant` (whole suite, 12 min) | **442 pass, 5 fail, none from this branch** (next table) |
| Impeccable `detect` | 0 failures. 1 advisory ("repeating-gradient stripes"): the low-sample hatching, a WCE convention, kept |
| Browser, 13 views at 1440 and 375 px | No JS errors, no 404s, no sideways scroll, no tap target under 40 px. Screenshots in `~/Basketball-Savant/design/intl-screens/` |
| Merge build vs full build | **Byte-identical** over all 2,217 public files, run as the cloud runs it (one-season identity plus `carry.json`, then `build.py --merge` for the three current seasons) |
| Season gates | 77 league-seasons (table below) |
| FIBA LiveStats seam test | 3/3 games pass every check (box 19/19, 22/22, 17/17; five on the floor 100%; shot file and line fit 100%) |
| xFG | Calibrated (worst decile 1.4 points at 6.25 m, 0.6 at 6.75 m); beats distance-only on held-out log loss in both eras |
| Schedule adjustment | Regression method chosen: wins 16 of 16 stats on 1,635 mover pairs, RMSE 0.967 of raw |
| Team ratings | Beat net rating on held-out margin in 69 of 77 seasons (EuroLeague MAE 9.19 vs 9.38) |
| RAPM | Beats box impact, on/off and a constant by several standard errors (table below) |

The five `check:savant` failures, none caused by this branch:

| Failure | Cause |
|---|---|
| analysis: Parquet manifest row counts | `nba.salaries 2027-28: 332 rows, catalog 331`, pre-existing |
| cleanup: "Bona and Diabate are bigs" | Moussa Diabate 2026-27 reads Wing in NBA Savant's data. The branch changes no NBA file since it left main |
| cleanup: same-age pools through the tool | Production answered HTTP 429 to the test's fetches (twice) |
| savant-mcp: every tool answers | Only `ufc_get_upcoming_cards`: the empty UFC cards (PR #111) |
| savant-ufc: upcoming cards | The same UFC outage |

## File sizes

- `public/intl`: 2,217 gzipped files, 45 MB on disk (1.2 MB of it the 125 vendored flags).
- The largest JSON the page loads is a season's `players.json`: 464 KB gzipped (EuroCup 2013-14) and
  1.66 MB raw. No file is over 5 MB raw except `movers.json` (6.9 MB raw, 1.78 MB gzipped), which neither the
  page nor the connector loads.
- `public/international-savant.html`: 117 KB, 37 KB gzipped.
- `intl-bundles` (cloud seed): 132 files, 8.7 MB.

## Review list (§12)

### 1. The page

Screenshots are in `~/Basketball-Savant/design/intl-screens/` (13 views × 1440 and 375 px). The views include
a 2015-16 profile (dropped play-by-play), a 2003-04 profile (box only) and an under-18 profile (no headshot,
noindex). The preview link is on the PR.

### 2. Seasons that failed a gate, and what was dropped

Gates (spec step 4): box from play-by-play = official box on ≥ 99% of player-games; five on the floor in ≥ 95%
of team-games; stint minutes within a minute of the box for ≥ 95% of player-games; shot file = box FGM in
≥ 99% of games; team minutes 200 + 25 per OT. Every season keeps its box stats.

**Every EuroLeague season from 2011-12 on passes, except 2015-16. Every EuroCup season from 2015-16 on passes.
Every Next Gen season from 2016-17 on passes, except 2018-19.** The failures:

- **EuroLeague 2015-16** misses the box gate by a hair: 98.8%. The misses are scattered stat-keeping
  differences across a handful of games, not a mapping bug, so the 99% gate was kept. Play-by-play stats,
  on/off, lineups and RAPM are dropped; shots are kept.
- **EuroCup 2007-08 to 2014-15 and Next Gen 2007-08 to 2015-16.**
  - The feeds' game clocks are wrong after the first quarter: only the seconds hold. In one EuroCup 2013-14 game
    the second quarter runs 11:00 → 10:07 → 10:55. Read as it stood, the clock cost these seasons about one
    possession in seven, so per-75 stats and team ratings ran high (EuroCup 2012-13 averaged 127 points per 100).
  - Repaired Dec 22 2026 (B394) from the feed's MINUTE field, which agrees with the clock on every play of the
    sound seasons (`sources/euroleague.py`, `fix_clocks`). Possessions are now 0.96 to 0.99 of the box formula's,
    as EuroLeague's are in the same years.
  - On the repaired clock EuroCup 2011-12 to 2014-15 and Next Gen 2013-14 and 2014-15 pass the lineup gates (stint
    minutes match the box on 98 to 99% of player-games; it was 9 to 13%). Their lineups, on/off and RAPM are held back
    (`COURT_HELD` in config.py) until RAPM is fitted on them and checked.
  - From 2007-08 to 2010-11 the feed has whole minutes only, in all three competitions. Lineups can't be rebuilt, and
    transition share (a shot within six seconds of the ball changing hands) is not tracked (B395).
  - About 90 games from 2011-12 on, most of them in EuroCup and Next Gen to 2014-15, have a clock that stands still
    between minutes (Next Gen 2012-13 game 12 reads 10:59 on every play of a minute). They are told by half their shots
    or more sharing another shot's clock, and stay out of transition share (`stuck_clock` in rebuild.py).
- **Games with no usable order of plays** (B396). When a game's rebuilt possessions are more than 10% off the box
  formula's, the game takes the formula's, as every game before play-by-play does, and gives no stint, transition or
  assisted-shot data. They are listed in `gates.json` (`poss_from_box`) and counted in the season's notes on the page.
  Seen: a whole game filed under one minute, another game's plays, plays out of order. A season more than 5% off over
  its other games stops the build.
- **EuroLeague 2007-08 to 2010-11.** Stint minutes match on only 76–82% of player-games, and 2007-08 lineups
  on only 67%. On/off, lineups and RAPM are dropped.
- **Next Gen 2008-09.** Seven Unicaja games call the club JAM in the play-by-play and JMA in the box; read as one club
  since Dec 22 2026 (B396).
- **Next Gen 2018-19.** Eight games of the Valencia tournament (JTV18) carry another game's play-by-play
  (0 of ~21 box lines match), so 89.9% on every gate. Box only.
- **2010-11 shots** (all three competitions) are dropped. The coordinate fit puts only 92–96% of threes beyond
  the new 6.75 m line in the season it came in.
- **Source box defects.** Some official boxes can't add up: no whole number of overtimes puts both teams
  within a minute of 200 + 25 per OT (205 and 205, 200 and 185). These games are listed in each season's
  `gates.json` (`team_minutes.box_defects`), kept out of on/off, lineups and RAPM, and left out of the
  team-minutes gate, which measures the rebuild, not the league's box.
  - EuroLeague: 13 such games over 27 seasons.
  - EuroCup: 38 over 25 seasons.
  - Next Gen: 34 over 25 seasons.
- **Adapter fixes from the full history** (all re-measured on every season):
  - `2FGAB`/`3FGAB` (blocked attempts, 2010-11 to 2016-17) were unmapped and cost ~1,300 FGA a EuroLeague
    season. EuroLeague 2016-17 went from 77.9% to 99.5%.
  - Overtimes are now counted from the box minutes. A stray late event filed under ExtraTime made false
    overtimes, and the pre-2016 feeds, which log no Begin Period, lost real ones.
  - Tip-offs (`TPOFF`) are mapped.
  - Next Gen play-by-play starts in 2007-08: its 58 games before that have none.

The full table is in the appendix.

### 3. Coordinate fit and zone geometry by era

| Era | Seasons | Threes beyond the line | Twos inside | Located |
|---|--:|---|---|---|
| 6.25 m (2007-08 to 2009-10) | 9 | 99.77% at worst | 99.69–99.94% | 100% |
| 6.75 m, 6.60 m corners (2010-11 on) | 51 | 99.5% at worst in the 48 that pass; 3 fail (all 2010-11: 95.3%, 96.1%, 91.9%) | 99.73–99.94% | 100% |

- The 1st percentile of three-point distance sits at the line: 6.70–6.97 m on the arc in the 6.75 m era and
  6.41–6.59 m in the 6.25 m era.
- Corners sit at 6.52–6.77 m against 6.60 m, except four seasons whose corner 1st percentile is a stray
  coordinate (EuroLeague, EuroCup and Next Gen 2011-12 at 0–1.3 m; EuroCup 2015-16 at 6.27 m). Each still
  passes the 99% beyond-the-line gate.
- Zones: rim, short mid-range (to 4.2 m), long two, corner three, above-the-break three, with the line by era.
- Coordinates are centimetres from the basket centre, fitted at 99.91% on 2026-27.

### 4. Position buckets: the borderline players

| | Agreement | Basis |
|---|--:|---|
| EuroLeague | 94.5% | listing and size |
| EuroCup | 94.9% | listing and size |
| Next Gen | 89.4% | 60-possession threshold for the short tournaments |

- Shares are matched to NBA Savant's (40/35/25).
- Closest to a cut, 2026-27:
  - EuroLeague: Rhoden (Guard/Wing), Sterling Brown, Ethan Thompson, Mirotić (Wing/Big), Corbalán, Fournier.
  - EuroCup: Škara, Kroflič, John Brown III, Cavanaugh, Deane Williams, Romančenko.
  - Next Gen: Palavra, Kunert, von Saldern, Bayraktar, Vera, Mahalbašić.
- The full lists are in `~/Basketball-Savant/out/intl/positions/*-report.json`.

### 5. Identity

- **Links:** NBA 1,034, CBB 1,330, Draft 124.
- **Near-misses held back:** NBA 104, CBB 644, Draft 15 (`out/intl/identity/match_log.json`).
- **Manual fixes:** `pipeline/intl/manual/id_fixes.csv` has its header only; no product link needed a hand fix.
- **People:** 12,927 codes (254 box-only additions), 12,897 people. One duplicate person code (Gary Browne,
  015182 vs 009911) is remapped in the adapter.
- **Thirty codes were a second code for a man already on file** (`pipeline/intl/manual/same_player.csv`, B300,
  Dec 22). The engine gave him a new one at a new club or a new spelling, so his career was cut in two. Each
  retired code is filed under the one his newest games carry, and an old link opens the card he keeps. The list
  holds codes and names, never a birthdate. The gate: a new pair with one name and one birthdate stops the full
  build (exact dates) and the nightly refresh (published ages) until it is ruled "same" or "apart" there.
- **Impossible heights and weights are not listed** (B307, Dec 22). The feed has typing slips (2 cm, 77 cm, 10 kg,
  206 kg). Outside 150 to 240 cm or 45 to 180 kg nothing is shown, never a guess at the value meant. Ten values
  go, on nine players; the smallest and largest real ones on file are 160 and 229 cm, 50 and 143 kg.
- **Four codes held two people** (`pipeline/intl/manual/code_reuse.csv`, split in the adapter). The engine gave a
  junior's code to a pro later, and its person record now names the pro. The live play-by-play kept the
  game-time names, so each mismatch was checked against them (22,929 code-seasons, 39 disagreements, all but
  these spelling variants or one-game event tags):
  - Next Gen 2010-11, FMP juniors: 003326 was **Petar Vorkapić** (filed under Caleb Green), 003327 **Marko
    Tejić** (under Boris Penninck); Crvena Zvezda juniors: 003325 **Nikola Zejak** (under Tufan Onen).
  - Next Gen 2009-10, Maccabi juniors: 002659 is Mark Worthington, who played EuroCup for Brose that same
    season at 26. These games have no play-by-play, so the junior's name is lost: "Unidentified Maccabi
    junior".
  - Each split season gets its own id (code + `X`) and no birthdate. The pros' profiles lose a junior season
    that was never theirs.
- **Ages.** The old count (1,181, "mostly 14.7-year-olds in 2000-01") was wrong. Rechecked:
  - **Placeholder birthdates.** 24 dates are each shared by 10 to 90 different players, all from the 2005-12
    U18 tournaments, and close to the tournament dates minus 20 years. By chance the densest birth years put
    at most 8 people on one date. These are the bulk.
  - **Impossible ages under real-looking dates**, the same people across seasons by their game-time names:
    Fomin, Hernández, Lambić, Makonda, El Hadji Ndiaye in Next Gen at 20 to 24; Dabone at 12.3 in Next Gen and
    13.3 in the EuroLeague (Barcelona's roster).
  - **Not errors:** Luca Vitali's 14.7 in 2000-01 is real and his code is one man (Virtus Bologna's roster at
    14 without a game, Siena U18 at 17, then Milano, Roma, Brescia). Six other EuroLeague/EuroCup oddities are
    roster listings without a game, two of them coaches (Gay 45.5 played; Klipa 47.5 did not). Young Next Gen
    players at 13.7-14.5 have coherent careers (Pazin 13.8 → 17.8, Sternicki 13.7 → EuroCup at 19.6).
  - **Rule** (`identity.age_check`): an age is "not available" when the birthdate is shared by 9 or more
    people, or when it gives an age outside the competition's plausible band in any season the man played
    (14.5-46 for the pro leagues, 13.5-19.1 for Next Gen, which is U18 by birth year). A date impossible once
    is not trusted anywhere. Roster listings without a game don't count.
  - **Result:** 984 played player-seasons show "age not available" on the page and through the connector, and
    are out of the same-age pools. Minors protection is untouched: all 187 current Next Gen players have a
    birthdate and none is 18 yet. No birthdate is served anywhere (the check scans every public file).
- **Draft Savant overlay:** Sergio de Larrea fills (EuroLeague 2025-26).
  - Jack Kayil is linked but gets no block: his pre-draft season was BBL only, after ALBA left the
    EuroLeague. His Next Gen seasons (2022-24) are on his profile.
  - Karim López is linked (Next Gen 2022-24) for the same reason.
  - The overlay reads only the pre-draft season, by design.

### 6. Movers by pair

3,741 players. Each count is unordered; directions are in `movers.json`.

| Pair | Players | Pair | Players |
|---|--:|---|--:|
| EuroCup ↔ EuroLeague | 1,931 | D1 ↔ EuroLeague | 510 |
| D1 ↔ EuroCup | 810 | EuroLeague ↔ Next Gen | 417 |
| EuroLeague ↔ NBA | 736 | D1 ↔ NBA | 410 |
| EuroCup ↔ NBA | 637 | D1 ↔ Next Gen | 302 |
| EuroCup ↔ Next Gen | 627 | NBA ↔ Next Gen | 85 |

### 7. Headshot and flag coverage

Headshots for adults only (players under 18 never get one):

| | Headshots | Flags |
|---|---|---|
| EuroLeague 2026-27 | 302 of 303 | 306 of 306 |
| EuroLeague 2025-26 | 332 of 334 | all |
| EuroLeague 2015-16 | 248 of 349 | all |
| EuroCup 2026-27 | 424 of 437 | 441 of 442 |
| EuroCup 2015-16 | 0 | 572 of 601 |
| Next Gen 2026-27 | none (all 187 are minors) | 187 of 187 |
| Earlier | the league mostly has none: over half the players have one from EuroLeague 2015-16, EuroCup 2021-22 and Next Gen 2021-22 | — |
| Next Gen 2005-06 | — | 53 of 91 |

- Where a headshot is missing, the card shows initials.
- Flags are flag-icons 7.6.0 (MIT), vendored with their licence: 125 SVGs.

### 8. Schedule adjustment, team ratings, RAPM

- **Schedule adjustment:** CBB's two methods, tested on mover pairs within and between EuroLeague and EuroCup
  (1,635 pairs). The regression method won all 16 stats, RMSE 0.967 of raw (mult 0.998).
- **Team ratings:** ridge with a fitted home edge. They beat net rating on held-out game margin in 69 of 77
  seasons; seven of the 8 exceptions are within 0.2 points, and the eighth is Next Gen 2006-07 (13 games). Mean MAE
  EuroLeague 9.19 vs 9.38, EuroCup 9.53 vs 9.72, Next Gen 14.65 vs 15.75. Home edge is 2.7 points per 100
  (EuroLeague and EuroCup) and 0.7 for Next Gen's neutral-site tournaments.
- **RAPM:**
  - Ridge on stints with a box-impact prior (box impact R² offense 0.44, defense 0.16).
  - Joint across EuroLeague and EuroCup; Next Gen on its own (λ 250).
  - Shown from 250 possessions; under that it's "small sample".
  - Held-out 2026-27, MSE gap with its standard error (positive means RAPM is better):

    | | vs box impact | vs best on/off | vs constant | vs RAPM without the prior |
    |---|---|---|---|---|
    | EuroLeague (joint) | +47 ± 19 | +39 ± 19 | +100 ± 34 | +6 ± 9 |
    | EuroCup (joint) | +50 ± 17 | +80 ± 38 | +84 ± 43 | −3 ± 25 |
    | Next Gen | +340 ± 163 | +607 ± 230 | +584 ± 229 | +356 ± 149 |

  - The prior earns its place in Next Gen. In the two pro leagues it is a tie with the flat fit (inside the
    noise); it was kept for the thin-sample players it stabilises.
  - Split-half reliability: EuroLeague 0.93–0.94, EuroCup 0.74–0.84, Next Gen 0.57 (one season of
    tournaments).
  - Year-to-year r: EuroLeague 0.75–0.87, EuroCup 0.73–0.85, Next Gen 0.39–0.87 on 20–24 men. The pools
    overlap (five seasons, so neighbours share four), so this overstates independent stability. Box
    impact's year-to-year r (EuroLeague 0.03–0.51, EuroCup 0.09–0.56), from one season at a time, is the
    honest comparison.
  - No RAPM for a season that fails the court gate. Under a joint fit it would otherwise get numbers borrowed
    from the seasons around it.
- **Settle points** (CBB's within-season split):

  | | TS% | 3P% | FT% | Usage | Points |
  |---|---|---|---|---|---|
  | EuroLeague | 501 shooting chances | 316 3PA | 34 FTA | 119 possessions | 188 possessions |
  | EuroCup | 668 | 141 | 53 | 133 | 168 |
  | Next Gen | 266 | 106 | 45 | 67 | 89 |

  On/off and luck-adjusted on/off (added Dec 2, Adam's review) are measured the same way over on-court
  possessions in clean-lineup games, on seasons that pass the court gate:

  | | Pairs | Last 10 games vs earlier, r | k on/off | k luck-adjusted |
  |---|---|---|---|---|
  | EuroLeague | 2,190 | 0.04 / 0.05 | beyond 10,000 | beyond 10,000 |
  | EuroCup | 272 | 0.00 / 0.07 | beyond 10,000 | beyond 10,000 |
  | Next Gen | 1,597 | 0.04 / 0.07 | 7,080 | 1,679 |

  On/off does not settle inside a season: in the two pro leagues the error is still falling at the top of the
  grid, and the most on-court possessions anyone had in 2024-25 was 2,189. So every on/off row is hatched, its
  "likely" diamond sits near the position mean, and the page and connector say "settles beyond 10,000
  on-court possessions". Next Gen's two k values are far above a tournament's most (about 500), so every Next
  Gen on/off is hatched too; its curve is flat from about 3,000 on, so those two numbers are loose. The team
  page's on/off table carries the same caveat. Matej Janković (Next Gen 2026-27) shows +46.0 at the 95th
  percentile on 293 possessions; it is now a hatched bar, likely to settle at +7.1 (the Next Gen
  position mean is about +5). Neither NBA nor CBB
  Savant settles on/off; if they show it, the same finding probably applies there.

  All are in `out/intl/settle/`.

### 9. What the FIBA LiveStats seam test needed

These are the plan for the next leagues, from the adapter's docstring
(`pipeline/intl/sources/fibalivestats.py`):

1. There is no person id. Players are numbered per game, so identity is name-only plus team and jersey
   (the `fl` namespace).
2. There is no schedule index: game ids come from a league's own list.
3. Coordinates are percentages of the court and get converted to centimetres.
4. Typed sub-types and qualifiers (second chance, from turnover) are richer than EuroLeague's.
5. Free throws say "1of2".
6. Team rebounds and turnovers are separate totals.
7. Substitutions are their own typed events.

The rebuild, gates and line fit ran unchanged on it: 3/3 games pass everything.

### 9b. The ABA League (published on Adam's yes, Dec 30 2026)

`pipeline/intl/sources/aba.py` reads the Adriatic league's public game pages. `publish` in `leagues.py` is the one switch:
the page, the connector, the Lab, the Data Room and the nightly job all read it.

1. **What the site allows.** Its robots.txt (read Dec 29 2026) opens the calendar and game pages at one request every
   2 seconds and closes the files behind the shooting chart. The reader refuses every closed path, rereads the
   rules before each pull, and stops if they change. There are no shot locations without the league's permission.
2. **Coverage.** 25 seasons, 2002-03 on. Play-by-play with starters and substitutions from 2017-18; the 15 seasons before
   have box scores only (2,817 games).
   - 2001-02 is on the league's site but not used: the calendar and the box score disagree in 15 of its 135 games.
   - Five other games are left out for the same reason: 2002-03 games 20, 74 and 107, 2007-08 game 146, 2009-10 game 139.
   - The box-only seasons name no starters. Plus-minus starts in 2014-15. Fouls drawn is missing from 66 of 131 box scores
     in 2002-03, so that season has no such stat; five games in 2003-04 and six in 2004-05 lack it and are left out of
     the rate. A game of zeros is "not recorded", never 0 (B617).
   - The calendar's playoff headings change spelling ("Semifinal", "Semi-finals"). An unknown heading stops the reader.
3. **Lines with no player** print only their kind. "(outofbounds)", "(foul)", "(violence)" and the like are video
   reviews and challenges. Only the clock violations are team turnovers: tested by who had the ball before and after.
4. **Changes made in a break** are printed before the next "start of quarter". They belong to that next quarter.
   Quarters go by their printed number: some 2017-18 games have no "start of 1. quarter", and some log the starters
   coming in at the tip.
5. **A game is left out**, by name, when the calendar's score, the box score and the points in the
   play-by-play disagree. The score at each play is added up from the shots, since the printed one can slip.
6. **All ten seasons with play-by-play pass the season gates** (Dec 30 2026), each through the same gates as the EuroLeague:

   | Season | Games | Box matches the play-by-play | Five on the floor | Games with lineups |
   |---|---|---|---|---|
   | 2017-18 | 141 of 142 | 2,872 of 2,896 | 276 of 282 | 133 |
   | 2018-19 | 143 | 3,073 of 3,081 | 283 of 286 | 140 |
   | 2019-20 | 125 | 2,645 of 2,645 | 249 of 250 | 124 |
   | 2020-21 | 166 | 3,463 of 3,463 | 332 of 332 | 166 |
   | 2021-22 | 197 | 4,024 of 4,024 | 392 of 392 | 196 |
   | 2022-23 | 202 | 4,112 of 4,112 | 398 of 398 | 199 |
   | 2023-24 | 198 | 4,066 of 4,079 | 394 of 396 | 196 |
   | 2024-25 | 259 | 5,320 of 5,321 | 512 of 516 | 255 |
   | 2025-26 | 248 | 5,169 of 5,169 | 495 of 496 | 247 |
   | 2026-27 so far | 115 | 2,416 of 2,419 | 226 of 228 | 112 |

   2017-18 game 28 is left out: the calendar says 83 points, the box score 81. A game whose play-by-play misses a
   basket while its box and the calendar agree keeps its box score and gives no lineups.
7. **Held to the league's own totals.** `manual/aba_cases.json` has ten men's season lines as the league prints them
   (Zadravec 2002-03, Tomas 2004-05, Zoric 2010-11, Rakocevic 2012-13, Bilan 2014-15, Gordic 2017-18, B. Jones and LeDay 2021-22, Mihailovic and B. Markovic 2025-26): games and 19 stats each, all equal.
   `cases.py` stops the build on any difference. 15 final scores in outside reports match too.
8. **Who the men are.** Positions, heights, birthdates and countries come from the club rosters. `crosswalk.py` ties a man
   to his EuroLeague or EuroCup record when the name and the birthdate window both fit: 1,414 of 2,400. A shared surname
   with another first name is asked, never joined; the rulings and the reason for each are in `manual/aba_same.csv`. New men
   are matched to NBA and Draft Savant. Team ids are the league's three-letter codes.
   The two feeds can print one man's birthdate weeks apart (Saulius Kuzminskas), which would leave him two cards. Such a
   pair stops the league's build until someone rules on it; on a nightly run only the ABA League waits, and the alarm turns red.
9. **Not tracked:** shot locations, and every stat that needs them.
10. **The nightly update** is the EuroLeague's own job. A refusal by the league's site stops that league alone: the others
    publish, its numbers stay as they were, and the freshness alarm turns red.

        INTL_RAW=<private folder> python3 pipeline/intl/sources/aba.py 2025      # about 13 minutes a season
        INTL_RAW=... INTL_OUT=... bash pipeline/intl/league_build.sh aba 2025-26    # in a throwaway worktree

### 10. Judgment calls

1. **The `intl-bundles` branch is public.**
   - The repo is public, so the cloud's seed is world-readable: four prior seasons of WCE-rebuilt per-game
     rows and stints, plus model files.
   - It holds no raw file, no shot rows and no birthdates (`bundle()` asserts it; scanned before the push).
     The site already serves the per-game lines.
   - It is the same pattern as `cbb-bundles`. If you read "raw data stays private" more strictly, delete the
     branch and the cloud's RAPM pools need another home.
2. **Pull rate.** The spec's 4 in flight and ~5/s drew Cloudflare 429s. The pull ran at 2 in flight and 0.8/s
   with Retry-After honoured: 34,227 requests in 12.2 h, 0 errors, 0 rate limits after the cut. Two boxes
   (EuroLeague 2026-27 games 82 and 99) came back as XML and were re-pulled explicitly as JSON.
3. **The team-minutes gate excludes source box defects.** It is measured on games whose official box adds up;
   the defects are listed, not hidden.
4. **xFG beats distance-only, but barely** (log loss 0.6337 vs 0.6352 at 6.75 m). It is calibrated, so it
   ships, but the shot-making gain over distance is small.
5. **Next Gen 2026-27's possession ratio is 0.976**, outside the 2% band. It is 32 games of short
   tournaments, and the other Next Gen seasons sit at 0.99–1.00.
6. **EuroLeague 2015-16 fails at 98.8%** against the spec's 99%. The gate was not moved.
7. **The Data Room Parquet upload waits for the first cloud refresh after merge**, so
   `public/dataroom/parquet.json.gz` is unchanged on the branch.
8. **The founder tool listing** is about 130 characters under the cap after the 11 `intl_` tools.
9. **`draft.template.html` is out of sync with `draft-savant.html` and was left alone,** as asked. The
   International Savant block is in `draft-savant.html` only.
10. **Impeccable's hooks** were installed into `.claude/settings.local.json` (not committed), and the
    `.claude/agents/` and `.claude/skills/impeccable/` files are untracked.
11. **The Control Room `draw.ts`** also has a copy in the `/wce` mod, which isn't updated.
12. **Pre-existing failures** not touched: UFC cards (#111), `check:seo` (2), `nba.salaries` row count,
    Diabate's NBA position.
13. **Headshots are not HEAD-checked at build time.** That would be thousands of requests to the league's
    image host. They are the league's own URLs (`images.headshot`), and one that fails in the browser is
    replaced by initials.

## Appendix: season gates

Shares in %. Box defects are official boxes that can't add up.

| League | Season | Games | Tier | Box = pbp | Five | Minutes | Shot file | Team min | Box defects | Families kept |
|---|---|--:|---|--:|--:|--:|--:|--:|--:|---|
| EuroLeague | 2000-01 | 158 | box | — | — | — | — | 100.0 | 1 | box |
| EuroLeague | 2001-02 | 274 | box | — | — | — | — | 100.0 | 4 | box |
| EuroLeague | 2002-03 | 220 | box | — | — | — | — | 100.0 | 0 | box |
| EuroLeague | 2003-04 | 219 | box | — | — | — | — | 100.0 | 0 | box |
| EuroLeague | 2004-05 | 229 | box | — | — | — | — | 100.0 | 0 | box |
| EuroLeague | 2005-06 | 231 | box | — | — | — | — | 100.0 | 0 | box |
| EuroLeague | 2006-07 | 230 | box | — | — | — | — | 100.0 | 0 | box |
| EuroLeague | 2007-08 | 231 | full | 98.8 | 67.5 | 81.8 | 100.0 | 100.0 | 1 | box · shots |
| EuroLeague | 2008-09 | 188 | full | 99.2 | 98.1 | 78.7 | 99.5 | 100.0 | 0 | box · play-by-play · shots |
| EuroLeague | 2009-10 | 188 | full | 98.8 | 99.5 | 76.3 | 100.0 | 100.0 | 0 | box · shots |
| EuroLeague | 2010-11 | 189 | full | 98.0 | 99.5 | 76.2 | 99.5 | 100.0 | 0 | box |
| EuroLeague | 2011-12 | 188 | full | 99.4 | 99.2 | 99.7 | 100.0 | 100.0 | 0 | box · play-by-play · on/off, lineups, RAPM · shots |
| EuroLeague | 2012-13 | 253 | full | 99.7 | 98.2 | 99.6 | 100.0 | 100.0 | 2 | box · play-by-play · on/off, lineups, RAPM · shots |
| EuroLeague | 2013-14 | 253 | full | 99.3 | 97.4 | 99.6 | 100.0 | 100.0 | 0 | box · play-by-play · on/off, lineups, RAPM · shots |
| EuroLeague | 2014-15 | 251 | full | 99.0 | 96.8 | 99.1 | 100.0 | 100.0 | 3 | box · play-by-play · on/off, lineups, RAPM · shots |
| EuroLeague | 2015-16 | 250 | full | 98.8 | 97.8 | 99.3 | 100.0 | 100.0 | 0 | box · shots |
| EuroLeague | 2016-17 | 259 | full | 99.5 | 100.0 | 99.0 | 100.0 | 99.6 | 0 | box · play-by-play · on/off, lineups, RAPM · shots |
| EuroLeague | 2017-18 | 260 | full | 100.0 | 99.4 | 99.6 | 100.0 | 100.0 | 0 | box · play-by-play · on/off, lineups, RAPM · shots |
| EuroLeague | 2018-19 | 260 | full | 100.0 | 100.0 | 99.6 | 100.0 | 100.0 | 0 | box · play-by-play · on/off, lineups, RAPM · shots |
| EuroLeague | 2019-20 | 252 | full | 100.0 | 99.2 | 99.2 | 100.0 | 99.6 | 0 | box · play-by-play · on/off, lineups, RAPM · shots |
| EuroLeague | 2020-21 | 328 | full | 100.0 | 99.9 | 99.6 | 100.0 | 100.0 | 0 | box · play-by-play · on/off, lineups, RAPM · shots |
| EuroLeague | 2021-22 | 299 | full | 100.0 | 100.0 | 99.9 | 100.0 | 100.0 | 1 | box · play-by-play · on/off, lineups, RAPM · shots |
| EuroLeague | 2022-23 | 328 | full | 100.0 | 99.9 | 99.7 | 100.0 | 100.0 | 1 | box · play-by-play · on/off, lineups, RAPM · shots |
| EuroLeague | 2023-24 | 331 | full | 99.9 | 99.9 | 99.7 | 100.0 | 100.0 | 0 | box · play-by-play · on/off, lineups, RAPM · shots |
| EuroLeague | 2024-25 | 330 | full | 99.9 | 100.0 | 100.0 | 100.0 | 100.0 | 0 | box · play-by-play · on/off, lineups, RAPM · shots |
| EuroLeague | 2025-26 | 402 | full | 100.0 | 99.9 | 99.8 | 100.0 | 100.0 | 0 | box · play-by-play · on/off, lineups, RAPM · shots |
| EuroLeague | 2026-27 | 140 | full | 99.7 | 100.0 | 99.9 | 100.0 | 100.0 | 0 | box · play-by-play · on/off, lineups, RAPM · shots |
| EuroCup | 2002-03 | 150 | box | — | — | — | — | 100.0 | 2 | box |
| EuroCup | 2003-04 | 209 | box | — | — | — | — | 100.0 | 11 | box |
| EuroCup | 2004-05 | 239 | box | — | — | — | — | 100.0 | 7 | box |
| EuroCup | 2005-06 | 149 | box | — | — | — | — | 100.0 | 3 | box |
| EuroCup | 2006-07 | 149 | box | — | — | — | — | 100.0 | 0 | box |
| EuroCup | 2007-08 | 326 | full | 98.6 | 73.8 | 12.8 | 99.7 | 100.0 | 2 | box · shots |
| EuroCup | 2008-09 | 151 | full | 99.6 | 98.7 | 11.5 | 100.0 | 100.0 | 2 | box · play-by-play · shots |
| EuroCup | 2009-10 | 156 | full | 99.2 | 99.4 | 11.8 | 100.0 | 100.0 | 1 | box · play-by-play · shots |
| EuroCup | 2010-11 | 156 | full | 98.5 | 98.1 | 10.5 | 98.1 | 100.0 | 0 | box |
| EuroCup | 2011-12 | 156 | full | 99.8 | 15.4 | 10.8 | 100.0 | 100.0 | 0 | box · play-by-play · shots |
| EuroCup | 2012-13 | 157 | full | 99.6 | 13.8 | 10.8 | 100.0 | 99.4 | 2 | box · play-by-play · shots |
| EuroCup | 2013-14 | 366 | full | 99.1 | 16.0 | 10.3 | 99.2 | 100.0 | 2 | box · play-by-play · shots |
| EuroCup | 2014-15 | 306 | full | 99.7 | 16.3 | 10.7 | 100.0 | 100.0 | 1 | box · play-by-play · shots |
| EuroCup | 2015-16 | 306 | full | 100.0 | 97.1 | 99.2 | 100.0 | 100.0 | 3 | box · play-by-play · on/off, lineups, RAPM · shots |
| EuroCup | 2016-17 | 146 | full | 99.4 | 98.0 | 97.3 | 98.6 | 99.3 | 0 | box · play-by-play · on/off, lineups, RAPM |
| EuroCup | 2017-18 | 184 | full | 99.8 | 96.7 | 99.1 | 100.0 | 100.0 | 0 | box · play-by-play · on/off, lineups, RAPM · shots |
| EuroCup | 2018-19 | 186 | full | 99.8 | 98.1 | 99.3 | 100.0 | 100.0 | 1 | box · play-by-play · on/off, lineups, RAPM · shots |
| EuroCup | 2019-20 | 168 | full | 99.8 | 98.8 | 98.8 | 100.0 | 100.0 | 0 | box · play-by-play · on/off, lineups, RAPM · shots |
| EuroCup | 2020-21 | 185 | full | 100.0 | 99.2 | 99.1 | 100.0 | 100.0 | 0 | box · play-by-play · on/off, lineups, RAPM · shots |
| EuroCup | 2021-22 | 189 | full | 99.7 | 99.7 | 99.6 | 100.0 | 100.0 | 0 | box · play-by-play · on/off, lineups, RAPM · shots |
| EuroCup | 2022-23 | 195 | full | 99.9 | 100.0 | 99.6 | 100.0 | 100.0 | 0 | box · play-by-play · on/off, lineups, RAPM · shots |
| EuroCup | 2023-24 | 195 | full | 99.8 | 99.5 | 99.5 | 100.0 | 100.0 | 0 | box · play-by-play · on/off, lineups, RAPM · shots |
| EuroCup | 2024-25 | 196 | full | 99.9 | 100.0 | 99.7 | 100.0 | 100.0 | 1 | box · play-by-play · on/off, lineups, RAPM · shots |
| EuroCup | 2025-26 | 195 | full | 100.0 | 99.7 | 99.8 | 100.0 | 100.0 | 0 | box · play-by-play · on/off, lineups, RAPM · shots |
| EuroCup | 2026-27 | 128 | full | 100.0 | 97.7 | 98.9 | 100.0 | 100.0 | 0 | box · play-by-play · on/off, lineups, RAPM · shots |
| Next Gen U18 | 2002-03 | 13 | box | — | — | — | — | 100.0 | 0 | box |
| Next Gen U18 | 2003-04 | 7 | box | — | — | — | — | 100.0 | 0 | box |
| Next Gen U18 | 2004-05 | 12 | box | — | — | — | — | 100.0 | 2 | box |
| Next Gen U18 | 2005-06 | 13 | box | — | — | — | — | 100.0 | 0 | box |
| Next Gen U18 | 2006-07 | 13 | box | — | — | — | — | 100.0 | 0 | box |
| Next Gen U18 | 2007-08 | 37 | full | 90.8 | 77.0 | 12.5 | 100.0 | 100.0 | 1 | box · shots |
| Next Gen U18 | 2008-09 | 82 | full | 99.6 | 90.8 | 13.1 | 100.0 | 100.0 | 9 | box · play-by-play · shots |
| Next Gen U18 | 2009-10 | 87 | full | 96.5 | 90.1 | 11.9 | 98.8 | 100.0 | 2 | box |
| Next Gen U18 | 2010-11 | 67 | full | 97.7 | 90.8 | 12.2 | 98.5 | 100.0 | 5 | box |
| Next Gen U18 | 2011-12 | 83 | full | 98.8 | 17.5 | 11.0 | 97.6 | 100.0 | 4 | box |
| Next Gen U18 | 2012-13 | 79 | full | 99.8 | 23.4 | 12.3 | 100.0 | 100.0 | 7 | box · play-by-play · shots |
| Next Gen U18 | 2013-14 | 79 | full | 99.9 | 9.5 | 9.9 | 100.0 | 100.0 | 0 | box · play-by-play · shots |
| Next Gen U18 | 2014-15 | 78 | full | 99.8 | 9.6 | 8.9 | 100.0 | 100.0 | 2 | box · play-by-play · shots |
| Next Gen U18 | 2015-16 | 78 | full | 99.9 | 96.0 | 98.8 | 100.0 | 100.0 | 2 | box · play-by-play · shots |
| Next Gen U18 | 2016-17 | 78 | full | 100.0 | 100.0 | 98.9 | 100.0 | 100.0 | 0 | box · play-by-play · on/off, lineups, RAPM · shots |
| Next Gen U18 | 2017-18 | 77 | full | 100.0 | 100.0 | 99.4 | 100.0 | 100.0 | 0 | box · play-by-play · on/off, lineups, RAPM · shots |
| Next Gen U18 | 2018-19 | 77 | full | 89.9 | 89.0 | 89.2 | 89.6 | 100.0 | 0 | box |
| Next Gen U18 | 2019-20 | 64 | full | 100.0 | 100.0 | 99.5 | 100.0 | 100.0 | 0 | box · play-by-play · on/off, lineups, RAPM · shots |
| Next Gen U18 | 2020-21 | 61 | full | 99.7 | 99.2 | 99.7 | 100.0 | 100.0 | 0 | box · play-by-play · on/off, lineups, RAPM · shots |
| Next Gen U18 | 2021-22 | 77 | full | 100.0 | 97.4 | 99.8 | 100.0 | 100.0 | 0 | box · play-by-play · on/off, lineups, RAPM · shots |
| Next Gen U18 | 2022-23 | 77 | full | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 0 | box · play-by-play · on/off, lineups, RAPM · shots |
| Next Gen U18 | 2023-24 | 77 | full | 99.9 | 98.0 | 99.8 | 100.0 | 100.0 | 0 | box · play-by-play · on/off, lineups, RAPM · shots |
| Next Gen U18 | 2024-25 | 77 | full | 100.0 | 98.0 | 99.8 | 100.0 | 100.0 | 0 | box · play-by-play · on/off, lineups, RAPM · shots |
| Next Gen U18 | 2025-26 | 70 | full | 100.0 | 98.6 | 99.3 | 100.0 | 100.0 | 0 | box · play-by-play · on/off, lineups, RAPM · shots |
| Next Gen U18 | 2026-27 | 32 | full | 100.0 | 100.0 | 99.7 | 100.0 | 100.0 | 0 | box · play-by-play · on/off, lineups, RAPM · shots |
