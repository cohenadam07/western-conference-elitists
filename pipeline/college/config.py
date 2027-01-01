"""
config.py — every stat on CBB Savant, in one registry.

One row per stat: key, label, group, kind, unit, direction, settle key, start season, and its
explainer (what, formula, source, sample). build.py writes it to public/cbb/registry.json, and the
page, the connector and the check all read that one file. A stat missing here does not exist.

kind:    skill     a percentile bar; higher is better after `lower` is applied
         context   same bars, labelled CONTEXT: colour reads as volume, not quality
unit:    pct1      a percentage, one decimal
         ftin/lb   height in inches shown as feet and inches; weight in pounds
         per       stored per possession, shown per 70 or per 100
         num1/num2 plain numbers
         sgn1      signed
lower:   True when a lower number is better. The percentile is flipped and the row says so.
adj:     True when the stat has an opponent-adjusted value (decided by the transfer test, adjust.py)
family:  box / pbp / court. Which games it needs; decides "not tracked".
"""
from collections import namedtuple

FIRST_SEASON = "2009-10"
FIRST_PBP = "2022-23"          # play-by-play stats need shot locations, which start here
# ESPN's own box scores fail the 98% gate in 2011-12 and 2012-13 (86%): there its blank games take the NCAA's box
# score, from SportsDataverse's files (ncaa_box.py). Everything before 2009-10 fails it too and stays off the site.
BOX_TIER = ["2009-10", "2010-11", "2011-12", "2012-13", "2013-14", "2014-15", "2015-16", "2016-17", "2017-18", "2018-19", "2019-20", "2020-21", "2021-22"]
LAUNCH = ["2022-23", "2023-24", "2024-25", "2025-26", "2026-27"]
SEASONS = BOX_TIER + LAUNCH
CURRENT = "2026-27"
LAST_FINAL = "2025-26"
VERSION = "2.0.0"
BOX_GATE = 0.98                # a box-tier season needs its player lines to add up on this share of D1 games
LINE_ERA = "2019-20"           # the three-point line moved to 22 ft 1.75 in
QUAL_MIN_SHARE = 0.30          # share of team minutes to enter the pools
MIN_POOL = 20                  # no pool under this; the page widens it and says so

ESPN = "ESPN box scores"
PBP = "ESPN play-by-play, rebuilt by WCE"
LIN = "Lineups rebuilt by WCE from ESPN substitutions (from Feb 2025) and CollegeBasketballData on-floor data (2024-25 before that)"
LOC = "Shot locations from ESPN (2025 on) and CollegeBasketballData (earlier)"

RAPM_EARLY = "Early: pools 2024-25 onward and firms up as the season goes."
# B59 (Dec 2026): a finished season's RAPM said it firms up as the season goes (Cameron Boozer, 2025-26). The early
# note is for the season in progress (index.json's final: false); a finished one says its pool is closed, and the
# stat's explainer, read with any season, says both.
RAPM_FINAL = "Final: the season is over, and its pool is 2024-25 through it."
RAPM_POOL = "Pools 2024-25 through the season shown; the season in progress firms up as it goes."
S = namedtuple("S", "key label group kind unit lower settle n family start what formula source sample")
S.__new__.__defaults__ = (None,)


def R(key, label, group, kind, unit, what, formula, source, sample="", lower=False, settle=None, n=None, family="box", start=None):
    return S(key, label, group, kind, unit, lower, settle or key, n, family, start or (FIRST_PBP if family == "pbp" else FIRST_SEASON), what, formula, source, sample)


PER = "per possession, shown per 70 or per 100"
# B113 (Dec 18 2026). On/off is a difference of two samples, on the floor and off it, and the thinner one
# decides how much it means: a starter's off-court side is often under 150 possessions. Measured by
# split-half reliability (pipeline/college/audit/onoff_settle.py, output
# pipeline/college/audit/onoff-settle.json): 2024-25 and 2025-26, clean games split in two by game id,
# 8,532 player pairs, reliability of half A against half B in bins of the thinner side, fitted to
# r(n) = n / (n + k). The halves agree at r = 0.08 (on/off) and 0.12 (luck-adjusted) at a mean of 225
# possessions on the thinner side. k is where reliability reaches one half, the same meaning as every
# other settle point on the site: about 3,500 and 2,300 possessions. No college player reaches that in
# a season, so every on/off bar is marked as settling and shows where it is likely to settle.
# B114: stats with one garbage-time side only, so the toggle cannot move them. The card and the connector
# say which side they always use instead of falling back silently. rapm*: rapm.py fits stints with garbage
# time out. bi: the box line (aggregate.counts, garbage time in). min_share, pace, sos, def_faced: every
# minute and possession he played. value: college_value reads each stat's garbage-in adjusted column.
GT_SIDE = {"rapm": "out", "rapm_o": "out", "rapm_d": "out", "bi": "in", "value": "in", "prtg": "in", "prtg_o": "in", "prtg_d": "in", "min_share": "in", "pace": "in", "sos": "in", "def_faced": "in",
           **{k: "out" for k in ("rimp_fg", "rimp_rate", "late_share", "late_efg", "oc_efg", "oc_tov", "oc_orb", "oc_ftr", "oc_oefg", "oc_otov", "oc_drb", "oc_oftr")}}
# 1.7.0's on/off splits, measured the same way (audit/court_settle.py, audit/court-settle.json: 7,362 player pairs, 3,760
# for the rim): the halves agree at 0.04 to 0.19, so nearly all of these are marked as settling too. Read on the thinner side
# (SETTLE_SAMPLE), whatever sample their own low-sample floor counts.
ONOFF_SETTLE = {"onoff": 3500, "onoff_luck": 2310,
                "oc_efg": 5870, "oc_tov": 1670, "oc_orb": 1400, "oc_ftr": 1010, "oc_oefg": 5430, "oc_otov": 1660, "oc_drb": 3890, "oc_oftr": 930,
                "rimp_fg": 5410, "rimp_rate": 970}
# a stat with one pool whatever the reader picks: the player rating is one list for every position
# The player rating settles by games. Nine seasons, 2017-18 to 2025-26, regulars (half their team's minutes, 20+ games): how far the rating
# after n games sits from the man's last one that season. Typical distance 3.2 points after 2 games, 2.3 after 5 or 6, 1.7 after 10 (77%
# within 2 points, correlation .89), 1.3 after 13 to 15. Under 10 games it is marked unsettled. GAMES_PULL: a rating after n games is best
# read as n games of it and 2 of the pool's average ("likely to settle at"); 1 to 2.5 do about as well, on each half too.
GAMES_SETTLE = {"prtg": 10, "prtg_o": 10, "prtg_d": 10}
GAMES_PULL = 2
POOL = {"prtg": "all", "prtg_o": "all", "prtg_d": "all"}
SETTLE_SAMPLE = {k: "oo_n" for k in ONOFF_SETTLE if k not in ("onoff", "onoff_luck")}
ONOFF_NOTE = ("Clean-lineup games only. It settles slowly: on the thinner side, on the floor or off it, the two halves of a season "
              "agree at about 0.1, so it is always marked as settling and its likely value is shown.")
COURT_NOTE = "Clean-lineup games only. It settles slowly, as on/off does: the two halves of a season agree at 0.2 or less, so nearly every bar is marked as settling."
FLOOR_NOTE = "Low sample under 300 possessions with him on the floor. " + COURT_NOTE
STATS = [
    # ---------------------------------------------------------------- Impact
    R("rapm", "RAPM", "Impact", "skill", "sgn1", "Points per 100 possessions the player adds, on both ends, once the nine others on the floor are accounted for. The model's view, not a verdict.",
      "Ridge regression on every clean stint, pooled from 2024-25 onward, with box impact as the prior", LIN, f"{RAPM_POOL} Shown above 500 on-court possessions in the pool; low sample below.", family="court", start="2024-25", settle=None, n="rapm_n"),
    R("rapm_o", "Offensive RAPM", "Impact", "skill", "sgn1", "The offensive half of RAPM: what the offense does per 100 with the player on the floor, others accounted for.",
      "The offense terms of the RAPM regression", LIN, f"{RAPM_POOL} As RAPM.", family="court", start="2024-25", n="rapm_n"),
    R("rapm_d", "Defensive RAPM", "Impact", "skill", "sgn1", "The defensive half of RAPM. Positive means the defense is better with the player.",
      "The defense terms of the RAPM regression", LIN, f"{RAPM_POOL} As RAPM.", family="court", start="2024-25", n="rapm_n"),
    R("value", "Savant value", "Impact", "skill", "num1", "Points added this season over a replacement-level player at the same position, on opponent-adjusted stats. Missed games cost value. The number the All-Savant Teams are picked on. The model's view, not a verdict.",
      "(Rate - replacement rate) × possessions ÷ 100. The rate weighs scoring, passing, rebounding and defense by what best explains team results across every season on the site. Replacement is the 25th-percentile qualified rate at the position that season. The rate adds the on-floor part (on/off) from 2024-25; before that it is box score only", f"{ESPN}; {LIN}", "Counts every D1 game. Before the title game it is a standing, not an honour.", settle="usg", n="poss"),
    R("prtg", "Player rating", "Impact", "skill", "sgn1", "How many points per 100 possessions better than an average D1 player he makes his team, at any position. How good he has been this season per possession, not what it has added up to: Savant value is that. The model's view, not a verdict.",
      "Offensive rating + defensive rating. Opponent-adjusted scoring, passing, rebounding, steals and blocks, with his team's strength, his role, recruiting stars and position, weighed by what best explained the next season's games by who played, 2013-14 on. From 2024-25, what his lineups did beyond that is added", f"{ESPN}; {LIN}", "Always read against all of D1. A rate, not a total: it doesn't reward minutes, so check how much he plays. This season only, so it is marked unsettled until he has played 10 games.", settle="games", n="gp"),
    R("prtg_o", "Offensive rating", "Impact", "skill", "sgn1", "The offensive half of the player rating: points per 100 possessions he adds to his team's scoring, against an average D1 player.",
      "As the player rating, from what teams scored", f"{ESPN}; {LIN}", "Always read against all of D1. A rate, not a total: it doesn't reward minutes, so check how much he plays. This season only, so it is marked unsettled until he has played 10 games.", settle="games", n="gp"),
    R("prtg_d", "Defensive rating", "Impact", "skill", "sgn1", "The defensive half of the player rating: points per 100 possessions he takes off the other team, against an average D1 player. Positive is better. Box scores see little of defense, so this is the softer half.",
      "As the player rating, from what opponents scored", f"{ESPN}; {LIN}", "Always read against all of D1. A rate, not a total: it doesn't reward minutes, so check how much he plays. This season only, so it is marked unsettled until he has played 10 games.", settle="games", n="gp"),
    R("bi", "Box impact", "Impact", "skill", "sgn1", "What the box line says RAPM should be. It is RAPM's prior, and the best read on a player with few possessions.",
      "Regression of pooled RAPM on per-possession points, assists, turnovers, rebounds, steals, blocks, fouls and shot mix", f"{ESPN}; fitted to {LIN}", "Reads every game.", n="poss"),
    R("onoff", "On/off", "Impact", "skill", "sgn1", "Team net rating with the player on the floor minus off. Raw: it does not know who else was out there.",
      "Net per 100 on - net per 100 off. A possession and its points go to the ten on the floor for the offense's first logged play, with substitutions made in the dead ball before it applied first; a possession that starts with free throws goes to the ten at the foul; free throws inside a possession already under way stay with the ten that started it", LIN, ONOFF_NOTE, family="court", start="2024-25", n="oo_n"),
    R("onoff_luck", "Luck-adjusted on/off", "Impact", "skill", "sgn1", "On/off with opponents' threes and free throws set to what they normally make: a cold shooting night by the other team does not count for the player.",
      "On/off (each possession credited as on/off credits it), with opponent 3P% and FT% replaced by league averages", LIN, ONOFF_NOTE, family="court", start="2024-25", n="oo_n"),
    R("oc_efg", "On/off: team eFG%", "Impact", "skill", "sgn1", "How the team's effective FG% changes with him on the floor, in percentage points. On/off, raw: the team with him on the floor minus without him, in the same clean-lineup games as on/off. It does not know who else was out there.",
      "(team FGM + 0.5 3PM) ÷ FGA with him on, minus the same off. Possessions credited as on/off credits them", LIN, FLOOR_NOTE, lower=False, family="court", start="2024-25", settle=None, n="on_poss"),
    R("oc_tov", "On/off: team turnover %", "Impact", "skill", "sgn1", "How the team's turnover rate changes with him on the floor, in percentage points. Lower is better; the percentile is flipped. On/off, raw: the team with him on the floor minus without him, in the same clean-lineup games as on/off. It does not know who else was out there.",
      "team TOV ÷ (FGA + 0.475 FTA + TOV) on, minus off. Possessions credited as on/off credits them", LIN, FLOOR_NOTE, lower=True, family="court", start="2024-25", settle=None, n="on_poss"),
    R("oc_orb", "On/off: offensive rebound %", "Impact", "skill", "sgn1", "How the share of the team's misses it gets back changes with him on the floor, in percentage points. On/off, raw: the team with him on the floor minus without him, in the same clean-lineup games as on/off. It does not know who else was out there.",
      "team OREB ÷ (team OREB + opponent DREB) on, minus off. Possessions credited as on/off credits them", LIN, FLOOR_NOTE, lower=False, family="court", start="2024-25", settle=None, n="on_poss"),
    R("oc_ftr", "On/off: team free-throw rate", "Impact", "skill", "sgn1", "How many more or fewer free throws the team takes per 100 shots with him on the floor. On/off, raw: the team with him on the floor minus without him, in the same clean-lineup games as on/off. It does not know who else was out there.",
      "team FTA ÷ FGA on, minus off. Possessions credited as on/off credits them", LIN, FLOOR_NOTE, lower=False, family="court", start="2024-25", settle=None, n="on_poss"),
    R("oc_oefg", "On/off: opponent eFG%", "Impact", "skill", "sgn1", "How the opponent's effective FG% changes with him on the floor, in percentage points. Lower is better; the percentile is flipped. On/off, raw: the team with him on the floor minus without him, in the same clean-lineup games as on/off. It does not know who else was out there.",
      "opponent (FGM + 0.5 3PM) ÷ FGA with him on, minus off. Possessions credited as on/off credits them", LIN, FLOOR_NOTE, lower=True, family="court", start="2024-25", settle=None, n="on_poss"),
    R("oc_otov", "On/off: turnovers forced", "Impact", "skill", "sgn1", "How the opponent's turnover rate changes with him on the floor, in percentage points. On/off, raw: the team with him on the floor minus without him, in the same clean-lineup games as on/off. It does not know who else was out there.",
      "opponent TOV ÷ (FGA + 0.475 FTA + TOV) on, minus off. Possessions credited as on/off credits them", LIN, FLOOR_NOTE, lower=False, family="court", start="2024-25", settle=None, n="on_poss"),
    R("oc_drb", "On/off: defensive rebound %", "Impact", "skill", "sgn1", "How the share of the opponent's misses the team gets changes with him on the floor, in percentage points. On/off, raw: the team with him on the floor minus without him, in the same clean-lineup games as on/off. It does not know who else was out there.",
      "team DREB ÷ (team DREB + opponent OREB) on, minus off. Possessions credited as on/off credits them", LIN, FLOOR_NOTE, lower=False, family="court", start="2024-25", settle=None, n="on_poss"),
    R("oc_oftr", "On/off: opponent free-throw rate", "Impact", "skill", "sgn1", "How many more or fewer free throws the opponent takes per 100 shots with him on the floor. Lower is better; the percentile is flipped. On/off, raw: the team with him on the floor minus without him, in the same clean-lineup games as on/off. It does not know who else was out there.",
      "opponent FTA ÷ FGA on, minus off. Possessions credited as on/off credits them", LIN, FLOOR_NOTE, lower=True, family="court", start="2024-25", settle=None, n="on_poss"),
    # ---------------------------------------------------------------- Scoring
    R("pts", "Points", "Scoring", "skill", "per", "What he scores in 70 of his team’s possessions, about one college game. So a man who plays 20 minutes and one who plays 35 are compared as if both played it all.", "Points ÷ his team’s possessions while he is on the floor × 70 (or 100)", ESPN, PER, n="poss"),
    R("ts", "True shooting %", "Scoring", "skill", "pct1", "Scoring efficiency with threes and free throws counted at their worth.", "Points ÷ 2(FGA + 0.475 FTA). College's free-throw factor is 0.475", ESPN, "Settles over shooting chances.", n="n_tsa"),
    R("efg", "Effective FG%", "Scoring", "skill", "pct1", "Field-goal percentage with a three worth one and a half twos.", "(FGM + 0.5 3PM) ÷ FGA", ESPN, "", n="n_fga"),
    R("fg2", "2-point FG%", "Scoring", "skill", "pct1", "Accuracy inside the arc.", "2PM ÷ 2PA", ESPN, "", n="n_fg2a"),
    R("dunk70", "Dunks", "Scoring", "skill", "per", "Dunks made, per 70 possessions (about one college game) or per 100.",
      "Made dunks ÷ his team’s possessions while he is on the floor, in games with play-by-play. A dunk is a shot ESPN's play type, or the words describing the shot (never the names in the play), call one", PBP, PER, family="pbp", settle="dunk70", n="poss_pbp"),
    R("pbm70", "Putbacks", "Scoring", "skill", "per", "Putbacks made: baskets within 4 seconds of an offensive rebound by his team, his own or a teammate's.",
      "Made shots within 4 seconds of a team offensive rebound ÷ possessions in games with play-by-play", PBP, PER, family="pbp", settle="pbm70", n="poss_pbp"),
    R("trpts70", "Transition scoring", "Scoring", "skill", "per", "Points from shots in transition: within 8 seconds of a steal, live-ball turnover or defensive rebound. Free throws are not counted.",
      "Field-goal points in transition ÷ possessions in games with play-by-play", PBP, PER, family="pbp", settle="trpts70", n="poss_pbp"),
    R("uast70", "Unassisted makes", "Scoring", "skill", "per", "Baskets made with nobody credited for setting them up: self-created scoring.", "Unassisted FGM ÷ possessions, both from the games whose play-by-play passed", PBP, PER, family="pbp", settle="pts", n="poss_pbp"),
    # ---------------------------------------------------------------- Shooting
    R("fg3", "3-point %", "Shooting", "skill", "pct1", "Accuracy from three. College 3P% barely repeats, so below the settle point the bar is hatched and the diamond shows where the player is likely to settle.", "3PM ÷ 3PA", ESPN, "The prior comes from FT% and how often the player shoots threes.", n="n_fg3a"),
    R("ft", "Free-throw %", "Shooting", "skill", "pct1", "Accuracy at the line, the best single clue to a player's shooting touch.", "FTM ÷ FTA", ESPN, "", n="n_fta"),
    R("rim_fg", "At the rim", "Shooting", "skill", "pct1", "FG% on dunks, layups, tips and shots inside 4 feet.", "Rim makes ÷ rim attempts", f"{PBP}. {LOC}", "Scorekeepers differ on what a layup is: medium trust.", family="pbp", n="n_rim"),
    R("pnt_fg", "In the paint", "Shooting", "skill", "pct1", "FG% on non-rim shots in the lane.", "Paint makes ÷ paint attempts", f"{PBP}. {LOC}", "Scorekeepers differ here: medium trust.", family="pbp", n="n_pnt"),
    R("mid_fg", "Mid-range", "Shooting", "skill", "pct1", "FG% on twos outside the lane.", "Mid-range makes ÷ attempts", f"{PBP}. {LOC}", "Scorekeepers differ here: medium trust.", family="pbp", n="n_mid"),
    R("c3_fg", "Corner 3", "Shooting", "skill", "pct1", "3P% from the corners.", "Corner 3PM ÷ 3PA", f"{PBP}. {LOC}", "", family="pbp", n="n_c3"),
    R("ab3_fg", "Above the break 3", "Shooting", "skill", "pct1", "3P% from above the break.", "Above-break 3PM ÷ 3PA", f"{PBP}. {LOC}", "", family="pbp", n="n_ab3"),
    R("tr_fg", "Transition FG%", "Shooting", "skill", "pct1", "FG% on shots in transition: within 8 seconds of a steal, live-ball turnover or defensive rebound. How often he runs is Transition share, under Context.",
      "Transition FGM ÷ transition FGA", PBP, "", family="pbp", n="n_tr"),
    R("late_efg", "Late shot clock eFG%", "Shooting", "skill", "pct1", "Effective FG% on shots taken 20 seconds or more into the possession (or after the last offensive rebound): bailing his team out late. The shot clock is estimated: the feed has none.",
      "(Late FGM + 0.5 late 3PM) ÷ late FGA. Seconds since the possession began or the last offensive rebound, from the play clock", PBP, "Estimated shot clock.", family="pbp", start="2025-26", settle="efg", n="n_late"),
    R("shotmk", "Shot-making", "Shooting", "skill", "sgn1", "How much better a player's eFG% is than the eFG% an average D1 shooter would post on the same shots. The model's view, not a verdict.",
      "eFG% - xeFG%. xFG reads distance, angle, shot type, putback, transition, home or road and the arena", LOC, "Needs shot locations.", family="pbp", settle="efg", n="n_loc"),
    # ---------------------------------------------------------------- Playmaking
    R("ast", "Assists", "Playmaking", "skill", "per", "Assists per 70 or per 100.", "Assists ÷ possessions", ESPN, PER, n="poss"),
    R("ast_pct", "Assist %", "Playmaking", "skill", "pct1", "Share of teammates' baskets assisted while on the floor.", "AST ÷ (team FGM in the player's minutes - own FGM)", ESPN, "", n="n_astd"),
    R("ast_to", "Assist / turnover", "Playmaking", "skill", "num2", "Assists for every turnover.", "AST ÷ TOV", ESPN, "", settle="ast_pct", n="n_astd"),
    R("astrim70", "Assists at the rim", "Playmaking", "skill", "per", "Assists on teammates' dunks, layups, tips and shots inside 4 feet, per 70 or per 100.",
      "Assists on rim makes ÷ possessions in games with play-by-play", f"{PBP}. {LOC}", PER, family="pbp", settle="astrim70", n="poss_pbp"),
    R("ast3_70", "Assists on threes", "Playmaking", "skill", "per", "Assists on teammates' made threes, per 70 or per 100.",
      "Assists on made threes ÷ possessions in games with play-by-play", PBP, PER, family="pbp", settle="ast3_70", n="poss_pbp"),
    R("astpts70", "Points created by assists", "Playmaking", "skill", "per", "Points his assists produce: two for an assisted two, three for an assisted three. An and-one's free throw is not counted.",
      "(2 × assists + assists on threes) ÷ possessions, both from the play-by-play", PBP, PER, family="pbp", settle="astpts70", n="poss_pbp"),
    R("tov_pct", "Turnover %", "Playmaking", "skill", "pct1", "Share of the plays finished that ended in a turnover. Lower is better; the percentile is flipped.", "TOV ÷ (FGA + 0.475 FTA + TOV)", ESPN, "", lower=True, n="n_u"),
    # ---------------------------------------------------------------- Rebounding
    R("orb_pct", "Offensive rebound %", "Rebounding", "skill", "pct1", "Share of available offensive rebounds grabbed while on the floor.", "OREB ÷ (team OREB + opp DREB in the player's minutes)", ESPN, "", n="n_orbd"),
    R("drb_pct", "Defensive rebound %", "Rebounding", "skill", "pct1", "Share of available defensive rebounds grabbed while on the floor.", "DREB ÷ (team DREB + opp OREB in the player's minutes)", ESPN, "", n="n_drbd"),
    R("reb", "Rebounds", "Rebounding", "skill", "per", "Rebounds per 70 or per 100.", "REB ÷ possessions", ESPN, PER, n="poss"),
    # ---------------------------------------------------------------- Defense
    R("stl_pct", "Steal %", "Defense", "skill", "pct1", "Steals per 100 defensive possessions.", "STL ÷ defensive possessions", ESPN, "", n="dposs"),
    R("blk_pct", "Block %", "Defense", "skill", "pct1", "Share of opponents' two-point tries blocked.", "BLK ÷ opponent 2PA in the player's minutes", ESPN, "", n="n_blkd"),
    R("rimp_fg", "Rim protection: opponent FG%", "Defense", "skill", "sgn1", "Opponents' FG% at the rim with him on the floor minus off, in percentage points. Lower is better; the percentile is flipped. Raw on/off: it does not know who else was out there, but it is the closest thing college data has to rim protection.",
      "Opponent rim FGM ÷ rim FGA on, minus off. Each shot goes to the defensive five on/off credits its possession to", f"{LIN}. {LOC}", "Low sample under 150 opponent rim tries with him on. " + COURT_NOTE, lower=True, family="court", start="2025-26", n="n_rimd"),
    R("rimp_rate", "Rim protection: opponent rim share", "Defense", "skill", "sgn1", "How much of the opponent's shooting happens at the rim with him on the floor minus off, in percentage points. Lower is better; the percentile is flipped.",
      "Opponent rim FGA ÷ FGA on, minus off", f"{LIN}. {LOC}", "Low sample under 150 opponent rim tries with him on. " + COURT_NOTE, lower=True, family="court", start="2025-26", n="n_rimd"),
    R("pf", "Fouls", "Defense", "skill", "per", "Fouls per 70 or per 100. Lower is better; the percentile is flipped.", "PF ÷ defensive possessions", ESPN, PER, lower=True, n="dposs"),
    # ---------------------------------------------------------------- Context
    R("usg", "Usage %", "Context", "context", "pct1", "Share of the team's plays finished while on the floor.", "(FGA + 0.475 FTA + TOV) ÷ the team's in the player's minutes", ESPN, "How much, not how good.", n="poss"),
    R("min_share", "Minutes share", "Context", "context", "pct1", "Share of the team's minutes played.", "Minutes ÷ (team minutes ÷ 5)", ESPN, "How much, not how good.", settle="usg", n="poss"),
    R("pace", "Pace on floor", "Context", "context", "num1", "Possessions per 40 minutes for the team during the player's minutes.", "Possessions ÷ minutes × 40", ESPN, "How much, not how good.", settle="usg", n="poss"),
    R("sos", "Opponent strength", "Context", "context", "sgn1", "Average adjusted net rating of the teams played, weighted by minutes.", "Minute-weighted opponent net rating", "WCE team ratings", "How much, not how good.", settle="usg", n="poss"),
    R("def_faced", "Defenses faced", "Context", "context", "num1", "The adjusted defensive rating of the teams he played, weighted by possessions. Lower is a tougher schedule, and the percentile is flipped so a higher bar means tougher.", "Possession-weighted opponent adjusted defense, points allowed per 100", "WCE team ratings", "How much, not how good.", lower=True, settle="usg", n="poss"),
    R("rim_freq", "Rim share", "Context", "context", "pct1", "Share of a player's shots taken at the rim. Blank when more than 10% of his twos have no location.", "Rim FGA ÷ FGA", f"{PBP}. {LOC}", "How much, not how good.", family="pbp", n="n_fg"),
    R("mid_freq", "Mid-range share", "Context", "context", "pct1", "Share of a player's shots from mid-range. Blank when more than 10% of his twos have no location.", "Mid-range FGA ÷ FGA", f"{PBP}. {LOC}", "How much, not how good.", family="pbp", n="n_fg"),
    R("tpar", "Three-point rate", "Context", "context", "pct1", "Share of a player's shots that are threes.", "3PA ÷ FGA", ESPN, "How much, not how good.", n="n_fga"),
    R("ftr", "Free-throw rate", "Context", "context", "pct1", "Free throws per 100 shots.", "FTA ÷ FGA", ESPN, "How much, not how good.", n="n_fga"),
    R("rim_ast", "Assisted at the rim", "Context", "context", "pct1", "Share of a player's rim makes that someone assisted.", "Assisted rim makes ÷ rim makes", PBP, "How much, not how good.", family="pbp", settle="rim_fg", n="n_rim"),
    R("three_ast", "Assisted threes", "Context", "context", "pct1", "Share of a player's made threes that someone assisted.", "Assisted 3PM ÷ 3PM", PBP, "How much, not how good.", family="pbp", settle="fg3", n="n_pbp3"),
    R("tr_freq", "Transition share", "Context", "context", "pct1", "Share of a player's shots in transition: within 8 seconds of a steal, live-ball turnover or defensive rebound.", "Transition FGA ÷ FGA", PBP, "How much, not how good.", family="pbp", n="n_fg"),
    R("xefg", "Shot quality", "Context", "context", "pct1", "The eFG% an average D1 shooter would post on this player's shots: how good his looks are before anyone shoots them. Shot-making is how far he beats it. The model's view, not a verdict.",
      "xeFG%: the shot model (distance, angle, shot type, putback, transition, home or road, the arena) averaged over his located shots", LOC, "How much, not how good. Low sample under 50 located shots.", family="pbp", n="n_loc"),
    R("late_share", "Late shot clock share", "Context", "context", "pct1", "Share of his shots taken 20 seconds or more into the possession (or after the last offensive rebound). The shot clock is estimated: the feed has none.",
      "Late FGA ÷ FGA with an estimated clock", PBP, "How much, not how good.", family="pbp", start="2025-26", n="n_clk"),
    R("height", "Height", "Context", "context", "ftin", "Listed height, against the players at his position.", "ESPN's roster height, in inches", "ESPN rosters", "How much, not how good.", settle="usg"),
    R("weight", "Weight", "Context", "context", "lb", "Listed weight, against the players at his position.", "ESPN's roster weight, in pounds", "ESPN rosters", "How much, not how good.", settle="usg"),
    R("sdist", "Shot distance", "Context", "context", "num1", "Average distance of the player's shots, in feet.", "Total feet ÷ located FGA", LOC, "How much, not how good.", family="pbp", n="n_fg"),
]
BY_KEY = {s.key: s for s in STATS}
# 1.7.0: below this much of its own sample a stat shows "low sample" and stays out of the pools (the page's rule
# for RAPM, given per stat). On/off splits swing wildly on a few hundred possessions.
COURT_FLOOR = 300
FLOORS = {**{k: COURT_FLOOR for k in ("oc_efg", "oc_tov", "oc_orb", "oc_ftr", "oc_oefg", "oc_otov", "oc_drb", "oc_oftr")},
          "rimp_fg": 150, "rimp_rate": 150, "xefg": 50}
FLOOR_UNIT = {**{k: "possessions on the floor" for k in FLOORS}, "rimp_fg": "opponent rim tries with him on the floor",
              "rimp_rate": "opponent rim tries with him on the floor", "xefg": "located shots"}
GROUPS = ["Impact", "Scoring", "Shooting", "Playmaking", "Rebounding", "Defense", "Context"]
