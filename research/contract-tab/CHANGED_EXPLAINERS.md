# GM Savant 1.1.0: changed and new explainers (to read before release)

The whole text of every entry that changed against the live page. Unchanged entries are left out. Each has four parts:
what it is, how it is worked out, the data, and the limits. The maximum-deal sentence is in "Free agency against cost".

## GM Value Added (changed: how, limits)

**What it is.** How much value a GM created for his team compared with an average GM sitting in the same chair.

**How it is worked out.** Three parts, added up. Produced: how much better than an average team his teams played while he ran them. Plus what he left behind, minus what he inherited: the value of every player and pick on the books the day he handed the team on and the day he took it over, ten seasons ahead, each later season worth 5% less than the one before and weighted by the chance the team still controls the player. The 5% is a choice: a middle-of-the-road rate, because teams value winning sooner, and contract data couldn't measure it. It matters little at the top: between 3% and 8% the board barely changes (rank correlation 0.99 or higher, same top four), though mid-table GMs can shift up to about 25 places, so read exact mid-table ranks loosely. For a finished tenure that value is what the team actually got: a player's production for the team, then what he was traded for, and a pick at its slot's expectation once it was used. For an active GM nothing has turned out yet, so it is our models' projection. The at-the-time version, on projection for every tenure, is shown beside it.

**Data.** Team scoring margins from every game since 1979-80, Savant player value, our projection and pick models, and a ledger of every transaction (Basketball-Reference, ESPN, NBA.com, press).

**Limits.** Production uses the team's margin, which includes the coach's work. It counts value, not salary: payroll, tax and what deals cost are shown beside it, so a GM who spent heavily is not marked down for it. Spells under two seasons are shown but not ranked. Finished and active tenures rank in one pool, the finished ones with hindsight and the active ones on projection; a recently finished tenure is still partly projection. Hindsight cuts both ways: inheriting a young star who became great counts against a GM.

## Left behind (changed: what, how, limits)

**What it is.** The value of the roster and picks he handed to the next GM. For an active GM, who hasn't handed the team on yet, it is the projected value of his current roster, and it updates nightly.

**How it is worked out.** Every player and pick on the books that day, ten seasons ahead (5% a year). For a finished tenure: what the team actually got, with seasons not played yet weighted by expected control. For an active GM: the projected value of the players and picks on the books today, weighted by the chance the team still controls them (his share of it where two people run the team); it is recalculated with each nightly refresh. Each later season is weighted by the chance the team still controls the player then: 1 while his contract runs (a contract follows him through trades; a sign-and-trade ends it), then the yearly rate at which teams have kept players like him (projected value, age, seasons in the league, restricted or unrestricted, time with the team), and the average curve by years ahead where his contract is not on file. A pick counts in full through its first-round rookie deal, then at the same rates. Valued the day charge of the team changed hands. When no source dates a handover, the days in between are shared: decisions are split, and so is the roster, half at the first day and half at the last. Where the shared days end within 15 days after opening night, the at-the-time figure is taken the day before it, and the as-it-turned-out figure on the last shared day, so a player drafted in those days counts for what he became, shared like his draft. What one GM left always equals what the next inherited, on the same basis.

**Data.** The transaction ledger; Savant value for seasons played; our projection and pick models for seasons not played yet.

**Limits.** Contract lengths are the seasons actually played out, so a player's later opt-out or waiver shortens the contract it is read from: some hindsight in the at-the-time values. Option history before 2026-27 is not on file. The rates are an average: a star who always re-signed is counted below what happened. Projections are the model's view on that day.

## Inherited (changed: how, limits)

**What it is.** The value of the roster and picks he was handed on his first day.

**How it is worked out.** As Left behind, on his first day. Subtracted, so a GM is not credited for talent that was already there. When what he took over is at least twice everything else in his number combined (his production and what he left), the card names the inherited players who made up most of it. Valued the day charge of the team changed hands. When no source dates a handover, the days in between are shared: decisions are split, and so is the roster, half at the first day and half at the last. Where the shared days end within 15 days after opening night, the at-the-time figure is taken the day before it, and the as-it-turned-out figure on the last shared day, so a player drafted in those days counts for what he became, shared like his draft. What one GM left always equals what the next inherited, on the same basis. For an active GM it is the projection on that day, while the previous GM's card shows what the roster went on to produce, so those two figures differ.

**Data.** As Left behind.

**Limits.** Contract lengths are the seasons actually played out, so a player's later opt-out or waiver shortens the contract it is read from: some hindsight in the at-the-time values. Option history before 2026-27 is not on file. The rates are an average: a star who always re-signed is counted below what happened.

## Trades, as they turned out (changed: limits)

**What it is.** Whether his trades returned more than they cost, looking back.

**How it is worked out.** For each trade: the value of what came in minus the value of what went out, each counted at its own production from the trade on (a player's actual seasons wherever he played them, plus his projection for seasons not yet played), ten seasons ahead at 5%. What a player was later traded for is the next trade's credit, not this one's, so no point is counted twice. A pick is worth its slot's expectation once it conveys (who was chosen there is the drafting team's grade). Draft rights traded before a player's first season also count at the slot's expectation.

**Data.** The transaction ledger, Savant value, our projection and pick models for seasons not yet played.

**Limits.** The grade is value for value: salary taken on and sent out, and dead money, are shown beside it from 2005-06, not counted in it. Unconveyed future picks are valued by our pick model as of today.

## Free agency (changed: how, limits)

**What it is.** How his new signings turned out.

**How it is worked out.** The value each signed player produced from the signing on, ten seasons ahead at 5% (if he later leaves, his departure is graded as its own decision). What the deals cost is graded on its own, in Free agency against cost.

**Data.** The transaction ledger, Savant value.

**Limits.** On its own this rewards signing good players, not signing them well.

## Re-signing and extensions (changed: limits)

**What it is.** The value of the players he kept.

**How it is worked out.** Each re-signed or extended player's value over the next ten seasons at 5%: the value kept by not letting him go. It is shown, not added: no player moves, so the move that brought him in already holds that value. A signing counts as a re-signing when his team held his rights just before (his previous contract or draft rights).

**Data.** The transaction ledger, Savant value.

**Limits.** This rewards having stars to re-sign, so it is on its own scale and gets no percentile. Against cost (its own row) it does not repeat either.

## The portfolio (changed: how)

**What it is.** The value of everything his team held, from his first day to his last.

**How it is worked out.** Every player and pick on the books, projected ten seasons ahead at 5% and weighted by expected control, measured each summer and each February. The dots are his ten biggest moves.

**Data.** The transaction ledger, our projection and pick models as of each date.

**Limits.** A projection, so it moves with every season played. It counts value, not salary.

## Inherited and left behind, player by player (changed: how, limits)

**What it is.** The players and picks behind the Inherited and Left behind numbers.

**How it is worked out.** Each asset's value on that day on the headline's basis, ten seasons ahead at 5%: for a finished tenure, what the team got from it (its production for the team, then what it was traded for; a pick at its slot once used); for an active GM, our models' projection. Seasons not played yet are weighted by expected control (see Left behind). The biggest fourteen shown, dated the day the value is taken. Years left under contract are the contract on file that day.

**Data.** As Inherited and Left behind.

**Limits.** In July and August the free agents a team could still keep are counted in the projected lists. The at-the-time figures, as projected on the day, are in the At the time numbers.

## Cap outlook (changed: what, how, data, limits)

**What it is.** His books from here: what is already committed this season and the next two, against the cap, tax and apron lines.

**How it is worked out.** Each season's cap hits on file, with dead money and player and team options apart, then where that total stands: under the cap, over it, over the tax, over the first or second apron, without the options and with them. This season's lines are set by the league. A later season's are the league's own reported projection, with its date, or not shown until there is one.

**Data.** The Contract tab's contracts, the NBA's cap, tax and apron lines, and a reported projection for next season.

**Limits.** Commitments on file only: cap holds, unsigned draft picks and future signings are not counted, so cap space ahead is an upper bound.

## GM Value Added, at the time (changed: how)

**What it is.** GM Value Added with what he inherited and left valued as our models projected them on those days, for every tenure.

**How it is worked out.** Produced (as in the headline), plus the projected value of what he left on his last day, minus what he inherited on his first, ten seasons ahead at 5% a year and weighted by the chance the team still controls each player, from models fit only on seasons before each day.

**Data.** As GM Value Added, with the projection and pick models as of each day.

**Limits.** It judges what he handed on by what could be expected then, not by what it became. For active GMs it is the headline.

## Titles left behind and inherited (changed: limits)

**What it is.** The titles that the roster and picks on the books were in position to win over the next ten seasons, on his last day (left behind) and his first (inherited).

**How it is worked out.** For each later season: those players' share of the team's player value times the team's title chance that season, each season 5% less than the one before. As it turned out for a finished tenure; on projection (the projected roster against the league that day) for an active GM and for the at-the-time version.

**Data.** The transaction ledger, Savant player value, our projections and the title model.

**Limits.** Like the points, hindsight cuts both ways: inheriting a young star who became a champion counts against a GM, and leaving one counts for him.

## Left in free agency (changed: limits)

**What it is.** A player whose time with the team ended when his contract or rights ran out, and who then played somewhere else (or nowhere).

**How it is worked out.** The ledger dates it at the close of his last season with the team, once a whole later season passes with no games for it and no other move. The decision counts what he went on to produce, against the team, ten seasons ahead at 5% a year, like every other grade.

**Data.** The transaction ledger and Savant player value.

**Limits.** We cannot see whether the team made him an offer, or whether he would have taken one, so this is not called a choice to let him walk. It stays in the totals, because the roster did lose what he produced. What keeping him would have cost is not graded.

## Free agency against cost (new)

**What it is.** How much more his signings were worth than what they were paid, in Savant points.

**How it is worked out.** A market model, fitted on negotiated signings since 2005-06, says what players with that projected value, age, position and contract length were paid that summer. At signing: the pay the model predicts minus his actual pay, turned into points at that summer's price, over the contract's seasons (through any trade). As it turned out: the same with what he produced in those seasons in place of the projection. Minimum deals count; a season on a rookie-scale deal belongs to the draft grade.

**Data.** Verified salaries from the Contract tab; GM Savant's projection on the day he signed; Savant value.

**Limits.** From 2005-06: earlier signings are judged without salaries. Seasons through 2025-26 only, so a deal still running is graded on the part already played. Max deals grade below zero on average because max-deal players are paid more than their projections predict, not because the projections sell stars short: checked against what the top 10% went on to produce, the projections run slightly high, and for max-deal players they land on target. It does not repeat from one half of a GM's deals to the other, so it has no percentile.

## Re-signing and extensions against cost (new)

**What it is.** How much more the players he kept were worth than what keeping them cost, in Savant points.

**How it is worked out.** As Free agency against cost, for re-signings and extensions: the points the market would have had to be paid for, minus the points his pay bought, over the contract.

**Data.** As Free agency against cost; extensions from GM Savant's record.

**Limits.** From 2005-06, and through 2025-26. Most max deals are re-signings or extensions, and max deals grade below zero on average (see Free agency against cost). Some extensions are not on file (LeBron James, 2021). It does not repeat from one half of a GM's deals to the other, so it has no percentile.

## Cap management (new)

**What it is.** What his teams paid in luxury tax, how often they were over the tax and the aprons, what his waivers and buyouts left owed, and the cap space he did not use.

**How it is worked out.** Season by season, by his share of each. Tax per point: luxury tax divided by the points his teams were above an average team in those seasons (shown from one win, 31.7 points). Dead money created: what his waivers and releases left on the cap. Unused space: the cap minus team salary at the last regular-season game, when that is above zero.

**Data.** The Contract tab's team payrolls, the cap, tax and apron lines by season.

**Limits.** Only seasons from 2005-06 whose every salary is on file; the seasons are listed. Before 2023-24 there was one apron (from 2011-12), shown as the first. Payrolls are what is on file at season's end, not what they were in July. The owner decides much of this, and it is context, not part of GM Value Added.

## Value per dollar (new)

**What it is.** Savant points above an average team for each $1 million of payroll.

**How it is worked out.** For a GM: his teams' points above an average team divided by their payroll, over his seasons with every salary on file. For a decision: what it turned out to be worth divided by the salary it committed.

**Data.** The Contract tab's payrolls and salaries; GM Savant's points.

**Limits.** From 2005-06. A dollar bought less as the cap rose, so compare GMs of the same years.

## Notes on the page (How it works)

**Expected control.** What a GM inherited and left counts each later season by the chance the team still controls the player: 1 under contract (through any trade), then the rate at which teams have kept players like him. Both sides of a handover are valued the same day. Contract lengths are the seasons played out, so a later opt-out or waiver shortens them.

**Re-signing.** Re-signings are credited with the value of the player kept, so the number may reflect the stars he had. Against cost (from 2005-06) it does not repeat, so it has no percentile.

**Salaries.** GM Value Added counts value, not salary. Beside it, from 2005-06: what each signing and re-signing cost against what the market paid that summer, payroll, luxury tax, dead money, the seasons over the tax and aprons, and a cap outlook for every active GM. Earlier seasons are judged without salaries. Salaries come from the Contract tab, verified there.

Removed: **Free-agency departures** ("A player who left in free agency before playing a game for the next GM counts in neither..."): expected control replaces the rule.

## Card note, active GMs

Still in office, so this is what the roster was projected to be worth on that day. The previous GM's card shows what it went on to produce, so the two figures differ.

## Changelog, 1.1.0 (draft)

Salaries from the Contract tab: value per dollar, cap hits, dead money, tax and apron status, years of control, and a cap outlook for every active GM. Inherited and left behind count each later season by the chance the team still controls the player (expected control), both sides of a handover are valued on one day (an undated one half at its first day and half at its last, like its decisions), and the Inherited and Left behind lists are dated that day: until now they carried his first and last days, which could be years from the day the value was taken (Gregg Popovich: the list was 2019, the value 2002). Players whose careers were split at 1996-97 (Patrick Ewing, Glen Rice, Larry Johnson, Steve Smith and others) now carry their ages, games and draft slots through: Holding, missed games and a few GM Value Added figures change; no decision grade does.
