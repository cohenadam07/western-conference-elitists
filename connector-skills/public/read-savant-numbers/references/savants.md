# What each Savant measures

| Savant | Tools | Covers | Percentile pool |
|---|---|---|---|
| NBA Savant | `nba_` | players 1979-80 on | vs the league and vs their position (Guard, Wing, Forward, Center); `same_age` and `same_age_position` add an age pool (1996-97 on, finished seasons) |
| NBA Coaching Savant | `nba_` coach and coaching tools | every head coach since 1946-47 | vs coaches; rotation maps, lineups, timeouts, challenges, wins vs talent and market, coaching tree |
| NBA GM Savant | `nba_` gm tools | every front-office head since 1979-80 | GM Value Added; decisions graded at the time and in hindsight; asset trees |
| NBA Draft Savant | `nba_draft_` | prospects | college and pre-draft data, not NBA stats; vs the class or past classes |
| NFL Savant | `nfl_` | players since 1999 | only within their position, season or all-time; never across positions |
| NFL Coaching Savant | `nfl_` coach tools | head coaches and play-callers | coaching Leaders boards and tree |
| CBB Savant | `cbb_` | men's D1 since 2009-10 (not 2011-12 or 2012-13) | opponent-adjusted, vs D1 at the same position, per 70 possessions; RAPM, shot zones, lineups, WCE team ratings; play context and shot charts from 2025-26, rotation maps from 2023-24 |
| CFB Savant | `cfb_` | FBS players and teams 2009 on (not 2013), FBS-vs-FBS games only | opponent-adjusted, vs FBS at the same position within one season; defense before 2024 depends on each school's stat crew |
| UFC Savant | `ufc_` | UFC fighters | inside their division, or every division of their sex; active or all-time |
| International Savant | `intl_` | EuroLeague (2000-01 on), EuroCup (2002-03 on), Next Gen U18 | within one competition, season and position, schedule-adjusted, per 75; under-18s show age and no image |

## Where to start for common questions

- **One player, one season:** search tool for the id, then the profile tool. Use `group` to keep the answer short.
- **Best at something:** the sport's leaderboard tool, with its sample filter left on so low samples don't top the list.
- **A career arc:** the career tool.
- **Splits (home/away, months, with and without a teammate, play types):** the splits tool.
- **A team:** the team profile tool; for lineups, the lineups tool.
- **Across many players or seasons with your own filters:** `savant_query` (WCE key holders; call it with `list_stats: true` first).
- **Site news, articles, the Big Board, the Dynasty board:** the `wce_` tools.
