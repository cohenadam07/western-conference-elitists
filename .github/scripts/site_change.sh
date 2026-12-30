#!/bin/bash
# site_change.sh — does a commit on main change anything the site is built from?
#
#   bash .github/scripts/site_change.sh [commit]     (HEAD when left out)
#   exit 0   yes, or it can't tell: build it
#   exit 10  no: a pull request merged on GitHub that only touches the folders below
#
# Why: 52 of the 321 production builds from Dec 16 to 30, 2026 were merged pull requests that changed only pipelines,
# tests, workflows or notes. Each cost the same as a real one and put the same site up again.
#
# Two scripts ask, and must get one answer, so the rule lives here once:
#   scripts/vercel-ignore.sh           skips the build
#   .github/scripts/deploy_batch.py    knows that commit shipped nothing, so data waiting behind it still goes out
#
# Only merges made on GitHub (committer noreply@github.com) count. Those reach main one at a time. A push from a computer
# can carry several commits, Vercel looks at the newest only, and an earlier one may well change the site.
#
# NOT_SITE is what the build and the serverless functions never read; SITE_TOO is the one folder inside it that they do
# (WCE Lab's team payrolls, scripts/lib/lab-contracts.mjs). tools/ops/build_cost.mjs looks for any other: found by
# building the site without these folders and comparing all 42,357 files.
NOT_SITE='^(\.github/|\.claude/|pipeline/|audit/|tools/|research/|design/|[^/]+\.md$)'
SITE_TOO='^pipeline/basketball/contracts/data/'

c="${1:-HEAD}"
[ "$(git log -1 --format=%ce "$c" 2>/dev/null)" = "noreply@github.com" ] || exit 0
files=$(git diff --name-only "$c^1" "$c" 2>/dev/null) || exit 0     # its parent isn't in a shallow copy: can't tell
[ -n "$files" ] || exit 0                                            # an empty commit is somebody asking for a build
printf '%s\n' "$files" | grep -qE "$SITE_TOO" && exit 0
printf '%s\n' "$files" | grep -qvE "$NOT_SITE" && exit 0
exit 10
