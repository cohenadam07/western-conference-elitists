"""
ext_config.py — the registry for the October 2026 "everything" additions to NBA Savant.

Every new card bar is one entry in EXT_METRICS, every new panel one entry in EXT_PANELS. The
entry carries what the page needs (label, group, sub-group, unit, hatching threshold, direction,
era) and what the explainer needs (what / formula / source / sample), so a stat can't ship
without its explanation. tools/savant-explainers/add_ext_stats.py writes both into the page;
the connector reads the page's CFG and EXPL, as it does for every other stat.

Fields (as savant_config.METRICS, plus):
  fam      the data family (decides which pass computes it and which lane refreshes it)
  win      True if recomputed for the L10 / L25 / L75 windows, False if season-only
  first    first season it exists (`since` is the era tier's first season, for the page's gate)
  scope    "card" (default): a bar on the card's More sections, the Leaderboard Builder and the
           connector. "board": the Leaderboard Builder and the connector, no card bar (a part
           of a card stat, read in that stat's tooltip). "data": the season files and the Data
           Room only; the page and the connector never list it.
  beside   a core card stat's key: the bar is drawn on the main card right after that stat
           instead of in the More section (mtchc beside mtch).
  lead     "pct": the card's value column shows the percentile, and the number goes to the tooltip
           (for a stat whose raw value, an average z-score, means little on its own).
  parts    keys whose value and percentile the bar's tooltip lists (mtchc: its Scoring and
           Creation parts).
  neutral  True: a context stat with no good or bad end. The bar, the compare row and the
           Leaderboard Builder draw it without the red-to-blue colouring (mhunt).
  band     the key of the half-width of this stat's 90% range (RAPM). The bar prints it beside the value, and the
           tooltip, the Leaderboard Builder and the connector give the range; the half-width itself is scope "data".
  ext      always True here. These stats ship beside the archive, not in it (savant-data.json
           is near GitHub's 100 MB limit): ext_files.py writes public/savant-ext/, which the
           page fetches for the season a reader opens, for finished seasons and the season in
           progress alike.

Lanes (who refreshes the season in progress without the Mac):
  cloud    rebuilt from ESPN box scores / play-by-play / Basketball-Reference after every slate
  nba      the NBA's tracking, hustle, Synergy and matchup tables: the Mac's upload when it is
           awake, else the public mirror (gabriel1200/site_Data) for the families it covers
"""

NBA = "NBA.com stats (stats.nba.com)"
TRK = f"{NBA} player tracking"
HUS = f"{NBA} hustle stats"
SYN = f"{NBA} Synergy play types"
MAT = f"{NBA} matchup data"
AWS = f"{NBA} Inside the Game (NBA x AWS)"
BSA = (f"{AWS} Ball Screen Actions, 2025-26 on: every ball screen and dribble handoff, by two-player pair. "
       "Summed over his pairs; a double screen counts once for each screener. Season totals only.")
BSP = ("A possession with screens from two teammates sits in both pairs and counts in both, so this is the "
       "pairs' possession-weighted points per possession, not a count of distinct possessions.")
PMK = ("ESPN play-by-play (who made the pass) and NBA.com shot charts, scored by WCE's shot model, 2026-27 on. "
       "Season totals only. Ranked among passers with 100+ assists.")
PMN = "Only passers with 100+ assists get a number, and they are the pool."
BRF = "Basketball Reference"
ESP = "ESPN play-by-play"
POSS = "POSS = possessions he was on the floor for."
P75 = lambda x: f"{x} ÷ POSS × 75. {POSS}"  # noqa: E731
CLOUD_NOTE = "Refreshed in the cloud after every slate."
NBA_NOTE = ("In season it moves when the NBA's tables are pulled (the Mac's upload, or the public "
            "mirror of NBA tracking when the Mac is off).")
SEASON_ONLY = "Season totals only: the NBA doesn't split this table by last N games."


TIER_SINCE = {1: "1979-80", 2: "1996-97", 3: "2013-14", 4: "2016-17"}   # = savant_config.TIER_SINCE


def M(key, label, group, sub, unit, thr, lower, fam, win, first, what, formula, source, sample,
      layer="ingredient", scope="card", beside=None, lead=None, parts=None, neutral=False, band=None):
    """`first` is the first season the data really exists. The page gates bars by era tier and
    the connector by `since`, and the two must agree on the four existing tiers, so a stat that
    starts mid-tier (matchups in 2017-18, the AWS stats in 2025-26) is filed under the tier it
    falls in: seasons before `first` simply have no value, and the explainer names `first`."""
    if fam == "combine":
        tier = 1                      # measurements: shown for any season a player was measured
    else:
        tier = 1 if first < "1996" else 2 if first < "2013" else 3 if first < "2016" else 4
    if fam == "combine":
        win = True                    # a measurement is the same number in every window
    return dict(key=key, label=label, group=group, sub=sub, layer=layer, unit=unit, thr=thr,
                lower=lower, tier=tier, since=TIER_SINCE[tier], first=first, fam=fam, win=win,
                ext=True, what=what, formula=formula, source=source, sample=sample, scope=scope,
                beside=beside, lead=lead, parts=list(parts) if parts else None, neutral=bool(neutral), band=band)


REB_NOTE = ("The NBA changed how it counts rebound chances twice: deferred chances nearly doubled in 2024-25 "
            "(13,904 to 24,914 league-wide), and in 2025-26 chances fell by a sixth (182,682 to 154,901) with rebounds level. "
            "The percentiles compare players within one season and hold; the raw percentage does not compare across "
            "those seasons (checked against stats.nba.com, Dec 2026).")

# B78 (Dec 2026): Danny Wolf's 2025-26 adjusted rebound chance read 100.7%. It is the NBA's own figure, and the NBA's
# own counts give it: its rebounds ÷ (chances − deferred) matches REB_CHANCE_PCT_ADJ to 0.0005 for every 2025-26 player,
# rebounds never pass chances, yet for 6 of 578 a few chances count both as his rebound and as deferred to a teammate
# (Kadary Richmond: 10 rebounds on 10 chances, 2 of them deferred). It stays as the NBA gives it, and the explainer says so.
REBADJ_NOTE = ("It can pass 100%: the NBA's tracking counts a few chances both as his rebound and as deferred to a teammate "
               "(Danny Wolf, 2025-26: 281 rebounds on 322 chances, 43 deferred, 100.7%). It is shown as the NBA gives it.")

# RAPM (rapm.py; approved by Adam Dec 21 2026: 3-year is the headline, seasons weighted 1, 1/2, 1/4, one pull for every
# season). The hatching thresholds are not from tools/savant-settle, which measures raw stats: RAPM arrives already pulled
# toward average. They are where the fit itself says more than half of the spread it allows between players is settled
# (research/rapm/settle.txt).
RAPM_HOW = ("Every stretch with the same ten players on the floor gives two results, one for each team's offense. One regression "
            "solves for every player at once: points per 100 possessions = league average + home court + the five attackers' offense "
            "− the five defenders' defense. Each player is pulled toward the average player by 1,500 possessions on offense and 3,000 "
            "on defense, so a small sample stays near the middle. 0 is the league's average possession. Threes and free throws count at the shooter's own rate that season (pulled toward "
            "the league's on few attempts), not at whether they went in.")
RAPM_SRC = (f"{ESP} (who was on the floor for every possession), regular season, garbage time included. A game is left out when its "
            f"play-by-play misses the final score by more than 2 points or has more than two minutes with nothing logged. {CLOUD_NOTE}")
RAPM_RANGE = ("The ± is the 90% range for his true value: if the model is right, nine times in ten his true effect is inside it. "
              "Two players whose ranges overlap a lot are not clearly different.")
RAPM_TEAM = "Players who almost always share the floor are hard to tell apart, however much they play."

EXT_METRICS = [
    # ===================================================== OFFENSE: shot profile (shot charts)
    M("rimfreq", "Rim frequency", "off", "Shot profile", "pct1", 150, False, "shots", False, "1996-97",
      "Share of his shots taken in the restricted area, the four-foot arc under the rim. The most valuable shot in basketball after the corner three.",
      "Rim frequency = 100 × FGA in the restricted area ÷ FGA", f"{NBA} shot charts (every field-goal attempt's location), 1996-97 on. {CLOUD_NOTE}",
      "Hatched under 150 field-goal attempts."),
    M("rimfg", "Rim FG%", "off", "Shot profile", "pct1", 75, False, "shots", False, "1996-97",
      "How often he finishes in the restricted area. Size, touch and the ability to finish through contact.",
      "Rim FG% = 100 × FGM ÷ FGA in the restricted area", f"{NBA} shot charts, 1996-97 on. {CLOUD_NOTE}", "Hatched under 75 rim attempts.", "output"),
    M("pntfreq", "Short mid-range frequency", "off", "Shot profile", "pct1", 150, False, "shots", False, "1996-97",
      "Share of his shots from the paint outside the restricted area: floaters, runners, hooks and short pull-ups.",
      "Short mid frequency = 100 × FGA in the paint (non-restricted area) ÷ FGA", f"{NBA} shot charts, 1996-97 on. {CLOUD_NOTE}", "Hatched under 150 field-goal attempts."),
    M("pntfg", "Short mid-range FG%", "off", "Shot profile", "pct1", 50, False, "shots", False, "1996-97",
      "Accuracy on those in-between paint shots. The floater game.",
      "Short mid FG% = 100 × FGM ÷ FGA in the paint (non-restricted area)", f"{NBA} shot charts, 1996-97 on. {CLOUD_NOTE}", "Hatched under 50 attempts.", "output"),
    M("midfreq", "Mid-range frequency", "off", "Shot profile", "pct1", 150, False, "shots", False, "1996-97",
      "Share of his shots that are long twos (outside the paint, inside the arc). The shot modern offenses avoid unless the shooter makes it pay.",
      "Mid-range frequency = 100 × mid-range FGA ÷ FGA", f"{NBA} shot charts, 1996-97 on. {CLOUD_NOTE}", "Hatched under 150 field-goal attempts."),
    M("midfg", "Mid-range FG%", "off", "Shot profile", "pct1", 50, False, "shots", False, "1996-97",
      "Accuracy on long twos.", "Mid-range FG% = 100 × FGM ÷ FGA from mid-range",
      f"{NBA} shot charts, 1996-97 on. {CLOUD_NOTE}", "Hatched under 50 attempts.", "output"),
    M("c3rate", "Corner-3 share", "off", "Shot profile", "pct1", 50, False, "shots", False, "1996-97",
      "Share of his threes taken from the corners, the shortest three on the floor. High for spot-up specialists; low for pull-up and movement shooters.",
      "Corner-3 share = 100 × corner 3PA ÷ 3PA", f"{NBA} shot charts, 1996-97 on. {CLOUD_NOTE}", "Hatched under 50 three-point attempts."),
    M("c3pct", "Corner 3P%", "off", "Shot profile", "pct1", 30, False, "shots", False, "1996-97",
      "Accuracy on corner threes.", "Corner 3P% = 100 × corner 3PM ÷ corner 3PA",
      f"{NBA} shot charts, 1996-97 on. {CLOUD_NOTE}", "Hatched under 30 corner attempts; threes need a lot of attempts to settle.", "output"),
    M("ab3pct", "Above-the-break 3P%", "off", "Shot profile", "pct1", 75, False, "shots", False, "1996-97",
      "Accuracy on threes from above the break (the wings and top of the key), the longer and usually harder three.",
      "Above-the-break 3P% = 100 × 3PM ÷ 3PA above the break", f"{NBA} shot charts, 1996-97 on. {CLOUD_NOTE}", "Hatched under 75 attempts.", "output"),
    M("sdist", "Average shot distance", "off", "Shot profile", "num1", 150, False, "shots", False, "1996-97",
      "How far from the rim his average shot is, in feet. One number for shot diet: bigs near 5, shooters past 15.",
      "Average shot distance = total feet of all FGA ÷ FGA", f"{NBA} shot charts, 1996-97 on. {CLOUD_NOTE}", "Hatched under 150 field-goal attempts."),
    M("dunk75", "Dunks / 75", "off", "Shot profile", "num1", 300, False, "shots", False, "1996-97",
      "Made dunks per 75 possessions. Athleticism, lob threat and rim pressure in one count.",
      P75("Made dunks"), f"{NBA} shot charts (shot type), 1996-97 on. {CLOUD_NOTE}", "Hatched under 300 possessions."),
    M("ast_rim", "Assisted rim makes %", "off", "Shot profile", "pct1", 40, False, "pbp", False, "2002-03",
      "Share of his made rim shots that were assisted. Low means he creates his own layups and dunks; high means he finishes what others create.",
      "Assisted rim % = 100 × assisted makes in the restricted area ÷ makes in the restricted area",
      f"{ESP} (who assisted each make, and where it was), 2002-03 on. {CLOUD_NOTE}", "Hatched under 40 made rim shots."),

    # ===================================================== OFFENSE: shot creation (tracking)
    M("pu_fga", "Pull-up FGA / 75", "off", "Shot types & difficulty", "num1", 300, False, "track", True, "2013-14",
      "Pull-up jumpers per 75 possessions: jump shots taken off the dribble. The clearest single sign of a self-creating scorer.",
      P75("Pull-up FGA"), f"{TRK} (pull-up shooting), 2013-14 on. {NBA_NOTE}", "Hatched under 300 possessions."),
    M("pu_3pa", "Pull-up 3PA / 75", "off", "Shot types & difficulty", "num1", 300, False, "track", True, "2013-14",
      "Pull-up threes per 75 possessions. The shot that breaks drop coverage.",
      P75("Pull-up 3PA"), f"{TRK} (pull-up shooting), 2013-14 on. {NBA_NOTE}", "Hatched under 300 possessions."),
    M("pu_efg", "Pull-up eFG%", "off", "Shot types & difficulty", "pct1", 100, False, "track", True, "2013-14",
      "Effective field goal % on pull-up jumpers: shot-making off the dribble.",
      "Pull-up eFG% = 100 × (pull-up FGM + 0.5 × pull-up 3PM) ÷ pull-up FGA", f"{TRK}, 2013-14 on. {NBA_NOTE}",
      "Hatched under 100 pull-up attempts.", "output"),
    M("pu_3p", "Pull-up 3P%", "off", "Shot types & difficulty", "pct1", 75, False, "track", True, "2013-14",
      "Accuracy on pull-up threes.", "Pull-up 3P% = 100 × pull-up 3PM ÷ pull-up 3PA", f"{TRK}, 2013-14 on. {NBA_NOTE}",
      "Hatched under 75 attempts; settles slowly.", "output"),
    M("cs_3pa", "Catch-and-shoot 3PA / 75", "off", "Shot types & difficulty", "num1", 300, False, "track", True, "2013-14",
      "Catch-and-shoot threes per 75: threes taken without a dribble right after the catch. Spot-up volume, the job of a spacer.",
      P75("Catch-and-shoot 3PA"), f"{TRK} (catch-and-shoot), 2013-14 on. {NBA_NOTE}", "Hatched under 300 possessions."),
    M("cs_3p", "Catch-and-shoot 3P%", "off", "Shot types & difficulty", "pct1", 100, False, "track", True, "2013-14",
      "Accuracy on catch-and-shoot threes, the most repeatable three in the game and a cleaner read on shooting than overall 3P%.",
      "C&S 3P% = 100 × C&S 3PM ÷ C&S 3PA", f"{TRK}, 2013-14 on. {NBA_NOTE}", "Hatched under 100 attempts.", "output"),
    M("cs_efg", "Catch-and-shoot eFG%", "off", "Shot types & difficulty", "pct1", 100, False, "track", True, "2013-14",
      "Effective field goal % on all catch-and-shoot jumpers, twos and threes.",
      "C&S eFG% = 100 × (C&S FGM + 0.5 × C&S 3PM) ÷ C&S FGA", f"{TRK}, 2013-14 on. {NBA_NOTE}", "Hatched under 100 attempts.", "output"),
    M("pushare", "Pull-up share of jumpers", "off", "Shot types & difficulty", "pct1", 100, False, "track", True, "2013-14",
      "Of his jump shots that are either pull-ups or catch-and-shoots, the share off the dribble. Shooter identity in one number: 0 is a pure spot-up shooter, 80+ a pull-up creator.",
      "Pull-up share = 100 × pull-up FGA ÷ (pull-up FGA + C&S FGA)", f"{TRK}, 2013-14 on. {NBA_NOTE}", "Hatched under 100 jump shots."),
    M("ltc_freq", "Late-clock share", "off", "Shot types & difficulty", "pct1", 150, False, "track", False, "2013-14",
      "Share of his shots taken with 4 or fewer seconds on the shot clock. The players offenses lean on when a possession breaks down.",
      "Late-clock share = 100 × FGA with 4-0 seconds left ÷ FGA", f"{TRK} (shot clock), 2013-14 on. {SEASON_ONLY}", "Hatched under 150 field-goal attempts."),
    M("ltc_efg", "Late-clock eFG%", "off", "Shot types & difficulty", "pct1", 40, False, "track", False, "2013-14",
      "Effective field goal % with 4 or fewer seconds on the shot clock: bailout shot-making.",
      "Late-clock eFG% = 100 × (FGM + 0.5 × 3PM) ÷ FGA, shots with 4-0 seconds left", f"{TRK} (shot clock), 2013-14 on. {SEASON_ONLY}",
      "Hatched under 40 late-clock attempts.", "output"),
    M("wo3p", "Wide-open 3P%", "off", "Shot types & difficulty", "pct1", 75, False, "track", True, "2013-14",
      "Accuracy on threes with no defender within 6 feet. The pure-shooting read: nobody is bothering the shot.",
      "Wide-open 3P% = 100 × 3PM ÷ 3PA with the closest defender 6+ feet away", f"{TRK} (closest defender), 2013-14 on. {NBA_NOTE}",
      "Hatched under 75 attempts.", "output"),
    M("op3p", "Open 3P%", "off", "Shot types & difficulty", "pct1", 75, False, "track", True, "2013-14",
      "Accuracy on threes with the closest defender 4-6 feet away.", "Open 3P% = 100 × 3PM ÷ 3PA, closest defender 4-6 feet",
      f"{TRK} (closest defender), 2013-14 on. {NBA_NOTE}", "Hatched under 75 attempts.", "output"),
    M("tg3p", "Contested 3P%", "off", "Shot types & difficulty", "pct1", 40, False, "track", True, "2013-14",
      "Accuracy on threes with a defender within 4 feet. Tough-shot making.",
      "Contested 3P% = 100 × 3PM ÷ 3PA with the closest defender 0-4 feet away", f"{TRK} (closest defender), 2013-14 on. {NBA_NOTE}",
      "Hatched under 40 attempts: few players take many.", "output"),
    # the NBA's own shot quality (AWS), next to ours
    M("nxfg", "NBA expected FG%", "off", "Shot types & difficulty", "pct1", 150, False, "aws", False, "2025-26",
      "The NBA's own shot quality: the average chance an average shooter makes his shots, from full player tracking (where the defenders are, how he got the shot). Lower means harder shots. Read it beside our xeFG, which works from location and shot type.",
      "NBA xFG% = average of the NBA's expected-make probability over his field-goal attempts (AVGSHOTQUALITY)",
      f"{AWS}, shot difficulty, 2025-26 on. The NBA publishes it for qualified shooters only. {SEASON_ONLY}", "Qualified shooters only (the NBA's cut)."),
    M("nfgx", "NBA FG% over expected", "off", "Shot types & difficulty", "sgn", 150, False, "aws", False, "2025-26",
      "His field-goal % minus the NBA's expected FG% on the same shots: shot-making by the NBA's tracking model.",
      "FG% over expected = FG% − NBA xFG% (FGPCTABOVEEXPECTED)", f"{AWS}, 2025-26 on. {SEASON_ONLY}", "Qualified shooters only.", "output"),
    M("n3px", "NBA 3P% over expected", "off", "Shot types & difficulty", "sgn", 100, False, "aws", False, "2025-26",
      "Three-point % minus the NBA's expected 3P% on the same threes.",
      "3P% over expected = 3P% − NBA expected 3P% (FG3PCTABOVEEXPECTED)", f"{AWS}, 2025-26 on. {SEASON_ONLY}", "Qualified shooters only.", "output"),
    M("ndd", "Defender distance on his shots", "off", "Shot types & difficulty", "num1", 150, False, "aws", False, "2025-26",
      "How far, on average, the nearest defender was from the ball on his shots, in feet. Small means he shoots over tight coverage.",
      "Average defender distance (AVGDEFENDERBALLDISTANCE)", f"{AWS}, 2025-26 on. {SEASON_ONLY}", "Qualified shooters only."),
    M("ndp", "Defender pressure on his shots", "off", "Shot types & difficulty", "num2", 150, False, "aws", False, "2025-26",
      "The NBA's defender-pressure score on his shots (0 to 1): how closely he was guarded when he let it go, from distance, angle and closing speed.",
      "Average defender pressure score (AVGDEFENDERPRESSURESCORE)", f"{AWS}, 2025-26 on. {SEASON_ONLY}", "Qualified shooters only."),

    # ===================================================== OFFENSE: ball handling & touches
    M("tch75", "Touches / 75", "off", "Ball handling", "num1", 300, False, "track", True, "2013-14",
      "Times he gains possession of the ball per 75 possessions. How often the offense runs through him.",
      P75("Touches"), f"{TRK} (possessions), 2013-14 on. {NBA_NOTE}", "Hatched under 300 possessions."),
    M("fct75", "Front-court touches / 75", "off", "Ball handling", "num1", 300, False, "track", True, "2013-14",
      "Touches in the front court per 75, so bringing the ball up doesn't count. Separates real initiators from bring-up guards.",
      P75("Front-court touches"), f"{TRK}, 2013-14 on. {NBA_NOTE}", "Hatched under 300 possessions."),
    M("top75", "Time of possession / 75", "off", "Ball handling", "num2", 300, False, "track", True, "2013-14",
      "Minutes he holds the ball per 75 possessions. Heliocentric creators lead it; two high-time-of-possession players on one team is a fit question.",
      P75("Minutes of possession"), f"{TRK}, 2013-14 on. {NBA_NOTE}", "Hatched under 300 possessions."),
    M("spt", "Seconds per touch", "off", "Ball handling", "num2", 300, False, "track", True, "2013-14",
      "How long he holds the ball each time he touches it. Under 2 seconds: a connector who moves it on. Over 5: he is the one creating.",
      "Seconds per touch = time of possession (seconds) ÷ touches (the NBA's AVG_SEC_PER_TOUCH)", f"{TRK}, 2013-14 on. {NBA_NOTE}",
      "Hatched under 300 touches."),
    M("dpt", "Dribbles per touch", "off", "Ball handling", "num2", 300, False, "track", True, "2013-14",
      "Dribbles per touch: moves the ball versus dribbles to create.", "Dribbles per touch (the NBA's AVG_DRIB_PER_TOUCH)",
      f"{TRK}, 2013-14 on. {NBA_NOTE}", "Hatched under 300 touches."),
    M("ppt", "Points per touch", "off", "Ball handling", "num2", 300, False, "track", True, "2013-14",
      "Points he scores per touch. Rewards efficient low-usage finishers (rollers, cutters) as well as stars.",
      "Points per touch = PTS ÷ touches", f"{TRK}, 2013-14 on. {NBA_NOTE}", "Hatched under 300 touches.", "output"),
    M("elb75", "Elbow touches / 75", "off", "Ball handling", "num1", 300, False, "track", True, "2013-14",
      "Touches at the elbows (the high-post corners of the free-throw line) per 75. Marks a high-post hub.",
      P75("Elbow touches"), f"{TRK} (elbow touches), 2013-14 on. {NBA_NOTE}", "Hatched under 300 possessions."),
    M("post75", "Post touches / 75", "off", "Ball handling", "num1", 300, False, "track", True, "2013-14",
      "Post-ups per 75: touches with his back near the basket, outside the paint's front edge.",
      P75("Post touches"), f"{TRK} (post touches), 2013-14 on. {NBA_NOTE}", "Hatched under 300 possessions."),
    M("pnt75", "Paint touches / 75", "off", "Ball handling", "num1", 300, False, "track", True, "2013-14",
      "Touches that start inside the paint per 75 (not counting drives): seals, rolls and dump-offs.",
      P75("Paint touches"), f"{TRK} (paint touches), 2013-14 on. {NBA_NOTE}", "Hatched under 300 possessions."),
    M("postpts", "Points per post touch", "off", "Ball handling", "num2", 50, False, "track", True, "2013-14",
      "Points his team scores directly off his post touches (his shots and free throws), per touch.",
      "Points per post touch = post-touch PTS ÷ post touches", f"{TRK}, 2013-14 on. {NBA_NOTE}", "Hatched under 50 post touches.", "output"),
    M("elbpts", "Points per elbow touch", "off", "Ball handling", "num2", 50, False, "track", True, "2013-14",
      "Points he scores directly off elbow touches, per touch.", "Points per elbow touch = elbow-touch PTS ÷ elbow touches",
      f"{TRK}, 2013-14 on. {NBA_NOTE}", "Hatched under 50 elbow touches.", "output"),

    # ===================================================== OFFENSE: driving
    M("drvpts", "Points per drive", "off", "Driving", "num2", 75, False, "track", True, "2013-14",
      "What a drive is worth: his team's points directly off his drives (his shots and free throws), per drive. Turns drive volume into drive value.",
      "Points per drive = drive PTS ÷ drives (a drive: a touch that starts 20+ feet out and is dribbled inside 10 feet)",
      f"{TRK} (drives), 2013-14 on. {NBA_NOTE}", "Hatched under 75 drives.", "output"),
    M("drvfg", "Drive FG%", "off", "Driving", "pct1", 50, False, "track", True, "2013-14",
      "Field-goal % on shots at the end of his drives.", "Drive FG% = 100 × drive FGM ÷ drive FGA", f"{TRK}, 2013-14 on. {NBA_NOTE}",
      "Hatched under 50 drive shots.", "output"),
    M("drvft", "Drive free-throw rate", "off", "Driving", "pct1", 75, False, "track", True, "2013-14",
      "Free throws earned per 100 drives. Contact on the way to the rim.", "Drive FT rate = 100 × drive FTA ÷ drives",
      f"{TRK}, 2013-14 on. {NBA_NOTE}", "Hatched under 75 drives."),
    M("drvpass", "Drive pass rate", "off", "Driving", "pct1", 75, False, "track", True, "2013-14",
      "Share of his drives that end in a pass. A kick-out driver versus a finisher.", "Drive pass rate = 100 × drive passes ÷ drives",
      f"{TRK}, 2013-14 on. {NBA_NOTE}", "Hatched under 75 drives."),
    M("drvast", "Drive assist rate", "off", "Driving", "pct1", 75, False, "track", True, "2013-14",
      "Share of his drives that end in an assist.", "Drive assist rate = 100 × drive assists ÷ drives", f"{TRK}, 2013-14 on. {NBA_NOTE}",
      "Hatched under 75 drives.", "output"),
    M("drvtov", "Drive turnover rate", "off", "Driving", "pct1", 75, True, "track", True, "2013-14",
      "Share of his drives that end in a turnover. Lower is better.", "Drive TOV rate = 100 × drive turnovers ÷ drives",
      f"{TRK}, 2013-14 on. {NBA_NOTE}", "Hatched under 75 drives.", "output"),

    # ===================================================== OFFENSE: passing
    M("pass75", "Passes / 75", "off", "Passing", "num1", 300, False, "track", True, "2013-14",
      "Passes made per 75 possessions. Ball movement volume.", P75("Passes made"), f"{TRK} (passing), 2013-14 on. {NBA_NOTE}",
      "Hatched under 300 possessions."),
    M("secast75", "Secondary assists / 75", "off", "Passing", "num2", 300, False, "track", True, "2013-14",
      "The pass before the assist (\"hockey assists\") per 75. Credits the connector the box score misses.",
      P75("Secondary assists"), f"{TRK} (passing), 2013-14 on. {NBA_NOTE}", "Hatched under 300 possessions."),
    M("ftast75", "Free-throw assists / 75", "off", "Passing", "num2", 300, False, "track", True, "2013-14",
      "Passes that lead to a teammate being fouled shooting and making a free throw, per 75.",
      P75("Free-throw assists"), f"{TRK} (passing), 2013-14 on. {NBA_NOTE}", "Hatched under 300 possessions."),
    M("astpts75", "Assist points created / 75", "off", "Passing", "num1", 300, False, "track", True, "2013-14",
      "Points his assists produce per 75 (a three-point assist counts 3). Better than raw assists: it weighs what the pass created.",
      P75("Points created by his assists"), f"{TRK} (passing), 2013-14 on. {NBA_NOTE}", "Hatched under 300 possessions.", "output"),
    M("astpass", "Assist-to-pass %", "off", "Passing", "pct1", 300, False, "track", True, "2013-14",
      "Share of his passes that become assists, counting free-throw and secondary assists (the NBA's adjusted version).",
      "Assist-to-pass % = 100 × (AST + FT assists + secondary assists) ÷ passes made (AST_TO_PASS_PCT_ADJ)",
      f"{TRK} (passing), 2013-14 on. {NBA_NOTE}", "Hatched under 300 passes."),
    M("astconv", "Potential-assist conversion", "off", "Passing", "pct1", 100, False, "track", True, "2013-14",
      "Share of his potential assists that teammates convert into assists. Mostly teammates' shooting, so it flags luck in assist totals: a high number is likely to come down.",
      "Conversion = 100 × AST ÷ potential assists", f"{TRK} (passing), 2013-14 on. {NBA_NOTE}", "Hatched under 100 potential assists."),
    M("ptsc75", "Points created / 75", "off", "Passing", "num1", 300, False, "track", True, "2013-14",
      "His own points plus the points his assists created, per 75: total direct offense.",
      P75("(PTS + assist points created)"), f"{TRK} and box score, 2013-14 on. {NBA_NOTE}", "Hatched under 300 possessions.", "output"),
    M("pmgood", "High-value shots set up %", "off", "Passing", "pct1", 85, False, "pmk", False, "2026-27",
      "Of his assists, the share that were high-value shots: worth more than an average NBA shot for the player who took it. That is about the shot, not how open he was.",
      "High-value shots set up % = 100 × assists on shots whose expected points for that shooter beat the season's average shot ÷ his assists. Expected points = the shooter's chance × 2 or 3; the chance comes from the spot, the kind of shot and what that shooter has made on that kind of shot",
      PMK, f"{PMN} Half luck until about 85 assists.", scope="board"),
    M("pmlook", "Value of shots set up", "off", "Passing", "num2", 85, False, "pmk", False, "2026-27",
      "What the average shot behind his assists was worth, for the players who took them.",
      "Value of shots set up = the sum of each assisted shot's expected points for its shooter ÷ his assists", PMK,
      f"{PMN} Half luck until about 85 assists.", scope="board"),
    M("pmgain", "Better than their usual shot", "off", "Passing", "num2", 185, False, "pmk", False, "2026-27",
      "How much more the shots he set up were worth than the same shooters' usual shots.",
      "Average over his assists of (the shot's expected points − the shooter's season average shot, pulled toward the league by 30 shots)", PMK,
      f"{PMN} Hatched under 185 assists.", scope="board"),
    M("pmopen", "Assists to open shooters %", "off", "Passing", "pct1", 180, False, "pmk", False, "2026-27",
      "Of his assists, the share that went to a shooter with no defender within four feet. Mostly a picture of what he sets up: nine in ten assisted set threes are open and one in four assisted shots at the rim.",
      "Open % = 100 × assists with the closest defender 4+ feet away ÷ assists the NBA's ranges cover. The NBA gives a range for each shooter, quarter and day, not for each shot: where a quarter's shots fall in more than one range, the assist counts by its odds",
      f"{NBA} closest-defender ranges, matched to ESPN's play-by-play, 2026-27 on. Read on a home computer; blank until the NBA's ranges have been read.",
      f"{PMN} Hatched under 180 assists.", scope="board", neutral=True),
    M("pga75", "Points generated by assists / 75", "off", "Passing", "num1", 300, False, "br", False, "1996-97",
      "Points his assists produced per 75, back to 1996-97 (a three-point assist counts 3). The long-history twin of assist points created.",
      P75("Points generated by assists (Basketball Reference's PGA)"), f"{BRF} play-by-play table, 1996-97 on. {CLOUD_NOTE}",
      "Hatched under 300 possessions."),

    # ===================================================== OFFENSE: off-ball & screening
    M("scrast75", "Screen assists / 75", "off", "Screening", "num1", 300, False, "hustle", False, "2016-17",
      "Screens that directly free a teammate for a made shot, per 75. The screener's value the box score never sees.",
      P75("Screen assists"), f"{HUS}, 2016-17 on. Charted by the NBA's arena scorekeepers. {NBA_NOTE} {SEASON_ONLY}", "Hatched under 300 possessions."),
    M("scrpts75", "Screen-assist points / 75", "off", "Screening", "num1", 300, False, "hustle", False, "2016-17",
      "Points scored off his screen assists per 75.", P75("Screen-assist points"), f"{HUS}, 2016-17 on. {NBA_NOTE} {SEASON_ONLY}",
      "Hatched under 300 possessions."),
    M("gravall", "Gravity (overall)", "off", "Gravity", "num1", 5000, False, "aws", False, "2025-26",
      "The NBA's Gravity: how much more defensive attention he draws than expected, everywhere on the floor, on and off the ball.",
      "Average gravity over all tracked frames (AVGGRAVITYSCORE)", f"{AWS} Gravity, 2025-26 on. {SEASON_ONLY}", "Hatched under 5,000 tracked frames."),
    M("gravonp", "On-ball perimeter gravity", "off", "Gravity", "num1", 5000, False, "aws", False, "2025-26",
      "Attention he draws with the ball more than 20 feet from the rim. Pull-up shooters and drivers.",
      "Average on-ball perimeter gravity (AVGONBALLPERIMETERGRAVITYSCORE)", f"{AWS} Gravity, 2025-26 on. {SEASON_ONLY}", "Hatched under 5,000 frames."),
    M("gravoni", "On-ball interior gravity", "off", "Gravity", "num1", 2000, False, "aws", False, "2025-26",
      "Attention he draws with the ball within 20 feet. Post scorers and downhill drivers.",
      "Average on-ball interior gravity (AVGONBALLINTERIORGRAVITYSCORE)", f"{AWS} Gravity, 2025-26 on. {SEASON_ONLY}", "Hatched under 2,000 frames."),
    M("gravoffi", "Off-ball interior gravity", "off", "Gravity", "num1", 2000, False, "aws", False, "2025-26",
      "Attention he draws without the ball within 20 feet: lob threats and rollers pulling help.",
      "Average off-ball interior gravity (AVGOFFBALLINTERIORGRAVITYSCORE)", f"{AWS} Gravity, 2025-26 on. {SEASON_ONLY}", "Hatched under 2,000 frames."),
    M("bsh75", "Ball screens used / 75", "off", "Ball screens", "num1", 300, False, "aws", False, "2025-26",
      "Ball screens and dribble handoffs he got as the ball handler, per 75 possessions. How much of the offense runs through his pick-and-roll.",
      "Screens as handler / 75 = 75 × screens where he was the ball handler (BALL_SCREENS, summed over his pairs) ÷ his possessions",
      BSA, "Hatched under 300 possessions."),
    M("bshppp", "Points / poss off his ball screens", "off", "Ball screens", "num2", 150, False, "aws", False, "2025-26",
      "Points his team scored per possession when he came off a ball screen or handoff as the handler. The pick-and-roll's whole result, his pass or his shot or a teammate's.",
      "PTS ÷ POSS over the pairs where he was the ball handler. " + BSP, BSA, "Hatched under 150 possessions.", "output"),
    M("bshrej", "Screens rejected %", "off", "Ball screens", "pct1", 150, False, "aws", False, "2025-26",
      "Of the screens set for him, the share he refused, going away from the screen. Style, not a grade.",
      "Rejected % = 100 × SCREENS_REJECTED ÷ BALL_SCREENS over his pairs as the handler", BSA, "Hatched under 150 screens.", neutral=True),
    M("bshrs", "Re-screens %", "off", "Ball screens", "pct1", 150, False, "aws", False, "2025-26",
      "Of the screens set for him, the share where he called the screener back for another one.",
      "Re-screen % = 100 × BH_RESCREEN ÷ BALL_SCREENS over his pairs as the handler", BSA, "Hatched under 150 screens.", neutral=True),
    M("bss75", "Ball screens set / 75", "off", "Ball screens", "num1", 300, False, "aws", False, "2025-26",
      "Ball screens and handoffs he set for a teammate, per 75 possessions.",
      "Screens set / 75 = 75 × screens he set (BALL_SCREENS over his pairs as the screener) ÷ his possessions",
      BSA, "Hatched under 300 possessions."),
    M("bssppp", "Points / poss off screens he set", "off", "Ball screens", "num2", 150, False, "aws", False, "2025-26",
      "Points his team scored per possession when he set the ball screen or handoff.",
      "PTS ÷ POSS over the pairs where he was the screener. " + BSP, BSA, "Hatched under 150 possessions.", "output"),
    M("bssroll", "Roll %", "off", "Ball screens", "pct1", 150, False, "aws", False, "2025-26",
      "After his screens, the share he rolled to the rim (short rolls included).",
      "Roll % = 100 × SC_ROLL ÷ BALL_SCREENS over his pairs as the screener", BSA, "Hatched under 150 screens set.", neutral=True),
    M("bsspop", "Pop %", "off", "Ball screens", "pct1", 150, False, "aws", False, "2025-26",
      "After his screens, the share he popped out to the perimeter.",
      "Pop % = 100 × SC_POP ÷ BALL_SCREENS over his pairs as the screener", BSA, "Hatched under 150 screens set.", neutral=True),
    M("bssslip", "Slip %", "off", "Ball screens", "pct1", 150, False, "aws", False, "2025-26",
      "The share of his screens he slipped: cut to the rim before making contact.",
      "Slip % = 100 × SC_SLIP ÷ BALL_SCREENS over his pairs as the screener", BSA, "Hatched under 150 screens set.", neutral=True),
    M("bssghost", "Ghost %", "off", "Ball screens", "pct1", 150, False, "aws", False, "2025-26",
      "The share of his screens he ghosted: faked the screen and flared out without contact.",
      "Ghost % = 100 × SC_GHOST ÷ BALL_SCREENS over his pairs as the screener", BSA, "Hatched under 150 screens set.", neutral=True),
    M("mi48", "Miles / 48", "ctx", "Movement", "num2", 300, False, "track", True, "2013-14",
      "Distance he covers per 48 minutes, offense and defense together. Motor, and constant off-ball movement.",
      "Miles per 48 = miles ÷ minutes × 48", f"{TRK} (speed and distance), 2013-14 on. {NBA_NOTE}", "Hatched under 300 minutes."),
    M("spdo", "Average speed on offense", "ctx", "Movement", "num2", 300, False, "track", True, "2013-14",
      "His average speed on offense, in miles per hour, over all his offensive time on the floor.",
      "AVG_SPEED_OFF", f"{TRK} (speed and distance), 2013-14 on. {NBA_NOTE}", "Hatched under 300 minutes."),

    # ===================================================== OFFENSE: fouls & free throws
    M("pfd75", "Fouls drawn / 75", "off", "Fouls & free throws", "num1", 300, False, "box", True, "2005-06",
      "Personal fouls drawn per 75, every kind (not just on shots). FT rate misses the non-shooting ones that put a team in the penalty.",
      P75("Fouls drawn (PFD)"), f"{NBA} box score, 2005-06 on (the NBA's column is all but empty before that). {CLOUD_NOTE}", "Hatched under 300 possessions."),
    M("sfd75", "Shooting fouls drawn / 75", "off", "Fouls & free throws", "num1", 300, False, "br", False, "1996-97",
      "Shooting fouls drawn per 75 possessions: contact on his shots.", P75("Shooting fouls drawn"),
      f"{BRF} play-by-play table, 1996-97 on. {CLOUD_NOTE}", "Hatched under 300 possessions."),
    M("and1_75", "And-ones / 75", "off", "Fouls & free throws", "num2", 300, False, "br", False, "1996-97",
      "Made shots plus a foul per 75: finishing through contact.", P75("And-ones"),
      f"{BRF} play-by-play table, 1996-97 on. {CLOUD_NOTE}", "Hatched under 300 possessions.", "output"),
    M("and1r", "And-one rate", "off", "Fouls & free throws", "pct1", 40, False, "br", False, "1996-97",
      "Share of his shooting fouls drawn that came on a made shot.", "And-one rate = 100 × and-ones ÷ shooting fouls drawn",
      f"{BRF} play-by-play table, 1996-97 on. {CLOUD_NOTE}", "Hatched under 40 shooting fouls drawn.", "output"),
    M("offd75", "Offensive fouls drawn / 75", "def", "Hustle", "num2", 300, False, "br", False, "1999-00",
      "Offensive fouls he draws per 75 (charges taken, illegal screens): defensive positioning, back to 2005-06, and 1999-00.",
      P75("Offensive fouls drawn"), f"{BRF} play-by-play table, 1999-00 and 2005-06 on (it lists none for the seasons between). {CLOUD_NOTE}", "Hatched under 300 possessions."),
    M("blka", "Shots blocked %", "off", "Shot profile", "pct1", 150, True, "br", False, "1996-97",
      "Share of his field-goal attempts that got blocked. Lower is better: a finishing-through-length flaw.",
      "Shots blocked % = 100 × his blocked attempts ÷ FGA", f"{BRF} play-by-play table, 1996-97 on. {CLOUD_NOTE}", "Hatched under 150 attempts."),

    # ===================================================== OFFENSE: ball security
    M("tovbp75", "Bad-pass turnovers / 75", "off", "Ball security", "num2", 300, True, "br", False, "1996-97",
      "Turnovers on bad passes per 75. Lower is better.", P75("Bad-pass turnovers"), f"{BRF} play-by-play table, 1996-97 on. {CLOUD_NOTE}",
      "Hatched under 300 possessions."),
    M("tovlb75", "Lost-ball turnovers / 75", "off", "Ball security", "num2", 300, True, "br", False, "1996-97",
      "Turnovers on lost balls (stripped, fumbled) per 75. Lower is better.", P75("Lost-ball turnovers"),
      f"{BRF} play-by-play table, 1996-97 on. {CLOUD_NOTE}", "Hatched under 300 possessions."),
    M("offf75", "Offensive fouls / 75", "off", "Ball security", "num2", 300, True, "br", False, "1996-97",
      "Offensive fouls he commits per 75 (charges, illegal screens, push-offs). Lower is better.", P75("Offensive fouls committed"),
      f"{BRF} play-by-play table, 1996-97 on. {CLOUD_NOTE}", "Hatched under 300 possessions."),
    M("livetov", "Live-ball turnover share", "off", "Ball security", "pct1", 40, True, "pbp", False, "2002-03",
      "Share of his turnovers that were steals. A live-ball turnover usually becomes a fast break the other way, so it costs more than a dead ball. Lower is better.",
      "Live-ball share = 100 × turnovers with a steal ÷ turnovers", f"{ESP}, 2002-03 on. {CLOUD_NOTE}", "Hatched under 40 turnovers."),

    # ===================================================== OFFENSE: transition & scoring sources
    M("fbp75", "Fast-break points / 75", "off", "Scoring sources", "num1", 300, False, "misc", True, "1996-97",
      "Points in transition per 75, as the NBA's scorers chart fast breaks.", P75("Fast-break points"),
      f"{NBA} box score (misc), 1996-97 on. {NBA_NOTE}", "Hatched under 300 possessions."),
    M("ptov75", "Points off turnovers / 75", "off", "Scoring sources", "num1", 300, False, "misc", True, "1996-97",
      "Points on possessions that followed an opponent's turnover, per 75.", P75("Points off turnovers"),
      f"{NBA} box score (misc), 1996-97 on. {NBA_NOTE}", "Hatched under 300 possessions."),
    M("scp75", "Second-chance points / 75", "off", "Scoring sources", "num1", 300, False, "misc", True, "1996-97",
      "Points after an offensive rebound, per 75.", P75("Second-chance points"), f"{NBA} box score (misc), 1996-97 on. {NBA_NOTE}",
      "Hatched under 300 possessions."),
    M("pfb", "% points on the break", "off", "Scoring sources", "pct1", 200, False, "scoring", True, "1996-97",
      "Share of his points scored on fast breaks.", "% points fast break (the NBA's PCT_PTS_FB)", f"{NBA} scoring splits, 1996-97 on. {CLOUD_NOTE}",
      "Hatched under 200 points."),
    M("pft", "% points from free throws", "off", "Scoring sources", "pct1", 200, False, "scoring", True, "1996-97",
      "Share of his points scored at the line.", "% points free throws (PCT_PTS_FT)", f"{NBA} scoring splits, 1996-97 on. {CLOUD_NOTE}",
      "Hatched under 200 points."),
    M("pmr", "% points from mid-range", "off", "Scoring sources", "pct1", 200, False, "scoring", True, "1996-97",
      "Share of his points from mid-range twos.", "% points mid-range (PCT_PTS_2PT_MR)", f"{NBA} scoring splits, 1996-97 on. {CLOUD_NOTE}",
      "Hatched under 200 points."),
    M("trfreq", "Transition shot share", "off", "Shot profile", "pct1", 150, False, "pbp", False, "2002-03",
      "Share of his shots that came within 10 seconds of the opponent's miss (a shot his team rebounded), or 7 seconds of a steal. Who pushes and finishes the break.",
      "Transition share = 100 × FGA within 10 s of the opponent's rebounded miss or 7 s of a steal ÷ FGA", f"{ESP}, 2002-03 on. {CLOUD_NOTE}",
      "Hatched under 150 attempts."),
    M("trefg", "Transition eFG%", "off", "Shot profile", "pct1", 40, False, "pbp", False, "2002-03",
      "Effective field goal % on those transition shots.", "Transition eFG% = 100 × (FGM + 0.5 × 3PM) ÷ FGA, transition shots",
      f"{ESP}, 2002-03 on. {CLOUD_NOTE}", "Hatched under 40 transition attempts.", "output"),
    M("pb75", "Putback attempts / 75", "reb", "Tracking", "num1", 300, False, "shots", False, "1996-97",
      "Putback and tip attempts per 75: second chances he turns into a shot right at the rim.", P75("Putback and tip attempts"),
      f"{NBA} shot charts (shot type), 1996-97 on. {CLOUD_NOTE}", "Hatched under 300 possessions."),

    # ===================================================== IMPACT / VALUE
    M("onoffo", "On/Off offensive rating", "off", "Impact", "snum", 0, False, "onoff", False, "2007-08",
      "How many more points per 100 possessions his team scores with him on the floor than with him off. The offensive half of on/off.",
      "On/off ORtg = team ORtg with him on − team ORtg with him off; traded players minutes-weighted", f"{NBA} team on/off splits, 2007-08 on (the NBA's splits are empty before that). {CLOUD_NOTE}",
      "Very noisy: needs 1,000+ minutes and still reflects teammates and lineups.", "context"),
    M("onoffd", "On/Off defensive rating", "def", "Impact", "snum", 0, True, "onoff", False, "2007-08",
      "How many fewer points per 100 possessions his team allows with him on the floor. Lower (more negative) is better.",
      "On/off DRtg = team DRtg with him on − team DRtg with him off; traded players minutes-weighted", f"{NBA} team on/off splits, 2007-08 on (the NBA's splits are empty before that). {CLOUD_NOTE}",
      "Very noisy: needs 1,000+ minutes and still reflects teammates and lineups.", "context"),
    # ===================================================== VALUE: regularized adjusted plus-minus (rapm.py)
    M("rapm3", "3-year RAPM", "val", "Adjusted plus-minus", "snum", 4000, False, "rapm", False, "2005-06",
      "How much he moves his team's score per 100 possessions once every teammate and opponent he shared the floor with is accounted "
      "for, from this season and the two before it. +5 means a league-average lineup would be about 5 points per 100 better with "
      "him in it. Three seasons make it far steadier than one, so this is the RAPM to quote.",
      "3-year RAPM = offense + defense. " + RAPM_HOW + " This season counts in full, last season by half, the one before by a quarter.",
      RAPM_SRC + " 2005-06 on (three seasons back to 2003-04).",
      RAPM_RANGE + " Hatched under 4,000 possessions across the three seasons, where less than half of the spread between players is settled. " + RAPM_TEAM,
      "output", beside="vorp", band="rapm3_moe"),
    M("rapm1", "Season RAPM", "val", "Adjusted plus-minus", "snum", 3000, False, "rapm", False, "2003-04",
      "How much he moves his team's score per 100 possessions once every teammate and opponent he shared the floor with is accounted "
      "for, from this season alone. On/off compares his team with him and without him; this also asks who else was out there. One "
      "season is a short look: the range is wide, and 3-year RAPM is the steadier number.",
      "Season RAPM = offense + defense. " + RAPM_HOW, RAPM_SRC + " 2003-04 on (2002-03's play-by-play is too thin: 69% of its games pass).",
      RAPM_RANGE + " Hatched under 3,000 possessions, where less than half of the spread between players is settled. " + RAPM_TEAM,
      "output", beside="vorp", band="rapm1_moe"),
    M("orapm3", "3-year RAPM: offense", "val", "Adjusted plus-minus", "snum", 3000, False, "rapm", False, "2005-06",
      "The offensive half of 3-year RAPM: how many more points per 100 possessions his team scores because he is on the floor.",
      "The offense part of the same regression. Offense + defense = 3-year RAPM.", RAPM_SRC + " 2005-06 on.",
      RAPM_RANGE + " Hatched under 3,000 offensive possessions across the three seasons.", band="orapm3_moe"),
    M("drapm3", "3-year RAPM: defense", "val", "Adjusted plus-minus", "snum", 7000, False, "rapm", False, "2005-06",
      "The defensive half of 3-year RAPM: how many fewer points per 100 possessions opponents score because he is on the floor. "
      "Positive is good.", "The defense part of the same regression, with the sign turned so a positive number means fewer points allowed.",
      RAPM_SRC + " 2005-06 on.", RAPM_RANGE + " Hatched under 7,000 defensive possessions across the three seasons: defense is "
      "harder to pin on one player than offense.", band="drapm3_moe"),
    M("orapm1", "Season RAPM: offense", "val", "Adjusted plus-minus", "snum", 2100, False, "rapm", False, "2003-04",
      "The offensive half of this season's RAPM: how many more points per 100 possessions his team scores because he is on the floor.",
      "The offense part of the same regression. Offense + defense = Season RAPM.", RAPM_SRC + " 2003-04 on.",
      RAPM_RANGE + " Hatched under 2,100 offensive possessions.", band="orapm1_moe"),
    M("drapm1", "Season RAPM: defense", "val", "Adjusted plus-minus", "snum", 7000, False, "rapm", False, "2003-04",
      "The defensive half of this season's RAPM: how many fewer points per 100 possessions opponents score because he is on the floor. "
      "Positive is good.", "The defense part of the same regression, with the sign turned so a positive number means fewer points allowed.",
      RAPM_SRC + " 2003-04 on.", RAPM_RANGE + " Always hatched: it needs about 7,000 defensive possessions to settle and nobody plays "
      "that many in one season. Read the 3-year number.", band="drapm1_moe"),
    M("rapm3_moe", "3-year RAPM: 90% range (±)", "val", "Adjusted plus-minus", "num2", 0, False, "rapm", False, "2005-06",
      "Half the width of the 90% range around 3-year RAPM: the range is the value plus or minus this.",
      "1.645 × the model's standard error for his number.", RAPM_SRC, RAPM_RANGE, scope="data"),
    M("orapm3_moe", "3-year RAPM offense: 90% range (±)", "val", "Adjusted plus-minus", "num2", 0, False, "rapm", False, "2005-06",
      "Half the width of the 90% range around 3-year RAPM: offense: the range is the value plus or minus this.",
      "1.645 × the model's standard error for his number.", RAPM_SRC, RAPM_RANGE, scope="data"),
    M("drapm3_moe", "3-year RAPM defense: 90% range (±)", "val", "Adjusted plus-minus", "num2", 0, False, "rapm", False, "2005-06",
      "Half the width of the 90% range around 3-year RAPM: defense: the range is the value plus or minus this.",
      "1.645 × the model's standard error for his number.", RAPM_SRC, RAPM_RANGE, scope="data"),
    M("rapm1_moe", "Season RAPM: 90% range (±)", "val", "Adjusted plus-minus", "num2", 0, False, "rapm", False, "2003-04",
      "Half the width of the 90% range around Season RAPM: the range is the value plus or minus this.",
      "1.645 × the model's standard error for his number.", RAPM_SRC, RAPM_RANGE, scope="data"),
    M("orapm1_moe", "Season RAPM offense: 90% range (±)", "val", "Adjusted plus-minus", "num2", 0, False, "rapm", False, "2003-04",
      "Half the width of the 90% range around Season RAPM: offense: the range is the value plus or minus this.",
      "1.645 × the model's standard error for his number.", RAPM_SRC, RAPM_RANGE, scope="data"),
    M("drapm1_moe", "Season RAPM defense: 90% range (±)", "val", "Adjusted plus-minus", "num2", 0, False, "rapm", False, "2003-04",
      "Half the width of the 90% range around Season RAPM: defense: the range is the value plus or minus this.",
      "1.645 × the model's standard error for his number.", RAPM_SRC, RAPM_RANGE, scope="data"),
    M("wpa", "Win probability added", "val", "Win probability & leverage", "snum", 0, False, "pbp", False, "2017-18",
      "How far his team's chance of winning moved while he was on the floor, summed over the season, in wins. A run in a tie game late counts far more than the same run in a blowout. ESPN's chance starts each game from the pregame odds, so a heavy favourite has less to gain: this measures beating expectations, not raw winning.",
      "WPA = Σ over his stints (the same ten players on the floor) of the change in his team's win probability from the stint's start to its end. All five on a side share each change; 1.0 = one win.",
      f"{ESP} with ESPN's in-game win probability (published 2017-18 on). {CLOUD_NOTE}",
      "None: a running total. Like plus-minus it credits everyone on the floor, so a reserve on a strong second unit can outscore a star.", "output"),
    M("lev", "Leverage (total)", "val", "Win probability & leverage", "num2", 0, False, "aws", False, "2025-26",
      "The NBA's Leverage: a machine-learning win-probability model scores every event against what would have happened instead, and sums his share per game.",
      "Leverage per game (FULL) = offense + defense leverage", f"{AWS} Leverage, 2025-26 on. {SEASON_ONLY}", "Players the NBA publishes (~230 a season).", "output"),
    M("levo", "Leverage: offense", "val", "Win probability & leverage", "num2", 0, False, "aws", False, "2025-26",
      "Offensive Leverage per game: shooting, creation, rebounds and turnovers on offense.", "OFFENSE", f"{AWS} Leverage, 2025-26 on. {SEASON_ONLY}",
      "Players the NBA publishes."),
    M("levd", "Leverage: defense", "val", "Win probability & leverage", "num2", 0, False, "aws", False, "2025-26",
      "Defensive Leverage per game.", "DEFENSE", f"{AWS} Leverage, 2025-26 on. {SEASON_ONLY}", "Players the NBA publishes."),
    M("levob", "Leverage: on-ball defense", "val", "Win probability & leverage", "num2", 0, False, "aws", False, "2025-26",
      "Leverage from on-ball defensive plays: steals, blocks and contests.", "ONBALLDEF", f"{AWS} Leverage, 2025-26 on. {SEASON_ONLY}", "Players the NBA publishes."),
    M("levsh", "Leverage: shooting", "val", "Win probability & leverage", "num2", 0, False, "aws", False, "2025-26",
      "Leverage from his shots and free throws.", "SHOOTING", f"{AWS} Leverage, 2025-26 on. {SEASON_ONLY}", "Players the NBA publishes."),
    M("levcr", "Leverage: creation", "val", "Win probability & leverage", "num2", 0, False, "aws", False, "2025-26",
      "Leverage from shot creation: what he created for himself and with his passes.", "CREATION", f"{AWS} Leverage, 2025-26 on. {SEASON_ONLY}",
      "Players the NBA publishes."),
    M("levrb", "Leverage: rebounds", "val", "Win probability & leverage", "num2", 0, False, "aws", False, "2025-26",
      "Leverage from rebounding.", "REBOUNDS", f"{AWS} Leverage, 2025-26 on. {SEASON_ONLY}", "Players the NBA publishes."),
    M("levto", "Leverage: turnovers", "val", "Win probability & leverage", "num2", 0, False, "aws", False, "2025-26",
      "Leverage from turnovers (almost always negative; closer to zero is better).", "TURNOVERS", f"{AWS} Leverage, 2025-26 on. {SEASON_ONLY}",
      "Players the NBA publishes."),

    # ===================================================== DEFENSE: rebounding (tracking + hustle)
    M("crebp", "Contested rebound %", "reb", "Tracking", "pct1", 100, False, "track", True, "2013-14",
      "Share of his rebounds grabbed with an opponent within 3.5 feet. Fighting for boards versus collecting uncontested ones.",
      "Contested % = 100 × contested rebounds ÷ rebounds", f"{TRK} (rebounding), 2013-14 on. {NBA_NOTE}", "Hatched under 100 rebounds."),
    M("creb75", "Contested rebounds / 75", "reb", "Tracking", "num1", 300, False, "track", True, "2013-14",
      "Contested rebounds per 75.", P75("Contested rebounds"), f"{TRK} (rebounding), 2013-14 on. {NBA_NOTE}", "Hatched under 300 possessions.", "output"),
    M("rebch75", "Rebound chances / 75", "reb", "Tracking", "num1", 300, False, "track", True, "2013-14",
      "Times he was within 3.5 feet of a rebound per 75: opportunity, separate from skill.", P75("Rebound chances"),
      f"{TRK} (rebounding), 2013-14 on. {NBA_NOTE}", "Hatched under 300 possessions."),
    M("rebconv", "Rebound chance %", "reb", "Tracking", "pct1", 150, False, "track", True, "2013-14",
      "Share of his rebound chances he converted.", "Rebound chance % = 100 × rebounds ÷ rebound chances (REB_CHANCE_PCT)",
      f"{TRK} (rebounding), 2013-14 on. {REB_NOTE} {NBA_NOTE}", "Hatched under 150 chances.", "output"),
    M("rebadj", "Adjusted rebound chance %", "reb", "Tracking", "pct1", 150, False, "track", True, "2013-14",
      "The same, after taking out the chances he deferred to a teammate. Credits the big who boxes out and lets the guard grab it.",
      f"Adjusted % = 100 × rebounds ÷ (chances − deferred chances) (REB_CHANCE_PCT_ADJ). {REBADJ_NOTE}", f"{TRK} (rebounding), 2013-14 on. {REB_NOTE} {NBA_NOTE}",
      "Hatched under 150 chances.", "output"),
    M("rebdef75", "Deferred rebound chances / 75", "reb", "Tracking", "num2", 300, False, "track", True, "2013-14",
      "Rebound chances he left for a teammate per 75: the selfless side of rebounding.", P75("Deferred rebound chances"),
      f"{TRK} (rebounding), 2013-14 on. {NBA_NOTE}", "Hatched under 300 possessions."),
    M("rebdist", "Average rebound distance", "reb", "Tracking", "num1", 100, False, "track", True, "2013-14",
      "How far from the rim his rebounds are, in feet. Guards who chase long misses read high; paint bigs low.",
      "AVG_REB_DIST", f"{TRK} (rebounding), 2013-14 on. {NBA_NOTE}", "Hatched under 100 rebounds."),
    M("box75", "Box outs / 75", "reb", "Tracking", "num1", 300, False, "hustle", False, "2017-18",
      "Box outs per 75: rebounding work that doesn't show up as a rebound.", P75("Box outs"),
      f"{HUS}, 2017-18 on (arena scorekeepers). {NBA_NOTE} {SEASON_ONLY}", "Hatched under 300 possessions."),
    M("boxtm", "Box-out team rebound %", "reb", "Tracking", "pct1", 40, False, "hustle", False, "2017-18",
      "When he boxes out, how often his team gets the rebound. Whether the work pays off.",
      "Box-out team rebound % = 100 × team rebounds after his box outs ÷ his box outs (PCT_BOX_OUTS_TEAM_REB)",
      f"{HUS}, 2017-18 on. {NBA_NOTE} {SEASON_ONLY}", "Hatched under 40 box outs.", "output"),

    # ===================================================== DEFENSE: shot defense (tracking)
    M("dfgall", "Defended FG% vs expected", "def", "Shot defense", "sgn", 200, True, "track", True, "2013-14",
      "On every shot where he was the closest defender, how much better or worse the shooter did than his normal FG%. Lower is better.",
      "Defended FG% diff = D_FG% − shooters' normal FG% (PCT_PLUSMINUS, all shots)", f"{TRK} (defense dashboard), 2013-14 on. {NBA_NOTE}",
      "Hatched under 200 defended shots; noisy because the closest defender isn't always the one responsible."),
    M("dfg3", "Defended 3P% vs expected", "def", "Shot defense", "sgn", 150, True, "track", True, "2013-14",
      "Opponents' three-point % against him versus their normal 3P%. Lower is better, but this is the noisiest defensive stat there is: shooters' luck dominates.",
      "Defended 3P% diff = D 3P% − normal 3P%", f"{TRK} (defense dashboard), 2013-14 on. {NBA_NOTE}", "Hatched under 150 defended threes."),
    M("dfg2", "Defended 2P% vs expected", "def", "Shot defense", "sgn", 150, True, "track", True, "2013-14",
      "Opponents' two-point % against him versus their normal 2P%. Lower is better.", "Defended 2P% diff = D 2P% − normal 2P%",
      f"{TRK} (defense dashboard), 2013-14 on. {NBA_NOTE}", "Hatched under 150 defended twos."),
    M("dfg10", "Defended FG% inside 10 ft vs expected", "def", "Shot defense", "sgn", 100, True, "track", True, "2013-14",
      "Opponents' FG% inside 10 feet against him versus normal. Lower is better: interior defense beyond just the rim.",
      "Diff = D FG% < 10 ft − normal FG% < 10 ft", f"{TRK} (defense dashboard), 2013-14 on. {NBA_NOTE}", "Hatched under 100 defended shots."),
    M("dfg15", "Defended FG% beyond 15 ft vs expected", "def", "Shot defense", "sgn", 100, True, "track", True, "2013-14",
      "Opponents' FG% on jumpers beyond 15 feet against him versus normal. Lower is better; noisy.",
      "Diff = D FG% > 15 ft − normal FG% > 15 ft", f"{TRK} (defense dashboard), 2013-14 on. {NBA_NOTE}", "Hatched under 100 defended shots."),
    M("rimc75", "Rim contests / 75", "def", "Shot defense", "num1", 300, False, "track", True, "2013-14",
      "Shots at the rim he defended per 75. Rim-protection volume, to read beside the rim FG% bar (which is efficiency only).",
      P75("Rim shots defended (DEF_RIM_FGA)"), f"{TRK} (defense), 2013-14 on. {NBA_NOTE}", "Hatched under 300 possessions."),
    M("cont75", "Contested shots / 75", "def", "Shot defense", "num1", 300, False, "hustle", False, "2016-17",
      "Shots he contested (a hand up close) per 75: effort and closeouts.", P75("Contested shots"), f"{HUS}, 2016-17 on. {NBA_NOTE} {SEASON_ONLY}",
      "Hatched under 300 possessions."),
    M("cont3_75", "Contested 3s / 75", "def", "Shot defense", "num1", 300, False, "hustle", False, "2016-17",
      "Three-point attempts he contested per 75: closeouts on shooters.", P75("Contested threes"), f"{HUS}, 2016-17 on. {NBA_NOTE} {SEASON_ONLY}",
      "Hatched under 300 possessions."),

    # ===================================================== DEFENSE: matchups & help
    M("vers", "Positional versatility", "def", "Matchups & help", "num0", 300, False, "match", False, "2017-18",
      "How evenly his matchup time is spread across guards, forwards and centers, 0 to 100. 100 means he guarded all three equally; near 0, one position only.",
      "Versatility = 100 × entropy of his share of matchup time vs guards / forwards / centers ÷ log(3)", f"{MAT} (matchup rollup), 2017-18 on. {NBA_NOTE} {SEASON_ONLY}",
      "Hatched under 300 matchup possessions."),
    # Matchup difficulty, creation-weighted (threat.py): the threat of the men he guards, where
    # threat counts creating for others as well as scoring. mtchc sits beside mtch on the card;
    # its Scoring and Creation parts are leaderboard stats read in its tooltip; the Overall part
    # is in the files (and the Data Room) so the total can be rebuilt: mtchc = mean of the three.
    M("mtchc", "Matchup difficulty (creation-weighted)", "def", "Matchups & help", "num2", 560, False, "match", False, "2017-18",
      "How hard his assignments are, counting playmaking as well as scoring: the average threat of the players he guards, weighted by matchup possessions. "
      "Threat blends scoring, creating for others and offensive impact beyond scoring. It describes how hard his assignments are, not how well he defends them: "
      "context for the rest of his defense. Bigs who mostly guard scoring bigs rank lower, because bigs create less; for a big, the position percentile is the fair read.",
      "Σ (each opponent's threat × possessions he guarded him) ÷ Σ possessions. Threat = average of three parts, each z-scored within the season against "
      "500+ minute players and pulled toward average by minutes ÷ (minutes + k): Scoring (Points / 75; points above league-average efficiency = "
      "Points / 75 × (TS% − league TS%)), Creation (Assist %, potential assists / 75, assist points created / 75, time of possession / 75) and "
      "Overall (Offensive BPM and, from 2025-26, on-ball gravity, net of Scoring). Shown as a percentile; the number is an average z-score.",
      f"{MAT} (who guarded whom, partial possessions), 2017-18 on; the threat inputs are NBA Savant's own stats (OBPM from {BRF}). "
      f"{NBA_NOTE} {SEASON_ONLY} Time of possession is left out of 2024-25 and 2025-26, when the NBA published it broken. Assist points created are left out of 2024-25, whose free-throw assists are missing.",
      "Hatched under 560 matchup possessions.", beside="mtch", lead="pct", parts=("mtchc_score", "mtchc_create")),
    M("mtchc_score", "Matchup difficulty: scoring part", "def", "Matchups & help", "num2", 600, False, "match", False, "2017-18",
      "The scoring threat of the players he guards: mtchc's Scoring part alone. High for defenders who take the other team's best scorers.",
      "Σ (each opponent's Scoring part × possessions he guarded him) ÷ Σ possessions. Scoring = Points / 75 and points above league-average efficiency, z-scored within the season and shrunk by minutes.",
      f"{MAT}, 2017-18 on. {NBA_NOTE} {SEASON_ONLY}", "Hatched under 600 matchup possessions.", scope="board"),
    M("mtchc_create", "Matchup difficulty: creation part", "def", "Matchups & help", "num2", 500, False, "match", False, "2017-18",
      "The creation threat of the players he guards: mtchc's Creation part alone. High for defenders who chase the other team's playmakers.",
      "Σ (each opponent's Creation part × possessions he guarded him) ÷ Σ possessions. Creation = Assist %, potential assists / 75, assist points created / 75 and time of possession / 75, z-scored within the season and shrunk by minutes.",
      f"{MAT}, 2017-18 on. {NBA_NOTE} {SEASON_ONLY} Time of possession is left out of 2024-25 and 2025-26, assist points created out of 2024-25.", "Hatched under 500 matchup possessions.", scope="board"),
    M("mtchc_overall", "Matchup difficulty: overall part", "def", "Matchups & help", "num2", 1200, False, "match", False, "2017-18",
      "The overall-impact threat of the players he guards: mtchc's Overall part (Offensive BPM and on-ball gravity, net of scoring).",
      "Σ (each opponent's Overall part × possessions he guarded him) ÷ Σ possessions; mtchc = (scoring + creation + overall) ÷ 3.",
      f"{MAT}, 2017-18 on. {NBA_NOTE} {SEASON_ONLY}", "Hatched under 1,200 matchup possessions.", scope="data"),
    # Help blocks and help FG% were planned here (the HELP_* columns of LeagueSeasonMatchups); the
    # NBA leaves those columns empty in every season checked (2018-19 through 2026-27), so they
    # are not offered. They return as two entries if a season ever carries the data.
    M("mtov", "Matchup turnovers forced", "def", "Matchups & help", "num2", 300, False, "match", False, "2017-18",
      "Turnovers by the players he guarded, per 100 matchup possessions. On-ball disruption.",
      "Matchup TOV forced = 100 × matchup turnovers ÷ matchup possessions", f"{MAT}, 2017-18 on. {NBA_NOTE} {SEASON_ONLY}",
      "Hatched under 300 matchup possessions."),
    M("msfl", "Shooting fouls on matchups", "def", "Matchups & help", "num2", 300, True, "match", False, "2017-18",
      "Shooting fouls he committed on the players he guarded, per 100 matchup possessions. Lower is better: discipline.",
      "Matchup shooting fouls = 100 × SFL ÷ matchup possessions", f"{MAT}, 2017-18 on. {NBA_NOTE} {SEASON_ONLY}", "Hatched under 300 matchup possessions."),
    # Isolation targeting vs expected (hunt.py): a context stat, no colouring. Tested on branch
    # onball-d (Module 4, Nov 2026): stable season to season, but it does not predict better team
    # defense, so it is described, not rated. Its parts are leaderboard stats read in its tooltip.
    M("mhunt", "Isolation targeting vs expected", "def", "Matchups & help", "num2", 1100, False, "match", False, "2017-18",
      "How often offenses isolated him, compared with how often the players he guarded isolate everyone they face. Positive: "
      "isolated more than his assignments would explain (hunted); negative: avoided. It is stable from season to season, but in "
      "our testing it does not predict better team defense (if anything, more-hunted defenders had slightly better on/off), so it "
      "describes how offenses treat him, not how well he defends. A higher percentile means targeted more; the bar has no good or bad colour.",
      "Isolation targeting = 100 × (isolations he defended − expected) ÷ matchup possessions. Expected = Σ over the players he "
      "guarded of (that player's isolation possessions per partial possession over the season, pulled toward players like him by "
      "211 possessions) × the possessions he guarded him, scaled each season so the league's expected equals its actual.",
      f"{SYN} (isolation, offense and defense) and {MAT}, 2017-18 on, except 2023-24, when the NBA's isolation-defense table is "
      "missing 35 regular defenders. Synergy lists no one under 10 isolations: a defender under it shows \"under 10 faced\", valued at "
      "that bound, and one left out of the table for another reason has no value. In season it waits until the table covers 90% of "
      f"qualified defenders. {NBA_NOTE} {SEASON_ONLY}",
      "Hatched under 1,100 matchup possessions.", "context", parts=("mhunt_faced", "mhunt_exp"), neutral=True),
    M("mhunt_faced", "Isolations faced / 100 matchup possessions", "def", "Matchups & help", "num2", 1400, False, "match", False, "2017-18",
      "Synergy isolation possessions he defended per 100 matchup possessions: the first half of Isolation targeting.",
      "100 × isolations he defended ÷ matchup possessions (under Synergy's 10-possession floor: 9)",
      f"{SYN} (isolation defense) and {MAT}, 2017-18 on, except 2023-24. {NBA_NOTE} {SEASON_ONLY}",
      "Hatched under 1,400 matchup possessions.", "context", scope="board", neutral=True),
    M("mhunt_exp", "Isolations expected / 100 matchup possessions", "def", "Matchups & help", "num2", 500, False, "match", False, "2017-18",
      "How many isolations the players he guarded would produce per 100 of his matchup possessions, from how often they isolate everyone: the other half of Isolation targeting.",
      "100 × Σ (each opponent's isolation rate × possessions he guarded him) ÷ matchup possessions",
      f"{SYN} (isolation offense) and {MAT}, 2017-18 on, except 2023-24. {NBA_NOTE} {SEASON_ONLY}",
      "Hatched under 500 matchup possessions.", "context", scope="board", neutral=True),
    M("swr", "Switches / 100 matchup possessions", "def", "Matchups & help", "num1", 300, False, "defbox", False, "2017-18",
      "How often he switches onto a new man, per 100 matchup possessions. Scheme identity: switch-everything defenders versus stay-home ones.",
      "Switch rate = 100 × switches ÷ matchup possessions (summed over his defensive box scores)",
      f"{NBA} defensive box scores, 2017-18 on. {NBA_NOTE} {SEASON_ONLY} Not shown while the NBA publishes switches as zero: "
      "every game from 2017-18 through 2026-27 so far carries switchesOn = 0 (checked November 2026). It comes back by itself "
      "the first season the NBA publishes real values.", "Hatched under 300 matchup possessions."),
    M("bsdhppp", "Points / poss allowed guarding the ball handler", "def", "Ball-screen defense", "num2", 150, True, "aws", False, "2025-26",
      "When he guarded the man coming off a ball screen or handoff, the points the other team scored per possession. Lower is better; it is the whole possession, his teammates' help included.",
      "PTS ÷ POSS over the pairs where he guarded the ball handler. " + BSP, BSA, "Hatched under 150 possessions.", "output"),
    M("bsdhov", "Over the screen %", "def", "Ball-screen defense", "pct1", 150, False, "aws", False, "2025-26",
      "Guarding the ball handler, the share of screens he fought over the top of.",
      "Over % = 100 × BH_DEF_OVER ÷ BALL_SCREENS over his pairs as the handler's defender", BSA, "Hatched under 150 screens.", neutral=True),
    M("bsdhun", "Under the screen %", "def", "Ball-screen defense", "pct1", 150, False, "aws", False, "2025-26",
      "Guarding the ball handler, the share of screens he went under.",
      "Under % = 100 × BH_DEF_UNDER ÷ BALL_SCREENS over his pairs as the handler's defender", BSA, "Hatched under 150 screens.", neutral=True),
    M("bsdhsw", "Switches on the ball %", "def", "Ball-screen defense", "pct1", 150, False, "aws", False, "2025-26",
      "Guarding the ball handler, the share of screens he switched off him onto the screener.",
      "Switch % = 100 × BH_DEF_SWITCH ÷ BALL_SCREENS over his pairs as the handler's defender", BSA, "Hatched under 150 screens.", neutral=True),
    M("bsdsppp", "Points / poss allowed guarding the screener", "def", "Ball-screen defense", "num2", 150, True, "aws", False, "2025-26",
      "When he guarded the screener, the points the other team scored per possession. Lower is better; the whole possession counts.",
      "PTS ÷ POSS over the pairs where he guarded the screener. " + BSP, BSA, "Hatched under 150 possessions.", "output"),
    M("bsdsdrop", "Drop coverage %", "def", "Ball-screen defense", "pct1", 150, False, "aws", False, "2025-26",
      "Guarding the screener, the share of screens he dropped back toward the rim.",
      "Drop % = 100 × SC_DEF_DROP ÷ BALL_SCREENS over his pairs as the screener's defender", BSA, "Hatched under 150 screens.", neutral=True),
    M("bsdssw", "Switches off the screener %", "def", "Ball-screen defense", "pct1", 150, False, "aws", False, "2025-26",
      "Guarding the screener, the share of screens he switched onto the ball handler.",
      "Switch % = 100 × SC_DEF_SWITCH ÷ BALL_SCREENS over his pairs as the screener's defender", BSA, "Hatched under 150 screens.", neutral=True),
    M("bsdsbl", "Blitz %", "def", "Ball-screen defense", "pct1", 150, False, "aws", False, "2025-26",
      "Guarding the screener, the share of screens he jumped out to trap the ball handler with his teammate.",
      "Blitz % = 100 × SC_DEF_BLITZ ÷ BALL_SCREENS over his pairs as the screener's defender", BSA, "Hatched under 150 screens.", neutral=True),

    # ===================================================== DEFENSE: hustle
    M("chg75", "Charges drawn / 75", "def", "Hustle", "num2", 300, False, "hustle", False, "2016-17",
      "Charges taken per 75: sliding in front and absorbing contact.", P75("Charges drawn"), f"{HUS}, 2016-17 on. {NBA_NOTE} {SEASON_ONLY}",
      "Hatched under 300 possessions."),
    M("lbr75", "Loose balls recovered / 75", "def", "Hustle", "num2", 300, False, "hustle", False, "2016-17",
      "50-50 balls he came up with, per 75.", P75("Loose balls recovered"), f"{HUS}, 2016-17 on. {NBA_NOTE} {SEASON_ONLY}",
      "Hatched under 300 possessions."),
    M("stlint", "Interception share of steals", "def", "Activity", "pct1", 30, False, "pbp", False, "2002-03",
      "Share of his steals that were interceptions (picking off a pass) rather than strips. Passing-lane defenders read high; on-ball pickpockets low.",
      "Interception share = 100 × steals off bad passes ÷ steals", f"{ESP}, 2002-03 on. {CLOUD_NOTE}", "Hatched under 30 steals."),
    M("blkret", "Block retention", "def", "Activity", "pct1", 30, False, "pbp", False, "2002-03",
      "Share of his blocks his team came up with. Blocks that end the possession versus volleyball spikes into the stands.",
      "Retention = 100 × blocks followed by his team's defensive rebound ÷ blocks", f"{ESP}, 2002-03 on. {CLOUD_NOTE}", "Hatched under 30 blocks.", "output"),
    M("spdd", "Average speed on defense", "ctx", "Movement", "num2", 300, False, "track", True, "2013-14",
      "His average speed on defense, in miles per hour.", "AVG_SPEED_DEF", f"{TRK} (speed and distance), 2013-14 on. {NBA_NOTE}",
      "Hatched under 300 minutes."),

    # ===================================================== DEFENSE: fouls & discipline
    M("pf75", "Personal fouls / 75", "def", "Fouls & discipline", "num1", 300, True, "box", True, "1996-97",
      "Personal fouls per 75. Lower is better: fouls cost free throws and, past five, minutes.", P75("PF"),
      f"{NBA} box score, 1996-97 on. {CLOUD_NOTE}", "Hatched under 300 possessions."),
    M("sfc75", "Shooting fouls committed / 75", "def", "Fouls & discipline", "num2", 300, True, "br", False, "1996-97",
      "Shooting fouls he commits per 75. Lower is better.", P75("Shooting fouls committed"), f"{BRF} play-by-play table, 1996-97 on. {CLOUD_NOTE}",
      "Hatched under 300 possessions."),
    M("ftrbl", "Foul-trouble rate", "def", "Fouls & discipline", "pct1", 20, True, "pbp", False, "2002-03",
      "Share of his games with five or more fouls: how often fouls threaten his minutes. Lower is better.",
      "Foul-trouble rate = 100 × games with 5+ PF ÷ games", f"{ESP}, 2002-03 on. {CLOUD_NOTE}", "Hatched under 20 games."),
    M("tech", "Technicals", "def", "Fouls & discipline", "num0", 0, True, "pbp", False, "2002-03",
      "Technical fouls called on him (count), his half of a double technical included.",
      "Technical fouls + double technicals, season total. Left out, as the NBA and ESPN leave them out of a player's count: hanging on the rim, "
      "flopping, defensive three seconds, delay of game.",
      f"{ESP}, 2002-03 on. {CLOUD_NOTE} Calls the NBA later took back are still counted, so it can be above the league's own number.", "None: a count."),

    # ===================================================== CONTEXT: role & load
    M("tmpts", "Share of team points", "ctx", "Share of team", "pct1", 300, False, "usage", True, "1996-97",
      "Share of his team's points he scored while on the floor.", "PCT_PTS", f"{NBA} usage splits, 1996-97 on. {NBA_NOTE}", "Hatched under 300 possessions."),
    M("tmast", "Share of team assists", "ctx", "Share of team", "pct1", 300, False, "usage", True, "1996-97",
      "Share of his team's assists he made while on the floor.", "PCT_AST", f"{NBA} usage splits, 1996-97 on. {NBA_NOTE}", "Hatched under 300 possessions."),
    M("tmreb", "Share of team rebounds", "ctx", "Share of team", "pct1", 300, False, "usage", True, "1996-97",
      "Share of his team's rebounds he grabbed while on the floor.", "PCT_REB", f"{NBA} usage splits, 1996-97 on. {NBA_NOTE}", "Hatched under 300 possessions."),
    M("tmblk", "Share of team blocks", "ctx", "Share of team", "pct1", 300, False, "usage", True, "1996-97",
      "Share of his team's blocks while on the floor.", "PCT_BLK", f"{NBA} usage splits, 1996-97 on. {NBA_NOTE}", "Hatched under 300 possessions."),
    M("startp", "Starts %", "ctx", "Playing time", "pct1", 10, False, "br", False, "1996-97",
      "Share of his games he started.", "Starts % = 100 × games started ÷ games", f"{BRF}, 1996-97 on. {CLOUD_NOTE}", "Hatched under 10 games."),
    M("stint", "Average stint", "ctx", "Playing time", "num1", 20, False, "pbp", False, "2002-03",
      "Average length of a spell on the floor, in minutes (a spell ends when he subs out or the quarter ends). Long stints mark heavy-minute starters; short ones energy players.",
      "Average stint = minutes ÷ number of spells", f"{ESP} (substitutions), 2002-03 on. {CLOUD_NOTE}", "Hatched under 20 games."),
    M("closep", "Closing rate", "ctx", "Playing time", "pct1", 15, False, "pbp", False, "2002-03",
      "In games that were within 10 points with five minutes left, the share he was on the floor at the final buzzer. The coach's trust when it matters; blowouts don't count against him.",
      "Closing rate = 100 × close games he finished on the floor ÷ close games he played (close: margin ≤ 10 at 5:00 of the 4th)",
      f"{ESP} (substitutions), 2002-03 on. {CLOUD_NOTE}", "Hatched under 15 close games."),
    M("q4sh", "Fourth-quarter minutes share", "ctx", "Playing time", "pct1", 20, False, "pbp", False, "2002-03",
      "Share of his minutes that come in the fourth quarter. About 25% is even; higher means he's saved for winning time.",
      "Q4 share = 100 × fourth-quarter minutes ÷ minutes", f"{ESP} (substitutions), 2002-03 on. {CLOUD_NOTE}", "Hatched under 20 games."),
    M("minsd", "Minutes volatility", "ctx", "Consistency", "num1", 15, True, "logs", False, "1996-97",
      "Standard deviation of his minutes from game to game. Lower means a steadier role (useful for fantasy and props).",
      "Minutes SD = standard deviation of minutes over the games he played", f"{NBA} game logs, 1996-97 on. {CLOUD_NOTE}", "Hatched under 15 games."),
    M("gssd", "Game Score volatility", "ctx", "Consistency", "num1", 15, True, "logs", False, "1996-97",
      "Standard deviation of his Game Score from game to game. Lower is a steadier producer; higher a boom-or-bust one.",
      "Game Score SD over the games he played (Game Score = PTS + 0.4 FGM − 0.7 FGA − 0.4 (FTA − FTM) + 0.7 ORB + 0.3 DRB + STL + 0.7 AST + 0.7 BLK − 0.4 PF − TOV)",
      f"{NBA} game logs, 1996-97 on. {CLOUD_NOTE}", "Hatched under 15 games."),
    M("boom", "Boom games %", "ctx", "Consistency", "pct1", 15, False, "logs", False, "1996-97",
      "Share of his games with a Game Score at least 1.5 times his average.", "Boom % = 100 × games with GmSc ≥ 1.5 × his average ÷ games",
      f"{NBA} game logs, 1996-97 on. {CLOUD_NOTE}", "Hatched under 15 games."),
    M("bust", "Bust games %", "ctx", "Consistency", "pct1", 15, True, "logs", False, "1996-97",
      "Share of his games with a Game Score at most half his average. Lower is better.", "Bust % = 100 × games with GmSc ≤ 0.5 × his average ÷ games",
      f"{NBA} game logs, 1996-97 on. {CLOUD_NOTE}", "Hatched under 15 games."),
    M("floor", "Floor (10th-percentile game)", "ctx", "Consistency", "num1", 15, False, "logs", False, "1996-97",
      "His Game Score in a bad night: the 10th-percentile game.", "10th percentile of his game-by-game Game Score",
      f"{NBA} game logs, 1996-97 on. {CLOUD_NOTE}", "Hatched under 15 games."),
    M("ceil", "Ceiling (90th-percentile game)", "ctx", "Consistency", "num1", 15, False, "logs", False, "1996-97",
      "His Game Score in a big night: the 90th-percentile game.", "90th percentile of his game-by-game Game Score",
      f"{NBA} game logs, 1996-97 on. {CLOUD_NOTE}", "Hatched under 15 games."),

    # ===================================================== PHYSICAL (combine)
    M("svert", "Standing vertical", "ctx", "Body & athleticism", "inch", 0, False, "combine", False, "2000-01",
      "Standing vertical leap at the draft combine, in inches: explosiveness without a run-up.", "STANDING_VERTICAL_LEAP",
      f"{NBA} draft combine (measured once, before his rookie year).", "None: one measurement. Players who skipped the drills have none."),
    M("sprint", "Three-quarter sprint", "ctx", "Body & athleticism", "sec", 0, True, "combine", False, "2000-01",
      "Time for the three-quarter-court sprint at the combine, in seconds. Lower is faster.", "THREE_QUARTER_SPRINT",
      f"{NBA} draft combine.", "None: one measurement."),
    M("bench", "Bench press reps", "ctx", "Body & athleticism", "num0", 0, False, "combine", False, "2000-01",
      "185-pound bench press repetitions at the combine: upper-body strength.", "BENCH_PRESS", f"{NBA} draft combine.",
      "None: one measurement; many players skip it."),
    M("handl", "Hand length", "ctx", "Body & athleticism", "inch", 0, False, "combine", False, "2000-01",
      "Hand length at the combine, wrist to fingertip, in inches.", "HAND_LENGTH", f"{NBA} draft combine.", "None: one measurement."),
    M("handw", "Hand width", "ctx", "Body & athleticism", "inch", 0, False, "combine", False, "2000-01",
      "Hand span at the combine, thumb to pinky, in inches.", "HAND_WIDTH", f"{NBA} draft combine.", "None: one measurement."),
    M("bfat", "Body fat %", "ctx", "Body & athleticism", "pct1", 0, True, "combine", False, "2000-01",
      "Body fat percentage at the combine. Lower reads leaner; context, not a grade.", "BODY_FAT_PCT", f"{NBA} draft combine.", "None: one measurement."),
]

EXT_PANELS = {
    "sm": dict(title="Shot menu",
               what="His shot types: how often he takes each kind of shot and how often it goes in (dunks, layups, floaters, hooks, step-backs, fadeaways, pull-ups, alley-oops, putbacks).",
               formula="For each shot family: attempts and FG% from the NBA's shot type on every attempt. A shot can be in two families (a driving floater is a floater and a drive).",
               source=f"{NBA} shot charts (ACTION_TYPE), 1996-97 on; the season in progress from {ESP}.", sample="Families under 20 attempts are greyed."),
    "ss": dict(title="Shot splits",
               what="How his shooting holds up by dribbles before the shot, how long he held the ball, the shot clock, and how close the nearest defender was.",
               formula="For each split: share of his attempts and eFG% in it. Closest defender, from 2026-27: share of the attempts that have a defender distance (the NBA's tracking gives some none, from 2024-25).", source=f"{TRK}, 2013-14 on. {SEASON_ONLY}",
               sample="Splits under 25 attempts are greyed."),
    "tp": dict(title="Touches",
               what="What happens when he touches the ball at the elbow, in the post and in the paint: how often, and whether he shoots, passes, turns it over or gets fouled.",
               formula="For each touch type: touches per 75, points per touch, FG%, pass %, assist %, turnover %, foul %.",
               source=f"{TRK}, 2013-14 on.", sample="Touch types under 25 touches are greyed."),
    "dpt": dict(title="Defensive play types",
                what="The play types he defended (isolation, pick-and-roll ball handler, post-up, spot-up and the rest): how often, and the points per possession he allowed.",
                formula="For each play type: share of his defensive possessions and points per possession allowed; the percentile ranks how few points he allowed (100 = best).",
                source=f"{SYN} (defense), 2015-16 on. Synergy charges the defender on the final action of a possession only, so help and rotations are invisible here.",
                sample="Under 25 possessions in a play type the row is mostly noise."),
    "pn": dict(title="Passing network",
               what="Who he passes to and who passes to him, and what those teammates shoot off his passes.",
               formula="For each teammate: passes per game, assists, and FG% on shots right after his pass.",
               source=f"{TRK} (passing dashboard), 2013-14 on.", sample="Teammates under 50 passes are left out."),
    "cl": dict(title="Clutch",
               what="The last five minutes of the fourth quarter or overtime with the score within five: his minutes, scoring, efficiency and the score margin while he played.",
               formula="Points, shooting, true shooting %, assists, turnovers and plus-minus in clutch time; usage and net rating where the NBA publishes them.",
               source=f"{NBA} clutch stats, 1996-97 on; the season in progress from {ESP}.",
               sample="Clutch samples are tiny: a season is often under 100 minutes. Read it as what happened, not as a skill."),
    "sp": dict(title="Splits",
               what="Home and away, wins and losses, starting and coming off the bench, and by days of rest.",
               formula="Per-game averages and true shooting % in each split, from his game logs.",
               source=f"{NBA} game logs, 1996-97 on; the season in progress from {ESP}.", sample="Splits under 5 games are greyed."),
    "off4": dict(title="On/off four factors",
                 what="What part of the team changes when he plays: shooting, turnovers, offensive rebounding and free throws, on both ends.",
                 formula="Team eFG%, TOV%, OREB% and FT rate (and the opponent's) with him on the floor minus with him off.",
                 source=f"{NBA} team on/off details, 1996-97 on.", sample="Needs 500+ minutes; reflects lineups as much as him."),
    "tm": dict(title="Turnover mix",
               what="Why he turns it over: bad passes, lost balls, travels, offensive fouls, three seconds, shot clock, stepping out of bounds.",
               formula="Share of his turnovers of each kind; live-ball share = turnovers with a steal.",
               source=f"{ESP}, 2002-03 on.", sample="Hatched under 40 turnovers."),
    "hs": dict(title="Handle Score",
               what="The NBA's Handle Score for his dribble sequences: how many he had, his average and best, and his best sequences with what made them hard.",
               formula="From each scored sequence: handle score, dribbles, crossovers through the legs and behind the back, spins, hand switches, top speed, distance covered, whether the defender fell.",
               source=f"{AWS} Handle Score, 2025-26 on.", sample="Only sequences the NBA scores are listed."),
    "dk": dict(title="Dunk Score",
               what="The NBA's Dunk Score for his dunks: how many, his average and best, and the measurements (vertical, hang time).",
               formula="From each scored dunk: dunk score with its jump, power, style and contest subscores; his vertical and hang time on it.",
               source=f"{AWS} Dunk Score, 2024-25 on.", sample="Players with no scored dunk have no panel."),
    "bs": dict(title="Ball screens",
               what="His pick-and-roll partners: the teammates whose screens he used most and the ones he screened for most, what happened on those screens, and how defenses covered his screens.",
               formula="For each pair: screens (ball screens and dribble handoffs), possessions, points per possession, and the share of screens he rejected, and that the screener rolled, popped, slipped or ghosted. Coverage: the screener's defender's coverage on his screens as the handler, with its share and points per possession.",
               source=BSA, sample="Pairs under 10 screens are left out; up to six partners each way."),
    "rp": dict(title="RAPM breakdown",
               what="How his RAPM is reached, step by step, for the three seasons and for this one. Start with how his team did with him on the floor, take out what his teammates' own ratings explain, add back the strength of the opponents he faced, then pull what is left toward the average player because no sample is big enough to take at face value.",
               formula="With him on the floor (his team's margin per 100 possessions against league average, home court out) − his teammates' share (the sum of his four teammates' ratings, averaged over his possessions) + his opponents' share (the sum of the five opponents' ratings) − the pull toward the average player = RAPM. The steps are the regression's own equation for him, so they add up exactly.",
               source=RAPM_SRC, sample=RAPM_RANGE),
    "pe": dict(title="Position estimate",
               what="How his minutes split across the five positions, estimated from who he played with.",
               formula="Basketball Reference's position estimate: % of his minutes at PG, SG, SF, PF and C.",
               source=f"{BRF} play-by-play table, 1996-97 on.", sample="None: an estimate from lineups."),
}

# Finished seasons in which a stat is left out because the NBA's table for it can't be used, with the reason a reader is
# given. ext_engine's own checks (SANITY, drives_ratio) catch the same faults in a new season; a finished season is
# listed here, so that tracked() keeps its published numbers out too and the gap reads as a decision, not a bug.
_COLUMN = ("The NBA's {s} table carries this column broken (it fails a league-wide sanity check), so the season is left blank.")
LEFT_OUT = {(k, "2024-25"): _COLUMN.format(s="2024-25") for k in ("drvft", "drvpts", "top75", "spt", "ftast75")}
# B404 (Dec 2026): the 2025-26 table the NBA re-published by Oct 2026 has somebody holding the ball 47.9 of every 48 minutes.
LEFT_OUT.update({(k, "2025-26"): "The NBA's 2025-26 time of possession adds up to 47.9 of every 48 minutes, with no time left for passes, shots "
                                 "and loose balls (41 to 42 in 2013-14 to 2023-24), so the season is left blank." for k in ("top75", "spt")})
# B405 (Dec 2026): free-throw assists are missing from the 2024-25 passing table (166 for the league, 5,429 the season after),
# and these three count them: assist-to-pass %, and the points his assists created, alone and with his own.
LEFT_OUT.update({(k, "2024-25"): "The NBA's 2024-25 passing table is missing free-throw assists, which this stat counts, so the season is left blank."
                 for k in ("astpass", "astpts75", "ptsc75")})
# B401 (Dec 2026): what came of his drives is a share of the drives in the NBA's table, and by Oct 2026 the NBA had
# re-published two seasons with a third more of them: 2024-25 157,755 (the card's drive rate, pulled in July: 115,708),
# 2025-26 163,285 (118,022). Every other season agrees within 0.1%. The July count is the one in line with the rest (47 and
# 48 drives a team a game; 48 in 2023-24, 54 so far in 2026-27; the new tables 64 and 66), and the 2024-25 table was
# still being rewritten when it was pulled: the teams' table, 15 hours later, had 172,006.
DRIVE_ENDS = ("drvpts", "drvfg", "drvft", "drvpass", "drvast", "drvtov")


def drives_why(season, ratio):
    return (f"The NBA has re-counted its {season} drives: its table now holds {100 * (ratio - 1):.0f}% more than the drive rate "
            "shown here, which keeps the earlier count, so what came of them is left out.")


for _s, _r in (("2024-25", 1.363), ("2025-26", 1.384)):
    for _k in DRIVE_ENDS:
        LEFT_OUT.setdefault((_k, _s), drives_why(_s, _r))
for _m in EXT_METRICS:
    _m["source"] += "".join(" " + why.replace("so the season", "so that season") for (k, s), why in sorted(LEFT_OUT.items()) if k == _m["key"])

# B406 (Dec 2026): games ESPN has no play-by-play for, or under 90% of the box score's shots, counted over the Mac's copy of
# every regular-season game: (games, with none, with part). A share uses the games there; Technicals is a count, so it runs
# short. Left out of the note: 1 or 2 part games in 2009-10, 2010-11, 2013-14, 2017-18 and 2022-23. None in any
# other season. (ESPN lists PHI at DAL of Jan 4 2003 twice, once empty, 400222658: one game, played by play.)
PBP_SHORT = {"2002-03": (1189, 0, 267), "2003-04": (1189, 14, 3), "2004-05": (1230, 0, 13), "2005-06": (1230, 1, 7),
             "2006-07": (1230, 8, 5), "2007-08": (1230, 2, 3), "2015-16": (1230, 1, 3)}


def pbp_short(key, season):
    """What the explainer says about a play-by-play stat in a season with games missing, or None."""
    if season not in PBP_SHORT or BY_KEY[key]["fam"] != "pbp":
        return None
    games, none, part = PBP_SHORT[season]
    said = [f"no play-by-play for {none}"] if none else []
    said += [f"only part of {'it' if none else 'the play-by-play'} for {part}"] if part else []
    more = " Another 312 games through February 2016 lack five or more shots." if season == "2015-16" else ""
    return (f"ESPN has {' and '.join(said)} of the {games:,} games in {season}.{more} "
            + ("This count runs short." if key == "tech" else "This uses what is there."))


for _m in EXT_METRICS:
    if _m["fam"] == "pbp" and _m["first"] < "2008":
        _m["source"] += (" Some games are missing or cut short in ESPN's feed: 267 of 1,189 in 2002-03, 5 to 17 a season from 2003-04 to "
                         "2007-08 and 4 in 2015-16, when 312 more lack a few shots.")

# Seasons after a stat's first that its source does not cover (B213, Dec 2026). Basketball Reference's play-by-play table
# has offensive fouls drawn for 1999-00 (5,610 of them, a full season's worth) and then a blank for every player until
# 2005-06; the blanks were read as 0 and ranked (Iverson 2000-01: 0.0, 48th percentile).
NOT_COVERED = {"offd75": {f"{y}-{str(y + 1)[2:]}" for y in range(2000, 2005)}}


def tracked(key, season):
    """Does the stat exist for the season at all? False before its first season and in a gap. ext_engine writes no
    value where this is False and ext_files keeps none, so a source's empty column can't be published as zeros."""
    m = BY_KEY.get(key)
    return m is None or (season >= m["first"] and season not in NOT_COVERED.get(key, ()) and (key, season) not in LEFT_OUT)


# Why a stat has no value for anyone in a season it should exist (season >= its first). Every
# season file carries {key: reason} for these as "withheld" (ext_files.withheld, stamped on every
# write), and the card, the Leaderboard Builder and the connector say the reason instead of
# showing a blank. Specific reasons first; otherwise the default, or LIVE while a season is on.
WITHHELD_WHY = {"swr": "The NBA published switches as zero in every game this season, so there is nothing to show."}
# The season in progress, when a check on the nightly fit fails and no published number is there to keep (rapm_live.py).
RAPM_WHY = "RAPM is not shown this season yet: it is held back until its nightly fit passes every check."
WITHHELD_WHY.update({k: RAPM_WHY for k in ("rapm1", "orapm1", "drapm1", "rapm3", "orapm3", "drapm3", "rapm1_moe", "orapm1_moe", "drapm1_moe",
                                           "rapm3_moe", "orapm3_moe", "drapm3_moe")})
# Nobody has looked into this blank, so it says nothing about the NBA. ext_guard.py never lets a finished season publish it
# (B517: 2025-26 ball screens said "The NBA published no values" for 10 days while the Mac held all 62 tables).
WITHHELD_DEFAULT = "Not loaded for this season."
WITHHELD_LIVE = "The NBA has published no values for this stat yet this season."


SEASON_WHY = {(k, "2023-24"): ("The NBA's 2023-24 isolation-defense table is missing 35 regular defenders who appear in its "
                                "other Synergy tables, so that season is left out.") for k in ("mhunt", "mhunt_faced", "mhunt_exp")}


def withheld_reason(key, season, live=False):
    if (key, season) in SEASON_WHY:
        return SEASON_WHY[(key, season)]
    if season in NOT_COVERED.get(key, ()):
        return "Not tracked this season: Basketball Reference's table lists no offensive fouls drawn from 2000-01 to 2004-05."
    if (key, season) in LEFT_OUT:
        return LEFT_OUT[(key, season)]
    return WITHHELD_WHY.get(key) or (WITHHELD_LIVE if live else WITHHELD_DEFAULT)


KEYS = [m["key"] for m in EXT_METRICS]
BY_KEY = {m["key"]: m for m in EXT_METRICS}
assert len(KEYS) == len(set(KEYS)), "duplicate ext metric key"
