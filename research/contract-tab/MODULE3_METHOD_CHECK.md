# Contract tab — Module 3 method check (data in hand, Nov 23 2026, 19:40 ET)

**In hand:**
- Basketball-Reference team-season salary tables: 136 of 1,201, roughly 1984-85 to 1989-90.
- Patricia Bender, every season 1988-89 to 2015-16.
- ESPN history: 13 of 2,651 players, still running.
- Module 2's 2026-27 data.

Builder: `build_history.py`; it runs in under a second with a 135 MB peak.

## Stop: Basketball-Reference rate-limited us (HTTP 429)

The 429 came after 136 team-season pages. The pull stopped itself (ground rule 5) and has not been resumed.
Today's BR total was about 400 pages across Modules 0–3, at 4-second spacing (about 15 a minute, inside
BR's stated 20). **Your call below.**

## Coverage (Savant player-seasons with a salary)

| seasons | share | note |
|---|---|---|
| 1984-85 to 1987-88 | 15–90% | BR's stars-only lists, partial |
| 1988-89, 1990-91 to 1993-94 | 79–88% | Bender |
| 1989-90, 1994-95 | 11%, 1% | no Bender file; BR 1989-90 only partly fetched |
| 1995-96 to 2015-16 | 85–97% | Bender |
| 2016-17 to 2025-26 | ~0% | waits for BR (stopped) and ESPN (running) |

## Tags so far

Nearly everything is `reported` or `rule_confirmed`, because the second source (ESPN) has 13 players.
Rule-confirmed rows run 100–190 a season from 1995-96. Exception amounts now count only when known to the
dollar and not a round $100,000, so a $1,000,000 salary in 1996 isn't taken as the $1 Million Exception.

## Team-season check against independent figures

1. **Bender's own printed team totals, 599 team-seasons:** 165 exact to the dollar, 560 within $1M, 2 over
   $5M. Knicks 2002-03 are $3 off. Bender totals veteran minimums at their cap amount, as her header says,
   while the rows carry cash; that accounts for small residuals.
2. **Reported 2012-13 tax bills** (Hoops Rumors citing ESPN's official list): all six taxpayers found.

   | team | reported | ours |
   |---|---|---|
   | Lakers | $29.26M | $30.14M |
   | Heat | $13.35M | $12.96M |
   | Nets | $12.88M | $13.48M |
   | Knicks | $9.96M | $9.02M |
   | Bulls | $3.93M | $5.32M |
   | Celtics | $1.18M | $2.71M |

   One false positive: the Clippers.
3. **Reported 2013-14 tax bills** (ESPN, via the search): all five found.

   | team | reported | ours |
   |---|---|---|
   | Knicks | $36.3M | $36,295,385 |
   | Heat | $14.4M | $14.79M |
   | Lakers | $8.9M | $8.62M |
   | Nets | $90.57M | $92.65M |
   | Clippers | $1.3M | $2.19M |

   False positives: the Bulls (Deng was traded in January to get under) and the Grizzlies.
4. **2001-02:** no tax for any team, matching the NBA's release.

## What looked off, and what changed

1. **Dead money was being dropped.** Waived and injured players who never played for a team weren't
   matched to Bender's rows. Fixed: Knicks 2002-03 went from $29.7M short to $3 off.
2. **ESPN's historical contract records carry the player's last team.** Every Shaquille O'Neal season says
   Boston. Fixed: ESPN figures are now placed by season, on the team row the other sources give.
3. **The 2011 amnesty provision** wasn't modelled, so Orlando was $20.8M over (Arenas). Fixed: Bender's
   "amnesty … dnc" rows are paid but excluded from Team Salary, citing 2011 CBA Art. VII s.12(f)(5) (new
   rule `amnesty_2011`, test checked).
4. **Round-number exception matches** were counting as rule confirmations. Fixed as above.
5. **"First apron" for 2011-12 to 2022-23** is now labelled "apron"; that era had one.
6. **Still open: tax status uses a roster snapshot, not the last game.** That causes the false positives
   above. Next: count, for tax, the players on the roster at the team's last game, using GM Savant's ledger.

## Decision needed

**Basketball-Reference.** It is the independent second source only from 2016-17 (before that it copies
Bender). I propose to:
1. Wait at least a day.
2. Fetch only 2016-17 to 2025-26 (about 300 pages) at one page every 10 seconds.
3. Stop for good on another 429.

Or skip BR history and rely on ESPN for that era.
