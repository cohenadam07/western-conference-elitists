# mac_lock.sh — one Basketball-Reference job at a time on this Mac: GM Savant's Mac lane (mac_pull.sh) and the Contract
# tab's refresh (contracts/refresh.sh) never run beside each other. Sourced by both:
#   mac_lock <name> <minutes to wait>     0 with the lock held (released on exit), 1 if the other job still had it
# The lock is a folder with the holder's pid; one whose process is gone is taken over.
mac_lock() {
  local L="${WCE_BR_LOCK:-$HOME/.config/wce/br-jobs.lock}" n=$(( ${2:-30} * 2 )) i=0 p
  mkdir -p "$(dirname "$L")"
  while :; do
    if mkdir "$L" 2>/dev/null; then
      echo "$$ $1 $(date '+%F %T')" > "$L/pid"
      MAC_LOCK_DIR="$L"; trap 'rm -rf "$MAC_LOCK_DIR"' EXIT
      return 0
    fi
    p=$(awk '{print $1}' "$L/pid" 2>/dev/null)
    if [ -n "$p" ] && ! kill -0 "$p" 2>/dev/null; then rm -rf "$L"; continue; fi
    [ $i -ge $n ] && { echo "$(date '+%F %T') $1: $(cat "$L/pid" 2>/dev/null) is still running; not started"; return 1; }
    i=$((i + 1)); sleep 30
  done
}
