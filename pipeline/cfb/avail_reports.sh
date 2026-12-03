#!/bin/bash
# avail_reports.sh — the Big 12's and ACC's current availability reports, nightly in season (launchd
# com.wcehoops.cfb-reports, 11:40pm ET = 04:40 UTC, inside the robots window; Adam, Dec 3 2026). The guard runs first
# (robots.txt and terms on the vendor and both conference sites, against the baseline); then one public POST per
# conference; every response is archived on the Mac; WORK/avail_reports.parquet is rebuilt. A new robots or terms,
# a 403/429, or `python -m pipeline.cfb.avail_reports off "<reason>"` switches the source off until a person deletes
# ~/College-Football-Savant/avail_reports_off.json; that, or a format change, checks in as a failure (the Control
# Room's red light and its ntfy alarm). Then the cloud's copy (Adam, Dec 3 2026, option a): the season's DERIVED rows
# only (player id, team, game, status, source label, posting time), encrypted with ~/.config/wce/cfb-reports.key (the
# repository secret CFB_REPORTS_KEY holds the same key), pushed as one parentless commit to the data branch
# cfb-reports, which Vercel skips and the refresh opens (cloud_run.sh). The raw archive never leaves the Mac.
# DRY_RUN=1 does everything but the push.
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
trap 'rc=$?; sleep 0.2; bad=$(grep -E "SOURCE OFF|FORMAT CHANGED|Traceback|push failed" "$RUNLOG" | tail -1 | cut -c1-280); last=$(grep -v "^===" "$RUNLOG" | tail -1 | cut -c1-280); if [ $rc -eq 0 ] && [ -z "$bad" ]; then checkin success "${last:-Ran clean}"; else checkin failure "${bad:-${last:-exit $rc}}"; fi; rm -f "$RUNLOG"' EXIT
cd "$CODE" || { echo "no code at $CODE"; exit 1; }
[ -f pipeline/cfb/avail_reports.py ] || { echo "pipeline/cfb/avail_reports.py is not on main yet: nothing to do"; exit 0; }
"$PY" -m pipeline.cfb.build active >/dev/null 2>&1 || { echo "offseason: no reports to read"; exit 0; }
"$PY" -W ignore -m pipeline.cfb.avail_reports nightly || exit $?

D=$(mktemp -d)
"$PY" -W ignore -m pipeline.cfb.avail_reports seal "$D/reports.enc" || { echo "push failed: seal"; exit 1; }
cat > "$D/README.md" <<'TXT'
Data branch, rewritten nightly in season by the Mac (pipeline/cfb/avail_reports.sh). reports.enc: CFB Savant's
availability-report statuses for the season being played, as player ids, team ids and game ids, encrypted; the
refresh opens it with the repository secret CFB_REPORTS_KEY. Nothing here is served.
TXT
cd "$D" && git init -q . && git add -A && git -c user.name=wcehoops-mac -c user.email=bot@wcehoops.com commit -qm "cfb-reports $(date +%F)" || { echo "push failed: commit"; exit 1; }
if [ "${DRY_RUN:-}" = "1" ]; then echo "dry run: $(wc -c < reports.enc | tr -d ' ') bytes in one parentless commit; not pushed"; exit 0; fi
git push -qf "https://github.com/cohenadam07/western-conference-elitists.git" HEAD:refs/heads/cfb-reports && echo "pushed reports.enc to cfb-reports" || echo "push failed"
