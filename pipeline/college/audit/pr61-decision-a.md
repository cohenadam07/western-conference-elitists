# PR #61 (lineup repair): Adam's decisions on round 2, and the checks after them — Dec 3 2026

Follows `pr61-round2-review.md`. Adam's decisions (Dec 3):

- **A.** Repaired sides must pass the same 90% clean-play check as every other side; box fit can't let a game in.
- **B.** Box fit keeps choosing among the allowed changes; logged as a known limit.
- **C.** The 11 games PR #61's per-side lineups add (no repair) come in; their live-play placements are logged as a
  known limit, counted league-wide.
- **D.** The stray-play fix in the lineup engine is a later change of its own, not this PR.

## A, as built (0554aef3a7)

Every lineup gate now reads a game's figures from before the repair: `rebuild_game` keeps them in the game's gate
record (`before_repair`: minutes off, five, clean; and `sides[t]["off_before"]`), and
`season.unrepaired()`, `legacy_ok`, `side_flags` and `lineup_ok_before_audit` read those. A repaired side is held to
`five >= 0.9`, `clean >= 0.9` and at most 2 men more than a minute off the box, before the repair, like every side.
The repair's exemption (at most 1 man off after it) is gone. The repair never changes five or clean, only which
minutes the men get; it now only refines the lineups of games that qualify on their own. The credit check still runs
on the lineups that are published.

## The checks (same Mac ESPN cache for main and the PR; main 2026-27 rebuilt with main's code from it)

| | 2024-25 | 2025-26 | 2026-27 |
|---|---|---|---|
| D1 games in on/off, main → PR | 4,871 → 4,871 | 5,570 → 5,574 | 1,362 → 1,369 |
| gained by the repair / by per-side lineups (no repair) / lost | 0 / 0 / 0 | 0 / 4 / 0 | 0 / 7 / 0 |
| repaired games (all D1 games) / of them in on/off | 12 / 7 | 25 / 12 | 9 / 1 |
| games in on/off whose credited lineups change (by the repair) | 7 (7) | 16 (10) | 3 (1) |
| the repair's changes: real / against ESPN's log / in live play | 11 / 0 / 0 | 23 / 0 / 0 | 8 / 0 / 0 |
| the repair's change list | identical to round 2 | identical | identical |
| demoted by the credit check | 2 (as main) | 16 (as main) | 1 (as main) |
| `audit_onoff.py tables` | 0 failures | 0 | 0 |
| `audit_onoff.py games --n 200` | 200 | 199 (main's code: 199) | 200 |
| publish gate (`build.py --merge`, `audit_onoff.py gate`) | PASS, 0 of 15,198 values off | PASS, 0 of 14,958 | PASS, 0 of 15,060 |
| dead-ball classification (window.py, classify3.py) | identical to main | identical | identical |
| Rotation Map games failing the credit check | 0 | 0 | 0 |
| determinism (`determinism.py`, two builds one after the other) | in the cloud, below | in the cloud, below | PASS: 8,032 published files identical (453 s) |

Under A the repair adds no game: the 14 that came in through the exemption stay out, and so does Creighton 2025-26
(the repair had brought it within the 2-men-off bar; the bar now reads the minutes before the repair). The tables were
built twice (the first build's merge step ran out of disk); the second build's season summaries and the repair's
change lists were identical to the first's.

### Movers (players with 150+ possessions, on/off per 100)

2024-25: 12 move (median 0.30, max 1.45). 2025-26: 107 (median 0.88, max 4.13). 2026-27: 110 (median 4.10, max
43.6). Unchanged: Flagg and Broome 2024-25, Boozer, Dybantsa and Smith 2025-26, Elyzee 2026-27 and all of UAB.

The ten biggest are all 2026-27, all from the per-side games (decision C), none from the repair:

| player | on/off main → PR | the game | |
|---|---|---|---|
| Chansey Willis Jr., Kent St | +70.8 → +27.2 | Kent St at Louisiana Tech, Nov 2 (401911000) | per-side lineups, no repair |
| Jamal Sumlin, Kent St | −3.5 → +13.4 | the same | |
| DeAndre Craig Jr., Purdue Fort Wayne | −12.3 → +1.4 | PFW at Eastern Illinois, Nov 15 (401926068) | |
| Jalen Calloway, Eastern Illinois | +13.3 → +26.0 | the same | |
| Jotham Nweke, Old Dominion | +1.0 → −10.9 | Longwood at ODU, Nov 14 (401922046) | |
| Landon Vanderwarker, Kent St | +27.7 → +16.8 | Kent St at Louisiana Tech | |
| Matthieu Biembongo, Western Illinois | +10.8 → +21.6 | Albany at Western Illinois, Nov 20 (401919826) | |
| Jaylen Fenner, Louisiana Tech | +21.7 → +32.1 | Kent St at Louisiana Tech | |
| Tamaje Izuagbe, Purdue Fort Wayne | +16.8 → +6.7 | PFW at Eastern Illinois | |
| Daniel Ntambwe, Eastern Illinois | +27.5 → +18.0 | the same | |

Kent St at Louisiana Tech (401911000) is one of the three games 1.5.1 listed as contradictory. It comes in now
because one side's log passes on its own, which is what per-side lineups do.

## B: known limit

Box fit still decides which of the allowed changes the repair makes, not only ties: a move must improve the fit to
the box minutes by 30 s to be tried, the best one wins, and a side's repair is kept only if it ends with at most 1 man
more than a minute off. Every change is still one the play-by-play allows (never against ESPN's substitution log, in
a dead ball). Under A it no longer decides which games count.

## C: known limit, counted league-wide

Live-play placements in every published lineup (lineup_ok D1 games, both sides), PR #61's code. "Live" is
`rebuild._dead_ball` false at the play where the five changes: between a shot and its rebound, a steal and its
turnover, after a made basket with the clock running (except in the last minute of the second half), or just before
a live rebound, steal or block.

| | changes | in live play | at the incoming man's own play | other | main's code |
|---|---|---|---|---|---|
| 2026-27 | 67,774 | 213 (0.31%) | 140 | 73 | 209 of 67,410 |
| 2025-26 | 256,561 | 721 (0.28%) | 433 | 288 | 723 of 256,352 |
| 2024-25, the 1,541 games with ESPN's substitution log | 67,469 | 164 (0.24%) | | | |
| 2024-25, the 3,330 games without it (CBBD's on-floor data) | 140,627 | 35,976 (26%) | | | |
| 2024-25, all | 208,096 | 36,140 | 4,458 | 31,682 | 36,142 of 208,094 |

"At the incoming man's own play" is the engine putting a man on at his first act (a foul on him, his shot) when ESPN
logged his entry late or not at all; main's engine does it everywhere. Of these, the 11 per-side games contribute 5
(round 2). ESPN logged no substitutions before mid-February 2025; those games' lineups come from CBBD's on-floor data,
which names who was on for each play, not when a substitution happened, so a quarter of their changes fall between
plays the ball was live for. That is the source, the same under main's code.

A cruder check, the last row of ESPN's log for each man up to the end of the change's block, flags 0.57% of changes in
2025-26 and 2026-27 under both codes (1,457 and 392 under the PR's, 1,455 and 383 under main's). They were not examined
one by one; the PR adds none that main's code does not have in the same proportion.

## D: not changed here

A correction can only begin at a dead ball, so a stray-row error runs on until the next one. The fix belongs in the
engine (a play by a man the log has out, logged right after his exit or a bench technical, should not put him back on)
and gets its own change and audit.

## How to reproduce

season.py for the three seasons (PYTHONHASHSEED=0); `audit_onoff.py tables|games --n 200|gate`; `determinism.py
2026-27 --seeds 1 2`; the live-play counts with an instrumented copy of rebuild.py that also returns its fives and
plays (the same one round 2 used).
