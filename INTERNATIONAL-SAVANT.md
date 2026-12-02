# International Savant 1.0.0

*Build notes. In progress: the full history is still being pulled; the sections below that depend on it
are filled in by the final build.*

**Not for betting.** Sportradar holds exclusive EuroLeague betting-data rights through 2031.
International Savant data must never feed Edge Lab or any betting feature.

## Deliberate design changes

- **Gold CONTEXT bars.** NBA Savant draws its CONTEXT rows (usage, minutes share, pace, shot diet,
  the league's PIR) in the same blue → red percentile scale as skill rows and relies on the CONTEXT
  label to say "how much, not how good". On the dark ground that reads as a quality judgment at a
  glance, so International Savant draws CONTEXT rows in the brand's gold (`--tend`, `#C2A263`, dark ink
  on it at 7.9:1) instead. Kept on purpose (Adam, Dec 2): colour then means quality only on skill rows.
- **Hero headline "International Savant"** in Inter Tight 800, two lines, from Adam's reference image
  (which read "International Basketball"); the version and the leagues sit in the small line under the
  button.
- **"Latest round" in place of "this week"** on the front: each league's leaders come from its newest
  round (the games sharing the round number of its newest game, in that game's competition), with the
  round's dates, so a league between rounds says when it last played instead of showing an old week.
- **Scale stops moved** from the spec's starting points (#3A78C9, #6B7079, #E0533F, where neither light
  nor dark ink reaches 4.5:1) to #4F86D6, #7D838C, #E8604A; measured contrast is in
  `tools/savant-intl/page-src/README.md`.
