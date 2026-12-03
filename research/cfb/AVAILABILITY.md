# CFB Savant 1.4.0: who is playing

The brief is `research/cfb/BUILD-1.2-AVAILABILITY.md` (written as 1.2.0; shipped as 1.4.0 by Adam's call, Dec 2 2026).
The code is `pipeline/cfb/avail.py` (history, values, weights, checks), `avail_live.py` (who may be out before
kickoff), `avail_seed.py` (the refresh without history), and the wiring in `rating.py`, `playoff.py` and `site.py`.
Every table below is a file in `research/cfb/out/` named `avail_*`.

Data through November 28, 2026 (week 13). Every number below is from the refit of December 3, 2026, with the
injury-known depth rule (see "The availability reports, and the depth fix they forced"). Held-out means leave-one-season-out for 2014-2025 (each season predicted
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
so a starter who lost his job stops being the starter within a game or two; but a man known to be hurt before
kickoff (a pregame availability report, an injury note in an earlier game, the manual file) keeps the place he held
the last time he played. A missing man's opportunities go to the
men below him by the refill rule each group's data chose. A player with little sample is pulled toward a prior rate
fit only on players who stepped in for a missing starter (by position, class, recruiting stars and the team's own
rate in the group). The weights turning ΔG into points were fit on 2014-2025 results by ridge regression toward what
the closing betting line priced, the prior's strength set by leave-one-season-out cross-validation.

## The weights (check 6's inputs, BUILD 2.4)

| group | w | 90% interval | market-implied prior | games with an absence | a single starter out, typical cost |
|---|---:|---|---:|---:|---|
| QB | 0.713 | 0.477–0.972 | 0.424 | 2,655 | −0.91 points on average; −2.7 in the worst tenth |
| Running game (backs and QB runs) | 0.917 | 0.545–1.284 | 0.866 | 3,560 | −0.30; −0.9 in the worst tenth |
| Receivers (WR, TE, RB targets) | 0.478 | 0.149–0.818 | 0.493 | 3,634 | −0.26; −0.6 in the worst tenth |
| Edge rushers | 0.675 | 0.126–1.211 | 0.692 | 137 | −0.26 |
| Interior line | 0.692 (market) | 0.152–1.223 | 0.692 | 103 | −0.16 |
| Linebackers | 0.756 | 0.211–1.299 | 0.692 | 317 | −0.24 |
| Corners | 0.700 | 0.150–1.232 | 0.692 | 200 | −0.08 |
| Safeties | 0.692 (market) | 0.128–1.227 | 0.692 | 187 | −0.08 |
| Returners | 1.703 (market) | 0.196–3.493 | 1.703 | 385 | −0.22 |
| Bowl and playoff games (extra, multiplies every group) | 0.940 | 0.628–1.235 | 0.662 | 480 | — |
| **A known injury** (multiplies the group's weight; Dec 3) | **1.625** | 1.102–2.139 | 0.785 | 1,515 games, 2014-2024 | — |

In plain words:
1. **Quarterback.** Losing a starting quarterback for his backup costs about 0.9 points on average, but the average
   hides two kinds of game: half the time the backup's rate is as good as the starter's (a job lost, a platoon, a
   capable second-stringer) and it costs nothing; when the drop is real it costs 2 to 4 points, and the worst
   tenth 2.7 or more. The results moved this weight above what the market priced (0.71 against 0.42).
2. **Running game.** Each point of expected rushing value lost costs about 0.92 points of margin, close to the market.
3. **Receivers.** About half a point per point of value: a receiver's expected points are partly his quarterback's.
4. **Defense.** Fit on 2024-2025 only (BUILD 1e: the seasons stat crews log tackles fully). The five groups share
   one market prior (one number fit on all defensive absences; per group, the market data was too thin and a
   safety came out at 4.7). Interior line and safeties fell back to that market weight (check 4).
5. **Returners.** Large per point but the points are small. Fell back to the market weight (check 4).
6. **Kickers and punters are not counted.** Their absences could not be detected reliably: a kicker attempts too
   few kicks for the Poisson test (two fill-in games in twelve seasons), and a punter "absent" in history was
   mostly a punter in a game his team didn't need to punt in, which the results test showed as a constant −3 points
   in every bin. They are listed on the page when out and marked "not counted".
7. **The offensive line is not counted.** College play-by-play never names linemen, so only the availability
   reports can say when one is out, and they reach back two seasons in two conferences (Big 12 and ACC, 2025-26;
   the Big Ten's reports were not found). Linemen are the most-listed position on them (791 man-games listed out,
   68% of team-games have at least one), but in those 573 team-games the margin against the model does not move
   with the number of linemen out (+0.36 points per lineman out, ± 0.51): there is nothing to fit a weight to yet,
   with or without a prior. Every report page pulled is archived from now on, so the line, kickers and punters can
   be fit when more seasons exist.

## The checks

All on held-out games, as of the December 3 known-injury refit. All pass except two, reported and not adjusted
(Adam's rule: run once, report what fails): the reports-era results test, and the running game's all-absences
results test (p = 0.048). Both are below.

1. **No leakage: passes, after fixing six leaks it found.** The test is black-box: for 80 games (ten kickoff
   slates of 5 drawn from 2015-2025, seeded, the first two full slates of 2014 and of 2024, and since Dec 3 two 2025
   slates whose availability reports listed men out), every input file is re-read with every row dated at or after kickoff deleted and the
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
   after the fixes. On Dec 3 the report table joined the inputs (filtered at kickoff, its ids never scrambled) and
   all 16 slates pass, with the known-injury flag and multiplier in place; one of the two new slates holds 35 rows
   the known-injury rule moved.
   `avail_check_leakage.csv`.
2. **Held-out accuracy** (`avail_check_accuracy.csv`, log-loss change with a 90% bootstrap interval):

   | games | 2014-2025 | 2026 to date |
   |---|---|---|
   | all | −0.0011 (−0.0019 to −0.0003), 9,085 games | −0.0032 (−0.0058 to −0.0006), 764 |
   | with any absence | −0.0012 (−0.0020 to −0.0004) | −0.0032 (−0.0062 to −0.0005) |
   | a quarterback change | −0.0051 (−0.0093 to −0.0009), 1,467 | −0.0143 (−0.0269 to −0.0024), 139 |
   | 2+ out in one group | −0.0015 (−0.0030 to 0.0000) | −0.0047 (−0.0097 to +0.0002) |
   | bowls and playoff games | −0.0148 (−0.0254 to −0.0034), 480 | (none yet) |
   | no absences | +0.0003 (−0.0001 to +0.0008), 790: no worse beyond noise | −0.0019, 37 |

   The gains are largest where they should be: bowls (opt-outs) and quarterback changes. Brier score moves the same way.
3. **Calibration by decile** (`avail_check_calibration.csv`): predicted and actual win rates agree in every decile
   (largest gap: 62.1% predicted vs 64.3% won in the sixth); χ² across deciles p = 0.85.
4. **Every group earns its place** (`avail_check_groups_earn.csv`). Adding each group's adjustment alone, held out:
   QB −0.0025, running game −0.0007, receivers −0.0007, edge −0.0002, linebackers −0.0013, corners −0.0008 improve.
   **Interior line (+0.0016) and safeties (+0.0004) made it worse and fall back to the market weight**, as the
   brief says, not to zero. Returners also fell back on the first pass. The decision is made once, on the first
   complete pass, and frozen (`avail_fallback.json`) so the fit cannot be iterated until it looks good; after the
   leakage fixes the rerun puts returners at −0.0003 (−0.0022 to +0.0018), inside noise either way, and the frozen
   decision stands. The fallback weight (1.703) is 3% from the fitted one (1.758).
5. **The stacking table** (`avail_check_stacking.csv`; k = the most men out in any one group, team-games):

   | k | team-games | won | today's model | adjusted | actual margin | predicted, today | predicted, adjusted |
   |---|---:|---:|---:|---:|---:|---:|---:|
   | 0 | 4,656 | 54.4% | 53.7% | 53.9% | +2.5 | +2.2 | +2.3 |
   | 1 | 10,053 | 50.2% | 50.5% | 50.6% | −0.1 | +0.3 | +0.3 |
   | 2 | 4,043 | 46.2% | 45.8% | 45.6% | −2.1 | −2.4 | −2.5 |
   | 3+ | 946 | 42.5% | 43.9% | 43.5% | −2.2 | −3.2 | −3.5 |

   Losing several men at once does hit: teams with three or more out in one group win 42.5% and lose by 2.2 points
   more than teams with none out lose by. The adjusted model moves k = 0 and k = 3+ the right way; at 3+ both
   models already expected a bigger margin loss than happened (the 3+ games are mostly receivers, the group
   with the smallest weight).
6. **The refill rule** (`avail_refill.json`): for each group, two rules for where a missing man's opportunities go,
   scored against where they actually went (absolute share error, starter-absent games). "Shift" (everyone below
   moves up one slot) wins for the running game, QB runs, receivers, returners and punters; at quarterback a
   proportional split with 60% to the next man wins (0.263 vs 0.273 for shift).
7. **Designation probabilities: pass** (`avail_designations.csv`, `avail_check_designations.csv`). How often a man
   listed with each status actually missed the game, Big 12 and ACC, 2025-26 (the man's latest midweek status, and
   the game-day report's), against the participation table:

   | stage | status | men | missed | 90% interval |
   |---|---|---:|---:|---|
   | midweek | out | 544 | 98.0% | 96.8–98.8% |
   | midweek | doubtful | 58 | 98.3% | 93.5–99.7% |
   | midweek | questionable | 286 | 46.5% | 41.7–51.4% |
   | midweek | probable | 425 | 10.4% | 8.1–13.0% |
   | midweek | available | 328 | 6.1% | 4.2–8.6% |
   | game day | out | 650 | 98.2% | 97.1–98.9% |
   | game day | game time decision | 219 | 41.1% | 35.7–46.6% |
   | game day | available | 771 | 7.5% | 6.1–9.2% |

   Held out: rates fit on 2025 predict 2026 (χ² 8.16 over 8 cells, p = 0.42), and fit on 2026 predict 2025
   (χ² 10.19, p = 0.25). Listed men matched to ESPN ids: 99.6% (ACC 2025 99.0%, ACC 2026 99.9%, Big 12 2025 99.7%,
   Big 12 2026 100%; the brief's bar is 98% per conference). "Available" prices as zero live: the 6-8% who missed
   are mostly backups who did not get in, which the model prices for no one, and every other status is priced net
   of that rate.
8. **The full-strength rating predicts as well as today's** (`avail_check_fullstrength_vs_today.csv`): +0.0001
   log-loss (0.0000 to +0.0003) on 2014-2025 and +0.0006 (−0.0001 to +0.0013) on 2026. A tie, not a gain: on its
   own (with no absences added back for the game being predicted) it is neither better nor worse. Its value is that
   it is the right base for adding a game's absences, which check 2 measures. Flagged in the review list.
9. **Against the closing line, internal only** (`avail_check_closing_line.csv`): the adjustment closes 0.9% of our
   squared gap to the line overall, 1.1% in games with any absence, and 3.8% in quarterback-change games. Never on
   the page or through the connector.
10. **Live dry run**: see "This week", below.

### The cap, and the results test that replaced the 2% bar (Adam, Dec 2 2026)

ΔG is capped at zero: an absence never makes a team better. The brief asked that the cap bind in under 2% of
team-games. It binds far more often, and Adam's ruling replaced that bar with **the results test**: held out,
team-games grouped by predicted loss (ΔR bins), predicted loss against the actual margin against today's model,
and it must pass. After the December 3 refits it passes for every group but one, and for the team total
(`avail_check_results_test.csv`; after the depth fix alone in brackets):

| group | team-games | χ² p (all absences) | χ² p (starter absent) |
|---|---:|---:|---:|
| QB | 6,462 | 0.64 (0.60) | 0.70 (0.65) |
| Running game | 8,897 | **0.048, fails** (0.055) | 0.69 (0.69) |
| Receivers | 5,538 | 0.76 (0.67) | 0.90 (0.84) |
| Edge | 227 | 0.45 (0.52) | |
| Interior line | 187 | 0.55 (0.53) | |
| Linebackers | 646 | 0.72 (0.82) | |
| Corners | 438 | 0.61 (0.64) | |
| Safeties | 466 | 0.48 (0.40) | |
| Returners | 779 | 0.24 (0.23) | |
| Team total | 10,050 | 0.42 (0.35) | |

The running game fails in one bin, and not one either fix aimed at: the 4,654 team-games where the cap bound (the
man in his place rated at least as good) beat today's model by +0.62 points (± 0.23, z = 2.77; after the depth fix
alone +0.62, z = 2.75; before it +0.39). A multiplier cannot reach that bin: the cap prices those absences at zero,
and zero times any weight is zero. Adam asked for it again after the refit and that the cap not change; it did not.
Its starter-absent test passes (0.69).

The test is the evidence that capped cases really lose nothing (`avail_check_results_bins.csv`). At quarterback,
starter absent: in the 705 team-games where the cap bound (the man in his place rated at least as good), the actual
margin against today's model was +0.27 ± 0.58 points, no measurable loss; in the 79 where the predicted loss was over
4 points, −6.1 predicted and −7.3 actual (± 1.9).

**How often the cap binds, and why** (`avail_cap_causes.csv`; team-games where a starter was absent, 9,057; before
the December 3 fix, 8,782 at 31.7%):

| cause | team-games | binds |
|---|---:|---:|
| job lost (benching or demotion: he played again but never got back to half his usual share) | 409 | 51% |
| platoon (the next man's recent share was at least half the starter's: two men shared it) | 3,697 | 28% |
| injury, season over (never played for the team again that season) | 1,963 | 33% |
| injury or suspension, short (came back to at least half his usual share) | 2,988 | 33% |
| **all starter absences** | 9,057 | **32.1%** |

Where only backups were absent it binds in 37.6% (37.2% before). By position (starter absences): QB 42%, QB runs
45%, running backs 42%, returners 46%, punters 37%, corners 37%, safeties 33%, linebackers 27%, interior line 21%,
edge 19%, receivers 13%.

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

## The availability reports, and the depth fix they forced (Dec 3 2026)

**The source.** The Big 12's and ACC's football availability pages embed a report vendor's app
(app.hdintelligence.com), which fills the page from public, unauthenticated requests: no login, no key, no token,
credentials off. Adam approved reading it under six conditions, all in `pipeline/cfb/avail_reports.py` and
`avail_live.polite_get`: a user agent naming WCE with a contact address, never a browser's; only the requests the
page itself makes (`get-publish-public` for the current report, one per conference per run); the 01:00-06:45 UTC
window and 5 seconds between requests; the archive (2025-26, 7,041 rows) pulled once, four requests, and read from
our own copy after; every run first checks the vendor's and both conferences' robots.txt, the terms link in each
report page's footer and the words of those terms against a recorded baseline (`avail_reports guard`), and a change,
a 403 or 429, or anyone asking us to stop switches the source off until a person turns it back on
(`$CFB_HOME/avail_reports_off.json`); a change in the data's shape raises `FormatChanged` and the model falls back
to its other signals. The page shows a listed man's status and a source label ("questionable: Big 12 availability
report"), never the report. Every response is archived gzipped under `raw/avail_reports/`.

The Big Ten's reports were not found on bigten.org and stay out (Adam: only if they come from the same vendor under
the same conditions). The College Football Playoff's robots.txt allows every reader (crawl delay 30 s, no visit
window); it publishes no availability reports, so the switch stays off.

**The reports-era results test failed, and why.** Adam's second results test, held out, on the team-game-groups of
Big 12 and ACC games where an absent man had been listed out or doubtful (the latest midweek report) or out (game
day). The standard bins passed (p = 0.12) only because the large predicted losses fell into bins of fewer than 10
team-games; pooled, it failed (p = 0.083), and the slope of what happened on what was priced was 4.3 (90%: 1.6 to
7.1; 1 is priced right). The cause: the recency depth order demotes an injured starter while he sits, exactly as it
demotes a man who lost his job. Of 234 reported-out men who were starters the last time they played, 151 were being
priced as backups.

**The fix** (Adam's ruling, history and live alike): a man known to be hurt **before kickoff** keeps the depth
position he held in the last game he played. Known before kickoff means one of: a pregame availability report for
that game (out or doubtful midweek, out on game day); an injury note in an earlier game of the team's season after
which he was not named again in that game, for every later game up to and including the next one he plays; or the
manual file. Everyone else keeps the recency order, so job losses and platoons are untouched. ESPN's play text has
injury notes from 2025 only (2014-2024: one, in 2023), so the fix changes 2025-2026 and nothing earlier: 6,658 of
817,118 player-game rows moved, and 515 absences moved back up the order. Sixty statuses changed with them (a man's
usual share counts only games where no one above him was out, and "above" now follows the restored order). The
leakage test gained two 2025 slates whose reports listed men out, and reads the report table as an input, filtered
at kickoff like every other.

**Rerun once, as Adam set it; nothing adjusted after.** The three tests, before and after (`avail_check_fix.csv`;
slope 1 = priced right; log-loss of those team-games' games, held out):

| test | version | team-games | standard p | pooled p | slope (90%) | log-loss |
|---|---|---:|---:|---:|---|---:|
| 1. reports era: Big 12 and ACC, listed out or doubtful, 2025-26 | before | 223 | 0.12 | 0.083 | 4.33 (1.59 to 7.06) | 0.6037 |
| | after | 274 | **0.008** | **0.002** | **3.70 (1.99 to 5.40)** | 0.5914 |
| 2. confirmation: injury-note absences, games with no Big 12 or ACC team, 2025-26 | before | 64 | 0.62 | 0.68 | −0.94 (−7.08 to 5.21) | 0.5696 |
| | after | 90 | 0.69 | 0.53 | 0.31 (−2.48 to 3.10) | 0.5466 |
| 3. diagnostic, 2014-24: starters out who came back to half their share (hindsight; never fed to the model) | before | 1,673 | 0.092 | **0.027** | 1.29 (0.55 to 2.04) | 0.5249 |
| | after | 1,663 | 0.071 | **0.026** | 1.23 (0.53 to 1.93) | 0.5249 |

Paired, after minus before on the same team-games: test 1, log-loss −0.0067 (−0.0103 to −0.0035), slope closer to 1
by 0.38 (−1.86 to +4.23); test 2, log-loss +0.0014 (−0.0045 to +0.0072), slope closer to 1 by −1.00 (−4.13 to
+4.04).

Verdicts, by the rules written before the numbers were seen:
1. **Reports era: fails.** Both binned tests fail and the slope's interval excludes 1. The fix priced more of these
   absences (223 team-games to 274) and the predictions on those games improved (log-loss −0.0067, its interval
   below zero), but reported absences still cost several times what is priced: where the model predicted 1 to 4
   points lost, the teams lost 11 to 12 more than today's model expected (± 3.3 to 3.9).
2. **Confirmation: inconclusive.** 91 team-games; the slope's change straddles zero by four points either way.
   Log-loss is not worse beyond noise.
3. **The diagnostic confirms the direction in seasons that played no part in finding it.** Starters who sat and
   came back cost about twice what was priced where the predicted loss was over a point (−2.2 predicted, −4.2
   actual ± 1.0, pooled p = 0.027). The fix does not touch these seasons (no notes, no reports), so its numbers
   barely move.

So the depth order was a real defect and fixing it helped, but it is not the whole of what the reports know. What
the rest is, nothing here has tested. The merge gate Adam set (this test passing) was not met; Adam waived it on Dec 3 (below).

**What the refit moved** (each group's weight, and how often the cap binds):

| group | before the depth fix | after it | with the known-injury weight |
|---|---:|---:|---:|
| QB | 0.677 | 0.709 | 0.713 |
| Running game | 0.937 | 0.918 | 0.917 |
| Receivers | 0.480 | 0.476 | 0.478 |
| Edge | 0.672 | 0.683 | 0.675 |
| Interior line (market) | 0.678 | 0.700 | 0.692 |
| Linebackers | 0.733 | 0.763 | 0.756 |
| Corners | 0.684 | 0.708 | 0.700 |
| Safeties (market) | 0.678 | 0.700 | 0.692 |
| Returners (market) | 1.709 | 1.703 | 1.703 |
| Bowl and playoff extra | 0.934 | 0.940 | 0.940 |
| Known-injury multiplier | — | — | 1.625 |

The cap binds in 32.1% of starter absences (9,057 team-games) against 31.7% (8,782) before, and 37.6% of
backup-only absences against 37.2%; over every team-game with an absence, 36.0% against 35.6%.

### The known-injury weight (Adam, Dec 3 2026)

**What it is.** An absence known before kickoff to be an injury (a report listing him out or doubtful, an earlier
game's injury note, the manual file: the same set the depth fix uses) counts at its group's weight times one
multiplier. **One multiplier, not one per group**, because the fitting labels exist only for offense: 2014-2024
starter absences where the man came back that season to at least half his usual share number 777 team-game-groups
at quarterback, 1,088 in the running game, 923 at receiver and 26 at returner, and none on defense (no defensive
data before 2024). The reports price defenders too (safeties 72 team-game-groups in the reports era, linebackers
64), and per-group weights would have left them nothing to fit on.

**How it was fit.** As the weights are: on 2014-2024 games only, y = the margin against the full-strength prediction
and the base absence term, z = the weighted term of the hindsight-flagged groups, y = (m − 1) z, ridge toward the
market's m from the same regression on the closing line, m ≥ 0, the ridge strength from leave-one-season-out
cross-validation (λ = 300), 90% interval from 1,000 bootstrap resamples of games, the market refit in each
(`avail.known_injury_fit`, `avail_known_injury.json`). The hindsight label never reaches a pregame input: in 2025-26
and live, "known" comes only from reports, injury notes and the manual file. In the held-out test each season's
fold refits m without that season.

**m = 1.625 (90%: 1.10 to 2.14)** on 1,515 games; the market's own is 0.785 (0.57 to 1.00). The results say a known
injury costs more than its group's weight credits it; the closing line priced it a little below the weight.

**The reports-era test, run once** (`avail_check_known_injury.csv`; the rule written before the number: both bin
tests p > 0.10 and the slope's 90% interval containing 1):

| | team-games | p, standard bins | p, pooled bins | slope (90%) | log-loss | verdict |
|---|---:|---:|---:|---|---:|---|
| depth fix | 274 | 0.008 | 0.002 | 3.70 (1.99 to 5.40) | 0.5914 | fail |
| depth fix + known-injury weight | 274 | 0.203 | 0.140 | **2.27 (1.26 to 3.28)** | 0.5870 | **fail** |

Both bin tests now pass and the slope fell from 3.7 to 2.3, but its interval still lies above 1: reported absences
still cost about twice what is priced. Where the predicted loss is past a point (82 team-games, pooled), −2.75
predicted against −6.84 actual (± 1.86). Per Adam's rule, nothing was adjusted after this run. The gate was then
waived (below).

### The reported-absence correction, and the waived gate (Adam, Dec 3 2026)

**The last pre-declared step, run once.** One more multiplier r, on the groups where a man absent was listed on a
report, on top of the known-injury weight, shrunk toward r = 1 (no correction): per game, the held-out prediction's
error against the home side's reported term minus the away side's, ridge on (r − 1) with its strength from
leave-one-week-out cross-validation inside the training season. Fit on 2025 and tested on 2026, then the reverse.
The rule, written before the run: it ships only if both held-out seasons pass all three tests
(`avail_reports.report_correction_test`, `avail_check_report_correction.csv`).

| held out | fit on | | r | team-games | p, standard | p, pooled | slope (90%) | passes |
|---|---|---|---:|---:|---:|---:|---|---|
| 2026 | 2025 | without | 1 | 139 | 0.551 | 0.128 | 2.83 (1.22 to 4.43) | no |
| 2026 | 2025 | **with** | 1.25 | 139 | **0.072** | 0.206 | 2.25 (0.97 to 3.54) | **no** |
| 2025 | 2026 | without | 1 | 135 | 0.789 | 0.668 | 1.84 (0.56 to 3.12) | yes |
| 2025 | 2026 | with | 2.44 | 135 | 0.764 | 0.837 | 0.86 (0.34 to 1.38) | yes |

**Fails**: on 2026 the corrected model misses the standard bins (0.072). The two seasons' fits disagree by a factor
of two (1.25 against 2.44): one season of reports is too few to pin the size down. As Adam set it, the correction
is left out and **the reports-era gate is waived**. Wherever a man is priced from a report, the page and the
connector say: "Reported absences are likely priced low: in 2025-26 they cost about twice this." (`M.reportLow`).
Finished games carry no per-man source, so the line appears on games still to be played.

**Known, for after the playoff: the running game's capped cases.** The 4,654 team-games where the cap bound beat the
model by +0.62 points (± 0.23). Adam: the cap stays as it is for now.

**Everything else after the refit.** The base weights moved by 0.01 at most ("What the refit moved", above). The cap rates did
not move: the multiplier changes no ΔG. 2026's held-out log-loss gain grew from −0.0022 to −0.0032 (−0.0058 to
−0.0006); calibration p = 0.85; leakage 16 of 16 slates; the seed check holds to 1e-9.

## Who is out before kickoff (live)

In order of trust; the largest applies when several do:

1. **Conference availability reports** (Big 12 and ACC, above): a listed man's latest status replaces every
   estimate below, at the rate men with that status and stage actually missed (check 7), net of the "available"
   rate; "available" is zero. A
   man listed out or doubtful also keeps his old place in the depth order. The SEC never: its parser stays behind a
   switch that is off and is never run.
2. **ESPN's college injury feed: not a source.** Retested Dec 3 2026 02:02 UTC, after Wednesday night's reports: the
   league feed holds three entries, the newest from November 2022, and Georgia's team feed (team 61) is empty.
3. **Carry-over** (`avail_carry.csv`): a man who missed the team's last k games, with no newer report, misses the
   next with probability: quarterback 65% (k = 1), 77% (2), 81% (3), 89% (4+); other offense 53%, 69%, 79%, 92%;
   defense 35%, 58%, 69%, 83%; specialists 68%, 82%, 88%, 94%. Fit on 2014-2025. (Refit Dec 3; the table committed
   before it predated earlier participation changes: fit on the participation just before the depth fix, it gives
   the same cases within two.)
4. **In-game injury notes** (every conference, Adam's substitute for the SEC; `avail_injury_notes.csv`): a man the
   play-by-play notes as injured who was not named again in that game missed the next game 21.9% of the time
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

**The reports in the cloud** (Adam, Dec 3 2026: option a). The repo is public, so the cloud never sees a report.
Each night the Mac seals the season's derived rows (player id, team id, game id, his midweek and game-day status,
the source label, and the vendor's own posting time where it gives one; the archive gives none) with AES-256 under a
key that lives in `~/.config/wce/cfb-reports.key` and in the repository secret `CFB_REPORTS_KEY`, and pushes the one
file to the data branch `cfb-reports` (`avail_reports.sh`). The refresh opens it into the table the model reads
(`cloud_run.sh` `report_table`; `avail_reports unseal`). No key, no file, or a file that will not open: the refresh
warns and the model runs on its other signals. The raw report archive stays on the Mac and is never committed.
`refresh_check --with-reports` runs the clean room through the same seal and open.

**The prediction log** (Adam, Dec 3 2026). Every pregame win chance the site publishes is logged with the time it
was published (`pipeline/cfb/predlog.py`): after each refresh, the cloud reads back the games file the page loads
and appends, for each game still ahead whose numbers changed, the chance with absences, the chance at full
strength and each side's priced absences, to `data/cfb-predictions/<season>.jsonl`, committed with the refresh.
The last row before kickoff is what the page showed at kickoff, and git's history is its timestamp. `predlog score`
grades each game's last pregame row against the result, regular season apart from bowls and the playoff: the bowls
and the playoff become a test no fit has seen. It starts with the first refresh after merge.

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

Check 10, the live dry run (`avail_check_dry_run.csv`), Dec 3 2026 (rerun ~02:45 UTC with the known-injury weight): every coming game, from the
Initial reports (Big 12 published Dec 1, ACC Dec 2), carry-over, injury notes and the manual file (empty). Win
chance for the home team at full strength and with this game's absences; ΔR is each side's expected adjustment.

| game | full strength | with absences | ΔR home | ΔR away | what moves it |
|---|---:|---:|---:|---:|---|
| Wake Forest at Miami (ACC) | 51.6% | 52.9% | −0.03 | −0.59 | Wake: RB Ty Clark III out (report; a known injury, at the multiplier), and QB Gio Lopez probable (4.6% out) |
| Texas Tech at Utah (Big 12) | 65.0% | 65.1% | 0.00 | −0.06 | Texas Tech: three questionable at 43%, WR Jalen Jones out; Utah's listed men cost nothing |
| Indiana at UCLA (Big Ten) | 34.5% | 33.7% | −0.38 | −0.03 | UCLA: LB Jalen Woods missed two (58%) |
| Texas at Georgia (SEC) | 73.7% | 73.8% | 0.00 | −0.05 | carry-over only |
| North Texas at UTSA (American) | 55.7% | 58.3% | −0.51 | −1.60 | North Texas QB Tayven Jackson missed two (77%, −2.1 if out) |
| San Diego State at Boise State (Mountain West) | 81.9% | 82.3% | −0.01 | −0.21 | |
| Jacksonville State at Liberty (C-USA) | 86.8% | 86.5% | −0.21 | 0.00 | |
| Toledo at Buffalo (MAC) | 29.5% | 29.2% | −0.14 | 0.00 | |
| Louisiana Tech at Georgia Southern (Sun Belt) | 51.5% | 51.5% | 0.00 | 0.00 | nobody listed out |
| North Dakota State at New Mexico | 79.7% | 80.3% | 0.00 | −0.33 | |
| Navy at Army (Dec 12) | 44.1% | 44.1% | 0.00 | 0.00 | nobody listed out |

The Big 12 and ACC rows are the reports at work: 169 listed men on those four teams' depth lists, 19 priced out. A
reported man the model cannot see a role for (a lineman, a man with no recent snaps) is listed and costs nothing.
Where a side's ΔR grew from the first run (Wake, UCLA, UTSA, New Mexico's opponent), a man known hurt before
kickoff is now priced at the known-injury multiplier.
The Mac's nightly job (`pipeline/cfb/avail_reports.sh`, launchd `com.wcehoops.cfb-reports`, 11:40pm ET = 04:40 UTC;
built, installed after merge) reads each midweek update the night it is posted, guard first. Game-day reports go up
about two hours before kickoff, which is outside the 01:00-06:45 UTC window for every game but the latest night
kickoffs, so live the model mostly runs on the last midweek report (Update 2, Friday night). History has the
game-day reports from the archive.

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
13. The offensive line term is left out (no linemen in play-by-play; in the two report seasons, linemen out do not
    move the margin: nothing to fit).
14. A man known to be hurt before kickoff keeps his last-played depth position (Adam, Dec 3 2026); rerun once and
    reported, not tuned.
15. Report statuses are priced net of the "available" rate, p = (rate − base) / (1 − base): available is zero
    (listed-available men were classed absent 6-8% of the time, which the model prices for no one), probable 4.6%,
    questionable 43%, out 97.8%.
