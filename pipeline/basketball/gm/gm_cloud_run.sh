#!/bin/bash
# gm_cloud_run.sh — GM Savant's refresh in the cloud (.github/workflows/gm-savant-cloud.yml). Module 8.
#
# The repo and its releases are public, so no fetched page ever comes here. What the job carries between nights is
# state_bundle.py's encrypted bundle (gm-state.enc on the gm-state pre-release: the pipeline's parsed outputs and the
# parsed page facts, AES-256 with the GM_STATE_KEY repo secret). Basketball-Reference and NBA.com, which refuse the
# cloud, arrive only as parsed facts from the Mac lane (gm-mac.enc, mac_pull.sh). ESPN is fetched here; the
# player-game tables come from the public Data Room release. The page files are committed to main like Basketball
# Savant's; the bundle goes back up only after a clean pass, so a failed run never replaces a good one.
#   gm_cloud_run.sh [--light | --full]     only what changed (the default), or everything (Mondays)
#   GM_DRY_RUN=1 ...                       the same run anywhere (a Mac rehearsal): everything up to the commit, then
#                                          no commit, no push and no bundle upload; RUNNER_TEMP defaults to a temp dir
set -uo pipefail
cd "$(git rev-parse --show-toplevel)"
DRY="${GM_DRY_RUN:-}"
export RUNNER_TEMP="${RUNNER_TEMP:-$(mktemp -d)}"
GM=pipeline/basketball/gm
export GM_CACHE="$RUNNER_TEMP/gm-cache"            # ESPN pages and the Data Room tables: this run only, never uploaded
export GM_FACTS_ONLY=1
[ -n "${GM_STATE_KEY:-}" ] || { echo "::error::no GM_STATE_KEY secret"; exit 1; }
[ -n "$DRY" ] || { git config user.name "gm-savant-bot"; git config user.email "bot@wcehoops.com"; }
mkdir -p "$GM_CACHE/dataroom" "$GM/out"
. "$GM/built_from.sh"; built_from_mark "$RUNNER_TEMP/gm-built-from"    # the checks after this read what the build read (B663)
. "$GM/state_release.sh"                            # state_download, state_upload: never a release with no state (B95)
state_download gm-state.enc "$RUNNER_TEMP"; r=$?
case $r in
  0) ;;
  2) echo "::error::could not read the gm-state release (3 tries); nothing was changed: run again"; exit 1 ;;
  3) echo "::error::the newest whole gm-state copy would not download (3 tries); nothing was changed: run again"; exit 1 ;;
  4) echo "::error::could not write the state into $RUNNER_TEMP"; exit 1 ;;
  *) echo "::error::no whole gm-state.enc or gm-state-next.enc (state_download $r). Look at 'gh release view gm-state' before putting a saved copy back; mac_pull.sh --seed replaces the cloud's state with the Mac's"; exit 1 ;;
esac
[ -n "$DRY" ] || export MIN_FREE_GB=${MIN_FREE_GB:-4}   # peak.py's disk guard: GitHub runners have about 14 GB free, under the Mac's 15 GB floor
python3 $GM/state_bundle.py unpack "$RUNNER_TEMP/gm-state.enc" || exit 1
state_download gm-mac.enc "$RUNNER_TEMP"; r=$?
if [ $r -eq 0 ]; then
  python3 $GM/state_bundle.py unpack "$RUNNER_TEMP/gm-mac.enc" \
    || echo "::warning::gm-mac.enc did not unpack: tonight runs without the Mac's facts"   # this season's facts and luck margins
elif [ $r -ne 1 ]; then                                               # 1: the Mac has sent none, which is normal
  echo "::warning::gm-mac.enc could not be read (state_download $r): tonight runs without the Mac's facts"
fi
# every season's player-game table from the Data Room (the in-season model reads them; Basketball Savant's refresh
# rewrites the season in progress nightly), the files main's catalog names: since Dec 4 2026 each version is its own
# file, so a pattern over the release would also find old ones (pipeline/dataroom/fetch.py)
python3 pipeline/dataroom/fetch.py nba player_games "$GM_CACHE/dataroom" \
  || echo "::warning::some Data Room player-game tables could not be fetched: in-season grades fall back to the season-start projection for those seasons"
python3 $GM/gm_update.py ${1:-}
rc=$?                                                       # 0 clean, 2 warning (unconfirmed over 48h), else failed
if [ $rc -ne 0 ] && [ $rc -ne 2 ]; then exit $rc; fi
if [ -n "$DRY" ]; then
  echo "dry run: gm_update.py rc=$rc; would commit:"; git status --short public/gms public/gm-savant.html pipeline/basketball/gm/page/EXPLAINERS.md public/dataroom/catalog.json.gz data/gm-refresh.json | head -20
  echo "dry run: would upload gm-state.enc ($(python3 $GM/state_bundle.py pack "$RUNNER_TEMP/gm-state.enc" | tail -1))"
  exit $rc
fi
git add public/gms public/gm-savant.html pipeline/basketball/gm/page/EXPLAINERS.md public/dataroom/catalog.json.gz data/gm-refresh.json   # EXPLAINERS.md: the review copy assemble.py writes beside the page (stale for a week before Dec 9)
# A run that found nothing new changes only the heartbeat's time (last_ok). That alone is not worth a commit, unless
# main's heartbeat is getting old: the freshness alarm (gm-savant-freshness.yml) goes off at 30 hours, so after 20 the
# heartbeat is committed on its own. (Nov 25, 2026: three runs with no news committed 32 files each.)
if [ "$(git diff --cached --name-only)" = "data/gm-refresh.json" ] && python3 - <<'PY'
import datetime as dt, json, subprocess, sys
old = json.loads(subprocess.check_output(['git', 'show', 'HEAD:data/gm-refresh.json']))
new = json.load(open('data/gm-refresh.json'))
age = (dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(old['last_ok'])).total_seconds() / 3600
sys.exit(0 if {**old, 'last_ok': None} == {**new, 'last_ok': None} and age < 20 else 1)
PY
then
  git reset -q -- data/gm-refresh.json
  echo "nothing new since the last refresh ($(git show HEAD:data/gm-refresh.json | python3 -c "import json,sys;print(json.load(sys.stdin)['last_ok'])")): no commit"
fi
# Fourth review (Dec 10): the page goes to main only if the state can go up after it. If the state on the release
# changed while this run worked, state_upload would refuse, and main would show a day the release doesn't hold.
if ! git diff --cached --quiet && ! state_unchanged gm-state.enc "$RUNNER_TEMP/gm-state.enc.from"; then
  echo "::error::nothing was pushed or uploaded: the next run starts from the newer state"; exit 1
fi
if ! git diff --cached --quiet; then
  git commit -q -m "NBA GM Savant: refresh ($(python3 -c "import json;d=json.load(open('data/gm-refresh.json'));print(d['asof'], 'through', d['through'])"))"
  # Main moves while the run works (about 30 minutes): replay the refresh commit on main's newest and push again.
  # The run leaves tracked state files in pipeline/basketball/gm/out changed, so the rebase sets them aside
  # (autostash). The Data Room catalog is the one file other refreshes also write: on a conflict there, main's
  # catalog is kept and NBA is rescanned on top, so both refreshes' entries survive. (Nov 25, 2026: the first
  # refresh to finish could not push, because "git pull --rebase" refused the changed state files.)
  pushed=
  for i in 1 2 3 4; do
    git push -q origin HEAD:main && { pushed=1; break; }
    git fetch -q origin main
    git -c rebase.autoStash=true rebase -q origin/main && continue
    if [ "$(git diff --name-only --diff-filter=U)" = "public/dataroom/catalog.json.gz" ]; then
      git checkout -q --ours public/dataroom/catalog.json.gz    # in a rebase, "ours" is main's side
      python3 pipeline/dataroom/catalog.py nba > /dev/null && git add public/dataroom/catalog.json.gz \
        && GIT_EDITOR=true git rebase --continue > /dev/null && continue
    fi
    git rebase --abort 2> /dev/null
    break
  done
  # A refresh that did not reach main fails the run and keeps the state where it was, so the state never runs
  # ahead of the page: the next run redoes the day from the same start.
  [ -n "$pushed" ] || { echo "::error::the refresh commit could not be pushed to main; the state was not uploaded"; exit 1; }
fi
# B95: the upload is checked. A state that could not be put up fails the run (it used to report success with the
# release left empty), so the Control Room goes red the same night instead of the next run failing at its start.
python3 $GM/state_bundle.py pack "$RUNNER_TEMP/gm-state.enc" || { echo "::error::the state could not be packed; nothing was uploaded"; exit 1; }
# Nothing goes up if the state on the release changed since this run downloaded it (a --seed meanwhile): the newer
# state stays and this run fails red (third review, Dec 10).
state_upload "$RUNNER_TEMP/gm-state.enc" gm-state.enc "$RUNNER_TEMP/gm-state.enc.from" || exit 1
exit $rc
