# The finished seasons against ESPN's latest copy (Dec 3 2026)

Every final of 2024-25 and 2025-26 was requested from ESPN again on Dec 3 2026, 1.1 s apart, about four hours a season.
Each new copy was fingerprinted (`copies.py`) against the Mac's copy that the 1.6.0 tables were built from. The
differing games are in `espn-refetch-finished-seasons.json`, with both fingerprints and what changed. It holds no raw
ESPN data. Nothing has been rebuilt from these copies yet (Adam, Dec 3: "Don't rebuild yet; stop and show me").

## Classes

- **(a)** changes something we compute or publish by player. That covers a box stat, who played or started, a team
  total, a play, the header score or flags, the betting line, an athlete id, or a listed position. A listed position
  counts because ESPN's listing feeds `positions.py` (0.2 of the score, and the size rule needs a listed F/PF/C), and
  the position sets each player's percentile pool (Adam, Dec 3).
- **(b)** metadata only: names, jerseys, venue, attendance, officials, team names and colours. A new spelling of a
  name shows on the page, so it is taken on the next build. It does not count toward a rebuild.

| | 2024-25 | 2025-26 |
|---|---|---|
| finals asked again | 6,292 | 6,300 |
| identical | 5,408 | 5,250 |
| differ | 884 | 1,050 |
| (a) | 417 | 483 |
| of them, a listed position only | 405 | 430 |
| of them, anything else | 12 | 53 |
| (b) metadata only | 467 | 567 |

What (b) holds: names in 406 and 501 games (27 and 43 players, e.g. John-Paul Ricks → JP Ricks, Amal → Amaël
L'Etang), venue in 115 and 107, officials in 69 and 74, team names or colours in 3 and 7.

## The (a) games other than positions, and the on/off impact

All 65 were rebuilt from both copies with the build's own per-game step (`season._one`, PYTHONHASHSEED=0). The gates
match, and every published man's row matches field for field: possessions, on-court points, minutes and box. None of
these changes moves on/off, or any stat.

| | games | what |
|---|---|---|
| Trayvon Barbary, Bethune-Cookman | 12 and 32 | ESPN moved him back to 5108849, his 2022-23 id, in every game. Our copies have 5265246. A rebuild from today's copies joins his three seasons under one id, with no merge on our side. |
| Marcus Vaughn → Vaughns, LSU | 0 and 16 | new id (5331717 → 5289378), DNP in all 16 games: no row |
| non-D1 opponents | 0 and 5 | an id filled where ESPN had deleted the athlete (3), or a new id (2). These sides are not published. |

## Positions

| | 2024-25 | 2025-26 |
|---|---|---|
| players listed differently in some game | 114 | 128 |
| whose season listing changes (the last listing of the season, `ids.json` "pos") | 8 | 9 |
| who change percentile pool | 0 | 2 |

The pools were recomputed from today's copies with the full build's fixed scales and cuts (`positions/report.json`,
then `carry_over`), once with the old listings and once with the new, so only the listing differs between the two runs.
The recompute reproduces the published bucket for 98.7% and 98.8% of players. Both pool moves are in 2025-26:

- Perry Smith Jr., Kennesaw State (5107296), listed C → F: Big → Wing, 475 possessions (qualified)
- Handy Toussaint III, Bradley (5313823), listed F → G: Big → Wing, 14 possessions

## What a rebuild from today's copies would change

- One player's three seasons joined under one id (Barbary).
- Two pool moves in 2025-26, one of them qualified.
- About 70 player names re-spelled.
- On/off, RAPM, lineups, box stats and team totals stay the same.

## How to reproduce

`measure.py`, `detail.py`, `onoff_games.py` and `pools.py` sit beside the copies, private, in
`~/Basketball-Savant/espn-cache/cbb-refetch-20261203/`. `measure.py` re-requests and
fingerprints. `detail.py` classifies field by field, `onoff_games.py` rebuilds the (a) games from both copies, and
`pools.py` recomputes the buckets. The copies stay on the Mac.
