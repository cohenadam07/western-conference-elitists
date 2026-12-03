#!/bin/bash
# The Mac's full International Savant build, every step in order. The pull (pull.py) runs first,
# separately: about 12 hours at the rate Cloudflare allows. Logs to ~/Basketball-Savant/logs/intl-build.log.
set -euo pipefail
cd "$(dirname "$0")/.."
LOG=~/Basketball-Savant/logs/intl-build.log
exec > >(tee -a "$LOG") 2>&1
echo "== $(date) full build"
while [ -e ~/Basketball-Savant/logs/.publish.lock ]; do echo "publish lock held; waiting"; sleep 60; done
python3 intl/pull.py report
python3 intl/season.py all
python3 intl/identity.py
for lg in $(python3 -c "import sys;sys.path.insert(0,'.');from intl import leagues as L;print(' '.join(l['key'] for l in L.published()))"); do
  seasons=$(python3 -c "import sys;sys.path.insert(0,'.');from intl import leagues as L, aggregate as A;print(' '.join(s for s in L.season_labels('$lg') if A.load('$lg',s,'rows')))")
  python3 intl/positions.py "$lg" $seasons
done
python3 intl/settle.py
python3 intl/xfg.py
python3 intl/adjust.py
python3 intl/rapm.py fit                     # box impact, the prior
python3 intl/rapm.py bi                      # every season's box impact, before any fit reads it (order-free)
for lg in $(python3 -c "import sys;sys.path.insert(0,'.');from intl import leagues as L;print(' '.join(l['key'] for l in L.published()))"); do
  seasons=$(python3 -c "import sys;sys.path.insert(0,'.');from intl import leagues as L, aggregate as A;print(' '.join(s for s in L.season_labels('$lg') if A.load('$lg',s,'stints')))")
  [ -n "$seasons" ] || continue
  python3 intl/rapm.py "$lg" $seasons          # oldest first: each season's prior reads the last
  python3 intl/lineups.py "$lg" $seasons
done
python3 intl/rapm.py check
python3 intl/build.py
mkdir -p ~/Basketball-Savant/out/intl/seam
python3 intl/sources/fibalivestats.py > ~/Basketball-Savant/out/intl/seam/report.json
echo "== $(date) done"
