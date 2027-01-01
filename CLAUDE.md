# wcehoops.com (Western Conference Elitists)

Sports analytics site: "Savant" percentile profilers for NBA, NFL, college basketball (CBB), college
football (CFB), UFC and international basketball, plus an AI connector (MCP), games, articles and news.
Owner: Adam Cohen. He directs the work and is not a programmer.

**This repo is public.** Never commit keys, tokens, `.env` files, client names, client work or private data.

Private machine notes, if present: @~/.claude/wce-private.md

## Hard rules

1. **Never push or merge to `main` without Adam's explicit go for that change.** Any human commit on `main`
   deploys the live site at once, and merging pipeline code can start data jobs by itself.
2. **Work in a worktree off fresh `origin/main`**, on a branch, and finish with a draft PR. Do not work in
   the main checkout: it may hold unfinished changes or sit on an old commit.
3. **Never touch `.worktrees/savant-bot` or `.worktrees/news-bot`.** Scheduled Mac jobs reset and use them.
4. **Check what already exists first** (live page, connector, code) before building, or before saying a stat
   is missing. Build on it.
5. **Never invent or guess a number.** If a check fails, stop and report it. Never loosen a check to pass.
6. **Free data and free hosting only.** Ask before anything that costs money or needs a new account.
7. **Never get around a site's block or bot check.** Show "source blocked" or "not tracked" instead.
8. **Every connector change needs Adam's approval** before merging.

## Working with Adam

- Plain-language, numbered updates. Say what changed, what a reader will see, and what he must decide.
- One piece at a time. Show a preview before visual work goes live.
- Save usage: no subagents unless needed, print summaries not tables, don't reread unchanged files.
- No em dashes in anything written in his voice.

## Stack

Vite 8, React 19, React Router 7, Tailwind 4, Node 22. Python 3.12/3.13 pipelines. Vercel Pro plan with a spend cap: going over
pauses the whole site, so watch bandwidth and function cost.

```
npm install && npm run dev
npm run build          # also builds SEO pages, player pages, Savant API files, search lists
npm run check:<area>   # about 45 suites; see package.json
```

## Where things are

| What | Where |
|---|---|
| React pages and routes | `src/pages/`, `src/App.jsx` |
| Savant pages (standalone HTML) | `public/*.html` (see next table) |
| Site menu, for every page | `public/wce-nav.js` only |
| Site copy, articles, What's New | `src/data/content.js`, `src/data/articles/`, `src/data/updates.json` |
| Serverless API | `api/` (files starting with `_` are helpers) |
| AI connector | `api/mcp.js` and the `api/_*.js` modules; tests in `tools/savant-mcp/` |
| Data pipelines | `pipeline/{basketball,college,football,cfb,ufc,intl,dataroom,news}/` |
| Coaching, GM, contracts | `pipeline/basketball/{coaching,gm,contracts}/`, `pipeline/college/coaching/` |
| Build steps | `scripts/lib/` (wired in `vite.config.js`) |
| URLs, redirects, rewrites | `vercel.json`; clean-address map is `CLEAN` in `scripts/lib/seo-content.mjs` |
| Scheduled jobs | `.github/workflows/` |
| Stat Ledger | `audit/ledger.json` |
| Visual rules | `.claude/skills/wce-house-style/SKILL.md` (load before any page or chart work) |
| Loading screens | `public/wce-load.js`: anything that makes a reader wait uses it (`LOADING.md`) |

### Savant pages: name, address, file, where to edit

Use the product name and clean address everywhere. The files keep their old names on purpose.

| Product | Address | File in `public/` | Edit here |
|---|---|---|---|
| NBA Savant | `/nba-savant` | `basketball-savant.html` | the file itself |
| NFL Savant | `/nfl-savant` | `football-savant.html` | the file itself |
| UFC Savant | `/ufc-savant` | `ufc-savant.html` | the file itself |
| NFL Coaching Savant | `/nfl-coaching-savant` | `coaching-savant.html` | the file itself |
| NBA Draft Savant | `/nba-draft-savant` | `draft-savant.html` | the file itself |
| NBA Coaching Savant | `/nba-coaching-savant` | `basketball-coaching-savant.html` | `tools/savant-bcoaching/page-src/` |
| Media Savant | `/media-savant` | `media-savant.html` | the file itself; takes in `pipeline/media/takes/`, then `build.py` |
| CBB Savant | `/cbb-savant` | `college-basketball-savant.html` | `tools/savant-cbb/page-src/` |
| CBB Coaching Savant | `/cbb-coaching-savant` | `college-basketball-coaching-savant.html` | `tools/savant-cbcoaching/page-src/` |
| CFB Savant | `/cfb-savant` | `college-football-savant.html` | `tools/savant-cfb/page-src/` |
| International Savant | `/international-savant` | `international-savant.html` | `tools/savant-intl/page-src/` |
| NBA GM Savant | `/nba-gm-savant` | `gm-savant.html` | `pipeline/basketball/gm/page/` |

For the last six, **never edit the HTML in `public/`**. Edit the source, then run that folder's `assemble.py`.
The five under `tools/` are checked byte for byte by `npm run check:page-src`. Shared sport themes: `tools/themes/`.

Flappy Hoops (`public/flappy-hoops/`) is a prebuilt bundle. Its source is in another repo. Don't edit it here.

### Where data is stored

- **Page data:** JSON committed under `public/` (`cbb/`, `cfb/`, `intl/`, `bcs/`, `cbcs/`, `gms/`, `contracts/`,
  `savant-ext/` and others). Bots write it. Don't hand-edit it.
- **Past vs current season:** large archive files stay still; the season in progress is its own small file
  (for example `savant-current.json`, `football-savant-current.json`).
- **Data Room (raw tables):** small ones in `public/dataroom/`; large ones are GitHub release assets
  (`dataroom`, `dataroom-2`, ...), never in git. Published files are never overwritten. See `DATA-ROOM.md`.
- **GM Savant state:** encrypted asset on the `gm-state` release. Check no GM run is active before uploading.
- **Live app data** (Dynasty votes, Flappy Hoops accounts and records, connector keys, signups, job status,
  Edge Lab): Upstash Redis through Vercel. **Previews share the production database.**
- **Data-only branches, never merge or delete:** `tracking-data`, `bcs-bundles`, `cbb-bundles`,
  `cbcs-bundles`, `intl-bundles`.
- **Secrets:** Vercel env vars and GitHub Actions secrets. Never print them.

## Data jobs and deploys

Read `OPERATIONS.md` before merging pipeline code, publishing by hand or rerunning a job. In short:

- GitHub Actions refresh every sport. stats.nba.com blocks cloud servers, so NBA tracking, Synergy and hustle
  tables come from Adam's Mac through the `tracking-data` branch.
- PR previews build only with `[preview]` in a commit message or `preview` in the branch name (build minutes
  are most of the Vercel bill). Add `[preview]` when Adam needs to see visual work.
- Bot data commits don't deploy on their own. `deploy-batch.yml` ships them about every 4 hours. A human commit,
  a merged PR, or `[deploy]` in a commit's first line ships right away.
- Before merging publishing code: cancel running jobs for that product, merge, then start fresh runs.
- New data bots commit as `bot@wcehoops.com` and check in with the Control Room (`JOBS` in `api/_status.js`).
- Job health: `wcehoops.com/control`. Some red lights are alarms working as intended (`OPERATIONS.md`, section 3).

## Limits that bite

- **Serverless functions: 12 in use.** That was the Hobby cap; on Pro it is cost, not a hard limit, so still don't
  add a non-underscore file in `api/` without asking. Put code in an `api/_name.js` module and route it through an existing function, as `/api/status` does in `vercel.json`.
- **Connector tool text: 90,000-character cap,** nearly full. Trim something before adding.
- **Size:** `public/` ships in every deploy and the git history is already several GB. Ask before adding large files.
- **Bot shield:** automated browsers are challenged on the live site and previews. Verify data through the WCE
  connector, and ask Adam to look at pages. See `BOT-SHIELD.md`.

## Definition of done (anything that shows a number)

1. A row in `audit/ledger.json`: exact definition, games and pools covered, raw inputs.
2. A second calculation by different code, plus totals and range checks.
3. 3 to 5 hand-checked cases saved as tests, and an outside source compared where one exists.
4. A refresh gate: a failed check blocks publishing and turns `/control` red.
5. The build repeats exactly, and tests cover the real production path, including the failure case.
6. Every percentile names its pool. "Not tracked" is never shown as zero. Small samples are flagged.
7. The relevant `npm run check:*` suites pass. If one fails, run it on clean `origin/main` to see if it was
   already failing, and say which.
8. After it ships, check the live site or connector, not just the files.

**Versions:** each product has its own number. Bump it only for a substantial update, with an entry in
`src/data/updates.json`. Bug fixes don't get their own banner items; one "Bug fixes" line covers them.

## More detail

`README.md` (connector, API; its brand and file-tree sections are outdated), `OPERATIONS.md`, `DATA-ROOM.md`,
`ANALYSIS.md`, `PLAYER-PAGES.md`, `PUBLISHING.md`, `SEARCH.md`, `BOT-SHIELD.md`, the per-product docs at the root,
and each pipeline's `README.md`.

Docs named `claude/*.md` are in Adam's Claude project, not this repo. If you need one, ask him for it.
