#!/bin/bash
# cloud_run.sh — College Football Savant's refresh on GitHub Actions (college-football-savant-refresh.yml).
#   cloud_run.sh once     refresh the season being played from ESPN; commit and push only if a file changed
#   cloud_run.sh dry      the same refresh, nothing committed: the end-to-end test
# The cloud holds no history: past seasons' files are already in public/cfb, and what the current season
# needs from them is committed in pipeline/cfb/state (state.py). Raw ESPN responses stay in the Actions cache
# and on Adam's Mac (pipeline/cfb/archive.py), never in git or a release (Adam, Nov 10 2026).
set -uo pipefail
cd "${GITHUB_WORKSPACE:?}"
export CFB_HOME="$GITHUB_WORKSPACE/.cfb-home"
mkdir -p "$CFB_HOME"
git config user.name "college-football-bot"
git config user.email "bot@wcehoops.com"
. pipeline/dataroom/push.sh

# The connector's Data Room, the season being played: plays (hosted, a release file) and team-games (public/dataroom)
# from the tables the refresh just wrote (pipeline/dataroom/cfb.py). Built here, published by publish(). Never fails.
DR_BUILT=0
dataroom() {
  local y; y=$(python3 -c "from pipeline.cfb import config as C; print(C.CURRENT)") || return 0
  DR_SEASON=$y
  export DATAROOM_HOSTED="${RUNNER_TEMP:-/tmp}/dataroom"
  if python3 -W ignore pipeline/dataroom/cfb.py plays "$y" && python3 -W ignore pipeline/dataroom/cfb.py games "$y"; then
    DR_BUILT=1
  else
    echo "::warning::the Data Room's college football tables failed"
    bash .github/scripts/control-room.sh dataroom-cfb failure "The plays and games tables could not be built (pipeline/dataroom/cfb.py)" || true
  fi
  return 0
}

# The publish order (Dec 4 2026, pipeline/dataroom/push.sh): the site's files (and the public Data Room tables) are
# committed and put on the latest main first; the plays file and the Parquet copies then go up under new names
# (nothing live changes), and the catalog and manifest that name them join the same commit, which is pushed. Not
# pushed: the checkout goes back to main, and the live site and Data Room keep what main has.
publish() {
  dataroom
  dr_begin "College Football Savant: refresh $(date -u +%F)" public/cfb data/cfb-refresh.json pipeline/cfb/state/heads.json public/dataroom/cfb || return 1
  [ $DR_BUILT = 1 ] && bash pipeline/dataroom/publish.sh cfb "$DR_SEASON"   # checks in as dataroom-cfb on /control, red or green
  dr_finish public/dataroom
}

case "${1:-once}" in
  once)
    dr_sync                                   # build on main as it is now, not as it was when the run was queued
    python3 -m pipeline.cfb.build active || { echo "offseason: nothing to refresh"; exit 0; }
    python3 -W ignore -m pipeline.cfb.build refresh || exit 1
    publish ;;
  dry)
    python3 -W ignore -m pipeline.cfb.build refresh; rc=$?
    git status --short public/cfb data | head -20; git status --short public/cfb | wc -l; du -sh public/cfb
    exit $rc ;;
esac
