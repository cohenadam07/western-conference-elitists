# The "why you should care" icon

A small mark beside every number WCE works out itself. Tap it and a card says, to someone who has never heard of the stat, why it
is worth their time, how to read it, what our own test showed, and what it can't tell them.

| Piece | Where |
|---|---|
| The icon, the card and every word on it | `public/wce-why.js` |
| Where each number on a card comes from | `tools/why/sources.mjs` |
| Stats that aren't ours, so get no icon | `tools/why/not-ours.json` |
| The check | `npm run check:why` |
| Evidence that wasn't in the repo before | `research/why-care/` |

## Adding a stat

1. Put `<wce-why k="nba.newstat"></wce-why>` beside its name. The rows on NBA, NFL and CBB player cards already do this for every
   stat: one with no entry shows nothing.
2. Add its key to an entry in `public/wce-why.js`, or write a new one.
3. Put each number you use in `tools/why/sources.mjs`.
4. If the stat isn't ours, add it to `tools/why/not-ours.json` instead. `check:why` fails until you do one or the other.

**The Lab** needs nothing for a stat its Savant page already has: `src/lab/why.js` sends each Lab stat to the same card. A stat only
the Lab lists goes in an entry or in the `lab` part of `not-ours.json`, and `npm run check:lab` fails until it does. That suite is not
in the automatic checks, so run it after adding a Lab stat.

A new page loads `/wce-why.js`. The icon takes the page's own colours and type, stays on the line with the last word of the name, and
needs nothing else unless names are cut off with dots: then add `.rl .name:has(wce-why[on]){white-space:normal;overflow:visible}`. A page
whose colours don't suit can set `--why-mark` (the bulb) or `--why-main` (our bars). Add the page to `PAGES` in `tools/why/check.mjs`.

## Writing a card

- **The question first.** "Is this hot start real?", not "Bayesian stabilization".
- **Then the answer, in one bold line** (`tldr`, 110 characters or less): someone who reads nothing else should leave with it. It
  answers the question with what the number says ("Above zero, yes: ..."), claims nothing the test below it doesn't show, and the
  text under it doesn't start by saying it again. An "i" that opens a note gets the same bold first line.
- **Say which kind it is.** *Looks ahead* only if it was tested on games it had not seen and helped. *Looks back* is a fair account of
  what happened. *Context* is how hard the job was. *Style* is how much a man does something, not how well. A stat nobody tested
  says so. If "games it had not seen" isn't how it was tested, say how in the entry's `test`.
- **Mind who is on the page.** UFC Savant has women's divisions, so its cards say "the fighter".
- **Show the test** as bars when there is something to compare it with, including when ours lost.
- **Say what it can't do.** Every card has that line.
- Never "beats Vegas", never "beats" another site's rating. No em dashes. A row has to make sense on a phone.

## Where it is

The look is a light bulb (Adam's pick, Dec 28 2026).

- **Done:** NBA, NFL and CBB Savant (player cards, settle legends, NBA projections, CBB Predictions, All-Savant titles), CFB Savant,
  International Savant, NBA, CBB and NFL Coaching Savant, GM Savant, NBA Draft Savant, UFC Savant; NBA Savant's Teams tab, team
  pages and Lineups tab; the Lab.
- **Next:** NBA Value tab, CBB player ratings, Top 20 and All-Savant pages (each with its own pull request); then the team pages of
  the CBB, NFL and International Savants, whose cards already exist (`cbb.tm_*`, `nfl.tm_*`, `intl.tm_*`) and show in the Lab.
