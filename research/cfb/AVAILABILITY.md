# CFB Savant 1.4.0: who is playing

The brief is `research/cfb/BUILD-1.2-AVAILABILITY.md` (written as 1.2.0; shipped as 1.4.0 by Adam's call, Dec 2 2026).
The code is `pipeline/cfb/avail.py` (history, values, weights, checks), `avail_live.py` (who may be out before
kickoff), `avail_seed.py` (the refresh without history), and the wiring in `rating.py`, `playoff.py` and `site.py`.
Every table below is a file in `research/cfb/out/` named `avail_*`.

Data through November 28, 2026 (week 13). Held-out means leave-one-season-out for 2014-2025 (each season predicted
by a model fit without it), then 2026 to date as a final holdout fit on 2014-2025 only.

Words used throughout:
- **Rate**: a player's value per opportunity (per dropback, carry, target, kick, punt, return, or team defensive
  play), in expected points, opponent-adjusted, from games before kickoff only.
- **ΔG**: what a team-game's absences change in one position group, in expected points: for each missing man, (the
  rate of whoever takes his opportunities − his rate) × the opportunities he would have had. Capped at zero.
- **Weight (w)**: points of final margin per point of ΔG. It turns credited expected points into points actually lost.
- **ΔR**: a team's whole adjustment for one game, Σ w × ΔG, in points of margin.
- **Full strength**: the power rating with every game's absences (both sides) added back before the rating is fit.
- **Log-loss**: the penalty for a win probability; lower is better. Differences below are adjusted − today's model.

## What the model is, in one paragraph

Each player is worth what he adds over the man who replaces him. For every FBS team-game since 2014 we know who
played and, by a Poisson test on his usual share, who was absent. The depth order is the coach's latest: each
man's share of the group in the last games, a game k ago weighing exp(−k/1) at quarterback and exp(−k/2) elsewhere,
so a starter who lost his job stops being the starter within a game or two. A missing man's opportunities go to the
men below him by the refill rule each group's data chose. A player with little sample is pulled toward a prior rate
fit only on players who stepped in for a missing starter (by position, class, recruiting stars and the team's own
rate in the group). The weights turning ΔG into points were fit on 2014-2025 results by ridge regression toward what
the closing betting line priced, the prior's strength set by leave-one-season-out cross-validation.

## The weights (check 6's inputs, BUILD 2.4)

| group | w | 90% interval | market-implied prior | games with an absence | a single starter out, typical cost |
|---|---:|---|---:|---:|---|
| QB | 0.677 | 0.432–0.944 | 0.419 | 2,648 | −0.84 points on average; −2.5 in the worst tenth |
| Running game (backs and QB runs) | 0.937 | 0.569–1.302 | 0.876 | 3,608 | −0.29; −0.9 in the worst tenth |
| Receivers (WR, TE, RB targets) | 0.480 | 0.147–0.818 | 0.488 | 3,629 | −0.26; −0.6 in the worst tenth |
| Edge rushers | 0.672 | 0.090–1.247 | 0.678 | 133 | −0.27 |
| Interior line | 0.678 (market) | 0.093–1.263 | 0.678 | 103 | −0.17 |
| Linebackers | 0.733 | 0.145–1.336 | 0.678 | 300 | −0.22 |
| Corners | 0.684 | 0.101–1.277 | 0.678 | 199 | −0.06 |
| Safeties | 0.678 (market) | 0.093–1.263 | 0.678 | 171 | −0.08 |
| Returners | 1.709 (market) | 0.130–3.454 | 1.709 | 386 | −0.22 |
| Bowl and playoff games (extra, multiplies every group) | 0.934 | 0.619–1.239 | 0.659 | 480 | — |

In plain words:
1. **Quarterback.** Losing a starting quarterback for his backup costs about 0.8 points on average, but the average
   hides two kinds of game: half the time the backup's rate is as good as the starter's (a job lost, a platoon, a
   capable second-stringer) and it costs nothing; when the drop is real it costs 2 to 4 points, and the worst
   tenth 2.5 or more. The results moved this weight above what the market priced (0.68 against 0.42).
2. **Running game.** Each point of expected rushing value lost costs about 0.94 points of margin, close to the market.
3. **Receivers.** About half a point per point of value: a receiver's expected points are partly his quarterback's.
4. **Defense.** Fit on 2024-2025 only (BUILD 1e: the seasons stat crews log tackles fully). The five groups share
   one market prior (one number fit on all defensive absences; per group, the market data was too thin and a
   safety came out at 4.7). Interior line and safeties fell back to that market weight (check 4).
5. **Returners.** Large per point but the points are small. Fell back to the market weight (check 4).
6. **Kickers and punters are not counted.** Their absences could not be detected reliably: a kicker attempts too
   few kicks for the Poisson test (two fill-in games in twelve seasons), and a punter "absent" in history was
   mostly a punter in a game his team didn't need to punt in, which the results test showed as a constant −3 points
   in every bin. They are listed on the page when out and marked "not counted".
7. **The offensive line is not counted.** College play-by-play never names linemen, and the availability-report
   era is too short to fit w_OL; flagged in the review list.

## The checks

All on held-out games. All pass.

1. **No leakage: passes, after fixing six leaks it found.** The test is black-box: for 70 games (ten kickoff
   slates of 5 drawn from 2015-2025, seeded, plus the first two full slates of 2014 and of 2024), every input file is re-read with every row dated at or after kickoff deleted and the
   game's own numbers scrambled (×0.5 to ×1.5); participation and the player rows are rebuilt from that, and every
   pregame input of those games (each man's depth-order key and rank, numerator, opportunities, team context, prior,
   rate, the group's expected volume, the defence's expected plays) must be unchanged to 1e-9. The first run failed;
   four league constants were fit on data that included later games: the kicking make-probability curve (2014-2024
   in one fit), the punting curve (the same), the returners' baseline (the whole season's mean) and the team-context
   league rate (every season at once). Each now comes from earlier seasons only. A second run, with slates added
   from the first season of each group, found two more, both where a group had no earlier season to borrow from:
   2024's defenders and 2014's quarterback runs measured their team context against their own whole season, and
   2014 measured every defence against its own whole season's league level (and 2014's openers took that
   season's mean volume). A group's first season now uses the league's games before kickoff; where nothing came
   before (14 team-game-groups on 2014's opening kickoffs), there is no adjustment. Everything below was refit
   after the fixes. `avail_check_leakage.csv`.
2. **Held-out accuracy** (`avail_check_accuracy.csv`, log-loss change with a 90% bootstrap interval):

   | games | 2014-2025 | 2026 to date |
   |---|---|---|
   | all | −0.0011 (−0.0018 to −0.0003), 9,085 games | −0.0014 (−0.0034 to +0.0006), 764 |
   | with any absence | −0.0012 (−0.0020 to −0.0004) | −0.0014 (−0.0036 to +0.0007) |
   | a quarterback change | −0.0050 (−0.0089 to −0.0008), 1,456 | −0.0074 (−0.0185 to +0.0037), 124 |
   | 2+ out in one group | −0.0014 (−0.0029 to 0.0000) | −0.0023 (−0.0062 to +0.0013) |
   | bowls and playoff games | −0.0151 (−0.0248 to −0.0050), 480 | (none yet) |
   | no absences | +0.0003 (−0.0001 to +0.0007), 790: no worse beyond noise | −0.0017, 37 |

   The gains are largest where they should be: bowls (opt-outs) and quarterback changes. Brier score moves the same way.
3. **Calibration by decile** (`avail_check_calibration.csv`): predicted and actual win rates agree in every decile
   (largest gap: 55.2% predicted vs 57.7% won in the fifth); χ² across deciles p = 0.84.
4. **Every group earns its place** (`avail_check_groups_earn.csv`). Adding each group's adjustment alone, held out:
   QB −0.0017, running game −0.0006, receivers −0.0007, edge −0.0005, linebackers −0.0015, corners −0.0005 improve.
   **Interior line (+0.0017) and safeties (+0.0002) made it worse and fall back to the market weight**, as the
   brief says, not to zero. Returners also fell back on the first pass. The decision is made once, on the first
   complete pass, and frozen (`avail_fallback.json`) so the fit cannot be iterated until it looks good; after the
   leakage fixes the rerun puts returners at −0.0003 (−0.0022 to +0.0018), inside noise either way, and the frozen
   decision stands. The fallback weight (1.709) is 3% from the fitted one (1.764).
5. **The stacking table** (`avail_check_stacking.csv`; k = the most men out in any one group, team-games):

   | k | team-games | won | today's model | adjusted | actual margin | predicted, today | predicted, adjusted |
   |---|---:|---:|---:|---:|---:|---:|---:|
   | 0 | 4,656 | 54.4% | 53.7% | 53.9% | +2.5 | +2.2 | +2.3 |
   | 1 | 10,047 | 50.2% | 50.6% | 50.6% | −0.1 | +0.3 | +0.3 |
   | 2 | 4,039 | 46.2% | 45.8% | 45.6% | −2.1 | −2.4 | −2.5 |
   | 3+ | 956 | 42.6% | 43.9% | 43.4% | −2.3 | −3.3 | −3.5 |

   Losing several men at once does hit: teams with three or more out in one group win 42.6% and lose by 2.3 points
   more than teams with none out lose by. The adjusted model moves k = 0 and k = 3+ the right way; at 3+ both
   models already expected a bigger margin loss than happened (the 3+ games are mostly receivers, the group
   with the smallest weight).
6. **The refill rule** (`avail_refill.json`): for each group, two rules for where a missing man's opportunities go,
   scored against where they actually went (absolute share error, starter-absent games). "Shift" (everyone below
   moves up one slot) wins for the running game, QB runs, receivers, returners and punters; at quarterback a
   proportional split with 60% to the next man wins (0.258 vs 0.267 for shift).
7. **Designation probabilities: not yet run.** Needs the conference reports, fetched tonight in Adam's window
   (below). Until they are in, the live chances come from the signals in step 3 of the brief that are measured:
   carry-over, in-game injury notes and the bowl portal rule.
8. **The full-strength rating predicts as well as today's** (`avail_check_fullstrength_vs_today.csv`): +0.0001
   log-loss (−0.0001 to +0.0003) on 2014-2025 and +0.0002 (−0.0003 to +0.0008) on 2026. A tie, not a gain: on its
   own (with no absences added back for the game being predicted) it is neither better nor worse. Its value is that
   it is the right base for adding a game's absences, which check 2 measures. Flagged in the review list.
9. **Against the closing line, internal only** (`avail_check_closing_line.csv`): the adjustment closes 0.9% of our
   squared gap to the line overall, 1.0% in games with any absence, and 4.1% in quarterback-change games. Never on
   the page or through the connector.
10. **Live dry run**: see "This week", below.

### The cap, and the results test that replaced the 2% bar (Adam, Dec 2 2026)

ΔG is capped at zero: an absence never makes a team better. The brief asked that the cap bind in under 2% of
team-games. It binds far more often, and Adam's ruling replaced that bar with **the results test**: held out,
team-games grouped by predicted loss (ΔR bins), predicted loss against the actual margin against today's model,
and it must pass. It passes for every group and for the team total (`avail_check_results_test.csv`):

| group | team-games | χ² p (all absences) | χ² p (starter absent) |
|---|---:|---:|---:|
| QB | 6,474 | 0.38 | 0.74 |
| Running game | 8,893 | 0.15 | 0.54 |
| Receivers | 5,529 | 0.61 | 0.90 |
| Edge | 216 | 0.64 | |
| Interior line | 181 | 0.63 | |
| Linebackers | 602 | 0.78 | |
| Corners | 420 | 0.91 | |
| Safeties | 408 | 0.38 | |
| Returners | 779 | 0.22 | |
| Team total | 10,049 | 0.31 | |

The test is the evidence that capped cases really lose nothing (`avail_check_results_bins.csv`). At quarterback,
starter absent: in the 703 team-games where the cap bound (the man in his place rated at least as good), the actual
margin against today's model was −0.18 ± 0.58 points, no measurable loss; in the 66 where the predicted loss was over
4 points, −6.1 predicted and −6.7 actual (± 2.2).

**The reports-era results test** (Adam's second addition: absences of players listed out on an availability
report) needs the archived reports; it runs tonight with the report pulls and must pass before the review.

**How often the cap binds, and why** (`avail_cap_causes.csv`; team-games where a starter was absent, 8,782):

| cause | team-games | binds |
|---|---:|---:|
| job lost (benching or demotion: he played again but never got back to half his usual share) | 409 | 52% |
| platoon (the next man's recent share was at least half the starter's: two men shared it) | 3,554 | 28% |
| injury, season over (never played for the team again that season) | 1,848 | 32% |
| injury or suspension, short (came back to at least half his usual share) | 2,973 | 33% |
| **all starter absences** | 8,782 | **31.7%** |

By position (starter absences): QB 42%, QB runs 42%, running backs 42%, returners 46%, punters 37%, corners 34%,
safeties 34%, linebackers 27%, interior line 20%, edge 18%, receivers 13%.

Why it is high: the cap binds when the man who takes the snaps has a pregame rate at least as good as the man who
is out. That is common, and usually right. A starter who lost his job lost it to someone the coach judged better
(52%). A platoon has two near-equal men. An injured starter's replacement is often a capable player whose small
sample is pulled toward the fill-in prior, which sits near an average fill-in, while the starter's own rate, over
a few hundred opportunities, carries as much noise as signal (a quarterback's EPA per dropback settles at about
224 dropbacks). At receiver, with three starters and deep rooms, the replacement is rarely better (13%).

**Weighting the depth order toward the last game or two** (Adam's first addition): before, the order was the
season-long recency-weighted share (a game k ago at exp(−k/4)). Now it is exp(−k/1) at quarterback and exp(−k/2)
elsewhere, games missed counting as zero, and shares belong to depth slots so a demoted starter holds a backup's
slot. Binding where a starter was absent fell from **40.0% to 31.7%**; at quarterback from **47.8% to 42.1%**.

## Who is out before kickoff (live)

In order of trust; the largest applies when several do:

1. **Conference availability reports**: tonight (Adam's rules: Big Ten, Big 12 and ACC only, 01:00-06:45 UTC,
   5-second crawl delay, HTML only, never `/documents/`; the SEC never, its parser built behind a switch that is
   off and is never run). Results go here once fetched and parsed.
2. **ESPN's college injury feed**: to be retested after Wednesday night's report release (Georgia, team 61).
3. **Carry-over** (`avail_carry.csv`): a man who missed the team's last k games, with no newer report, misses the
   next with probability: quarterback 65% (k = 1), 77% (2), 81% (3), 89% (4+); other offense 53%, 69%, 79%, 91%;
   defense 36%, 55%, 63%, 80%; specialists 68%, 82%, 88%, 93%. Fit on 2014-2025.
4. **In-game injury notes** (every conference, Adam's substitute for the SEC; `avail_injury_notes.csv`): a man the
   play-by-play notes as injured who was not named again in that game missed the next game 22.0% of the time
   (offense 31%, defense 20%); one who returned, 4.6%. 97% of notes resolve to a rostered player.
5. **Bowls: the transfer portal** (`avail_portal.csv`, 2021-2025 bowls): a man who entered the portal before his
   team's bowl missed it 79% of the time (starters) and 75% (others); one who entered after, 17-19%. 87% of portal
   names match a roster.
   Live, the list comes from the Mac (Adam, Dec 2 2026): `pipeline/cfb/portal_daily.sh` (launchd
   `com.wcehoops.cfb-portal`, 4:12am ET, ahead of the cloud's 5:07am refresh) makes one CFBD call a day from Dec 1 to
   the title game, counted in the CFBD ledger under its own cap (60 a season, one a day), and keeps CFBD's response
   on the Mac. Only `portal.json` leaves it: ESPN athlete id, ESPN team id and the date entered, for men on FBS
   rosters, pushed as one parentless commit to the data branch `cfb-portal` (no `package.json`, so Vercel skips it).
   The cloud refresh fetches it. A missed day: the rule uses the last list and its log line says how old it is. No
   list: the rule says it is idle. The first pull (Dec 2): 375 entries for 2027, 107 from FBS schools, 101 matched to
   exactly one man. On 2025's bowls the same code, given that season's list, priced 11 of the 12 men the fitted
   history counts (entered before the bowl, on the team's list), and no one it doesn't.
6. **Manual facts** (`pipeline/cfb/manual/availability_overrides.csv`): opt-outs, declarations, suspensions, and
   statuses copied by hand from official reports, every row with its source URL, labeled "manual" on the page.

Uncertain availability is averaged over scenarios (2,000 draws of who plays per team-game), never as a fraction of a
player. Long absences fold into full strength: a man out for weeks is no longer the starter in the depth order, so
his absence costs little or nothing extra.

## Where it applies

- Pregame win chances everywhere: team schedules, the games file, the connector. Each schedule row carries both
  numbers (with this game's absences, and at full strength) and who was out (finished games) or may be (the next).
- The playoff simulator: each remaining game draws who plays (carry-over persistence for later weeks; a season-ending
  absence persists); ratings are at full strength. The résumé is unchanged in method; its schedule strength and
  bubble team use full-strength ratings.
- Not Savant value, All-Savant or the Savant Heisman.
- 2009-2012 are unchanged (no availability before 2014).

## The refresh (the cloud holds no history)

`avail_seed.py` freezes what the season being played takes from earlier seasons (depth seeds at last season's end,
each player's and team's decayed earlier seasons, last season's league constants, recruiting stars) into
`pipeline/cfb/state/avail_seed/`, and the full-strength rating's prior into `state.json`. The refresh runs the same
code on the current season's tables with the seed in place of history, writing `*_cur` tables beside the full
build's. `python -m pipeline.cfb.avail_seed check` proves the current season's participation, player rows and ΔG
are the full build's (equal to 1e-9: the two paths add the same numbers in a different order, and the largest gap
is 1e-14); `refresh_check` proves the published files are byte-identical.

Building it found two defects in the full build, both fixed: the pregame walk sorted by date alone, so a man with
two rows at one kickoff time summed them in whatever order the frame held them; and the full-strength rating was
written with the weights of the fit's second-to-last pass while the live chances used the last (a difference of
at most 0.00004 points of rating; every check above was rerun after the fix and none moved at four decimals).

## Full strength this season: the biggest movers

Full strength minus today's rating, through week 13 (138 teams; the mean move is 0.15 points, 24 teams move a
quarter-point or more). A team rises when it was missing more than its opponents were, and falls when its
opponents were the ones short-handed: across all teams the move and the net absences per game correlate at −0.91.
Points are ΔR summed over FBS games (own: what the team's absences cost it; opponents': what theirs cost them).

| team | move | games | own | opponents' | the absences behind it |
|---|---:|---:|---:|---:|---|
| Hawai'i | +0.46 | 12 | −7.3 | −1.0 | QB Micah Alejado (−4.4, one game); receiver Pofele Ashlock (−1.4, three) |
| South Carolina | +0.43 | 11 | −5.0 | −0.9 | QB LaNorris Sellers (−2.5, one game); receivers Nyck Harbor and Jayden Sellers (−1.3, two) |
| Michigan State | +0.42 | 12 | −8.0 | −0.9 | QB Alessio Milivojevic (−3.1, three games); RB Cam Edwards (−1.2, three) |
| Tennessee | +0.39 | 11 | −4.4 | −1.5 | RBs DeSean Bishop and Daune Morris (−1.6, one game); receivers (−0.9, two) |
| Mississippi State | +0.38 | 11 | −5.3 | −1.1 | QB Kamario Taylor (−2.6 passing over two games, −1.8 running in one) |
| Illinois | +0.36 | 11 | −7.9 | −1.8 | QB Katin Houser (−2.9 alone; −3.7 with Michael Clayton II also out) |
| Iowa | −0.33 | 11 | −4.0 | −5.9 | its own RB Kamari Moulton (−2.2, five games) and QB Hank Brown (−1.6) are outweighed by its opponents' |
| Purdue | −0.34 | 11 | −0.1 | −3.2 | opponents' absences |
| Virginia | −0.34 | 11 | −2.5 | −4.6 | opponents' absences, net of RB Jekail Middlebrook (−0.9) |
| UTEP | −0.40 | 11 | −0.5 | −7.3 | opponents' absences |
| Sacramento State | −0.47 | 11 | −0.5 | −5.1 | opponents' absences |
| USC | −0.73 | 12 | −1.2 | −8.9 | opponents' absences: USC played teams missing 8.9 points of players and was itself nearly whole |

## This week

(The live dry run on the conference title games, check 10: filled in once tonight's reports are in.)

## Judgment calls

1. Version 1.4.0, not 1.2.0 (Adam).
2. Rates, never totals; the prior fit only on fill-ins (Adam).
3. The cap stays at zero; the results test replaces the 2% bar (Adam).
4. The depth order weights the last game or two (Adam); shares belong to depth slots.
5. Kickers and punters dropped from the weights (undetectable absences; see above).
6. Poisson evidence capped at the team's expected volume, not the game's actual volume (game-script selection made
   punters, returners and backup backs fail the results test).
7. Defender λ per defensive play, capped at the expected count (per game, short games were mistaken for absences).
8. One pooled market prior for the five defensive groups.
9. The check-4 fallback decided once, on the first complete pass, and frozen.
10. QB runs are their own chain inside the running game (QBs gain +0.118 EPA a carry, backs −0.019), and the QB
    depth chart is roster quarterbacks only (trick passes).
11. Unidentified players (negative ids in play-by-play) stay in team totals but are never players.
12. League constants come from earlier seasons only (check 1); with no 2013, 2014 takes 2012's where 2012 measured
    the same thing, and a group's first season (2014 for volumes, QB runs and defences faced; 2024 for defenders)
    takes the league's games before kickoff.
13. The offensive line term is left out (no linemen in play-by-play; the report era is too short to fit it).
