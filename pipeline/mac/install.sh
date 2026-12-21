#!/bin/bash
# Installs the WCE Mac job wrapper from this folder (see README.md): the mount guard and the backup into
# ~/.config/wce, and WCE Jobs.app, built from wce-jobs/, into ~/Applications. The plists are installed the
# usual way: copy into ~/Library/LaunchAgents, then launchctl bootout and bootstrap gui/$(id -u).
set -euo pipefail
D="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$HOME/.config/wce"
install -m 755 "$D/wce-ssd-guard.sh" "$HOME/.config/wce/wce-ssd-guard.sh"
install -m 755 "$D/wce-ssd-backup.py" "$HOME/.config/wce/wce-ssd-backup.py"
[ -L "$HOME/.config/wce/guard-test" ] || ln -s /Volumes/WCE/guard-test "$HOME/.config/wce/guard-test"
bash "$D/wce-jobs/build.sh"
echo "WCE Jobs.app rebuilt. Its signature changed: run \"$HOME/Applications/WCE Jobs.app/Contents/MacOS/wce-jobs\" check"
echo "through launchd (or wait for the next job). If a job reports \"no permission to read WCE\", open WCE Jobs once by hand."
