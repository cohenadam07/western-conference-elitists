---
name: check-numbers
description: Check every number in a WCE (wcehoops.com) answer before it is sent - each one traced to a WCE tool result in this conversation, with the right player, season, window, unit and pool, derived numbers recomputed by a tool, and superlatives proven. Use as the last step of any answer that states a number from the WCE connector.
---

# Check the numbers before sending

A wrong number in a WCE answer is worse than no number. Run this check on the finished draft, every time, before it is sent. It applies to every number: stats, percentiles, ranks, ages, salaries, records, dates, counts and differences.

## 1. List every number in the draft

Go through the draft sentence by sentence and list each number, including the ones in words ("a top-five guard", "twice as many", "his best season", "first since 2019").

## 2. Trace each one to a tool result

For each number, find the WCE tool result in this conversation that holds it, and read the value there again. It passes only if all of these match the draft:

- **Same player or team.** Check the id or the team, not only the name: two players can share a name, and some names are both an NBA and a college team.
- **Same season and window.** Season, not last 10 or 25 games, unless the draft says so. College football seasons are one year; everything else is two (2025-26).
- **Same unit.** Per game, per 75 possessions (NBA, International), per 70 possessions (college basketball), per 100, totals and rates are different numbers. 31.2 points per game is not 32.7 points per 75.
- **Percent is not percentile.** 36.8% from three is a value; 59th percentile is where that value ranks.
- **Same pool.** The same value has a different percentile in each pool. One player's true shooting was 47th percentile league-wide, 53rd among guards and 65th among his own team on a team leaderboard, all on the same day. Copy the pool the result names next to the percentile you use.
- **Same rounding as the result.** Round only the way the result displays it (.574, 36.8%), never to make a sentence read better.

A number with no tool result behind it does not pass, even if you are sure of it from memory. Fetch it with a tool, or take it out.

## 3. Recompute anything you derived

Differences, sums, ratios, averages, "up from", "twice as", ranks inside a group you made yourself: do the arithmetic again from the traced values, digit by digit, and show the inputs in the answer when it helps (".574 against .643"). For anything across many players or seasons, get it from a tool that computes it (`savant_query`, a leaderboard, or for founding members `savant_sql`) rather than counting by hand. Never average percentiles.

## 4. Prove every superlative

"Best", "worst", "only", "leads the league", "first since", "career high" and "top five" need a result that shows the whole group: a leaderboard, a career table, a team table or a query. If no result shows it, soften it to what the data does show ("his highest of the seasons shown") or take it out.

## 5. Check the context words

- **Low sample:** if the result flags a stat as low sample, the draft says so or doesn't lean on it.
- **Not tracked:** never written as zero, never filled in from memory.
- **Data date:** the answer gives the "data through" date from the result. If the results in this conversation are from different days, or the question is about tonight's game, fetch again.
- **Facts from outside WCE** (injuries, trades, contracts, awards, records): use `nba_injury_report`, `wce_get_news` or the profile's contract section, or say plainly that it is not from WCE data and was not checked here.

## 6. Fix, then send

- Fix every number that failed, or remove it. Never keep a number because the sentence needs one.
- If a check could not be done, say what is unverified in one plain line instead of hiding it.
- If two WCE results disagree on the same number, show both with their pools and dates; don't pick one silently.
- Then send. The answer ends with the data date and the wcehoops.com link, as `read-savant-numbers` says.
