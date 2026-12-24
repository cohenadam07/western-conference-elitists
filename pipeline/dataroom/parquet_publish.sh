#!/bin/bash
# pipeline/dataroom/parquet_publish.sh <sport> [season] — the Parquet copies of a sport's Data Room tables
# (savant_sql / savant_analyze; research/analysis/BUILD.md §2), rewritten for the season in progress after
# its JSON has been published:
#   1. each of the sport's tables (and its analysis-only tables) is written again for that season from the
#      same JSON savant_data serves (pipeline/dataroom/parquet.mjs: read back and checksummed against it)
#   2. every file whose bytes changed is uploaded under a NEW name, <sport>-<table>-<season>.<12 hex>.parquet, to the
#      first Data Room release with room (pipeline/dataroom/push.sh): nothing a reader of the live manifest reaches
#      changes
#   3. public/dataroom/parquet.json.gz (the engine's manifest) is left naming the new files, for the workflow's one
#      commit (push.sh dr_finish): they go live with it, and never if it is not pushed
# The same rule as the JSON: a failure is a ::warning:: and the script exits 0, so it can never block a
# Savant page. The manifest never claims rows the release does not hold: a season whose upload failed (and the
# table's later ones, left for the next run) keeps the entry it had. Until Nov 30, 2026 one failed upload put the
# whole manifest back, so when the release filled up every table's dates stopped with it.
# Needs node, gh (GH_TOKEN) and @duckdb/node-api (installed here if missing).
set -u
SPORT="${1:?sport}"
ONLY="${2:-}"
cd "$(dirname "$0")/../.."
# The backfill cap (Adam, Nov 25 2026). A run builds, besides each table's season in progress, every season
# the manifest does not hold yet (a table added in a merge fills itself in on the next refresh). If those
# missing files would number more than BACKFILL_MAX_FILES or come to more than BACKFILL_MAX_MB (estimated
# from the table's bytes per row in the manifest, or BACKFILL_BYTES_PER_ROW where it has none), the run
# builds none of them, logs why, and still refreshes the season in progress. Change the numbers here, or
# set PARQUET_BACKFILL_MAX_FILES / PARQUET_BACKFILL_MAX_MB for one run.
BACKFILL_MAX_FILES="${PARQUET_BACKFILL_MAX_FILES:-200}"
BACKFILL_MAX_MB="${PARQUET_BACKFILL_MAX_MB:-500}"
BACKFILL_BYTES_PER_ROW="${PARQUET_BACKFILL_BYTES_PER_ROW:-100}"
# A past season of a site table (GM Savant, the Contract tab, the coaching tables) is written again when its JSON
# changed (the source checksum in the manifest; a GM rebuild re-grades every season). Those seasons are no new
# files, so they are not in the cap above; at most STALE_MAX_FILES a run, changed ones first, then seasons whose
# entry has no checksum yet.
STALE_MAX_FILES="${PARQUET_STALE_MAX_FILES:-200}"
# A past season of any other table but a release-hosted one (NBA Savant's player_stats and player_seasons, nba.games,
# CBB Savant's tables, the public JSON of NFL, CFB and UFC) has no file checksum to compare: since Dec 2026 (B127) the
# plan reads it from its source and holds its rows to the checksum the manifest has for them
# (parquet.mjs sourceChanged), and one that differs is written again like a changed site table, inside the same
# STALE_MAX_FILES. Until then a past season was written once and never again: NBA Savant's four positions (2.12.0)
# never reached the Data Room's finished seasons. A table whose largest season holds more than CHECK_MAX_ROWS rows
# (cbb.possessions) is not read for it, and the log says so.
CHECK_MAX_ROWS="${PARQUET_CHECK_MAX_ROWS:-400000}"
# A past season of a release-hosted table (plays, shots, NBA and NFL player-games) is written again when the catalog
# names another file for it than the one its copy was made from (B487: until Dec 2026 it never was, and nothing said so;
# college football's 2014-2025 plays were replaced and savant_sql kept the old ones). A copy from before the manifest
# kept that is held to its source once: RELEASE_LOOKS a table a run, since each is a download, newest first. One that
# still holds its source only gets the checksum added; no file is written or uploaded for it.
RELEASE_LOOKS="${PARQUET_RELEASE_LOOKS:-5}"
# and no new one is started once a run has spent this many seconds on them: the download is 4 seconds or 150, by the
# connection. The log names what is left, and the next run goes on from there.
RELEASE_LOOK_SECONDS="${PARQUET_RELEASE_LOOK_SECONDS:-90}"
# GitHub holds 1,000 files a release, and an upload past that fails. Every new file (a new season, or a new version of
# one) goes to the first Data Room release with room for this run's files (push.sh dr_pick_release: PARQUET_RELEASES,
# default "dataroom dataroom-2 dataroom-3 dataroom-4", and PARQUET_RELEASE_ROOM, default 900), and its manifest entry names the
# release and the file (parquet.mjs, api/_sql.js). An unchanged file stays where it is.
# PARQUET_DRY_RUN=1 prints the plan (each table, its seasons, the backfill's files and estimated size) and
# stops: nothing built, uploaded, reported or changed. PARQUET_DRY_RUN=build also builds the files into a
# temporary folder for their exact sizes, then puts the manifest back; still no upload and no report.
DRY_RUN="${PARQUET_DRY_RUN:-}"
# PARQUET_PLAN_MANIFEST=<file>, with PARQUET_DRY_RUN=1 only: plan against that manifest instead of the published one
# (tools/bug-squash/dataroom_stale.mjs plants a stale season in a copy).
if [ -n "${PARQUET_PLAN_MANIFEST:-}" ] && [ "$DRY_RUN" != 1 ]; then echo "PARQUET_PLAN_MANIFEST is for PARQUET_DRY_RUN=1 only"; exit 2; fi
TAG=dataroom
OUT=$(mktemp -d)
MAN=public/dataroom/parquet.json.gz
# Run on its own (college basketball's cloud_run.sh), it checks in as dataroom-<sport> itself; under
# publish.sh (DATAROOM_PARENT set) its warnings go into publish.sh's one check-in instead.
. pipeline/dataroom/report.sh
. pipeline/dataroom/push.sh
WARN=(); UP=0
warn() { echo "::warning::$*"; WARN+=("$*"); }
finish() {
  if [ ${#WARN[@]} -gt 0 ]; then
    m="${#WARN[@]} problem$([ ${#WARN[@]} = 1 ] || echo s): $(printf '%s; ' "${WARN[@]}")"
    dr_report "$SPORT" failure "${m%; }"
  else
    dr_report "$SPORT" success "$([ $UP = 0 ] && echo "Nothing new to upload; the $SPORT Parquet copies are current" || echo "Uploaded $UP Parquet cop$([ $UP = 1 ] && echo y || echo ies)${ONLY:+ for $ONLY}")"
  fi
  rm -rf "$OUT"
}
[ -n "$DRY_RUN" ] || trap finish EXIT
{ [ -d node_modules/@duckdb/node-api ] && [ -d node_modules/zod ]; } || npm ci --no-audit --no-fund >/dev/null 2>&1 \
  || { warn "Parquet: could not install DuckDB; the $SPORT copies were not refreshed"; exit 0; }
cp "$MAN" "$OUT/manifest.before" 2>/dev/null || true

# One line per table: the table, then the seasons to write: its season in progress (the season given, or
# its newest) and every season it should have that the manifest does not hold yet. A catalog table should
# have every season the catalog lists; an analysis-only table (pipeline/dataroom/parquet_sources.mjs EXTRA)
# every season its source has. The manifest gains a season only once its file is uploaded, so it never
# names a file the release lacks. The last line, "#BACKFILL files bytes over", sums the missing seasons;
# over the cap, they are left out and only the seasons in progress are written.
PLAN=$(node --input-type=module -e "
import { readManifest, sourceChanged } from './pipeline/dataroom/parquet.mjs'
import { EXTRA, releaseHosted, releaseSha, sourceSha } from './pipeline/dataroom/parquet_sources.mjs'
import { gunzipSync } from 'node:zlib'; import { readFileSync } from 'node:fs'
const cat = JSON.parse(gunzipSync(readFileSync('public/dataroom/catalog.json.gz')))
const man = readManifest(process.env.PARQUET_PLAN_MANIFEST || undefined)
const [sport, only, maxFiles, maxMb, perRowDefault, maxStale, maxCheckRows, maxLooks, lookSeconds] = process.argv.slice(1)
let lookMs = 0
const seen = [], unseen = []         // release-hosted seasons first held to their source now, and those left for a later run
const changed = {}, unchecked = []   // changed: table -> [seasons, the first one's reason]
const extra = Object.keys(EXTRA).filter((k) => k.startsWith(sport + '.')).map((k) => k.split('.')[1])
const tables = new Set([...Object.keys(cat.sports[sport] || {}), ...extra])
const rows = [], detail = []
let files = 0, bytes = 0, fresh = 0
const stale = []
for (const t of tables) {
  const key = sport + '.' + t
  const have = (man.tables[key] || {}).seasons || {}
  const catSeasons = ((cat.sports[sport] || {})[t] || {}).seasons || {}
  // an analysis-only table reads its seasons from its source; if that cannot be read, the table keeps the
  // seasons the manifest holds (its newest is refreshed, nothing is backfilled) and the plan says so
  let all
  try { all = extra.includes(t) ? (await EXTRA[key].seasons()).sort() : Object.keys(catSeasons).sort() } catch (e) {
    all = Object.keys(have).sort(); detail.push(key + ': its seasons could not be read (' + String(e.message || e).slice(0, 80) + '), so no backfill')
  }
  if (!all.length) continue
  const cur = (all.length === 1 && all[0] === 'all') || t === 'coaching_programs' ? 'all' : only && all.includes(only) ? only : all[all.length - 1]
  const missing = all.filter((s) => !have[s] && s !== cur)
  // the table's own bytes per row where the manifest holds a season of it; its average file where rows are unknown
  const held = Object.values(have), hr = held.reduce((n, x) => n + (x.rows || 0), 0), hb = held.reduce((n, x) => n + (x.bytes || 0), 0)
  const perRow = hr ? hb / hr : +perRowDefault, perFile = held.length ? hb / held.length : 1e6
  let tb = 0
  for (const s of missing) tb += catSeasons[s] && catSeasons[s].rows != null ? catSeasons[s].rows * perRow : perFile
  files += missing.length; bytes += tb
  if (missing.length) detail.push(key + ': ' + missing.length + ' (' + missing[0] + (missing.length > 1 ? ' to ' + missing[missing.length - 1] : '') + ', about ' + (tb / 1e6).toFixed(2) + ' MB)')
  fresh += missing.length + (have[cur] ? 0 : 1)
  const byRows = cur !== 'all' && !releaseHosted(sport, t)
  const big = held.some((x) => (x.rows || 0) > +maxCheckRows)
  let skipped = false
  const looks = []
  for (const s of all) {
    if (!have[s] || s === cur) continue
    const src = sourceSha(sport, t, s)
    if (src) {
      if (have[s].src_sha !== src) stale.push([have[s].src_sha || have[s].rows !== (catSeasons[s] || {}).rows ? 0 : 1, t, s])
      continue
    }
    const file = releaseSha(sport, t, s)
    if (file) {
      const h = have[s]
      if (h.src_sha === file) continue
      if (h.src_sha || h.rows !== (catSeasons[s] || {}).rows || !h.sha256) {
        stale.push([0, t, s]); (changed[key] = changed[key] || [[], h.src_sha ? 'its published file was replaced' : h.rows + ' rows held, ' + (catSeasons[s] || {}).rows + ' in its source'])[0].push(s)
      } else looks.push([s, file])
      continue
    }
    if (!byRows) continue
    if (big) { skipped = true; continue }
    try {
      const why = await sourceChanged(sport, t, s, man.tables[key])
      if (why) { stale.push([0, t, s]); (changed[key] = changed[key] || [[], why])[0].push(s) }
    } catch (e) { unchecked.push(key + ' ' + s + ' (' + String(e.message || e).replace(/\s+/g, ' ').slice(0, 80) + ')') }
  }
  looks.reverse()
  let looked = 0
  for (const [s, file] of looks.slice(0, +maxLooks)) {
    if (lookMs >= lookSeconds * 1000) break
    looked++
    const t0 = Date.now()
    try {
      const why = await sourceChanged(sport, t, s, man.tables[key])
      if (why) { stale.push([0, t, s]); (changed[key] = changed[key] || [[], why])[0].push(s) } else seen.push([t, s, file])
    } catch (e) { unchecked.push(key + ' ' + s + ' (' + String(e.message || e).replace(/\s+/g, ' ').slice(0, 80) + ')') }
    lookMs += Date.now() - t0
  }
  if (looks.length > looked) unseen.push(key + ' ' + (looks.length - looked))
  if (skipped) unchecked.push(key + ' (over ' + maxCheckRows + ' rows a season, not read)')
  rows.push([t, cur, missing])
}
const over = files > +maxFiles || bytes > +maxMb * 1e6
stale.sort((a, b) => a[0] - b[0])
const redo = stale.slice(0, +maxStale)
// oldest season first, newest last: the engine's view takes its columns from the newest file, so a table that gained
// a column reads as before until the last upload
for (const [t, cur, missing] of rows) console.log(t + ' ' + [...new Set([...(over ? [] : missing), ...redo.filter((x) => x[1] === t).map((x) => x[2]), cur])].sort().join(' '))
for (const [t] of rows) { const h = redo.filter((x) => x[1] === t && releaseHosted(sport, t)).map((x) => x[2]); if (h.length) console.log('#HOLD ' + t + ' ' + h.join(',')) }
console.log('#STALE ' + stale.length + ' ' + redo.length + ' ' + stale.filter((x) => !x[0]).length)
const ch = Object.entries(changed).map(([k, [ss, why]]) => k + ': ' + ss.length + (ss.length > 1 ? ' (' + ss[0] + ' to ' + ss[ss.length - 1] + ')' : ' (' + ss[0] + ')') + ', first: ' + why)
console.log('#CHANGED ' + Object.values(changed).reduce((n, [ss]) => n + ss.length, 0) + ' ' + (ch.join('; ') || 'none'))
for (const x of seen) console.log('#SEEN ' + x.join(' '))
if (unseen.length) console.log('#UNSEEN ' + unseen.join(', '))
console.log('#UNCHECKED ' + unchecked.length + ' ' + (unchecked.join('; ') || 'none'))
console.log('#FRESH ' + (over ? rows.filter(([t, cur]) => !((man.tables[sport + '.' + t] || {}).seasons || {})[cur]).length : fresh))
console.log('#BACKFILL ' + files + ' ' + Math.round(bytes) + ' ' + (over ? 1 : 0) + ' ' + (detail.join('; ') || 'none'))
process.exit(0)" "$SPORT" "$ONLY" "$BACKFILL_MAX_FILES" "$BACKFILL_MAX_MB" "$BACKFILL_BYTES_PER_ROW" "$STALE_MAX_FILES" "$CHECK_MAX_ROWS" "$RELEASE_LOOKS" "$RELEASE_LOOK_SECONDS" 2>"$OUT/plan.err")
# The plan's last line is #BACKFILL. Without it the plan died (out of memory, an exception, a kill): until Dec 2026 that
# read as "no tables", the run wrote nothing, not even the season in progress, and checked in a success.
if ! grep -q '^#BACKFILL ' <<< "$PLAN"; then
  warn "Parquet: the $SPORT plan failed ($(tail -1 "$OUT/plan.err" 2>/dev/null | tr -d '\r' | cut -c1-200)); nothing was written"
  [ -n "$DRY_RUN" ] && rm -rf "$OUT"
  exit 0
fi
PAIRS=$(grep -v '^#' <<< "$PLAN")
read -r _ BF_FILES BF_BYTES BF_OVER BF_DETAIL <<< "$(grep '^#BACKFILL ' <<< "$PLAN")"
read -r _ ST_ALL ST_NOW ST_CHANGED <<< "$(grep '^#STALE ' <<< "$PLAN")"
read -r _ FRESH <<< "$(grep '^#FRESH ' <<< "$PLAN")"
[ "${ST_ALL:-0}" != 0 ] && echo "Parquet: $SPORT past seasons to write again: ${ST_ALL} (${ST_CHANGED} changed, the rest without a checksum yet); this run writes ${ST_NOW}"
read -r _ CH_N CH_DETAIL <<< "$(grep '^#CHANGED ' <<< "$PLAN")"
[ "${CH_N:-0}" != 0 ] && echo "Parquet: $SPORT past seasons that no longer hold their source: ${CH_DETAIL}"
read -r _ UN_N UN_DETAIL <<< "$(grep '^#UNCHECKED ' <<< "$PLAN")"
[ "${UN_N:-0}" != 0 ] && echo "Parquet: $SPORT past seasons not held to their source: ${UN_DETAIL}"
SEEN=$(sed -n 's/^#SEEN //p' <<< "$PLAN")
[ -n "$SEEN" ] && echo "Parquet: $SPORT past seasons of release-hosted tables held to their source for the first time, and right: $(wc -l <<< "$SEEN" | tr -d ' ')"
UNSEEN=$(sed -n 's/^#UNSEEN //p' <<< "$PLAN")
[ -n "$UNSEEN" ] && echo "Parquet: $SPORT past seasons of release-hosted tables not held to their source yet, left for the next runs: $UNSEEN"
BF_MB=$(awk "BEGIN{printf \"%.1f\", ${BF_BYTES:-0}/1e6}")
if [ "${BF_FILES:-0}" != 0 ]; then
  echo "Parquet: $SPORT backfill: ${BF_FILES} missing files, about ${BF_MB} MB: ${BF_DETAIL}"
fi

if [ -n "$DRY_RUN" ]; then
  echo "Parquet dry run ($SPORT): the cap is ${BACKFILL_MAX_FILES} files or ${BACKFILL_MAX_MB} MB; this run $([ "${BF_OVER:-0}" = 1 ] && echo "is OVER it and would build no missing season" || echo "is within it")."
  echo "$PAIRS" | while read -r t seasons; do [ -n "$t" ] && echo "  $SPORT.$t: $seasons"; done
  if [ "$DRY_RUN" = build ]; then
    while read -r t seasons; do
      [ -n "$t" ] || continue
      # shellcheck disable=SC2086
      node pipeline/dataroom/parquet.mjs "$SPORT" "$t" $seasons --widen --out "$OUT" >/dev/null 2>"$OUT/err" || echo "  $SPORT.$t: build failed: $(tail -1 "$OUT/err" | cut -c1-200)"
    done <<< "$PAIRS"
    cp "$OUT/manifest.before" "$MAN"
    ls -l "$OUT"/*.parquet 2>/dev/null | awk '{n++; b+=$5; print "  built " $NF " " $5 " bytes"} END {printf "Parquet dry run: built %d files, %d bytes (%.2f MB), uploaded none; the manifest was put back.\n", n, b, b/1e6}'
  fi
  rm -rf "$OUT"
  exit 0
fi

dr_token_ok || { warn "Parquet: $DR_NO_TOKEN"; exit 0; }
[ "${BF_OVER:-0}" = 1 ] && warn "Parquet: $SPORT backfill skipped: ${BF_FILES} missing files, about ${BF_MB} MB, over the cap of ${BACKFILL_MAX_FILES} files or ${BACKFILL_MAX_MB} MB (pipeline/dataroom/parquet_publish.sh); only the seasons in progress were written. ${BF_DETAIL}"
[ -n "$PAIRS" ] || { echo "Parquet: no $SPORT tables"; exit 0; }

# The release this run's new files go to: room for every file it may write (each season it writes may be a new version)
N=$(awk '{n += NF - 1} END {print n + 0}' <<< "$PAIRS")
PARQUET_RELEASE=$(dr_pick_release "$N")
echo "Parquet: up to $N new files go to the $PARQUET_RELEASE release"
export PARQUET_RELEASE

# field <manifest> <table> <season> <field>: one field of a season's entry ('' if there is none)
field() { node --input-type=module -e "import { readManifest } from './pipeline/dataroom/parquet.mjs'; const [f, k, s, x] = process.argv.slice(1); const e = readManifest(f).tables[k]; console.log((e && e.seasons[s] && e.seasons[s][x]) || '')" "$1" "$SPORT.$2" "$3" "$4" 2>/dev/null; }
# keep_before <table> <season ...>: those seasons' entries as they were before this run
keep_before() {
  node --input-type=module -e "import { readManifest, writeManifest } from './pipeline/dataroom/parquet.mjs'
const [before, k, ...ss] = process.argv.slice(1); const m = readManifest(), b = readManifest(before).tables[k]
for (const s of ss) { if (b && b.seasons[s]) m.tables[k].seasons[s] = b.seasons[s]; else delete m.tables[k].seasons[s] }
if (!Object.keys(m.tables[k].seasons).length) delete m.tables[k]
writeManifest(m)" "$OUT/manifest.before" "$SPORT.$1" "${@:2}"
}
# keep_seen <table>: which published file each copy just held to its source was made from, so the next run needs no
# download. Only after the table's own write went through: a write that is refused leaves the manifest as it was.
keep_seen() {
  local l; l=$(grep "^$1 " <<< "$SEEN") || return 0
  node --input-type=module -e "import { readManifest, writeManifest } from './pipeline/dataroom/parquet.mjs'
const [sport, seen] = process.argv.slice(1); const m = readManifest()
for (const l of seen.split('\n')) { const [t, s, sha] = l.split(' '); m.tables[sport + '.' + t].seasons[s].src_sha = sha }
writeManifest(m)" "$SPORT" "$l" || warn "Parquet: $SPORT $1: the checksums of the seasons just checked could not be kept; they are checked again next run"
}
while read -r t seasons; do
  [ -n "$t" ] || continue
  [ "${REFUSED:-0}" = 1 ] && break        # an upload was refused: nothing more goes up (push.sh dr_put)
  # A past season of a release-hosted table is named here because its published file changed, not because anybody chose
  # it, so a schema change in the same run still holds it to the rows and values it had (--hold).
  hold=$(sed -n "s/^#HOLD $t //p" <<< "$PLAN")
  wrote=1
  # shellcheck disable=SC2086
  if ! node pipeline/dataroom/parquet.mjs "$SPORT" "$t" $seasons --widen ${hold:+--hold "$hold"} --out "$OUT" >"$OUT/said" 2>"$OUT/err"; then
    wrote=0
    warn "Parquet: $SPORT $t was not rewritten in full: $(grep -E '::warning::|Error' "$OUT/err" | tail -1 | cut -c1-300)"
  fi
  grep -E 'every season is written again|the schema change adds hold' "$OUT/said" | sed 's/^/Parquet: /'
  bad=""
  for f in "$OUT/$SPORT-$t-"*.parquet; do                     # the names sort oldest season first
    [ -f "$f" ] || continue
    s=$(basename "$f" .parquet); s=${s#"$SPORT-$t-"}
    if [ -n "$bad" ]; then bad="$bad $s"; continue; fi
    after=$(field "$MAN" "$t" "$s" file_sha256)
    [ -n "$after" ] || continue
    [ "$(field "$OUT/manifest.before" "$t" "$s" file_sha256)" = "$after" ] && continue
    rel=$(field "$MAN" "$t" "$s" release); rel=${rel:-$TAG}
    name=$(field "$MAN" "$t" "$s" asset); [ -n "$name" ] || name=$(dr_versioned "$SPORT" "$t" "$s" "$after" parquet)
    dr_put "$f" "$rel" "$name"; rc=$?
    if [ $rc = 0 ]; then
      dr_stage parquet "$SPORT" "$t" "$s" "$after" "$name" "$rel"
      echo "Parquet: uploaded $rel/$name ($(wc -c <"$f" | tr -d ' ') bytes)"; UP=$((UP+1))
    elif [ $rc = 2 ]; then
      warn "Parquet: $rel/$name is already in the release with other bytes; an upload never replaces a release file, so nothing more is uploaded and the run is not pushed"; bad="$s"; REFUSED=1
    else warn "Parquet: upload of $(basename "$f") to $rel failed; it and $SPORT $t's later seasons wait for the next run"; bad="$s"; fi
  done
  # shellcheck disable=SC2086
  [ -n "$bad" ] && keep_before "$t" $bad
  [ $wrote = 1 ] && [ -n "$SEEN" ] && keep_seen "$t"
  rm -f "$OUT/$SPORT-$t-"*.parquet
done <<< "$PAIRS"
exit 0
