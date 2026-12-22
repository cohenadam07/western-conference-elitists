# Contract tab — Module 2: current contracts (2026-27)

Code: `pipeline/basketball/contracts/fetch_current.py`, `build_contracts.py`. Data (facts and links only):
`data/contracts_current.json`, `data/team_payroll_2026_27.json`. As of 2026-11-23. Nothing reaches a page
until Module 4 is approved.

## First: your Module 1 answers, applied

1. **The tag rules.** Rounding within $1,000 is `two_source`. Gaps under 15% are `disputed` with marker
   `quiet` (a footnote); 15% or more is `disputed` with marker `flag`. Team splits and dead money are
   separate rows, never disputes.
2. **The 2017-18 to 2022-23 apron** is computed, with the formula cited. Hoops Rumors' yearly cap posts
   match it to the dollar in 2018-19, 2019-20 and 2021-22, so those seasons are tagged `reported` with the
   link. No mismatch in any season or figure. No post was found for 2017-18, 2020-21 or 2022-23.
3. **The methodology line** is in the thresholds meta: "Published figures always win; values computed from a
   CBA formula can differ slightly from the league's own." The $28,000 detail stays in the Module 1 report.
4. **$8,527,000** is tagged `reported`, with your Hoops Rumors link.
5. **Gaps.** A targeted Wayback search found nba.com's July 2002 release. It gives the 2002-03 cap
   ($40.271M) and minimum team salary, the **2001-02 final cap ($42.5M, replacing the interim
   $35,956,000)**, and "**No Tax for 2001-02**". Nothing turned up for 2005-06 or the 1997-98 minimum; they
   stay "not found".

## 1. Schema

**One row per contract:**
- player: NBA person id, BR id, ESPN id, and how the id was matched
- team and type (veteran, rookie scale, extension, minimum, two-way, rest of season, dead money)
- date signed, years, and the total as BR's note reports it
- how signed: only where the salary equals an exception's amount to the dollar, labelled "inferred"
- sign-and-trade flag, remaining guaranteed money (BR), and the dated events from BR's notes (signed,
  extended, traded, waived)
- a Hoops Rumors contract-total check, where one exists

**A child row per season:**
- team, cap hit, cash (where a rule separates them)
- option (player or team) and its deadline, from the engine
- guarantee status, and dead-money and two-way flags
- `verification`, `marker`, every source with its value and link, the rules it matches, and `as_of`

**Not available yet:**
- **Incentives:** no source gives them per season.
- **Guarantee dates:** BR gives the status only.
- **Trade bonuses:** ESPN's trade-kicker field is empty, as found in Module 0. BR's notes carry them for some
  players, but they're not parsed yet.

## 2. Who is covered

**573 contracts:**

| Type | Count |
|---|---|
| veteran | 233 |
| two-way | 100 |
| minimum | 82 |
| rookie scale | 71 |
| extension | 32 |
| dead money (31 rows, $140.2M on 2026-27 books) | 31 |
| type not stated | 23 |
| rest of season | 1 |

The sources are BR's 30 team contract pages, which carry dead money as "Waived" rows, and ESPN's 30
rosters. Four players are on ESPN but not yet on BR: Micah Potter, Dylan Cardwell, Gabe Vincent and Tony
Bradley. They are kept as ESPN-only. Three salaries no source carries yet are "not available": Blake Wesley,
Gabe Vincent, Tony Bradley.

## 3. Layer one: what the CBA fixes

For 2026-27, **188 of 573 season salaries equal a CBA value to the dollar**. The rules used: 89 rookie
scale at 120%; 89 minimums for years of service and contract year; 33 minimum cap hits (the two-years
amount); 8 exceptions at full amount (non-taxpayer, taxpayer, room, bi-annual); 2 maximums.

The 100 two-way contracts are computed entirely by rule: 50% of the rookie minimum, prorated over a
regular season of October 19 to April 11 (ESPN's season record). 84 are full-season ($678,882). They count
$0 on the cap.

For later seasons, **206 rows are rule-confirmed**: 88 rookie scale, 47 fourth-year option amounts (year 3
plus the scale's percentage), 67 minimum-contract years, and 4 maximum-raise years.

**Decision for you:** I added the exception amounts (mid-levels and the bi-annual at full value) to the CBA
values for `rule_confirmed`. That's a team's choice up to a limit, like 120% of scale. Keep it or drop it?

## 4. Layer two: cross-reference

**2026-27 tags:**

| Tag | Rows |
|---|---|
| two_source | 272 (89 of them also match a rule) |
| rule_confirmed | 98 |
| two-way computed by rule (`cba`) | 99 |
| reported | 77 |
| disputed | 19 (9 flag, 10 quiet) |
| not available | 3 |

**ESPN errors logged, never disputes (27):**
- **10 previous contracts.** ESPN's roster still carries a contract the player no longer has, caught when
  ESPN's own 2026-27 record names another team. DeRozan, Caldwell-Pope, Bogdanović, Looney, Kuminga, Klay
  Thompson, Ziaire Williams and others: ESPN shows the old deal, and BR shows the new one, often the exact
  two-years minimum.
- **17 a season's figure matching BR's adjacent season.**

**ESPN has no future seasons.** Its contract records stop at 2026-27; Alexander-Walker, with 3 years left,
has nothing past 2026-27. About 700 requests to check this found nothing; they're cached and did no harm.
So for 2027-28 on, BR is the only season-level source: 454 `reported`, 206 `rule_confirmed`.

**Hoops Rumors as a contract-level second source.** Its extension trackers give years and totals; BR's
seasons are summed against them:
- **49 checked: 33 agree.** 9 were reported as a "maximum", which is a projection, not compared.
- **7 differ:** Jordan Walsh, Brandon Miller, Naji Marshall, Andrew Wiggins, Cason Wallace ($135M vs
  $139M), Robert Williams, Keyonte George. These are probably incentives.
- Seasons in an agreeing contract carry `contract_total_confirmed`, but stay `reported`. **Your call:**
  should a contract total confirmed by a second source lift those seasons to `two_source`?

**The 9 flagged disputes:**
1. Harden: BR $30.6M vs ESPN $42.3M.
2. Hartenstein: $23.1M vs $28.5M.
3. Champagnie: $13.9M vs $3.0M.
4. Isaac: $10.4M vs $14.5M.
5. Sharpe: $10.0M vs $6.25M.
6. Minott: $4.5M vs $2.6M.
7. Jordan Miller: $5.3M vs $2.5M.
8. Kenrich Williams: $5.0M vs $7.2M.
9. Kobe Sanders: $2.6M vs $2.2M.

Several look like a new deal or extension on one side and the old one on the other. Module 4 resolves
them with signing reports.

**The 10 quiet disputes:** Dončić and Adebayo ($49.8M vs $49.5M), Trae Young (BR's figure is exactly 30% of
the cap), Irving, Porter Jr., Monk, Horford, Lopez, Beal, Reed.

## 5. Identity

**All 573 are matched to NBA person ids; none dropped.**

| Matched by | Players |
|---|---|
| this season's Savant roster (namematch) | 482 |
| nba_api name list (br_crosswalk) | 60 |
| NBA.com's player-movement file (GM Savant's cache), for rookies and two-ways who haven't played | 27 |
| roster or movement, for the ESPN-only players | 4 |

The traps were handled:
- **Accents:** Dončić, Pöltl.
- **Suffixes:** Butler III matched through the movement slug "jimmy-butler-iii".
- **Nicknames:** BR's "Ron Holland" = ESPN's "Ronald Holland II", through the matcher's first-name rule.
- **Team codes:** CHO/CHA, BRK/BKN, PHO/PHX, plus ESPN's GS/NO/NY/SA/UTAH/WSH, normalised to NBA codes.

## 6. Team totals (2026-27)

Team Salary here is cap hits plus dead money. Apron Team Salary adjustments (unlikely bonuses) aren't known
yet, so the aprons are placed on Team Salary, as the file notes.

| Line | Teams |
|---|---|
| second apron | 2 (OKC, ORL) |
| first apron | 6 (CLE, DEN, GSW, MIN, NYK, PHX) |
| taxpayer | 5 |
| over the cap | 15 |
| under the cap | 2 |

Each team lists how many of its salaries are still `reported` or `disputed`. Module 4 reconciles these
against each team's publicly reported status.

## 7. Open items for you

1. Exception amounts as `rule_confirmed`: keep or drop?
2. Hoops Rumors contract totals: lift agreeing contracts' seasons to `two_source`, or keep them `reported`
   with the marker?
3. Future seasons rest on BR alone. Should Module 3/4 look for a second season-level source for 2027-28 on
   (HoopsHype and Spotrac are blocked)? Or accept "reported (one source)" plus rule and contract-total
   checks?
