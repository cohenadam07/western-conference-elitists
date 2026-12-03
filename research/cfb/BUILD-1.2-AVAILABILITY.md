# Prompt: CFB Savant 1.2.0, player availability in the ratings and win probabilities

*For Claude Code, opened in `/Users/adamcohen/western-conference-elitists`. Inputs:*
- *This prompt, at `~/College-Football-Savant/BUILD-1.2-AVAILABILITY.md`.*
- *In the repo: `COLLEGE-FOOTBALL-SAVANT.md`, `research/cfb/` (including `BACKTEST.md`), `pipeline/cfb/`, and the CFB Savant page, data and connector files as they are on `main` today.*

*Written Dec 2, 2026.*

---

## Why this build

CFB Savant's power rating, pregame win probabilities and playoff odds never know who is playing. Every team is treated as full strength every week. Measured in the Data Room on Dec 2 (regular season 2014–2025 unless noted; "the closing line" is the market's closing spread turned into a win chance):

| Situation | Games | CFB Savant said | Closing line said | Team won |
|---|---|---|---|---|
| Team started someone other than its usual QB | 2,256 | 40.3% | 38.3% | 31.5% |
| Our win chance 25+ points above the line | 238 | 54.3% | 21.6% | 22.3% |
| Bowls and playoff, our win chance 5–15 points above the line | 214 | 54.4% | 45.4% | 43.0% |
| Team's leading receiver (top 20% of leaders by EPA per game) had no targets | 109 | 47.4% | 45.4% | 47.7% |
| Team's leading rusher (top 20%) had no carries | 98 | 58.9% | 59.2% | 58.2% |
| 2 or 3 of the team's top 3 receivers had no targets | 237 | 50.2% | 49.9% | 60.8% |
| Same, plus the top rusher had no carries | 19 | 51.9% | 51.4% | 42.1% |

What this says, and doesn't:
- Quarterback changes are a large, proven miss, and even the closing line priced only a small part of it (likely because coaches hid QB news before availability reports existed).
- For other positions, these crude cuts show little on average. They define "top player" with full-season hindsight and treat "no touches" as "didn't play", so they size the question without answering it. **This build answers it properly**, with player values known before kickoff, a depth chart that refills, and weights fit and tested out of sample.
- In 2026 to date, our pregame win probability picked 73.4% of FBS winners vs 74.7% for the closing line (Brier .181 vs .173). Absences are not the whole gap, so don't promise that this build closes it.

## Adam's decisions (Dec 2, 2026)

1. **Every position counts, weighted by the individual player.** Missing a star costs more than missing an average starter. Missing several players at one position stacks: a team without its top three receivers and its top back has to come out weaker than a team missing one of them.
2. **It must be mathematically sound.** Every weight comes from data, is tested on seasons it wasn't fit on, and is reported with its uncertainty. Nothing is set by hand to look right.
3. **The season power rating becomes a full-strength rating.** A team isn't marked down for games its stars missed.
4. **The résumé keeps its meaning:** a win counts no matter who played. Its schedule strength uses opponents' full-strength ratings, and the bubble team is the 12th-best team by full-strength rating.
5. **The page shows both numbers:** full strength, and with this game's absences, with who is out and how much each one moved it.
6. **Savant value and All-Savant don't change.** Missed games already count there (the same rule Football Savant uses for NFL injuries).
7. **Free data only.** CFBD stays inside its 300-calls-a-month budget and ledger.

## Ground rules

1. **Data correctness before UI.** Print one real sample from every new source before wiring it.
2. **Worktree:** `git fetch origin && git worktree add .claude/worktrees/cfb-12 -b cfb-1.2-availability origin/main`. **Don't merge.** Adam reviews. Connector changes need his approval before merging (standing rule).
3. **Disk and memory:** stop if free space would drop below 8 GB. Process seasons in batches; the Mac has 8 GB of RAM.
4. **Read before writing:** read `COLLEGE-FOOTBALL-SAVANT.md`, `research/cfb/BACKTEST.md` and the rating, résumé and simulator code in `pipeline/cfb/` first. Extend them; don't rewrite them. Check what the live page and connector already have before adding anything.
5. **Save usage:** no subagents unless a step truly needs parallel research; don't re-read unchanged files; print summaries, not whole tables.
6. **Closing lines are internal only.** They are used as a yardstick and as the prior below. They never appear on the page or through the connector.
7. **Availability reports:** show a player's status with a short source label ("SEC availability report, Fri"). Never republish the report documents themselves. Respect each site's robots rules.
8. **Never ship a number that failed a check.** If a check fails, find the cause, fix it and rerun.

---

## 1. The model

All values are in expected points per game against an average FBS team, the power rating's own units.

### 1a. Player values, as of before each game

- Each player's value per opportunity comes from the existing Savant value machinery, **computed only from plays before that game** (time-sliced), shrunk toward its prior with the existing settle points.
  - Opportunities: dropbacks (QB), rushes (RB and QB runs), targets (WR, TE, RB receiving), team defensive plays (defenders), kicks (K, P), returns (returners).
- **Players with little or no college sample** (freshmen, backups, walk-ons) get a prior from their recruiting composite, class and position, fit on history: what players with that profile produced once they played. A transfer's prior starts from his old school's opponent-adjusted value.
- Below a minimum sample, the prior carries the value; above it, the player's own number takes over at the settle-point rate. Report the prior fit (one table by position and star rating).

**Correction (Adam, Dec 2, 2026): use rates, never totals.**
- Savant value is an accumulated total (value per play × plays), so a backup who has barely played has a near-zero total no matter how good he is.
- **Every player value in this build is a rate per opportunity** (per dropback, rush, target, team defensive play, kick or return).
- A player's worth in a game = his rate × the opportunities he'd get in that game. **Never subtract one player's season Savant value from another's.**
- This applies to defense too: a missing defender's cost = (backup's rate − starter's rate) × team defensive plays per game.
- Players with little or no sample get a prior rate from recruiting composite, class and position; transfers start from their old school's opponent-adjusted rate.
- **Fit that prior only on players who actually stepped in for a missing starter**, not on everyone with that profile, because backups are backups for a reason. Report the prior fit by position and star rating, and check it on held-out fill-in games.
- With zero snaps the prior alone sets the rate; as he plays, his own rate takes over at the settle-point rate.

### 1b. Position groups and the depth chain

Groups:
- **QB**
- **Rushing:** RBs plus designed QB runs
- **Receiving:** WR, TE and RB targets in one pool, because targets flow across all three
- **OL** (a unit; see 1d)
- **EDGE, DL, LB, CB, S/extra DB**
- **K, P, returners**

For each team and game:
1. **Full-strength slots.** The group's opportunities per game and each player's share, from season-to-date usage with extra weight on recent games. Order the players by usage (the depth chart the coach actually uses).
2. **Group value** = Σ (share × value per opportunity) over the players filling the slots.
3. **When players are out, the slots refill.** Their shares go to the remaining players and, past the last measured player, to a replacement-level player at the position.
   - **How the shares move is measured, not assumed.** Test at least two rules on 2014–2025 games where a player with a big share didn't play: (a) everyone moves up one spot in the depth order; (b) the missing share is spread over the remaining players in proportion to their shares, with a fixed part going to the next man up. Keep the rule that best predicts where the targets and carries actually went, and report the comparison.
4. **ΔG for the group** = group value with this game's lineup minus group value at full strength. This is what makes absences stack: with three receivers out, the slots fill with the 4th, 5th and 6th receivers and replacement level, so the drop is much bigger than three single absences measured one at a time.
5. **A missing player can't make the team better.** ΔG is capped at zero. Report how often the cap binds; if it's more than 2% of absences, the values are too noisy and need more shrinkage.

### 1c. From groups to points

- **ΔR (team, game)** = Σ over groups of w_group × ΔG_group, plus the OL term.
- **The w are conversion factors.** They turn credited expected points into points actually lost: a receiver's EPA is partly his quarterback's and line's work, and his targets go to someone else. Every w is ≥ 0.
- **Predicted margin** = (full-strength rating + ΔR) for one team − the same for the other + home field.
- **Win probability:** use the existing margin-to-probability map, refit only if calibration needs it.

### 1d. Offensive line

- College play-by-play never names linemen, and there are no individual OL values. The OL term is: w_OL × (number of starting linemen out).
- Starters come from ESPN depth charts if ESPN serves them for college (test first), otherwise from the linemen named in availability reports and team rosters.
- w_OL can only be fit from the availability-report era (Big Ten 2023 on, SEC 2024 on, Big 12 and ACC 2025 on). Fit it there, with the prior below.

### 1e. Defense

- Defensive values are per team defensive play, and starters play most snaps. A missing defender's cost = (backup's value − starter's value) × team defensive plays per game, with the backup being the next player at that position by games played.
- **Fit the defensive weights on 2024 on only**, when stat crews log tackles fully, plus charted tacklers from 2025 week 9. Earlier seasons fit the QB, rushing and receiving weights only.

## 2. Fitting the weights

1. **Who played, historically.** Passers, rushers and targets from play-by-play; defenders from credited plays (2024 on) and charted tacklers; OL and everyone else from availability reports where they exist.
   - **"No touches" isn't always "didn't play".** Count a player as absent only when, given his usual share, the chance he'd get zero opportunities while playing is under 5% (Poisson on his expected opportunities that game). Players below that threshold are "unknown", not absent. Report how many player-games each class holds.
2. **The regression.** For every FBS-vs-FBS game, 2014–2025: actual margin − predicted full-strength margin = Σ_group w_group × (ΔG_team − ΔG_opponent) + noise. Bowls and playoff games get their own indicator, because opt-outs behave differently.
3. **The prior: what the market priced.** Run the same regression with the closing spread in place of the actual margin. Its weights are each group's prior mean. Fit the real weights with that prior (ridge toward the prior, or a Bayesian fit with normal priors truncated at zero). The prior's strength comes from leave-one-season-out cross-validation.
   - So **every position counts:** a group with thin data stays near what the market priced, and a group with strong evidence moves to what the results show.
4. **Report every weight** with its 90% interval, its market-implied prior, the number of games with an absence in that group, and a plain-language line ("losing a starting QB of average value for his backup costs about X points").

## 3. Who is out before kickoff (live)

In order of trust:
1. **Conference availability reports.** SEC (since 2024), Big Ten (since 2023; four reports a week for conference games in 2026), Big 12 and ACC (since 2025). Plus the College Football Playoff's reports for playoff games (required since 2025-26).
   - Parse each conference's designations. Map names to roster ids (≥ 98% matched in a 20-report sample per conference, or stop and report).
   - **Turn each designation into a probability of playing, fit from the reports era** (did "questionable" players actually play?). Don't assume the labels' own percentages.
2. **ESPN's college football injury data,** if ESPN carries it for college. Test it; skip it if it's empty.
3. **The carry-over default.** A player who missed the team's last game, with no newer report, is presumed out with the probability fit from history (how often a player who missed one week also missed the next, by position and by how many games he'd missed).
4. **Bowls:** players who entered the transfer portal (CFBD portal data, 2021 on) before the bowl are presumed out with a probability fit from 2021–2025 bowls.
5. **Manual facts file:** `pipeline/cfb/manual/availability_overrides.csv` for documented facts no feed carries: bowl opt-outs, draft declarations, suspensions. **Every row needs a source URL.** The file never holds weights or adjustments.

**Uncertain availability is handled by averaging scenarios, not players.** Draw each listed player's availability from his probability, compute the win chance for each draw (at least 2,000 draws), and average. Because absences stack, plugging in a "75% of a player" gives the wrong answer.

## 4. The full-strength rating

- When fitting each team's season rating, adjust each game for the absences that actually happened on both sides. A team isn't marked down for games its stars missed, and beating a team without its quarterback counts for less in the rating.
- **For predictions:** full-strength rating + ΔR for that game.
- **Résumé:** unchanged method; its schedule strength uses opponents' full-strength ratings, and the bubble team is the 12th-best full-strength team.

## 5. Where it applies

- **Pregame win probability** everywhere it appears: team pages, schedules, `cfb_game`.
- **Playoff odds simulator.**
  - Future games use full-strength ratings plus that game's expected absences.
  - Season-ending injuries persist.
  - Shorter absences return on the fitted carry-over probabilities.
  - Bowl and CFP opt-outs come from steps 3.4 and 3.5.
- **Not:** Savant value, All-Savant, the Savant Heisman.

## 6. The checks (all must pass, on seasons the weights weren't fit on)

1. **No leakage.** Every input to a game's prediction is dated before kickoff: player values, depth order, reports (the last one published before kickoff). Unit-test 50 random games.
2. **Held-out accuracy.** Leave-one-season-out for 2014–2025, then 2026 to date as a final holdout. Compare log-loss and Brier, adjusted vs today's model:
   - overall
   - games with any absence
   - QB-change games
   - games with 2+ absences in one group
   - bowls and playoff games
   - games with no absences (must not get worse beyond noise)
3. **Calibration by decile** of the adjusted win probability.
4. **Every group earns its place.** If adding a group's adjustment worsens held-out log-loss, that group falls back to its market-implied weight rather than to zero, and the report flags it.
5. **The stacking table.** Held-out games by the number of absences in one group (0, 1, 2, 3+), predicted vs actual win rate and margin. This is the direct test of "missing his top three receivers has to matter".
6. **The refill rule** (1b.3) vs where opportunities actually went.
7. **Designation probabilities** calibrated against who actually played.
8. **The full-strength rating** predicts held-out games at least as well as today's rating.
9. **Against the closing line (internal only):** how much of our gap to the line the adjustment closed, overall and in QB-change games.
10. **A live dry run** on this week's conference title games, and on the bowl and CFP games once they're set: who's listed, ΔR per team, both win chances.

Write the results to `research/cfb/AVAILABILITY.md` in plain language: numbered, no jargon without a one-line definition.

## 7. Pages and connector

- **Team page: an Availability panel.**
  - Who is out or listed, with status, source label, his value and the points he costs.
  - The rating shown as "Full strength +X.X · This week +Y.Y".
- **Schedule rows and game views:** "61% at full strength → 48% this game", with the absences behind the change.
- **Playoff section:** odds use the adjusted ratings. One explainer line: who's out now changes the odds; the résumé doesn't change.
- **Explainer for the method,** in plain language:
  - Each player is worth what he adds over the man who replaces him.
  - The size of each position's effect is learned from a decade of games, starting from what the betting market priced.
  - Everything is tested on seasons the model never saw.
- **Connector, prefixed `cfb_`.**
  - Add availability to `cfb_game`, `cfb_team_profile`, `cfb_team_rankings` (full-strength and this-week ratings) and `cfb_playoff_field`.
  - Add a `cfb_availability` tool (team or game).
  - Same rules as every tool: data date, source labels, a link.
  - Extend `tools/savant-cfb/check.mjs` so every connector value matches the page's own math.
  - **Adam approves connector changes before merge.**
- **Refresh.** Pull reports on report days during the season: every 2 hours from Thursday noon ET through Saturday night, plus the existing daily and Sunday runs. Commit only when data changed. Add a freshness alarm for each conference's reports.
- **Version 1.2.0,** with a What's New line: "CFB Savant 1.2.0: win probabilities and playoff odds now account for who's out, at every position."

## 8. Build sequence

| Step | What | Checks before its output is used |
|---|---|---|
| 1 | Setup: worktree, read inputs and existing code, confirm current version | — |
| 2 | Historical participation and the absence rule (2a.1) | Class counts reported |
| 3 | Time-sliced player values and the recruiting prior | Prior fit table; leakage unit test |
| 4 | Depth chains, refill rule test, ΔG per group | Refill comparison; cap-binding rate under 2% |
| 5 | Availability reports: scrapers and parsers for 4 conferences + CFP; ESPN test; portal and carry-over rules | ≥ 98% name match per conference; designation calibration |
| 6 | Market-implied priors and the weight fit | Weights, intervals, priors, counts reported |
| 7 | Full-strength ratings 2014–2026 | Check 8 |
| 8 | Held-out evaluation | Checks 2–6, 9 |
| 9 | Simulator and résumé wiring | Field still obeys every rule; odds sum correctly |
| 10 | Site files, page panels, explainers; desktop and phone | Every value matches the data files; no JS errors; no sideways scroll at 375 px |
| 11 | Connector and its check | Extended check passes |
| 12 | Refresh workflow changes; a dry run on a GitHub runner | Refresh of 2026 matches the full build |
| 13 | Live dry run on the title games | Check 10 |
| 14 | `AVAILABILITY.md`, `COLLEGE-FOOTBALL-SAVANT.md`, version 1.2.0, What's New; push; open a PR; Vercel preview link | `check:savant`, `check:whats-new` pass |

## 9. Review list for Adam (plain language, in the PR)

1. Each position's weight in points, with its range, next to what the market priced.
2. The stacking table: does losing several players at one position hit as hard as expected?
3. How much better the win probabilities got on held-out seasons, overall and in QB-change, multi-absence and bowl games.
4. Any group that fell back to its market weight, and why.
5. The full-strength ratings' biggest movers this season, with the absences behind each.
6. Report coverage by conference, and anything that failed to parse.
7. This week's title games: both win chances for each team.
8. Every judgment call made during the build.
