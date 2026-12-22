---
name: what-drives-production
description: Explain why an NBA or men's college player's or team's numbers are what they are, or why they changed - split scoring into volume, shot quality, shot-making and free throws, separate role from skill, and say which part should last. Use for "why is he scoring more", "what changed", "what's behind the breakout or slump", "why is this offense or defense good".
---

# What drives production

Break the result into parts that add up, find which part moved, then say whether that part lasts. Never explain a change with a story the parts don't show.

## A player

**1. Volume or efficiency?** Compare points per 75 possessions (per 70 in college), usage and true shooting with last season. Points rise because he uses more, scores better on each chance, or plays more minutes. Per-game points mix all three, so don't stop there.

**2. If efficiency moved, split it.** Effective FG% is exactly two parts:

> eFG% = shot quality + shot-making

- **Shot quality** (expected eFG%) is where and how he shoots. It comes from role, teammates and choices, and mostly lasts.
- **Shot-making** (over expected) is how the shots fell. It is part skill, part luck.
- **Free throws** are the rest of true shooting: how often he gets there and how well he shoots them.

| Year-to-year change in true shooting | NBA | College |
|---|---|---|
| Correlation with the change in shot-making | .84 | .82 |
| Correlation with the change in shot quality | .39 | .20 |
| Shot quality repeats next season | .89 same team, .81 new team | .62 |
| Shot-making repeats next season | .60 same team, .48 new team | .33 |

So most hot and cold years are shot-making, and shot-making is the part that fades, more so in college. A gain that comes from better shots deserves more belief than the same gain from better luck on them.

In the NBA both parts are on the card. In college the card has shot-making; shot quality is eFG% minus shot-making (use the raw values, and seasons that track it).

**3. If volume moved, find where it came from.** More minutes, more usage per minute, or a teammate leaving or hurt. In the NBA, `nba_player_splits` with `with_without` tests the teammate, `play_types` shows which actions grew, `months` shows when. In college, use `cbb_team_profile` for who left and `cbb_player_career` for the arc.

**4. Then the rest of the card.** Creation (assists, turnovers), rebounding and defense. In the NBA, changes in offensive BPM track true shooting (.67) more than usage (.42) or assists (.29).

## A team

- Start with offense and defense, luck-adjusted, against last season and the league.
- Then the four factors on each side: shooting, turnovers, offensive rebounds, free throws. Say which moved the most in rank, and give the rate.
- Split shooting the same way: shot diet, then making. Opponents' 3-point % is mostly luck over a few weeks; opponents' rim and 3-point attempts are defense.
- Then who: minutes gained and lost, injuries, a new coach. In the NBA use `nba_team_profile` and `nba_team_rankings`; in college `cbb_team_profile`, `cbb_team_rankings` and `cbb_play_context`.
- In college, look at the schedule first. A November rating is partly who they played.

## What you may claim

- "His scoring is up **because** of X" needs X to have moved, by enough, at the same time. If two things moved together, say you can't separate them.
- With and without a teammate is a clue, not proof: it also changes who else is on the floor. Give possessions on both sides.
- To hold several things equal across many players, use a regression (`savant_analyze`, where the connection has it). It still isn't cause.
- Put a rough size on each part ("about two thirds of the rise is shot-making") only when the arithmetic shows it, and show the arithmetic on request.

## Answer

Lead with the driver in one sentence. Then the parts, before and after, with samples. Then which part should last and which should fade. For how much to trust a small sample and how class, age or a transfer changes the expectation, use `basketball-analyst`.
