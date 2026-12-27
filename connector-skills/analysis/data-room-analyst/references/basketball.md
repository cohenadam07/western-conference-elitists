# Basketball in the Data Room

Run `dictionary` for anything not listed here; this covers the tables most analysis uses and what has tripped queries up.

## NBA

| Table | Grain | Use it for |
|---|---|---|
| `nba.shots` | one row per field-goal attempt, 1996-97 on, regular season only | shot diet, location, shot type (`action`), zone, x/y in tenths of a foot |
| `nba.coaching_stints` | one row per stretch with the same ten men, 2002-03 on | who was on the floor (`home5`, `away5`) |
| `nba.player_games` | player-game | box scores, minutes, absences, cross-checks |
| `nba.games` | game, 1996-97 on | both game ids (`gid` = ESPN, `nba_gid` = NBA), `type` (`RS` regular season, `PO` playoffs, `PI` play-in), teams, score, possessions |
| `nba.player_stats` | player-season-stat, 1979-80 on | every NBA Savant card stat with `value`, `pct_league`, `pct_position`, `low_sample`, `qualified` |
| `nba.player_seasons` | player-season | position group in `pos` (Guard, Wing, Forward, Center), age, experience, per-game line |
| `nba.player_game_onoff` | player-game, 2002-03 on | possessions on the floor each way and the score while he was on |
| `nba.coaching_rotation`, `nba.coaching_decisions`, `nba.coaching_units`, `nba.coaching_games` | game, decision, unit | rotations, timeouts and challenges, five-man units |
| `nba.gm_decisions`, `nba.gm_seasons`, `nba.salaries`, `nba.team_payroll` | decision, season | front-office questions |

## College (CBB) and International

| Table | Use it for |
|---|---|
| `cbb.player_stats` | every CBB Savant card stat: `raw`, `adjusted` (opponent-adjusted where it applies), `sample` |
| `cbb.player_seasons` | team, position in `pos` (Guard, Wing, Forward, Center), class, age, height, minutes, possessions, tier, conference, recruiting |
| `cbb.possessions` | possession level, 2025-26 on: fives on the floor, garbage-time and clutch flags. Games whose play-by-play does not match the box score (`cbb.games.pbp_ok = 0`, about 2%) are left out, so count games before reading a team total |
| `cbb.coaching_stints`, `cbb.coaching_units`, `cbb.coaching_rotation`, `cbb.coaching_decisions` | lineups, rotations, decisions |
| `cbb.pro_links` | college players who reached the NBA, with both ids |
| `intl.player_seasons`, `intl.player_stats`, `intl.player_games`, `intl.units`, `intl.games` | International Savant; `intl.movers` links players across EuroLeague, EuroCup, Next Gen, NBA and D1 |

There is no college shot table; college shot charts come from the `cbb_shot_chart` tool (2025-26 on).

## Joining NBA shots to the five men on the floor

Each shot belongs to the stint whose clock window contains it:

```sql
FROM nba.shots s JOIN nba.coaching_stints st
  ON st.season = s.season AND st.gid = s.game_id   -- 2026-27: ESPN game id
 AND st.period = s.period
 AND s.seconds_left >= st."end" AND s.seconds_left < st.start
```

- **Earlier seasons:** join on `st.nba_gid = s.game_id` instead; shots used NBA game ids before 2026-27.
- **The shooter's five:** `CASE WHEN s.team = st.home THEN st.home5 ELSE st.away5 END`.
- **Turning a five into ids:** it is a VARCHAR that looks like a list. Parse it with `list_transform(CAST(five AS VARCHAR[]), lambda v: TRY_CAST(trim(v) AS BIGINT))`. `TRY_CAST` matters: players without an NBA id appear as ESPN ids such as `e4596528`.
- **Check the match rate:** nearly every shot should find a stint. The stints table can lag the shots table by about a day.

## Gotchas

- **Two shot feeds.** 2026-27 shots come from ESPN's feed, older seasons from the NBA's. The two fill different columns (for example `assisted` is empty in 2025-26 and partly filled in 2026-27), so check a column with `COUNT(column)` per season before using it across the switch.
- **Check extreme changes against the box score** (`nba.player_games`) before calling them real.
- **Position pools change.** When a player's position group changed between seasons, his position percentile changed pool too. Compare `pct_league`, or say so.
- **Percentiles are midranks among qualified players,** flipped so higher is always better. Never average them.
- **`low_sample = true`** means below the stat's settle point. Leave those rows out of "who changed most" questions, in both seasons.
- **Team codes are NBA style** (`SAS`, `NYK`).
- **Stable odd/even split of games:** `hash(game_id) % 2`.
- **College `value` has no adjusted figure in the season in progress.** Use `COALESCE(adjusted, raw)` and say which you used.
