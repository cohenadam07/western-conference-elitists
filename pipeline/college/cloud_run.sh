#!/bin/bash
# cloud_run.sh — one College Basketball Savant refresh, or a slate watcher (GitHub Actions; see
# .github/workflows/college-basketball-savant-cloud.yml).
#   cloud_run.sh once [--force]    refresh and publish if a new final has settled
#   cloud_run.sh watch HOURS       check every 5 minutes until today's slate is published; college
#                                  days run from about noon to 3am ET, so a watcher hands over to a
#                                  fresh one after HOURS
#   cloud_run.sh dry               a full refresh with no commit: the end-to-end test
#   cloud_run.sh determinism S..   determinism.py on whole seasons, finished ones too, publishing nothing: each
#                                  season is pulled from ESPN (2 requests at a time) into the runner's temporary
#                                  folder, which no cache keeps, then built twice under two hash seeds
# Before anything is staged, every final's copy must be within its re-fetch window (cloud_cbb.py overdue)
# and the on/off credit audit (audit_onoff.py gate) must pass. If either fails,
# nothing is published: the run's files are put back so the site keeps the last good data, the Control
# Room hears why, and the run exits 3 (a watcher stops; the next scheduled one tries again).
set -uo pipefail
cd "${GITHUB_WORKSPACE:?}"
CC=pipeline/college
: "${RUNNER_TEMP:=/tmp}"
# Both folders are kept by actions/cache: the CBBD ledger has to outlive a run, or the cap means nothing.
export COLLEGE_HOME="$GITHUB_WORKSPACE/.cbb-home" ESPN_CBB_CACHE="$GITHUB_WORKSPACE/.espn-cbb-cache" CBCS_OUT="$GITHUB_WORKSPACE/.cbcs-home"
# A determinism run keeps its raw pulls out of the cached folders: a finished season's archive stays on the Mac.
[ "${1:-}" = determinism ] && export COLLEGE_HOME="$RUNNER_TEMP/cbb-home" ESPN_CBB_CACHE="$RUNNER_TEMP/espn-cbb-cache" CBCS_OUT="$RUNNER_TEMP/cbcs-home" ESPN_CBB_WORKERS=2
git config user.name "college-savant-bot"
git config user.email "bot@wcehoops.com"

seed() {
  # finished seasons' working files (the Mac's full build pushes them, cloud_cbb.py bundle)
  if git fetch -q --depth 1 origin cbb-bundles 2>/dev/null; then
    mkdir -p "$COLLEGE_HOME" && git archive FETCH_HEAD | tar -x -C "$COLLEGE_HOME"
  fi
  [ -d "$COLLEGE_HOME/ratings" ] || { echo "::error::no cbb-bundles branch yet"; exit 1; }
  # College Basketball Coaching Savant's inputs (the Mac pushes them: coaching/cloud_cbcs.py bundle)
  if git fetch -q --depth 1 origin cbcs-bundles 2>/dev/null; then
    mkdir -p "$CBCS_OUT" && git archive FETCH_HEAD | tar -x -C "$CBCS_OUT"
  fi
  # rung 2: the Mac's raw files, when it has pushed any (a refresh only: they are the season in progress)
  if [ "${MODE:-}" != determinism ] && git fetch -q --depth 1 origin cbb-data 2>/dev/null; then
    S=$(python3 -c "import sys;sys.path.insert(0,'$CC');import config;print(config.CURRENT)")
    mkdir -p "$ESPN_CBB_CACHE/$S/raw" "$ESPN_CBB_CACHE/$S/from-mac"
    git show FETCH_HEAD:cbb-data.tar.enc | openssl enc -d -aes-256-cbc -pbkdf2 -pass env:CBBD_API_KEY | tar -xz -C "$ESPN_CBB_CACHE/$S/from-mac" \
      && cp -n "$ESPN_CBB_CACHE/$S/from-mac"/*.json.gz "$ESPN_CBB_CACHE/$S/raw/" 2>/dev/null
  fi
}

# The correctness gate (Dec 2 2026): the season's tables must keep the credit rule (each possession and
# its points to one ten; players' possessions and on-court points 5 x the team's; stints agreeing with
# the player rows), and the published on/off must be the one those tables give. Then (Dec 3 2026) the
# season in progress is built twice more from the same inputs under two hash seeds (determinism.py) and
# every published file must come out byte-identical: an order that depends on the seed (a set walked
# where a tie is decided) changes data from run to run with nothing new in the feed. On failure: the run's
# files are put back (the site keeps serving the last good commit), nothing reaches the Data Room
# release, the Control Room gets the reason, and the caller exits 3.
AUDIT_FAILED=3
audit_gate() {
  local out rc why
  # Dec 2026: no publishing from a copy of ESPN that should have been asked for again and was not (a
  # failed re-fetch, or one the Mac asked for that never came): espn_cbb.overdue
  out=$(python3 -W ignore $CC/cloud_cbb.py overdue . 2>&1); rc=$?
  echo "$out" | tail -22
  if [ $rc -eq 0 ]; then
    out=$(python3 -W ignore $CC/audit_onoff.py gate --public public 2>&1); rc=$?
    echo "$out" | tail -30
  fi
  if [ $rc -eq 0 ]; then
    # 1.7.0: the shot and assist counts against shots.pkl, and the published file against both
    out=$(python3 -W ignore $CC/audit_shotstats.py gate --public public 2>&1); rc=$?
    echo "$out" | tail -20
  fi
  if [ $rc -eq 0 ]; then
    # 1.7.0: could every published number be true? bounds, coverage, drift against the last finished season
    local S0; S0=$(python3 -c "import sys;sys.path.insert(0,'$CC');import config;print(config.CURRENT)")
    out=$(python3 -W ignore $CC/sanity.py "$S0" --public public 2>&1); rc=$?
    echo "$out" | tail -30
  fi
  if [ $rc -eq 0 ]; then
    # Dec 24 2026: every published position against ESPN's listing, height, weight and career rates
    local S1; S1=$(python3 -c "import sys;sys.path.insert(0,'$CC');import config;print(config.CURRENT)")
    out=$(python3 -W ignore $CC/positions.py gate "$S1" --public public 2>&1); rc=$?
    echo "$out" | tail -12
  fi
  if [ $rc -eq 0 ]; then
    local S; S=$(python3 -c "import sys;sys.path.insert(0,'$CC');import config;print(config.CURRENT)")
    out=$(python3 -W ignore $CC/determinism.py "$S" --parallel --work "$RUNNER_TEMP" 2>&1); rc=$?
    echo "$out" | tail -34
    [ $rc -eq 0 ] && return 0
  fi
  why=$(echo "$out" | tail -1 | cut -c1-240)
  echo "::error::College Basketball Savant not published: $why"
  git checkout -q -- public data 2>/dev/null
  git clean -fdq -- public/cbb public/cbcs public/dataroom data 2>/dev/null
  # In a workflow the job's own check-in at the end reports the failure, with this reason (control-room.sh
  # reads it): reporting here too counted the run twice and the last word was "Failed at: Refresh".
  if [ -n "${RUNNER_TEMP:-}" ]; then
    echo "Not published, last good data kept: $why" > "$RUNNER_TEMP/control-room-detail"
  else
    bash .github/scripts/control-room.sh college-savant failure "Not published, last good data kept: $why" || true
  fi
  return $AUDIT_FAILED
}

# The publish order (Dec 4 2026, pipeline/dataroom/push.sh). The site's files are committed and put on the latest main
# before any Data Room file is built; the catalog, the college-to-NBA links and the Parquet copies are then written on
# top of main as it is, the Parquet files go up under new names (nothing live changes), and the index that names them
# joins the same commit, which is pushed. A conflict in the catalog or the manifest is rebuilt from both sides. Not
# pushed: the checkout goes back to main and the live site and Data Room keep what main has (Dec 4: a queued run
# rebased onto a GM commit, stopped on catalog.json.gz and failed after its Parquet was already live).
publish() {
  audit_gate || return $?
  local S; S=$(python3 -c "import sys;sys.path.insert(0,'$CC');import config;print(config.CURRENT)" 2>/dev/null)
  dr_begin "College Basketball Savant: refresh $(date -u +%F)" public/cbb data/cbb-refresh.json \
    $([ -f data/cbb-raw-manifest.json ] && echo data/cbb-raw-manifest.json) $([ -d public/cbcs ] && echo public/cbcs) || return 1
  # The connector's Data Room catalog: every season's row counts and dates for the college tables savant_data serves
  # straight from public/cbb and public/cbcs. All of them, not only the season in progress: a rebuilt bundle changes
  # finished seasons too, and their old counts would stay (B509). About 12 seconds. Never fails the run.
  python3 pipeline/dataroom/catalog.py cbb >/dev/null 2>&1 \
    || echo "::warning::the Data Room catalog update for college basketball failed"
  # college player -> NBA player links for cbb.pro_links (ids only; graded against the site's own links
  # before anything is written): never fails the run
  python3 pipeline/dataroom/pro_links.py >/dev/null 2>&1 \
    || echo "::warning::the college-to-NBA links (cbb.pro_links) were not rebuilt"
  # and the Parquet copies the analysis tools read (savant_sql, savant_analyze): never fails the run either
  [ -n "${S:-}" ] && bash pipeline/dataroom/parquet_publish.sh cbb "$S"
  dr_finish public/dataroom/catalog.json.gz public/dataroom/pro_links.json.gz public/dataroom/parquet.json.gz
}

once() {
  dr_sync                                     # build on main as it is now, not as it was when the run was queued
  if [ "${1:-}" != "--force" ]; then
    python3 $CC/cloud_cbb.py check . ; [ $? -eq 10 ] || return 0
  fi
  python3 -W ignore $CC/cloud_cbb.py refresh . || return 1
  coaching
  predictions
  publish; local rc=$?
  [ $rc -eq $AUDIT_FAILED ] && { echo "private page step skipped: the audit failed"; return $rc; }
  if [ "${DATAROOM_TEST_PUSH_FAIL:-0}" != 0 ] || dr_branch_run; then echo "private page step skipped: a test run"; return $rc; fi
  private_page
  return $rc
}

# A private page's nightly step, from a private repository (read-only deploy key). It reads this
# run's tables and uploads through the page's own endpoint; it commits nothing here and never fails
# the run.
private_page() {
  [ -n "${WCE_DOWNHILL_DEPLOY_KEY:-}" ] && [ -n "${SCOUTING_UPLOAD_TOKEN:-}" ] || { echo "private page step: not configured, skipped"; return 0; }
  local d="$RUNNER_TEMP/wce-downhill" k="$RUNNER_TEMP/wce-downhill.key"
  ( umask 077; printf '%s\n' "$WCE_DOWNHILL_DEPLOY_KEY" > "$k" )
  rm -rf "$d"
  if GIT_SSH_COMMAND="ssh -i $k -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new" git clone -q --depth 1 git@github.com:cohenadam07/wce-downhill.git "$d"; then
    CBB_PIPELINE="$GITHUB_WORKSPACE/$CC" python3 -W ignore "$d/downhill_cloud.py" || echo "::warning::the private page step failed; College Basketball Savant is unaffected"
  else
    echo "::warning::the private page step could not fetch its code; College Basketball Savant is unaffected"
  fi
  rm -f "$k"
}

# College Basketball Coaching Savant rides along, continue-on-error: its failure is a warning, and
# College Savant's own files publish either way.
coaching() {
  if [ -f "$CBCS_OUT/registry.json" ]; then
    python3 -W ignore $CC/coaching/cloud_cbcs.py refresh . || echo "::warning::college coaching refresh failed; College Basketball Savant is unaffected"
  else
    echo "::warning::no cbcs-bundles branch yet; college coaching refresh skipped"
  fi
}

# The Predictions tab (/cbb-savant#predictions, predictions.py) rides along too, after the season's files it reads. A failed
# check keeps the tab's last good files and turns its own light red in the Control Room (cbb-predictions); College
# Savant publishes either way. A run of a branch says nothing to the Control Room. Then other sites' scores beside ours
# (predictions.py rivals), and first the replayed games take ESPN's corrected results (predictions.py corrected): a failure there keeps the last good comparison, with its own dates, and turns the same light red.
predictions() {
  local out rc more fix
  if fix=$(python3 -W ignore $CC/predictions.py corrected 2>&1); then echo "$fix" | tail -8; fix=
  else
    fix="predictions are up to date, a corrected past result is not: $(echo "$fix" | tail -1)"
    git checkout -q -- public/cbb/predictions 2>/dev/null
    echo "::warning::$(echo "$fix" | cut -c1-240)"
  fi
  out=$(python3 -W ignore $CC/predictions.py refresh 2>&1); rc=$?
  echo "$out" | tail -5
  if [ $rc -ne 0 ]; then
    git checkout -q -- public/cbb/predictions 2>/dev/null; git clean -fdq -- public/cbb/predictions 2>/dev/null
    echo "::warning::predictions not updated: $(echo "$out" | tail -1 | cut -c1-240)"
  elif more=$(python3 -W ignore $CC/predictions.py rivals 2>&1); then echo "$more" | tail -2
  else
    rc=1; out="predictions are up to date, the comparison with other sites is not: $(echo "$more" | tail -1)"
    git checkout -q -- public/cbb/predictions/rivals.json.gz 2>/dev/null
    echo "::warning::$(echo "$out" | cut -c1-240)"
  fi
  if [ $rc -eq 0 ] && [ -n "$fix" ]; then rc=1; out="$fix"; fi
  [ "$MODE" = dry ] || dr_branch_run && return 0
  if [ $rc -eq 0 ]; then bash .github/scripts/control-room.sh cbb-predictions success "$(echo "$out" | tail -1 | cut -c1-240)" || true
  else bash .github/scripts/control-room.sh cbb-predictions failure "Not updated, last good predictions kept: $(echo "$out" | tail -1 | cut -c1-200)" || true; fi
  return 0
}

MODE="${1:-once}"
. pipeline/dataroom/push.sh
seed
case "$MODE" in
  once) once "${2:-}"; exit $? ;;
  dry)  python3 -W ignore $CC/cloud_cbb.py refresh . ; rc=$?; coaching; predictions
        python3 -W ignore $CC/audit_onoff.py gate --public public | tail -30; [ "${PIPESTATUS[0]}" -eq 0 ] || rc=$AUDIT_FAILED
        S=$(python3 -c "import sys;sys.path.insert(0,'$CC');import config;print(config.CURRENT)")
        python3 -W ignore $CC/determinism.py "$S" --parallel --work "$RUNNER_TEMP" | tail -34; [ "${PIPESTATUS[0]}" -eq 0 ] || rc=$AUDIT_FAILED
        git status --short public/cbb public/cbcs data | head -20; du -sh public/cbb; exit $rc ;;
  determinism)
    shift; rc=0
    [ $# -gt 0 ] || { echo "::error::determinism: no seasons given"; exit 1; }
    for S in "$@"; do
      [[ "$S" =~ ^20[0-9]{2}-[0-9]{2}$ ]] || { echo "::error::determinism: not a season: $S"; exit 1; }
      echo "== $S: pulled from ESPN"
      python3 -W ignore $CC/espn_cbb.py pull "$S" | tail -2 || { rc=1; continue; }
      python3 -W ignore $CC/determinism.py "$S" --parallel --work "$RUNNER_TEMP" | tail -34; r=${PIPESTATUS[0]}
      [ $r -eq 0 ] || rc=$r
      rm -rf "$ESPN_CBB_CACHE/$S"
    done
    exit $rc ;;
  watch)
    end=$(( $(date +%s) + ${2:-5} * 3600 ))
    while :; do
      once; rc=$?
      [ $rc -eq $AUDIT_FAILED ] && exit $rc          # a correctness failure won't mend in 5 minutes
      [ $rc -eq 1 ] && echo "::warning::this check failed; trying again in 5 minutes"
      python3 $CC/cloud_cbb.py pending . ; [ $? -eq 10 ] || { echo "slate done"; exit 0; }
      if [ "$(date +%s)" -ge "$end" ]; then
        gh workflow run college-basketball-savant-cloud.yml --ref main -f mode=watch; exit 0
      fi
      sleep 300
    done ;;
esac
