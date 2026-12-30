"""config.py — every stat on International Savant, in one registry (CBB's shape).

One row per stat: key, label, group, kind, unit, lower, settle key, sample key, family, explainer
(what, formula, source, sample). build.py writes it to public/intl/registry.json; the page, the
connector and the check read that one file. A stat missing here does not exist.

kind:    skill     a percentile bar; higher is better after `lower` is applied
         context   same bars, labelled CONTEXT: colour reads as volume, not quality
unit:    pct1      a percentage, one decimal
         per       stored per possession; shown per 75 (default), per 100 or per 40 minutes
         num1/num2 plain numbers
         sgn1      signed
family:  box    any season with box scores
         pbp    play-by-play seasons (each league's `pbp_from` in leagues.py)
         court  clean-lineup games only (play-by-play seasons that pass the lineup gate)
         shots  seasons whose shot coordinates pass the zone fit
Start years are per league and come from leagues.py: a stat's family decides "not tracked".
No league is named here; a league's own labels (its PIR's name) come from leagues.py.
"""
from collections import namedtuple

VERSION = "1.1.0"
CURRENT_YEAR = 2026
QUAL_MIN_SHARE = 0.25          # share of team minutes to enter a pool (Next Gen: same, per tournament year)
QUAL_MIN_GAMES = 5             # and this many games (Next Gen tournaments are 4-6 games: 3)
QUAL_MIN_GAMES_SHORT = 3
MIN_POOL = 20                  # no pool under this; widen (all positions, then pooled seasons) and say so
FT_FACTOR = 0.44               # free throws per trip; measured in rebuild.measure_ft_factor (see README)
PER_DISPLAY = 75               # NBA Savant's unit, so later cross-league comparisons line up
RAPM_SHOW_POSS = 250           # pool possessions before RAPM shows. Measured (rapm.py split-half, EuroLeague
                               # 2026-27): reliability -0.23 at 125-250, a flat ~0.45 from 250 on; none at 500 reaches 0.5

# Seasons whose lineups pass the gates only since their clock was repaired (Dec 22 2026, B394). RAPM has not been fitted
# on them, so nothing from the floor is published for them yet: take a season out when its RAPM is built and checked.
COURT_HELD = {"eurocup": ("2011-12", "2012-13", "2013-14", "2014-15"),
              "nextgen": ("2013-14", "2014-15")}

BOX = "Official box scores (the league's data engine)"
PBP = "Play-by-play, rebuilt by WCE"
LIN = "Lineups rebuilt by WCE from the play-by-play's substitutions"
LOC = "Shot coordinates from the league's shot file, zoned by WCE on FIBA geometry"
PER = "Per possession, shown per 75 (default), per 100 or per 40 minutes"
HOW = "How much, not how good."

S = namedtuple("S", "key label group kind unit lower settle n family what formula source sample")


def R(key, label, group, kind, unit, what, formula, source, sample="", lower=False, settle=None, n=None, family="box"):
    return S(key, label, group, kind, unit, lower, settle or key, n, family, what, formula, source, sample)


STATS = [
    # ---------------------------------------------------------------- Impact
    R("rapm", "RAPM", "Impact", "skill", "sgn1",
      "Points per 100 possessions the player adds on both ends, once the nine others on the floor are accounted for. The model's view, not a verdict.",
      "Ridge regression on clean stints, garbage time out, home court in, box impact as the prior; this season and the four before it, both top European competitions fitted jointly",
      LIN, f"Shown above {RAPM_SHOW_POSS} on-court possessions in the pool.", family="court", n="rapm_n"),
    R("rapm_o", "Offensive RAPM", "Impact", "skill", "sgn1", "The offensive half of RAPM.",
      "The offense terms of the RAPM regression", LIN, "As RAPM.", family="court", n="rapm_n"),
    R("rapm_d", "Defensive RAPM", "Impact", "skill", "sgn1", "The defensive half of RAPM. Positive means the defense is better with him.",
      "The defense terms of the RAPM regression", LIN, "As RAPM.", family="court", n="rapm_n"),
    R("bi", "Box impact", "Impact", "skill", "sgn1",
      "What the box line says RAPM should be: RAPM's prior, and the best read on a player with few possessions.",
      "Regression of pooled RAPM on per-possession box stats, offense and defense fitted apart", f"{BOX}; fitted to {LIN}",
      "Reads every game.", n="poss"),
    R("onoff", "On/off", "Impact", "skill", "sgn1",
      "Team net rating with him on the floor minus off. Raw: it does not know who else was out there.",
      "Net per 100 on − net per 100 off", LIN, "Clean-lineup games only.", family="court", n="on_poss"),
    R("onoff_luck", "Luck-adjusted on/off", "Impact", "skill", "sgn1",
      "On/off with opponents' threes and free throws set to what that competition normally makes.",
      "On/off, with opponent 3P% and FT% replaced by the competition-season averages", LIN, "Clean-lineup games only.",
      family="court", n="on_poss"),
    # ---------------------------------------------------------------- Scoring
    R("pts", "Points", "Scoring", "skill", "per", "Points scored per 75 possessions (or per 100, or per 40 minutes).",
      "Points ÷ the player's possessions", BOX, PER, n="poss"),
    R("ts", "True shooting %", "Scoring", "skill", "pct1", "Scoring efficiency with threes and free throws counted at their worth.",
      f"Points ÷ 2(FGA + {FT_FACTOR} FTA)", BOX, "Settles over shooting chances.", n="n_tsa"),
    R("efg", "Effective FG%", "Scoring", "skill", "pct1", "Field-goal percentage with a three worth one and a half twos.",
      "(FGM + 0.5 3PM) ÷ FGA", BOX, "", n="n_fga"),
    R("fg2", "2-point FG%", "Scoring", "skill", "pct1", "Accuracy inside the arc.", "2PM ÷ 2PA", BOX, "", n="n_fg2a"),
    R("fd", "Fouls drawn", "Scoring", "skill", "per", "Fouls drawn per 75 possessions: pressure on the defense.",
      "Fouls received ÷ possessions", BOX, PER, settle="pts", n="poss"),
    R("uast", "Unassisted makes", "Scoring", "skill", "per", "Baskets made with nobody credited for setting them up: self-created scoring.",
      "Unassisted FGM ÷ possessions", PBP, PER, family="pbp", settle="pts", n="poss"),
    # ---------------------------------------------------------------- Shooting
    R("fg3", "3-point %", "Shooting", "skill", "pct1",
      "Accuracy from three. Below the settle point the bar is hatched and the diamond shows where he is likely to settle.",
      "3PM ÷ 3PA; the settle estimate shrinks toward a prior from FT% and three-point attempt rate", BOX,
      "The prior comes from FT% and how often he shoots threes.", n="n_fg3a"),
    R("ft", "Free-throw %", "Shooting", "skill", "pct1", "Accuracy at the line, the best single clue to shooting touch.",
      "FTM ÷ FTA", BOX, "", n="n_fta"),
    R("rim_fg", "Restricted area", "Shooting", "skill", "pct1", "FG% inside the restricted area (1.25 m of the basket).",
      "Makes ÷ attempts in the zone", LOC, "", family="shots", n="n_rim"),
    R("smid_fg", "Short mid-range", "Shooting", "skill", "pct1", "FG% on twos between the restricted area and 4.2 m (the free-throw line's distance from the basket).",
      "Makes ÷ attempts in the zone", LOC, "", family="shots", n="n_smid"),
    R("lmid_fg", "Long two", "Shooting", "skill", "pct1", "FG% on twos from 4.2 m out to the three-point line.",
      "Makes ÷ attempts in the zone", LOC, "", family="shots", n="n_lmid"),
    R("c3_fg", "Corner 3", "Shooting", "skill", "pct1", "3P% from the corners (the line's straight part).",
      "Corner 3PM ÷ 3PA", LOC, "", family="shots", n="n_c3"),
    R("ab3_fg", "Above the break 3", "Shooting", "skill", "pct1", "3P% from above the break.",
      "Above-break 3PM ÷ 3PA", LOC, "", family="shots", n="n_ab3"),
    R("shotmk", "Shot-making", "Shooting", "skill", "sgn1",
      "How much better his FG% is than an average shooter in his competition would make on the same shots. The model's view, not a verdict.",
      "FG% − xFG%. xFG reads distance, angle, zone, fast break, second chance, points off turnovers and home or road; never whether it was assisted",
      LOC, "Needs shot coordinates.", family="shots", settle="efg", n="n_loc"),
    # ---------------------------------------------------------------- Playmaking
    R("ast", "Assists", "Playmaking", "skill", "per", "Assists per 75 possessions.", "Assists ÷ possessions", BOX, PER, n="poss"),
    R("ast_pct", "Assist %", "Playmaking", "skill", "pct1", "Share of teammates' baskets he assisted while on the floor.",
      "AST ÷ (team FGM while on the floor − own FGM)", BOX, "", n="n_astd"),
    R("ast_to", "Assist / turnover", "Playmaking", "skill", "num2", "Assists for every turnover.", "AST ÷ TOV", BOX, "",
      settle="ast_pct", n="n_astd"),
    R("tov_pct", "Turnover %", "Playmaking", "skill", "pct1",
      "Share of the plays he finished that ended in a turnover. Lower is better; the percentile is flipped.",
      f"TOV ÷ (FGA + {FT_FACTOR} FTA + TOV)", BOX, "", lower=True, n="n_u"),
    # ---------------------------------------------------------------- Rebounding
    R("orb_pct", "Offensive rebound %", "Rebounding", "skill", "pct1", "Share of available offensive rebounds he grabbed while on the floor.",
      "OREB ÷ (team OREB + opponent DREB while on the floor)", BOX, "", n="n_orbd"),
    R("drb_pct", "Defensive rebound %", "Rebounding", "skill", "pct1", "Share of available defensive rebounds he grabbed while on the floor.",
      "DREB ÷ (team DREB + opponent OREB while on the floor)", BOX, "", n="n_drbd"),
    R("reb", "Rebounds", "Rebounding", "skill", "per", "Rebounds per 75 possessions.", "REB ÷ possessions", BOX, PER, n="poss"),
    # ---------------------------------------------------------------- Defense
    R("stl_pct", "Steal %", "Defense", "skill", "pct1", "Steals per 100 defensive possessions.", "STL ÷ defensive possessions", BOX, "", n="dposs"),
    R("blk_pct", "Block %", "Defense", "skill", "pct1", "Share of opponents' two-point tries he blocked while on the floor.",
      "BLK ÷ opponent 2PA while on the floor", BOX, "", n="n_blkd"),
    R("pf", "Fouls", "Defense", "skill", "per", "Fouls per 75 defensive possessions. Lower is better; the percentile is flipped.",
      "PF ÷ defensive possessions", BOX, PER, lower=True, n="dposs"),
    # ---------------------------------------------------------------- Context
    R("usg", "Usage %", "Context", "context", "pct1", "Share of the team's plays he finished while on the floor.",
      f"(FGA + {FT_FACTOR} FTA + TOV) ÷ the team's while on the floor", BOX, HOW, n="poss"),
    R("min_share", "Minutes share", "Context", "context", "pct1", "Share of the team's minutes played.",
      "Minutes ÷ (team minutes ÷ 5)", BOX, HOW, settle="usg", n="poss"),
    R("pace", "Pace on floor", "Context", "context", "num1", "Possessions per 40 minutes for his team while he played.",
      "Possessions ÷ minutes × 40", BOX, HOW, settle="usg", n="poss"),
    R("sos", "Opponent strength", "Context", "context", "sgn1", "Average adjusted net rating of the teams he played, weighted by possessions.",
      "Possession-weighted opponent adjusted net rating", "WCE team ratings", HOW, settle="usg", n="poss"),
    R("rim_freq", "Restricted-area share", "Context", "context", "pct1", "Share of his shots taken in the restricted area.",
      "Restricted-area FGA ÷ located FGA", LOC, HOW, family="shots", n="n_loc"),
    R("mid_freq", "Mid-range share", "Context", "context", "pct1", "Share of his shots that are twos outside the restricted area.",
      "Mid-range FGA ÷ located FGA", LOC, HOW, family="shots", n="n_loc"),
    R("tpar", "Three-point rate", "Context", "context", "pct1", "Share of his shots that are threes.", "3PA ÷ FGA", BOX, HOW, n="n_fga"),
    R("ftr", "Free-throw rate", "Context", "context", "pct1", "Free throws per 100 shots.", "FTA ÷ FGA", BOX, HOW, n="n_fga"),
    R("three_ast", "Assisted threes", "Context", "context", "pct1", "Share of his made threes that someone assisted.",
      "Assisted 3PM ÷ 3PM", PBP, HOW, family="pbp", settle="fg3", n="n_fg3a"),
    R("tr_freq", "Transition share", "Context", "context", "pct1", "Share of his shots taken within 6 seconds of the ball changing hands.",
      "Transition FGA ÷ located FGA. The 6 seconds were measured against the league's own fast-break flag (92% agreement). Not tracked before 2011-12, when the feed's clock has whole minutes only", PBP, HOW, family="shots", settle="tpar", n="n_loc"),
    R("sdist", "Shot distance", "Context", "context", "num1", "Average distance of his shots, in metres.",
      "Total metres ÷ located FGA", LOC, HOW, family="shots", settle="tpar", n="n_loc"),
    R("pir", "League PIR", "Context", "context", "num1",
      "The competition's own Performance Index Rating, per game, shown because fans know it. It is the league's number, not WCE's rating.",
      "(PTS + REB + AST + STL + BLK + fouls drawn) − (missed FG + missed FT + TOV + shots blocked + fouls), per game",
      BOX, "The league's formula, computed by WCE from the box.", settle="usg", n="poss"),
]
BY_KEY = {s.key: s for s in STATS}
GROUPS = ["Impact", "Scoring", "Shooting", "Playmaking", "Rebounding", "Defense", "Context"]
FAMILIES = ["box", "pbp", "court", "shots"]


def registry(leagues):
    """The JSON the page and connector read. A league's own label for PIR comes from leagues.py."""
    return {"version": VERSION, "per_display": PER_DISPLAY, "groups": GROUPS,
            "thresholds": {"rapm_show_poss": RAPM_SHOW_POSS, "min_pool": MIN_POOL, "qual_min_share": QUAL_MIN_SHARE,
                           "qual_min_games": QUAL_MIN_GAMES, "qual_min_games_short": QUAL_MIN_GAMES_SHORT},
            "stats": [s._asdict() for s in STATS],
            "pir_labels": {k: l.get("pir_label") for k, l in leagues.items()
                           if l.get("pir_label") and l.get("publish")}}
