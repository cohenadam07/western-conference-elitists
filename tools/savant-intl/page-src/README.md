# International Savant: page source

| file | what |
|---|---|
| `00a-head.html` | doctype to the font link (title, description, canonical, icons) |
| *(theme)* `intl/fonts.html` | Inter Tight 800, IBM Plex Sans and Plex Mono from Google Fonts |
| `00b-head.html` | the opening `<style>` |
| *(theme)* `intl/tokens.css` | the tokens (same names as every other theme), on the dark ground |
| *(theme)* `shared/base.css` | base rules |
| *(theme)* `intl/chrome.css` | the frame: top bar, hero, the ball, the league picker, country chips, section titles, footer |
| `02-page.css` | views: controls, identity, percentile bars, tables, court, charts, roster strip, lineups, phone rules |
| `04-body.html` | the end of the style, the shell (site ribbon, top bar, search panel, view mount, footer), `<script>` |
| `05a-core.js` | data loading, the one percentile function, formats, the colour scale, md5 (careers shard), URL state, search |
| `05b-front.js` | the front: hero and ball, league picker, countries, search, this week's leaders and top teams |
| `05c-player.js` | the player card: header, career ribbon, controls, percentile groups, shot chart, splits, game log, career, comps, explainers |
| `05d-lists.js` | players directory, teams table, team page (roster, shot chart, lineups, pairs, With/Without, results), leaderboards, country view |
| `05e-boot.js` | router, events, boot |
| `06-tail.html` | the closing tags |

## The rule

**Edit the files here (or `tools/themes/intl/`), then run the assembler. Never edit `public/international-savant.html`.**

    python3 tools/savant-intl/assemble.py        # writes public/international-savant.html

`npm run check:page-src` fails if the published page differs from the assembler's output by one byte, or if this
folder holds a file the assembler does not read. `npm run check:themes` holds `tools/themes/intl/` to the other
themes' token names.

## Leagues are data

The script never names a league, a league key or a season. Leagues, seasons, pools, PIR labels, phases, start
years and countries all come from `/intl/index.json`; a new registry entry appears in the picker with no change
here. Two rules are still written in the page and should move into `index.json` when the pipeline carries them:
the three-point line by season (`threeLine`, FIBA's 6.75 m / 6.60 m from 2010-11, 6.25 m before) and the default
credit line in `04-body.html` (replaced at load by `index.json` `credit` when that field exists).

## Data on the page

- Data loads with `fetch('/intl/<path>.json')`; Vercel answers from `<path>.json.gz` (vercel.json). The human gate
  (`/wce-human.js`) is added at build by `scripts/lib/seo-build.mjs`, as for the other Savant pages.
- Percentiles: the stored `pc.pos`, `pc.raw`, `pc.all`, `pc.age` where the file has them; otherwise (garbage time in,
  or raw values in the all-positions or age pool) `pctile()` in `05a-core.js`: share below plus half the ties,
  x100, rounded half to even like the pipeline, flipped for lower-is-better, over the pool's qualified players
  (all positions when the bucket is widened or missing). An age pool under 20 shows as such, never as a number.
- Per-possession values show per 75 (default), per 100 or per 40 minutes (value x poss / min x 40). Percentiles
  compare per-possession rates in every unit.
- Null is never zero: "not tracked before <season>" (`tracked[key] = false`), "not published for <season> yet"
  (no player has a value), "no attempts", "low sample", "not ranked".
- Under-18s: no headshot ever (initials badge), `noindex` on their card, ages only ("age on Feb 1").
- A headshot that fails becomes the initials badge in a colour derived from the team code; no broken image.

## Contrast (measured Dec 2, 2026)

Token pairs (WCAG 2.1 contrast ratio):

| text | on | ratio |
|---|---|---|
| text `#F5F3EE` | ground `#070F17` | 17.38 |
| muted `#B4B9C0` | ground | 9.77 |
| faint `#9198A2` | ground | 6.62 |
| text | surface `#0C1722` | 16.31 |
| muted | surface | 9.16 |
| faint | surface | 6.21 |
| text | active `#17242F` | 14.24 |
| muted | active | 8.00 |
| faint | active | 5.43 |
| text | track `#1C2833` (on-bar numbers outside short fills) | 13.52 |
| ground ink | cream button `#F4EEE2` | 16.68 |
| ground ink | pressed segment (text colour) | 17.38 |
| ground ink | context bars, gold `#C2A263` | 7.93 |
| gold rule / gold | ground | 7.93 |
| ground ink | scale low `#4F86D6` | 5.24 |
| ground ink | scale mid `#7D838C` | 5.04 |
| ground ink | scale high `#E8604A` | 5.69 |
| ground ink | worst point of the whole scale (65th) | 4.95 |
| light ink | team initials badges (darkened until 4.6 or more) | 4.69 lowest seen |

The spec's starting stops (`#3A78C9`, `#6B7079`, `#E0533F`) sit at a luminance of 0.16 to 0.18, where neither
light nor dark ink reaches 4.5:1, so the scale moved to lighter stops and every on-bar number takes dark ink
(`inkOn()` picks the better of the two inks by measured contrast). An in-browser scan of every text node on the
front, a player card, teams, a team page, leaders, a country and players found no pair under 4.5:1.
