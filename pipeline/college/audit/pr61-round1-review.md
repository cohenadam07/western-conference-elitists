# PR #61 (box-minutes lineup repair), round 1 review — Dec 3 2026

PR #61 rebased onto main e2e46e3f0b (branch `cbb-lineup-repair-rebase`), rebuilt for 2024-25, 2025-26 and
2026-27, and held to the 1.5.1 on/off audit and dead-ball checks. Verdict: **not merged**; reworked (round 2).
The full list of the lineup changes the repair adds in 2026-27 is in `pr61-round1-subs-added-2026-27.md`.

## Rebase

Conflicts in `season.py` and `api/_cbb.js`. Resolved so that a game's lineups pass the old gate (`legacy_ok`) or every
D1 side passes the per-side gate (repairs included) with at most 2 men more than a minute off the box, and either way
the credit check (`rebuild.conservation`); the connector's rotation text keeps 1.5.2's "includes non-D1 games".

## Defect: the repair depends on the hash seed

`_repair` iterates `for x in men: for y in men:` over a set, so when two men are equally likely the pick depends
on PYTHONHASHSEED. One repaired game a season changes with the seed: 401909525 (Marquette at Missouri, 2026-27),
401812316 (2025-26), 401722207 (2024-25). Everything below is with PYTHONHASHSEED=0.

## On/off audit

| season | D1 games in on/off (main → PR) | sum / split / stint failures | demoted | gate on the PR-built files |
|---|---|---|---|---|
| 2024-25 | 4,871 → 4,877 | 0 / 0 / 0 | 2 (same as main) | PASS, 0 of 15,198 published values off |
| 2025-26 | 5,570 → 5,608 | 0 / 0 / 0 | 16 (same) | PASS, 0 of 14,958 |
| 2026-27 | 1,362 → 1,384 | 0 / 0 / 0 | 1 (same) | PASS, 0 of 15,060 |

No game lost. `audit_onoff.py games --n 200`: 200/200, 199/200 (main's code fails the same game), 200/200.
2026-27 compared on one ESPN cache (main's code rebuilt from the Mac's cache): the Mac's and the cloud's copies of
2026-27 differ, and main's own code on the Mac's copy disagrees with the cloud-published on/off for 48 players.

## Dead-ball checks (window.py, classify3.py from the 1.5.1 fix)

2024-25 and 2026-27 identical to main (82 and 85 possessions credited to a man subbed out in the window, all
classified in 1.5.1). 2025-26: 350 → 354. The four new ones (401812316, 401829284, 401804914, 401812360) are the
repair putting back a man ESPN had just logged out during same-clock substitution churn. Same under both hash seeds.

## Lineup changes the repair adds, 2026-27

95 in 28 repaired sides (and 65 removed). Box fit: for the swapped men, median |rebuilt − box| 6.7 → 0.6 minutes;
26 of 28 sides end with nobody more than a minute off.

- 26 last no game time (a flicker at one clock, or at 0:00): artifacts.
- 69 real, 6 of them an existing change moved to another play.
- Against ESPN's own substitution log: 44 with it, **25 against it** (15 sides).
- 45 real changes in D1 games (on/off), 24 in non-D1 games (rotation maps only).

## Independent review of 10 random real changes (seed 61)

The reviewer saw only the claims and ESPN's game summaries. Minutes: box / without the repair / with it.

| # | game, window | change | ESPN | minutes | verdict |
|---|---|---|---|---|---|
| 1 | FIU vs NCF 401928357, 2nd 4:43–3:57 | Hall for Caulker | Caulker never logged out before 3:20, fouls at 3:57; Hall already on from 6:35 | Caulker 26 / 23.5 / 25.2; Hall 7 / 6.4 / 7.0 | **contradicted** |
| 2 | WVU vs Niagara 401921766, 2nd 1:35–1:17 | Dioum for Lorient | "1:35 Aliou Dioum bad pass turnover"; Lorient logged out 7:00, a stray rebound 6:59 | Lorient 24 / 30.7 / 24.8; Dioum 4 / 3.0 / 3.7 | supported |
| 3 | A&M-CC at Louisiana 401925097, 2nd 8:46–8:14 | Michelini-Jackson for Worsham | Worsham logged out 9:33, his 8:48 technical from the bench; M-J shoots the 8:48 free throw | M-J 27 / 25.9 / 26.8; Worsham 13 / 14.3 / 13.5 | supported |
| 4 | Texas A&M vs NKU 401920807, 2nd 2:57–1:29 | Griffen for Mgbako | "2:58 Mgbako subbing out", a stray rebound 2:57; Griffen three at 1:29 | Mgbako 28 / 30.4 / 28.9; Griffen 16 / 14.3 / 15.7 | supported |
| 5 | Mercyhurst vs Penn St Shenango 401919824, 2nd 2:19–0:00 | Faran for Lemelman | "2:41 Lemelman subbing out", a stray rebound 2:38, nothing after | Lemelman 29 / 31.5 / 29.2; Faran 16 / 13.2 / 15.5 | supported |
| 6 | IU Indy vs UT Martin 401921174, 2nd 5:11–5:07 | Heiss for Hagy | Heiss steal 5:11, layup 5:07; Hagy logged out 11:14 | Hagy 14 / 25.0 / 14.5; Heiss 31 / 24.2 / 31.0 | supported |
| 7 | Central Arkansas vs Ecclesia 401917915, 2nd 9:18–8:46 | Newton for Hoerner | Hoerner logged out 10:13 to 6:28; Newton plays at 9:25 and 8:46 | Hoerner 20 / 16.0 / 19.7; Newton 14 / 13.4 / 13.9 | supported |
| 8 | North Florida vs Citadel 401922220, 2nd 4:06–3:16 | Bartelus for Bergantino | Bergantino DNP; his only row is a foul at 4:06 | Bergantino 0 / 1.1 / 0.0; Bartelus 29 / 28.0 / 29.1 | supported |
| 9 | Marquette at Missouri 401909525, 1st 3:48–3:12 | Egbuonu for James | ESPN's 3:48 exit names Fru, already out since 4:37; Clark (in at 4:37) has no row after 4:06; James assists at 2:46 and 2:11 | James 36 / 37.0 / 36.4; Egbuonu 11 / 11.8 / 11.8 | **contradicted** (the hash-seed game) |
| 10 | UCLA vs Delaware 401920905, 2nd 7:52–7:48 | Williams for Philon | the change sits between "7:52 Dinkins misses 25-foot three" and Philon's 7:48 rebound of it; Philon on since 16:53 | Philon 30 / 27.3 / 29.4; Williams 19 / 21.0 / 18.8 | **contradicted** |

The seven that hold up share one shape: the outgoing man has a stat row ESPN recorded after his own "subbing out" row
(or, in #8, a foul on a man who never played), and taking him back off agrees with ESPN's log. The three that don't
remove a man ESPN's log has on the floor, with no stoppage. The sub-log test above agrees with the reviewer on all 10.

**Box minutes are not independent evidence.** In 9 of the 10 games the box minutes equal ESPN's substitution log to
rounding; Marquette's look like its broken log scaled to 200. Fitting them can reproduce the feed's own mistakes.

## Before and after (on/off / luck-adjusted)

Unchanged: Flagg 2024-25 (+9.7 / +6.4), Broome 2024-25 (+10.8 / +16.5), Boozer 2025-26 (+2.5 / +6.6), Dybantsa
2025-26 (+8.3 / +6.8), Smith 2025-26 (−0.2 / +9.9), Elyzee 2026-27 (+14.0 / +30.7) and all 12 UAB players: none of
their teams' games are among those the PR adds or changes. Players with 150+ possessions who move: 2024-25 130
(median 0.9, max 4.2), 2025-26 720 (median 1.1, max 11.4), 2026-27 284 (median 3.8, max 43.6; e.g. Chansey Willis Jr.
+70.8 → +27.2, Tyler Mrus +20.1 → +0.9, each from one added game). The PR also changes the credited lineups of games
already in on/off: 2026-27 5 (3 repaired), 2025-26 34 (28), 2024-25 7 (7).

## Other findings

- Rotation maps (side stints) skip the credit check, so audit-demoted games (Tulane at Akron) return to them.
- Some repaired changes fall in live play (#10) or last no game time.

## Round 2 asked for (Adam, Dec 3)

Determinism (sorted, plus a two-seed byte-identical build in the CBB gate); the repair limited to evidence in the
play-by-play (no change against ESPN's substitution log, none in live play; box fit only breaks ties between allowed
changes); rotation maps respect the credit check; the same report again.
