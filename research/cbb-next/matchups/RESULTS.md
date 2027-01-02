# Does a team shut down one kind of player?

Adam, Dec 30, 2026: "how the other team usually performs against this type of player or this type of stat ... if we just continue to track that, eventually we might be able to find these
interesting trends." Run Dec 30, 2026 on the rebuilt seasons: 15 finished seasons (2009-10 to 2025-26, not 2011-12 or 2012-13), men with a usual (8+ games of 10+ minutes) against D1 teams.

**Short answer.** Yes, a little, and mostly for big men. A defense changes **who gets shots** against it. It does **not** make one kind of player miss more than another: that never held up.
Most of what looks like shutting a man down is being a good defense against everybody.

## How it is measured
A man's night against his own usual, less what that defense does to everybody (as a share of his usual, not a flat number: with a flat number every center looked good against teams that
guard the three, because he takes none), less home and away. What is left, by kind of player, is the type effect.

## 1. Does it repeat? (`study.py`, `types.csv`)
Half of a team's games against the other half, and games before Feb 1 against games after. 1 is perfect, 0 is luck.

| What the defense did beyond its effect on everybody | half against half | before Feb 1 against after |
|---|---|---|
| Guards' shots | .44 | .39 |
| Centers' shots | .26 | .23 |
| Inside big men's shots (few threes, 20%+ usage) | .26 | .23 |
| Guards' points | .24 | .23 |
| Inside big men's points | .13 | .13 |
| Centers' points | .13 | .12 |
| Stars' points (28%+ usage) | .06 | .05 |
| Inside big men's two-point percentage | .03 | .04 |
| Centers' true shooting | .03 | .03 |
| Three-point shooters' three-point percentage | about 0 | about 0 |

For scale, what a defense does to **everybody** repeats far better, half against half: points .75, shots .75, threes taken .75, assists .71, rebounds .70, turnovers .65, two-point percentage .61,
true shooting .59. Three-point percentage is the exception at .17: a team can stop you taking threes, hardly stop you making them.

## 2. Is it worth anything? (`fit.py`, `fit.json`)
Every night after Feb 1, forecast from the games before it. How far to pull each effect toward "no different" was picked on 2009-10 to 2020-21 and scored on 2021-22 to 2025-26 (149,570 nights).
What the defense does to everybody takes 2.4% off the squared miss on points and 1.6% off shots. What it does to the position takes off another .11% and .29%; for centers .85% and 1.5%, for wings nothing.
Better in all five seasons, small every time: one night is mostly the man himself and luck.

## 3. Can a reader trust the number on the page? (`fifths.py`, `fifths.json`)
Defenses in fifths by what was expected of them on Feb 1, and what then happened. Points against each man's usual:

| | hardest fifth | 2 | 3 | 4 | easiest fifth |
|---|---|---|---|---|---|
| Centers, expected | -12.4% | -4.7% | 0.0% | +4.5% | +11.4% |
| Centers, after Feb 1 | **-10.2%** | -1.6% | +1.7% | +8.1% | +15.3% |
| Guards, expected | -10.0% | -4.0% | -0.1% | +3.9% | +9.8% |
| Guards, after Feb 1 | **-8.5%** | -3.2% | +1.0% | +4.6% | +8.5% |

Beyond what the defense does to everybody, the fifth hardest on centers was expected to cut 5.5% more, and cut 4.3% more.

## What went on the site
"Who do they slow down?" on a team's How they play tab, and a line on a player's page for one game: points and shots against each position, so far and what to expect. Rebuilt every morning
(`pipeline/college/next_matchups.py`). True shooting is shown once for everybody, because a position's own never held up.

## Left out, and why
Shooters' percentages, ball handlers' assists, rebounds by position, stars: they repeat too little to show a reader. `study.py` tracks all ten kinds of player on ten stats; run it again each summer.
Not on file: who guarded whom, so a double team and a good matchup look the same.

## 4. Who beats them? (`beats.py`, `beats.json`, Dec 30, 2026)
Adam: "is there anyone who plays better against them than their baseline". Game score, which already takes the opponent into account, against the average of a man's other nights: 15 finished
seasons, 1,215,569 nights of 10 or more minutes.

| When a man meets the same team again that season | first night | second night | beat his usual the second time |
|---|---|---|---|
| Men who beat their usual by 8 or more (4,355) | +9.7 | **+0.3** | 51% |
| The same men on another night, against somebody else | +9.7 | +0.2 | 49% |

Over all 270,502 repeat meetings the two nights go together at .03, and so do two nights against different teams (.04). The share of men who beat their usual against a team doesn't carry over from
before Feb 1 to after either (-.03). **So nobody has a team's number.** The card shows the best nights as what happened, says so, and leads with the positions, which do hold up (section 1).

## 5. Can a style beat a better team? (`styles.py`, `styles.json`, Dec 30, 2026)
Adam: "So despite the Mavs being the better team, the pacers perfectly countered them." D1, 15 finished seasons. A leftover is the margin less what the two teams' strengths and the site said.

| Question | Answer |
|---|---|
| Two teams meet twice (20,555 pairs): does the first leftover come back in the second? | No: -.08, where luck alone gives -.06 |
| One rule for all: does style A do better than it should against style B? Every pair of ten styles, learned on 19,236 games, scored on 10,406 later ones | The miss goes from 11.279 points to 11.279. Nothing |
| One team's own weakness (against pace, threes, size and so on), before Feb 1 and after | .02 or less, and nothing off the miss |

The ten: pace, threes taken, two-point shooting, rebounding, free throws drawn, assists, turnovers forced, threes allowed, height, one-man team. So no "bad matchup" number is on the site. What was
not tested, because it isn't on file for college: play types (ball screens, post-ups, isolation) and who guarded whom. The NBA has some of both, over seven-game series, and is the place to try again.

## 6. Should one huge night count less, and does a trend count more? (`trend.py`, `trend.json`, Dec 30, 2026)
Adam: "Are the number weighted by which exact players went off? ... it can't be blown out of proportion it only really matters if there's a trend." Forecasts of the same 149,570 later nights, as in
section 2. Change in the squared miss against the page's own way (minus is better):

| | points | shots |
|---|---|---|
| Every man counts the same, star or not | +.005% | +.042% |
| A better scorer counts for more, in step with his usual (**the page**) | 0 | 0 |
| A better scorer counts for even more (the power picked on the older seasons) | 0 | -.007% |
| One night capped at three typical misses (the cap picked on the older seasons) | -.003% | -.0004% |
| One night capped at one typical miss | -.001% | +.024% |
| How many nights went that way, added to by how much | +.001% | 0 |
| Believed more where most nights went that way | +.001% | 0 |

**None of it forecasts better.** What the page does to everybody and by position is worth 2.4% and 1.6%, so changes of a few thousandths of a percent are nothing. The page already counts a night by
what the man was expected to score, and already pulls small samples most of the way to zero; that is the protection. No math was changed.
