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

dataroom() {
  # The connector's Data Room, the season being played: plays and team-games from the tables the
  # refresh just wrote (pipeline/dataroom/cfb.py), uploaded by publish.sh. Never fails the run.
  local y; y=$(python3 -c "from pipeline.cfb import config as C; print(C.CURRENT)") || return 0
  export DATAROOM_HOSTED="${RUNNER_TEMP:-/tmp}/dataroom"
  if python3 -W ignore pipeline/dataroom/cfb.py plays "$y" && python3 -W ignore pipeline/dataroom/cfb.py games "$y"; then
    bash pipeline/dataroom/publish.sh cfb "$y"   # checks in as dataroom-cfb on /control, red or green
  else
    echo "::warning::the Data Room's college football tables failed"
    bash .github/scripts/control-room.sh dataroom-cfb failure "The plays and games tables could not be built (pipeline/dataroom/cfb.py)" || true
  fi
  return 0
}

publish() {
  dataroom
  git add public/dataroom 2>/dev/null
  git add public/cfb data/cfb-refresh.json data/cfb-predictions pipeline/cfb/state/heads.json
  git diff --cached --quiet && { echo "nothing changed"; return 0; }
  git commit -q -m "College Football Savant: refresh $(date -u +%F)"
  for i in 1 2 3 4; do
    git push -q origin HEAD:main && { echo pushed; return 0; }
    git pull -q --rebase origin main || { git rebase --abort; break; }
  done
  git fetch -q origin main && git reset -q --hard FETCH_HEAD
  return 1
}

portal_list() {
  # The bowl portal rule's list (pipeline/cfb/portal_daily.py): the Mac pushes it to the data branch cfb-portal once a
  # day from Dec 1 to the title game. Missing is fine: the rule then says it is idle.
  git fetch -q --depth=1 origin cfb-portal 2>/dev/null && git show FETCH_HEAD:portal.json > "$CFB_HOME/portal.json" \
    && echo "portal list: $(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(len(d["rows"]), "men, pulled", d["pulled"])' "$CFB_HOME/portal.json")" \
    || { rm -f "$CFB_HOME/portal.json"; echo "portal list: none on cfb-portal"; }
  return 0
}

report_table() {
  # The Big 12's and ACC's availability reports (Adam, Dec 3 2026, option a): the Mac pushes the season's derived rows,
  # encrypted, to the data branch cfb-reports; opened here with the repository secret CFB_REPORTS_KEY into the table
  # the model reads. Missing, no key, or a file that will not open: the model runs on its other signals, with a warning.
  rm -f "$CFB_HOME/work/avail_reports.parquet"
  [ -n "${CFB_REPORTS_KEY:-}" ] || { echo "::warning::reports: no CFB_REPORTS_KEY secret: the other signals stand"; return 0; }
  git fetch -q --depth=1 origin cfb-reports 2>/dev/null && git show FETCH_HEAD:reports.enc > "$RUNNER_TEMP/reports.enc" \
    || { echo "::warning::reports: none on cfb-reports: the other signals stand"; return 0; }
  python3 -W ignore -m pipeline.cfb.avail_reports unseal "$RUNNER_TEMP/reports.enc" || echo "::warning::reports: the derived file did not open: the other signals stand"
  rm -f "$RUNNER_TEMP/reports.enc"
  return 0
}

case "${1:-once}" in
  once)
    python3 -m pipeline.cfb.build active || { echo "offseason: nothing to refresh"; exit 0; }
    portal_list
    report_table
    python3 -W ignore -m pipeline.cfb.build refresh || exit 1
    python3 -W ignore -m pipeline.cfb.predlog append || echo "::warning::the prediction log was not written"
    publish ;;
  dry)
    portal_list
    report_table
    python3 -W ignore -m pipeline.cfb.build refresh; rc=$?
    python3 -W ignore -m pipeline.cfb.predlog append --dry || echo "::warning::the prediction log failed"
    git status --short public/cfb data | head -20; git status --short public/cfb | wc -l; du -sh public/cfb
    exit $rc ;;
esac
