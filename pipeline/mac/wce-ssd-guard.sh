#!/bin/bash
# wce-ssd-guard.sh — runs a WCE Mac job only when the folders it needs are really there.
#
#   wce-ssd-guard.sh <control-room job id> [--cd DIR] [--log FILE] <folder>... -- <command> [args...]
#   wce-ssd-guard.sh <control-room job id> --check <folder>...   the checks, then a probe file written
#                                                               in each folder on WCE; no command runs
#
# The WCE jobs reach this through ~/Applications/WCE Jobs.app (launchd runs the app, the app runs
# this as its child), because macOS lets a background job read an external drive only if the app
# responsible for it was allowed to ("Removable Volumes"). When that permission is missing, the
# reason says so in plain words: "no permission to read WCE".
#
# Some WCE folders live on the WCE SSD: the old path (e.g. ~/Basketball-Savant) is a symlink into
# /Volumes/WCE. A job that needs such a folder runs only if WCE is really mounted:
#   1. the mount table has an APFS volume mounted at /Volumes/WCE (a mounted volume, not a folder);
#   2. /Volumes/WCE is on its own device, not the Mac's disk;
#   3. diskutil says that volume's UUID is WCE's;
#   4. the marker file /Volumes/WCE/.wce-volume names the same UUID;
#   5. it is not mounted read-only, and the folder's symlink resolves to a folder on it.
# If any check fails the command never starts: the reason goes to ~/Library/Logs/wce-ssd-guard.log
# and to the job's light on the Control Room (/control) as a failure, "skipped: ...", and the guard
# exits 0. A folder that is still on the Mac (not a symlink into /Volumes/WCE) needs none of this.
#
# Nothing is ever written into /Volumes/WCE on the Mac's own disk: with the SSD unplugged the folder
# does not exist and /Volumes belongs to root, so no job of Adam's can create it; every symlink into
# it dangles, so a write through one fails instead of landing on the Mac; and the guard stops the
# job before it starts.
#
# --cd and --log do, after the checks, what launchd's WorkingDirectory and StandardOutPath would do
# before them (launchd opens those before any script runs, so a folder on an unplugged SSD would
# fail the job there, unreported). Set up Dec 6 2026 with the move of WCE data to the SSD.
set -u
WCE_UUID=833F8DA1-A19A-42B9-B789-C44D73AF2984
MP=${WCE_GUARD_MOUNT:-/Volumes/WCE}        # WCE_GUARD_MOUNT: tests only
GLOG="$HOME/Library/Logs/wce-ssd-guard.log"
CR="$HOME/western-conference-elitists/.worktrees/savant-bot/.github/scripts/control-room.sh"
PY=/Library/Frameworks/Python.framework/Versions/3.13/bin/python3; [ -x "$PY" ] || PY=python3

NOPERM="no permission to read WCE: macOS is keeping this job off the SSD. Open WCE Jobs (in ~/Applications) once by hand and click Allow"

job=${1:-}; shift || true
cd_to=; log_to=; check=0; folders=()
while [ $# -gt 0 ] && [ "$1" != -- ]; do
  case $1 in
    --cd) cd_to=${2:-}; shift 2 ;;
    --log) log_to=${2:-}; shift 2 ;;
    --check) check=1; shift ;;
    *) folders+=("$1"); shift ;;
  esac
done
[ "${1:-}" = -- ] && shift
if [ -z "$job" ] || { [ $check = 0 ] && [ $# -eq 0 ]; }; then
  echo "usage: wce-ssd-guard.sh <job id> [--cd DIR] [--log FILE] <folder>... -- <command> [args...]" >&2
  echo "       wce-ssd-guard.sh <job id> --check <folder>..." >&2; exit 2
fi

say() { mkdir -p "$(dirname "$GLOG")"; echo "$(date '+%Y-%m-%d %H:%M:%S') $job: $*" >> "$GLOG"; echo "wce-ssd-guard: $*"; }
checkin() {
  [ -f "$CR" ] || return 0
  ( set -a; . "$HOME/.config/wce/control-room.env" 2>/dev/null; set +a
    WCE_SOURCE=mac PYTHON="$PY" bash "$CR" "$job" "$@" ) >/dev/null 2>&1 || true
}
skip() { say "skipped: $1"; checkin failure "skipped: $1 (wce-ssd-guard; the job did not run)"; exit 0; }

# on_ssd <folder>: the folder is a symlink into the WCE volume
on_ssd() { local t; t=$(readlink "$1" 2>/dev/null) || return 1; case "$t" in "$MP"|"$MP"/*) return 0 ;; esac; return 1; }

why=
wce_ok() {
  local line u
  line=$(/sbin/mount | awk -v m="$MP" '$1 ~ /^\/dev\/disk/ && index($0, " on " m " (") { print; exit }')
  [ -n "$line" ] || { why="the WCE SSD is not mounted (nothing is mounted at $MP)"; return 1; }
  case "$line" in *" on $MP (apfs"*) ;; *) why="the volume at $MP is not APFS: $line"; return 1 ;; esac
  [ "$(stat -f %d "$MP" 2>/dev/null)" != "$(stat -f %d "$(dirname "$MP")" 2>/dev/null)" ] \
    || { why="$MP is a folder on the Mac's disk, not a mounted volume"; return 1; }
  u=$(diskutil info -plist "$MP" 2>/dev/null | plutil -extract VolumeUUID raw -o - - 2>/dev/null)
  [ "$u" = "$WCE_UUID" ] || { why="the volume at $MP is not WCE (UUID ${u:-unknown})"; return 1; }
  local m; m=$(head -1 "$MP/.wce-volume" 2>&1)
  case "$m" in *"Operation not permitted"*) why=$NOPERM; return 1 ;; esac
  [ "$m" = "$WCE_UUID" ] || { why="WCE's marker file $MP/.wce-volume is missing or wrong"; return 1; }
  case "$line" in *read-only*) why="WCE is mounted read-only"; return 1 ;; esac
  return 0
}

need=0
for f in "${folders[@]}"; do on_ssd "$f" && need=1; done
if [ $need = 1 ]; then
  wce_ok || skip "$why"
  for f in "${folders[@]}"; do
    on_ssd "$f" || continue
    e=$(ls -d "$f/" 2>&1 >/dev/null)
    case "$e" in *"Operation not permitted"*) skip "$NOPERM" ;; esac
    [ -d "$f/" ] || skip "$f points to $(readlink "$f"), which is not on WCE"
  done
fi
if [ $check = 1 ]; then
  for f in "${folders[@]}"; do
    on_ssd "$f" || continue
    e=$( { date '+%Y-%m-%d %H:%M:%S' > "$f/.wce-guard-probe"; } 2>&1 )
    case "$e" in *"Operation not permitted"*) skip "$NOPERM" ;; "") ;; *) skip "could not write on WCE: $e" ;; esac
  done
  say "check passed: WCE is mounted, readable and writable$([ $need = 1 ] || echo ' (no folder here is on WCE)')"
  exit 0
fi
if [ -n "$cd_to" ]; then cd "$cd_to" || skip "could not enter $cd_to"; fi
if [ -n "$log_to" ]; then exec "$@" >> "$log_to" 2>&1; fi
exec "$@"
