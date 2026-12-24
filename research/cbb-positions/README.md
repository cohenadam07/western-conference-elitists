# CBB Savant positions: ESPN's listing, split by height

Readers said Caleb Holt (Arizona, 6'5", listed G) is not a wing. The old score (50% box score, 30% height, 20% listing)
made Holt one, mostly for rebounding, and did the same to a third of ESPN's guards. Adam asked for positions from
scratch, tested. The rule is in `pipeline/college/positions.py`:

| ESPN lists him as | Label |
|---|---|
| Guard | 6'5" or shorter Guard, taller Wing |
| Forward | 6'7" or shorter Wing, 6'8" or 6'9" Forward, 6'10" or taller Center |
| Center | Center |

## Tests (December 24, 2026)

"Guard or not" asks only whether the two agree on Guard. "Four groups" asks for the same one of four labels (PG and SG
count as Guard, SF Wing, PF Forward, C Center).

| | NBA Savant's label, 1,252 who got there | Award watch lists, 275 | ESPN's recruiting positions, 4,464 |
|---|---|---|---|
| The old score | 87.0 / none | 94.2 / none | 88.2 / none |
| ESPN's listing alone | 88.5 / 66.1 | 89.5 / 68.0 | 88.3 / 69.6 |
| **Listing and height, guards to 6'5"** | **88.8 / 71.5** | **94.2 / 80.0** | **91.0 / 74.9** |
| Listing and height, guards to 6'6" | 89.9 / 72.5 | 93.5 / 79.3 | 90.0 / 74.0 |
| A stats model trained on the NBA label (held out there) | 92.0 / 77.4 | 94.9 / 83.3 | 91.3 / 76.7 |

Each cell: guard or not / four groups, in percent.

KenPom sorts players by the lineups they appear in. His positions are members only and closed to automated use, so this is his
published 2014 recipe rebuilt on our lineups with our own weights, on the players both methods cover:

| | NBA, 136 held out | Award watch lists, 275 | Recruiting, 537 since 2024-25 |
|---|---|---|---|
| The rebuild | 85.3 / 68.4 | 92.4 / 76.7 | 85.8 / 65.9 |
| **Listing and height, guards to 6'5"** | **91.9 / 73.5** | **94.2 / 80.0** | **90.9 / 73.7** |

- **The model scores higher and was left out.** It needs stats, so a hot month could move a player, the thing readers
  objected to. Year to year it keeps 93% of qualified players in the same group, the old score 90%, this rule all of
  them (ESPN holds one listing and height a player).
- **6'5" or 6'6" is close.** Listed guards of 6'6" are Guards for the NBA 58% of the time (77 players), for scouts 41%
  (252), for the watch lists 43% (14). In four groups 6'5" is 1.0 point worse on the NBA (95% interval -2.4 to +0.3), 0.9
  better with scouts (+0.2 to +1.5) and 0.7 better on the watch lists (not significant).
- **Heights are good enough.** College and NBA listings of the same man differ by 0.1 inch on average (sd 0.6; 76%
  identical). Errors that size would change 6.2% of labels.
- **Short centers are the known miss.** ESPN lists some men who play center as forwards of 6'8" or 6'9" (Flory Bidunga). The
  player who takes his team's opening tips is a Center here for 55% of 292 teams. A rule that made the tallest man on
  the floor a Center got that to 82%, and was worse on the NBA before 2024-25 (72.0 to 71.1) and with scouts (73.9 to
  71.0), so it was left out.

`watchlists.py` repeats the watch-list test from the published files. The other tests need ESPN's recruiting pages,
opening tips and NBA Savant's player-seasons and are described here, not kept as files.

## Lineup spots

The card also shows the share of his minutes at each spot, 1 to 5, from 2024-25. Nobody records spots. `spots` in
`public/savant-cbb.js` puts the five men of each lineup in order by position, height, weight and assist rate and counts
where he lands. On 275 watch-list players the most common spot is the experts' own 70% of the time and within one spot
99% (the KenPom-style order: 68 and 99). Counted a second way in Python, none of 8,231 player-seasons differ. It plays no
part in the label.

## All-Savant seats

Two guards, two wings or forwards, a center. A seat each for a wing and a forward would have put a wing worth 291 on the
2025-26 first team ahead of two forwards worth 375. Against the AP's three All-America teams, 2022-23 to 2025-26 (60 places), the
old labels and seats name 29 of the players, these 28, one seat each 27.

## What moves

`compare.py` prints it for every season and, with `--out`, writes a preview of every CBB file. This season (qualified
players): 1,358 Guards, 656 Wings, 428 Forwards, 345 Centers, from 1,184 Guards, 942 Wings and 661 Bigs. Savant value
keeps 87 to 98 of a season's top 100. About 3.5 of the 15 national All-Savant places a season change hands. One Player of
the Year of 16 changes: 2016-17, from Frank Mason III to Sindarius Thornwell.

Every finished season has to be rebuilt together (the Mac's full build, the `cbb-bundles` branch and CBB Coaching's
fits). `positions.check_labels` stops a build that would mix the old labels with the new.
