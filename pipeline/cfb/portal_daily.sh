#!/bin/bash
# portal_daily.sh — the bowl portal rule's list, once a day from Dec 1 to the title game (launchd com.wcehoops.cfb-portal,
# 4:12am ET, before the cloud's 5:07am refresh). Adam, Dec 2 2026: one CFBD call a day, counted in the CFBD ledger (~/College-Football-Savant/cfbd-ledger.json,
# its own cap apart from the research run's); the CFBD rows stay on the Mac, and only portal.json (ESPN id, team, date
# entered) is pushed, as one parentless commit to the data branch cfb-portal, which Vercel skips (no package.json) and
# the cloud refresh fetches (cloud_run.sh). Outside the window it checks in green and does nothing.
# DRY_RUN=1 does everything but the push. Log: ~/College-Football-Savant/logs/cfb-portal.log
set -uo pipefail
SITE="${SITE:-$HOME/western-conference-elitists}"
CODE="${CODE:-$SITE/.worktrees/savant-bot}"
PY="${PYTHON:-$HOME/College-Football-Savant/venv/bin/python}"
LOG="$HOME/College-Football-Savant/logs/cfb-portal.log"
mkdir -p "$(dirname "$LOG")"
[ -t 1 ] || exec >> "$LOG" 2>&1
echo "=== $(date '+%Y-%m-%d %H:%M:%S') ==="

[ -f "$HOME/.config/wce/control-room.env" ] && . "$HOME/.config/wce/control-room.env"
CR="$SITE/.worktrees/savant-bot/.github/scripts/control-room.sh"
checkin() { [ -n "${WCE_STATUS_KEY:-}" ] && [ -f "$CR" ] && WCE_STATUS_KEY="$WCE_STATUS_KEY" WCE_NTFY_TOPIC="${WCE_NTFY_TOPIC:-}" WCE_SOURCE=mac PYTHON="${PY:-python3}" bash "$CR" cfb-portal "$@" >/dev/null 2>&1 || true; }
RUNLOG=$(mktemp); exec > >(tee -a "$RUNLOG") 2>&1
checkin start "Started on the Mac"
trap 'rc=$?; sleep 0.2; bad=$(grep -E "(pull|push) failed|Traceback|^fatal:" "$RUNLOG" | tail -1 | cut -c1-280); last=$(grep -v "^===" "$RUNLOG" | tail -1 | cut -c1-280); if [ $rc -eq 0 ] && [ -z "$bad" ]; then checkin success "${last:-Ran clean}"; else checkin failure "${bad:-${last:-exit $rc}}"; fi; rm -f "$RUNLOG"' EXIT
cd "$CODE" || { echo "no code at $CODE"; exit 1; }
[ -f pipeline/cfb/portal_daily.py ] || { echo "pipeline/cfb/portal_daily.py is not on main yet: nothing to do"; exit 0; }

out=$("$PY" -W ignore -m pipeline.cfb.portal_daily pull); rc=$?
echo "$out"
[ $rc -eq 0 ] || exit $rc
case "$out" in *"outside the bowl window"*) exit 0 ;; esac
P="$HOME/College-Football-Savant/portal.json"
[ -f "$P" ] || { echo "no portal.json to push"; exit 0; }

D=$(mktemp -d)
cp "$P" "$D/portal.json"
cat > "$D/README.md" <<'EOF'
Data branch, rewritten daily by the Mac from Dec 1 to the title game (pipeline/cfb/portal_daily.sh).
portal.json: men on FBS rosters who entered the transfer portal (ESPN athlete id, ESPN team id, date entered),
for CFB Savant's bowl portal rule. The cloud refresh fetches it; nothing here is served.
EOF
cd "$D" && git init -q . && git add -A && git -c user.name=wcehoops-mac -c user.email=bot@wcehoops.com commit -qm "cfb-portal $(date +%F)" || { echo "push failed: commit"; exit 1; }
if [ "${DRY_RUN:-}" = "1" ]; then echo "dry run: $(wc -c < portal.json | tr -d ' ') bytes in one parentless commit; not pushed"; exit 0; fi
git push -qf "https://github.com/cohenadam07/western-conference-elitists.git" HEAD:refs/heads/cfb-portal && echo "pushed portal.json to cfb-portal" || echo "push failed"
