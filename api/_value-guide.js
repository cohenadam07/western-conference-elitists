// api/_value-guide.js — what Savant value measures, in words an assistant can repeat (Dec 2026).
//
// Savant value is the number the All-Savant Teams and most of WCE's posted lists rank on, and readers take
// those lists for "best players". The tools gave the number and its rank with no account of what it is, so an
// assistant explaining a list had to guess. These are the only words for it: every tool that shows Savant value
// reads them here, and the explain-savant-value skill prints them (connector-skills/public).
//
// Each line is a claim about a model, so tools/savant-mcp/valueguide.mjs holds them to the models' own files:
//   nba  public/savant-value.json, tools/savant-value/value.py
//   cbb  public/savant-cbb.js (seasonValue): the player rating times playing time, since Dec 2026
//   nfl  pipeline/football/award.py, award_weights.json
//   cfb  pipeline/cfb/value.py, pipeline/cfb/numbers.py
// Change a model and that check fails until the words here are true again.

const WHAT = (unit, volume) => `Savant value is a season total: the ${unit} a player has been worth above a replacement-level player (the 25th percentile of qualified players) at his own position. It is how well he played times ${volume}, so missed games and a small role lower it. A list by it shows the most valuable seasons (so far, while a season is on), not the best players or the best prospects.`

export const VALUE_GUIDE = {
  nba: {
    what: WHAT('points', 'the possessions he played'),
    counts: 'What counts: scoring (efficiency first, with some credit for how much of the offense he uses), assists and turnovers, rebounding, and steals and blocks, each weighed by how it goes with how much better a team is with a player on the floor than off it, and by how much of it follows a player to a new team. From 2007-08 a smaller part is his luck-adjusted on/off, beyond what his box score explains.',
    misses: 'What it misses: defense that does not show up in steals, blocks, defensive rebounds or on/off, and the strength of the opponents he faced.',
  },
  cbb: {
    what: 'Savant value is a season total: the points a player has added over an average D1 player, at any position. It is how good he has been (his player rating without its recruiting part) times the possessions he played, so missed games and a small role lower it. A list by it shows the most valuable seasons (so far, while a season is on), not the best players or the best prospects.',
    counts: "What counts: opponent-adjusted scoring, passing and turnovers, rebounding, and steals and blocks, with his team's strength, his role and position. From 2024-25, what his lineups did beyond that is added. A game decided by 15 or more counts at the share of a game he plays in closer ones, so sitting out a blowout does not cost him. Recruiting stars, votes and awards are not in it.",
    misses: "What it misses: defense beyond steals, blocks and rebounds. His team's strength is part of it, so a player on a great team gets some credit for the team.",
  },
  nfl: {
    what: WHAT('expected points', 'the snaps he played'),
    counts: 'What counts: each position is graded on its own job (a quarterback on passing and designed runs, a receiver on earning targets and what he does with them, a corner on coverage, plays on the ball, penalties and run support). Each stat counts by how much of it repeats, how much follows a player to a new team and what it is worth in points; a small sample is pulled toward average.',
    misses: 'What it misses: teammates and play-callers are not fully taken out, and most of an offensive lineman\'s value is his line\'s play while he was on the field.',
  },
  cfb: {
    what: WHAT('expected points', 'how much he played'),
    counts: 'What counts: for quarterbacks, backs and receivers, expected points added on their plays, adjusted for the defenses they faced. For defenders, sacks, other tackles for loss, run stops, interceptions, pass break-ups, forced fumbles and quarterback hurries, each worth what such a play costs an offense, adjusted for the offenses they faced. For kickers and punters, their kicks against expectation. The offensive line is valued only as a unit.',
    misses: 'What it misses: a defender gets nothing for a throw he prevented without touching it, and nothing splits a completion between the passer, the receiver and the line. FBS-vs-FBS games only.',
  },
}

const ACROSS = {
  nba: 'Each player is measured against his own position, so two players at different positions are not measured against the same man.',
  nfl: 'Quarterbacks have the most points at stake, so theirs run far above everyone else\'s: compare players within a position.',
}
ACROSS.cbb = 'Zero is an average D1 player whatever his position, so players at different positions can go on one list. WCE\'s All-Savant Teams use the same number against the average player at his own position (position_value).'
ACROSS.cfb = ACROSS.nfl

const WHY = {
  nba: 'If someone asks why a player is high or low, give the reason and not only his rank: savant_value in nba_get_player_profile has his parts (scoring, playmaking, rebounding, defense, on-floor impact) and his rate per 100 possessions.',
  cbb: 'If someone asks why a player is high or low, give the reason and not only his rank: cbb_get_player_profile has his rate per 100 possessions and his possessions (savant_value) and what his rating is made of (player_rating).',
  nfl: 'If someone asks why a player is high or low, give the reason and not only his rank: savant_value in nfl_get_player_profile has his points by part of the job.',
  cfb: 'If someone asks why a player is high or low, give the reason and not only his rank: savant_value in cfb_get_player_profile has his rate, the replacement rate and his volume.',
}

/** The whole account, for a result that ranks players by Savant value. */
export const valueNotes = (sport) => [VALUE_GUIDE[sport].what, VALUE_GUIDE[sport].counts, VALUE_GUIDE[sport].misses, ACROSS[sport], WHY[sport]]

/** One line, for a result where Savant value is one number among many. */
export const VALUE_SHORT = 'Savant value is a season total, how well he played times how much, against a replacement-level player at his position: the most valuable seasons, not the best players.'
/** The same for men's college basketball, where the zero is an average D1 player. */
export const CBB_VALUE_SHORT = 'Savant value is a season total, how good he has been times how much he has played, against an average D1 player at any position: the most valuable seasons, not the best players.'

// ---- the college player rating (Dec 27 2026) ----
// Adam: "Make sure you update the connector and stuff so it knows what this is and what to use it for." These are the only
// words for it. tools/savant-mcp/ratingguide.mjs holds each claim to the model and to the published proof (rating-proof.json).
export const RATING_KEYS = ['prtg', 'prtg_o', 'prtg_d']
export const RATING_SHORT = 'Player rating is how good he has been per possession this season, on one scale for every position; Savant value is what his season has added up to.'
export const RATING_GUIDE = {
  what: 'The player rating is how many points per 100 possessions better than an average D1 player a man makes his team, at any position: his offensive rating plus his defensive rating. It is a rate, not a total, so it does not reward minutes.',
  use: 'Use it for who has been the best player, for comparing players at different positions, and for what a player may bring to a team next season, transfers included. Use Savant value for whose season has been worth the most, and for WCE\'s All-Savant Teams.',
  counts: "What counts: opponent-adjusted scoring, passing and turnovers, rebounding, and steals and blocks, with his team's strength, his role, recruiting stars and position. From 2024-25, what his lineups did beyond that is added. It uses that season only.",
  early: 'Unsettled until he has played 10 games: after 2 games it is typically 3.2 points from where he ends the season, after 10 games 1.7. Players a point or so apart are a tie.',
  misses: "What it misses: defense beyond steals, blocks and rebounds. For the next season it runs about half a point low on freshmen and more than a point high on stars of weak teams.",
  proof: "Why it matters: add up a team's players by last season's ratings and it names the better of two teams 85% of the time, against 80% for points per game (2017-18 to 2025-26). https://wcehoops.com/cbb-savant#ratings/why shows it. It has not been tested against other sites' player ratings, so never say it beats one.",
}
/** The whole account, for a list ranked by the rating. */
export const ratingNotes = () => [RATING_GUIDE.what, RATING_GUIDE.use, RATING_GUIDE.counts, RATING_GUIDE.early, RATING_GUIDE.misses, RATING_GUIDE.proof]
