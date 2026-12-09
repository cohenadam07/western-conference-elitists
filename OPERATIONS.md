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
- Every product run that commits data starts a Deploy batch look (`workflow_run`).

Two consequences:

- **Before a merge, list what it will start.** Read each workflow's `on: push` paths against the PR's files. On
  Dec 9, merging #126-#129 started Basketball Savant rebuilds that nobody had written into the order.
- **A GM run can overwrite the GM state.** A GM cloud run downloads `gm-state.enc` when it starts and uploads it
  with `--clobber` when it ends, with nothing in between to stop it overwriting a newer state. Before uploading a
  state built on the Mac, check that no GM run is active or queued
  (`gh run list --workflow "NBA GM Savant cloud refresh" --limit 5`). If one is running, wait for it to end.
- `seed/espn_ids.json` is excluded from the push trigger, so adding an id there starts nothing. Start a run by
  hand if you want it to take effect now.
- **Which pushes start runs.** A push made inside a workflow with its `GITHUB_TOKEN` (the cloud jobs' refresh
  commits) starts no other workflow. That is GitHub's rule, and it is why the jobs chain through `workflow_run`.
  A push with a person's credentials does start them: a merge, a hand commit, or a Mac job that pushes.
  `seed/espn_ids.json` and the GM job's `EXPLAINERS.md` are excluded from the NBA trigger, so a hand commit of
  either starts nothing.

## 2. Deploys are batched, and a forced deploy can be lost in the queue

The site does not deploy on every data commit.

- `scripts/vercel-ignore.sh` tells Vercel to skip a commit whose author is a bot (`bot@wcehoops.com`,
  `actions@users.noreply.github.com`).
- **Any other commit builds production at once** and ships every data commit waiting before it. That includes a
  person's commit, a merged PR, and a message containing `[deploy]`. So a hand commit to `main` is also a deploy.
- `.github/scripts/deploy_batch.py` ships waiting data commits in one deploy:
  - at most one batch every 4 hours (`GAP_H = 4`);
  - none from 1 to 6 am ET (`QUIET`);
  - `force=true` deploys on the run's first look only;
  - a run watches for `WATCH_MINUTES` (340), and when it ends the workflow starts its successor (`force=false`);
  - an hourly cron at :23 is the backup.
- **The queue trap.** The workflow's concurrency group (`deploy-batch`) does not cancel a run in progress, and
  GitHub keeps one pending run per group: a newer pending run replaces an older one. So a forced run dispatched
  while a watcher is running waits behind it. When the watcher ends, its unforced successor can replace the forced
  run, and the forced deploy never happens.
- **To ship once, now:**
  1. Cancel the running watcher and any pending Deploy batch run.
  2. Dispatch `force=true`. It deploys on its first look, then becomes the watcher.
  3. Confirm the deployment is READY (Vercel), then check the live site (section 5).
- A merged PR builds production too, so merging a PR last is the other way to ship once.

## 3. Some red lights are alarms doing their job

A red light is not always a failure to fix. Before treating it as a failure, read the run's Alarms step.

- **The stand-in alarm (Basketball Savant, B11).** A player who has played but has no NBA id is kept under a
  stand-in id (`e` plus his ESPN id). His points stay in the box score and every gate sums them, but he gets no
  card. The run then turns red through its Alarms step ("N player(s) with no NBA id kept under a stand-in id, no
  card"). Every NBA run stays red until each such player has an NBA id. The id comes either from the NBA's
  PlayerIndex (the Mac's daily tracking upload, matched by name) or from `seed/espn_ids.json`, taken from an
  official source. On Dec 9 two players (Aidoo, Austin) were added to the seed and the next run was green.
- **Held transactions (NBA GM Savant).** A transaction counts only when a second source agrees. Until then the run
  exits 2, a warning ("N transaction(s) waiting for a second source"). The Control Room shows exit 2 as a failure
  (B72), so this light can stay red for days without anything being broken.
- **Payrolls complete.** "N teams incomplete" means a waived player's remaining pay has not been reported yet. It
  clears when a source reports it.

## 4. The disk guard on Mac builds

- `pipeline/basketball/gm/peak.py` checks free space on the disk that holds the repo before each heavy GM step.
  Below `MIN_FREE_GB` it stops cleanly with exit 75 and starts nothing.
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
