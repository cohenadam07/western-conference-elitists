# pipeline/dataroom/push.sh — sourced by every refresh that publishes to main and the Data Room (college
# basketball, NBA, GM, international, college football, NFL, UFC), and by publish.sh and parquet_publish.sh.
#
# THE ORDER (Dec 4 2026). Until now a refresh uploaded its Data Room files over the live ones (same names,
# --clobber) and only then pushed the site's files and the index that describes them. When the push failed,
# the Data Room was already ahead of the site and of main's index, and stayed so until the next good run:
# on Dec 4 a college basketball run was queued behind another, checked out the main of 23:49, and its rebase
# stopped on catalog.json.gz, which a GM refresh had rewritten meanwhile; two hours later the slate watcher did
# the same against a Basketball Savant commit. Now:
#
#   dr_sync              before building: the checkout moves to the latest main (a queued run checks out the
#                        commit main had when it was queued)
#   dr_begin MSG PATHS   the site's files are committed and moved onto the latest main, before any Data Room
#                        file is built, so the catalog and the Parquet copies are written on top of what main is
#   (the run's Data Room step: publish.sh / parquet_publish.sh / catalog.py) every file goes up under a NEW
#                        name, <sport>-<table>-<season>.<first 12 hex of its sha256>.<ext>, and the index names
#                        it. Nothing a reader can reach changes.
#   dr_finish PATHS      the index joins the same commit as the site's files, one commit, and it is pushed.
#                        Main moved meanwhile: rebased; a conflict in the catalog or the Parquet manifest is
#                        rebuilt from both sides (merge3.py) instead of failing. Pushed: the old versions no
#                        reader can still reach are deleted (live.py cleanup). Not pushed after five tries:
#                        the checkout goes back to main, and the live site and Data Room keep the last
#                        published version, untouched; the new files wait, unreferenced, for the next clean-up.
#
# TWO GUARDS (Dec 4 2026, after the first day of the order above). An NBA watcher started at 11:16 on the old code ran
# through the merge: its functions in memory were the old ones while its pull had put the new scripts on disk, and at
# 16:01 it wrote 64 Parquet files over their live names. So:
#
#   never overwrite      an upload never replaces a release file. A file already there under the name with the same
#                        bytes is the same version and stands; with other bytes the upload is refused, nothing more
#                        is uploaded, the run is not pushed and it fails (dr_put, dr_finish). The one thing cleared is
#                        an upload GitHub never finished (state "starter"): no reader can get it, nothing names it.
#   stale code           a run remembers the commit its publishing code came from (DR_START_MAIN, set when this file
#                        is first sourced). Before anything is uploaded (dr_begin) and before the push (dr_finish) it
#                        compares DR_CODE there with main now; if main's publishing code changed, the run stops
#                        without uploading or pushing, and fails, so its Control Room check-in says so. A run started
#                        after the change publishes. Merging a change to DR_CODE: first cancel every running or
#                        queued run of the six products (DATA-ROOM.md, "Changing the publishing code").
#
# Everything here is plain git and gh, and safe under `set -e` (a workflow step's shell). DATAROOM_TEST_PUSH_FAIL=N
# makes the first N pushes fail ("all": every one) without asking GitHub: the forced-failure test
# (tools/dataroom/publish_order.test.sh, and college basketball's test_push_fail input).

DR_REPO="${GITHUB_REPOSITORY:-cohenadam07/western-conference-elitists}"
DR_RELEASES="${DATAROOM_RELEASES:-${PARQUET_RELEASES:-dataroom dataroom-2 dataroom-3 dataroom-4}}"
DR_ROOM="${DATAROOM_RELEASE_ROOM:-${PARQUET_RELEASE_ROOM:-900}}"
DR_INDEX=(public/dataroom/catalog.json.gz public/dataroom/parquet.json.gz)
DR_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

# The publishing code: what decides how and where a refresh publishes. A run whose copy of it is not main's stops
# before uploading (dr_code_current).
DR_CODE="pipeline/dataroom/push.sh pipeline/dataroom/publish.sh pipeline/dataroom/parquet_publish.sh pipeline/dataroom/parquet.mjs \
pipeline/dataroom/parquet_sources.mjs pipeline/dataroom/catalog.py pipeline/dataroom/live.py pipeline/dataroom/merge3.py \
pipeline/dataroom/report.sh api/_dataroom.js pipeline/college/cloud_run.sh pipeline/basketball/cloud_run.sh pipeline/intl/cloud_run.sh \
pipeline/cfb/cloud_run.sh .github/workflows/college-basketball-savant-cloud.yml .github/workflows/basketball-savant-cloud.yml \
.github/workflows/international-savant-cloud.yml .github/workflows/college-football-savant-refresh.yml \
.github/workflows/football-savant-refresh.yml .github/workflows/ufc-savant-refresh.yml"
# The commit this run's publishing code came from: the checkout, when this file is first sourced (a watcher sources it
# at its start; its functions stay in memory for hours while its pulls change the scripts on disk). A run of a branch
# compares main with main, so it is main as it was then. Later steps of the same job inherit it ($GITHUB_ENV).
if [ -z "${DR_START_MAIN:-}" ]; then
  if [ -n "${GITHUB_ACTIONS:-}" ] && [ "${GITHUB_REF:-refs/heads/main}" != refs/heads/main ]; then
    git fetch -q origin main 2>/dev/null && DR_START_MAIN=$(git rev-parse FETCH_HEAD 2>/dev/null)
  else
    DR_START_MAIN=$(git rev-parse HEAD 2>/dev/null)
  fi
  export DR_START_MAIN
  [ -n "${GITHUB_ENV:-}" ] && [ -n "$DR_START_MAIN" ] && echo "DR_START_MAIN=$DR_START_MAIN" >> "$GITHUB_ENV"
fi

dr_sha() { python3 -c 'import hashlib,sys
h = hashlib.sha256()
with open(sys.argv[1], "rb") as f:
    for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
print(h.hexdigest())' "$1"; }

# dr_versioned <sport> <table> <season> <sha256> <ext>: a file's name in the release. A new version is a new
# name, so an upload can never change what a reader of the old index gets.
dr_versioned() { echo "$1-$2-$3.${4:0:12}.$5"; }

# dr_release_count <release>: how many files it holds ('' when it does not exist yet)
dr_release_count() {
  local id; id=$(gh api "repos/$DR_REPO/releases/tags/$1" -q .id 2>/dev/null) || return 0
  [ -n "$id" ] || return 0
  gh api --paginate "repos/$DR_REPO/releases/$id/assets?per_page=100" -q '.[].name' 2>/dev/null | wc -l | tr -d ' '
}
# dr_pick_release <n>: the first release with room for n more files (GitHub holds 1,000 a release; RELEASE_ROOM
# leaves some for the old versions a clean-up has not reached yet). One that does not exist yet has room.
dr_pick_release() {
  local n=${1:-1} rel c last=
  for rel in $DR_RELEASES; do
    last=$rel
    c=$(dr_release_count "$rel")
    [ -z "$c" ] && { echo "$rel"; return; }
    [ $((c + n)) -le "$DR_ROOM" ] && { echo "$rel"; return; }
  done
  echo "$last"
}
# dr_asset <release> <name>: "id digest state" of one file, or nothing (digest "-" when GitHub has none)
dr_asset() {
  local id; id=$(gh api "repos/$DR_REPO/releases/tags/$1" -q .id 2>/dev/null) || return 0
  [ -n "$id" ] && gh api --paginate "repos/$DR_REPO/releases/$id/assets?per_page=100" -q ".[] | select(.name == \"$2\") | \"\(.id) \(.digest // \"-\") \(.state // \"uploaded\")\"" 2>/dev/null | head -1
}
# dr_put <file> <release> <name>: upload under a new name, never over an existing file (no --clobber: gh refuses a
# name the release has). 0 uploaded, or the same bytes were already there under the name (a run that failed to
# push left them): the same version, it stands. 2 refused: a release file with other bytes has the name; it is
# never replaced, and the run is not pushed and fails (dr_finish). 1 the upload failed. An upload GitHub never
# finished (state "starter": no reader can get it, nothing names it) is cleared and tried again.
dr_put() {
  local f=$1 rel=$2 name=$3 d try a sha aid adig ast
  gh release view "$rel" -R "$DR_REPO" >/dev/null 2>&1 || gh release create "$rel" -R "$DR_REPO" --prerelease --title "WCE Data Room tables ($rel)" \
    --notes "Data files for the WCE connector's Data Room and analysis tools. Not a software release. Each file's name carries its version; the index on main (public/dataroom/catalog.json.gz, parquet.json.gz) names the live one. See pipeline/dataroom/push.sh." >/dev/null 2>&1
  d=$(mktemp -d); cp "$f" "$d/$name"; sha=$(dr_sha "$f")
  for try in 1 2 3; do
    if gh release upload "$rel" "$d/$name" -R "$DR_REPO" >/dev/null 2>&1; then rm -rf "$d"; return 0; fi
    a=$(dr_asset "$rel" "$name")
    if [ -n "$a" ]; then
      read -r aid adig ast <<< "$a"
      [ "$adig" = "sha256:$sha" ] && { rm -rf "$d"; return 0; }
      if [ "$ast" = uploaded ]; then
        dr_refused "$rel/$name is already in the release with other bytes ($adig, this run's sha256:${sha:0:12}…): a release file is never replaced"
        rm -rf "$d"; return 2
      fi
      gh api -X DELETE "repos/$DR_REPO/releases/assets/$aid" >/dev/null 2>&1   # never finished: not a release file
    fi
    [ $try = 3 ] || sleep 5
  done
  rm -rf "$d"; return 1
}
# dr_refused <why>: an upload this run must not make. Recorded next to the run's staged list, where dr_finish finds it
# (publish.sh and parquet_publish.sh are child processes); the run is then neither pushed nor green.
dr_refused() {
  [ -n "${DATAROOM_STAGED:-}" ] || { DATAROOM_STAGED=$(mktemp "${RUNNER_TEMP:-${TMPDIR:-/tmp}}/dataroom-staged.XXXXXX"); export DATAROOM_STAGED; }
  echo "::error::Data Room: $1. Nothing more is uploaded and this run is not pushed."
  echo "$1" >> "$DATAROOM_STAGED.refused"
}
# dr_code_current [commit]: 0 when the publishing code (DR_CODE) at that commit of main (default FETCH_HEAD, the main
# just fetched) is what this run started with. 1 with the reason in DR_STALE.
dr_code_current() {
  local new=${1:-FETCH_HEAD} changed
  DR_STALE=
  [ -n "${DR_START_MAIN:-}" ] || { DR_STALE="this run does not know which commit its publishing code came from"; return 1; }
  git cat-file -e "$DR_START_MAIN^{commit}" 2>/dev/null || git fetch -q --depth=1 origin "$DR_START_MAIN" 2>/dev/null
  # shellcheck disable=SC2086
  if ! changed=$(git diff --name-only "$DR_START_MAIN" "$new" -- $DR_CODE 2>/dev/null); then
    DR_STALE="could not compare this run's publishing code (${DR_START_MAIN:0:10}) with main's"; return 1
  fi
  [ -z "$changed" ] && return 0
  DR_STALE="the publishing code on main changed after this run started (${DR_START_MAIN:0:10} -> $(git rev-parse --short "$new"): $(echo $changed | tr '\n' ' ')). Nothing was uploaded or pushed: a run started now publishes with the new code"
  return 1
}
# dr_stop_run <why>: the run stops here, failed (its Control Room check-in reports it). The checkout goes back to
# main; nothing this run made is pushed.
dr_stop_run() {
  echo "::error::Data Room: $1"
  [ -n "${GITHUB_STEP_SUMMARY:-}" ] && echo "**Data Room: this run stopped.** $1" >> "$GITHUB_STEP_SUMMARY"
  git rebase --abort >/dev/null 2>&1 || true
  git fetch -q origin main 2>/dev/null && git reset -q --hard FETCH_HEAD
  exit 1
}

# dr_stage <kind> <sport> <table> <season> <sha256> <name> <release>: one line of what this run put up. catalog.py
# reads it (a hosted season's new name); live.py cleanup reads it (which tables' old versions to look at).
dr_stage() {
  [ -n "${DATAROOM_STAGED:-}" ] || { DATAROOM_STAGED=$(mktemp "${RUNNER_TEMP:-${TMPDIR:-/tmp}}/dataroom-staged.XXXXXX"); export DATAROOM_STAGED; }
  printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$@" >> "$DATAROOM_STAGED"
}

# dr_sync: the checkout moves to main as it is now. Nothing of the run's own is lost: local changes ride along
# (autostash); if that cannot be done the run builds where it stands, and dr_begin moves it before anything is
# published.
dr_sync() {
  if dr_branch_run; then echo "a run of ${GITHUB_REF#refs/heads/}: it builds on its own checkout and never pushes to main"; return 0; fi
  git fetch -q origin main 2>/dev/null || { echo "::warning::could not fetch main; building on $(git rev-parse --short HEAD)"; return 0; }
  git rebase -q --autostash FETCH_HEAD >/dev/null 2>&1 && return 0
  git rebase --abort >/dev/null 2>&1 || true
  echo "::warning::could not move to the latest main; building on $(git rev-parse --short HEAD)"
  return 0
}

# dr_begin <message> <path...>: commit the site's files and put that commit on top of the latest main. Returns 1,
# with the checkout back on main, if they cannot be (another run changed the same files): nothing has been
# uploaded yet, so nothing live has changed.
dr_begin() {
  DR_MSG=$1; shift
  DATAROOM_STAGED=$(mktemp "${RUNNER_TEMP:-${TMPDIR:-/tmp}}/dataroom-staged.XXXXXX"); export DATAROOM_STAGED
  local p
  for p in "$@"; do git add -A -- "$p" 2>/dev/null; done
  DR_COMMITTED=0
  if ! git diff --cached --quiet; then git commit -q -m "$DR_MSG" && DR_COMMITTED=1; fi
  if ! git fetch -q origin main 2>/dev/null; then
    echo "::warning::could not fetch main, so this run's publishing code could not be checked against it; nothing was published"
    git reset -q --soft "HEAD~$DR_COMMITTED" 2>/dev/null || true   # the site's files stay, uncommitted, for the next try
    return 1
  fi
  dr_code_current FETCH_HEAD || dr_stop_run "$DR_STALE"
  if ! dr_branch_run; then
    if ! git rebase -q --autostash FETCH_HEAD >/dev/null 2>&1; then
      git rebase --abort >/dev/null 2>&1 || true; git reset -q --hard FETCH_HEAD
      echo "::warning::the site's files could not be put on the latest main (another commit changed them); nothing was published"
      return 1
    fi
    # main already had these very files: the commit fell away in the rebase, and HEAD is main's
    [ "$(git rev-parse HEAD)" = "$(git rev-parse FETCH_HEAD)" ] && DR_COMMITTED=0
  fi
  DR_HEAD=$(git rev-parse HEAD)
  return 0
}

# dr_resolve: inside a stopped rebase, rebuild each conflicted Data Room index from both sides. 1 if anything
# else conflicts, or both sides changed the same row.
dr_rebasing() { [ -d "$(git rev-parse --git-path rebase-merge)" ] || [ -d "$(git rev-parse --git-path rebase-apply)" ]; }
dr_resolve() {
  local f t ok b m y n=0
  while dr_rebasing; do
    n=$((n + 1)); [ $n -le 5 ] || return 1
    for f in $(git diff --name-only --diff-filter=U); do
      ok=0; for t in "${DR_INDEX[@]}"; do [ "$f" = "$t" ] && ok=1; done
      [ $ok = 1 ] || { echo "::warning::$f conflicts with main"; return 1; }
      b=$(mktemp); m=$(mktemp); y=$(mktemp)
      git show ":1:$f" > "$b" 2>/dev/null || : > "$b"
      if ! { git show ":2:$f" > "$m" && git show ":3:$f" > "$y" && python3 "$DR_ROOT/pipeline/dataroom/merge3.py" "$b" "$m" "$y" -o "$f"; }; then
        rm -f "$b" "$m" "$y"; return 1
      fi
      rm -f "$b" "$m" "$y"
      git add -- "$f"
      echo "rebuilt $f from main's and this run's"
    done
    if git diff --cached --quiet; then git rebase --skip >/dev/null 2>&1   # main already had all of it
    else GIT_EDITOR=true git rebase --continue >/dev/null 2>&1; fi
  done
  return 0
}

# dr_branch_run: a workflow run dispatched from a branch, to try that branch's code (a forced push failure). It builds
# and uploads like any run, on its own checkout (the branch is not rebased: its code would not be what is pushed), and
# it can never push to main.
dr_branch_run() { [ -n "${GITHUB_ACTIONS:-}" ] && [ "${GITHUB_REF:-refs/heads/main}" != refs/heads/main ]; }

dr_push_once() {
  case "${DATAROOM_TEST_PUSH_FAIL:-0}" in
    all) echo "push refused (DATAROOM_TEST_PUSH_FAIL=all)"; return 1 ;;
    0|'') ;;
    *) DATAROOM_TEST_PUSH_FAIL=$((DATAROOM_TEST_PUSH_FAIL - 1)); echo "push refused (DATAROOM_TEST_PUSH_FAIL)"; return 1 ;;
  esac
  if dr_branch_run; then echo "push refused: this run's code is from ${GITHUB_REF#refs/heads/}, not main"; return 1; fi
  git push -q origin HEAD:main
}

# dr_finish <path...>: the Data Room index joins the site's commit (one commit), which is pushed. 0 pushed or
# nothing to push, 1 not pushed (the checkout is back on main; nothing live changed).
dr_finish() {
  local p i
  if [ -s "${DATAROOM_STAGED:-/nonexistent}.refused" ]; then
    rm -f "$DATAROOM_STAGED"
    dr_stop_run "an upload was refused ($(head -1 "$DATAROOM_STAGED.refused")); not pushed"
  fi
  for p in "$@"; do git add -A -- "$p" 2>/dev/null; done
  if git diff --cached --quiet; then
    [ "${DR_COMMITTED:-0}" = 1 ] || { echo "nothing changed"; rm -f "${DATAROOM_STAGED:-}"; return 0; }
  elif [ "${DR_COMMITTED:-0}" = 1 ] && [ "$(git rev-parse HEAD)" = "${DR_HEAD:-}" ]; then
    git commit -q --amend --no-edit
  else
    git commit -q -m "$DR_MSG"
  fi
  for i in 1 2 3 4 5; do
    # the push names files this run uploaded with its own code: main's must still be the same
    if git fetch -q origin main 2>/dev/null; then dr_code_current FETCH_HEAD || dr_stop_run "$DR_STALE"; fi
    if dr_push_once; then
      echo "pushed: $(git log -1 --format='%h %s')"
      python3 "$DR_ROOT/pipeline/dataroom/live.py" cleanup --staged "$DATAROOM_STAGED" || echo "::warning::the Data Room clean-up did not run; old versions stay until the next one"
      rm -f "$DATAROOM_STAGED"
      return 0
    fi
    dr_branch_run && break
    git fetch -q origin main 2>/dev/null || continue
    git rebase -q --autostash FETCH_HEAD >/dev/null 2>&1 || dr_resolve || { git rebase --abort >/dev/null 2>&1 || true; break; }
  done
  local mine; mine=$(git rev-parse --short HEAD)
  git rebase --abort >/dev/null 2>&1 || true
  git fetch -q origin main 2>/dev/null || true; git reset -q --hard FETCH_HEAD || true
  echo "::warning::not pushed ($mine): the live site and Data Room keep the version main has; this run's uploads are unreferenced and go at the next clean-up"
  return 1
}
