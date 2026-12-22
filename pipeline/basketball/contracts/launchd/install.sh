#!/usr/bin/env bash
# install.sh — install or update the contracts refresh job (com.wcehoops.contracts-refresh) on this Mac.
#
#   bash pipeline/basketball/contracts/launchd/install.sh            install what is on main
#   bash pipeline/basketball/contracts/launchd/install.sh --check    say what it would do, change nothing
#
# It installs only the plist on origin/main (a change is approved by merging it), never while the job is running, keeps
# the one it replaces beside it, and starts nothing: it wakes at the plist's times, and schedule.json says which of those are runs.
set -euo pipefail
LABEL=com.wcehoops.contracts-refresh
REPO="${WCE_REPO:-$HOME/western-conference-elitists}"
SRC=pipeline/basketball/contracts/launchd/$LABEL.plist
DEST="$HOME/Library/LaunchAgents/$LABEL.plist"
UI="gui/$(id -u)"
check=0; [ "${1:-}" = --check ] && check=1

NEW="$(mktemp)"; trap 'rm -f "$NEW"' EXIT
git -C "$REPO" fetch -q origin main
git -C "$REPO" show "origin/main:$SRC" > "$NEW"
plutil -lint -s "$NEW"
when() { /usr/bin/python3 - "$1" <<'PY'
import plistlib, sys
p = plistlib.load(open(sys.argv[1], 'rb')); c = p.get('StartCalendarInterval')
c = c if isinstance(c, list) else [c] if c else []
print(', '.join('%02d:%02d' % (x['Hour'], x['Minute']) for x in c) + (' and when loaded' if p.get('RunAtLoad') else ''))
PY
}
if launchctl print "$UI/$LABEL" 2>/dev/null | grep -qE '^[[:space:]]*pid = '; then echo "the job is running now: try again when it has finished"; exit 1; fi
if [ -f "$DEST" ] && cmp -s "$NEW" "$DEST" && launchctl print "$UI/$LABEL" >/dev/null 2>&1; then echo "already installed: $(when "$DEST")"; exit 0; fi
echo "installed: $([ -f "$DEST" ] && when "$DEST" || echo nothing)"
echo "on main:   $(when "$NEW")"
if [ $check = 1 ]; then echo "--check: nothing changed"; exit 0; fi

if [ -f "$DEST" ]; then cp -p "$DEST" "$DEST.before"; fi          # launchd reads only *.plist: this one is never loaded
launchctl bootout "$UI/$LABEL" 2>/dev/null || true
for _ in 1 2 3 4 5 6 7 8 9 10; do launchctl print "$UI/$LABEL" >/dev/null 2>&1 || break; sleep 1; done
cp "$NEW" "$DEST"
if ! launchctl bootstrap "$UI" "$DEST"; then
  echo "could not load it"
  if [ -f "$DEST.before" ]; then cp -p "$DEST.before" "$DEST"; launchctl bootstrap "$UI" "$DEST" && echo "the one before is back"; fi
  exit 1
fi
launchctl print "$UI/$LABEL" >/dev/null && echo "loaded: wakes at $(when "$DEST")"
