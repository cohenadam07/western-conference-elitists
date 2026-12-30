---
name: explain-savant-value
description: What WCE's Savant value measures in each sport, and how to explain, title or defend a Savant value list accurately, including replies to people who say a player is too high, too low or missing. Use before posting, captioning, describing or answering questions about Savant value, an All-Savant Team or any WCE ranking built on it.
---

# Explaining Savant value

**In one sentence:** Savant value is how many points a player has been worth this season above a replacement-level player at his own position: how well he has played, times how much he has played. In men's college basketball the comparison is an average Division I player at any position.

It is a season total. So a list by it shows **the most valuable seasons so far**. It is not a list of the best players, the best pro prospects, or who will be best next year. Most arguments about a list come from reading it as "best players".

What goes into it differs by sport. Read `references/by-sport.md` for the sport you are writing about before you say what counts; never carry one sport's recipe to another.

## Titles and captions

- Say "most valuable seasons so far" or "most valuable guards in college basketball so far, by Savant value". Drop "so far" once the season is over.
- Don't title it "best players", "best guards" or "top prospects".
- Name the season, the date the data runs through, and who players are compared with: a replacement at their position, or in men's college basketball an average Division I player.
- WCE's college basketball All-Savant Teams are picked by Savant value against the average player at his position, with no votes. Never call them All-Americans: the AP and others name those. The same goes for the All-Savant Player of the Year: give the award its full name, because it is not one of the voted ones.

**If they want the best college players, use the other number.** Men's college basketball also has a player rating (stat `prtg` in `cbb_leaderboard`): how good a player has been per possession, on one scale for every position. Use it for "who is the best", for comparing a guard with a center, and for who may help a team next season. Title that list "best players so far, by player rating". What it is, what it misses and how it was tested: `references/college-player-rating.md`.

## When someone asks why a player is high, low or missing

Give the reason, not only his rank.

1. Get his profile for that season: `cbb_get_player_profile`, `nba_get_player_profile`, `nfl_get_player_profile` or `cfb_get_player_profile`. The Savant value part of it holds the total, his rank, and what the total is made of. In men's college basketball that is his rate and his possessions; what the rate is made of is in the player rating beside it.
2. Find what moves it. Is it how much he played (games, possessions, snaps), or how well (which part is high or low)? Compare his parts with a player near the top of the same list.
3. Say it in plain words with one or two numbers: he missed games; his turnovers cost him; his shooting efficiency is ordinary for how much he shoots; his passing carries him.
4. If he is missing, check that he qualifies, that his position is the one the list covers, and that the list shows enough rows.
5. Run the `check-numbers` skill on the reply.

## Common complaints and fair answers

| They say | What is true |
|---|---|
| "He's not better than X" | The list doesn't say he is. It says his season so far has been worth more. |
| "X is the best player in the country and he's not even on here" | Check his games and minutes first. A star who has missed time has had less time to add value. |
| "He averages 25, how is he this low?" | Points a game is not an ingredient by itself. What he does with his shots, his passing and turnovers, and the rest of his game are. |
| "He plays nobody" | College stats are adjusted for the opponents faced. In college basketball his own team's strength is part of the number too; in college football it is not. NBA value is not adjusted for opponents. |
| "What about defense?" | In basketball, defense counts mostly through steals and blocks, with a smaller part from how the team does with him on the floor. A good defender who gets few of either is undersold. Say so. |

A short reply that is always true: "This isn't a best player list. It's whose season has been worth the most so far, compared with a baseline player. Miss games and you drop."

## Don't

- Don't say it proves one player is better than another.
- Don't say it predicts next season, a pro career or a game, and don't say it beats another site's rating, unless a WCE article or page says so and you link it.
- Don't compare values across sports, and don't rank players at different positions against each other as if the yardstick were the same (men's college basketball is the exception: one yardstick for everyone). In football, quarterbacks run far above everyone.
- Don't defend a number you haven't looked up. If the critic has a point, such as defense the box score misses, agree with it.
