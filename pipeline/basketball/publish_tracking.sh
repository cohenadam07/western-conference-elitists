#!/bin/bash
# publish_tracking.sh — run on Adam's Mac by launchd (com.wcehoops.basketball-savant-tracking):
# 4:30am and 10:30am ET, and once on wake if the Mac slept through a slot.
#
# Exports the NBA tables the cloud can't reach (export_tracking.py) and force-pushes them as a
# single commit to the tracking-data branch. That push starts the cloud refresh
# (basketball-savant-cloud.yml), which folds them into the season file. The Mac never writes
# the site's files itself, so the cloud and the Mac can't overwrite each other.
#
# The engine code comes from the repo (a worktree pinned to origin/main), so the Mac and the
# cloud always make the same requests; the cache and models stay in ~/Basketball-Savant.
# Offline at its time (Dec 23 2026: both runs quit at the first line, and the day's tables came an
# afternoon late), it waits and goes on once GitHub answers. launchd never starts a second copy of a
# job that is still running, so a waiting run stands in for the slot it waits through.
# Log: ~/Basketball-Savant/logs/tracking.log
set -uo pipefail

SAVANT="$HOME/Basketball-Savant"
SITE="$HOME/western-conference-elitists"
WT="$SITE/.worktrees/savant-bot"
OUT="$SAVANT/out/tracking-export"
PY="${PYTHON:-/Library/Frameworks/Python.framework/Versions/3.13/bin/python3}"

mkdir -p "$SAVANT/logs"
exec >> "$SAVANT/logs/tracking.log" 2>&1
echo "=== $(date '+%Y-%m-%d %H:%M:%S') ==="

# Fresh engine code from main. Waits for the internet, looking once a minute, for up to 17.5 hours: a
# run that never gets online ends before the next morning's 4:30 slot. Any other failure (GitHub
# answers but the fetch doesn't work) gets five tries. Before the lock, which counts as stale after an hour.
WAIT_S="${TRACKING_WAIT_S:-63000}"
T0=$(date +%s); waited=0; tries=0
until ERR=$(git -C "$SITE" fetch -q origin main 2>&1); do
  if curl -s -o /dev/null --max-time 15 https://github.com; then
    tries=$((tries + 1))
    [ $tries -lt 5 ] || { echo "$ERR"; echo "fetch failed"; exit 1; }
  else
    tries=0
    [ $waited -eq 1 ] || { echo "offline; waiting for the internet"; waited=1; }
    [ $(( $(date +%s) - T0 )) -lt "$WAIT_S" ] || { echo "$ERR"; echo "still offline after $(( WAIT_S / 60 )) minutes; fetch failed"; exit 1; }
  fi
  sleep 60
done
[ $waited -eq 0 ] || echo "online again $(date '+%Y-%m-%d %H:%M:%S')"

LOCK="$SAVANT/logs/.publish.lock"
if ! mkdir "$LOCK" 2>/dev/null; then
  if [ -n "$(find "$LOCK" -maxdepth 0 -mmin +60 2>/dev/null)" ]; then rm -rf "$LOCK"; mkdir "$LOCK"
  else echo "another run is in progress; skipping"; exit 0; fi
fi
trap 'rm -rf "$LOCK"' EXIT

if [ ! -d "$WT" ]; then git -C "$SITE" worktree add -q --detach "$WT" origin/main || exit 1; fi
git -C "$WT" checkout -q --detach -f origin/main || { echo "checkout failed"; exit 1; }

# Control Room check-ins (wcehoops.com/api/status, shown in Adam's /wce panel). The key lives
# outside the repo, in ~/.config/wce/control-room.env (WCE_STATUS_KEY=..., WCE_NTFY_TOPIC=...);
# without that file nothing is reported. The end check-in carries the log's last line.
[ -f "$HOME/.config/wce/control-room.env" ] && . "$HOME/.config/wce/control-room.env"
checkin() { [ -n "${WCE_STATUS_KEY:-}" ] && WCE_STATUS_KEY="$WCE_STATUS_KEY" WCE_NTFY_TOPIC="${WCE_NTFY_TOPIC:-}" WCE_SOURCE=mac PYTHON="$PY" bash "$WT/.github/scripts/control-room.sh" basketball-tracking "$@" >/dev/null 2>&1 || true; }
lastline() { grep -v '^===' "$SAVANT/logs/tracking.log" 2>/dev/null | tail -1 | cut -c1-280; }
checkin start "Started on the Mac"
trap 'rc=$?; rm -rf "$LOCK"; if [ $rc -eq 0 ]; then checkin success "$(lastline)"; else checkin failure "$(lastline)"; fi' EXIT

cd "$SAVANT" || exit 1
PYTHONPATH="$WT/pipeline/basketball" "$PY" -u "$WT/pipeline/basketball/export_tracking.py" "$OUT"; rc=$?
# 4: NBA.com is not answering (nba_answers.py). Its own last line says so, and is what the Control Room shows.
[ $rc -ne 4 ] || exit 1
[ $rc -eq 0 ] || { echo "export failed"; exit 1; }
[ -f "$OUT/manifest.json" ] || { echo "no manifest; nothing to push"; exit 1; }

# The season game by game (tracking_games.py): new days saved on the WCE SSD, checked against
# NBA.com's season totals, bundled into $OUT/games/ for the cloud's Data Room. Never blocks the
# tables above: if the SSD is unplugged or NBA.com refuses, the upload goes without it and the
# Data Room keeps its last checked version.
PYTHONPATH="$WT/pipeline/basketball" "$PY" -u "$WT/pipeline/basketball/tracking_games.py" nightly --out "$OUT" \
  || echo "tracking games: not updated this run (see above)"

# How open each passer's shooters were (openness_days.py), for "Shots he sets up". The NBA's defender counts stay on the
# SSD: this branch is public, so only season totals go in the upload. With no SSD or no answer it goes without them, and
# the site keeps its last ones, with their date.
PYTHONPATH="$WT/pipeline/basketball" "$PY" -u "$WT/pipeline/basketball/openness_days.py" nightly --out "$OUT" \
  || echo "openness: not updated this run (see above)"

# One parentless commit with just these files, so the branch never grows a history.
IDX=$(mktemp -u)   # a path only: git creates the index itself
export GIT_DIR="$SITE/.git" GIT_WORK_TREE="$OUT" GIT_INDEX_FILE="$IDX"
(cd "$OUT" && git add -A .) && TREE=$(git write-tree) || { rm -f "$IDX"; echo "write-tree failed"; exit 1; }
THROUGH=$("$PY" -c "import json;print(json.load(open('$OUT/manifest.json')).get('through'))")
COMMIT=$(git -c user.name="basketball-savant-bot" -c user.email="bot@wcehoops.com" commit-tree "$TREE" -m "Basketball Savant tracking tables (through $THROUGH)")
unset GIT_WORK_TREE GIT_INDEX_FILE
rm -f "$IDX"
git push -q -f origin "$COMMIT:refs/heads/tracking-data" && echo "pushed tracking tables through $THROUGH" || { echo "push failed"; exit 1; }
date '+%Y-%m-%dT%H:%M:%S%z' > "$SAVANT/logs/tracking-last-ok"
# Start the cloud refresh now; without gh, the day's watcher (from 12:17pm ET) or the 11:13am
# rebuild finds the new upload anyway.
cd "$SITE" && gh workflow run basketball-savant-cloud.yml --ref main -f mode=once -f force=false >/dev/null 2>&1 \
  && echo "started the cloud refresh" || echo "couldn't start the cloud refresh (the next watcher or daily rebuild picks this up)"
