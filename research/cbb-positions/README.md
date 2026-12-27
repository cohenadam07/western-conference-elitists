# CBB Savant positions: ESPN's listing, split by height

Readers said Caleb Holt (Arizona, 6'5", listed G) is not a wing. The old score (50% box score, 30% height, 20% listing)
made Holt one, mostly for rebounding, and did the same to a third of ESPN's guards. Adam asked for positions from
scratch, tested. The rule Adam picked on December 24, 2026 is in `pipeline/college/positions.py`:

| ESPN lists him as | Label |
|---|---|
| Guard | 6'6" or shorter Guard; taller, Guard if he runs the offense, otherwise Wing |
| Forward | 6'4" or shorter Guard; to 6'7" Wing (6'7" and 230 lb or more, Forward); 6'8" or 6'9" Forward (6'8" and under 215 lb, Wing); 6'10" or 6'11" Forward if he shoots threes or runs the offense, otherwise Center; taller Center |
| Center | Center; 6'5" or shorter Guard, and 6'6" or 6'7" Wing if he runs the offense |

Runs the offense is a career assist rate of 18% or more, shoots threes is 20% or more of his career shots, both pulled toward average
by 300 possessions. `pipeline/college/position_fixes.json` holds six players set by hand.

| Guard or not / four groups, percent | NBA, 1,252 | Watch lists, 275 | Recruiting, 4,464 | Draft boards, 192 kept aside |
|---|---|---|---|---|
| The rule before weight and the hand list | 90.9 / 74.8 | 93.5 / 79.3 | 90.2 / 75.1 | 90.1 / 70.3 |
| **The rule before the hand list** | **90.9 / 76.5** | **93.5 / 79.6** | **90.2 / 76.0** | not a clean test |

The sections below are the way there, in order: the first draft (height only), the jumbo guards that sank it, the stats tried, and the
final test.

## The first draft: height only, guards to 6'5"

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

## Jumbo point guards

Adam objected to the height limit: a 6'8" point guard is still a guard. He is right about this rule. It makes a Wing of
every listed guard over the limit, 277 player-seasons since 2009-10 (31 this season) of 6'6" or taller with a 20% assist rate,
Shai Gilgeous-Alexander, Cade Cunningham and Egor Demin among them. Of the 34 who reached the NBA off such a season, 22 are Guards
there. The replacement:

- Listed guard: Guard to 6'6", and at any height if he runs the offense; otherwise Wing.
- Listed forward: Guard to 6'4" (ESPN lists Saben Lee, 6'2", as a forward), Wing to 6'7", Forward to 6'9". At 6'10" or
  6'11" a Forward if threes are 20% or more of his shots or he runs the offense; otherwise Center.
- Listed center: Center, but by height at 6'5" or shorter (ESPN lists Cashmere Wright, 6'0", as a center) and at 6'6" or 6'7" if he
  runs the offense.

"Runs the offense" is career assist rate so far, pulled toward 12% by 300 possessions, at 18% or more. Three-point share is
career too, pulled toward 17.3%. A stat never turns a listed guard into a Wing.

| Guard or not / four groups | NBA, 1,252 | Watch lists, 275 | Recruiting, 4,464 |
|---|---|---|---|
| Height only, guards to 6'5" (first draft) | 88.8 / 71.5 | 94.2 / 80.0 | 91.0 / 74.9 |
| ESPN's guards at any height, old forwards and centers | 88.5 / 71.9 | 89.5 / 75.6 | 88.3 / 72.8 |
| **The replacement, guards to 6'6"** | **90.9 / 74.8** | **93.5 / 79.3** | **90.2 / 75.1** |
| The same with "plays beside a true big" in place of threes | 90.9 / 74.4 | 93.5 / 79.3 | 90.2 / 74.6 |
| Beside a true big, guards to 6'5" | 90.6 / 74.1 | 93.8 / 79.6 | 91.3 / 75.6 |

The beside-a-true-big version against the height-only rule in four groups: NBA +3.0 (95% interval +1.3 to +4.7), watch lists -0.7 (-4.0 to +2.5), recruiting
-0.3 (-1.2 to +0.4). About 40 variants were tried on these same players, so the NBA gain is probably flattered; it
holds in both halves (+2.3 to 2018-19, +3.9 since). Recruiting is worse since 2019-20 (-1.5, -2.8 to -0.1). 6'5" with the same exception scores a little better with scouts,
but keeps 23 of the 62 tall listed guards who are Guards in the NBA; 6'6" keeps 54, height only none. About 0.3% of players change group from one
year to the next (1.0% beside a true big).

### Which stats (December 24, 2026)

27 stats alone, then 38 small combinations and single stats, fitted with players held out, on the NBA label and scouts' positions,
then scored on a new test: 621 former college players who never made the NBA, by the EuroLeague's or EuroCup's own listing
(Guard, Forward, Center). 146 of them are also in the recruiting test, under the scouts' label. Numbers are the chance the stat ranks a random pair the right way (0.50 is a coin flip; under 0.50 it points the
other way).

| Listed guards 6'6" or taller: Guard or not | NBA, 128 | Scouts, 403 | EuroLeague, 45 |
|---|---|---|---|
| Assist rate | 0.63 | 0.58 | 0.52 |
| Share of the team's assists | 0.63 | 0.58 | 0.54 |
| Assists with usage (sum) | 0.60 | 0.51 | 0.48 |
| Nobody on the floor passes more | 0.62 | 0.58 | 0.50 |
| Small guards beside him | 0.48 | 0.43 | 0.46 |
| Unassisted makes (2022-23 on) | 0.37 | 0.43 | 0.38 |
| Offensive rebounding (low is guard) | 0.31 | 0.38 | 0.22 |

| Listed forwards 6'10" or taller: Center or not | NBA, 111 | Scouts, 302 | EuroLeague, 42 |
|---|---|---|---|
| Three-point share (low is center) | 0.23 | 0.29 | 0.20 |
| Offensive rebounding | 0.78 | 0.65 | 0.72 |
| Weight | 0.79 | 0.71 | 0.69 |
| Block rate | 0.69 | 0.60 | 0.70 |
| Beside a true big (low is center) | 0.33 | 0.37 | 0.26 |
| Share of shots at the rim (2022-23 on; 19, 93 and 12 players) | 0.90 | 0.71 | 0.83 |

- **Guards: assist rate stays alone.** Adding offensive rebounds gained 0.2 points (-2.6 to +3.0) and scored the same on the EuroLeague
  group. Assists minus rebounds gained 2.5 (+0.6 to +4.5) but lost there (56% to 58%), and rebounding is what mislabeled Holt.
- **Big men: threes.** Alone they beat "beside a true big" by 7.7 points (+1.7 to +13.1) and got 81% of the EuroLeague group
  right to its 69%. Weight with threes did better still on the first two (+12.3) and only 69% on the third. Rim share needs shot locations, which start in 2022-23.
- In the full rule, on 1,252, 275, 4,464 and 621 players: threes 74.8, 79.3, 75.1 and 81.4; beside a true big 74.4, 79.3, 74.6 and 80.9. Only
  the scouts' gain is clear (+0.5, +0.1 to +0.9). The 20% line and the 6'11" limit were chosen on these same players.

### How sure are we (December 24, 2026)

Adam asked whether this is the best we can do, "100% sure". No. `frozen_rule.py` was committed first, then scored once on players no
test here had used: 192 former college players on NBADraft.net's yearly boards (2010 on), by the first position the board prints.

| 192 unused players | Four groups | Guard or not |
|---|---|---|
| The frozen rule | 70.3 (95% interval 64 to 77) | 90.1 |
| Height only (first draft) | 63.5 | 85.9 |
| Stats model | 68.2 | 90.1 |
| The live site's old labels | three groups only | 87.5 |

- **Experts disagree too.** NBA listing, scouts, watch lists and boards agree with each other on 73 to 81% of shared players. Where three or
  more of them all agree (339 players) the rule is right on 91%.
- **Weight breaks two ties** (`final_rule.py`): a listed forward at 6'8" under 215 lb is a Wing, one at 6'7" and 230 lb or more a Forward.
  NBA 74.8 to 76.5 (+1.8, 95% interval +0.6 to +2.8), recruiting 75.1 to 76.0 (+0.9, +0.3 to +1.5), watch lists 79.3 to 79.6, the boards' 192
  70.3 to 71.9 (-0.5 to +4.2). It was picked after seeing those 192, so 70% stays the honest number. It moves 95 qualified players this season.
  Doing the same at 6'9" helped the 192 and hurt the NBA test, so it is out.
- **Borderline players.** 62 this season: near a cutoff or disputed, and well known. For the 51 with a published label the weight version matches the most
  common one on 31 and any printed one on 37. The sources disagree among themselves on 19 of the 37 with two or more.
- **Hand corrections: only where two sources agree against the rule.** Tested by hiding one source at a time: over 167 such cases the
  corrections match the hidden source 93 times, the rule 64 (the same player can count more than once). With one source against it, the rule
  wins (scouts alone, scored on the NBA: rule 77 of 152, scouts 64). This season that is six players, in
  `pipeline/college/position_fixes.json`. A player on two years' watch lists counts by the newer one (Ian Jackson: SF, then SG).
- **Can't be settled:** forwards of 6'7" to 6'9" between Wing and Forward, and bigs of 6'9" to 6'11" between Forward and Center (Thomas Haugh, Milan Momcilovic,
  Flory Bidunga). Published sources split on them.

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
players): 1,573 Guards, 480 Wings, 482 Forwards, 252 Centers, from 1,184 Guards, 942 Wings and 661 Bigs. Savant value
keeps 84 to 98 of a season's top 100. About 3.8 of the 15 national All-Savant places a season change hands. One Player of
the Year of 16 changes: 2016-17, from Frank Mason III (425.7) to Sindarius Thornwell (424.7). On the preview of all 16 seasons the gate's second
calculation agrees on every label.

Every finished season has to be rebuilt together (the Mac's full build, the `cbb-bundles` branch and CBB Coaching's
fits). `positions.check_labels` stops a build that would mix the old labels with the new.
