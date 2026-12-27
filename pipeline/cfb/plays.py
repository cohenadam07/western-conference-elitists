"""Base tables for the CFB Savant research run.

    python -m pipeline.cfb.plays games        # one row per game, 2004-2026
    python -m pipeline.cfb.plays plays        # one slim row per play, per season

Everything downstream (the expected-points model, the stability studies, the
ratings) reads these two tables and never the 507-column release files, so
this is the single place where the release format is interpreted.

What is taken from the release files and what is not
----------------------------------------------------
Taken as DATA: the play's start state (down, distance, yard line, clock,
score, who has the ball), its type and text-derived flags (rush, pass, sack,
interception, completion ...), yards, and the athlete ids ESPN attaches to it.
NOT taken: any model output (EPA, EP, WP, cp, xpass ...). Those columns are
carried only as `rel_*` so ours can be compared with them.

Scoring is read from the play TYPE, not from the running score columns: in the
older seasons ESPN's score often ticks over one or two rows early (a plain
"Rush" row shows +7), which was measured on 2008 before this was written.
"""
import re
from difflib import SequenceMatcher
import sys
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from .paths import RAW, WORK
from . import same_player

SEASONS = list(range(2004, 2027))

# ---- play-type vocabulary (measured on 2008, 2018, 2024) -------------------
PAT_TYPES = {"Extra Point Good", "Extra Point Missed", "Two-Point Conversion Good",
             "Two-Point Conversion Missed", "Two Point Pass", "Two Point Rush",
             "Defensive 2pt Conversion", "Blocked PAT", "2pt Conversion"}
SKIP_TYPES = PAT_TYPES | {"Timeout", "End Period", "End of Half", "End of Game", "Coin Toss",
                          "End of Regulation", "Unknown", "placeholder", "Uncategorized"}
OFF_TD = {"Rushing Touchdown", "Passing Touchdown", "Fumble Recovery (Own) Touchdown",
          "Kickoff Return Touchdown", "Punt Team Fumble Recovery Touchdown"}
DEF_TD = {"Interception Return Touchdown", "Fumble Return Touchdown",
          "Fumble Recovery (Opponent) Touchdown", "Punt Return Touchdown", "Blocked Punt Touchdown",
          "Blocked Field Goal Touchdown", "Missed Field Goal Return Touchdown",
          "Kickoff Team Fumble Recovery Touchdown"}
SAFETY = {"Safety", "Punt (Safety)", "Kickoff (Safety)"}
FG_GOOD = {"Field Goal Good"}
FG_TYPES = {"Field Goal Good", "Field Goal Missed", "Blocked Field Goal", "Blocked Field Goal Touchdown",
            "Missed Field Goal Return", "Missed Field Goal Return Touchdown"}
PUNT_TYPES = {"Punt", "Punt Return", "Blocked Punt", "Punt Return Touchdown", "Blocked Punt Touchdown",
              "Punt Team Fumble Recovery", "Punt Team Fumble Recovery Touchdown", "Punt (Safety)"}
KICK_TYPES = {"Kickoff", "Kickoff Return (Offense)", "Kickoff Return Touchdown", "Kickoff Team Fumble Recovery",
              "Kickoff Team Fumble Recovery Touchdown", "Kickoff (Safety)", "Kickoff Return (Defense)"}

PBP_COLS = {
    "game_id": "game_id", "id": "play_id", "game_play_number": "gpn", "drive.id": "drive_id",
    "seasonType": "season_type", "week": "week", "period": "period", "half": "half",
    "start.TimeSecsRem": "secs_half", "start.adj_TimeSecsRem": "secs_game",
    "start.down": "down", "start.distance": "dist", "start.yardsToEndzone": "ytg",
    "end.yardsToEndzone": "ytg_end",
    "start.pos_team.id": "off", "start.def_pos_team.id": "deff",
    "homeTeamId": "home", "awayTeamId": "away",
    "start.pos_score_diff": "score_diff", "homeScore": "home_score_row", "awayScore": "away_score_row",
    "type.text": "ptype", "text": "text", "statYardage": "yards",
    "rush": "f_rush", "pass": "f_pass", "sack": "f_sack", "int": "f_int", "completion": "f_comp",
    "pass_attempt": "f_att", "target": "f_target", "touchdown": "f_td", "fumble_vec": "f_fum",
    "fumble_lost": "f_fum_lost", "penalty_flag": "f_pen", "penalty_no_play": "f_pen_noplay",
    "kneel_down": "f_kneel", "qb_hurry": "f_hurry", "pass_breakup": "f_pbu", "forced_fumble": "f_ff",
    "yds_rushed": "yds_rushed", "yds_receiving": "yds_receiving", "yds_sacked": "yds_sacked",
    "yds_fg": "yds_fg", "yds_punted": "yds_punted", "yds_punt_return": "yds_punt_ret",
    "yds_kickoff": "yds_kick", "yds_kickoff_return": "yds_kick_ret",
    "penalty_team_id": "pen_team", "penalty_yards_net": "pen_yards", "yds_penalty": "pen_yards_txt",
    "rusher_player_id": "rusher", "passer_player_id": "passer", "receiver_player_id": "receiver",
    "sack_player_id": "sack1", "sack_player_id2": "sack2", "interception_player_id": "int_by",
    "pass_breakup_player_id": "pbu_by", "fumble_forced_player_id": "ff_by",
    "fumble_player_id": "fumbler", "fg_kicker_player_id": "kicker", "punter_player_id": "punter",
    "kickoff_player_id": "ko_kicker", "kickoff_return_player_id": "ko_ret", "punt_return_player_id": "punt_ret",
    # release model outputs: comparison only
    "EPA": "rel_epa", "EP_start": "rel_ep", "wp_before": "rel_wp",
}
PART_COLS = {"tackler_player_ids": "tk", "assisted_by_player_ids": "ast", "pass_defender_player_ids": "pdef",
             "sacked_by_player_ids": "skby", "forced_by_player_ids": "ffby", "recoverer_player_ids": "recby"}
_ID = re.compile(r"\d+")


def fbs_table():
    """season, team_id -> conference, division for every FBS team that season."""
    out = []
    for y in range(2004, 2027):
        t = pd.read_parquet(RAW / "cfb_team_info" / f"cfb_team_info_{y}.parquet",
                            columns=["team_id", "school", "abbreviation", "conference", "division", "classification"])
        t = t[t.classification == "fbs"].copy()
        t["season"] = y
        t["team_id"] = t.team_id.astype("int64")
        out.append(t.drop(columns="classification"))
    return pd.concat(out, ignore_index=True)


def once(g):
    """Each game once (B561). ESPN's schedule holds seven games of 2012 and one of 2013 under two ids, so Alabama's 13-1
    title season read 14-1. The older, lower id is the one with the plays."""
    day = pd.to_datetime(g.date, utc=True).dt.strftime("%Y-%m-%d")
    k = g.assign(_day=day, _i=np.arange(len(g))).sort_values("game_id", kind="stable")
    gone = k.final & k.duplicated(["season", "_day", "home", "away", "home_pts", "away_pts", "final"], keep="first")
    return g[~gone.sort_index().reindex(g.index).to_numpy()] if gone.any() else g


def build_games():
    fbs = fbs_table()
    fbs.to_parquet(WORK / "fbs_teams.parquet", index=False)
    out = []
    for y in SEASONS:
        s = pd.read_parquet(RAW / "espn_cfb_schedules" / f"cfb_schedule_{y}.parquet")
        s = s.rename(columns={"home_id": "home", "away_id": "away", "home_score": "home_pts", "away_score": "away_pts"})
        for c in ("home", "away", "game_id"):
            s[c] = s[c].astype("int64")
        s["date"] = pd.to_datetime(s.game_date, utc=True)
        s["final"] = s.status.astype(str).str.upper().str.contains("FINAL")
        keep = ["game_id", "season", "week", "season_type", "date", "neutral_site", "conference_competition",
                "home", "away", "home_team", "away_team", "home_pts", "away_pts", "final"]
        s = s[keep]
        f = fbs[fbs.season == y].set_index("team_id")
        for side in ("home", "away"):
            s[f"{side}_fbs"] = s[side].isin(f.index)
            s[f"{side}_conf"] = s[side].map(f.conference)
            s[f"{side}_div"] = s[side].map(f.division)
        # extras from the CFBD-shaped schedule (same game ids): notes, playoff round
        c = pd.read_parquet(RAW / "cfb_schedules" / f"cfb_schedules_{y}.parquet")
        cc = [x for x in ("game_id", "notes", "playoff_round_name", "conference_game") if x in c.columns]
        c = c[cc].drop_duplicates("game_id")
        c["game_id"] = c.game_id.astype("int64")
        s = s.merge(c, on="game_id", how="left")
        # closing spread, home perspective (negative = home favoured).
        # ESPN's betting table is empty for ~88% of 2014-2022 games (measured), so the
        # classic file's CFBD line is the main source and ESPN's fills what it lacks.
        s["spread_home"] = np.nan
        s["spread_src"] = None
        p = RAW / "cfbfastR_cfb_pbp" / f"play_by_play_{y}.parquet"
        if p.exists():
            k = pd.read_parquet(p, columns=["game_id", "spread"]).dropna().drop_duplicates("game_id")
            m = s.game_id.map(k.set_index("game_id").spread)
            s.loc[m.notna(), "spread_src"] = "classic"
            s["spread_home"] = m
        b = pd.read_parquet(RAW / "espn_cfb_betting" / f"betting_{y}.parquet")
        b = b[b.odds_source.isin(["core_odds_api"]) & b.home_team_spread.notna()].drop_duplicates("game_id")
        e = s.game_id.map(b.set_index("game_id").home_team_spread)
        s["spread_espn"] = e
        fill = s.spread_home.isna() & e.notna()
        s.loc[fill, "spread_home"] = e[fill]
        s.loc[fill, "spread_src"] = "espn"
        # ESPN FPI pre-game numbers (home side)
        if y >= 2005:
            f2 = pd.read_parquet(RAW / "espn_cfb_power_index" / f"power_index_{y}.parquet")
            f2["team_id"] = f2.team_id.astype("int64")
            f2["game_id"] = f2.game_id.astype("int64")
            f2 = f2.drop_duplicates(["game_id", "team_id"]).set_index(["game_id", "team_id"])
            idx = pd.MultiIndex.from_arrays([s.game_id, s.home])
            s["fpi_home_margin"] = f2.teampredptdiff.reindex(idx).to_numpy()
            s["fpi_home_wp"] = f2.gameprojection.reindex(idx).to_numpy()
        out.append(s)
    g = once(pd.concat(out, ignore_index=True)).reset_index(drop=True)
    g["fbs_game"] = g.home_fbs & g.away_fbs
    g["home_margin"] = g.home_pts - g.away_pts
    g.to_parquet(WORK / "games.parquet", index=False)
    print(g.groupby("season").agg(games=("game_id", "size"), final=("final", "sum"), fbs_fbs=("fbs_game", "sum"),
                                  spread=("spread_home", "count"), fpi=("fpi_home_margin", "count")).to_string())
    return g


def _ids(series):
    """'["123" "456"]' -> (first, second) as nullable ints."""
    a = np.full(len(series), np.nan)
    b = np.full(len(series), np.nan)
    vals = series.to_numpy(dtype=object)
    for i, v in enumerate(vals):
        if isinstance(v, str) and len(v) > 4:
            m = _ID.findall(v)
            if m:
                a[i] = float(m[0])
                if len(m) > 1:
                    b[i] = float(m[1])
    return a, b


def build_plays(y):
    f = RAW / "espn_cfb_pbp" / f"play_by_play_{y}.parquet"
    have = set(pq.ParquetFile(f).schema_arrow.names)
    cols = [c for c in PBP_COLS if c in have]
    d = pd.read_parquet(f, columns=cols).rename(columns=PBP_COLS)
    for c in PBP_COLS.values():
        if c not in d.columns:
            d[c] = np.nan
    d["season"] = y
    d["play_id"] = pd.to_numeric(d.play_id, errors="coerce")
    d = d[d.game_id.notna() & d.gpn.notna() & d.play_id.notna()].copy()
    d["play_id"] = d.play_id.astype("int64")
    d = d.sort_values(["game_id", "gpn"], kind="stable").reset_index(drop=True)
    for c in [c for c in d.columns if c.startswith("f_")]:
        d[c] = d[c].fillna(False).astype(bool)
    idc = ["rusher", "passer", "receiver", "sack1", "sack2", "int_by", "pbu_by", "ff_by", "fumbler", "kicker",
           "punter", "ko_kicker", "ko_ret", "punt_ret", "off", "deff", "home", "away", "pen_team"]
    for c in idc:
        d[c] = pd.to_numeric(d[c], errors="coerce")
    d["ptype"] = d.ptype.astype(str)

    # participants (2014+): tacklers, assists, pass defenders, sackers, forced fumbles
    pf = RAW / "espn_cfb_play_participants" / f"play_participants_{y}.parquet"
    for c in ("tk1", "tk2", "ast1", "ast2", "pdef1", "skby1", "skby2", "ffby1"):
        d[c] = np.nan
    if pf.exists():
        ph = set(pq.ParquetFile(pf).schema_arrow.names)
        pc = [c for c in PART_COLS if c in ph]
        p = pd.read_parquet(pf, columns=["play_id"] + pc)
        p["play_id"] = pd.to_numeric(p.play_id, errors="coerce")
        p = p[p.play_id.notna()].drop_duplicates("play_id")
        p["play_id"] = p.play_id.astype("int64")
        tmp = pd.DataFrame({"play_id": p.play_id.to_numpy()})
        for c in pc:
            a, b = _ids(p[c])
            tmp[PART_COLS[c] + "1"] = a
            tmp[PART_COLS[c] + "2"] = b
        d = d.drop(columns=["tk1", "tk2", "ast1", "ast2", "pdef1", "skby1", "skby2", "ffby1"]).merge(
            tmp, on="play_id", how="left")
        for c in ("tk1", "tk2", "ast1", "ast2", "pdef1", "skby1", "skby2", "ffby1"):
            if c not in d.columns:
                d[c] = np.nan
        d["has_part"] = d.play_id.isin(set(p.play_id))
    else:
        d["has_part"] = False
    bf = RAW / "espn_cfb_team_box" / f"team_box_{y}.parquet"
    tb = pd.read_parquet(bf) if bf.exists() else None
    bf = RAW / "espn_cfb_player_box" / f"player_box_{y}.parquet"
    pb = pd.read_parquet(bf) if bf.exists() else None
    d = finish(d, tb, pb)
    check_gains(d, y)
    check_tries(d, y)
    check_names(d, pb, y)
    check_counts(d, tb, y)
    d.to_parquet(WORK / f"plays_{y}.parquet", index=False)
    return d


# ESPN's statYardage is not always what the offence gained (B381): on an interception it is the return, and on an
# incompletion with a penalty it is the penalty (UConn at Virginia, Sep 16 2017: "Personal Foul (11131 Yards)").
MAX_GAIN = 99                   # no play from scrimmage gains more than the field
MAX_RETURN = 100                # nor does any other play: a return out of the end zone counts from the goal line (B486:
                                # a 2018 penalty at -5,114 yards, three kickoffs at 110 to 130)
# On a fumble it is the recovering man's return (B382). The play text says what the man with the ball gained first:
# "run for 4 yds to the HOM 40 B Two fumbled", "rush left for 3 yards loss ... fumbled by", "sacked for loss of 7 yards".
# Of the 2026 runs where the two differ and the box score settles it, the box has the text's number on 88 of 91 lost
# fumbles and 70 of 73 kept ones.
_GAINED = re.compile(r"\b(?:rush|run|scrambles?|pass|sacked)\b.*?\bfor (?:an? )?(?:(no gain)|(loss of )?(-?\d+) ?(?:yards?|yds?)\b ?(loss)?)", re.I)
TEXT_FROM = 2014                # before it ESPN's number already was the ball carrier's: 99.7% equal to the text's
SACK_TEXT_ZERO = [2021]         # "sacked by Matt Myers for 0 yards to the Buff 13" on 3 sacks in 10 that lost 6 yards on
                                # average: the loss is read from the next snap's spot, and left out where there is none
SACK_ZERO_SHARE = 0.08          # sacks that lost nothing: 0.4% to 1.5% of a season's, once read as above
PAST_GOAL_SHARE = 0.002         # plays that gain more than the field they had, by a yard or more: ESPN's wrong start
                                # spots. 0.06% at most in any season 2009-2026; more than this means a feed changed


def own_gain(text):
    """What the man with the ball gained before the fumble, from the play text, or NaN when it does not say."""
    t = str(text or "").split("(Original Play", 1)[0]
    i = t.lower().find("fumble")
    m = _GAINED.search(t if i < 0 else t[:i])
    if not m:
        return np.nan
    if m.group(1):
        return 0.0
    v = float(m.group(3))
    return -abs(v) if m.group(2) or m.group(4) else v


def gains(d):
    """d.yards as the yards the offence gained on the play. ESPN's own number stays in `stat_yards` (on an
    interception or a fumble, often the return). Needs cat, the text and the raw flags; finish() calls it for both routes."""
    d["stat_yards"] = pd.to_numeric(d.yards, errors="coerce")
    y = d.stat_yards.astype(float).copy()
    sc = d.cat.isin(["rush", "pass"])
    low = d.text.fillna("").str.lower().str.split("(original play", n=1, regex=False).str[0]
    fum = (sc & (d.f_fum | d.f_fum_lost) & ~d.f_int).to_numpy()
    if fum.any():
        said = pd.Series([own_gain(t) for t in d.text[fum]], index=d.index[fum], dtype=float)
        # no number in the text: before 2014 ESPN's stands, unless it is a sack; after, it may be the return
        old = (d.season < TEXT_FROM) & ~d.f_sack & (d.stat_yards <= d.ytg)
        y[fum] = said.where(said.notna(), y[fum].where(old[fum]))
    # a sack: the text's number. ESPN's own is 0 on every sack of 2009-2012, and since 2025 half the loss when two men
    # share it. Of 466 such 2026 sacks where the next snap shows the spot, 441 fit the text and none ESPN's number.
    sk = (sc & (d.cat == "pass") & d.f_sack & ~d.f_int).to_numpy()
    if sk.any():
        said = pd.Series([own_gain(t) for t in d.text[sk]], index=d.index[sk], dtype=float)
        lost = said.where(said.notna(), y[sk])
        blank = (said == 0) & d.season[sk].isin(SACK_TEXT_ZERO)
        g = d.groupby("game_id", sort=False)
        nxt = pd.DataFrame({k: g[k].shift(-1) for k in ("off", "down", "ytg")})[sk]
        seen = (nxt.off == d.off[sk]) & (nxt.down == d.down[sk] + 1) & ~d.f_fum[sk] & ~d.f_pen_noplay[sk] & (nxt.ytg >= d.ytg[sk])
        y[sk] = lost.where(~blank, (d.ytg[sk] - nxt.ytg).where(seen))
    y[sc & d.f_int] = 0.0
    y[sc & (d.cat == "pass") & ~d.f_comp & ~d.f_sack & low.str.contains(r"\bincomplete\b|\bintercepted\b", regex=True)] = 0.0
    y[sc & (y.abs() > MAX_GAIN)] = np.nan           # not a gain, and nothing says what it was: left out
    y[~sc & (y.abs() > MAX_RETURN)] = np.nan        # B486: the same for a kick, a return or a penalty
    d["yards"] = y
    return d


def check_gains(d, season):
    """The gate on gains: a turnover or an incompletion gains nothing, and plays do not gain more than the field
    they had. Stops the build (nothing is published) when ESPN's yardage has changed its meaning."""
    s = d[d.cat.isin(["rush", "pass"]) & ~d.f_pen_noplay]
    bad = int((s.f_int & (s.yards != 0)).sum()) + int((s.yards.abs() > MAX_GAIN).sum())
    if bad:
        raise SystemExit(f"{season}: {bad} plays credit the offence with an interception's return or an impossible gain")
    long = int((d.yards.abs() > MAX_RETURN).sum())
    if long:
        raise SystemExit(f"{season}: {long} plays go further than the field is long (B486)")
    sk = s[(s.cat == "pass") & s.f_sack & ~s.f_int]
    none = int((sk.yards == 0).sum())
    if none > max(10, SACK_ZERO_SHARE * len(sk)):
        raise SystemExit(f"{season}: {none} of {len(sk)} sacks lost no yards: the loss is missing")
    past = int((s.yards > s.ytg + 1).sum())
    if past > max(10, PAST_GOAL_SHARE * len(s)):
        raise SystemExit(f"{season}: {past} of {len(s)} plays gain more than the field they had")
    return past


# ---------------------------------------------------------------- plays ESPN lists twice (B383)
SAME_PLAY = ["game_id", "period", "secs_half", "off", "down", "dist", "ytg", "ptype", "yards", "text"]
SAME_SNAP = ["game_id", "period", "off", "down", "dist", "ytg", "cat"]
TWICE_SECS = 60                 # the second listing of a snap carries a clock within a minute of the first
OVER_BOX = 5                    # a team is "over its box score" from 5 plays up
OVER_BOX_SHARE = 0.03           # the most team-games of a season that may still be (2021 is the worst: 2.0%)


def box_plays(tb):
    """(game, team) -> rushing attempts plus throws in the team box score (college counts a sack as a rush)."""
    if tb is None or not len(tb) or "rushingAttempts" not in tb.columns or "completionAttempts" not in tb.columns:
        return pd.Series(dtype=float)
    t = pd.DataFrame({"game_id": pd.to_numeric(tb.game_id), "off": pd.to_numeric(tb.team_id).astype(float),
                      "n": pd.to_numeric(tb.rushingAttempts, errors="coerce")
                      + pd.to_numeric(tb.completionAttempts.astype(str).str.extract(r"[-/](\d+)")[0], errors="coerce")})
    s = t.drop_duplicates(["game_id", "off"]).set_index(["game_id", "off"]).n
    return s[s >= 25]           # a box with nothing in it (Army-Navy 2025) says nothing


def over_box(d, box):
    """(game, team) -> how many more snaps the plays hold than the box score."""
    s = d[d.cat.isin(["rush", "pass"]) & ~d.f_pen_noplay]
    n = s.groupby(["game_id", "off"]).size()
    return (n - box.reindex(n.index)).dropna()


def drop_repeats(d, tb=None):
    """Each play once. ESPN re-issues plays under new ids, sometimes a whole drive or game.
    1. The same play word for word (SAME_PLAY) is one play, wherever it sits in the game.
    2. Some games were logged by two crews: the same snap again, worded another way, the clock a few seconds off.
       One fact is not enough there (a down is sometimes replayed), so it also takes a team at least OVER_BOX plays
       over its box score, and no more go than it is over.
    The copy that names the most men is kept."""
    named = d[[c for c in ("passer", "rusher", "receiver", "sack1", "int_by", "tk1", "tk2", "pdef1", "kicker", "punter") if c in d.columns]]
    order = pd.DataFrame({"i": np.arange(len(d)), "who": -named.notna().sum(axis=1).to_numpy(), "long": -d.text.fillna("").str.len().to_numpy()}, index=d.index)
    real = (d.cat != "skip") & (d.text.fillna("") != "")
    best = order[real].sort_values(["who", "i"]).index
    gone = set(best[d.loc[best].duplicated(SAME_PLAY, keep="first")])
    box = box_plays(tb)
    if len(box):
        k = d.drop(index=list(gone))
        over = over_box(k, box)
        over = over[over >= OVER_BOX]
        kick = k.cat.isin(["punt", "fg", "kickoff"]) & k.game_id.isin(set(over.index.get_level_values(0)))
        snap = k.cat.isin(["rush", "pass"]) & ~k.f_pen_noplay & pd.Series(pd.MultiIndex.from_frame(k[["game_id", "off"]]).isin(over.index), index=k.index)
        s = k[(kick | snap) & (k.down >= 1) & k.ytg.notna() & k.secs_half.notna()]
        s = s.assign(gain=s.yards.where(s.cat.isin(["rush", "pass"]), 0.0).fillna(-999.0)).join(order).sort_values(["who", "long", "i"])
        left = over.to_dict()
        for _, x in s.groupby(SAME_SNAP + ["gain"], sort=True):
            kept = []
            for r in x.itertuples():
                key = (r.game_id, r.off)
                if any(abs(r.secs_half - c) <= TWICE_SECS for c in kept) and (r.cat not in ("rush", "pass") or left.get(key, 0) > 0):
                    gone.add(r.Index)
                    if r.cat in ("rush", "pass"):
                        left[key] -= 1
                else:
                    kept.append(r.secs_half)
    return d.drop(index=list(gone)).reset_index(drop=True) if gone else d


def check_counts(d, tb, season):
    """The gate on repeats: names every team still over its box score, and stops the build when they are many."""
    box = box_plays(tb)
    if not len(box):
        return []
    over = over_box(d, box)
    bad = over[over >= OVER_BOX].sort_values(ascending=False)
    if len(bad):
        print(f"{season}: {len(bad)} of {len(over)} team-games hold {OVER_BOX}+ plays more than the box score: "
              + ", ".join(f"{int(g)}/{int(t)} +{int(v)}" for (g, t), v in bad.items()), flush=True)
    if len(bad) > max(4, OVER_BOX_SHARE * len(over)):
        raise SystemExit(f"{season}: {len(bad)} of {len(over)} team-games run past their box score: plays are listed twice")
    return bad


# ---------------------------------------------------------------- two-point tries ESPN lists as plays (B554)
def tries(d):
    """A run or a pass on 1st and 10 from the 3 is a two-point try: a real first down there is first and goal, 3 to go.
    ESPN gave 88 of them an ordinary type in 2021-2025, and 33 good ones as catches of -62 yards (the spot of the kickoff
    after). A touchdown type is left alone: a try is never one."""
    return (d.down == 1) & (d.dist >= 10) & (d.ytg == 3) & ~d.ptype.isin(OFF_TD | DEF_TD)


def check_tries(d, season):
    """The gate on tries: hardly any first and 10 inside the 10 is left among the plays from scrimmage."""
    s = d[d.cat.isin(["rush", "pass"])]
    left = int(((s.down == 1) & (s.dist >= 10) & (s.ytg == 3) & ~s.ptype.isin(OFF_TD | DEF_TD)).sum())
    if left:
        raise SystemExit(f"{season}: {left} two-point tries are counted as plays from scrimmage")


# ---------------------------------------------------------------- plays with no man on them (B552, B553)
# ESPN leaves the passer or the rusher off some plays, or puts its own negative "team" id there. The box score knows the
# man. A play its text gives to "TEAM" is the team's, in the box score too, and stays so.
_TEAM_PLAY = re.compile(r"^\s*(?:\(\d+:\d+\)\s*)?TEAM\b", re.I)          # "Team pass incomplete." to 2012
_RUNNER = re.compile(r"^\s*(?!run\b|rush\b|scramble\b)(\S.*?)\s+(?:run|rush|scramble)\b", re.I)
# a touchdown's text starts with the catch: "Bru McCoy 32 Yd pass from Hendon Hooker (Chase McGrath Kick)"
_PASSER = re.compile(r"\bpass from\s+(?P<td>[^(,]+?)\s*(?:\(|,|$)|^\s*(?!pass\b|sacked\b)(?!.*\bpass from\b)(\S.*?)\s+(?:pass|sacked)\b", re.I)


def name_key(n):
    n = re.sub(r"[^a-z ]", "", str(n or "").lower().replace("-", " "))
    return " ".join(w for w in n.split() if w not in ("jr", "sr", "ii", "iii", "iv", "v"))


def surname(n):
    return (name_key(str(n or "").replace(".", " ")).split() or [""])[-1]


# What the text puts between the man and "pass" or "run": the route to 2012 ("Daryll Clark slant pass"), the yards since.
_ROUTE = {"deep", "slant", "post", "in", "out", "flag", "swing", "shovel", "sideline", "screen", "flea", "flicker", "yd", "yard", "yards"}


def text_key(n):
    w = name_key(str(n or "").replace(".", " ")).split()        # "M.McIvor"
    while len(w) > 2 and w[-1] in _ROUTE:
        w.pop()
    return " ".join(w)


def who_is(key, men, near=True):
    """The one man of men ({pid: name key}) a name in the text means, or None. The text and the box spell some men two ways:
    "Jeff Vancamp" and "Jeff Van Camp", "Raymond Maples" and "Raymond Johnson Maples", "J. Gibbs", "Cameron Higins". The first
    way of reading it that fits anybody has to fit one man only."""
    w = (key or "").split()
    if len(w) < 2:
        return None
    ways = [lambda k: k == key, lambda k: k.replace(" ", "") == key.replace(" ", ""),
            lambda k: k.split()[0] == w[0] and k.split()[-1] == w[-1] and 2 in (len(w), len(k.split()))]    # not Sam E. for Sam B.
    if near:
        ways += [lambda k: k.split()[-1] == w[-1] and k[0] == w[0][0] and 1 in (len(w[0]), len(k.split()[0])),
                 lambda k: k.split()[0] == w[0] and SequenceMatcher(None, k, key).ratio() >= 0.9]
    for same in ways:
        fit = [p for p, k in men.items() if k and same(k)]
        if fit:
            return fit[0] if len(fit) == 1 else None
    return None


def box_men(pb, season):
    """(passers, rushers) of the player box: game_id, off, pid, name key, attempts. No placeholders."""
    out = []
    for cat, col in (("passing", "completions/passingAttempts"), ("rushing", "rushingAttempts")):
        if pb is None or not len(pb) or col not in pb.columns:
            out.append(pd.DataFrame(columns=["game_id", "off", "pid", "key", "last", "n"]))
            continue
        b = same_player.box(pb[pb.category == cat], season)
        n = pd.to_numeric(b[col], errors="coerce").fillna(pd.to_numeric(b[col].astype(str).str.extract(r"[/-](\d+)\s*$")[0], errors="coerce"))
        m = pd.DataFrame({"game_id": pd.to_numeric(b.game_id), "off": pd.to_numeric(b.team_id).astype(float),
                          "pid": pd.to_numeric(b.athlete_id, errors="coerce"), "key": b.athlete_name.map(name_key), "last": b.athlete_name.map(surname), "n": pd.to_numeric(n, errors="coerce")})
        out.append(m[(m.pid > 0) & (m.n > 0)].drop_duplicates(["game_id", "off", "pid"]))
    return out


SLACK = 2                       # ESPN's plays and box differ by a throw or two (TCU at Oklahoma 2023: 60 against 58)


def name_plays(d, pb):
    """Fills d.passer and d.rusher where ESPN has none, in place. First the man the text names, when the team's box score
    has one man of that name, or else, as some box scores are missing or short, when its box scores of the season do; then,
    for what is left, the one man whose box score has more than the plays give him, as
    long as his box score has room for all of them (SLACK more when he is the only man in it). Two men short, or a text
    that names somebody else: it stays unnamed."""
    if pb is None or not len(pb) or not len(d):
        return d
    qbs, rbs = box_men(pb, int(d.season.iloc[0]))
    live = ~d.f_pen_noplay
    team = d.text.fillna("").str.match(_TEAM_PLAY)
    for col, men, cat, pat in (("passer", qbs, "pass", _PASSER), ("rusher", rbs, "rush", _RUNNER)):
        d[col] = d[col].where(~(d[col] <= 0))
        need = (d.cat == cat) & d[col].isna() & ~team & (~d.f_kneel if cat == "rush" else True)
        if not need.any() or not len(men):
            continue
        ingame = {k: dict(zip(m.pid, m.key)) for k, m in men.groupby(["game_id", "off"])}
        inyear = {k: dict(zip(m.pid, m.key)) for k, m in pd.concat([qbs, rbs]).groupby("off")}
        last = {}                               # the surname the text gives, for the plays it does not settle
        for i in d.index[need]:
            m = pat.search(str(d.text[i] or ""))
            if m:
                key = text_key(next(g for g in m.groups() if g))
                last[i] = surname(key)
                pid = who_is(key, ingame.get((d.game_id[i], d.off[i]), {})) or who_is(key, inyear.get(d.off[i], {}), near=False)
                if pid:
                    d.at[i, col] = pid
        # what the plays give each man already, counted as the box counts it: throws without sacks, runs with them
        if cat == "pass":
            got = d[(d.cat == "pass") & ~d.f_sack & live & d.passer.notna()].groupby(["game_id", "off", "passer"]).size()
        else:
            r = d[(d.cat == "rush") & live & d.rusher.notna()][["game_id", "off", "rusher"]]
            k = d[(d.cat == "pass") & d.f_sack & live & d.passer.notna()][["game_id", "off", "passer"]].rename(columns={"passer": "rusher"})
            got = pd.concat([r, k]).groupby(["game_id", "off", "rusher"]).size()
        idx = pd.MultiIndex.from_frame(men[["game_id", "off", "pid"]])
        short = pd.Series(men.n.to_numpy() - got.reindex(idx).fillna(0).to_numpy(), index=idx)
        short = short[short > 0]
        left = need & d[col].isna() & live
        for (g, t), rows in d[left].groupby(["game_id", "off"]):
            who = short[(short.index.get_level_values(0) == g) & (short.index.get_level_values(1) == t)]
            if len(who) != 1:
                continue
            pid, room = who.index[0][2], int(who.iloc[0])
            mine = men[(men.game_id == g) & (men.off == t)]
            his = mine["last"][mine.pid == pid].iloc[0]
            rows = rows[[last.get(i, his) == his for i in rows.index]]
            room += SLACK if len(mine) == 1 else 0
            counts = ~rows.f_sack if cat == "pass" else pd.Series(True, index=rows.index)
            if int(counts.sum()) <= room:       # more unnamed than he is short: some are another man's
                d.loc[rows.index, col] = pid
    return d


# Throws and runs of FBS games that name their man. Measured on every season with the box score alone, before the text adds
# its names: passers 99.2% (2009) to 100% (2026), rushers 97.8% in 2009-2012 and 98.4% to 99.8% since.
NAMED_SHARE = {"passer": 0.985, "rusher": 0.98}
NAMED_SHARE_OLD = {"passer": 0.985, "rusher": 0.975}      # to 2012


def check_names(d, pb, season):
    """The gate on names: prints the team-games still missing five or more, and stops the build when they are many."""
    if pb is None or not len(pb):
        return {}
    qbs, rbs = box_men(pb, season)
    out = {}
    for col, men, cat in (("passer", qbs, "pass"), ("rusher", rbs, "rush")):
        have = pd.MultiIndex.from_frame(men[["game_id", "off"]].drop_duplicates())
        x = d[(d.cat == cat) & ~d.f_kneel & ~d.f_pen_noplay & ~d.f_team]
        x = x[pd.MultiIndex.from_frame(x[["game_id", "off"]]).isin(have)]
        no = ~(x[col] > 0)
        out[col] = 1 - float(no.mean()) if len(x) else 1.0
        bad = x[no].groupby(["game_id", "off"]).size()
        bad = bad[bad >= 5].sort_values(ascending=False)
        if len(bad):
            print(f"{season}: {len(bad)} team-games with 5+ plays and no {col}: " + ", ".join(f"{int(g)}/{int(t)} {n}" for (g, t), n in bad.items()), flush=True)
        if out[col] < (NAMED_SHARE if season > 2012 else NAMED_SHARE_OLD)[col]:
            raise SystemExit(f"{season}: only {out[col]:.1%} of plays name their {col}")
    return out


def finish(d, tb=None, pb=None):
    """Category, text flags, points and next score. Shared by the release route (build_plays)
    and the ESPN route (espn_feed), so the two cannot drift apart. tb, pb: the season's team and player box scores."""
    d = d.reset_index(drop=True)
    # ---- play category ------------------------------------------------------
    t = d.ptype
    cat = np.full(len(d), "other", dtype=object)
    cat[t.isin(SKIP_TYPES).to_numpy()] = "skip"
    cat[t.isin(KICK_TYPES).to_numpy()] = "kickoff"
    cat[t.isin(PUNT_TYPES).to_numpy()] = "punt"
    cat[t.isin(FG_TYPES).to_numpy()] = "fg"
    scrim = ~np.isin(cat, ["skip", "kickoff", "punt", "fg"])
    cat[scrim & d.f_rush.to_numpy()] = "rush"
    cat[scrim & d.f_pass.to_numpy()] = "pass"          # dropbacks: attempts + sacks
    cat[(t == "Penalty").to_numpy() & scrim] = "penalty"
    cat[np.isin(cat, ["rush", "pass"]) & tries(d).to_numpy()] = "skip"
    d["cat"] = cat
    if len(d):
        same_player.plays(d, int(d.season.iloc[0]))
    d = drop_repeats(gains(d), tb)
    t = d.ptype
    txt = d.text.fillna("").str.lower()
    d["f_spike"] = txt.str.contains("spike", regex=False) & (d.cat == "pass")
    d["f_kneel"] = d.f_kneel | (txt.str.contains("kneel", regex=False) & (d.cat == "rush"))
    d["f_scramble"] = txt.str.contains("scrambl", regex=False)
    d["f_team"] = d.text.fillna("").str.match(_TEAM_PLAY)
    name_plays(d, pb)
    d["hurry_txt"] = txt.str.contains("hurried by", regex=False) | txt.str.contains("qb hurry", regex=False)
    # pass depth and side as the stat crew wrote them ("pass complete deep left to ..."). The play text
    # carries them from 2025; before that both columns are empty, which is why completion % over
    # expected is "not tracked before 2025".
    dp = txt.str.extract(r"\b(short|deep)\b(?:\s+(left|middle|right))?")
    d["p_deep"] = np.where(d.cat == "pass", dp[0].map({"short": 0.0, "deep": 1.0}), np.nan)
    d["p_side"] = np.where(d.cat == "pass", dp[1].map({"left": 0.0, "middle": 1.0, "right": 2.0}), np.nan)
    d = d.drop(columns=["text"])

    # ---- who scored on the play (from the play type) ------------------------
    pts = np.zeros(len(d))           # points for the team with the ball (+) or against it (-)
    pts[t.isin(OFF_TD).to_numpy()] = 7
    pts[t.isin(DEF_TD).to_numpy()] = -7
    pts[t.isin(FG_GOOD).to_numpy()] = 3
    pts[t.isin(SAFETY).to_numpy()] = -2
    d["pts"] = pts

    # ---- next score in the half, relative to the team with the ball ---------
    # scan each game-half backwards carrying (scoring team, points)
    half = d.half.fillna(0).astype(int).to_numpy()
    half = np.where(d.period.fillna(0).to_numpy() >= 5, 3, half)    # overtime is its own block
    d["halfb"] = half
    gid = d.game_id.to_numpy()
    off = d.off.to_numpy()
    deff = d.deff.to_numpy()
    scorer = np.where(pts > 0, off, np.where(pts < 0, deff, np.nan))
    apts = np.abs(pts)
    nxt_team = np.full(len(d), np.nan)
    nxt_pts = np.zeros(len(d))
    cur_t, cur_p = np.nan, 0.0
    for i in range(len(d) - 1, -1, -1):
        if i == len(d) - 1 or gid[i] != gid[i + 1] or half[i] != half[i + 1]:
            cur_t, cur_p = np.nan, 0.0
        if apts[i] > 0:
            cur_t, cur_p = scorer[i], apts[i]
        nxt_team[i], nxt_pts[i] = cur_t, cur_p
    sign = np.where(np.isnan(nxt_team), 0, np.where(nxt_team == off, 1, -1))
    d["next_score"] = sign * nxt_pts        # one of 7, 3, 2, 0, -2, -3, -7 (+2 = safety for)

    keep_int = ["game_id", "play_id", "season", "week", "season_type", "period", "halfb"]
    for c in keep_int:
        d[c] = pd.to_numeric(d[c], errors="coerce").fillna(-1).astype("int64")
    return d


def main():
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    if what in ("games", "all"):
        build_games()
    if what in ("plays", "all"):
        seasons = [int(a) for a in sys.argv[2:]] or SEASONS
        for y in seasons:
            d = build_plays(y)
            vc = d.cat.value_counts().to_dict()
            print(y, len(d), d.game_id.nunique(), {k: vc.get(k, 0) for k in ("rush", "pass", "punt", "fg", "kickoff", "penalty", "other", "skip")},
                  "next_score", d.next_score.value_counts().round(0).to_dict(), flush=True)


if __name__ == "__main__":
    main()
