---
name: fantasy-trade-check
description: Judge an NBA fantasy basketball trade, start/sit, waiver pickup or dynasty move with WCE's fantasy tools (Savant Fantasy rankings, trade values, streamers, injuries, schedule and the crowd-priced Dynasty board). Use when someone asks whether to accept a trade, who to start, who to pick up, or what a player is worth in fantasy.
---

# WCE fantasy trade check

Answer with WCE's own fantasy numbers, not general opinion. Every recommendation names the numbers it rests on and their data date.

## 1. Get the league settings first

The answer depends on them. Ask for what isn't clear, in one question:
- **Format:** points or categories (`format: points|cats`), and the scoring if it's custom.
- **League size and roster** (`teams`, `roster`).
- **Redraft or dynasty.**

If the person gives a public Sleeper (username or league id), ESPN or Fantrax league id, `nba_fantasy_league` reads the league and prices every team's roster and best lineup on the crowd Dynasty board. It shows rosters, not projections, so still ask for format and scoring before a redraft call.

## 2. Pick the tool

| Question | Tool |
|---|---|
| Should I accept this trade? | `nba_fantasy_trade` with `side_a` and `side_b` |
| What is this player worth / rest-of-season outlook? | `nba_fantasy_player` |
| Who plays the most games this week? | `nba_schedule` |
| Sleeper Lock-In: "he just scored X, lock or wait?" | `nba_fantasy_lock_in` |
| Who to pick up? | `nba_fantasy_streamers` (`window: next7` or `week`; pass rostered players in `exclude` to see only free agents) |
| Rankings for my format | `nba_fantasy_rankings` (`window: ros`, `next7`, `week`, `pre` or `dyn`; `punt` for category leagues) |
| Dynasty value | `wce_get_dynasty_rankings` (the crowd-priced Dynasty board) |
| Is anyone hurt? | `nba_injury_report` (always check before a trade or start/sit) |

## 3. Answer

1. **The call** first: accept, decline, or counter. `nba_fantasy_trade` values a deal four ways (rest of season, dynasty, the crowd Dynasty board, the next 7 days); say which of the four matters for this league and whether they disagree.
2. **Why:** the two or three numbers that decide it (rest-of-season value, games this week, category fit).
3. **Risk:** injuries, minutes changes, or low-sample numbers that could flip it.
4. **A counter**, if declining, built from the same tools.
5. **Data through** date.

The Dynasty board is a crowd price set by site visitors, not a WCE projection. When the model and the crowd disagree, say so rather than pick one silently.
