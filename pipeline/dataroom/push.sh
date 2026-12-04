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
# Everything here is plain git and gh, and safe under `set -e` (a workflow step's shell). DATAROOM_TEST_PUSH_FAIL=N
# makes the first N pushes fail ("all": every one) without asking GitHub: the forced-failure test
# (tools/dataroom/publish_order.test.sh, and college basketball's test_push_fail input).

DR_REPO="${GITHUB_REPOSITORY:-cohenadam07/western-conference-elitists}"
DR_RELEASES="${DATAROOM_RELEASES:-${PARQUET_RELEASES:-dataroom dataroom-2 dataroom-3}}"
DR_ROOM="${DATAROOM_RELEASE_ROOM:-${PARQUET_RELEASE_ROOM:-900}}"
DR_INDEX=(public/dataroom/catalog.json.gz public/dataroom/parquet.json.gz)
DR_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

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
# dr_asset <release> <name>: "id digest" of one file, or nothing
dr_asset() {
  local id; id=$(gh api "repos/$DR_REPO/releases/tags/$1" -q .id 2>/dev/null) || return 0
  [ -n "$id" ] && gh api --paginate "repos/$DR_REPO/releases/$id/assets?per_page=100" -q ".[] | select(.name == \"$2\") | \"\(.id) \(.digest // \"\")\"" 2>/dev/null | head -1
}
# dr_put <file> <release> <name>: upload under a new name, never over an existing file. A file already there
# under that name with the same bytes is the same version (a run that failed to push left it), and stands. One
# with other bytes can only be an upload that broke off (the name is the bytes' checksum): it is replaced.
dr_put() {
  local f=$1 rel=$2 name=$3 d try a sha
  gh release view "$rel" -R "$DR_REPO" >/dev/null 2>&1 || gh release create "$rel" -R "$DR_REPO" --prerelease --title "WCE Data Room tables ($rel)" \
    --notes "Data files for the WCE connector's Data Room and analysis tools. Not a software release. Each file's name carries its version; the index on main (public/dataroom/catalog.json.gz, parquet.json.gz) names the live one. See pipeline/dataroom/push.sh." >/dev/null 2>&1
  d=$(mktemp -d); cp "$f" "$d/$name"; sha=$(dr_sha "$f")
  for try in 1 2 3; do
    if gh release upload "$rel" "$d/$name" -R "$DR_REPO" >/dev/null 2>&1; then rm -rf "$d"; return 0; fi
    a=$(dr_asset "$rel" "$name")
    if [ -n "$a" ]; then
      [ "${a#* }" = "sha256:$sha" ] && { rm -rf "$d"; return 0; }
      gh api -X DELETE "repos/$DR_REPO/releases/assets/${a%% *}" >/dev/null 2>&1
    fi
    [ $try = 3 ] || sleep 5
  done
  rm -rf "$d"; return 1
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
  if ! dr_branch_run && git fetch -q origin main 2>/dev/null; then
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
  for p in "$@"; do git add -A -- "$p" 2>/dev/null; done
  if git diff --cached --quiet; then
    [ "${DR_COMMITTED:-0}" = 1 ] || { echo "nothing changed"; rm -f "${DATAROOM_STAGED:-}"; return 0; }
  elif [ "${DR_COMMITTED:-0}" = 1 ] && [ "$(git rev-parse HEAD)" = "${DR_HEAD:-}" ]; then
    git commit -q --amend --no-edit
  else
    git commit -q -m "$DR_MSG"
  fi
  for i in 1 2 3 4 5; do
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
