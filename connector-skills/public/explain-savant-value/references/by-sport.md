# Savant value, sport by sport

The same words the tools give. UFC Savant, International Savant and the coaching and GM Savants have no Savant value of their own.

## NBA Savant

Where: `nba_get_player_profile`, `nba_all_savant_team`.

Savant value is a season total: the points a player has been worth above a replacement-level player (the 25th percentile of qualified players) at his own position. It is how well he played times the possessions he played, so missed games and a small role lower it. A list by it shows the most valuable seasons (so far, while a season is on), not the best players or the best prospects.

What counts: scoring (efficiency first, with some credit for how much of the offense he uses), assists and turnovers, rebounding, and steals and blocks, each weighed by how it goes with how much better a team is with a player on the floor than off it, and by how much of it follows a player to a new team. From 2007-08 a smaller part is his luck-adjusted on/off, beyond what his box score explains.

What it misses: defense that does not show up in steals, blocks, defensive rebounds or on/off, and the strength of the opponents he faced.

## CBB Savant (men's college basketball)

Where: `cbb_get_player_profile`, `cbb_leaderboard` with stat "value", `cbb_all_savant_team`. For the best players rather than the most valuable seasons, see `college-player-rating.md`.

Savant value is a season total: the points a player has been worth above a replacement-level player (the 25th percentile of qualified players) at his own position. It is how well he played times the possessions he played, so missed games and a small role lower it. A list by it shows the most valuable seasons (so far, while a season is on), not the best players or the best prospects.

What counts: shooting efficiency times how much he shoots, assists and turnovers, rebounding, and steals and blocks, adjusted for the opponents he faced and weighed by how they go with college teams' results. From 2024-25 a smaller part is how his team does with him on and off the floor; earlier seasons are box score only, so do not compare values across that line. Taking a lot of shots earns nothing by itself: a big scorer with ordinary efficiency gains little.

What it misses: defense that does not show up in steals, blocks, defensive rebounds or on/off. It adjusts for opponents but not for how good his own team is, so it can run high on players from weaker teams.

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
