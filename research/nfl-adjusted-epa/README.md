# NFL adjusted EPA: research (December 22, 2026)

A mixed (ridge) model that splits each play's EPA between the player and everything around him.
The production version is `pipeline/football/adjepa/`; this is how it was arrived at. Scripts use a scratch folder, `/tmp/w`, with `raw/` (nflverse
releases as in `pipeline/football/fetch.sh`, participation and play-by-play as parquet) and `src/` (these files).

## What is in the number
Quarterbacks: `qb_epa` per dropback. Backs: `epa` per designed run. Regular season, 2013 on.
Removed: defense faced (team-season, play-caller, the eleven on the field, coverage, rushers, box), situation (down, distance,
field, score, clock, tempo, formation, personnel), weather, play design (play-action, screen, RPO, motion, trick), the
receivers and the five linemen on the field, and for backs the quarterback. Each part is centred on the season average, so
plain EPA plus the parts equals adjusted EPA exactly.
Not removed: play-caller and leftover team effect (cannot be split from the quarterback), pressure, time to throw, depth, YAC.
Dropped for no measurable effect: rest, travel, body clock, stadium, referee, tired defense, quarterback on the injury report.

## Order
`frame 2006 2026`, build the pass table, `pass2`, `talent`, `runrec run|rec`, `vcbg` (variance components), `recrate` (receivers rated without
their quarterback), `olrate` (linemen rated on pressure), `pass4`, `regram`, `drop` + `score` (hold-out factor tests),
`walk` + `ev` (year-to-year tests), `snaptest`, `final`, `xval`.

## Results
- Hold-out, 185,261 dropbacks, 2018-2026, R2 lost without each part (points of %): down/distance/field .265 (t 7.0), defense .098
  (5.3), weather .022 (3.7), receivers .017 (2.4), play design .014 (2.7), coverage/blitz .013 (2.1), score/clock .012 (3.5),
  box .009 (2.2), line .002 (0.3). Full model R2 1.0%.
- Next year's plain EPA, plain vs adjusted: QBs 200+ dropbacks .403 vs .403 (264 pairs); QBs who moved, 100+ dropbacks, .22 vs .28 (66);
  backs 100+ carries .187 vs .158 (300); backs who moved -.03 vs .09 (56). Mover groups are small and not conclusive.
- Receivers (EPA per target): adjusting made it worse (.294 vs .241; movers .130 vs .034). Not used.
- In season there is no participation file, so lineups come from snap shares: on 2025 that gives r = .9995, largest change .007.
- Luck: replacing drops and interception-worthy throws with their averages helped slightly (year to year .431 to .480, 102 pairs, 2022 on);
  replacing YAC with expected YAC hurt (.432 to .409, 517 pairs).
- College (sportsdataverse, 2016-2026): defense plus situation .337 to .359, transfers .252 to .316 (118); removing the team as well
  hurt (.261), because there are no lineups to separate a quarterback from his teammates.

## Traps
- Before 2023 the coverage label is blank on sacks and scrambles, so using it leaks the result. It is used from 2023 only.
- A receiver's past EPA per target carries his quarterback. Use `recrate`, or a passer is docked for his own work.
- Live 2026 plain EPA matches the site exactly. Past seasons on the site were built on older nflverse expected points and differ (median .013).

## The line, second try (what production uses)
Linemen rated directly on EPA were worth almost nothing on unseen plays (.002, t 0.3) and the part was about twice too big (slope .55).
Rated on what they do instead, on other games than the one being priced (`zline`, `ztest`, `zrun`), and priced in EPA:
- Dropbacks: rating on pressure, -.42 EPA per standard deviation (t -3.8); hold-out gain .008 (t 2.2).
- Carries: rating on line yards, .35 EPA per standard deviation (t 4.6); hold-out gain .020 (t 3.0) against .010 (t 0.8) for the old block.

## Receivers per route (`route`, `routefit`)
EPA over every dropback on the field, zero when the ball went elsewhere. Next season's plain EPA per route, plain vs adjusted for defense and
quarterback: WR .308 vs .292 (835 pairs), TE .372 vs .368 (366), RB .132 vs .099 (500); receivers who moved .130 vs .099 (179). Not used:
the version on the site leaves the quarterback in (next section).

## Left out (`ratetest`)
Points of R2 lost without: receivers' own past rating .007 (t 2.3, kept); personnel .002 and play-caller .002 (kept, small).

## Stress tests (`stress/`)

Results are in `pipeline/football/adjepa/README.md`. `prepare.py` once (needs 8 GB), then `sim.py` (made-up seasons),
`hold.py` and `levels.py` (unseen plays, scrambled teams, the same man with different help), `real.py` (odd against even games),
`next.py`, `settings.py`, `edge.py` (odd inputs), `design2.py`, `tal2.py` and `lsq.py` (second calculation).

- Trap: when each half-season is predicted from the other half, do not compare a man's games across the two halves. His
  luck in one half sits in the prediction for the other, and good parts come out with the wrong sign. Compare inside a half.
- Backs' teammates rated on EPA: right on average (slope .67), wrong for the same back from game to game (.20 +- .33).
  Rated on line yards: 1.47 and 1.28 +- .70, and unseen carries are predicted as well.

## The other positions (`positions/`)

Scripts share `common.py` and read scratch tables. `cards.py` measures repeatability from the finished cards and `past.py` adds every
finished season up again from the raw files with the gate's code.

- **Receivers** (`receivers`, `receivers_next`, `quarterback_apart`, `per_route`). On targets the model had not seen, every part is about the
  right size (receivers and backs' defense .7 to .9, tight ends' 1.04). Against next season's plain EPA per target: with everything out,
  wide receivers .128 against .181 for plain (735 pairs), tight ends .288 against .339 (226), backs .103 against .179 (128). With the
  quarterback left in: .181, .337 and .186. A quarterback judged only on his other receivers did not rescue it. So he stays in.
- **Coverage** (`worth`, `charting`, `coverage`, `coverage_next`). Catches, yards, touchdowns and interceptions explain 77% of a target's EPA.
  Coverage repeats weakly however it is counted; no version did much better.
- **On the field** (`lineups`, `on_field`). A defender's EPA allowed while on the field, with or without his teammates taken out, does not
  follow him to a new team (.03). Not used.
- **Pass rush and run stops** (`rush_and_stops`). Repeat well. Allowing for the offense helps rushers a little and run stoppers not at all.
- **Offensive linemen** (`linemen`). The one-man ratings for men who changed teams could not be told from zero. Not used.
- **Punters and kickers** (`kicking`). Weather matters for the same kicker by about as much as the curve says (.86 +- .13). Points over expected
  barely repeats for kickers either way (.11 plain, .10 adjusted): the weather makes it fairer, not steadier.
- **What a defender faced** (`offense_faced`, `faced`). Corners are charged .107 +- .008 of the passing game they faced, safeties .081 +- .008,
  linebackers .052 +- .006, and 2018-21 and 2022-25 give about the same. `adjepa/validate.py` measures it again.

- Trap: a man can be charted in a game whose lineups never list him. Matching the charting to the lineups drops his plays without a word;
  adding the raw files up again (`past.py`) is what found it.
