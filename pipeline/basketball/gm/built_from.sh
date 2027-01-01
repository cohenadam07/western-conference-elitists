# built_from.sh: the checks after a GM Savant refresh read the numbers the refresh read (B663).
#
# A refresh works for about 40 minutes, and Basketball Savant's can publish meanwhile. The commit is then replayed on main's
# newest, which puts the newer numbers in this checkout, and the checks worked the pages out again from numbers they were not
# built on: four failed on Dec 31, 2026 (05:28 UTC), one of them by 0.0012 of a rating, with nothing wrong on the page.
#   built_from_mark <file>    before the build: remembers main's commit
#   built_from_take <file>    before the checks: every file somebody else changed since is as it was. What the refresh itself
#                             committed stays as published. Prints how many.
#   built_from_give           after the checks: those files are main's again (the steps after them push to main)
built_from_mark() { git rev-parse HEAD > "$1"; }
built_from_take() {
  local from; BUILT_FROM_LIST=$(mktemp); from=$(cat "$1" 2> /dev/null) || { echo "built_from: no record of what the build read"; return 1; }
  [ "$from" = "$(git rev-parse HEAD)" ] && { echo "built_from: main has not moved"; return 0; }
  # every commit since but the refresh's own, which is the last: M and T only, a file that is new to main was not read
  git diff --name-only --no-renames --diff-filter=MT "$from" HEAD~1 > "$BUILT_FROM_LIST.all" || return 1
  git diff --name-only --no-renames HEAD~1 HEAD | sort > "$BUILT_FROM_LIST.own"
  sort "$BUILT_FROM_LIST.all" | comm -23 - "$BUILT_FROM_LIST.own" > "$BUILT_FROM_LIST"
  # a file this run left changed (its own working files) is not touched
  git diff --name-only | sort | comm -23 "$BUILT_FROM_LIST" - > "$BUILT_FROM_LIST.x" && mv "$BUILT_FROM_LIST.x" "$BUILT_FROM_LIST"
  [ -s "$BUILT_FROM_LIST" ] && { git restore --source="$from" --worktree --pathspec-from-file="$BUILT_FROM_LIST" || return 1; }
  echo "built_from: $(wc -l < "$BUILT_FROM_LIST" | tr -d ' ') files as the build read them"
}
built_from_give() {
  [ -s "${BUILT_FROM_LIST:-}" ] || return 0
  git restore --source=HEAD --worktree --pathspec-from-file="$BUILT_FROM_LIST"
}
