# Contract tab — Module 3: Team Salary at the last game (Nov 23 2026)

Adam asked for tax status to be judged on the roster at the team's last game, using GM Savant's ledger.

## The rule, from the text

Tax is computed on "Team Salary as of the start of its last Regular Season game". The rules are:
- 2005 CBA Art. VII s.12(f)(2)(i), p.224
- 2011 CBA s.12(f)(2)(i), p.224
- 2017 CBA s.12(f)(2)(i), p.281
- 2023 CBA s.2(d)(1)(i), p.203
- 1999 CBA s.12(g)(1), p.91, which says "as of the date of" the last game

They are cited as rules `tax_last_game_*` and `tax_team_salary`.

## What changed

1. **`season_end.py`** replays GM Savant's ledger (read-only, no requests) up to each team's last regular-season
   game. The dates come from GM Savant's game log.
   - A trade moves a contract.
   - A waiver leaves it behind as dead money, unless the next move is a waiver claim.
   - A new signing starts a new contract.
   - 415 rows moved, mostly in seasons where Bender's file is dated mid-season (her roster date is printed at the
     top of each file: 12/17/01, 1/9/03, 1/1/04 … 4/16/14).
2. **One-year minimums** (Art. VII s.3(f) in every CBA from 1999). Only the unreimbursed part is Salary:
   - 1999 CBA: a player with 5+ years of service counts at the 4-year minimum.
   - 2005 on: a player with 3+ years counts at the 2-year minimum.

   The rules are `minimum_cap_hit_1999/2005/2011/2017` and `minimum_cap_hit`.
   - Bender's own counted amount ("min, c $884,293") is used where she gives it: 262 rows, prorated deals included.
     It agrees with the rule in 300 of 303 decidable cases.
   - Otherwise the rule applies when the ledger shows a signing that season not labelled multi-year: 324 rows.
   - 152 rows paid a minimum stay as paid, because no one-year signing is on the ledger.
3. **0–1-year minimums, tax only** (2005 s.12(f)(1)(ii); 2011/2017 s.12(f)(2)(ii); 2023 s.2(d)(1)(i)(F)). They count
   at the 2-year minimum; from 2011 this applies to free agents only. 243 adjustments.
4. **ESPN placement.** ESPN's history gives the contract with the player's last team, so:
   - A figure that matches a player's team amounts added together confirms the total: 6 rows.
   - A figure that matches none of his rows while he played for an unlisted team is kept but counted nowhere:
     19 (Ratliff 2007-08, Vin Baker 2004-05).
   - Bender names that changed (Ron Artest) are matched through ESPN's same-season figure: 14 rows.
   - Disputes of 15% or more use the team-level list's figure for totals, and both are still shown.
5. **Two-way contracts** are excluded from Team Salary when the ledger's latest signing with that team is
   two-way (rule `two_way_excluded`). None so far; the 2017+ history waits for BR and ESPN.

## Checks

- **Bender's printed totals, 599 team-seasons:** 254 exact (was 165), 574 within $1M (was 560), 1 over $5M
  (was 2). That one is Houston 2012-13: Bender's total includes Scola's amnestied $5,259,697 although her row says
  "dnc", and her 2013-14 header says amnestied salary is left out.
- **2012-13 taxpayers:** all six found; the Clippers' false positive is gone.

  | team | ours | reported |
  |---|---|---|
  | Lakers | $30.12M | $29.26M |
  | Heat | $12.84M | $13.35M |
  | Nets | $12.60M | $12.88M |
  | Knicks | $9.12M | $9.96M |
  | Bulls | $3.95M | $3.93M |
  | Celtics | $1.64M | $1.18M |

- **2013-14 taxpayers:** all five found; the Bulls' false positive is gone.

  | team | ours | reported |
  |---|---|---|
  | Knicks | $34.62M | $36.3M |
  | Heat | $13.53M | $14.4M |
  | Lakers | $8.00M | $8.9M |
  | Nets | $89.77M | $90.57M |
  | Clippers | $1.45M | $1.3M |

  Memphis is still shown $0.58M over. That's prorated veteran minimums whose paid figures don't divide into whole
  days, so no counted amount is computed.
- The Knicks' 2013-14 bill moved away from the report by exactly the one-year-minimum reductions for Kenyon Martin
  and Cole Aldrich ($547,020 of Team Salary). The CBA text applies the reduction to the tax (2011 s.12(g)(3)), so
  it stays.

## Basketball-Reference (Adam's rules, Nov 23)

`fetch_history.py br` is waiting in the background and will not start before 2026-11-24 19:32 ET, 24 hours after
the 429.
- It fetches only 2016-17 to 2025-26 (300 pages) at one page every 10 seconds.
- 1990-91 to 2015-16 are skipped for good.
- On a 403 or 429 it writes `out/BR_STOPPED` and never runs again; ESPN alone then covers the era.
