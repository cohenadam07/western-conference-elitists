---
name: roster-fit
description: Judge who fits next to whom in the NBA or men's college basketball - best partners for a player, what a roster is missing, whether a trade, signing or transfer fits, why a pair or lineup works. Uses player quality first, then skills that overlap or complement, then tested lineup evidence with its sample. Use for fit, pairing, lineup, roster building and "who should they get" questions.
---

# Roster fit

The honest finding first: **who the players are matters far more than how their types match.** Most fit talk is stronger than its evidence. Say what the data supports and label the rest as basketball judgment.

## What WCE has tested (NBA)

- Adding up the five men's BPM explains about 24% of how a five-man unit does (7,426 units of 100+ possessions, on seasons held out). Adding six popular pairing ideas (two bigs, a big with two shooters, two creators, a creator with two shooters, two pass-first guards, three guards) improved it by nothing.
- Over whole team-seasons, the mix of skills does add a little: 66% of the difference between teams explained against 60% from individual impact alone, on seasons held out. Ideas that added nothing there include a slasher with spacing, a rim protector with a point-of-attack defender, and variety of player types.

So never say "a stretch big beside a rim runner is worth X points". There is no such number.

In college, WCE's coach and player match is a similarity score. It was tested on transfers and did not predict who would do well.

## The order of work

**1. Quality.** How good is each player, on a level that lasts? Use `basketball-analyst`. A better player who fits a little worse is usually the better pick. Say so when it applies.

**2. What each one does with the ball and without it.** From the cards:

| Question | NBA stats | College stats |
|---|---|---|
| Who uses possessions? Five men share 100% | usage, self-creation, time of possession, drives | usage, assist %, unassisted makes |
| Who spaces the floor? Volume and accuracy | 3-point rate, catch-and-shoot 3-point %, off-ball gravity | 3-point rate, 3-point % over his career, free throw % |
| Who finishes and rolls? | rim frequency and FG%, screen assists | rim share, rim FG% |
| Who protects the rim and who guards the ball? | rim FG% defense, blocks, matchup difficulty, versatility | block %, steal %, fouls |
| Who rebounds? | offensive and defensive rebound % | the same |

**3. Overlap and gaps.** Two things are close to arithmetic: usage has to come from someone, and shots at the rim need a defender pulled away from it. Say who gives up the ball, and whether his other skills hold up without it (catch-and-shoot, cutting, defense). For "what are they missing", take the team's weakest four factors and shot diet first, then look for skills that fix them.

**4. Lineup evidence, if they have played together.** `nba_lineups` (pairs and fives, 2018-19 on), `nba_player_splits` with `with_without`, `cbb_lineups` (2024-25 on).

- Always give possessions, for every season and every split you quote, and use the sample-adjusted net, not raw.
- A number needs roughly this many possessions before it counts for half: NBA five 843, NBA pair 1,221; college five 800, college pair 1,800. College fives rarely get there.
- Compare the pair with each man **without** the other, not with the team average. Two stars look good together because each is good.
- Shares of shots, assists and rebounds settle much sooner than net rating. If a partner changes where a star's shots come from, that is better evidence than the scoreboard.
- A man who shoots better beside a star but uses fewer possessions has not simply been "made better": an easier job raises efficiency too. Give both numbers and don't write that one man causes the other's shooting.
- Starters face starters and share the floor with starters. Say so.

**5. If they have never played together,** there is no lineup evidence. Say that. Argue from skills that travel: shot diet, rebounding, blocks and passing do; usage, scoring and on/off don't. Then name a comparable the data can show, if there is one.

## Finding candidates

- State the need as stats with floors ("40% of shots from three, 36% on 300 attempts, league-average rebounding for a forward").
- Pull lists with `nba_leaderboard` or `cbb_leaderboard`, with their sample filters on. Where the connection has it, `savant_query` filters on several stats at once.
- NBA: check salary, age and injury. For a signing or extension, `nba_contract_value` prices a new deal of 1 to 5 years, with a range; it does not know fit. In college: class, eligibility left if a source gives it, schedule level, and the usual drop in role when a player moves up.
- Give three to five names, each with what he fixes and what he costs. Never claim a player is available without a source.

## NBA or college?

- **NBA:** more evidence, so weigh minutes together, tracking and matchups. Playoff fit is a separate question: ask who opponents would attack.
- **College:** rosters are new every year, so fit is mostly a forecast. Weigh class, level change and role. The player pool is Guard, Wing, Forward and Center, and rebounding and rim protection carry over best.

## Answer

Verdict first, with *settled*, *likely* or *judgment*. Then quality, the overlap or gap, the lineup evidence with possessions, and the biggest risk. Keep tested findings and basketball judgment in separate sentences.
