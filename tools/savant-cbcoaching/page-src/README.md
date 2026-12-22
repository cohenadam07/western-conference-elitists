# College Basketball Coaching Savant: page source

**In the college theme (Nov 6, 2026).** The page reads College Basketball Savant's look from `tools/themes/`
(listed in `ORDER` as `theme:<path>`): its fonts, tokens, base rules, framed sheet with the collapsible sidebar,
the frame's phone rules, and `shared/coaching-skin.css`, which paints this page's components in the theme. The
site ribbon (`wce-nav`) sits above the frame; the old tab bar and its two cross-links are gone (the sidebar holds
Coaches, Leaders and The tree; the footer credits College Basketball Savant).

| file | what |
|---|---|
| `01a-head.html` | doctype to the font link |
| `01b-style.html` | the opening `<style>` and the note on how the CSS is layered |
| `01c-coaching.css` | the coach-page components: NBA Coaching Savant's CSS, less its own tokens, masthead and search box (the frame has those), then what only the college page has |
| `01d-body.html` | the ribbon, the frame (brand, sidebar, top bar with search), the views' mount points, the footer, and the script's first lines (`$`, which `shared/sidebar.js` needs) |
| `02-core.js` | the formats, `TABS`, `ROWS` (which stats each card holds), `QUESTIONS` (the front page's pills), addresses, the school logo that stands for the coach |
| `03-coach.js` | the coach page: `TAB_BODY` says what each of the nine tabs draws |
| `04-season.js`, `06-tree.js` | the Rotation Map and its cards; the coaching tree |
| `07-college.js` | the front page's board (`renderBoard`, from `cbcs/board.json`), the coach's identity card, Leaders, and the college-only sections (roster building, the NCAA Tournament, resources, similar players) |
| `09-tail.html` | starts the page |

Every value prints with its unit: `fmt(stat, v)` and `valHTML(stat, v)` (02-core.js, 03-coach.js) read the stat's
`u` from the registry (`pipeline/college/coaching/config.py`, `U`).

**Version 1.1 (Dec 2026).** The page follows NBA Coaching Savant 1.1: a front page that ranks this season's coaches on one
question, and a coach page in tabs. "Every number" draws every stat by group, so a new stat shows up there without a page
change. Addresses: `#q=<stat>[&now][&flip][&conf=<conference>]`, `#leaders`, `#c=<id>[&season=][&tab=]`, `#tree[=<id>]`.

## The rule

**Edit the files here, then run the assembler. Never edit `public/college-basketball-coaching-savant.html` directly.**

    python3 tools/savant-cbcoaching/assemble.py        # writes public/college-basketball-coaching-savant.html

The page is these files concatenated in the order `assemble.py` lists (`ORDER`), byte for byte, nothing added.
`npm run check:page-src` (first in `npm run check:savant`) runs the assembler to a temp file and fails if the
published page differs from it by a single byte, or if this folder holds a file the assembler does not read.
If the published page has to be fixed in a hurry, make the same change here in the same commit.
