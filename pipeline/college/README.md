# College Basketball Savant: the pipeline

Men's Division I. `public/college-basketball-savant.html`, data in `public/cbb/`, connector in
`api/_cbb.js`, check in `tools/savant-cbb/check.mjs`. Shipping notes and the review list are in
`COLLEGE-BASKETBALL-SAVANT.md` at the repo root.

## The map

| File | What it does |
|---|---|
| `espn_cbb.py` | Scoreboard sweep and the raw archive (rungs 0 and 1) |
| `cbbd_client.py` | The one door to CBBD: counted, capped at 600 calls a month |
| `cbbd_source.py` | CBBD plays per game: lineups and locations for old seasons, and rung 3 |
| `torvik.py` | Birthdates only, one URL, weekly |
| `normalize.py` | A summary to the normalized game |
| `join.py` | Adds CBBD's fives and locations to an ESPN game |
| `rebuild.py` | One game: lineups, stints, possessions, garbage time, zones |
| `season.py` | Every game of a season, the game-level gates, the season gates |
| `audit_onoff.py` | The on/off audit: possessions and on-court points add to 5 x the team's, the stints agree with the rows (in garbage time and out), the possession log puts each possession's points on its own ten; `npm run check:audit-cbb-onoff`, the publish gate in `cloud_run.sh`, and the Mac's: `full_build.sh` stops on it and neither bundle step writes a bundle from tables that fail it |
| `identity.py` | Who everyone is: one source per field |
| `aggregate.py` | One formula per stat. `rates()` serves seasons, splits and games alike |
| `ratings.py` | Our team ratings, the market's, and the walk-forward test |
| `adjust.py` | Opponent adjustment and the transfer test that picks the method |
| `positions.py` | Guard, wing, big: box estimate, height and listing blended, plus a size rule |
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
| `cloud_cbb.py`, `cloud_run.sh` | The nightly refresh; nothing publishes unless `audit_onoff.py gate` passes |
| `full_build.sh`, `backfill.sh` | The Mac's full build (audited after `season.py` and at the end); the seasons before 2022-23 (box tier: 2009-10, 2010-11 and 2013-14 on) |

## Things that are not obvious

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
