# The Mac's jobs and the WCE SSD

Since Dec 6 2026 the WCE data folders that the Mac's jobs use live on an external SSD, a SanDisk 2 TB,
APFS volume **WCE** (UUID `833F8DA1-A19A-42B9-B789-C44D73AF2984`). Spotlight and Time Machine are off on it.
Each moved folder's old path is now a symlink into `/Volumes/WCE`, so the 90-odd scripts that name
`~/Basketball-Savant` still work:

| old path | lives on WCE | rebuildable? |
|---|---|---|
| `~/Basketball-Savant` | `/Volumes/WCE/Basketball-Savant` | no: raw ESPN copies, CBB archive tars, uncommitted work |
| `~/College-Football-Savant` | `/Volumes/WCE/College-Football-Savant` | no: archive tars, raw files |
| `~/wce-spurs`, `~/wce-film` | `/Volumes/WCE/…` | no: local-only repos, uncommitted video and voice work |
| `~/flappy-hoops-build/fh-final` | `/Volumes/WCE/flappy-hoops-build/fh-final` | its unpushed commits are bundled on the Mac |
| `~/.cache/huggingface` | `/Volumes/WCE/huggingface` | yes (Whisper models) |

`~/.ollama/models` and `~/nba_prospect_model` stay on the Mac, so the news job never needs the SSD.

## Three pieces

**`wce-ssd-guard.sh`, the mount guard.** It runs before every job that needs the SSD. When a folder the job
needs is a symlink into `/Volumes/WCE`, the job starts only if WCE is really mounted. That means:

- an APFS volume is mounted at `/Volumes/WCE`, on its own device (not a folder on the Mac's disk);
- its UUID is WCE's;
- the marker file `/Volumes/WCE/.wce-volume` holds that UUID;
- it is mounted read-write.

Otherwise the job never starts. The reason goes to `~/Library/Logs/wce-ssd-guard.log` and to the job's
light on /control ("skipped: …"), and the guard exits 0.

Nothing can be written into `/Volumes/WCE` on the Mac's own disk. `/Volumes` belongs to root, so no job can
create the folder. A symlink into an unplugged SSD dangles, so a write through it fails.

The guard also enters the job's folder and opens its log (`--cd`, `--log`) after the checks. launchd does
both before any script runs, so a working folder or log on an unplugged SSD would fail the job unreported.

**`wce-jobs/`, the launcher, `~/Applications/WCE Jobs.app`.** macOS refuses a launchd job run as plain
`/bin/bash` any access to an external volume ("Operation not permitted", with no prompt). So launchd runs
this small app instead, and the app runs the guard as its child.

The app runs only the jobs named in `wce-jobs.c`, each with a fixed command, and refuses anything else:

- `basketball-savant-tracking`
- `cbb-mac-pull`
- `gm-pull`
- `contracts-refresh`
- `cfb-mac-archive`
- `ssd-backup`
- `check` (the guard's own test)

The first five commands are the ones their plists ran before Dec 6. Changing a job's command now means
editing `wce-jobs.c` and rebuilding.

On Dec 6 2026, launchd runs through the app reached the SSD with no permission granted at all. A rebuild
changes the app's signature. If that ever costs it access, the jobs' lights say "no permission to read WCE";
then open WCE Jobs once by hand and click Allow.

**`wce-ssd-backup.py`, the nightly backup** (`ssd-backup`, Control Room id `wce-ssd-backup`, 2:10am, when no
other Mac job runs). It copies what can't be rebuilt from the SSD back to the Mac, into `~/WCE-Backup/current/`:

- `espn-cache`
- `out/cbb/archive`
- Basketball-Savant's uncommitted work (whatever `git status` lists; untracked folders whole; not the caches)
- CFB's `archive` and `raw`
- `wce-spurs` and `wce-film`, whole

The rules:

- Incremental: it copies only new files and files whose size or time changed.
- It never deletes from `current/`.
- A replaced version moves to `replaced/<date>/` and is kept 30 days.
- A file that became empty, or lost more than half its size, is held and not copied, and the light goes red.
  To accept it, list it in `~/WCE-Backup/accept-shrink.txt`.
- Every new or changed file is checked against the SSD by SHA-256 after copying.
- Once a week the whole backup is re-checked.
- It skips, with a red light, if the copy would leave the Mac under 10 GB free.

## Installing or rebuilding

```
bash pipeline/mac/install.sh     # guard + backup into ~/.config/wce, builds WCE Jobs.app
```

Then install the plists the usual way: copy into `~/Library/LaunchAgents`, then
`launchctl bootout gui/$(id -u)/<label>` and `launchctl bootstrap gui/$(id -u) <plist>`.

- The four existing plists sit next to their jobs.
- The tracking and backup plists are in `launchd/` here.

Test with `launchctl kickstart gui/$(id -u)/<label>`, never from Terminal: Terminal has its own access to the
SSD, so a run from there proves nothing about launchd.

A new SSD needs its UUID in `wce-ssd-guard.sh` and the marker file:

```
echo <uuid> > /Volumes/<name>/.wce-volume
```
