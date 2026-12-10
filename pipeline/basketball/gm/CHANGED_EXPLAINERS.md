# GM Savant 1.2.0: the explainers changed this round

As the page will show them (the version, the change log and the release itself wait for Adam). New entries are marked (new). Round 2 (Dec 1, evening) changed the two against-cost entries again; their round-1 text is under "Round 1" and the live text under "Was". B33 (Dec 9) added the sign-and-trade exclusion and "before he has played a season" to Value of players kept, At the time and Re-signing and extensions against cost.

## Left behind

**What it is.** The value of the roster and picks he handed to the next GM. For an active GM, who hasn't handed the team on yet, it is the projected value of his current roster, and it updates nightly.

**How it's calculated.** Every player and pick on the books that day, ten seasons ahead (5% a year). For a finished tenure: what the team actually got, with seasons not played yet weighted by expected control. For an active GM: the projected value of the players and picks on the books today, weighted by the chance the team still controls them (his share of it where two people run the team); it is recalculated with each nightly refresh. Each later season is weighted by the chance the team still controls the player then: 1 while his contract runs (a contract follows him through trades; a sign-and-trade ends it), then the yearly rate at which teams have kept players like him (projected value, age, seasons in the league, restricted or unrestricted, time with the team), and the average curve by years ahead where his contract is not on file. A pick counts in full through its first-round rookie deal, then at the same rates. Valued the day charge of the team changed hands. When no source dates a handover, the days in between are shared: decisions are split, and so is the roster, half at the first day and half at the last. Where the shared days end within 15 days after opening night, the at-the-time figure is taken the day before it, and the as-it-turned-out figure on the last shared day, so a player drafted in those days counts for what he became, shared like his draft. What one GM left always equals what the next inherited, on the same basis.

**The data.** The transaction ledger; Savant value for seasons played; our projection and pick models for seasons not played yet.

**Limits.** A contract ends at the player's next signing with any team, a declined option or a waiver, and most are read from the seasons he played out: some hindsight in the at-the-time values. Option history before 2026-27 is mostly not on file. The rates are an average: a star who always re-signed is counted below what happened. Projections are the model's view on that day.

> Was: Contract lengths are the seasons actually played out, so a player's later opt-out or waiver shortens the contract it is read from: some hindsight in the at-the-time values. Option history before 2026-27 is not on file. The rates are an average: a star who always re-signed is counted below what happened. Projections are the model's view on that day.

## Inherited

**What it is.** The value of the roster and picks he was handed on his first day.

**How it's calculated.** As Left behind, on his first day. Subtracted, so a GM is not credited for talent that was already there. When what he took over is at least twice everything else in his number combined (his production and what he left), the card names the inherited players who made up most of it. Valued the day charge of the team changed hands. When no source dates a handover, the days in between are shared: decisions are split, and so is the roster, half at the first day and half at the last. Where the shared days end within 15 days after opening night, the at-the-time figure is taken the day before it, and the as-it-turned-out figure on the last shared day, so a player drafted in those days counts for what he became, shared like his draft. What one GM left always equals what the next inherited, on the same basis. For an active GM it is the projection on that day, while the previous GM's card shows what the roster went on to produce, so those two figures differ.

**The data.** As Left behind.

**Limits.** A contract ends at the player's next signing with any team, a declined option or a waiver, and most are read from the seasons he played out: some hindsight in the at-the-time values. Option history before 2026-27 is mostly not on file. The rates are an average: a star who always re-signed is counted below what happened.

> Was: Contract lengths are the seasons actually played out, so a player's later opt-out or waiver shortens the contract it is read from: some hindsight in the at-the-time values. Option history before 2026-27 is not on file. The rates are an average: a star who always re-signed is counted below what happened.

## Value of players kept (was: Re-signing and extensions)

**What it is.** The value of the players he re-signed or extended. Not a grade: it ignores what they were paid and for how long.

> Was: The value of the players he kept.

**How it's calculated.** Each re-signed or extended player's value over the next ten seasons at 5%. It is shown, not added: no player moves, so the move that brought him in already holds that value. Two contracts are not counted: a team's own draft pick signing his first contract, before he has played a season (the draft counts him), and the signing half of a sign-and-trade (the trade counts him).

> Was: Each re-signed or extended player's value over the next ten seasons at 5%: the value kept by not letting him go. It is shown, not added: no player moves, so the move that brought him in already holds that value. A signing counts as a re-signing when his team held his rights just before (his previous contract or draft rights).

**The data.** The transaction ledger, Savant value.

**Limits.** It rewards having stars to re-sign, so it is on its own scale and gets no percentile. The grade is Re-signing and extensions against cost.

> Was: This rewards having stars to re-sign, so it is on its own scale and gets no percentile. Against cost (its own row) it does not repeat either.

## At the time

**What it is.** The decision's grade with only what was known that day.

**How it's calculated.** Projected value gained minus projected value given up, from models fit only on seasons before the decision. For a signing, re-signing or extension with its contract on file (2005-06 on): value over what he was paid, over the contract. Tap the number for the model version.

> Was: Projected value gained minus projected value given up, from models fit only on seasons before the decision. Tap the number for the model version.

**The data.** Point-in-time snapshots stored for every decision.

**Limits.** Blank before 1985 (not enough earlier seasons), for drafts without a consensus board, for a drafted player's first contract (the draft grade counts him), and for the signing half of a sign-and-trade (the trade counts him). A signing with no contract on file is judged without salaries.

> Was: Blank before 1985 (not enough earlier seasons) and for drafts without a consensus board.

## How it turned out

**What it is.** The decision's grade looking back.

**How it's calculated.** What the decision actually produced: what came in minus what went out, each at its own production from that day on, plus projections for seasons not yet played; ten seasons ahead at 5%. For a signing, re-signing or extension with its contract on file: what he produced over the contract against what he was paid; a ring marks a contract still running, whose seasons to come count today's projection.

> Was: What the decision actually produced: what came in minus what went out, each at its own production from that day on, plus projections for seasons not yet played; ten seasons ahead at 5%. A re-signing shows the value it kept, which is not added to his totals.

**The data.** Savant value, the transaction ledger.

**Limits.** Recent decisions are mostly projection.

## Free agency against cost

**What it is.** How much more his signings were worth than what they were paid, in Savant points.

**How it's calculated.** A market model, fitted on every signing and extension since 2005-06, says what a player like him was paid that summer: his projected value, age and contract length and what else was known that day (the inputs kept are the ones that predicted pay better out of sample); what he was paid before is left out on purpose, so a market grade never depends on his last contract. A maximum salary only says the market would have paid at least that, and a minimum that it would have paid at most that. At signing: the pay the model predicts (no less than his minimum) minus his actual pay, turned into points at that summer's price, over every season of the contract, played or not, through any trade. As it turned out: what he produced in seasons played, what he has produced so far plus the rest projected in the season in progress, and today's projection after it. A contract ends at his next signing with any team or a declined option. A waived contract is graded at the time as signed; as it turned out, the seasons after the waiver produce nothing and cost what the team still owed.

> Round 1: A market model, fitted on every signing and extension since 2005-06, says what a player like him was paid that summer: his projected value, age and contract length, what he was paid before, his years of service, how late in the summer he signed, and whether he had been waived or bought out. A maximum salary only says the market would have paid at least that, and a minimum that it would have paid at most that. At signing: the pay the model predicts (no less than his minimum) minus his actual pay, turned into points at that summer's price, over every season of the contract, played or not, through any trade. As it turned out: what he produced in seasons played, what he has produced so far plus the rest projected in the season in progress, and today's projection after it. A contract ends at his next signing with any team, a declined option, or a waiver.

> Was: A market model, fitted on negotiated signings since 2005-06, says what players with that projected value, age, position and contract length were paid that summer. At signing: the pay the model predicts minus his actual pay, turned into points at that summer's price, over the contract's seasons (through any trade). As it turned out: the same with what he produced in those seasons in place of the projection. Minimum deals count; a season on a rookie-scale deal belongs to the draft grade.

**The data.** Verified salaries from the Contract tab; GM Savant's projection on the day he signed; Savant value. For seasons whose cap is not set, the Contract tab's projection.

> Was: Verified salaries from the Contract tab; GM Savant's projection on the day he signed; Savant value.

**Limits.** From 2005-06: earlier signings are judged without salaries, and are not ranked beside these. A contract still running is marked in progress, and its grade moves until it ends. A young player's max deal signed on or right after his rookie deal reads low (marked): the projection underrates young stars until the models are revisited. Which deals come out as minimums or maximums is partly chance; the model is checked each night against what an exactly right model would show.

> Round 1: From 2005-06: earlier signings are judged without salaries. A contract still running is marked in progress, and its grade moves until it ends. A season cut off by a waiver is left out, and what the team still owed him with it. Which deals come out as minimums or maximums is partly chance, so the lowest-paid deals grade a little above zero on average and the highest-paid a little below.

> Was: From 2005-06: earlier signings are judged without salaries. Seasons through 2025-26 only, so a deal still running is graded on the part already played. Max deals grade below zero on average because max-deal players are paid more than their projections predict, not because the projections sell stars short: checked against what the top 10% went on to produce, the projections run slightly high, and for max-deal players they land on target. It does not repeat from one half of a GM's deals to the other, so it has no percentile.

## Re-signing and extensions against cost

**What it is.** How much more the players he kept were worth than what keeping them cost, in Savant points.

**How it's calculated.** As Free agency against cost, for re-signings and extensions: the points the market would have had to be paid for, minus the points his pay bought, over the contract. An extension's seasons start after the contract it extends. A team's own draft pick signing his first contract, before he has played a season, is not a re-signing: the draft grade already counts him. Nor is the signing half of a sign-and-trade: the trade does.

> Was: As Free agency against cost, for re-signings and extensions: the points the market would have had to be paid for, minus the points his pay bought, over the contract.

**The data.** As Free agency against cost; extensions from GM Savant's record.

**Limits.** From 2005-06. A contract still running is marked in progress. A young player's max or near-max extension on his rookie deal reads low, and is marked: the projection underrates young stars. Extensions before 2020 are mostly not on file.

> Round 1: From 2005-06. A contract still running is marked in progress. Extensions before 2020 are mostly not on file.

> Was: From 2005-06, and through 2025-26. Most max deals are re-signings or extensions, and max deals grade below zero on average (see Free agency against cost). Some extensions are not on file (LeBron James, 2021). It does not repeat from one half of a GM's deals to the other, so it has no percentile.

## Value over ten seasons (not a grade) (new)

**What it is.** What the player was projected to be worth, and turned out to be worth, to the team over ten seasons, whatever the contract's length or pay.

**How it's calculated.** Until 1.2.0 this was a signing's, re-signing's or extension's grade. The grade is now value over what he was paid, over the contract.

**The data.** The transaction ledger, Savant value.

**Limits.** It says nothing about the price.

## On the page and in the tables, not explainers

- Decision log: the columns "Against cost, at signing" and "Against cost, turned out" are gone (the two headline grades are now those numbers for a signing, re-signing or extension with its contract on file); in their place, "Value over ten seasons (not a grade)", at the time and turned out. A gold ring before the turned-out grade marks a contract still running; tapped, it says so and through which season.
- Decision log: "signed draft pick" is a type of its own, with no grades. A signing with no contract on file says "judged without salaries" among its flags; the "pending the Contract tab" flags are gone.
- Skills: "Re-signing and extensions" (its own scale) is now "Value of players kept", and says it is not a grade.
- Connector, nba_gm_decisions: type "signed draft pick"; each decision says what it is graded on (graded_on), whether its contract is in progress and its last season, its value over ten seasons, and 1.1.0's cost grades beside the new ones.
- Data Room, nba.gm_decisions: at_time and turned_out follow the headline; new columns contract_last_season, in_progress, cost_grade_1_1_0, cost_grade_turned_out_1_1_0, salary_cost_1_1_0, market_would_pay_1_1_0, value_10y_at_time, value_10y_turned_out, type_1_1_0; grade_basis also names the basis of a signing, re-signing or extension; blended_* is null for a grade against pay; salary_cost, years_of_control and market_would_pay cover the whole contract.
- Contract tab, a player's earlier contracts: each now lists the seasons that are its own (Tre Jones's 2023 Spurs deal: two seasons, $19,000,000), and an extension that has not started is listed.
- Round 2: a gold ring and "reads low" beside a young player's max-extension grade (tap for why); "not ranked" beside a signing judged without salaries; Data Room columns `grade_runs_low` and `owed_after_waiver`; `salary_cost` is now pay while he played plus dead money owed; the connector's `nba_gm_decisions` lists graded decisions first and says `ranked` and `grade_runs_low` for each; `nba.gm_seasons` sums leave out signings judged without salaries from 2005-06.
