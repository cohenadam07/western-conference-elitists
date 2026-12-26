// api/_value-guide.js — what Savant value measures, in words an assistant can repeat (Dec 2026).
//
// Savant value is the number the All-Savant Teams and most of WCE's posted lists rank on, and readers take
// those lists for "best players". The tools gave the number and its rank with no account of what it is, so an
// assistant explaining a list had to guess. These are the only words for it: every tool that shows Savant value
// reads them here, and the explain-savant-value skill prints them (connector-skills/public).
//
// Each line is a claim about a model, so tools/savant-mcp/valueguide.mjs holds them to the models' own files:
//   nba  public/savant-value.json, tools/savant-value/value.py
//   cbb  pipeline/college/seed/value_model.json, pipeline/college/college_value.py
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
    what: WHAT('points', 'the possessions he played'),
    counts: 'What counts: shooting efficiency times how much he shoots, assists and turnovers, rebounding, and steals and blocks, adjusted for the opponents he faced and weighed by how they go with college teams\' results. From 2024-25 a smaller part is how his team does with him on and off the floor; earlier seasons are box score only, so do not compare values across that line. Taking a lot of shots earns nothing by itself: a big scorer with ordinary efficiency gains little.',
    misses: 'What it misses: defense that does not show up in steals, blocks, defensive rebounds or on/off. It adjusts for opponents but not for how good his own team is, so it can run high on players from weaker teams.',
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
ACROSS.cbb = ACROSS.nba
ACROSS.cfb = ACROSS.nfl

const WHY = {
  nba: 'If someone asks why a player is high or low, give the reason and not only his rank: savant_value in nba_get_player_profile has his parts (scoring, playmaking, rebounding, defense, on-floor impact) and his rate per 100 possessions.',
  cbb: 'If someone asks why a player is high or low, give the reason and not only his rank: savant_value in cbb_get_player_profile has his parts (scoring, playmaking, rebounding, defense, floor), his rate per 100 possessions and the possessions he played.',
  nfl: 'If someone asks why a player is high or low, give the reason and not only his rank: savant_value in nfl_get_player_profile has his points by part of the job.',
  cfb: 'If someone asks why a player is high or low, give the reason and not only his rank: savant_value in cfb_get_player_profile has his rate, the replacement rate and his volume.',
}

/** The whole account, for a result that ranks players by Savant value. */
export const valueNotes = (sport) => [VALUE_GUIDE[sport].what, VALUE_GUIDE[sport].counts, VALUE_GUIDE[sport].misses, ACROSS[sport], WHY[sport]]

/** One line, for a result where Savant value is one number among many. */
export const VALUE_SHORT = 'Savant value is a season total, how well he played times how much, against a replacement-level player at his position: the most valuable seasons, not the best players.'
