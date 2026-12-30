# International Savant: the pipeline

EuroLeague, EuroCup and Next Gen (U18) in v1, built so every other league is one source adapter
plus one registry entry. `public/international-savant.html`, data in `public/intl/`, connector in
`api/_intl.js`, check in `tools/savant-intl/check.mjs`. Shipping notes and the review list are in
`INTERNATIONAL-SAVANT.md` at the repo root.

**Not for betting.** Sportradar holds exclusive EuroLeague betting-data rights through 2031.
Nothing from International Savant may feed Edge Lab or any betting feature.

## The map

| File | What it does |
|---|---|
| `leagues.py` | The league registry. A league is data: key, name, codes, seasons, rules by season, pools, `publish`, terms |
| `config.py` | The stat registry. A stat missing here does not exist |
| `net.py` | The one polite door to every source: rate, retries, honest User-Agent, gzip cache in `~/Basketball-Savant/intl-raw/` |
| `sources/euroleague.py` | The EuroLeague engine (EuroLeague, EuroCup, Next Gen, SuperCup): fetch, and normalize one game |
| `sources/aba.py` | The ABA League's public game pages: polite fetch, and normalize one game; rosters and birthdates. Registered, `publish` False |
| `crosswalk.py` | A man of another league's site to the WCE id he already has: `seed/xwalk_<league>.csv`, rulings in `manual/<league>_same.csv` |
| `cases.py` | A league's build held to season totals its own site prints: `manual/<league>_cases.json` |
| `league_build.sh` | One league on its own, for a preview (`INTL_PREVIEW`); the other leagues are read back from `public/intl` |
| `sources/fibalivestats.py` | Dormant. The seam test on three sample games; publishes nothing |
| `pull.py` | Steps 2–3: competitions, seasons, game lists, every game's files, bios |
| `rebuild.py` | One game: lineups, stints, possessions, box from play-by-play, shots, garbage time, tags |
| `season.py` | Every game of a league-season, the game gates and the season gates |
| `zones.py` | Coordinates to zones on FIBA geometry by era; the coordinate fit; transition/second-chance/off-turnover tags |
| `identity.py` | Who everyone is; ages; flags; the crosswalk `seed/xwalk.csv` |
| `links.py` | Matching to NBA Savant, CBB Savant and Draft Savant; never a guess |
| `aggregate.py` | One formula per stat |
| `ratings.py` | Team ratings, home court fitted; the held-out margin test |
| `adjust.py` | Schedule adjustment for players; the movers test that picks the method |
| `positions.py` | Guard, wing, big |
| `settle.py` | Settle points per competition |
| `xfg.py` | Expected FG%; shot-making |
| `rapm.py`, `lineups.py` | Box impact, RAPM, on/off with luck; lineups 2–5, With/Without, pairs |
| `build.py` | Everything under `public/intl/` |

## Things that are not obvious

- **Cloudflare rate-limits both EuroLeague hosts far below the spec's 5/s.** ~40 requests at ~4/s
  drew `429, retry-after: 249`; 1.4/s and 0.98/s drew more within minutes. `net.py` runs at 0.8/s,
  2 in flight, pauses everyone on a 429 for its Retry-After, and never speeds back up. The full
  history (about 35,000 requests) is a 12-hour pull.
- **The v2 box sometimes answers XML** despite `Accept: application/json`. `net.cached` asks again
  and never caches a non-JSON body.
- **Play-by-play player ids are "P" + the person code**, space-padded.
- **The feed's sequence is game order except for late corrections** (a block filed after "End
  Period"). `rebuild._order` moves only plays whose clock runs back above what's been played.
- **The clock lags and sticks** (an assist logged 3 s after its basket; four shots at 5:53), so
  assists link by feed sequence, not clock. FIBA also credits assists on fouls that lead to made free
  throws: those are counted apart (`assists_ft`).
- **Every player technical and unsportsmanlike variant** (CMT1, CMT2, CMTI, CMU_FL, CMU_DI) counts
  as a personal foul on the official box. Bench and coach technicals (B, C) don't.
- **The shot file's fast-break, second-chance and off-turnover flags are set on made shots only**
  (0.0% of misses). They leak the answer into xFG, so the three tags come from our own possession
  log (`zones.tags`): 92.2%, 99.6% and 98.9% agreement with the flags on made shots.
- **Coordinates are centimetres from the centre of the basket**, y toward half court.
- **Overtimes share one `ExtraTime` list.** Each Begin Period opens the next; substitutions logged
  between two overtimes belong to the second.
- **PIR**: our formula reproduces the league's own valuation on every player-game (3,148 of 3,148
  in 2026-27).
- **The people lists include registered players who never played** and some placeholder
  birthdates (ages of 7.9 and 41 in an under-18 event). An impossible age is withheld, never shown.
- **The repo is public.** No raw file, play-by-play row, shot row or birthdate may reach `public/`,
  a branch or a release. Raw data stays in `~/Basketball-Savant/intl-raw/`; private outputs in
  `~/Basketball-Savant/out/intl/`.

## Public data contract (`public/intl/`, every file `<name>.json.gz`, served as `/intl/<name>.json`)

- `index.json`: `{product, version, built, through, leagues:[{key, name, short, region, level, tier,
  minors, pir_label, default_pool, pools, terms, phases, box_from, pbp_from, top_nat:[[code, iso]],
  seasons:[{season, tier, families:{box,pbp,court,shots}, games, through, players, qualified, teams,
  drops:[text], pool_n}]}], countries:[{code, iso, n}], per_display, files}`. The page and the
  connector list leagues from this file only.
- `registry.json`: `{version, per_display, groups, stats:[{key,label,group,kind,unit,lower,settle,n,
  family,what,formula,source,sample}], pir_labels}`.
- `<league>/<season>/players.json`: `{league, season, tier, families, stats:[keys], tracked:{key:bool},
  pools:{pos|raw|all|age:{label, n, widened}}, settle:{key:k}, adjust_method, per_display, drops,
  players:[{id, name, team, teams, pos, listed, nat, iso, nat_name, age, ht, wt, minor, img, gp, gs,
  min, min_all, poss, q, raw:[…], adj:[…], gt:[…], n:[…], likely:[…], pc:{pos,raw,all,age:[…]}, links}]}`.
  Arrays align with `stats`. Per-possession stats (`unit: per`) are stored per possession: ×75 for
  per 75, ×100 for per 100, ×(poss ÷ min × 40) for per 40 minutes. `min_all` is the minutes he played, as the
  box has them: show this one. `min` and `poss` are garbage time out and only go together, for per 40 (the
  careers files carry both; team rosters, movers and draft.json carry minutes played). `raw` excludes garbage time
  from every stat, shot zones and shot making included; `gt` includes it. `adj` is the schedule-adjusted value where the stat has one. `pc.pos` is the default
  pool (same competition, season and position, schedule-adjusted), `pc.raw` the same pool unadjusted
  (the page's thin tick), `pc.all` all positions, `pc.age` the same age ±0.5. A pool label's `{pos}`
  is the player's bucket, lower case. `likely` is where a stat below its settle point is likely to
  settle; the bar is hatched when `n < settle[key]`.
- `<league>/<season>/teams.json` (`gp`, `w`, `l` and `luck` from the final scores in `games.json`; `d` only for a
  team with a draw: a EuroCup two-leg tie can end a leg level), `games.json`, `team/<TEAM>.json` (logs with `log_cols`, splits,
  charts `{z:{zone:[fga,fgm]}, bins:[[bx,by,fga,fgm]]}` in `grid_cm` squares, lineups).
- A game log's `min` and `poss` are null for a man the box has playing with no minutes when the play-by-play cannot
  say how long. The game counts (games, PIR a game, the log); no rate is taken over it. Such a player carries
  `gp_min`, the games whose minutes are known: divide by it for minutes a game. With none known, `min`, `min_all`
  and `poss` are null.
- `people.json` (search; `moved` is retired id -> the id he keeps, from `manual/same_player.csv`), `countries.json`, `movers.json`, `front.json`, `careers/NN.json` (64
  shards by `md5(id)[:4] % 64`).

## Full rebuild on the Mac

    python3 pipeline/intl/pull.py lists && python3 pipeline/intl/pull.py games    # ~12 h, background
    python3 pipeline/intl/season.py all
    python3 pipeline/intl/identity.py
    python3 pipeline/intl/positions.py <league> <seasons...>
    python3 pipeline/intl/settle.py && python3 pipeline/intl/xfg.py && python3 pipeline/intl/adjust.py
    python3 pipeline/intl/rapm.py … && python3 pipeline/intl/lineups.py …
    python3 pipeline/intl/build.py

`pipeline/intl/full_build.sh` runs all of it in order.
