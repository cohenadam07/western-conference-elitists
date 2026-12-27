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

A new page loads `/wce-why.js` and needs nothing else. The icon takes the page's own colours and type.

## Writing a card

- **The question first.** "Is this hot start real?", not "Bayesian stabilization".
- **Say which kind it is.** *Looks ahead* only if it was tested on games it had not seen and helped. *Looks back* is a fair account of
  what happened. *Context* is how hard the job was. A stat nobody tested says so.
- **Show the test** as bars when there is something to compare it with, including when ours lost.
- **Say what it can't do.** Every card has that line.
- Never "beats Vegas", never "beats" another site's rating. No em dashes. A row has to make sense on a phone.

## Where it is

- **Done:** NBA Savant (player cards, All-Savant title, settle legend, projections), NFL Savant (the same without projections), CBB
  Savant (player cards, headline tiles, settle legend, Predictions).
- **Next:** NBA Value tab, CBB player ratings, Top 20 and All-Savant pages, NBA team and lineup tables, CFB, International, NBA, CBB
  and NFL Coaching, GM, Draft, UFC, and the Lab's column picker.
