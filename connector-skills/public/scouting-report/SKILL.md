---
name: scouting-report
description: Build a WCE scouting report on one player (NBA, college basketball, International, NFL or college football) from WCE Savant data - strengths, weaknesses, role, trend, comps and what to watch, every number with its pool. Use when someone asks to scout, break down, evaluate or write up a player.
---

# WCE scouting report

A scouting report answers: what is this player, what does he do well, what holds him back, and is it changing. Build it only from WCE connector tools, and follow the `read-savant-numbers` rules (pools, low samples, not tracked, data date, page link). For an NBA or college basketball player, use `basketball-analyst` for how many seasons to weigh and what lasts, `what-drives-production` to explain a change, and `roster-fit` for who suits him.

## 1. Pin down the player

- Use the sport's search tool (`nba_search_players`, `cbb_search_players`, `intl_search_players`, `nfl_search_players`, `cfb_search_players`) and take the id.
- If several players match, list them with team and season and ask which one.
- Default to his latest season for what he does now. For how good he is, never rest a report on one season of shooting if he has others: pull his career too.
- If the season is young, pull last season as well and say how much each one counts.

## 2. Pull the data

| Sport | Core calls | Add when useful |
|---|---|---|
| NBA | `nba_get_player_profile`, `nba_player_career` | `nba_player_splits` with `view` = `shots`, `play_types`, `with_without` or `months`; `window: l10` or `l25` for recent form; `pool: same_age_position` for a young player |
| College basketball | `cbb_get_player_profile`, `cbb_player_career` | `cbb_player_splits`, `cbb_shot_chart` (2025-26 on), `cbb_coaching_fit` for a transfer or a draft question |
| International | `intl_get_player_profile`, `intl_player_career` | `intl_player_splits`; `intl_country` for national team context |
| NFL | `nfl_get_player_profile`, `nfl_player_career` | `nfl_player_splits` with `view` = `target_map`, `route_tree`, `throw_map` or `rush_map`; `nfl_player_games` for recent form |
| College football | `cfb_get_player_profile`, `cfb_player_career` | `cfb_player_splits`, `cfb_nfl_comps` |
| Draft prospect | `nba_draft_get_prospect_profile` | `wce_get_big_board` for WCE's own ranking |

Keep it to the calls the question needs: a quick take is one profile call, a full report is three to five.

## 3. Write it

Use this shape, in plain sentences:

1. **The verdict** in one or two sentences: role and level ("a high-volume rim attacker who is a 90th-percentile finisher among guards but a below-average shooter").
2. **Strengths:** the 3 to 4 best settled stats, each with value, percentile and pool.
3. **Weaknesses:** the 2 to 3 lowest settled stats, same format.
4. **Role and context:** minutes, usage, position group, age (NBA) or class (college), team situation, and in college the schedule he faced and whether he transferred.
5. **Trend:** career arc or recent window vs season, only where the change is bigger than noise and not low sample. Say what drove it (role, shot quality or shot-making) and whether that part tends to last.
6. **Comps:** if the profile returns comps, name two or three and what they share.
7. **Fit,** if asked or useful: what he needs around him, labelled as judgment unless lineup evidence backs it.
8. **What to watch:** one or two things that would change the verdict.
9. **Data through** date and the wcehoops.com link.

Leave a section out rather than fill it with a low-sample or untracked number, and say why it's missing.

Before sending, run the `check-numbers` skill on the report.
