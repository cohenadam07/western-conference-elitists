# GM Savant: corrections now possible because NBA Savant has one id per player

Written Nov 29, 2026, for the contract session to ship in its GM release, with a changelog line. Not applied here: the
one-id merge leaves every GM number as it was.

## What merged
NBA Savant gave 74 players one NBA id (`pipeline/basketball/moved_player_ids.json`). GM Savant's `model_data.py` still
writes those players' seasons before 1996-97 under the "br:" id GM uses, so nothing in GM moved: a full rebuild on the
merged code (Nov 29, cloud state of that day) matched 359 of 360 live page files byte for byte; the last differs only in
its timestamp and the weekly repeatability figures, which main on its own also recomputes.

## What is wrong in GM today
GM finds these players by NBA id, but three lookups need their rows before 1996-97, which sit under "br:":
- **ages and games** (`holding.py` AGE, `gm5_detail.py` ROWS): 17 players, 112 player-seasons find no row. Their holds at
  24 or younger are left out (36 windows: Larry Johnson 6, Steve Smith 6, Dee Brown 6, Clarence Weatherspoon 6, Michael
  Smith 4, Glen Rice 4, Isaac Austin 3, Mark Davis 1), and so are their missed games and their age when acquired.
- **draft slots from 1996-97 on**: 69 player-seasons of the joined careers carry no draft slot, so their projections
  treat them as undrafted.
- **in-season projections**: Ron Grandison's on Oct 31, 1997 (10.3, becomes 11.0) used the half-season default.

## The patch
`gm_one_id_corrections.patch` (against `model_data.py` as merged; `git apply --check` passes): rows keep the NBA id, and a
pick is looked up through the moved ids. Run in full on the same inputs; every figure below is the merged code before and
the patch after. All 1,179 changed spell figures are in `gm_one_id_corrections.tsv`.

**Unchanged:** every decision's points, at the time and as it turned out (32,492); the conservation check; the frozen
at-the-time grades. 57 players' cards gain an NBA id (19 decisions' `player_id` in `gm_decisions.json` alone).

| number | spells that change | biggest changes (before -> after) |
|---|---|---|
| GM Value Added (5%) | 10 | Layden NYK -592.8 -> -620.7; Grunfeld NYK -258.6 -> -234.1; Twardzik NOP 312.7 -> 329.1 |
| GM Value Added, at the time | 11 | Layden NYK 121.6 -> -16.2; L. Brown PHI 491.3 -> 356.5; Grunfeld NYK 699.6 -> 816.0; West LAL 5069.9 -> 5125.1 |
| percentile, all GMs | 7 | Layden NYK 43 -> 41; the rest by 1 |
| holding, as it turned out | 216 | Schaffel MIA 349.1 -> 425.1; Gavitt BOS 132.8 -> 190.8; Twardzik NOP 201.0 -> 239.4; Baylor LAC 1379.8 -> 1345.8 |
| value lost to missed games | 41 | Schaffel BRK 368.7 -> 567.9; Ferry WAS 967.7 -> 1120.4; MacKinnon BRK 153.5 -> 260.9 |
| average age acquired | 11 | Bristow DEN 26.8 -> 27.6; Twardzik NOP 26.7 -> 27.2 |
| development | 17 | Layden NYK -1.1 -> -39.6; Dawson HOU 184.5 -> 148.6 |
| titles added | 89 | Riley MIA 0.6637 -> 0.6690; the rest by 0.002 or less |
| blended | 163 | Layden NYK -1274.5 -> -1303.4; Riley MIA 5524.5 -> 5549.8 |

Rank changes: Grunfeld (NYK) passes Ainge (UTA) at 125, and Donovan (NYK) passes Bass (NOP) at 198. The at-the-time board
moves more (Grunfeld NYK 58 -> 53, Layden NYK 102 -> 106). The Holding board changes rank in 100 of 177 rows; its top
ten holds. The titles and blended columns of the Data Room decision table change for thousands of rows, by at most 0.005
titles and 22.7 blended points.

**The ages and games part alone** (draft slots left as they are) changes holding, missed games and age acquired by about
the same amounts, titles by at most 0.0002, and no GM Value Added.

**A correction to an earlier report:** it said draft slots would move 15 trades by up to 186 points (Rice and Bogues, New
York 2001). Those are `rv` trade splits, which no published decision grade reads: the full run moves none of them.

## Changelog line, if useful
"Players whose careers were split at 1996-97 (Ewing, Rice, Larry Johnson, Steve Smith and others) now carry their ages,
games and draft slots through: Holding, missed games and a few GM Value Added figures change; no decision's points do."
