#!/bin/bash
# cloud_run.sh — one International Savant refresh, or a game-night watcher (GitHub Actions; see
# .github/workflows/international-savant-cloud.yml).
#   cloud_run.sh once [--force]    refresh and publish if a new final has settled
#   cloud_run.sh watch HOURS       check every 5 minutes until today's games are final and published
#   cloud_run.sh dry               a full refresh with no commit: the end-to-end test
# The raw files live only in the Actions cache (.intl-raw); the finished seasons' working files come
# from the intl-bundles branch (the Mac's full build: python3 pipeline/intl/cloud_intl.py bundle <dir>).
set -uo pipefail
cd "${GITHUB_WORKSPACE:?}"
IC=pipeline/intl
export INTL_RAW="$GITHUB_WORKSPACE/.intl-raw" INTL_OUT="$GITHUB_WORKSPACE/.intl-out"
git config user.name "international-savant-bot"
git config user.email "bot@wcehoops.com"

seed() {
  if git fetch -q --depth 1 origin intl-bundles 2>/dev/null; then
    mkdir -p "$INTL_OUT" && git archive FETCH_HEAD | tar -x -C "$INTL_OUT"
  fi
  [ -f "$INTL_OUT/xfg/model.json" ] || { echo "::error::no intl-bundles branch yet (the Mac's full build pushes it)"; exit 1; }
}

publish() {
  git add public/intl data/intl-refresh.json
  # the Parquet copies savant_sql reads (intl.* in the dataroom-2 release): never fails the run
  bash pipeline/dataroom/parquet_publish.sh intl && git add public/dataroom/parquet.json.gz 2>/dev/null \
    || echo "::warning::the Data Room Parquet copies for International Savant were not published"
  git diff --cached --quiet && { echo "nothing changed"; return 0; }
  git commit -q -m "International Savant: refresh $(date -u +%F)"
  for i in 1 2 3 4; do
    git push -q origin HEAD:main && { echo pushed; return 0; }
    git pull -q --rebase origin main || { git rebase --abort; break; }
  done
  git fetch -q origin main && git reset -q --hard FETCH_HEAD
  return 1
}

once() {
  if [ "${1:-}" != "--force" ]; then
    python3 $IC/cloud_intl.py check . ; [ $? -eq 10 ] || return 0
  fi
  python3 -W ignore $IC/cloud_intl.py refresh . || return 1
  publish
}

case "${1:-once}" in
  once) seed; once "${2:-}" ;;
  dry)  seed; python3 -W ignore $IC/cloud_intl.py refresh . && git status --short public/intl | head -40 && python3 $IC/dry_diff.py && echo "dry run: nothing committed" ;;
  watch)
    seed
    end=$(( $(date +%s) + ${2:-5} * 3600 ))
    while [ "$(date +%s)" -lt "$end" ]; do
      once || echo "::warning::refresh failed; trying again in 5 minutes"
      python3 $IC/cloud_intl.py pending . ; [ $? -eq 10 ] || { python3 $IC/cloud_intl.py check . ; [ $? -eq 10 ] || { echo "today's games are final and published"; exit 0; }; }
      sleep 300
    done ;;
esac
