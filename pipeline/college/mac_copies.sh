#!/bin/bash
# mac_copies.sh — the Mac's ESPN copies of the season in progress against the cloud's (launchd
# com.wcehoops.cbb-copies, 7:17am ET, after the cloud's 5:29am ET rebuild). See mac_copies.py.
# Control Room: cbb-copies. Red when a game's copies differ two mornings running, or a step fails.
# Log: ~/Basketball-Savant/logs/cbb-mac.log (with the morning pull). DRY_RUN=1 changes nothing.
set -uo pipefail
SITE="${SITE:-$HOME/western-conference-elitists}"
SAVANT="$HOME/Basketball-Savant"
CODE="${CODE:-$SITE/.worktrees/savant-bot/pipeline/college}"
PY="${PYTHON:-/Library/Frameworks/Python.framework/Versions/3.13/bin/python3}"
[ -t 1 ] || exec >> "$SAVANT/logs/cbb-mac.log" 2>&1
echo "=== $(date '+%Y-%m-%d %H:%M:%S') copies ==="
[ -f "$HOME/.config/wce/control-room.env" ] && . "$HOME/.config/wce/control-room.env"
CR="$SITE/.worktrees/savant-bot/.github/scripts/control-room.sh"
checkin() { [ -n "${WCE_STATUS_KEY:-}" ] && [ -f "$CR" ] && WCE_STATUS_KEY="$WCE_STATUS_KEY" WCE_NTFY_TOPIC="${WCE_NTFY_TOPIC:-}" WCE_SOURCE=mac PYTHON="${PY:-python3}" bash "$CR" cbb-copies "$@" >/dev/null 2>&1 || true; }
RUNLOG=$(mktemp); exec > >(tee -a "$RUNLOG") 2>&1
checkin start "Started on the Mac"
trap 'rc=$?; sleep 0.2; last=$(grep -v "^===" "$RUNLOG" | tail -1 | cut -c1-280); if [ $rc -eq 0 ]; then checkin success "${last:-Ran clean}"; else checkin failure "${last:-exit $rc}"; fi; rm -f "$RUNLOG"' EXIT
export SSL_CERT_FILE="$("$PY" -c 'import certifi;print(certifi.where())')" SITE
M=$(mktemp)
git -C "$SITE" fetch -q origin main && git -C "$SITE" show origin/main:data/cbb-raw-manifest.json > "$M" \
  || { echo "the cloud's manifest could not be read (data/cbb-raw-manifest.json on main)"; rm -f "$M"; exit 1; }
(cd "$CODE" && "$PY" -W ignore mac_copies.py "$M" ${DRY_RUN:+--dry}); rc=$?
rm -f "$M"
exit $rc
