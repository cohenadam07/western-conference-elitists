# PR #61 (lineup repair), round 2 review — Dec 3 2026

Branch `cbb-lineup-repair-rebase` (local, not pushed): PR #61 rebased on main e2e46e3f0b (b7039c9d3c), the round-1
report (c416972de3), and round 2: a8b90e5488, 3b9626ae98 and 55b87445a6. Verdict so far: **not merged**; stopped for review.
Every lineup change the repair adds, in all three seasons, is in `pr61-round2-subs-added.md`.

All numbers are from one ESPN cache (the Mac's, Dec 3 2026) for both main and the PR: 2024-25 and 2025-26 main from
the Mac's tables, 2026-27 main rebuilt with main's code from the same cache. (The Mac's and the cloud's copies of
2026-27 differ in 37 games because ESPN revises finals after they end; investigated separately on Dec 3.)

## What round 2 changed

1. **Determinism.** `_repair` walks men in sorted order (it walked a set, so ties went with the hash seed).
   `determinism.py SEASON` builds a season twice from the same inputs under PYTHONHASHSEED 1 and 2 (season.py,
   then build.py --merge into a copy of the committed public/cbb) and compares every published file byte for byte.
   It runs in `cloud_run.sh`'s gate for the season in progress after the on/off gate (a failure publishes nothing)
   and at the end of `full_build.sh`. It caught the round-1 defect (20 files differ for 2026-27 on the round-1 code).
2. **The repair only makes changes the play-by-play allows** (`rebuild._allowed`):
   - at every play of the window, ESPN's substitution log has the man taken off *out* or the man put on *in*, and
     never the reverse (each man's own sub rows, carried across periods, from the box's starters);
   - every change the repair makes or alters, at either end of the window, falls with the ball dead
     (`rebuild._dead_ball`: not between a shot and its rebound, a steal and its turnover, or after a made basket
     with the clock running, except in the last minute of the second half; never just before a live rebound, a
     steal or a block), and puts on nobody the log has out and takes off nobody it has in. Where the five goes
     back to the reconstruction's at the window's end, that change counts as the repair's;
   - box minutes only rank the allowed moves (see open question B).
   A window may start or end at any dead ball inside a stretch, not only at its edges.
3. **Rotation Maps respect the credit check**: a game that fails it (`rebuild.conservation`) has no side in
   `side-stints.json.gz`.

## The checks

| | 2024-25 | 2025-26 | 2026-27 |
|---|---|---|---|
| repaired sides (D1 games) | 12 (12) | 25 (25) | 9 (5) |
| lineup changes added: real / no game time | 11 / 2 | 23 / 2 | 8 / 1 |
| of the real ones moved from a later play | 2 | 9 | 4 |
| **against ESPN's substitution log** | **0** | **0** | **0** |
| **in live play** | **0** | **0** | **0** |
| **dead-ball cases, main → round 2** (window.py) | 82 → 82 | 350 → 350 | 85 → 85 |
| dead-ball classification (classify3.py) | identical to main | identical | identical |
| D1 games in on/off, main → round 2 | 4,871 → 4,874 | 5,570 → 5,582 | 1,362 → 1,373 |
| gained: by the repair / by PR #61 without a repair / lost | 3 / 0 / 0 | 8 / 4 / 0 | 4 / 7 / 0 |
| games already in on/off whose credited lineups change (by the repair) | 7 (7) | 16 (10) | 3 (1) |
| on/off audit, tables: sum / split / stint failures | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 |
| demoted by the credit check | 2 (as main) | 16 (as main) | 1 (as main) |
| `audit_onoff.py games --n 200` | 200 | 199 (main's code: 199) | 200 |
| Rotation Map games failing the credit check | 0 (22 under round 1) | 0 (23) | 0 (2) |
| swapped men, median miss against the box (minutes) | 1.2 → 0.4 | 1.2 → 0.3 | 1.6 → 0.5 |
| determinism | the repair's change list identical under hash seeds 0, 1, 2 | the same | `determinism.py`: PASS, 8,032 published files identical (on 55b87445a6, 565 s on the Mac) |
| publish gate on the round-2 files (`build.py --merge`, `audit_onoff.py gate`) | PASS, 0 of 15,198 values off | PASS, 0 of 14,958 | PASS, 0 of 15,060 |

Against the log and in live play are counted twice: by the engine's own rule, and independently from ESPN's text
(each man's sub rows up to the change's clock; the plays either side of the change). Both give 0. The one change
the log is silent on (2024-25, LSU at Arkansas) lasts no game time. The determinism check builds 2026-27 only (the
gate's season; a 2025-26 build twice over did not fit the Mac's free disk); for the older seasons the repair's
complete change list, the only part round 1 found to depend on the seed, was compared under three seeds instead.
Round 1's four extra dead-ball cases in 2025-26 (the repair putting back a man ESPN had just logged out) are gone.

## Compared with round 1 (2026-27)

Round 1: 95 changes in 28 sides, 69 real, **25 against ESPN's log**, 26 lasting no game time; its reviewer found 7
supported and 3 contradicted. Round 2: 9 changes in 9 sides, 8 real, 0 against the log, 0 in live play.

- The 3 contradicted changes are gone (FIU, Marquette at Missouri, UCLA).
- 3 of the 7 supported ones are still corrected: North Florida exactly as in round 1; Mercyhurst and A&M-Corpus
  Christi from a later dead ball (1:30 instead of 2:19; 8:14 instead of 8:46, which is in live play).
- 4 supported ones are lost, each for a stated reason:
  - **West Virginia** (Lorient, logged out at 7:00 and credited with a stray rebound at 6:59, kept on to the end):
    every move that takes him off needs a change in live play, or puts him back against the log where its
    window ends.
  - **IU Indianapolis** (Hagy, logged out at 11:14, a stray offensive rebound at 11:13): the allowed moves take
    his excess from 11.0 to 5.9 minutes but leave 4 men more than a minute off, so the side's repair is not kept.
  - **Central Arkansas**: 6 men off; the allowed moves shift 30 s and leave 6 off.
  - **Texas A&M**: the allowed moves leave 2 men off, not fewer than before (the side passes the per-side gate
    unrepaired anyway).

A single swap with one partner cannot remove a man the reconstruction keeps on long after ESPN logged him out:
partners change, and every hand-over between them is a change of its own that must fall in a dead ball and
agree with the log. That is the main limit of round 2 (see open question D).

## Independent review: 10 random real changes, three seasons (seed 62)

The reviewer saw only the claims and ESPN's game files (not the code or our tables). Minutes are the box's.
Verdicts: **10 supported, 0 contradicted.**

| # | game, team, stretch | change | what in ESPN decides it | box min (in / out) | verdict |
|---|---|---|---|---|---|
| 1 | Howard at Delaware St 401723719, DSU, 2nd 1:41–0:34 | Robinson for Andrews | Robinson in 5:26, out 0:34; Andrews out 2:22, a stray rebound logged at 2:21, never back | 33 / 24 | supported (ESPN has it from 2:22) |
| 2 | Army at Cornell 401826794, ARMY, 1st 2:36–1:38 | Curry for Bell | Bell out 3:06, a stray rebound at 3:05; Curry on since 7:03 | 35 / 13 | supported (from 3:06) |
| 3 | Chattanooga at South Carolina St 401829278, SCST, 1st 4:34–4:31 | Treadwell for Morrow | Morrow out 4:53, his foul logged after it at 4:52; without the correction Morrow stays on to 3:21, which the log contradicts | 21 / 10 | supported |
| 4 | Utah Valley at Bowling Green 401823422, BGSU, 1st 7:57–5:08 | Campbell for Wol | Wol out 7:58, his foul logged after it; Campbell on throughout | 37 / 13 | supported |
| 5 | Canisius at Duquesne 401813357, CAN, 2nd 1:37–0:00 | Ash for Wilmoth | Wilmoth out 1:52, never back, a stray rebound at 1:47; Ash on since 3:02 | 8 / 15 | supported; the dead ball (a bad-pass turnover with no steal row) cannot be confirmed |
| 6 | Jacksonville St at Liberty 401804865, LIB, 2nd 9:42–8:32 | Decker for Shirer | Shirer did not play (a bench technical at 9:58); Decker on all half | 32 / DNP | supported |
| 7 | Tennessee St at Southern Indiana 401806485, TNST, 2nd 14:48–4:48 | Harper for Lorick | Lorick out 15:55, a bench technical at 14:48 (his 5th foul), never back | 35 / 12 | supported |
| 8 | Drake at Belmont 401851488, DRKE, 1st 1:10–0:00 | Larson for Goodbary | Goodbary out 1:20; ESPN repeats the whole 1:20 free-throw sequence after the sub rows | 36 / 19 | supported |
| 9 | Stonehill at Cal St Bakersfield 401920133, CSUB, 2nd 7:27–7:13 | Iannuzzi for Payne | Payne out 8:06, a stray rebound at 7:49; the change at the 7:27 timeout | 19 / 15 | supported (ESPN is inconsistent about Payne on both sides of the stretch) |
| 10b | A&M-Corpus Christi at Louisiana 401925097, AMCC, 2nd 8:14–7:25 | Wheatfall and Michelini-Jackson for Kent and Worsham | Kent → Wheatfall is ESPN's own 8:14 substitution; Worsham out 9:33, a bench technical at 8:48 (his 5th foul) | 19, 27 / 17, 13 | supported for 8:14–7:25 |

**The first draw's #10 broke the live-play rule, and the rule was tightened.** The repair had put Michelini-Jackson
on for Worsham at 8:46, after a bench technical and its turnover in ESPN's row order, but in game terms between
Michelini-Jackson's missed last free throw and the rebound of it. `_dead_ball` looked only at the play before
the change. Now a change can never fall just before a live rebound, a steal or a block (55b87445a6). That was the
only change in the three seasons placed there; the repair now changes A&M-Corpus Christi at the 8:14 foul (10b),
and every number in this report is from the fixed code.

**Every correction starts late.** In all 10, ESPN's log already had the man coming on in the game and the man
going off out of it, earlier than the correction: the reconstruction had put the outgoing man back on for a stray
row (a rebound or foul logged just after his exit, a bench technical, a repeated free throw), and the correction
can only begin at the first dead ball after that row. A&M-Corpus Christi keeps Worsham on from 8:48 to 8:14,
which ESPN contradicts (see open question D).

## Before and after (on/off / luck-adjusted, per 100)

Unchanged at the published precision: Flagg 2024-25 (+9.7 / +6.4), Broome 2024-25 (+10.8 / +16.5), Boozer 2025-26
(+2.5 / +6.6), Dybantsa 2025-26 (+8.3 / +6.8), Smith 2025-26 (−0.2 / +9.9), Elyzee 2026-27 (+14.0 / +30.7) and all
13 UAB players with an on/off: none of their teams' games is added or changed. (Luck-adjusted values move in the
4th decimal: the league's three-point and free-throw rates include the added games.)

Players with 150+ possessions who move: 2024-25 75 (median 1.0, max 4.2); 2025-26 260 (median 1.0, max 11.6);
2026-27 158 (median 4.1, max 43.6). The 10 biggest movers are all 2026-27, each moved by one or two added games:

| player | on/off main → round 2 | luck-adj. | poss | the game that moved him | why it is in on/off now | his possessions in it, on (margin) / off (margin) |
|---|---|---|---|---|---|---|
| Chansey Willis Jr., Kent St | +70.8 → +27.2 | +65.8 → +20.8 | 280 → 312 | Kent St at Louisiana Tech, Nov 2 | PR #61's per-side lineups, no repair | 71 (−15) / 68 (+5) |
| Tyler Mrus, Citadel | +20.1 → +0.9 | +13.3 → −2.8 | 293 → 342 | Citadel at North Florida, Nov 14 | repair: Bartelus for Bergantino at 4:06 (Bergantino DNP, a stray foul) | 98 (−10) / 49 (+13) |
| Jamal Sumlin, Kent St | −3.5 → +13.4 | +14.3 → +18.0 | 222 → 268 | Kent St at Louisiana Tech | no repair | 89 (+9) / 50 (−19) |
| Mikhail Dulkay, Louisiana | +39.8 → +23.2 | +13.0 → +2.6 | 187 → 193 | A&M-CC at Louisiana, Nov 6 | repair: Worsham off from 8:14 (10b) | 11 (0) / 121 (−7) |
| Kent Jackson, North Florida | +6.0 → +19.8 | +2.9 → +12.2 | 301 → 363 | Citadel at North Florida | repair | 123 (+11) / 24 (−14) |
| DeAndre Craig Jr., Purdue Fort Wayne | −12.3 → +1.4 | +7.0 → +14.0 | 316 → 372 | PFW at Eastern Illinois, Nov 15 | no repair | 118 (+21) / 23 (−9) |
| Bobby Durkin, Minnesota | −5.8 → −18.7 | −7.1 → −16.6 | 283 → 378 | St. Thomas at Minnesota, Nov 6; Oklahoma St at Minnesota, Nov 20 | repair (Groves for Kordel at 14:52; Allmond's entry moved from 5:51 to 6:17) | 111 (+10) / 19 (+4); 94 (−3) / 42 (+18) |
| Jalen Calloway, Eastern Illinois | +13.3 → +26.0 | +14.9 → +20.6 | 172 → 214 | PFW at Eastern Illinois | no repair | 91 (+7) / 50 (−19) |
| Anthony Felesi, Oklahoma St | +4.0 → +16.4 | +10.5 → +14.3 | 342 → 373 | Oklahoma St at Minnesota | repair | 68 (−2) / 68 (−13) |
| Dan Mukuna, A&M-Corpus Christi | −44.9 → −32.6 | −36.1 → −26.3 | 203 → 254 | A&M-CC at Louisiana | repair | 106 (+11) / 26 (−4) |

Every repair-added game above enters on/off through the gate exemption in open question A.

## Open questions for you

**A. The repaired-side gate is a box-minute test.** A side the repair touched passes with at most 1 man more than a
minute off the box and is *exempt* from the check every other side must pass (90% of plays needing no judgment).
Of the 46 repaired sides, 22 are below 90% (6 / 10 / 6) and pass only because of the exemption, after moves as small
as 26 s. 14 of the 15 games the repair adds to on/off come in this way (the 15th, Creighton 2025-26, because the
repair brings the game within main's own 2-men-off bar), including North Florida (43% of plays needing no judgment).
That is box minutes deciding which games count. Recommendation: hold repaired sides to the same 90% check; the
repair would then add 1 game instead of 15 and otherwise only refine the credited lineups of games that qualify on
their own.

**B. Box fit still decides which allowed changes are made, not only ties.** A move must improve the box fit by 30 s
to be tried, the best one wins, and a side's repair is kept only if it ends with at most 1 man off. Read strictly,
"box fit may only break ties" means making every change the log supports whatever the box says. That is not a
repair any more: it is a change to how the lineup engine reads the log (where two men are equally likely, follow
the log), for every game, with its own audit. I have not done it; say if you want it tried.

**C. PR #61's per-side lineups move games without any repair.** 11 games enter on/off with no repair (0 / 4 / 7)
because the per-side reconstruction differs from main's. In those 11 games it adds 8 changes main does not have
(0 against the log, **5 in live play**: entries placed at a man's own first act, a foul on him or his shot, which
main's engine does everywhere) and drops 46 of main's (31 in live play, 1 against the log). Round 2's rules apply to
the repair only; the dead-ball audit over every game is identical to main's.

**D. A correction may only begin at a dead ball, even where ESPN records no substitution at all.** The changes
the repair makes are mostly not substitutions: they end a stretch where the reconstruction put a man ESPN had
logged out back on for a stray row. Under the live-play rule that end must fall at a dead ball, so the error runs
on until the next one (A&M-Corpus Christi: Worsham wrongly on 8:48–8:14; West Virginia: not correctable at all).
The clean fix is in the engine, not the repair: a play credited to a man the log has out, logged right after his
exit or a technical called on the bench, should not put him back on. That would change lineups in every game and
needs its own audit; I have not done it.

## How to reproduce

`determinism.py 2026-27`; season.py for the three seasons with PYTHONHASHSEED=0; `audit_onoff.py tables|games|gate`;
the 1.5.1 dead-ball scripts (window.py, classify3.py) on an instrumented copy of rebuild.py that only also returns its
fives and the plays each possession is credited from (checked identical to rebuild.py on 60 games, repaired ones
included).
