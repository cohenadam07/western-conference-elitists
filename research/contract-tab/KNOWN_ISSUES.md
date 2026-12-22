# Known issues left for a later release (Nov 29, 2026)

## 1. In-season projections on opening night, and in the early 2000s (found on Tim Duncan, 2003)
**What happens.** Duncan's ten-season projection is 1,892 points (5%) on July 1, 2003 and 1,068 on October 28, 2003, opening
night. On 2003-10-27 it is unchanged from July; by November 5 his first-season value has recovered from 284 to 337
(before the opener 359).

**Cause, two faults in `snapshots.project` (the in-season model, used from 2001-02):**
1. *No games yet reads as games missed.* From the season's first game on, a player is projected with "the season so far".
   Before his own team has played, those inputs are all zero, the same as a player who missed every game.
2. *Short history.* The in-season model is fitted only on seasons since 2001-02 as they complete, so its horizon is 5
   seasons for the 2001 version, then 6, 7, 8 and 9 (2002 to 2005), and 10 from the 2006 version on. The longest steps
   fitted rest on very little: in 2003's, the chance of still being in the league six and seven seasons ahead was 38%
   and 15% on opening night. Seasons past the horizon are blank, not projected.

**What it touches.** 28,303 decisions carry a frozen at-the-time grade; 5,670 were made in season from 2001-02 on (the
in-season model). Of those, 437 fall within 15 days of an opener (coach hires 170, signings 127, waivers 70,
re-signings 36, trades 18, other 16) and 735 are in the seasons with a horizon under ten
(2001-02 to 2005-06); 1,082 are in one or the other. These are upper bounds: a
decision is affected only as far as it involves players the fault moves. No frozen grade has been changed.

**Handovers.** 4 handover valuations from 2001-02 on fall within 15 days of an opener after the window change (53 before):
Minnesota (Oct 31, 2013; Oct 29, 2015) and Memphis (Nov 3 and 5, 2012). They are valued in season, on both sides alike.
The same rosters the day before the opener come to 8,223 points against 9,209, so the in-season switch is not only
downward. 15 in-season handover valuations are in seasons with a horizon under ten. Both sides of a handover read one
value, so the fault cannot unbalance one.

**To fix.** Keep the preseason projection until the player's team has played, and use it for the seasons past the in-season
horizon. It changes frozen grades, so it needs its own before/after and its own release.

## 2. The title curve does not use expected control
`titles_ref.py` projects each team's holdings for ten seasons in full, and the title curve (`titlecurve.py`) reads a
team's future strength from that. Expected control (`control_model.py`) weights the points a GM inherits and leaves,
which feed the titles version, but not the team strengths they are set against. The far seasons' title chances are
therefore those of rosters kept whole. Titles conservation is on played seasons and is not affected.

## 3. GMs in charge in 1979 look good (+1,099 on average)
The 17 ranked spells that begin in 1979 average +1,099 GVA; those from 1980 to 1999 average -15 and later ones +93. Part is
real (their teams were 471 points above average while they ran them: Auerbach, Nelson, Jerry Colangelo). The rest, 628
points, is what they left (3,622) over what they inherited (2,994), where GMs after them about break even. The ledger opens in
1979 with each team's players who appeared (17 a team, against 36 by 1981 and 61 by 1985) and no draft rights, unsigned
picks or owed picks, so the first rosters are short by what a team's books normally hold (a team's players were worth
3,768 then, 4,892 in 1981, 4,950 in 1985). Their first season is also projected from 1979-80 itself, the first in the
data. **A fix** would open the ledger with each team's rights and traded picks as of July 1979 (Basketball-Reference's
1974-79 drafts and transactions) and add 1976-79 player seasons to the projections; or, short of that, start the ranking
at tenures that begin in 1980 or later.

## 4. Smaller, and stated in the explainers
- Contract lengths come from the salaries played out, so a later opt-out or waiver shortens the contract (hindsight).
- Only 26 sign-and-trades are labelled; otherwise one is read from a signing that summer or a salary step, so one at a
  nearly flat salary (Amar'e Stoudemire, 2010) can read as the same contract.
- The known-contract keep rates still run low for 2022-26 days (64% against 66%; 71% against 78% weighted by value).
- "Left in free agency" decisions are still dated at the June 30 close the ledger infers, not by the contract on file
  (MODULE6_PLAN step 8), and what keeping a player would have cost is not graded.
- Coach grades of coaches still in the job move with NBA Coaching Savant's own data, so a full rebuild after a merge of
  main moves them by a few points (32 on Nov 29, at most 37).
- 30 of the 74 one-id players have no salary on file.
