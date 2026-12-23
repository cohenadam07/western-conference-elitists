# Loading screens

Every page or feature that makes a reader wait shows the same two things: the WCE meter and a skeleton
of what is coming. Both come from one file, `public/wce-load.js`. Don't build another spinner or write a
bare "Loading…".

**The meter** is a Savant percentile bar. It fills from blue to red as the data arrives, the WCE badge
rides the end of it, and the word above climbs to "Elite" (Two-way, Rotation, Starter, All-Star, Elite on
NBA Savant; Intern to Elite on GM Savant; each sport has its own). **The skeleton** has the shape of the
page underneath, and its grey bars fill with the same number.

The number is real: bytes received out of bytes expected. If the size is not known, the badge runs back and
forth and no percentage is shown. Never show a made-up number.

## Add it to a standalone page

1. In `<head>`, before the page's own scripts, not deferred: `<script src="/wce-load.js"></script>`
2. First load, in the page's markup:
   ```html
   <wce-loading boot for="home" label="Loading every coach since 1946-47" kind="board">Loading…</wce-loading>
   <wce-loading boot cover for="deep" label="Loading NBA Coaching Savant" kind="head tabs bars*2">Loading…</wce-loading>
   ```
   `for="deep"` shows when the address opens something (a player, a tab); `for="home"` shows when it doesn't.
   `cover` hides the page's empty markup until it is ready.
3. Download data with `(window.wceLoad ? wceLoad.fetch : fetch)(url)`. It answers exactly as `fetch` does.
4. If one file leads to another, name them all first, so the bar fills once:
   `wceLoad.plan(['/cbb/index.json', '/cbb/s/*'])`
5. Call `wceLoad.ready()` after the first render, or `wceLoad.fail('What went wrong')` if it can't load.

If the script doesn't arrive, the page must still work: keep the `window.wceLoad ?` test, and the text
inside the tag shows instead.

## Add it to one panel, or a jump inside a page

- A panel: put `<wce-loading size="sm" kind="court" label="Loading his shot chart">Loading…</wce-loading>`
  where the content will go, and replace it when the content is ready.
- A jump (tapping a name): `const off = wceLoad.cover('head tabs bars*2', 'Loading his career')`, then
  `off()` when it is drawn. Nothing shows if it takes under an eighth of a second.

## In the React pages

`import Loading, { loadFetch } from '../components/Loading'`, then
`<Loading kind="rows" label="Loading the standings" />`. Charts in articles use `ChartLoading` in
`src/components/rich/charts/kit.jsx`.

## Skeleton shapes (`kind`)

`head` `title` `tabs` `chips` `bars` `board` `rows` `chart` `court` `tiles` `logos` `five` `cards` `text`
`line`. List them top to bottom. `bars*3` sets three columns, stacked on a phone. Add a shape to `PARTS`
when none fits.

Other attributes: `plain` (skeleton only, when a meter is already showing), `panel` (the tag sits on a card,
not the page's ground), `skin` and `ladder` (normally picked from the page's address, in `PAGES`), `at` (how
far down a cover starts).

## A new page or a new data folder

- Add the page's address to `PAGES` in `public/wce-load.js` with its skin and ladder.
- Add a new data folder to `FOLDERS` in `scripts/lib/load-sizes.mjs`. The build writes the unpacked sizes
  into the published copy; the file in `public/` keeps the placeholder.
- Run `npm run check:loader`. It finds every page that uses the loader by itself.
- Look at it on a slow connection at 390px and 1280px: the bar never goes backwards, nothing scrolls
  sideways, and no meter is left behind.

Not covered on purpose: Flappy Hoops (built in another repo) and the private Control Room page.
