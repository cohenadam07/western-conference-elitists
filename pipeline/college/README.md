# College Basketball Savant: the pipeline

Men's Division I. `public/college-basketball-savant.html`, data in `public/cbb/`, connector in
`api/_cbb.js`, check in `tools/savant-cbb/check.mjs`. Shipping notes and the review list are in
`COLLEGE-BASKETBALL-SAVANT.md` at the repo root.

## The map

| File | What it does |
|---|---|
| `espn_cbb.py` | Scoreboard sweep and the raw archive (rungs 0 and 1); the re-fetch rule (`due`, `overdue`) and the manifest |
| `copies.py` | A fingerprint per ESPN copy, what it holds, never less (`raw-meta.json`) |
| `mac_copies.py`, `mac_copies.sh` | The Mac's morning check against the cloud's fingerprints (launchd `com.wcehoops.cbb-copies`) |
| `cbbd_client.py` | The one door to CBBD: counted, capped at 600 calls a month |
| `cbbd_source.py` | CBBD plays per game: lineups and locations for old seasons, and rung 3 |
| `torvik.py` | Birthdates only, one URL, weekly |
| `normalize.py` | A summary to the normalized game |
| `ncaa_box.py` | 2011-12 and 2012-13 only: fills the box scores ESPN left blank from SportsDataverse's free files ("data courtesy of SportsDataverse", credited on the page), only where they match ESPN's game and final. `npm run check:cbb-ncaa-box` |
| `ncaa_class.py` | Every player's class as the NCAA's rosters list it, 2009-10 on (SportsDataverse, CC BY 4.0), in `seed/classes_ncaa.json.gz`. Run each December with `class_years.py`. The game forecast, CBB Coaching and the rating's proof keep reading the old count (`counted`) until they are fitted again. `npm run check:cbb-ncaa-class` |
| `join.py` | Adds CBBD's fives and locations to an ESPN game |
| `rebuild.py` | One game: lineups, stints, possessions, garbage time, zones |
| `season.py` | Every game of a season, the game-level gates, the season gates |
| `audit_onoff.py` | The on/off audit: possessions and on-court points add to 5 x the team's, the stints agree with the rows (in garbage time and out), the possession log puts each possession's points on its own ten; `npm run check:audit-cbb-onoff`, the publish gate in `cloud_run.sh`, and the Mac's: `full_build.sh` stops on it and neither bundle step writes a bundle from tables that fail it |
| `identity.py` | Who everyone is: one source per field |
| `aggregate.py` | One formula per stat. `rates()` serves seasons, splits and games alike. `one_man_per_id()`: when ESPN puts two men under one id, the man its record names keeps his own schools' games (`SHARED_ID_TEAMS`, checked by hand); an id not in that list is left out |
| `ratings.py` | Our team ratings, the market's, and the walk-forward test |
| `predictions.py` | The Predictions tab's data: coming games, the locked ledger and its scoreboard (`cloud_run.sh` runs it after each refresh). `npm run check:cbb-predictions` |
| `next_refresh.py` | Each morning's March odds, best games, NBA chances, next season, last five, translator men, wins needed, biggest games, freshmen, most improved, the portal, real shooting, the roster builder, twins and this season's team make-up (`public/cbb/next/`), and the gate in front of them (`college-basketball-next.yml`). Reads `next_data.py`, `next_march.py` (the simulator), `next_players.py`, `next_classes.py` (freshmen, most improved, the portal), `next_shooters.py`, `next_roster.py`; fits nothing. The odds of a game are `predictions.py`'s own. What finished seasons taught is in `seed/next/`, written by `next_freeze.py S --work DIR` (once each fall, with the new `CURRENT`). `npm run check:cbb-next` |
| `forecast.py` | The prediction model: preseason from Savant value and rosters, results with shooting luck taken out, then home court, travel, rest and who has been playing. Weights in `forecast_model.json` (retrain each season: `forecast.py train 2027-28`), arenas in `team_places.json`; `ratings.py` stays the rating the site shows and every adjusted stat reads. `npm run check:cbb-forecast` |
| `adjust.py` | Opponent adjustment and the transfer test that picks the method |
| `positions.py` | Guard, Wing, Forward, Center: ESPN's listing split by height, with career assists, career threes and weight as tie-breaks and a short hand list (`position_fixes.json`, two or more published sources against the rule, plus the players ESPN no longer lists; look at it again each fall). The rule is in its docstring. A season's file needs every earlier season's. `gate` checks what was published by a second calculation and stops a qualified player with no label. For a finished season's player ESPN has dropped (no listing, no height) the Mac runs the rule on the roster row CollegeBasketballData kept, and only the label leaves the Mac. Why, and the tests: `research/cbb-positions/` |
| `audit_shotstats.py` | 1.7.0's stats recounted: shots and assists against `shots.pkl`, the four-factor on/off, rim defense and who-assists-whom by plain loops, and the games counted by hand (`cases`); `npm run check:audit-cbb-shotstats`, the publish gate |
| `settle.py` | Settle points |
| `xfg.py`, `rapm.py` | Shot quality; box impact and RAPM |
| `context.py` | Play context from the possession log: starts, transition, after timeouts, clutch, the estimated shot clock, shot bins, rotation maps; the possessions Data Room |
| `confidence.py` | How sure each player's opponent adjustment is |
| `college_value.py` | Savant value: features, the floor part, replacement, `apply_doc`; the first (on/off) weight test |
| `team_fit.py` | The weights, fitted to team results; old against new; what drives the AP overlap |
| `allsavant.py`, `ap_check.py` | All-Savant Teams and honours; the AP check (never a target) |
| `cbbd_box.py`, `cbbd_box_plan.py` | CBBD box scores for games ESPN never recorded. Tried Nov 2: CBBD has the same gaps, so unused |
| `config.py` | The stat registry. A stat missing here does not exist |
| `build.py` | Everything to `public/cbb/`. `--merge <season>` rebuilds one |
| `fallback.py` | Rungs 3 and 4, and their diff reports |
| `archive.py`, `mac_pull.sh` | Rung 0 (private, on the Mac), rung 2, Monday's ages |
| `cloud_cbb.py`, `cloud_run.sh` | The nightly refresh; nothing publishes unless `audit_onoff.py gate` passes. The publish order is `pipeline/dataroom/push.sh` (Dec 4 2026): the site's files are committed on the latest main, the Parquet copies go up under new names, and the manifest naming them joins the same commit; a failed push leaves the site and the Data Room as main has them. `mode=once` with `test_push_fail` is the forced-failure test |
| `full_build.sh`, `backfill.sh` | The Mac's full build (audited after `season.py` and at the end); the seasons before 2022-23 (box tier, 2009-10 on) |

## Things that are not obvious

- **Garbage time leaves a man's share of his team by his own possessions** (`aggregate.keep_share`, B225, Dec 2026):
  where the lineups are known, his possessions outside garbage time over all of his, offense and defense apart; the
  team's share only where they are not. `audit_onoff.floor_shares` counts it again from the possession log.
- **A play-by-play count is per the possessions of the games it was counted in** (`poss_pbp`, B226): unassisted makes,
  dunks, putback tries. `audit_onoff.unassisted` holds it to the shot log.
- **Overtimes come from both boxes' minutes first** (`rebuild.overtimes`, B228): ESPN's log can stop before one.
- **One name on one team under two ESPN ids stops the season** (`same_player.same_names`, B227) until
  `same_player.json` settles it: a pair with two facts, two men (`apart`), or not known (`unproven`, a warning).
- **A possession and its points go to the ten on the floor for the offense's first logged play** (1.5.1,
  Dec 2026), with substitutions made in the dead ball before it applied first; a possession that starts with
  free throws goes to the ten at the foul; free throws inside a possession already under way stay with the ten
  that started it. The player rows, the stints and the possession log all follow that one rule,
  and `audit_onoff.py` holds them to it: every man's possessions and on-court points add to five times the
  team's in every game. Before, a possession went to everyone on the floor at any of its events and its points
  only to the five on the floor when they were scored, which pushed on/off up by +1.5 to +2.5 per 100.
- **ESPN logs a stoppage's substitutions on either side of the play that caused it** (before the and-one,
  after the rebound of the last free throw). `_sub_blocks` places each block after the last play at its clock
  by a man it takes out, or at the first by a man it brings in, never across the team's neighbouring blocks.
  `audit_onoff.py` cannot see a wrong ten that is internally consistent; the Dec 3 2026 checks did, by asking
  of every dead-ball possession whether a credited man had been subbed out in that dead ball.
- **The feed has no shot clock**, so `rebuild.py` estimates each shot's seconds into it (`t_in`): from the start of
  the possession or the last offensive rebound. A miss that goes out of bounds has no rebounder, only a "Deadball
  Team Rebound", and until Dec 21 2026 that was ignored: the other team's next shot read 0 seconds in. It is now the
  start (off a block the offense keeps, the clock runs on); where the feed lost how a possession began, a shot has
  no estimate instead of a 0. About 7 shots in 1,000 changed; possessions and every other count did not.
- **ESPN logged no substitutions before mid-February 2025**, and coordinates on only 10-20% of
  games. CBBD has on-floor data from 2023-24 and locations from 2022-23, on ESPN's play ids.
  `ESPN_COMPLETE_FROM` in `cbbd_source.py` is the seam.
- **CBBD's `/plays/date` needs a full timestamp.** `2024-12-07` returns 502;
  `2024-12-07T00:00:00Z` works.
- **CBBD's participant order is random on assisted shots.** Use `shotInfo.shooter`.
- **ESPN's college JSON has raw control characters.** Parse with `strict=False`.
- **The repo is public.** Nothing from CBBD, no birthdate and no raw ESPN file may reach `public/`,
  `cbb-bundles` or a release. The raw archive stays on the Mac; `cbb-data` carries rung 2 encrypted. `tools/savant-cbb/check.mjs` holds `public/cbb` to that.
- **ESPN's season record gives a player's latest class**, not that season's. `identity.py` counts back.
- **ESPN has deleted some athlete records** in old box scores. `normalize.fill_missing` recovers them only when the points add up exactly.
- **Value's weights come from team results** (`team_fit.py`). Usage is fixed at zero: team results can't see it.
- **Never run `pgrep -f` on a string in the same shell line.** It matches itself (Nov 2).

## Full rebuild on the Mac

    python3 espn_cbb.py pull 2026-27 2025-26 2024-25 2023-24 2022-23
    python3 cbbd_source.py history 2024-25 2023-24 2022-23      # about 400 calls
    python3 torvik.py 2022-23 2023-24 2024-25 2025-26 2026-27
    ./full_build.sh
    python3 cloud_cbb.py bundle <dir>                           # runs the audit first (exit 3, no bundle, on a failure); then push it to cbb-bundles

Caches live in `~/Basketball-Savant/espn-cache/cbb` and `~/Basketball-Savant/out/cbb`.

## Conferences (Nov 2026)

ESPN's scoreboard stopped sending `team.conferenceId` around Nov 4, 2026 and now sets
`conferenceCompetition` on every game. A team's conference is the D1 marker (`non_d1`), so every
new game read as two non-D1 teams and dropped out of the stats while each refresh reported success.
`espn_cbb.conferences()` now takes each D1 team's conference from the core API (33 calls, cached
for a day in `<season>/conferences.json`). Each sweep repairs any stored row that lacks one. A
conference game is ESPN's flag AND both teams in the same conference (`conf_game()`), which matches
2024-25 and 2025-26 exactly. The alarm compares the live site with ESPN's D1 finals:
`python3 tools/savant-cbb/freshness.py --site https://wcehoops.com`.

## Lineups per side, and the box-minutes repair (Nov 2026)

The lineup gate used to be decided per game: one side's broken substitution log took both teams out
of their Rotation Maps. It is now decided per side as well (`season.py side_flags`; `tg.pkl`
`lineup_ok_team`, `lineup_why`). The map reads `side-stints.json.gz` and names each game it leaves out
(`context.py left_out`; the page and `cbb_rotation` say "based on 1 of 2 games; Nov 5 vs ... left out").
`rebuild.py` re-seeds each period from the five that ended the last one, instead of breaking ties by
player id. Where a side's men end up more than a minute off the box, `_repair` may move a change, but only one
ESPN's play-by-play allows (`_allowed`: never against the substitution log, and every change it makes or alters in
a dead ball, `_dead_ball`); box minutes choose among the allowed moves (a known limit, 1.6.0). The repair never
decides which games count: every lineup gate reads the figures from before it (`before_repair`, `off_before`;
`season.unrepaired`), so it only refines the lineups of games that qualify on their own (Adam, Dec 3 2026). Repaired
games are `lineup_repaired` in `games.pkl` and in `public/cbb/games/<season>.json`. `determinism.py` builds a season
twice under two hash seeds and every published file must match. The old verdict is a floor. `tools/savant-cbb/lineup_holdout.py`
measures the repair on clean games with real substitution rows deleted.

## ESPN's latest copy, on both machines (Dec 2026)

ESPN revises a final for days, sometimes weeks: a rebound moved between two men, a box filled in, a
play-by-play attached late. On Dec 3 2026, 37 of 1,780 games of 2026-27 differed between the Mac's copy and
the cloud's, and the site alternated between them (`audit/espn-copies-2026-27.md`). Now:

- **A fingerprint per copy** (`copies.py`): a hash of exactly what `normalize.py` reads, part by part, so a news
  blurb or an odds feed changing is not a different game. `<season>/raw-meta.json` records each copy's
  fingerprint, what it holds and when it was fetched.
- **The re-fetch rule** (`espn_cbb.due`, the same on both machines): a final is asked for again on every run
  while under a week old; every 20 hours up to 45 days while ESPN has not finished it (no box, no minutes, a box
  not "full", no play-by-play) or it failed the play-by-play gate; weekly otherwise. `CBB_REFETCH` (the
  workflow's `refetch` input) names more.
- **Never less** (`copies.less`): a copy is not replaced by one that is no longer final or has lost a whole part
  (the box, its minutes, the play-by-play, its substitutions). A revision that removes a line is taken. On the
  Mac the replaced copy goes to `raw-replaced/`.
- **The manifest**: every cloud refresh writes every final's fingerprint (hashes only) to
  `data/cbb-raw-manifest.json`.
- **The Mac's morning check** (`mac_copies.sh`, launchd `com.wcehoops.cbb-copies` at 7:17am ET, Control Room
  `cbb-copies`): compares its copies with the manifest and asks ESPN once for each game that differs. If ESPN
  matches the cloud, the Mac takes it; if ESPN matches the Mac, the cloud is told to fetch the game again
  (`mode=once refetch=…`). A game that differs two mornings running turns the job red.
- **Overdue stops a publish** (`cloud_cbb.py overdue`, first in `cloud_run.sh audit_gate`): a final whose
  re-fetch is more than 36 hours past its interval, or one asked for by name that never came.
- **Only the cloud publishes the season in progress**: `build.py` into the repo's own `public/` outside
  GitHub Actions leaves the current season's files as published (`CBB_LOCAL_CURRENT=1` overrides, for
  emergencies).

`npm run check:cbb-copies` (`test_copies.py`) runs all of it against a fake ESPN in a temporary cache.
