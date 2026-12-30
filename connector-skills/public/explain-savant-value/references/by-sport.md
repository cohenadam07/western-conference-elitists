# Savant value, sport by sport

The same words the tools give. UFC Savant, International Savant and the coaching and GM Savants have no Savant value of their own.

## NBA Savant

Where: `nba_get_player_profile`, `nba_all_savant_team`.

Savant value is a season total: the points a player has been worth above a replacement-level player (the 25th percentile of qualified players) at his own position. It is how well he played times the possessions he played, so missed games and a small role lower it. A list by it shows the most valuable seasons (so far, while a season is on), not the best players or the best prospects.

What counts: scoring (efficiency first, with some credit for how much of the offense he uses), assists and turnovers, rebounding, and steals and blocks, each weighed by how it goes with how much better a team is with a player on the floor than off it, and by how much of it follows a player to a new team. From 2007-08 a smaller part is his luck-adjusted on/off, beyond what his box score explains.

What it misses: defense that does not show up in steals, blocks, defensive rebounds or on/off, and the strength of the opponents he faced.

## CBB Savant (men's college basketball)

Where: `cbb_get_player_profile`, `cbb_leaderboard` with stat "value", `cbb_all_savant_team`. For the best players rather than the most valuable seasons, see `college-player-rating.md`.

Savant value is a season total: the points a player has added over an average D1 player, at any position. It is how good he has been (his player rating without its recruiting part) times the possessions he played, so missed games and a small role lower it. A list by it shows the most valuable seasons (so far, while a season is on), not the best players or the best prospects.

What counts: opponent-adjusted scoring, passing and turnovers, rebounding, and steals and blocks, with his team's strength, his role and position. From 2024-25, what his lineups did beyond that is added. A game decided by 15 or more counts at the share of a game he plays in closer ones, so sitting out a blowout does not cost him. Recruiting stars, votes and awards are not in it.

What it misses: defense beyond steals, blocks and rebounds. His team's strength is part of it, so a player on a great team gets some credit for the team.

Zero is an average D1 player whatever his position, so players at different positions can go on one list. WCE's All-Savant Teams use the same number against the average player at his own position (position_value).

The All-Savant Player of the Year is the most Savant value at any position. When others are within 3% of the top total, it goes to whoever of them was better per possession; it is shared only when that man and another of them are less than a point apart. `cbb_all_savant_team` has it for the country or one conference.

## NFL Savant

Where: `nfl_get_player_profile`, `nfl_leaderboard` with no stat, `nfl_all_savant_team`.

Savant value is a season total: the expected points a player has been worth above a replacement-level player (the 25th percentile of qualified players) at his own position. It is how well he played times the snaps he played, so missed games and a small role lower it. A list by it shows the most valuable seasons (so far, while a season is on), not the best players or the best prospects.

What counts: each position is graded on its own job (a quarterback on passing and designed runs, a receiver on earning targets and what he does with them, a corner on coverage, plays on the ball, penalties and run support). Each stat counts by how much of it repeats, how much follows a player to a new team and what it is worth in points; a small sample is pulled toward average.

What it misses: teammates and play-callers are not fully taken out, and most of an offensive lineman's value is his line's play while he was on the field.

## CFB Savant (college football)

Where: `cfb_get_player_profile`, `cfb_leaderboard` with stat "value", `cfb_all_savant_team`.

Savant value is a season total: the expected points a player has been worth above a replacement-level player (the 25th percentile of qualified players) at his own position. It is how well he played times how much he played, so missed games and a small role lower it. A list by it shows the most valuable seasons (so far, while a season is on), not the best players or the best prospects.

What counts: for quarterbacks, backs and receivers, expected points added on their plays, adjusted for the defenses they faced. For defenders, sacks, other tackles for loss, run stops, interceptions, pass break-ups, forced fumbles and quarterback hurries, each worth what such a play costs an offense, adjusted for the offenses they faced. For kickers and punters, their kicks against expectation. The offensive line is valued only as a unit.

What it misses: a defender gets nothing for a throw he prevented without touching it, and nothing splits a completion between the passer, the receiver and the line. FBS-vs-FBS games only.
