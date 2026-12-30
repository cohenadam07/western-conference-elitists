#!/bin/bash
# vercel-ignore.sh — Vercel's Ignored Build Step for this site (vercel.json "ignoreCommand").
# Exit 0 skips the commit; exit 1 builds it.
#
# Why: every deployment carries all of public/ (about 280 MB built), and the data bots used to
# deploy every commit they made, about 20 a day. Vercel keeps a few days of deployments, so
# that came to 22 GB of Deployment Storage against the Hobby plan's 10 GB (Nov 2, 2026).
#
# So production skips commits from the data bots, and .github/workflows/deploy-batch.yml ships
# what they've committed a few times a day (an empty "deploy:" commit, which builds here like
# any other). Everything else builds at once, as before:
#   - code changes (Adam's commits, Claude's, merged pull requests)
#   - the deploy batch's own commits
#   - any commit with [deploy] in its first line
# except a pull request merged on GitHub that changes only pipelines, tests, workflows or notes
# (.github/scripts/site_change.sh has the rule): the site it would build is the one already up.
#
# Preview deployments (pull request branches) build only when asked for, because each build
# costs real money (OPERATIONS.md, section 2) and PR branches get pushed again and again: on Dec 20, 2026 about
# 60 of the day's 135 builds were previews, and build minutes were most of the month's bill.
# A preview builds when
#   - the branch name contains "preview" (every push to it builds), or
#   - the newest commit's message contains [preview] (that push builds).
# To get a preview of a branch that has neither, push an empty commit with [preview] in it.
# A misjudged commit only changes when it goes live: a skipped one ships with the next batch.
#
# Branches with no package.json (tracking-data, bcs-bundles: data the cloud refresh reads, not
# a site) are skipped, which is what the project's dashboard setting did before this file
# took over from it.
#
# The bots' commit addresses; keep in step with BOTS in .github/scripts/deploy_batch.py.
BOTS=" bot@wcehoops.com actions@users.noreply.github.com "

if [ ! -f package.json ]; then
  echo "skip: no package.json (a data branch, not the site)"; exit 0
fi
author=$(git log -1 --format=%ae 2>/dev/null | tr '[:upper:]' '[:lower:]')
subject=$(git log -1 --format=%s 2>/dev/null)
if [ "${VERCEL_ENV:-}" != "production" ]; then
  branch="${VERCEL_GIT_COMMIT_REF:-}"
  message=$(git log -1 --format=%B 2>/dev/null)
  case "$branch" in
    *preview*) echo "build: preview asked for by the branch name ($branch)"; exit 1 ;;
  esac
  case "$message" in
    *"[preview]"*) echo "build: [preview] in the commit message"; exit 1 ;;
  esac
  echo "skip: ${VERCEL_ENV:-unknown} deployment of ${branch:-a branch} not asked for. Put [preview] in a commit message, or \"preview\" in the branch name, to build one."
  exit 0
fi
case "$subject" in
  *"[deploy]"*) echo "build: [deploy] in the commit message"; exit 1 ;;
esac
if [ -n "$author" ] && [[ "$BOTS" == *" $author "* ]]; then
  echo "skip: data commit from $author ($subject). It goes live with the next deploy batch (deploy-batch.yml)."
  exit 0
fi
# A merged pull request that touches nothing the site is built from: the same site would go up again.
bash .github/scripts/site_change.sh HEAD
if [ $? -eq 10 ]; then
  echo "skip: nothing in this merge is part of the site ($subject). To build anyway, push a commit with [deploy] in its first line."
  exit 0
fi
echo "build: ${author:-unknown author} ($subject)"
exit 1
