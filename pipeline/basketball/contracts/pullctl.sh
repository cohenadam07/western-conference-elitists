#!/bin/bash
# pullctl.sh — status / stop / start for the Module 3 launchd pulls (com.wce.contracts.espn, com.wce.contracts.br).
#   pullctl.sh status      job state, progress, last status lines, disk
#   pullctl.sh stop        stop both now (each saves the player/page in hand) and keep them from loading at login
#   pullctl.sh start       put both back in LaunchAgents and start them (they resume from their checkpoints)
D="$(cd "$(dirname "$0")" && pwd)"; W=~/Basketball-Savant/contracts_work; U=gui/$(id -u)
case "$1" in
  status)
    for s in espn br; do
      printf '%-5s ' $s
      launchctl print $U/com.wce.contracts.$s 2>/dev/null | awk '/^\tstate =/{st=$3} /^\tpid =/{p=$3} /last exit code =/{e=$0} END{printf "%s pid=%s\n", (st?st:"not loaded"), p}'
    done
    python3 - "$D" <<'PY'
import json, os, sys
d = sys.argv[1] + '/out/'
e = json.load(open(d + 'history_espn.json'))
print(f"espn  {len(e['ids'])} players resolved, {len(e['seasons'])} with contract seasons")
b = json.load(open(d + 'history_br.json')) if os.path.exists(d + 'history_br.json') else {}
print(f"br    {sum(1 for k in b if int(k[-4:]) >= 2017)} of ~300 pages (2016-17..2025-26)")
for m in ('ESPN_DONE', 'ESPN_STOPPED', 'BR_DONE', 'BR_STOPPED'):
    if os.path.exists(d + m):
        print(f"{m}: {open(d + m).read().strip()}")
PY
    echo "--- status.txt"; tail -6 $W/status.txt
    echo "--- disk"; df -h ~ | tail -1 | awk '{print $4" free"}' ;;
  stop)
    for s in espn br; do
      launchctl bootout $U/com.wce.contracts.$s 2>/dev/null && echo "stopped $s"
      [ -f ~/Library/LaunchAgents/com.wce.contracts.$s.plist ] && mv ~/Library/LaunchAgents/com.wce.contracts.$s.plist $W/ && echo "  plist moved to $W"
    done ;;
  start)
    for s in espn br; do
      cp "$D/launchd/com.wce.contracts.$s.plist" ~/Library/LaunchAgents/ && launchctl bootstrap $U ~/Library/LaunchAgents/com.wce.contracts.$s.plist && echo "started $s"
    done ;;
  *) echo "usage: $0 status|stop|start"; exit 1 ;;
esac
