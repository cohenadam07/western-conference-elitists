---
name: data-room-analyst
description: Answer whole-league, multi-season or "is this real?" questions with WCE Pro analysis - savant_sql (read-only DuckDB SQL over every WCE Data Room table and season) and savant_analyze (compare, regress, stability, trend, distribution). Covers finding tables, safe query patterns, the shot-to-lineup join and the gotchas. Use when a question spans many players, games or seasons, or needs an interval.
---

# WCE Data Room analyst

`savant_sql` runs one read-only DuckDB `SELECT` over the WCE Data Room: the rows behind every Savant, every sport, every season. It returns up to 500 rows, the full row count, rows scanned and each table's data-through date. `savant_analyze` runs a study over the same data and returns intervals, samples, a plain verdict and what the study can't account for.

Follow the `read-savant-numbers` rules for anything you report: pools, low samples, not tracked, data dates.

## Workflow

1. **Find the table.** `savant_sql` with `dictionary: {}` lists every table; `dictionary: {sport, table}` gives a table's columns, with definitions and data dates. Read a table's columns before writing SQL against it for the first time.
2. **Count before you compute.** Run a plain `COUNT(*)` with your filters first, so you know the sample the answer rests on.
3. **Filter by season** on every query. Tables are `<sport>.<table>` with a `season` column; filtering it reads less and runs faster.
4. **Guard the season filter.** Add a check column, `COUNT(DISTINCT season)`, and confirm it equals the number of seasons you meant. If it doesn't, the filter was dropped: rewrite the query more simply and run it again. For a window inside a season, add a date guard as well.
5. **Prefer one pass.** Conditional aggregation (`COUNT(*) FILTER (WHERE ...)`, `AVG(x) FILTER (WHERE ...)`) is safer and faster than joining a CTE to itself.
6. **Split big jobs.** A query over many seasons of a big table (shots, plays) can time out. Run it a season or a few at a time and combine.
7. **Test before you claim.** For "is this gap real?", "has it changed?", "is this skill or noise?", use `savant_analyze` rather than eyeballing. Send the study name alone first to get its roles, then give `sql` (one row per observation) and `columns` mapping roles to columns.

| Study | Question it answers |
|---|---|
| `compare` | Is the gap between two groups real? |
| `regress` | What moves an outcome, holding other things equal? |
| `stability` | Is this a skill or noise? Where does it settle? |
| `trend` | Has it changed over time? |
| `distribution` | Where does a value sit in a named pool? |

## Reporting

- Give the number, the sample (rows, players, games, seasons), and the data-through date.
- Say what was computed by you and what came from a Savant card. A percentile you computed yourself is not a site percentile unless it uses the site's pool.
- Use `NULLS LAST` when sorting descending; DuckDB puts NULLs first.
- A stat with no row was not tracked. It is not zero.

For basketball tables, joins and known gotchas, read `references/basketball.md`.
