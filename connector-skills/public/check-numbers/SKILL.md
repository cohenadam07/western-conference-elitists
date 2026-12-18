---
name: check-numbers
description: Check every number in a WCE (wcehoops.com) answer before it is sent - run wce_check_numbers on each one (traced to the tool result it came from, with the right player, season, window, unit and pool), recompute derived numbers with a tool, and prove superlatives. Use as the last step of any answer that states a number from the WCE connector.
---

# Check the numbers before sending

A wrong number in a WCE answer is worse than no number. Run this check on the finished draft, every time, before it is sent. It applies to every number: stats, percentiles, ranks, ages, salaries, records, dates, counts and differences.

## 1. List every number in the draft

Go through the draft sentence by sentence and list each number, including the ones in words ("a top-five guard", "twice as many", "his best season", "first since 2019").

## 2. Run `wce_check_numbers`

Send every number in one call (up to 25). For each one give:

- `tool` and `args`: exactly the call the number came from.
- `stat`: the stat's key or label as the result writes it (`ts`, "True shooting %"), or a field name such as `points`.
- `who`: the player or team, whenever the result is a list (a leaderboard, a roster, a game).
- `value`, `percentile` and `pool`: as the answer writes them ("36.8%", 59, "among guards").

The tool runs each source again and compares. Its verdicts:

- **pass**: the data, rounded as the answer shows it, is that number, and the percentile is right in the pool named.
- **wrong**: fix the number to what the note says, or take it out. The note says when a percentile is right but belongs to another pool, which is the most common slip: one player's true shooting was 47th percentile league-wide, 53rd among guards and 65th on his team's own leaderboard, on the same day.
- **not found** or **not tracked**: the number is not in that result. Find the tool that holds it and check again, or take it out. Never keep it.
- **not checked**: the source could not be run just now. Say plainly in the answer that the number is unverified.

Check again after fixing. Send only when every number passes or is gone.

## 3. What the tool can't check

- **Derived numbers** (differences, sums, ratios, "up from", "twice as"): get them from a tool that computes them (`savant_query`, a leaderboard, or for founding members `savant_sql`) and check that result; or check each input and show both in the answer (".574 against .643"). Never average percentiles.
- **Superlatives** ("best", "only", "leads the league", "first since", "career high", "top five"): need a result that shows the whole group, such as a leaderboard, a career table or a query. Check the row with `who`. If no result shows the whole group, soften it to what the data shows or take it out.
- **Context**: say "low sample" where the tool's note says so; never write a stat that is not tracked as zero; give the data date the tool returns.
- **Facts from outside WCE** (injuries, trades, awards, records): use `nba_injury_report`, `wce_get_news` or the profile's contract section, or say plainly that it is not from WCE data and was not checked.

## 4. Send

The answer ends with the data date and the wcehoops.com link, as `read-savant-numbers` says. If two WCE results disagree on a number, show both with their pools and dates; don't pick one silently.
