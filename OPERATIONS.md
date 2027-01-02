# Running the data jobs: triggers, deploys, gates and live checks

Lessons from the merge sitting of Dec 9, 2026, when four bug-squash PRs (#126-#129) were merged and their data
rebuilt and published by hand. Each item below is something the runbook did not expect and had to be worked out
on the day. Read this before merging pipeline code or publishing by hand.

## 1. A merge can start a product run by itself (push triggers)

Some workflows run on a push to `main` that touches their files. Merging a PR that touches them starts a run at
once, whether or not you meant to.

| Workflow | Starts on a push to `main` touching |
|---|---|
| Basketball Savant cloud refresh | `pipeline/basketball/**` (except `seed/espn_ids.json` and `gm/page/EXPLAINERS.md`) and its own workflow file |
| Football Savant refresh | `pipeline/football/**` |
| Connector coverage | `public/*.html`, `public/*.js`, `public/*.json`, `src/App.jsx`, `api/**`, its own test |
| Deploy batch | any push to `main` (it only looks; see section 2) |

College Football Savant's push trigger is on its own branch (`college-football-savant`), not `main`.

Runs then chain:

- A successful Basketball Savant run starts an NBA GM Savant run (`workflow_run`, the light mode).
- Most product runs that commit data start a Deploy batch look (`workflow_run`). Five do not: NBA GM Savant cloud
  refresh, International Savant cloud refresh, NBA GM Savant model refit, NBA front-office news and NBA salary check. They are not in Deploy
  batch's list, and they push with their `GITHUB_TOKEN`, so their commits wait for the running watcher's next look
  (every 5 minutes) or the hourly cron at :23. The salary check's commit is a report no page reads.

What follows from this:

- **Before a merge, list what it will start.** Read each workflow's `on: push` paths against the PR's files. On
  Dec 9, merging #126-#129 started Basketball Savant rebuilds that nobody had written into the order.
- **A re-weighted NBA Savant stops the GM refresh once, on purpose** (B457, Dec 22 2026). `gm/contract_grades.py` compares
  each night's contract grades with the copy in `pipeline/basketball/contracts/data/gm_feed/`; when more than 2% move over
  finished seasons it takes it for missing data and publishes nothing. If the player values did change (new weights or
  positions: the Dec 18 2026 split moved 577 of 2,227 deals), look at the biggest movers, then replace
  `contract_grades.json` and `market_model.json` there with a fresh run of `contracts/gm_model.py`. Never widen the gate.
- **The GM state moves only through `pipeline/basketball/gm/state_release.sh`** (B95, Dec 10 2026). It keeps two
  copies on the `gm-state` release (`gm-state.enc` and `gm-state-next.enc`), replaces the older first, and a cloud
  run puts nothing up (and pushes no page) if the state changed while it worked. `mac_pull.sh --seed` waits for any
  GM cloud run to end. Never `gh release upload … --clobber` the state by hand: one 502 after the delete left the
  release empty on Dec 10. To put a state back, use `state_upload` from that file; the old way (a bare upload, no
  label) still reads, but nothing checks it.
- `seed/espn_ids.json` is excluded from the push trigger, so adding an id there starts no Basketball Savant run.
  Like any person's push, it still builds production and starts a Deploy batch look (section 2). Start a Basketball
  Savant run by hand if you want the id to take effect now.
- **Which pushes start runs.** A push made inside a workflow with its `GITHUB_TOKEN` (the cloud jobs' refresh
  commits) starts no other workflow. That is GitHub's rule, and it is why the jobs chain through `workflow_run`.
  A push with a person's credentials does start them: a merge, a hand commit, or a Mac job that pushes.
  `seed/espn_ids.json` and `gm/page/EXPLAINERS.md` are excluded from the NBA trigger, so a hand commit of either
  alone starts no Basketball Savant run. It still builds production and starts a Deploy batch look.
- **The order of `paths` patterns matters.** GitHub reads them in order: a `!` pattern excludes a file only when
  it comes after the positive pattern that matched it. Put each exclusion after `pipeline/basketball/**`.

## 2. Deploys are batched, and a forced deploy can be lost in the queue

The site does not deploy on every data commit.

- `scripts/vercel-ignore.sh` tells Vercel to skip a commit whose author is a bot (`bot@wcehoops.com`,
  `actions@users.noreply.github.com`).
- **Any other commit builds production at once** and ships every data commit waiting before it. That includes a
  person's commit, a merged PR, and a bot commit whose first line contains `[deploy]`. So a hand commit to `main`
  is also a deploy.
- **Except a PR merged on GitHub that changes nothing on the site** (only `pipeline/`, `tools/`, `audit/`, `.github/`,
  `.claude/`, `research/`, `design/` or notes at the root). It isn't built, ships no waiting data and doesn't reset the
  4 hours. One rule for both scripts: `.github/scripts/site_change.sh`. `[deploy]` in the merge's first line builds it anyway.
- **Pull request previews build only when asked for:** the branch name contains `preview`, or the newest commit's
  message contains `[preview]`. Unasked previews were about half of all builds in December 2026. To preview a branch that has neither, push an empty commit with `[preview]` in it.
- `.github/scripts/deploy_batch.py` ships waiting data commits in one deploy:
  - at most one batch every 4 hours (`GAP_H = 4`), counted from the last commit Vercel built of any kind: a merged
    PR or a hand commit resets the clock too;
  - none from 1 to 6 am ET (`QUIET`);
  - except that injury news during an NFL game window ships past both rules once the last build is at least
    30 minutes old (`INJURY_GAP_MIN = 30`, `decide()`);
  - `force=true` deploys on the run's first look only;
  - a run watches for `WATCH_MINUTES` (340), and when it ends the workflow starts its successor (`force=false`);
  - an hourly cron at :23 is the backup.
- **What a build costs.** Vercel bills its minutes, rounded up, times the machine's processors, at $0.0035 each. The
  "elastic" machine setting moved from 4 processors to 8 on Dec 28, 2026 and one build went from about $0.06 to $0.14
  without getting faster: the build hardly uses a second processor. Skipped commits and canceled builds cost nothing. Three slow jobs run
  beside the rest (`scripts/lib/side-work.mjs`), and `tools/ops/build_cost.mjs` holds all of this.
- **Leave "On-Demand Concurrent Builds" on "Run all builds immediately".** With one build per branch, a data bot's commit
  (skipped) could take the queue place of a merged PR waiting to build, and the PR would not go live.
- **The watcher also starts jobs GitHub skipped** (`.github/scripts/job_starter.py`; today only Football Savant
  injuries). When a time on the job's schedule has passed with no run, and its last run is at least 2 hours old (1 hour
  on Sundays), it starts one. Never while one is queued or running; after 3 failures in a row it waits 6 hours; at most
  20 starts a day. The commits of those runs end with `[watcher]` and don't open the game-window lane, so they add no
  builds: they ship with the next deploy. Its warnings are in the Deploy batch run's log.
- **The queue trap.** The workflow's concurrency group (`deploy-batch`) does not cancel a run in progress, and
  GitHub keeps one pending run per group: a newer pending run replaces an older one. So a forced run dispatched
  while a watcher is running waits behind it, and any newer run replaces it: the watcher's unforced successor, a
  push to `main`, or a listed product's run ending. Then the forced deploy never happens.
- **To ship once, now:**
  1. Cancel the running watcher and any pending Deploy batch run.
  2. Dispatch `force=true`. It deploys on its first look, then becomes the watcher.
  3. Confirm the forced run is in progress, not pending (`gh run list --workflow "Deploy batch" --limit 3`). If a
     new run got in between steps 1 and 2, the forced one is pending behind it again: repeat 1 and 2.
  4. Confirm the deployment is READY (Vercel), then check the live site (section 5).
- A merged PR that changes the site builds production too, so merging one last is the other way to ship once.

## 3. Some red lights are alarms doing their job

A red light is not always a failure to fix. Before treating it as a failure, read the run's Alarms step.

- **The stand-in alarm (Basketball Savant, B11).** A player who has played but has no NBA id is kept under a
  stand-in id (his ESPN id with a minus sign, so it can never meet an NBA id). His points stay in the box score and every gate sums them, but he gets no
  card. The run then turns red through its Alarms step ("N player(s) with no NBA id kept under a stand-in id, no
  card"). Every NBA run stays red until each such player has an NBA id. The id comes either from the NBA's
  PlayerIndex (the Mac's daily tracking upload, matched by name) or from `seed/espn_ids.json`, taken from an
  official source. On Dec 9 two players (Aidoo, Austin) were added to the seed and the next run was green.
- **The NBA's team ball screen table (NBA Savant, B510).** Amber, not red. NBA.com has served the same team table since
  Dec 18, 2026 while its player table goes on, so the team block is withheld and the players' numbers go out. No check
  of ours failed. It clears by itself when NBA.com updates the table. Any failed ball screen check is still red.
- **Exit 2 (NBA GM Savant).** `gm_update.py` exits 2, a warning, for any of three reasons. Read the detail line to
  tell which, because only the first is an alarm doing its job:
  - **Held for more than 48 hours** (`WARN_H`). A transaction or front-office change counts only when a second
    source agrees. While it waits, under 48 hours, the run exits 0; after that it exits 2 until a source confirms it.
  - **Basketball-Reference's executive pages more than 14 days behind the games** (`tenures.STALE_DAYS`). The
    incumbents are kept. This needs the Mac: `br_execs.py fetch`, then `parse`.
  - **An open vacancy** (`credit_gate.json`, `open_vacancies`). A team's head left, and its games are credited to
    nobody until a successor is named.

  Until B72's fix is merged, the Control Room shows exit 2 as a failure, so the light can stay red for days.
- **Payrolls complete.** "N teams incomplete" means some player on the team has no sourced figure
  (`contracts/complete.py`). It may be a waived player whose remaining pay no source has reported, or a deal no
  source calls a minimum. The team's total is withheld until a source reports it. The light is amber at first and
  red from the third day (`RED_AFTER_DAYS`).
- **NBA teams match everywhere** (`teams-agree`, the last step of every GM Savant refresh, no Mac needed). First it moves a
  traded player's contract to his new team (`contracts/follow_trades.py`): only when ESPN's rosters, a dated ESPN trade line
  and Sleeper's rosters agree, and never a salary. Then it compares every rostered player's team on cards, contracts and GM
  Savant (`teams_agree.py`; what differs, and since when, is in `data/teams-agree.json`). Amber: a trade is reported but not
  yet official, or one product is behind. Red: a check failed and nothing was changed, or a difference is three days old;
  the line names the player. A trade Hoops Rumors' list still marks as agreed (`trade_list.py`) stays amber however old it is, and
  the three days start when it is official. "Official and not in GM Savant" with the Mac away: read the linked story and add the
  trade, with its sources, to `PRESS_TRADES` in `gm/facts.py`. No script enters picks: their conditions need reading. "GM Savant's
  picks differ from Hoops Rumors' trade list" (B653): an official trade there gives a team another number of picks, by year and
  round, than GM Savant has. Read the linked story; when ours is wrong, correct it with its sources in `TRADE_PICKS` in
  `gm/facts.py`; when it is only the list's wording, add the day and team to `WORDING` in `trade_list.py` with the reason.
  Amber at once, red on the third day. GM Savant takes its trades from Basketball-Reference through the Mac, so it is usually the last.
- **The Value tab held back (NBA Savant).** "NBA Savant Value tab held back: ..." means that tab's numbers failed their
  second calculation on tonight's files (`contract_value/gate.py`). The rest of NBA Savant published. The page shows no
  Value numbers for the season and says why, and the next run that passes brings them back by itself. In the
  autumn the job may also warn that the new season "has no price yet": per-$1M numbers show and worth does not, until
  last season joins the last era of the tab's own price of a point (`contract_value/point.json`), `contract_value/title_value.py` is run
  (another playoffs of minutes, another season of contenders: championship value and worth both read that title curve), then `contract_value/point.py`,
  `contract_value/build.py` and `contract_value/title_price.py` (each season's price of a title chance, which GM Savant reads too).
- **The new-deal forecast held back (NBA Savant).** "NBA Savant new-deal forecast held back: ..." is the same gate on what
  a player would be worth on a new deal (`contract_value/forecast.py`). Only that card is hidden, and the next run that
  passes brings it back. Once a year, after `build.py`: `forecast_fit.py draft` (June's class), `forecast_fit.py playoffs` (playoff minutes), then
  `forecast_fit.py <folder of player_games tables>`, then `forecast.py`. Until that is done `check:savant-paid` fails on
  "run forecast_fit.py for the season that finished". Who missed games and why (`contract_value/injuries.json`) is brought up
  to date by the same gate every night, from the night's box scores and ESPN's open injuries; "injuries.json was not brought
  up to date" is a warning, not a failure: last night's file stands.
- **Team title chances held back (NBA Savant).** "NBA Savant team title chances held back: ..." is the third gate, on each team's title
  chance this season with and without its players (`contract_value/own_title.py`, `public/contract-value/own.json`). Only that line is
  hidden, and the next run that passes brings it back. "The schedule does not give every team 82 games" means ESPN moved or dropped a
  game: run `own_title.py schedule` to read it again. Once a year, after the Finals: `own_title.py test`, and the sentence the guide test asks for.
- **NBA salary check.** Every night `contracts/outside_check.py` compares our salaries with Fanspo's 30 payroll pages. It is a
  check, never a source: don't copy a Fanspo figure. "N to look up" (amber) names players whose gap has no reason on
  file. Find a published report, then add it to `contracts/data/reported_splits.json` (yearly salaries) or
  `reported_charges.json` (waived players); if ours is right, say why in `outside_known.json`. An entry stops applying by
  itself once the lists change. Red means the salaries are over two days old, so the Mac's nightly refresh has stopped.
  Spotrac and SalarySwish don't allow automated reading; leave them.
- **Options and guarantees (B456).** The nightly contract refresh reads Hoops Rumors' trackers (`contracts/reported_terms.py`)
  and lists, in the build's print and in `contracts_current.json` under `reported_terms.guarantee_gap`, each player whose
  guaranteed total still differs from Basketball-Reference's. Look for a published report and add it to
  `contracts/data/reported_terms.json` with its link. Don't guess: a gap with no report stays listed. Basketball-Reference
  can be the one behind (Dorian Finney-Smith's 2027-28).
- **Front-office news.** `gm-front-office.yml` reads five outlets' feeds every two hours (`gm/fo_news.py`). A hiring or
  firing counts once two of them report it, and that starts a GM Savant run; one outlet alone is held and shown. Amber:
  one outlet's report has stood alone for two days. Red: fewer than two feeds could be read. To correct one, edit `gm/fo_news.json` by hand. A team
  whose GM left and has no successor on file gives GM Savant's "open vacancy" warning (above) until one is named.

- **RAPM (NBA Savant).** Every line starts "RAPM:" or "3-year RAPM". The fit for the season in progress failed one of its
  checks (`rapm_live.py`: too few games pass the play-by-play checks, the second calculation disagrees, or the code
  raised), so the page keeps the last published RAPM and says so in `savant-current.json` ("stale"). Everything else in
  the refresh went out. If the line names a season whose stints are not saved, do section 7.
- **CBB March odds and outlook (`cbb-next`).** "nothing published" lists the checks that failed (`next_refresh.py`, `gate`), and the page
  keeps its last good files. "stale" means the college refresh is behind, so look at that first. "Run next_freeze.py" means a new
  season began and `pipeline/college/seed/next/` has not been remade (COLLEGE-BASKETBALL-SAVANT.md, "March odds").
- **Adjusted EPA (NFL Savant).** Lines starting "FAILED:" after "== check adjusted EPA" mean its two calculations disagree or a
  number is out of range. The whole refresh stops and the page keeps yesterday's file. A yellow "not being made" warning is
  different: the new season's yearly state has not been built. See "Every August" in `pipeline/football/adjepa/README.md`.

## 4. The disk guard on Mac builds

- `pipeline/basketball/gm/peak.py` checks free space on the disk that holds the repo before each heavy GM step.
  Below `MIN_FREE_GB` the step does not start: `peak.py` exits 75. `gm_update.py` and `run_chain.sh` both report
  that as a failed step and exit 1, so a Mac run and the cloud job show a failure, not 75.
- The default floor is 15 GB, set after the Mac once ran out of disk in the middle of a build. The cloud runs the
  same build with `MIN_FREE_GB=4` (`gm_cloud_run.sh`; runners have about 14 GB free).
- The Mac usually has 11-13 GB free, under the default floor. A full GM build on the Mac needs either room made
  first or a lower floor for that one run (`MIN_FREE_GB=10 python3 gm_update.py --full` on Dec 9, which ran at
  12.2 GB and finished at 12.1 GB). Lowering the floor is a person's decision, made per run.
- Keep scratch files and new worktrees on the WCE SSD (`/Volumes/WCE/`), not the Mac disk.

## 5. Check the live site, not only the files

A job that succeeds has only proven what it checks. After publishing by hand, and after any deploy that carries a
fix, check what a reader sees:

1. **The deploy.** The production deployment for the commit is READY (Vercel). The commit's GitHub status reads
   "Deployment has completed".
2. **The Data Room.** Through the connector, `savant_sql` on the table and season you changed. Use the season
   filter guard: an explicit `season` filter plus a `COUNT(DISTINCT season)` column. Compare against a number you
   wrote down before.
3. **The pages.** One connector call per product you changed, on a case named in the fix (a coach page, a GM page,
   a board). Write down the value you saw.
4. **The banner.** `wce_whats_new` shows what the homepage banner shows now.
5. **The jobs.** The Control Room feed (`/api/status?part=jobs`, with the status key; never print it). It shows
   each job's last state and its detail line.

Record the result of each check with its number.

## 6. Before merging code that publishes

- List and cancel every running or queued run of the products whose publishing code changes. No run should hand
  over between old code and new code.
- After the merge, dispatch fresh runs. Upload Data Room Parquet only after the merge, in the same step, through
  the versioned switch.
- One heavy build at a time.

## 7. RAPM: when a season ends

3-year RAPM uses this season and the two before. The season in progress is fit on every cloud refresh; a finished one
comes from two saved files. Do this once, after the last regular-season game and before the next season starts (until
then the next season's 3-year number is held back and its light is red). On the Mac, with the ESPN games of the season in
its cache and the NBA's team game log in the engine's cache (`2026-27` as the example):

```
cd pipeline/basketball
python3 rapm_extract.py 2026-27             # the stints, from the saved ESPN games
python3 rapm.py finish 2026-27              # checks the whole season, then writes seed/rapm-stints/2026-27.json.gz
                                            # and seed/ext-rapm/2026-27.json, or neither, with the reason
```

Commit the two files. The page keeps the season's last nightly fit until the season moves to the archive; the history
build (`build_ext.py`, `basketball-savant-ext.yml`) then takes RAPM from the saved file. `seed/rapm-stints/` needs only
the two newest finished seasons, so the oldest can go; `seed/ext-rapm/` keeps every season.
