# Contract tab — Module 6, Phase A results (Nov 25 2026)

Phase A only: this pipeline's files. GM Savant's outputs were read, never written, and no GM Savant code changed.
Scripts:
- `pipeline/basketball/contracts/gm_feed.py`: apron status, control, cap outlook, coverage (under 1 s, 191 MB);
- `pipeline/basketball/contracts/gm_market.py`: market price, discount rate (22 s, 323 MB).

Output: `pipeline/basketball/contracts/data/gm_feed/`.

## 1. The market price of a Savant point

Each season, over player-seasons with a verified salary (two_source, rule_confirmed, hand_checked):
salary as a share of the cap = floor + price × Savant value (GM Savant's era-adjusted `valuer`). Negotiated deals
only; rookie-scale and minimum seasons are set by the CBA. The 95% interval comes from 400 bootstrap resamples.

| era | seasons fit | player-seasons | $ per point (season $, median) | $ per point at the 2026-27 cap | typical interval | error (RMSE, share of cap) | median absolute error |
|---|---|---|---|---|---|---|---|
| 1984-99 | 2 | 83 | $14,326 | $83,717 | ±65% | 9.3% | $1.7M |
| 1999-2005 | 6 | 579 | $16,729 | $74,550 | ±46% | 9.7% | $2.4M |
| 2005-11 | 5 | 998 | $25,976 | $76,009 | ±23% | 7.4% | $2.9M |
| 2011-17 | 6 | 1,155 | $23,885 | $53,692 | ±32% | 7.8% | $3.7M |
| 2017-23 | 6 | 1,056 | $57,621 | $85,693 | ±23% | 8.0% | $6.3M |
| 2023-26 | 3 | 650 | $73,712 | $83,398 | ±26% | 8.4% | $9.0M |

- **Stable in cap terms.** A point costs about 0.04-0.06% of the cap in every era, except 2011-17 at about $54,000 at
  today's cap. The floor (the salary at zero value) is about 8-9% of the cap from 2005 on, and higher before.
- **The fit is loose.** R² is 0.19-0.31: Savant value explains about a quarter of who gets paid what in a season.
  Which pay is good or bad value is exactly what the cost-adjusted grade measures, so a tight fit isn't expected.
- **Before 2000 it is thin.** Only 1997-98 and 1998-99 have 25+ verified negotiated player-seasons; the rest of that
  era has only Bender's single-source figures. With them included, 1984-99 is $45,567 at today's cap.
- **All deals.** Including rookie-scale and minimum seasons gives $56,000-$86,000 at today's cap, with a slightly
  smaller error (7.1-8.5%).
- 2005-06 is missing until that season's cap is in (item 5).

## 2. The discount rate: not measurable from these contracts; 5% stays

What teams commit (each season's salary as a share of that season's cap) against what they expected (GM Savant's
projection made that day, `snapshots.json`, matched by player and signing date):
committed = price × Σ expected_k / (1 + r)^(k-1).
- **The sample:** 403 multi-year negotiated contracts with every season verified; 211 have a projection on their
  signing date. 148 of those are two-year deals, 49 three-year, 14 four or five.
- **The best fit is −35%** (teams paying more for later seasons). It is implausible, and barely better than the
  alternatives: the error at 0% is 8% above the best, at 5% 10% above it, at 20% 14%.
- **The second estimator fails too.** Pricing the first season apart from the later ones collapses, because a
  player's projection for one season is nearly the same as for the next.
- **The reason:** too few long contracts, and projections that move together.
- **Recommendation:** keep the 5%. Current contracts (2026-27 on, many of three to five years) would add the long
  deals this needs, but their later seasons need caps not yet set, so I would have to choose how the cap grows.
  Tell me if you want that tried.

## 3. Apron status, years of control, cap outlook

- **Apron status** for every team-season, in GM Savant's five values. 2011-12 to 2022-23 are shown "over the apron"
  (47 team-seasons), kept as the first-apron status, with the note "the CBA then had one apron". 2005-06 has no
  line yet (item 5).
- **Years of control:** 22,073 rows.
  - Restricted free agency is marked "eligible" on 3,764 contract ends. The route is either the end of a rookie
    deal that ran both options, or three or fewer years of service. The rules are cited by era: the 1999, 2005 and
    2023 texts (the 2011 and 2017 texts read the same); none is in the 1995 text. Only "eligible": whether a
    qualifying offer was made is not on file.
  - Your coverage rule (complete team-seasons only) makes 11,254 available and 10,819 not available: nearly
    everything before 2000, half of the 2000s, 25% of the 2010s, 13% of the 2020s.
  - A player-level version would count control as unknown only where the season after a contract shows him on the
    team with no salary on file. That makes 18,332 available. (Decision below.)
- **Cap outlook:** each team's next three seasons.
  - Commitments, with player and team options apart, and dead money.
  - 2026-27 on its set lines.
  - 2027-28 projected: the reported $176M cap and $213M tax (The Athletic, via NBC Sports, Sept 13, 2026). The
    aprons come from the CBA's rule (2023-24 level × cap ratio, Art. VII s.2(a), p.195).
  - 2028-29 "not set yet". Cap holds are not modelled.
- **GM tenures:** 77 of 291 have complete salaries for every season, 117 for some, 83 for none (14 have no completed
  season). Active GMs: 16 of 28 fully covered, 11 partly, 1 not at all: Austin Ainge, whose one season (Utah 2025-26) is
  partial, is judged without salaries under the strict rule.

## 4. Fixed or found on the way

- **The 2005-06 cap, tax and minimum team salary** were missing: no NBA release was found, and the archived nba.com
  pages timed out. The 2005 CBA states them itself: cap $49.5M (Charlotte $37.125M), Art. VII s.2(a), p.134;
  minimum team salary $37.125M (Charlotte $27.844M), s.2(b), p.135; tax level $61.7M, s.12, p.214. They are in
  the threshold builder; a dry run changes only 2005-06.
- **New cited rules:** restricted free agency (1999, 2005, 2023), apron growth (2023), and the 1999 CBA's "no year
  of service for a season of only 10-day contracts" (p.23). The later texts don't say this, so the current count
  stands for today's players. 85 cited rules; the CBA tests pass.

## 5. Waiting on you

1. **Rebuild with 2005-06.** Thresholds, Module 3 and `gm_feed.py`, each a few seconds, but guarded at 15 GB with
   10 GB free. OK at the 8 GB floor once the GM rebuild finishes?
2. **The control coverage rule:** strict (team-season complete; 11,254 available) or player-level (18,332)?
3. **Rerun after 1.0.2 merges.** The market price uses today's GM Savant values, so it reruns then.
