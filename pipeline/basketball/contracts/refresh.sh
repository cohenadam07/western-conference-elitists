#!/bin/bash
# refresh.sh — the Contract tab's refresh on the Mac (Module 5): refresh.py, then publish the tab's files and check in
# with the Control Room (job contracts-refresh). launchd: launchd/com.wcehoops.contracts-refresh.plist (10:40 PM every
# night; refresh.py runs only when due). Publishing pushes the rebuilt files to main only with CT_PUBLISH=1 (the
# launchd job, from its clean checkout of main); by hand it builds and reports without pushing.
set -uo pipefail
cd "$(dirname "$0")"
PY="${CT_PYTHON:-python3}"
set -a; source "${WCE_CONTROL_ROOM_ENV:-$HOME/.config/wce/control-room.env}" 2>/dev/null; set +a
ROOT="$(cd ../../.. && pwd)"
"$PY" -c "import sys; sys.path.insert(0,'.'); import refresh, json, os, datetime as d; last=json.load(open(refresh.STATE)) if os.path.exists(refresh.STATE) else {}; ok,why=refresh.due(d.datetime.now(), last.get('success_at')); sys.exit(0 if ok else 9)" || { echo "$(date '+%F %T') not due"; exit 0; }
# never beside GM Savant's Mac lane (both read Basketball-Reference): wait for it up to 30 minutes, else the next wake
. ../gm/mac_lock.sh; mac_lock contracts-refresh 30 || exit 0
bash "$ROOT/.github/scripts/control-room.sh" contracts-refresh start 2>/dev/null || true
"$PY" refresh.py --force; rc=$?
detail=$("$PY" scripts_detail.py 2>/dev/null || echo "see out/refresh_last.json")
if [ $rc -eq 0 ] && [ "${CT_PUBLISH:-}" = "1" ]; then
  cd "$ROOT"
  git add public/contracts pipeline/basketball/contracts/data
  if ! git diff --cached --quiet; then
    git -c user.name="WCE contracts bot" -c user.email="bot@wcehoops.com" commit -q -m "Contract tab refresh: $detail"
    for attempt in 1 2 3; do
      git pull -q --rebase origin main && git push -q origin HEAD:main && { echo "pushed: $detail"; break; }
      [ $attempt -eq 3 ] && { echo "git push failed"; rc=1; }
      sleep 20
    done
  else
    echo "no file changed"
  fi
  cd - >/dev/null
fi
bash "$ROOT/.github/scripts/control-room.sh" contracts-refresh $([ $rc -eq 0 ] && echo success || echo failure) "$detail" 2>/dev/null || true
# the payroll-complete check: its own light, amber while a team is incomplete, red from the third day
if [ $rc -eq 0 ]; then
  bash "$ROOT/.github/scripts/control-room.sh" contracts-complete "$("$PY" scripts_detail.py state)" "$("$PY" scripts_detail.py line)" 2>/dev/null || true
fi
exit $rc
