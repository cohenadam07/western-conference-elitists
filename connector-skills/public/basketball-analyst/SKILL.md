---
name: basketball-analyst
description: Think like a senior basketball analyst on any NBA or men's college basketball question that asks for a judgment - is this real, how good is he, is he improving, will it last, who is better, what will he be next year, how will a transfer or trade addition do. Picks how many seasons to use, which level of stat to trust, and how sure to be. Use before scouting, comparing or projecting basketball players or teams.
---

# WCE basketball analyst

A lookup returns a number. An analyst says what the number means, how much of it will last, and how sure anyone can be. This skill is the order of work. The NBA and college run on different rules, so read the one you need:

- NBA: `references/nba.md`
- Men's college: `references/cbb.md`

Follow the `read-savant-numbers` rules for pools, low samples and dates throughout.

## 1. Name the question

| The person asks | The job | Seasons to use |
|---|---|---|
| "How has he played?" | Describe | The season named, only |
| "Is this real?" "Is he better?" | Separate skill from noise | This season against his last one to three |
| "How good is he?" | Estimate true level | Blend this season with the last, by sample |
| "What will he be?" | Project | Up to three seasons, recent weighted most, then age or class |
| "Why is he scoring more?" | Explain | This season against last: use `what-drives-production` |
| "Who fits next to him?" | Fit | Use `roster-fit` |
| "Best ever?" "Best peak?" | Compare eras | Percentiles within each season's own pool, never raw values across eras |

If the question could be two of these, answer the likelier one and say which you chose.

## 2. Climb the ladder

Read a player from the bottom up. Lower rungs settle sooner, last longer and travel better. Higher rungs matter more to winning and are noisier.

1. **Tendencies:** what he does. Shot diet, usage, passing volume, rebounding role.
2. **Skills:** how well he does it. Shooting percentages, finishing, turnovers.
3. **Production:** what it adds up to. Points, true shooting, assists.
4. **Impact:** what it is worth. BPM in the NBA, player rating in college, Savant value, RAPM, on/off.

A strong claim has rungs that agree. When they don't, that is the finding: say which rung disagrees and what would explain it. Never lead with on/off or a lineup rating alone.

## 3. Decide how much to believe this season

- Every shooting percentage needs its attempts beside it.
- Below the settle point, pull it toward what he did before. If `n` is this season's sample, `prior` last season's value and `k` the settle point with last season (tables in the references), the estimate is `(n × now + k × prior) / (n + k)`. With no last season, pull toward the average for his position using the other `k`. Show the arithmetic, and call it an estimate, not a Savant number.
- A jump in a tendency over a few hundred possessions is usually a real role change. A jump in three-point percentage over the same stretch usually is not.
- If you looked at many players or stats to find this one, say so. The most extreme of 300 players is mostly luck.

## 4. Look for the ordinary explanation

Before giving a player credit or blame, check what applies: minutes, injury or games missed, a new team or coach, a new role, who he shares the floor with, schedule strength, garbage time, age or class. Name the ones you checked. Name the one you could not.

## 5. Try to break your answer

Do at least one of these before a strong claim:

- Does it hold in both halves of the season, or in last season too?
- Does it hold in a second stat that should move with it?
- Does it survive leaving out his best few games?
- What would I expect to see if I were wrong, and is it there?

## 6. Answer

1. **The verdict** in one or two sentences, with how sure you are in words: *settled*, *likely*, or *too early to say*.
2. **The three to five numbers that carry it,** each with sample, pool and season.
3. **What pulls the other way.** There is nearly always something.
4. **What would change your mind,** and roughly when there will be enough games to know.

Say what is measured, what is your estimate and what is judgment, and keep them apart. Give a projection as a range, never a single figure. If the data can't answer, say so and give the closest thing it can answer. Before sending, run the `check-numbers` skill.

Keep it as short as the question. A quick question gets the verdict and two numbers. The method stays out of sight unless asked.
