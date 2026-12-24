# The WCE Data Room, every sport

The connector's raw rows behind every Savant, behind two tools: `savant_dictionary` (the catalog, and
every column defined) and `savant_data` (one season of one table: filters on any column, columns,
one sort, 500 rows a call, paging). Both are on the public address, free. They replace the six
per-sport tools (`nba_coaching_data`, `cbb_data`, `cbb_coaching_data` and their three dictionaries),
which answer the same rows from the new tool (the parity check). The build brief is
[research/data-room/BUILD.md](research/data-room/BUILD.md).

Connector 3.7.0 (3.8.0 adds WCE Pro analysis on top; see below). Up-front tool text: **89,998 → 87,284 characters** (cap 90,000), 84 → 80 tools.

## Tables

| sport | table | one row per | seasons | rows | gz total | largest season | where |
|---|---|---|---|---|---|---|---|
| nfl | plays | play | 1999–2026 | 1,259,650 | 63.6 MB | 3.0 MB | release |
| nfl | player_games | player-game (regular season) | 1999–2026 | 546,424 | 41.7 MB | 2.6 MB | release |
| nfl | games | team-game | 1999–2026 | 14,824 | 1.0 MB | 0.04 MB | public |
| nba | player_games | player-game (regular season) | 1996-97–2025-26 | 736,410 | 26.0 MB | 1.0 MB | release |
| nba | shots | field-goal attempt | 1996-97–2025-26 | 5,934,239 | 104.9 MB | 4.1 MB | release |
| cfb | plays | play | 2014–2026 | 1,698,793 | 65.5 MB | 6.2 MB | release |
| cfb | games | team-game | 2014–2026 | 22,312 | 1.4 MB | 0.12 MB | public |
| ufc | fights | fighter-fight | 1994–2026 | 17,976 | 1.4 MB | 0.08 MB | public |
| ufc | rounds | fighter-round | 1994–2026 | 42,190 | 1.8 MB | 0.11 MB | public |
| nba | coaching_games, _stints, _units, _rotation, _decisions | (unchanged) | 1996-97 / 2002-03 on | 3.0 M | — | — | site (bcs/data) |
| nba | gm_tenures, assets, asset_events, gm_decisions, gm_seasons | tenure; asset; asset move; front-office decision (both grades); GM-team-season | all / 1978-79 on | 85,166 | 2.0 MB | — | site (gms/data) |
| nba | salaries, team_payroll, cap_thresholds | player-season-team salary (tagged, with each source's figure); team-season payroll, tax and line; season thresholds with sources | 1984-85 on (salaries to 2031-32) | 21,617 | — | — | site (contracts/data) |
| cbb | games, player_games, units, possessions | (unchanged) | 2009-10 / 2024-25 / 2025-26 on | 2.8 M | — | — | site (cbb/) |
| cbb | coaching_games … coaching_programs (7) | (unchanged) | 2009-10 / 2013-14 / 2023-24 on | 1.7 M | — | — | site (cbcs/data) |

25 tables, about 17.6 million rows. Every column of the nine new tables is defined in
`public/dataroom/dictionary.json` (836 columns: what, unit, source, first season, caveat), and
`savant_dictionary(sport, table)` returns them; Football Savant's 288 per-game rates take their
definitions from its own metric registry. Columns that start late say so: NFL participation
(formation, personnel, box, pressure) 2016 on, coverage and routes 2018 on, FTN charting 2022 on;
college football's charted layer 2025 week 9 on.

**Not built, and why**
- **NBA shots: `assisted`** is in the table and always null. The NBA's shot chart carries no assist;
  joining the play-by-play shot by shot is on the review list.
- **NBA 2026-27 player-games and shots** are not uploaded yet. The season in progress is built by the
  cloud refresh through the same ESPN shim the page uses and reconciled with the season card the same
  pass writes before anything is kept (`nba.build_current`); a local build could not match the live
  card's snapshot (it was cut at 03:55 UTC with the Nov 10 West Coast games in play, and ESPN corrects
  box scores between snapshots), so it waits for the first refresh after merge.
- **NBA shots in the season in progress: `area` and `range`** are null (ESPN has no such fields).

## Hosting

- **public/** (`public/dataroom`, served gzipped like `cbb/` and `cbcs/`): the catalog, the dictionary,
  and the four small tables. **5.4 MB** of growth (limit: 150 MB).
- **GitHub release assets** (tag `dataroom`, pre-release, `<sport>-<table>-<season>.json.gz`): the five
  large tables, **302 MB, 129 files**, never in git (`out/dataroom/` is ignored). Cost: **nothing**.
  The connector fetches a season at run time and caches it inside a raw-JSON budget (80 MB); one call
  reads at most one season's file of one table (checked).
- **Every version is its own file (Dec 4, 2026).** A refresh never replaces a file a reader can reach: a season
  whose bytes changed goes up as `<sport>-<table>-<season>.<first 12 hex of its sha256>.json.gz` (or `.parquet`),
  to the first release with room (`dataroom`, `dataroom-2`, `dataroom-3`, `dataroom-4`), and the catalog (`asset`, `release`)
  and the Parquet manifest name it. Seasons last written before Dec 4 keep their old plain names until their next
  refresh. Readers always take the file the index names (`api/_dataroom.js`, `api/_sql.js`,
  `pipeline/dataroom/fetch.py` for GM's download).
- **The publish order** (`pipeline/dataroom/push.sh`, every refresh that uploads): build on the latest main; commit
  the site's files on the latest main; upload under new names; the index joins that same commit, which is pushed. A
  conflict in the catalog or manifest is rebuilt from both sides (`merge3.py`). If the push fails, nothing live has
  changed: main, the site and the Data Room keep the version main names. After a push, `live.py cleanup` deletes
  the old versions of that run's tables that neither main, the live deployment (and every Production deployment of
  the last 24 hours) nor the last 24 hours of index commits names. Before this, a refresh uploaded over the live
  file and then pushed; a failed push left the Data Room ahead of main and the site (Dec 4: college basketball,
  three times).
- **The nightly check** (`dataroom-live-check.yml`, `live.py check`, 09:41 UTC): every file main's index and the
  live deployment's index name is in its release with the bytes the index says (GitHub's sha256 digest; the size
  where an old manifest entry has none), and no release is near GitHub's 1,000 files. Otherwise the Control Room's
  `dataroom-live` light goes red. `npm run check:dataroom-publish` tests the order end to end against a local
  origin, including a forced push failure.
- **Never overwrite (Dec 4, 2026).** No upload replaces a release file: there is no `--clobber` on any Data Room
  upload, and `dr_put` refuses a name the release already holds with other bytes. A refused upload stops the run's
  uploads, the run is not pushed, and it fails (its Data Room light and its own check-in go red). The same bytes
  under the name are the same version and stand; an upload GitHub never finished (state `starter`) is cleared.
- **Stale code (Dec 4, 2026).** Each run remembers the commit its publishing code came from (`DR_START_MAIN`) and,
  before uploading (`dr_begin`) and before pushing (`dr_finish`), compares the publishing code (`DR_CODE` in
  `push.sh`: the publish scripts, `api/_dataroom.js`, the four `cloud_run.sh` and the six workflows) with main's.
  If main's changed, the run stops without uploading or pushing, and fails. Why: an NBA watcher started at 11:16 on
  the old code ran on through #123's merge. Its functions were still the old ones in memory while its pull had put
  the new scripts on disk, and at 16:01 it wrote 64 Parquet files over their live names.
- **`npm run check:dataroom`** also runs `tools/dataroom/publish_e2e.test.sh`: each of the six products' real publish
  lines (taken from its script or workflow), with the Parquet rebuild, against a release of versioned names only.
  It checks both guards, and a control: the Parquet builder's stand-in from before Dec 4's fix must fail NBA, NFL
  and CFB. That stand-in knew only plain names, so the first CFB and NFL publishes after #123 built no Parquet.

### Changing the publishing code

Before merging any change to a path in `DR_CODE` (`pipeline/dataroom/push.sh`):

1. List every running or queued run of the six products. They are the six workflows in `DR_CODE`:
   `gh run list --workflow <file> --status in_progress` and `--status queued`.
2. Cancel them all, watchers included. No handovers: a watcher that hands over starts its successor on the code it
   pulled, and the run itself publishes on until it ends.
3. Merge.
4. Dispatch a fresh run of each product on main.

Any run missed still stops by itself at its next upload (the stale-code guard), failed. A run started after the merge
publishes.

### Publishing the college football play ids as text (once, with the merge of B397)

ESPN's play ids have 18 digits. A reader in JavaScript rounds a whole number over 2^53, so `cfb.plays` gave two to four
plays of a game one id. The writers now keep `play_id` as text, and refuse a whole number that long in any table
(`common.py`, `parquet.mjs`). The published seasons need no rebuild: their JSON holds every digit. They are written
again with the id as text, and the Parquet copies follow in the same step, all thirteen seasons or none.

Until this is done a college football refresh still publishes its page and its JSON, but its Parquet copy of the plays
stays as it was and `dataroom-cfb` is red, naming the season that still holds numbers. So it goes between the merge and
the fresh runs (steps 3 and 4 above), from a clean checkout of main on the Mac's SSD, `gh` signed in, in bash:

```
git fetch -q origin main && git worktree add --detach /Volumes/WCE/wce-worktrees/cfb-play-ids origin/main
cd /Volumes/WCE/wce-worktrees/cfb-play-ids && ln -s ../clean-main/node_modules node_modules
export TMPDIR=/Volumes/WCE/tmp SEASONS=2014-2026 W=/Volumes/WCE/tmp/cfb-play-ids; mkdir -p "$TMPDIR"
bash <<'STEPS'
set -e
python3 pipeline/dataroom/fetch.py cfb plays "$W/in"
export DATAROOM_HOSTED=$W/out
python3 pipeline/dataroom/cfb.py retype "$SEASONS" "$W/in"
. pipeline/dataroom/push.sh
dr_begin "College Football Savant: Data Room play ids as text [deploy]"
bash pipeline/dataroom/publish.sh cfb
dr_finish public/dataroom
STEPS
```

It should say 13 seasons fetched, 0 failed; 13 JSON and 13 Parquet files uploaded (or 12 JSON, if a refresh already
wrote the season in progress as text); "12 seasons the schema change adds hold the same rows and values in the columns
they had"; no `::warning::`; `pushed:`. If it prints a warning, main's index still names the old files and nothing a
reader gets has changed. `tools/dataroom/widen.test.sh` (case 6) runs these lines on made-up seasons. Once it is live,
in `savant_sql`: `SELECT season, count(*), count(DISTINCT (game_id, play_id)), any_value(typeof(play_id)) FROM cfb.plays
GROUP BY season` gives two equal counts and VARCHAR in every season. `tools/dataroom/health.mjs` holds the two newest
seasons to that every day.

## Refresh

Each sport's existing refresh rebuilds its season in progress, `continue-on-error`, so a Data Room
failure can't block a Savant page:

| sport | where |
|---|---|
| NBA | `pipeline/basketball/cloud_refresh.py` (inside the shim, after the page's refresh) and `cloud_run.sh` (upload, catalog) |
| NFL | `football-savant-refresh.yml`, step "Data Room — the season in progress" |
| CFB | `pipeline/cfb/cloud_run.sh` `dataroom()` |
| UFC | `ufc-savant-refresh.yml`, step "Data Room" |
| CBB | `pipeline/college/cloud_run.sh` (catalog counts; its tables are the page's own files) |

`tools/dataroom/identity.sh`: a refresh of the current season is **byte-identical** to a full build,
all four sports. It found that Basketball Savant's in-season minutes depended on Python's hash seed
(`espn_tables.py` iterated sets when it filled a period's starting five and when it trimmed a sixth
man); both now go by id, and the overflow keeps the man coming in.

## Checks

| check | result |
|---|---|
| Reconciliation (`tools/dataroom/reconcile.py`) | **236 of 236** checks pass; every season of every new table, against the Savant page's own numbers |
| The tool (`tools/dataroom/check.mjs`) | every table reachable (newest and oldest season), every filter op incl. dates, paging covers every row once, helpful errors, one file a call |
| Parity | the same rows, totals, next offsets, data dates and dictionaries as all six old tools |
| Freshness (`tools/savant-mcp/freshness.mjs`) | 26 tables and tool families, all fresh; a deliberate lag in each sport (`--lag nba` … `--lag ufc`) fails that sport alone, and passes again without it |
| No stamp ahead of its data | every stamping tool's date is its newest row (test in `tools/savant-mcp/check.mjs`) |
| Coverage | `coverage.json` lists all 25 tables |
| `check:savant` | 317 pass, 0 fail, 4 skipped (the redis-server tests; it is not installed on this Mac), the exam and the Data Room checks included |
| `check:whats-new` | pass |

Reconciliation, per table (each row: seasons checked, what was compared):

| table | seasons | compared against |
|---|---|---|
| nfl plays | 28 of 28 | dropbacks, EPA per dropback, EPA per carry, 8,512 player-seasons vs Football Savant |
| nfl games | 28 of 28 | plays, EPA, dropbacks, runs, sacks both ways, 893 team-seasons vs the team table |
| nfl player_games | 28 of 28 | pass attempts, targets, receptions, 15,215 player-seasons vs the season card |
| nba player_games | 30 of 30 | 3PA, FTA, 2PA, TS%, 14,514 player-seasons vs the Basketball Savant card |
| nba shots | 30 of 30 | zone attempts and makes vs the shot-zone bars (14,511); heat-map counts (10,912); every shot's team, opponent and home vs its player-game (5,934,239) |
| cfb plays | 13 of 13 | dropbacks (garbage time out and in), EPA per dropback, rushes, EPA per rush, 11,577 players vs the season file |
| cfb games | 13 of 13 | plays, EPA per play, success rate, 19,100 team-games vs the game file |
| ufc fights | all years | fights, minutes, strikes landed and absorbed per minute, win %, 2,779 fighters vs UFC Savant career totals |
| ufc rounds | 5 years | significant strikes summed over rounds equal the fight row, 3,648 fights |

**Speed.** On the Vercel preview, cold cache (a season no instance had read), the slowest call per
table: cfb plays 1.71 s (2015, 138k rows), nba shots 1.31 s (2018-19, filtered and sorted), nfl
player_games 1.02 s, nfl plays 0.93 s, nba player_games 0.33 s, nba coaching_games 0.29 s, cbb
player_games 0.31 s, cbb coaching_games 0.24 s. Limit: 10 s. The four public/ tables (UFC, NFL and
CFB team-games) are read off the live site, so on a preview they answer only after the merge.
Per-season file sizes are in the catalog (`bytes` for each season).

## The analyst exam

`tools/savant-mcp/exam/`: 80 questions (20 NBA, 20 NFL, 12 college basketball, 12 college football,
8 UFC, 8 across tools or sports; 12 traps), each a recipe whose gold answer is computed from the data
files by code (`exam.mjs gold`) with its tolerance and the tool calls that reach it. The self-check asks
every answerable question through the connector and compares: **68 of 68** on local files, every trap's
proof holding (a trap with a proof shows the data really lacks it, e.g. 2026 formation is null). It
runs in `check:savant` and weekly on the live address (`connector-coverage.yml`). `RUN.md` is the exam
for an assistant with the connector alone, scored against the gold.

## Freshness lights

`connector-freshness.yml` runs after every sport's refresh and daily, and checks in one light per sport
with the Control Room: **Connector freshness — NBA, NFL, college football, college basketball, UFC**
(List and Timeline tabs). Red names what lags. Only the daily run fails on lag, which emails it, as the
30-hour alarms do. `basketball-savant-freshness.yml` keeps its 30-hour heartbeat and now checks the
basketball tables and tools (`--only nba,cbb`).

## WCE Pro analysis (connector 3.8.0, founders only for now)

`savant_sql` (read-only SQL over every table and season) and `savant_analyze` (compare, regress, stability,
trend, distribution, with intervals and clustered errors) run on WCE's server over **Parquet copies** of these
tables: one file per sport, table and season beside the JSON in the `dataroom` release (511 files, 297 MB),
written by `pipeline/dataroom/parquet.mjs` from the same rows `savant_data` serves and checked against them
(511 of 511 seasons identical, row for row). Each sport's refresh rewrites its season in progress after its JSON
(`pipeline/dataroom/parquet_publish.sh`, from `publish.sh` and the college run, `continue-on-error`), and
`freshness.mjs` judges the copies like the JSON. The JSON files and `savant_data` are unchanged.

The tools are listed only on founder-tier keys (`tools/keys/tier.mjs`) until `PRO_ANALYSIS_OPEN` opens them to
every key; the public address and its up-front text are byte-identical to 3.7.0. Where they are listed,
`savant_sql` also does `savant_data`'s and `savant_dictionary`'s jobs, which keeps that listing under the
90,000-character cap. No What's New line yet: it waits until the tools open. The full write-up is
[ANALYSIS.md](ANALYSIS.md); the brief is [research/analysis/BUILD.md](research/analysis/BUILD.md).

## More analysis tables, and a health check (Nov 24, 2026)

An audit of the basketball tables through `savant_sql` found the base clean (NBA shots equal box-score attempts in
all 30 finished seasons, no player-game twice) and a list of things an analysis could not do. This adds what can be
built from files already in `public/`, as **analysis-only tables** (`pipeline/dataroom/analysis_tables.mjs`; like
`nba.player_seasons` they are in the Parquet manifest, not the catalog, so `savant_data`, `savant_dictionary` and the
public address are unchanged):

| table | one row per | seasons | rows | Parquet | what it is for |
|---|---|---|---|---|---|
| `nba.games` | game | 1996-97 on | 38,275 | 0.8 MB | both game ids (ESPN's and the NBA's), the type (RS / PO / PI), teams, score, possessions: the join between the box-score tables and the coaching tables, and the playoff flag the stints lack |
| `nba.player_game_onoff` | player-game | 2002-03 on | 646,595 | 6.5 MB | the stints summed: counted possessions on the floor each way, the score while he was on, his team's game totals |
| `nba.player_stats` | player-season-stat | 1979-80 on | 2.17 M | 9.2 MB | every card stat (up to 207 a season) with its value, both percentiles and its low-sample flag, read through `savant_query`'s own code |
| `cbb.player_seasons` | college player-season | 2009-10 on | 77,241 | 1.8 MB | team, position, class, age, size, games, minutes, possessions, qualified, recruiting |
| `cbb.player_stats` | college player-season-stat | 2009-10 on | 2.29 M | 19 MB | raw and opponent-adjusted value and sample for every card stat |
| `cbb.pro_links` | college player who reached the NBA | one file | 1,274 | 0.02 MB | college id to NBA id: the site's 409 links plus 865 matched on name and age |

The stat tables are tall on purpose: a new stat on a card is a new row, never a new column, so a refresh cannot fail
the stored schema.

**Filling themselves in.** `parquet_publish.sh` now writes, for an analysis-only table, every season the manifest does
not hold yet as well as the season in progress, and adds a season to the manifest only once its file is uploaded. So
after a merge the next NBA refresh and the next college refresh upload all 137 files (about 37 MB, 90 seconds of
building) and commit the manifest; until then nothing names a file the release lacks.

**Catalog tables fill themselves in too, under a cap (Nov 25, 2026).** NBA GM Savant (#91) added three catalog tables
(`nba.asset_events`, `nba.gm_decisions`, `nba.gm_seasons`) and the refresh wrote only their season in progress, so the
manifest held 2026-27 alone and `savant_sql` saw one season. `parquet_publish.sh` now builds, for every table, each
season it should have that the manifest lacks (a catalog table: every season the catalog lists), unless those missing
files number more than `BACKFILL_MAX_FILES` (200) or come to more than `BACKFILL_MAX_MB` (500, estimated from the
table's bytes per row): then it builds none of them, logs a warning, and still refreshes the seasons in progress. The
numbers are at the top of the script (or `PARQUET_BACKFILL_MAX_FILES` / `PARQUET_BACKFILL_MAX_MB` for one run).
`PARQUET_DRY_RUN=1 bash pipeline/dataroom/parquet_publish.sh nba` prints the plan and stops; `PARQUET_DRY_RUN=build`
also builds into a temporary folder for exact sizes and puts the manifest back, with no upload. On Nov 25 the plan was
the three GM tables only: 142 files, 2,412,454 bytes.
A tripped cap is a failure, not just a log line: its warning makes that sport's `dataroom-<sport>` light on
/control red (and sends the phone push), through `publish.sh`'s one check-in or, run on its own, the script's own;
`tools/dataroom/check.mjs` holds each link of that path.

**Checks** (`tools/dataroom/analysis_tables.mjs`, in `check:dataroom` and `check:savant`): one row a game and a key
that is unique in every table; every regular-season game joins `nba.player_games` (1,230 of 1,230 in 2024-25, and
all 2,460 team scores equal the box scores' sums); five on the floor in 99%+ of team-games of the newest finished season (95% in the oldest stint seasons);
`nba.player_stats` equals the season file's core stats cell for cell (swapping two columns on purpose fails the test);
`cbb.player_stats` equals `public/cbb/s`; a Parquet round trip.

**The college-to-NBA match** (`pipeline/dataroom/pro_links.py`, run in the college refresh) needs the same name and
a college age that agrees with the NBA birthdate in every season on file, one player each side. The site's own links
are held out and grade it before anything is written: 393 of the 394 in reach found, all 393 the same player. Under
99.5% agreement it writes nothing. Only ids are written.

**What the audit found in the stints** (they feed RAPM, so it is written down): the stint points of a team-game
equal the final score in 86% of team-games in 2024-25, 84% in 2025-26, 91% so far in 2026-27 and 65% in 2010-11; the rest are short, usually
by one point (one 2010-11 game by 79). Rebuilt plus-minus equals the box score's in about 40% of player-games and is
within 2 points in 93%. Four 2025-26 playoff games and eight 2026-27 games have no stints.

**Said out loud now** (`api/_dataroom.js`): a table's seasons name what is missing between the first and the last
("2009-10 to 2026-27 (not 2011-12, 2012-13)"); `cbb.games` says where the closing line exists (none in 2023-24 and
2024-25: those lines came from CollegeBasketballData, which may not be served) and how far lineups go;
`cbb.player_games` says it has no rebound split or plus-minus; `cbb.possessions` says what `opp_five` is; the college
rotation table is labeled player-season, which is what it holds.

**Data Room health** (`tools/dataroom/health.mjs`, `dataroom-health.yml`, daily): the audit's checks on the two
newest seasons, from the release's Parquet copies. Hard checks fail the job: shots against attempts, no player-game
twice, two teams a game, college box points against the score. Gaps to watch are warnings with the number. Nov 24:
30 checks, 25 ok, 5 to watch (fouls drawn and blocked attempts blank in 2026-27, `assisted` never built, 246 of 254
games with stints), none failed.

**Not in this change** (needs play-by-play the Mac holds, or a stored-schema rewrite): `assisted` on shots; fouls
drawn and blocked attempts in the season in progress; a possession-level NBA table; playoffs in `nba.player_games`
and `nba.shots`; the stint gaps above; ids beside the names in `cbb.possessions` (`cbb.units` has them since Dec 18:
`player_ids`); a college shots table; the college rebound split.

**Dec 18 2026 (B52, B80):** the five names in `cbb.units.players` and `cbb.possessions.five` are separated by `"; "`, not
`", "`: a name can hold a comma, and "Wesley Cardet, Jr." made 79 of Providence's 2024-25 units read as six players.
`cbb.units.player_ids` is the same five as ESPN ids, in the same order. `cbb.possessions.lineup_ok` is the game's own
flag (`cbb.games.lineup_ok`): every possession that lists three or four players (181, Dec 18) is in a game whose
lineups failed their check, which every lineup figure leaves out. No ids column on possessions: a second string on a
million rows a season ran `parquet.mjs` out of a 2 GB heap.

## RAPM in `nba.player_seasons` (Dec 21, 2026)

Fourteen columns, from the page's own season files: `rapm3`, `orapm3`, `drapm3` (3-year, 2005-06 on), `rapm1`, `orapm1`,
`drapm1` (one season, 2003-04 on), the half-width of each one's 90% range (`<column>_moe`), and the possessions behind the
two totals (`rapm3_poss`, `rapm1_poss`). Null before those seasons. The definitions are in the table's dictionary. The new
Parquet files are uploaded by the first run after the merge, never before it.

## International Savant in savant_sql (Dec 2, 2026)

Six **analysis-only** tables, schema `intl` (`pipeline/dataroom/intl_tables.mjs`), read from the page's own files under
`public/intl/` (the contract is `pipeline/intl/README.md`). Like `cbb.player_stats` they are in the Parquet manifest, not
the catalog, so `savant_data`, `savant_dictionary` and the public address are unchanged. In SQL: `intl.games`,
`intl.player_games`, `intl.player_seasons`, `intl.player_stats`, `intl.units`, `intl.movers`; `dictionary: {sport: 'intl'}`
lists them and `{sport: 'intl', table}` gives every column (what, unit, source, first season, caveat).

| table | one row per | first build (2026-27, EuroLeague + EuroCup so far) |
|---|---|---|
| `intl.games` | game | 268 rows, 7 KB |
| `intl.player_games` | player-game box line (min, box, possessions on, plus-minus, PIR) | 5,881 rows, 87 KB |
| `intl.player_seasons` | player-league-season: bio (age, never a birthdate), volume, qualified, his position pool, NBA / CBB / Draft Savant ids | 748 rows, 29 KB |
| `intl.player_stats` | player-league-season-stat: raw, adjusted, with garbage time, sample, settle point, four percentiles with the pool named | 28,727 rows, 343 KB |
| `intl.units` | listed lineup (2 to 5 men), team-season | 6,231 rows, 196 KB |
| `intl.movers` | player-side-season (EuroLeague, EuroCup, Next Gen, NBA, D1), one file `all` | 2,060 rows, 128 KB |

- **One file a season, every league in it**, sorted by `league` first: filter `league` as well as `season`. Club codes repeat
  across leagues, so joins go on league, season and the id. Leagues and seasons come only from `public/intl/index.json.gz`.
- **Replaced past seasons of release-hosted tables** (`cfb.plays`, `nfl.plays`, `nfl.player_games`, `nba.shots`, `nba.player_games`,
  B487): the manifest keeps the checksum of the published file each Parquet copy was made from (`src_sha`). When the
  catalog names another file, the next publish writes that season's copy again. Copies from before Dec 2026 have none,
  so each run holds up to 5 seasons a table to their source (`PARQUET_RELEASE_LOOKS`), starts no new one after 90 seconds of it, and logs how many are left.
- **Stated types** (`types` on each table, honoured by `parquet.mjs`): possessions are whole in a play-by-play season and
  fractional where they are estimated from the box, and settle points arrive with a later build; inferring from the first
  season would have fixed a type the next one could not fit.
- **Filling in.** `bash pipeline/dataroom/parquet_publish.sh intl` builds every season the index lists that the manifest
  lacks (about 27 seasons x 5 tables + movers, inside the backfill cap) and the season in progress; `intl.units` gains a
  season once that season's team files carry lineups. Nothing runs it yet: the International Savant refresh should, after
  `build.py`.
- **Checks**: `tools/dataroom/analysis_tables.mjs` (in `check:dataroom`): every column defined; no birthdate, image or event
  column; team points from the box lines equal the final score (536 of 536 team-games); games played equal the log rows;
  every stat cell equals the players file's; units' ids in the players file's form (a fixture with the lineup build's bare
  codes); movers row for row; a Parquet round trip with the stated types. `freshness.mjs` judges the copies against the
  build's own newest game (3 days, September to May).
- **Found by the units check**: EuroCup 2026-27 BOS has a man (`el015182`) in 17 listed units with no box line and no
  people entry. Named in the check, left for the International Savant build.
- **Not for betting**: every table's note says so (Sportradar holds EuroLeague betting-data rights through 2031).
