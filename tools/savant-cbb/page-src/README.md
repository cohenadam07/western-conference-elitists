# College Basketball Savant: page source

| file | what |
|---|---|
| `00a-head.html` | doctype to the font link |
| *(theme)* `college/fonts.html` | the Google Fonts link |
| `00b-head.html` | the opening `<style>` |
| `01a-prototype.css` | the note on the Framed sheet design |
| *(theme)* `college/tokens.css` | the tokens: colour, scale, type, spacing, bars |
| *(theme)* `shared/base.css` | base rules |
| *(theme)* `shared/frame.css` | the frame: brand, top bar, search, collapsible sidebar, sheet |
| `01c-blocks.css` | cards, percentile rows, tables, KPIs, tabs, charts, and the phone layout |
| `03-extra.css` | College Savant's own rules (1.0 to 1.3: shot charts, play context, rotation maps) |
| `03b-predictions.css` | the Predictions tab's rules |
| `03c-ratings.css` | the player ratings: the national ranking and the card's breakdown |
| `03d-accuracy.css` | the accuracy charts' rules |
| `03e-why.css` | the player rating's "Why it matters" page |
| `03f-lists.css` | the look of every page (everything under `.ap`; `.ap.wide` for a player, a team, Compare and Predictions), the team table, the i and what it hides: the glass, the mark behind it, the switch, the headline, the rows and the sliders they open on, the sheet; and the floating phone tab bar on every page |
| `03g-next.css` | what only those pages need |
| `03i-profile.css` | what opens under a stat, the career charts, Compare, the wide team table and the home page's cards |
| `03j-notes.css` | the sections beside the page, the stat search, one game, the splits, on and off the floor, the ranks and bars on a team |
| `04-body.html` | the end of the style, the shell (nav, search, the views' mount points, the footer), the script tags |
| `05a-page.js` | the page's script up to the sidebar (with 1.3.0's play context and 1.4.0's coach links) |
| `05c-predictions.js` | the Predictions tab (`#predictions`) |
| `05d-ratings.js` | the player ratings page (`#ratings`, where the Leaders tab opens) and the card's breakdown |
| `05e-accuracy.js` | the Predictions tab's "How accurate?" charts (`#predictions/accuracy`) |
| `05f-why.js` | why the player rating matters (`#ratings/why`) |
| `05g-seasons.js` | Savant value (`#savant-value`, once `#best-seasons` and `#top-20`; `/position` counts it against his own position) and the All-Savant teams with a Player of the Year (`#all-savant`, for part of Dec 29, 2026 `#all-americans`), all worked out in `public/savant-cbb.js` |
| `05h-lists.js` | the tabs (`TABS`: every tab, the tabs inside it, each one's question, and `MOVED` for old addresses) and what the lists share: the menus (position, class, conference, and starters or bench from `scripts/lib/cbb-roles.mjs`), a player's row and his place on each list, the sheet on how they differ; and `tuck`, which puts a card's small print behind an i on every page but Predictions |
| `05i-teams.js` | the Teams tab: every team number (`TC`), and the tab and group of columns that show it (`TV`) |
| `05j-next.js` | March odds, Best games, NBA chances, a player's What's next tab, where a team's rating comes from, old-team twins and home court. Its files are `public/cbb/next/`, written by `research/cbb-next/pack.py` |
| `05k-stakes.js` | Wins needed, Big games, Risers (freshmen, most improved, shooters), the portal class, the real three-point card and the roster builder (a team's Next season tab). Same folder of files |
| `05m-explain.js` | what a stat is, under any row or tile that is tapped (`exRow`, `kpiName`) |
| `05n-career.js` | the charts on a player's Career tab |
| `05o-compare.js` | Compare: any two player seasons, one man's own two included |
| `05p-back.js` | back to where you were: the trail of pages, the pill at the top, what each page puts back |
| `05q-statpick.js` | the stat menu you can type in, on Stat leaderboard |
| `05r-games.js` | one game against his usual, the splits, and the on and off the floor card |
| `05s-teampick.js` | a team menu you can type in (Is my lead safe?) |
| `05t-night.js` | one player's one game on its own page, and his accolades card |
| `05v-past.js` | a finished season: a team's How they finished card (`public/cbb/finish/`), and the Accolades lists: real awards (`awards.json.gz`), stat titles (`titles.json.gz`), ours (`accolades.json.gz`) |
| `05b-page.js` | the rest of the script |
| `06-tail.html` | the closing tags |

The *(theme)* rows live in `tools/themes/` (its README), shared with College Basketball Coaching Savant, and are
listed in `ORDER` as `theme:<path>`. They were cut from this page's own files on Nov 6, 2026 without changing a
byte of the published page, so changing one changes both pages: run both assemblers.

**History (Nov 6, 2026).** The old assembler built the CSS by filtering the design prototype and cutting an excerpt
out of the live `public/basketball-savant.html`, so an edit to Basketball Savant's page could change this page.
1.3.0 and 1.4.0 were then edited straight into the published page, and running the old assembler would have dropped
them (it was 82,973 bytes against the published 116,962). The files here were cut from the published page, so the
assembler now reproduces it exactly and depends on nothing outside this folder. The prototype filtering is in git
history (`tools/savant-cbb/page-src/assemble.py` before Nov 6, 2026) if it is ever needed again.

## The rule

**Edit the files here, then run the assembler. Never edit `public/college-basketball-savant.html` directly.**

    python3 tools/savant-cbb/assemble.py        # writes public/college-basketball-savant.html

The page is these files concatenated in the order `assemble.py` lists (`ORDER`), byte for byte, nothing added.
`npm run check:page-src` (first in `npm run check:savant`) runs the assembler to a temp file and fails if the
published page differs from it by a single byte, or if this folder holds a file the assembler does not read.
If the published page has to be fixed in a hurry, make the same change here in the same commit.
