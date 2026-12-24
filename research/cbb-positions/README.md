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

## Under review: jumbo point guards (December 24, 2026)

Adam objected to the height limit: a 6'8" point guard is still a guard. He is right about this rule. It makes a Wing of
every listed guard over the limit, 277 player-seasons since 2009-10 (31 this season) of 6'6" or taller with a 20% assist rate,
Shai Gilgeous-Alexander, Cade Cunningham and Egor Demin among them. Of the 34 who reached the NBA off such a season, 22 are Guards
there. **`positions.py` still holds the height-only rule. Do not ship it.** The replacement waits for his yes:

- Listed guard: Guard to 6'6", and at any height if he runs the offense; otherwise Wing.
- Listed forward: Guard to 6'4" (ESPN lists Saben Lee, 6'2", as a forward), Wing to 6'7", Forward to 6'9". At 6'10" or
  6'11" a Forward if he runs the offense or a true big is on the floor for at least half his minutes; otherwise Center.
- Listed center: Center, but by height at 6'5" or shorter (ESPN lists Cashmere Wright, 6'0", as a center) and at 6'6" or 6'7" if he
  runs the offense.

"Runs the offense" is one stat: career assist rate so far, pulled toward 12% by 300 possessions, at 18% or more. "A true
big" is a listed center, or a bigger listed forward of 6'10" or more, estimated from minutes.

| Guard or not / four groups | NBA, 1,252 | Watch lists, 275 | Recruiting, 4,464 |
|---|---|---|---|
| Height only, guards to 6'5" (in the code now) | 88.8 / 71.5 | 94.2 / 80.0 | 91.0 / 74.9 |
| ESPN's guards at any height, old forwards and centers | 88.5 / 71.9 | 89.5 / 75.6 | 88.3 / 72.8 |
| **The replacement, guards to 6'6"** | **90.9 / 74.4** | **93.5 / 79.3** | **90.2 / 74.6** |
| The replacement, guards to 6'5" | 90.6 / 74.1 | 93.8 / 79.6 | 91.3 / 75.6 |

Against the height-only rule in four groups: NBA +3.0 (95% interval +1.3 to +4.7), watch lists -0.7 (-4.0 to +2.5), recruiting
-0.3 (-1.2 to +0.4). About 40 variants were tried on these same players, so the NBA gain is probably flattered; it
holds in both halves (+2.3 to 2018-19, +3.9 since). Recruiting is worse since 2019-20 (-1.5, -2.8 to -0.1). 6'5" with the same exception scores a little better with scouts,
but keeps 23 of the 62 tall listed guards who are Guards in the NBA; 6'6" keeps 54, height only none. About 1% of players change group from one year to the next.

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
