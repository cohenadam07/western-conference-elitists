#!/bin/bash
# pipeline/dataroom/publish.sh <sport> [season] — after a sport's refresh has written its Data Room files:
#   1. every hosted file (DATAROOM_HOSTED, default out/dataroom) whose bytes differ from what the
#      catalog says was published is uploaded as a GitHub release asset under a NEW name,
#      <sport>-<table>-<season>.<first 12 hex of its sha256>.json.gz, to the first Data Room release with
#      room (pipeline/dataroom/push.sh). Nothing a reader of the live catalog can reach changes.
#   2. the catalog (public/dataroom/catalog.json.gz) is rescanned for that sport and names the new files, so
#      the workflow's one commit (push.sh dr_finish) carries it with the site's files: the new versions go
#      live when that commit does, and never if it is not pushed
# A Data Room failure must never block a Savant page (research/data-room/BUILD.md §6 step 4): every
# error is a ::warning:: and the script exits 0. If an upload fails the catalog is left as it was,
# so the catalog never points at a file that is not there.
#
# Every run checks in with the Control Room as dataroom-<sport> (pipeline/dataroom/report.sh): red on
# any upload, catalog or Parquet warning, so a green refresh can't hide a Data Room that stopped.
#
# Needs GH_TOKEN (the workflow's github.token with contents: write) and the gh CLI. Locally:
#   bash pipeline/dataroom/publish.sh nfl          (uses your gh login)
set -u
SPORT="${1:?sport}"
ONLY="${2:-}"
cd "$(dirname "$0")/../.."
export DATAROOM_HOSTED="${DATAROOM_HOSTED:-out/dataroom}"
. pipeline/dataroom/report.sh
. pipeline/dataroom/push.sh
WARN=()
warn() { echo "::warning::$*"; WARN+=("$*"); }
if ! dr_token_ok; then
  warn "Data Room: $DR_NO_TOKEN"
  dr_report "$SPORT" failure "${WARN[0]}"
  exit 0
fi

# which hosted files changed: name and path, one per line
CHANGED=$(python3 - "$SPORT" "$ONLY" <<'PY'
import gzip, hashlib, json, os, sys
sport, only = sys.argv[1], sys.argv[2]
hosted = os.environ['DATAROOM_HOSTED']
cat = {}
p = 'public/dataroom/catalog.json.gz'
if os.path.exists(p):
    cat = json.load(gzip.open(p, 'rt'))['sports'].get(sport, {})
base = os.path.join(hosted, sport)
for t in sorted(os.listdir(base)) if os.path.isdir(base) else []:
    for fn in sorted(os.listdir(os.path.join(base, t))):
        if not fn.endswith('.json.gz'):
            continue
        s = fn[:-8]
        if only and s != only:
            continue
        f = os.path.join(base, t, fn)
        sha = hashlib.sha256(open(f, 'rb').read()).hexdigest()
        if ((cat.get(t) or {}).get('seasons') or {}).get(s, {}).get('sha256') != sha:
            print(f'{t} {s} {sha} {f}')
PY
)
ok=1
UP=0
if [ -n "$CHANGED" ]; then
  REL=$(dr_pick_release "$(grep -c . <<< "$CHANGED")")
  while read -r t s sha file; do
    [ -n "$t" ] || continue
    name=$(dr_versioned "$SPORT" "$t" "$s" "$sha" json.gz)
    dr_put "$file" "$REL" "$name"; rc=$?
    if [ $rc = 0 ]; then
      dr_stage json "$SPORT" "$t" "$s" "$sha" "$name" "$REL"
      echo "Data Room: uploaded $REL/$name ($(wc -c <"$file" | tr -d ' ') bytes)"; UP=$((UP+1))
    elif [ $rc = 2 ]; then
      warn "Data Room: $REL/$name is already in the release with other bytes; an upload never replaces a release file, so nothing more is uploaded and the run is not pushed"; ok=0; REFUSED=1; break
    else
      warn "Data Room: upload of $SPORT $t $s to $REL failed"; ok=0
    fi
  done <<< "$CHANGED"
else
  echo "Data Room: no hosted $SPORT file changed"
fi
REFUSED=${REFUSED:-0}
if [ $ok = 1 ]; then
  python3 pipeline/dataroom/catalog.py "$SPORT" ${ONLY:+--current "$ONLY"} >/dev/null 2>&1 \
    && echo "Data Room: catalog updated for $SPORT" || warn "Data Room: the $SPORT catalog update failed"
  # the Parquet copies follow the JSON they copy, never ahead of it (research/analysis/BUILD.md §2)
  pout=$(DATAROOM_PARENT=1 bash pipeline/dataroom/parquet_publish.sh "$SPORT" "$ONLY" 2>&1) || warn "Parquet: the $SPORT copies were not refreshed"
  [ -n "$pout" ] && echo "$pout"
  while IFS= read -r l; do WARN+=("${l#::warning::}"); done < <(printf '%s\n' "$pout" | grep '^::warning::')
  PQ=$(printf '%s\n' "$pout" | grep -c '^Parquet: uploaded')
else
  warn "Data Room: $SPORT catalog left as it was (an upload failed)"
fi
if [ ${#WARN[@]} -gt 0 ]; then
  msg="${#WARN[@]} problem$([ ${#WARN[@]} = 1 ] || echo s): $(printf '%s; ' "${WARN[@]}")"
  dr_report "$SPORT" failure "${msg%; }"
else
  dr_report "$SPORT" success "$([ "$UP$PQ" = 00 ] && echo "Nothing new to upload; the $SPORT tables are current" || echo "Uploaded $UP table file$([ $UP = 1 ] || echo s) and $PQ Parquet cop$([ $PQ = 1 ] && echo y || echo ies)${ONLY:+ for $ONLY}")"
fi
exit 0
