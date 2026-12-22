# Basketball study patterns

Each query below ran on the Data Room in December 2026. Change the stat keys and seasons; keep the filters. The card tables are long: one row per player, season and stat.

Two differences to remember:

- `nba.player_stats` has `value` and `qualified`. `cbb.player_stats` has `raw`, `adjusted` and `sample`; `qualified` is on `cbb.player_seasons`.
- NBA shares and rates come in their card units: `ts`, `efg` and `xefg` are fractions (.574), most other percentages are out of 100, and `shotmk` is in points of eFG%. College rates are all out of 100. Look at a few rows first.

## Does it repeat from year to year?

```sql
WITH p AS (
  SELECT player_id, CAST(left(season, 4) AS INT) AS y, value AS v
  FROM nba.player_stats
  WHERE stat = 'tp3' AND qualified AND season BETWEEN '2010-11' AND '2025-26')
SELECT COUNT(*) AS pairs, ROUND(corr(a.v, b.v), 2) AS r
FROM p a JOIN p b ON a.player_id = b.player_id AND b.y = a.y + 1
```

Split it by same team or new team before using it for a trade or a transfer. Leave the season in progress out.

College, with the qualified flag from the other table:

```sql
WITH p AS (
  SELECT s.player_id, CAST(left(s.season, 4) AS INT) AS y, s.team_id, COALESCE(x.adjusted, x.raw) AS v
  FROM cbb.player_seasons s JOIN cbb.player_stats x USING (season, player_id)
  WHERE s.qualified AND x.stat = 'usg' AND s.season BETWEEN '2013-14' AND '2025-26')
SELECT a.team_id <> b.team_id AS transferred, COUNT(*) AS pairs, ROUND(corr(a.v, b.v), 2) AS r
FROM p a JOIN p b ON a.player_id = b.player_id AND b.y = a.y + 1
GROUP BY 1
```

## What moved a player's true shooting?

Shot quality and shot-making add up to eFG%, so pull them together for both seasons.

```sql
SELECT season, stat, value, low_sample
FROM nba.player_stats
WHERE player = 'Shai Gilgeous-Alexander' AND season IN ('2025-26', '2026-27')
  AND stat IN ('ts', 'efg', 'xefg', 'shotmk', 'ftr', 'ft', 'usg', 'pts')
ORDER BY stat, season
```

`efg` = `xefg` + `shotmk` / 100. In college use raw `efg` minus raw `shotmk`, both out of 100; `shotmk` covers recent seasons only.

## Who changed most this season?

Compare players qualified in both seasons and not low sample in either, then rank by the change. Ranking makes the top of the list partly luck, so pull each one toward last season (settle points in `basketball-analyst`) before writing about him.

## College to the NBA

`cbb.pro_links` has `cbb_player_id`, `nba_player_id` and `last_college_season`. Cast `nba_player_id` to VARCHAR to join `nba.player_stats`. Take the first qualified NBA season with `ROW_NUMBER()`. Only players who earned an NBA role are in it: say so.

## Before and after, in one season

Use `nba.player_games` or `cbb.player_games` with a date split. Fix the date from outside the data (a trade, a return from injury), never from where the change looks largest. Use `savant_analyze` `compare` with games as rows, and compare the same dates for the rest of the league.

## Two men on the floor

Use `nba.coaching_stints` or `cbb.possessions` for four groups: both, only A, only B, neither. The pairing effect is (both − only A) − (only B − neither). Report possessions in all four. If any has fewer than about 300, call it a clue.

## Five questions before you report

1. How many rows, players and seasons, and how many were dropped?
2. Is the season filter right (`COUNT(DISTINCT season)`)?
3. Does it hold on the seasons you didn't look at?
4. What plain explanation did you rule out, and which can't you?
5. Would the baseline have said the same thing?
