#!/bin/bash
# avail_reports.sh — the Big 12's and ACC's current availability reports, nightly in season (launchd
# com.wcehoops.cfb-reports, 11:40pm ET = 04:40 UTC, inside the robots window; Adam, Dec 3 2026). The guard runs first
# (robots.txt and terms on the vendor and both conference sites, against the baseline); then one public POST per
# conference; every response is archived on the Mac; WORK/avail_reports.parquet is rebuilt. A new robots or terms,
# a 403/429, or `python -m pipeline.cfb.avail_reports off "<reason>"` switches the source off until a person deletes
# ~/College-Football-Savant/avail_reports_off.json; that, or a format change, checks in as a failure (the Control
# Room's red light and its ntfy alarm). Nothing leaves the Mac: how reports reach the cloud is Adam's decision.
# Log: ~/College-Football-Savant/logs/cfb-reports.log
set -uo pipefail
SITE="${SITE:-$HOME/western-conference-elitists}"
CODE="${CODE:-$SITE/.worktrees/savant-bot}"
PY="${PYTHON:-$HOME/College-Football-Savant/venv/bin/python}"
LOG="$HOME/College-Football-Savant/logs/cfb-reports.log"
mkdir -p "$(dirname "$LOG")"
[ -t 1 ] || exec >> "$LOG" 2>&1
echo "=== $(date '+%Y-%m-%d %H:%M:%S') ==="

[ -f "$HOME/.config/wce/control-room.env" ] && . "$HOME/.config/wce/control-room.env"
CR="$SITE/.worktrees/savant-bot/.github/scripts/control-room.sh"
checkin() { [ -n "${WCE_STATUS_KEY:-}" ] && [ -f "$CR" ] && WCE_STATUS_KEY="$WCE_STATUS_KEY" WCE_NTFY_TOPIC="${WCE_NTFY_TOPIC:-}" WCE_SOURCE=mac PYTHON="${PY:-python3}" bash "$CR" cfb-reports "$@" >/dev/null 2>&1 || true; }
RUNLOG=$(mktemp); exec > >(tee -a "$RUNLOG") 2>&1
checkin start "Started on the Mac"
trap 'rc=$?; sleep 0.2; bad=$(grep -E "SOURCE OFF|FORMAT CHANGED|Traceback" "$RUNLOG" | tail -1 | cut -c1-280); last=$(grep -v "^===" "$RUNLOG" | tail -1 | cut -c1-280); if [ $rc -eq 0 ] && [ -z "$bad" ]; then checkin success "${last:-Ran clean}"; else checkin failure "${bad:-${last:-exit $rc}}"; fi; rm -f "$RUNLOG"' EXIT
cd "$CODE" || { echo "no code at $CODE"; exit 1; }
[ -f pipeline/cfb/avail_reports.py ] || { echo "pipeline/cfb/avail_reports.py is not on main yet: nothing to do"; exit 0; }
"$PY" -m pipeline.cfb.build active >/dev/null 2>&1 || { echo "offseason: no reports to read"; exit 0; }
"$PY" -W ignore -m pipeline.cfb.avail_reports nightly
