#!/bin/bash
# follow_trades.sh: the last step of GM Savant's cloud refresh (B624, B626). Moves a traded player's contract when the
# sources agree (follow_trades.py), checks that every player's team is the same everywhere (../teams_agree.py), pushes what
# changed and checks in with the Control Room (job teams-agree). Needs GM Savant's working files (gm_path.py).
#   FOLLOW_NO_PUSH=1 ...   builds and reports; no commit, no push, no check-in
set -uo pipefail
cd "$(git rev-parse --show-toplevel)"
export FOLLOW_DETAIL="$(mktemp)" TEAMS_DETAIL="$(mktemp)"
CT=pipeline/basketball/contracts
FILES="public/contracts $CT/data data/teams-agree.json"
pushed=ok
# catch_up <commit>: puts what was committed after <commit> on main's newest, changed files kept. GitHub checks out main's
# newest commit alone, and a plain pull after a PR merged fetched every commit behind the PR's branch: 7 of this step's 15
# minutes on Dec 30, 2026 (B646). There it fetches the newest commit alone; a full clone stays full.
catch_up() {
  local depth=; [ "$(git rev-parse --is-shallow-repository)" = true ] && depth=--depth=1
  git fetch -q $depth origin main && git -c rebase.autoStash=true rebase -q --onto FETCH_HEAD "$1" && return 0
  git rebase --abort 2> /dev/null; return 1
}
# GM Savant's own commit is on main by now: nothing here to replay
[ -n "${FOLLOW_NO_PUSH:-}" ] || catch_up HEAD || pushed=stale
if [ $pushed = ok ]; then
  python3 -W ignore $CT/follow_trades.py; follow=$?
  python3 -W ignore pipeline/basketball/teams_agree.py; agree=$?
else
  follow=1; agree=1; echo "main's newest contracts could not be read" > "$FOLLOW_DETAIL"
fi
if [ -z "${FOLLOW_NO_PUSH:-}" ] && [ $pushed = ok ]; then
  for f in $FILES; do [ -e "$f" ] && git add "$f"; done
  if ! git diff --cached --quiet; then
    git -c user.name="WCE contracts bot" -c user.email="bot@wcehoops.com" commit -q -m "Contract tab: $(head -c 150 "$FOLLOW_DETAIL")"
    pushed=
    for _ in 1 2 3; do
      git push -q origin HEAD:main && { pushed=ok; break; }
      # the Mac's refresh may have pushed newer contracts meanwhile: those win, and the next run looks again
      catch_up HEAD~1 || break
    done
    [ -n "$pushed" ] || echo "not pushed: main's contracts changed meanwhile, the next run looks again. $(cat "$FOLLOW_DETAIL")" > "$FOLLOW_DETAIL.x"
    [ -n "$pushed" ] || mv "$FOLLOW_DETAIL.x" "$FOLLOW_DETAIL"
  fi
fi
# 0 fine, 2 waiting (amber), anything else is a failure: Python's own exit 1 for a crash included
state=success
for rc in $follow $agree; do [ "$rc" = 2 ] && [ $state = success ] && state=warning; [ "$rc" = 0 ] || [ "$rc" = 2 ] || state=failure; done
[ -n "$pushed" ] || { [ $state = failure ] || state=warning; }
detail="$(cat "$FOLLOW_DETAIL") | $(cat "$TEAMS_DETAIL")"
echo "teams-agree: $state: $detail"
[ -n "${FOLLOW_NO_PUSH:-}" ] || bash .github/scripts/control-room.sh teams-agree "$state" "${detail:0:900}"
[ $state != failure ]
