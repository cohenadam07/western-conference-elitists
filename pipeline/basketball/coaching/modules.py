"""
modules.py — from coach-team-seasons to coaches: career figures, the pools they are ranked in,
the style fingerprint and comps, the arrival effect, development against the aging curve, the
coaching tree's suggested mentors, the Leaders boards and the rule-written scouting report.

Every percentile here names its pool:
  season pool   coach-team-seasons of the same season with 41+ games (MIN_SEASON_GAMES)
  career pool   head coaches with 3+ seasons and 150+ games inside the stat's own window

A "how good" stat is graded; a "how much" stat is a tendency. Career values are games-weighted
means of season values, and a season with no value for a stat is left out of the mean (the
count of seasons covered is kept). Nothing is typed in: the fair-minutes line, the projection
from parts and the run-stopping baseline are all fitted here from the seasons' own data, and
each fit is written to the build notes with its sample and its out-of-sample score.
"""
import math
import os
import sys
from collections import defaultdict

import numpy as np

import config as CF

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from ordinal import ordinal  # noqa: E402  (pipeline/ordinal.py: "92nd", not "92th", B04)

AGING = None   # savant_config.AGING, set by build


def pct_rank(pairs):
    """{id: midrank percentile 1..99} for [(id, value)]; the page's own rule."""
    vals = sorted(v for _, v in pairs)
    n = len(vals)
    out = {}
    if n < 2:
        return out
    import bisect
    for i, v in pairs:
        lo = bisect.bisect_left(vals, v); hi = bisect.bisect_right(vals, v)
        p = 100.0 * (lo + 0.5 * (hi - lo)) / n
        out[i] = int(min(99, max(1, round(p))))
    return out


def _g(d, *path):
    for k in path:
        if d is None:
            return None
        d = d.get(k) if isinstance(d, dict) else None
    return d


def season_values(c, lg):
    """{stat key: (value, sample)} for one coach-team-season dict (cts.py), with league context lg."""
    v = {}
    R, M, I, RO, MV, U, NB = (c.get(k) for k in ("results", "management", "identity", "rotation", "mvi", "units", "nba"))
    g = R["g"] if R else 0
    if R:
        v["winpct"] = (R["pct"] * 100 if R["pct"] is not None else None, g)
        v["net"] = (R["net"], g); v["adj_net"] = (R["adj_net"], g)
        v["close_pct"] = (100.0 * R["close_w"] / R["close_g"] if R["close_g"] else None, R["close_g"])
    E = c.get("expect") or {}
    if E.get("w_talent") is not None:
        v["w_talent"] = (E["w_talent"], g)
    if E.get("w_market") is not None:
        v["w_market"] = (E["w_market"], g)
    if E.get("w_spread") is not None:
        v["w_spread"] = (E["w_spread"], E.get("spread_g") or 0)
    sp = _g(c, "splits", "market_n") or {}
    if sp.get("cover") is not None:
        v["ats"] = (100.0 * sp["cover"], sp["games"])
    if RO and RO.get("games") is not None:      # a Rotation Map, not a stray number (see pass_two, Dec 2026)
        sc = RO.get("off_script")
        v["stability"] = (100.0 * (1 - sc) if sc is not None else None, RO["games"])
        v["chosen_dev"] = (100.0 * RO["by_cause"]["choice"] if RO["by_cause"].get("choice") is not None else None, RO["games"])
        v["after_loss"] = (100.0 * (RO["after_loss"] - RO["after_win"]) if RO.get("after_loss") is not None and RO.get("after_win") is not None else None, RO["games"])
        v["hot_hand"] = (RO["hot"]["extra_q4"], RO["hot"]["n"])
        sh = RO["shape"]
        v["depth10"] = (sh["depth10"], RO["games"]); v["top5share"] = (100.0 * sh["top5"], RO["games"]); v["starters_min"] = (sh["starters_min"], RO["games"])
        v["spell"] = (sh["spell"], RO["games"]); v["first_sub"] = (sh["first_sub"] / 60.0 if sh.get("first_sub") is not None else None, RO["games"]); v["all_bench"] = (sh["all_bench"], RO["games"])
        cl = RO["closing"]
        v["closes_best"] = (cl.get("gap"), cl.get("gap_n") or 0)
        v["closes_near"] = (100.0 * cl.get("near", 0) / cl["gap_n"] if cl.get("gap_n") else None, cl.get("gap_n") or 0)
        v["sit_q1"] = (RO["sits"]["q1_2"][0] / 60.0 if RO["sits"]["q1_2"][0] is not None else None, RO["sits"]["q1_2"][1])
        if RO.get("overplay") is not None:
            v["overplay"] = (RO["overplay"], RO["games"])
        if RO.get("left_table") is not None:
            v["left_table"] = (RO["left_table"], RO["games"])
    if MV:
        v["youth_share"] = (100.0 * MV["young_min_share"], g); v["rookie_share"] = (100.0 * MV["rookie_min_share"], g)
    if U and U.get("stagger", {}).get("2"):
        v["stagger2"] = (100.0 * U["stagger"]["2"]["apart"], g)
    # the games the play-by-play covers: what management and identity are computed over (cts.covered), so
    # their weight in a career (Dec 2026; before, a 2002-03 season weighed in at 82 games for 51 counted)
    gp = (I or {}).get("games", g)
    g_all = g
    if M:
        g = gp
        tg = M.get("to_games", g)       # the games whose timeouts ESPN logged (B280)
        v["to_g"] = (M["to_g"], tg); v["to_run"] = (100.0 * M["to_run_share"] if M["to_run_share"] is not None else None, int(round((M["to_g"] or 0) * tg)))
        v["unused"] = (M["unused_close"], M["close_finishes"])
        v["ato"] = (M["ato_own"], M["ato_own_n"]); v["ato_vs"] = (M["ato_own"] - M["hc_ppp"] if M["ato_own"] is not None and M["hc_ppp"] is not None else None, M["ato_own_n"])
        v["ato_late"] = (M["ato_late"], M["ato_late_n"]); v["ato_d"] = (M["ato_opp"], M["ato_opp_n"])
        v["halftime"] = (M["halftime"] - (lg.get("halftime") or 0.0) if M["halftime"] is not None else None, g)
        # run stopping against the league's matched no-timeout figure
        num = den = 0.0; n = 0
        for size, r in M["runs"].items():
            base = _g(lg, "runs", size)
            if r["to_n"] and r["to_ppp"] is not None and base is not None:
                w = r["to_n"]
                num += w * (r["to_ppp"] - base); den += w; n += r["to_n"]
        v["run_stop"] = (num / den if den else None, n)
        ch = M["challenges"]
        if ch.get("n"):
            v["ch_g"] = (M["ch_g"], g); v["ch_success"] = (100.0 * M["ch_success"] if M["ch_success"] is not None else None, ch["n"]); v["ch_q4"] = (100.0 * ch.get("q4", 0) / ch["n"], ch["n"])
        v["foul_up3"] = (100.0 * M["foul_up3"] if M["foul_up3"] is not None else None, M["foul_up3_n"])
        v["two41"] = (M["two41_g"], g); v["eoq"] = (M["eoq_ppp"], M["eoq_n"]); v["chase"] = (100.0 * M["chase"] if M["chase"] is not None else None, M["chase_n"])
        v["adv_to"] = (M["adv_to"] / tg if tg and M["adv_to"] is not None else None, tg); v["clutch_net"] = (M["clutch_net"], M["clutch_poss"])
        g = g_all
    if I:
        g = gp
        v["pace"] = (I["pace"], g); v["sec_poss"] = (I["sec_poss"], g); v["early"] = (100.0 * I["early_share"] if I["early_share"] is not None else None, g)
        v["trans"] = (100.0 * I["trans_share"] if I["trans_share"] is not None else None, g); v["fg3r"] = (100.0 * I["fg3r"] if I["fg3r"] is not None else None, g)
        d = I["diet"]
        v["rim"] = (100.0 * d["ra"][0] if d.get("ra") and d["ra"][0] is not None else None, g); v["mid"] = (100.0 * d["mid"][0] if d.get("mid") and d["mid"][0] is not None else None, g)
        c3, ab3 = (d.get("c3") or [0])[0] or 0, (d.get("ab3") or [0])[0] or 0
        v["c3"] = (100.0 * c3 / (c3 + ab3) if (c3 + ab3) else None, g)
        v["ftr"] = (100.0 * I["ftr"] if I["ftr"] is not None else None, g); v["ast_pct"] = (100.0 * I["ast_pct"] if I["ast_pct"] is not None else None, g)
        v["tov_pct"] = (I["tov_pct"], g); v["orb_pct"] = (100.0 * I["orb_pct"] if I["orb_pct"] is not None else None, g); v["ortg"] = (I["ortg"], g); v["drtg"] = (I["drtg"], g)
        od = I["o_diet"]
        v["o_fg3r"] = (100.0 * I["o_fg3r"] if I["o_fg3r"] is not None else None, g); v["o_rim"] = (100.0 * od["ra"][0] if od.get("ra") and od["ra"][0] is not None else None, g)
        v["o_mid"] = (100.0 * od["mid"][0] if od.get("mid") and od["mid"][0] is not None else None, g); v["o_ftr"] = (100.0 * I["o_ftr"] if I["o_ftr"] is not None else None, g)
        v["o_tov"] = (I["o_tov_pct"], g); v["stl100"] = (I["stl100"], g); v["drb_pct"] = (100.0 * I["drb_pct"] if I["drb_pct"] is not None else None, g)
        v["o_trans"] = (100.0 * I["o_trans_share"] if I["o_trans_share"] is not None else None, g); v["pf100"] = (I["pf100"], g); v["o_efg"] = (100.0 * I["o_efg"] if I["o_efg"] is not None else None, g)
        g = g_all
    elif NB and NB.get("stats"):
        s = NB["stats"]
        v["pace"] = (s["pace"], g); v["fg3r"] = (100.0 * s["fg3r"], g); v["ftr"] = (100.0 * s["ftr"] if s["ftr"] is not None else None, g); v["ast_pct"] = (100.0 * s["ast_pct"] if s["ast_pct"] is not None else None, g)
        v["tov_pct"] = (100.0 * s["tov"] if s["tov"] is not None else None, g); v["orb_pct"] = (100.0 * s["orb"] if s["orb"] is not None else None, g); v["ortg"] = (s["ortg"], g); v["drtg"] = (s["drtg"], g)
        v["o_fg3r"] = (100.0 * s["o_fg3r"], g); v["o_ftr"] = (100.0 * s["o_ftr"] if s["o_ftr"] is not None else None, g); v["o_tov"] = (100.0 * s["o_tov"] if s["o_tov"] is not None else None, g)
        v["drb_pct"] = (100.0 * (1 - s["o_orb"]) if s["o_orb"] is not None else None, g); v["o_efg"] = (100.0 * s["o_efg"] if s["o_efg"] is not None else None, g)
        v["pf100"] = (100.0 * s["pf"] / s["poss"] if s.get("pf") and s.get("poss") else None, g)
    if NB:
        t, h = NB.get("tracking") or {}, NB.get("hustle") or {}
        if t:
            v["passes"] = (t["passes100"], g); v["sec_touch"] = (t["sec_per_touch"], g); v["drives"] = (t["drives100"], g); v["pullup"] = (100.0 * t["pullup_share"] if t["pullup_share"] is not None else None, g)
            v["hub"] = (sum(x for x in (t["elbow100"], t["post100"], t["paint100"]) if x is not None) if any(x is not None for x in (t["elbow100"], t["post100"], t["paint100"])) else None, g)
        if h:
            v["screen_ast"] = (h["screen_ast100"], g); v["off_box"] = (h["off_box100"], g); v["defl"] = (h["defl100"], g); v["charges"] = (h["charges100"], g)
        sw = NB.get("switches") or {}
        if sw.get("switch100") is not None:
            v["switch100"] = (sw["switch100"], sw.get("games") or 0)
    D = c.get("development") or {}
    if D.get("aging") is not None:
        v["aging"] = (D["aging"], int(D["aging_w"])); v["aging_young"] = (D["aging_young"], int(D["aging_young_w"] or 0))
    S = c.get("splits") or {}
    net_all = R["net"] if R else None
    def gap(split, bucket, base=None):
        b = (S.get(split) or {}).get(bucket)
        if not b or b.get("net") is None:
            return (None, 0)
        ref = net_all if base is None else ((S.get(split) or {}).get(base) or {}).get("net")
        return ((b["net"] - ref) if ref is not None else None, b["g"])
    v["gap_top10"] = gap("opp_tier", "top10"); v["gap_b2b"] = gap("rest", "b2b"); v["gap_road"] = gap("home", "away", "home"); v["gap_missing"] = gap("missing", "5+", "none")
    tr = (S.get("half") or {}).get("trailing")
    v["gap_trail"] = (c.get("trail_second_half"), tr["g"] if tr else 0)
    tc = S.get("tempo") or {}
    v["tempo_ctl"] = (100.0 * tc["toward_own"] if tc.get("toward_own") is not None else None, tc.get("n") or 0)
    mk = S.get("market") or {}
    v["gap_fav"] = (c.get("fav_vs_dog"), min((mk.get("favoured") or {}).get("g", 0), (mk.get("underdog") or {}).get("g", 0)))
    return {k: (round(a, 4) if isinstance(a, float) else a, b) for k, (a, b) in v.items() if a is not None and not (isinstance(a, float) and math.isnan(a))}


def league_context(all_cts):
    """What the season's coaches did on average, for the stats compared against the league."""
    out = {}
    hs = [c["management"]["halftime"] for c in all_cts if c.get("management") and c["management"]["halftime"] is not None]
    out["halftime"] = sum(hs) / len(hs) if hs else 0.0
    runs = defaultdict(lambda: [0.0, 0])
    for c in all_cts:
        for size, r in (c.get("management") or {}).get("runs", {}).items():
            if r["no_n"] and r["no_ppp"] is not None:
                runs[size][0] += r["no_ppp"] * r["no_n"]; runs[size][1] += r["no_n"]
    out["runs"] = {k: v[0] / v[1] for k, v in runs.items() if v[1]}
    return out


def season_percentiles(cts_values, games, pools=None, min_games=None, live=False):
    """{(team, coach): {key: pct}} among coach-team-seasons with enough games. If `pools` is a dict,
    it receives {key: pool size} for the season. live=True is the season in progress ranked
    provisionally: a man needs a quarter of the stat's settle sample, not all of it."""
    by_key = defaultdict(list)
    need = CF.MIN_SEASON_GAMES if min_games is None else min_games
    for k, vals in cts_values.items():
        if games.get(k, 0) < need:
            continue
        for key, (val, n) in vals.items():
            s = CF.BY_KEY.get(key)
            if not s or val is None or n < (max(1, s["thr"] // 4) if live else s["thr"]):
                continue
            by_key[key].append((k, -val if s["lower"] else val))
    out = defaultdict(dict)
    for key, pairs in by_key.items():
        if pools is not None:
            pools[key] = len(pairs)
        for k, p in pct_rank(pairs).items():
            out[k][key] = p
    return out


# Read from the NBA's team tables, which cannot be split between two men who coached one season (B288): the tracking,
# hustle and matchup rows always, the box-score rows where there is no play-by-play (nearly all before 2002-03)
TEAM_TABLE = ("passes", "sec_touch", "drives", "pullup", "hub", "screen_ast", "off_box", "defl", "charges", "switch100")
TEAM_TABLE_NO_PBP = ("pace", "fg3r", "ftr", "ast_pct", "tov_pct", "orb_pct", "ortg", "drtg", "o_fg3r", "o_ftr", "o_tov", "drb_pct", "o_efg", "pf100")


def whole_team(c, vals, shared):
    """The stats on his season row that are the team's whole season, not his part of it. c: his coach-team-season,
    vals: its season_values, shared: another man coached some of that season's games."""
    if not shared:
        return []
    return [k for k in TEAM_TABLE + (() if c.get("identity") else TEAM_TABLE_NO_PBP) if k in vals]


# w_spread and ats are weighted by their lined games, so a career's sample is the games with a line, which the
# B22 line-share rule and the card's "82 games with a line" read (second review of wave 3: they summed games)
EVENT_WEIGHTED = ("w_spread", "ats", "hot_hand", "closes_best", "sit_q1", "ato", "ato_vs", "ato_late", "ato_d", "run_stop", "ch_success", "ch_q4", "foul_up3",
                  "eoq", "chase", "clutch_net", "aging", "aging_young", "to_run", "unused",
                  # B275: counted over some of his games (close ones, runs, back-to-backs), and weighted by all of them, so a
                  # career close-game win % was not his close wins over his close games
                  "close_pct", "closes_near", "run_answer", "late_swaps", "gap_top10", "gap_b2b", "gap_road", "gap_missing", "gap_trail", "gap_fav",
                  "to_g", "adv_to")        # B280: over the games whose timeouts are logged

# a season's value is a total, so a career's is the seasons' sum: the words say "added up", and the average of totals
# read JJ Redick +6.0 where his seasons add to +17.6 (B329). Percentiles rank the seasons and do not change.
SUMMED = ("w_spread",)


def career(coach_cts, values, first_of=None, weight=None):
    """Career values over a coach's coach-team-seasons: {key: (value, sample, seasons)}, weighted by games
    (by the events themselves for event stats), the sample in the same units; a SUMMED stat is added up.

    first_of(key): only seasons inside the stat's window count, so a value, its sample, its seasons and its
    percentile all cover the same seasons (wave 3 review, F3: Wins above talent read +92.7 over Popovich's 29
    seasons beside a percentile and a board over 2003-04 on). weight(k, key): a season's weight in the
    average other than its sample, or None. Tempo control is weighted by its Σx², which makes the career
    Σxy ÷ Σx² over his seasons, the figure the Splits tile and the connector give (F2: a games-weighted mean
    of season slopes read 41.7% for Mitch Johnson beside a pooled 36%)."""
    acc, total = defaultdict(lambda: [0.0, 0.0, set(), 0.0]), defaultdict(float)
    for (season, team, slug), vals in coach_cts:
        k = (season, team, slug)
        g = max(1, values.get(k, {}).get("winpct", (None, 0))[1])
        for key, (val, n) in values.get(k, {}).items():
            s = CF.BY_KEY.get(key)
            if not s or (first_of and season < first_of(key)):
                continue
            w = n if key in EVENT_WEIGHTED else g
            if w <= 0:
                continue
            aw = weight(k, key) if weight else None
            aw = w if aw is None else aw
            if aw <= 0:
                continue
            acc[key][0] += val * aw; acc[key][1] += aw; acc[key][2].add(season); acc[key][3] += w
            total[key] += val
    return {k: (round(total[k] if k in SUMMED else v[0] / v[1], 4), int(v[3]), len(v[2])) for k, v in acc.items() if v[1] > 0}


def champions(team_keys, results_of, last_of):
    """{(season, team): the coach-team-season key that coached the clinching game} for every team-season
    that won four playoff series. A series is counted once by its opponent across the team-season's keys,
    because a key's own rounds and won_last see only his games: Steve Kerr's 2016-17 key has two series
    (Mike Brown coached three rounds while he was out), and "won_last and rounds >= 4" took the 2017 title
    off Kerr's record (wave 3 review, F1). last_of(key): the date of the key's last game."""
    out = {}
    for ts, ks in team_keys.items():
        opp = defaultdict(lambda: [0, 0])
        for k in ks:
            for sr in results_of(k).get("series") or []:
                opp[sr["opp"]][0] += sr["w"]; opp[sr["opp"]][1] += sr["l"]
        if len(opp) >= 4 and all(w > l for w, l in opp.values()):
            out[ts] = max(ks, key=lambda k: (last_of(k) or "", k[2]))
    return out


def book_record(keys, results_of, acting_of, credited_in, pre, titles, live):
    """A coach's all-time record as the record books keep it (B02, B19, B23; F1 of the wave 3 review):
    Basketball-Reference's season rows (NBA and BAA) for the seasons before the game-level data, and the
    games from 1996-97 with an acting coach's games credited to the man he stood in for (registry.HC_FIXES:
    Luke Walton's 39-4 in 2015-16 is Steve Kerr's). Until the review the games went to whoever coached them:
    Kerr read 576-359 with 3 titles against the books' 605-356 and 4, and a one-night acting coach got a
    season (Kenny Atkinson 245-251 in 8, against 244-251 in 7). Since B27 (Dec 2026, option C) the registry
    keeps an acting stint's games the head coach of record's, so acting_of is None for every key, both lists
    are empty and this is his games; the rule stands for a registry.json written before it.

    keys: his coach-team-seasons in the data; acting_of(k): the coach the books credit for k, when k is an
    acting stint, else None; credited_in: the acting stints credited to him (registry tenures); pre: his
    rows before the data; titles: his titles in the data (champions() credited); live: the season in
    progress, or None once its Finals are over. -> the all_time dict, with the acting stints both ways."""
    own = [k for k in keys if not acting_of(k)]
    res = [results_of(k) for k in own]
    tot = lambda f: sum(r[f] or 0 for r in pre) + sum(R[f] for R in res) + sum(t[f] for t in credited_in)   # noqa: E731
    seasons = {r["season"] for r in pre} | {k[0] for k in own} | {t["season"] for t in credited_in}
    po = {r["season"] for r in pre if r["pg"]} | {k[0] for k, R in zip(own, res) if R["pg"]} | {t["season"] for t in credited_in if t["pg"]}
    out_ = []
    for k in keys:
        if acting_of(k):
            R = results_of(k)
            out_.append(dict(season=k[0], team=k[1], credited=acting_of(k), g=R["g"], w=R["w"], l=R["l"], pg=R["pg"], pw=R["pw"], pl=R["pl"]))
    return dict(g=tot("g"), w=tot("w"), l=tot("l"), pw=tot("pw"), pl=tot("pl"), seasons=len(seasons), finished=len({x for x in seasons if x != live}),
                first=min(seasons, default=None), last=max(seasons, default=None), po_seasons=len(po),
                titles=sum(1 for r in pre if (r["remarks"] or "").startswith(("NBA Champions", "BAA Champions"))) + titles,
                before=sorted({r["season"] for r in pre}), acting_out=out_,
                acting_in=[dict(season=t["season"], team=t["team"], acting=t["coach"], g=t["g"], w=t["w"], l=t["l"], pg=t["pg"], pw=t["pw"], pl=t["pl"]) for t in credited_in])


def playoff_seasons(keys, results_of, acting_of, credited_in, live, since):
    """(playoff seasons, finished seasons) since `since` as the books credit them (book_record's rule), for
    the playoff-rate board (B21). The season in progress is neither; once its Finals are over it is
    finished (F6 of the wave 3 review: the season was "in progress" from June to September)."""
    own = [k for k in keys if not acting_of(k)]
    done = {k[0] for k in own if k[0] != live and k[0] >= since} | {t["season"] for t in credited_in if t["season"] != live and t["season"] >= since}
    made = {k[0] for k in own if k[0] in done and results_of(k)["pg"]} | {t["season"] for t in credited_in if t["season"] in done and t["pg"]}
    return made, done


def place(pool_sorted, v):
    """Where v falls in a season's sorted pool: the midrank percentile 1..99 pct_rank gives a member,
    so a coach-team-season in the pool gets exactly its season percentile."""
    import bisect
    n = len(pool_sorted)
    lo = bisect.bisect_left(pool_sorted, v); hi = bisect.bisect_right(pool_sorted, v)
    return int(min(99, max(1, round(100.0 * (lo + 0.5 * (hi - lo)) / n))))


def season_placements(values, games_of, cur=None):
    """{(season, team, coach): {key: pct}}: every coach-team-season's value of each stat placed among
    that season's ranked coach-team-seasons (41+ games and the stat's settle sample, the pool the
    season pages use; the season in progress uses its provisional pool, 10+ games and a quarter of the
    settle sample). A short stint is placed against the same pool, so a coach fired in November still
    counts for the games he coached."""
    by_season = defaultdict(list)
    for k in values:
        by_season[k[0]].append(k)
    out = defaultdict(dict)
    for season, keys in by_season.items():
        # B109's rule, as build.py ranks the season: provisional to its end. Until Dec 2026 this one turned to the
        # 41-game pool as soon as a single coach got there, a pool of a few coaches in mid-January.
        live = season == cur
        need_g = CF.MIN_LIVE_GAMES if live else CF.MIN_SEASON_GAMES
        pools = defaultdict(list)
        for k in keys:
            if games_of[k] < need_g:
                continue
            for key, (val, n) in values[k].items():
                s = CF.BY_KEY.get(key)
                if s and val is not None and n >= (max(1, s["thr"] // 4) if live else s["thr"]):
                    pools[key].append(-val if s["lower"] else val)
        pools = {key: sorted(v) for key, v in pools.items() if len(v) >= 2}
        for k in keys:
            for key, (val, n) in values[k].items():
                s = CF.BY_KEY.get(key)
                if s and val is not None and n > 0 and key in pools:
                    out[k][key] = place(pools[key], -val if s["lower"] else val)
    return out


def career_season_mean(coach_keys, values, placements, games_of, first_of):
    """{key: (mean placement, seasons placed)}: each stat's season placements averaged over his
    coach-team-seasons inside the stat's window, weighted as career() weights the values (games; the
    events themselves for event stats). Unrounded, so the ranking in career_season_ranks does not make
    ties the averages don't have."""
    acc = defaultdict(lambda: [0.0, 0.0, set()])
    for k in coach_keys:
        g = games_of.get(k, 0)
        for key, p in placements.get(k, {}).items():
            if k[0] < first_of(key):
                continue
            n = values[k][key][1]
            w = n if key in EVENT_WEIGHTED else g
            if w > 0:
                acc[key][0] += p * w; acc[key][1] += w; acc[key][2].add(k[0])
    return {key: (a[0] / a[1], len(a[2])) for key, a in acc.items() if a[1] > 0}


def career_season_pct(coach_keys, values, placements, games_of, first_of):
    """{key: (average season percentile 1..99, seasons placed)}: career_season_mean rounded. The page
    shows it beside the career percentile ("avg"); it is not itself ranked against anyone."""
    return {key: (int(min(99, max(1, round(m)))), ns) for key, (m, ns) in career_season_mean(coach_keys, values, placements, games_of, first_of).items()}


def qualifies_for(key, cv, in_window, line_share):
    """May a coach be ranked on a career stat? cv: his career (value, sample, seasons) over the stat's window;
    in_window: 3+ seasons and 150+ games inside it (B18); line_share: the share of his games since 2015-16
    with a line. The sample must reach the stat's settle point, and a market stat needs half his games lined
    (B22, CF.MIN_LINE_SHARE)."""
    if not in_window or not cv or cv[1] < CF.BY_KEY[key]["thr"]:
        return False
    return key not in CF.MARKET_STATS or line_share >= CF.MIN_LINE_SHARE


def career_season_ranks(by_coach, values, placements, games_of, first_of, qualifies):
    """The career percentile (B01/B08, option A-prime, Dec 2026): ({slug: {key: pct}}, {slug: {key: avg}},
    {key: pool size}).

    Each season's value is first placed among that season's coaches (season_placements), so a
    league-wide trend (pace, threes, efficiency since 1996-97) is not read as a coach's style. Those
    placements are averaged over his seasons inside the stat's window (career_season_mean), and the
    averages are then ranked among the coaches who qualify for the stat, with the page's own midrank rule
    (pct_rank: ties share the middle of their places, 1..99). The pool is each stat's own: qualifies(slug,
    key) says whether a coach counts (build.py: 3+ seasons and 150+ games inside the stat's window, B18;
    the stat's settle sample over his career; for market stats, lines on half his games since 2015-16,
    B22). A coach who does not qualify is neither ranked nor in the pool.

    Ranking the averages, not showing them, is what keeps a percentile a percentile: an average of
    percentiles is pulled toward 50 (on the Dec 2026 build only 1.2% of career percentiles shown that way
    reached 90, each Leaders board's leader sat at 78th-95th, and the scouting report lost two lines in
    three). Ranked, about a tenth of them reach 90 again, a board's leader is 99th, and the result sits
    within a median of 3 points of the league-relative alternative (his value minus each season's league
    mean, averaged by games and ranked), an independent correction for the same trend."""
    pairs, avg = defaultdict(list), defaultdict(dict)
    for slug, keys in by_coach.items():
        for key, (m, _) in career_season_mean(keys, values, placements, games_of, first_of).items():
            if qualifies(slug, key):
                pairs[key].append((slug, m))
                avg[slug][key] = int(min(99, max(1, round(m))))
    pct = defaultdict(dict)
    pools = {}
    for key, ps in pairs.items():
        ranked = pct_rank(ps)
        if not ranked:
            continue
        pools[key] = len(ps)
        for slug, p in ranked.items():
            pct[slug][key] = p
    avg = {slug: {key: a for key, a in d.items() if key in pct.get(slug, {})} for slug, d in avg.items()}
    return pct, avg, pools


def early_reads(by_coach, values, placements, games_of, first_of, ranked):
    """{slug: {key: pct}}: where a coach who is not ranked on a career stat would land among the coaches who
    are. The same average season placement career_season_ranks ranks (career_season_mean), placed in the
    ranked coaches' averages with the page's midrank rule. He is not added to the pool, so nobody else's
    percentile, no board and no pool size moves. `ranked` is career_season_ranks' {slug: {key: pct}}.

    The page fills his bar with it, hatched and called an early read, from his first season on (Adam, Dec 21
    2026: the bars should fill as he goes, not wait for three seasons)."""
    means = {slug: career_season_mean(keys, values, placements, games_of, first_of) for slug, keys in by_coach.items()}
    pools = defaultdict(list)
    for slug, d in ranked.items():
        for key in d:
            pools[key].append(means[slug][key][0])
    pools = {key: sorted(xs) for key, xs in pools.items()}
    out = defaultdict(dict)
    for slug, m in means.items():
        for key, (avg, _) in m.items():
            if key in pools and key not in ranked.get(slug, {}):
                out[slug][key] = place(pools[key], avg)
    return out


def window_sample(coach_keys, games_of, first):
    """(seasons, games) a coach has inside a stat's window (B18: the 3-season, 150-game rule is read
    there, not over his whole record)."""
    ks = [k for k in coach_keys if k[0] >= first]
    return len({k[0] for k in ks}), sum(games_of.get(k, 0) for k in ks)


def career_percentiles(careers, eligible):
    """{slug: {key: pct}} among eligible coaches, per stat, requiring the stat's settle point. Raw career
    values ranked across coaches: kept for the record of what B01/B08 replaced (the build no longer
    ranks careers this way)."""
    by_key = defaultdict(list)
    for slug, cv in careers.items():
        if slug not in eligible:
            continue
        for key, (val, n, ns) in cv.items():
            s = CF.BY_KEY[key]
            if n < s["thr"]:
                continue
            by_key[key].append((slug, -val if s["lower"] else val))
    out = defaultdict(dict)
    pools = {}
    for key, pairs in by_key.items():
        pools[key] = len(pairs)
        for slug, p in pct_rank(pairs).items():
            out[slug][key] = p
    return out, pools


# ---------------------------------------------------------------- fingerprint and comps
def fingerprints(season_pcts, coach_cts, games):
    """Career fingerprint: games-weighted mean of season percentiles on the tendency tracks."""
    fp = {}
    for slug, keys in coach_cts.items():
        acc = defaultdict(lambda: [0.0, 0.0])
        for k in keys:
            g = games.get(k, 0)
            for t in CF.FINGERPRINT:
                p = season_pcts.get(k, {}).get(t)
                if p is not None:
                    acc[t][0] += p * g; acc[t][1] += g
        fp[slug] = {t: round(v[0] / v[1], 1) for t, v in acc.items() if v[1]}
    return fp


def comps(fp, eligible, k=5, min_tracks=10):
    """Nearest coaches on the fingerprint, with 'closer than X% of pairs'."""
    slugs = sorted(s for s in eligible if len(fp.get(s, {})) >= min_tracks)   # sorted: a set's order changes with the hash seed, and the pair key below assumes a < b
    dist = {}
    for i, a in enumerate(slugs):
        for b in slugs[i + 1:]:
            shared = [t for t in CF.FINGERPRINT if t in fp[a] and t in fp[b]]
            if len(shared) < min_tracks:
                continue
            d = math.sqrt(sum((fp[a][t] - fp[b][t]) ** 2 for t in shared) / len(shared))
            dist[(a, b)] = d
    alld = sorted(dist.values())
    import bisect
    def closer(d):
        return round(100.0 * (len(alld) - bisect.bisect_left(alld, d)) / len(alld), 1) if alld else None
    out = {}
    for a in slugs:
        rows = []
        for b in slugs:
            if a == b:
                continue
            d = dist.get((a, b) if a < b else (b, a))
            if d is not None:
                rows.append((d, b))
        rows.sort()
        out[a] = [[b, round(d, 1), closer(d)] for d, b in rows[:k]]
    return out, dist, closer


# ---------------------------------------------------------------- development
def aging_expected(age):
    if not AGING or age is None:
        return None
    lo, hi = AGING["fit"]
    a = min(hi, max(lo, age))
    c = AGING["impact"]["coef"]
    return sum(cc * a ** i for i, cc in enumerate(c))


def development(season, roster_minutes, archive_now, archive_prev, share=1.0):
    """For one coach-team-season: Σ w (Δ impact − expected) / Σ w over players with 500+ minutes both
    seasons, in the aging curve's own currency: the position-adjusted BPM percentile (archive.bpm_pct),
    the number savant_config.AGING was fitted on. roster_minutes: {pid: minutes under this coach}. share: his part of the
    team's games where the minutes are the team's whole season (before the play-by-play), so the sample is his: Bill
    Bertka's one game of the Lakers' 1998-99 carried all 10,739 of the team's minutes into his career (B288)."""
    num = den = 0.0; ny = dy = 0.0; rows = []
    for pid, mins in roster_minutes.items():
        a, b = archive_prev.get(pid), archive_now.get(pid)
        if not a or not b or a.get("bpm_pct") is None or b.get("bpm_pct") is None:
            continue
        if (a.get("min") or 0) < 500 or (b.get("min") or 0) < 500 or mins < 300:
            continue
        # a delta needs one pool: a man who changed labels is ranked last season in this season's
        prev = a["bpm_pct"] if a.get("pos") == b.get("pos") else (a.get("bpm_pct_in") or {}).get(b.get("pos"))
        if prev is None:
            continue
        age = b.get("age")
        whole = b.get("whole_age")                      # the curve was fitted on whole ages
        exp = aging_expected(whole)
        if exp is None:
            continue
        d = b["bpm_pct"] - prev
        w = min(a["min"], b["min"], mins * 1.0)
        num += w * (d - exp); den += w
        if whole <= 24:
            ny += w * (d - exp); dy += w
        rows.append([pid, round(age, 1) if age else None, round(prev, 1), round(b["bpm_pct"], 1), round(exp, 2), int(w)])
    rows.sort(key=lambda r: -(r[3] - r[2] - r[4]))
    return dict(aging=round(num / den, 3) if den else None, aging_w=den * share, aging_young=round(ny / dy, 3) if dy else None, aging_young_w=dy * share, players=rows[:12] + (rows[-4:] if len(rows) > 16 else []))


# ---------------------------------------------------------------- fair minutes and the projection from parts
def fair_minutes_line(archive_now):
    """MPG by BPM, the league that season: binned means (1 BPM wide) over players with 200+ minutes, monotone-smoothed."""
    bins = defaultdict(list)
    for p in archive_now.values():
        if p.get("bpm") is None or p.get("mpg") is None or (p.get("min") or 0) < 200:
            continue
        bins[int(math.floor(p["bpm"]))].append(p["mpg"])
    xs = sorted(bins)
    if not xs:
        return None
    line = {}
    run = 0.0
    for x in xs:
        m = sum(bins[x]) / len(bins[x])
        run = max(run, m) if len(bins[x]) >= 5 else max(run, m * 0.5 + run * 0.5)
        line[x] = run
    def fair(bpm):
        if bpm is None:
            return None
        b = int(math.floor(bpm))
        if b in line:
            return line[b]
        return line[xs[0]] if b < xs[0] else line[xs[-1]]
    return fair


def overplay(rot_rows, impact, fair, games):
    """Minutes per game above the fair line, summed over the men above it (rotation.py rows). games: the games the
    Rotation Map covers. Until Dec 2026 it was the busiest man's games, so a team nobody played every night for read too
    high: Chauncey Billups 2021-22, 82 games and nobody over 64, 55.2 for 43.1 (B283). A coach of a game or three has no
    man with enough games for a row: not tracked, not zero."""
    if not fair or not rot_rows:
        return None
    tot = 0.0
    for r in rot_rows:
        b = impact.get(r["id"])
        f = fair(b)
        if b is None or f is None:
            continue
        tot += max(0.0, r["mpg"] - f) * r["gp"]
    return round(tot / games, 2) if games else None


def fit_parts(all_units, log=print):
    """Luck-adjusted unit net on Σ BPM, possession-weighted, leave-one-season-out (the archetype pairings are a diagnostic only).
    all_units: [(season, unit dict with adj, poss, sum_bpm, arch)]"""
    rows = [(s, u) for s, u in all_units if u.get("sum_bpm") is not None and u["poss"] >= 100]
    if len(rows) < 200:
        return None
    seasons = sorted({s for s, _ in rows})
    pair_keys = ["big+big", "big+shooter", "creator+creator", "creator+shooter", "pass+pass", "guard+guard"]

    def pairs_of(arch):
        bigs = sum(1 for a in arch if a in ("Rim-Running Big", "Role Big"))
        shooters = sum(1 for a in arch if a in ("Movement Shooter", "3&D Role Player"))
        creators = sum(1 for a in arch if a == "Jumbo Creator")
        passers = sum(1 for a in arch if a == "Pass-First Guard")
        guards = sum(1 for a in arch if a in ("Combo Guard", "Pass-First Guard"))
        return [1.0 if bigs >= 2 else 0.0, 1.0 if bigs >= 1 and shooters >= 2 else 0.0, 1.0 if creators >= 2 else 0.0,
                1.0 if creators >= 1 and shooters >= 2 else 0.0, 1.0 if passers >= 2 else 0.0, 1.0 if guards >= 3 else 0.0]

    def design(items, with_pairs):
        X = []
        for s, u in items:
            row = [1.0, u["sum_bpm"]]
            if with_pairs:
                row += pairs_of(u.get("arch") or []) if len(u.get("arch") or []) == 5 else [0.0] * len(pair_keys)
            X.append(row)
        return np.array(X)

    def oos(with_pairs):
        res = []
        for s in seasons:
            tr = [r for r in rows if r[0] != s]; te = [r for r in rows if r[0] == s]
            if not te:
                continue
            X, y, w = design(tr, with_pairs), np.array([u["adj"] for _, u in tr]), np.sqrt(np.array([u["poss"] for _, u in tr]))
            beta = np.linalg.lstsq(X * w[:, None], y * w, rcond=None)[0]
            Xt = design(te, with_pairs)
            res += list(zip([u["adj"] for _, u in te], Xt @ beta, [u["poss"] for _, u in te]))
        r = np.array(res)
        wt = r[:, 2]
        mean = np.average(r[:, 0], weights=wt)
        return 1 - np.average((r[:, 0] - r[:, 1]) ** 2, weights=wt) / np.average((r[:, 0] - mean) ** 2, weights=wt)
    r2_base = oos(False)
    X, y, w = design(rows, True), np.array([u["adj"] for _, u in rows]), np.sqrt(np.array([u["poss"] for _, u in rows]))
    beta_full = np.linalg.lstsq(X * w[:, None], y * w, rcond=None)[0]
    r2_pairs = oos(True)
    Xb = design(rows, False)
    beta = np.linalg.lstsq(Xb * w[:, None], y * w, rcond=None)[0]
    # The projection is talent only. The lineup pairings are tested in pairings.py the way the lineup
    # fit study did (team-season fixed effects, clustered errors, discover on even seasons and
    # replicate on odd); none met the bar, p < .05 in each half, so none is applied (BUILD-NOTES.md,
    # Nov 29, 2026). The archetype pairings below are kept as a diagnostic (their out-of-sample R² is reported), never used.
    keep_pairs = False
    model = dict(a=round(float(beta_full[0] if keep_pairs else beta[0]), 3), b=round(float(beta_full[1] if keep_pairs else beta[1]), 3),
                 pairs={k: round(float(v), 2) for k, v in zip(pair_keys, beta_full[2:])} if keep_pairs else {},
                 oos_r2_talent=round(float(r2_base), 4), oos_r2_with_pairs=round(float(r2_pairs), 4), n=len(rows), seasons=[seasons[0], seasons[-1]],
                 note="Projection = a + b × Σ BPM. The lineup pairings were tested (pairings.py) and none met the bar, p < .05 in each half of the seasons, so no pairing adjustment is applied.")
    model["_pairs_of"] = pairs_of
    log(f"fit_parts: {len(rows)} units, OOS R² talent {r2_base:.3f}, with pairs {r2_pairs:.3f} -> {'kept' if keep_pairs else 'dropped'}")
    return model


def project(model, u):
    if not model or u.get("sum_bpm") is None:
        return None
    p = model["a"] + model["b"] * u["sum_bpm"]
    if model["pairs"] and len(u.get("arch") or []) == 5:
        for k, w in zip(model["pairs"].keys(), model["_pairs_of"](u["arch"])):
            p += model["pairs"][k] * w
    return round(p, 1)


# ---------------------------------------------------------------- tree
def suggest_mentors(coaches, tenures, staff):
    """For every coach: the head coaches he served under up to his first NBA head-coaching job (that season
    included: an in-season promotion), by seasons; the suggestion is the most seasons, ties going to the
    most recent. A stint after he had
    already been a head coach (Mike Brown and Kenny Atkinson under Kerr, Nate McMillan under Redick)
    is a job, not an apprenticeship, and is listed under `later`, never as a mentor. A man who was
    never a head coach counts every stint."""
    head_by_ts = defaultdict(set)
    began = {}                                  # (season, team, coach) -> his first game there
    for t in tenures:
        head_by_ts[(t["season"], t["team"])].add(t["coach"])
        k = (t["season"], t["team"], t["coach"])
        if t.get("first") and (k not in began or t["first"] < began[k]):
            began[k] = t["first"]
    own_first = {}                              # (season, coach) -> his first game as head coach that season
    for t in tenures:
        if t.get("first") and ((t["season"], t["coach"]) not in own_first or t["first"] < own_first[(t["season"], t["coach"])]):
            own_first[(t["season"], t["coach"])] = t["first"]
    out = {}
    for slug, c in coaches.items():
        first_hc = min((r["season"] for r in c["hc"]), default=None)
        served = defaultdict(lambda: [0, None, set()])
        later = defaultdict(lambda: [0, set()])
        stints = [(r["season"], r["franchise"], r["role"]) for r in c["ast"] if r.get("franchise")]
        for season, teams_ in staff.items():
            for fr, rows in teams_.items():
                for r in rows:
                    if r.get("id") == slug:
                        stints.append((season, fr, r["role"]))
        for season, fr, role in set(stints):
            for h in head_by_ts.get((season, fr), ()):
                if h == slug:
                    continue
                # the season of his first head job counts as served: a man promoted in-season served under
                # the coach he replaced first (Borrego, Orlando 2014-15, under Jacque Vaughn; B29)
                # only the head coaches before his own first game, though: Bob Staak (Washington 1996-97) coached
                # one game between Jim Lynam and Bernie Bickerstaff, and served under Lynam, not Bickerstaff
                mine, theirs = own_first.get((season, slug)), began.get((season, fr, h))
                if first_hc is not None and (season > first_hc or (season == first_hc and mine and theirs and theirs >= mine)):
                    later[h][0] += 1; later[h][1].add(season)
                    continue
                served[h][0] += 1; served[h][2].add(season)
                served[h][1] = max(served[h][1] or "", season)
        later_rows = [[h, v[0], sorted(v[1])] for h, v in sorted(later.items(), key=lambda kv: (-kv[1][0], kv[0]))]
        if not served:
            out[slug] = dict(mentor=None, also=[], under=[], later=later_rows)
            continue
        # most seasons; a tie goes to the last of them, as TREE_NOTE says (until Dec 2026 the sort gave it to
        # the earliest: Borrego's two seasons under Monty Williams beat two under Vaughn, B29)
        ranked = sorted(served.items(), key=lambda kv: (-kv[1][0], -int((kv[1][1] or "0000")[:4]), kv[0]))
        mentor = ranked[0][0]
        tie = len(ranked) > 1 and ranked[1][1][0] == ranked[0][1][0]
        out[slug] = dict(mentor=mentor, seasons=ranked[0][1][0], tie=tie, also=[[h, v[0]] for h, v in ranked[1:4] if v[0] >= 2],
                         under=[[h, v[0], sorted(v[2])] for h, v in ranked], later=later_rows)
    return out


# ---------------------------------------------------------------- scouting report
def scouting(career_vals, career_pct, pools, name):
    lines = []
    for group in CF.GROUPS:
        cands = []
        for s in CF.STATS:
            if s["group"] != group or s["key"] not in career_pct:
                continue
            p = career_pct[s["key"]]
            val, n, ns = career_vals[s["key"]]
            if p >= 85 or p <= 15:
                cands.append((abs(p - 50), s, p, val, n, ns))
        cands.sort(key=lambda x: -x[0])
        for _, s, p, val, n, ns in cands[:2]:
            how = ("among the most" if p >= 85 else "among the least") if s["kind"] == "much" else ("among the best" if p >= 85 else "among the worst")
            lines.append(dict(group=group, key=s["key"], text=f"{s['label']}: {how} in the pool ({ordinal(p)} percentile of {pools.get(s['key'], 0)} coaches), over {ns} season{'s' if ns != 1 else ''}.", pct=p))
    return lines


def scouting_season(values, pct, pools, season, g):
    """The season in progress, written by rule: in each group the two rows furthest from the middle
    among the season's ranked coaches (85th or above, 15th or below), each line carrying its value,
    its percentile and pool, its sample and whether the sample has reached the stat's settle point.
    Regenerated with every refresh, so it moves with the season."""
    lines = []
    for group in CF.GROUPS:
        cands = []
        for s in CF.STATS:
            key = s["key"]
            if s["group"] != group or key not in pct or key not in values:
                continue
            p = pct[key]
            val, n = values[key]
            if val is None or p is None or n < max(1, s["thr"] // 4):
                continue
            if p >= 85 or p <= 15:
                cands.append((abs(p - 50), s, p, val, n))
        cands.sort(key=lambda x: -x[0])
        for _, s, p, val, n in cands[:2]:
            key = s["key"]          # the row's own stat: the first loop's variable named the last stat it read (Dec 18 2026)
            how = ("among the most" if p >= 85 else "among the least") if s["kind"] == "much" else ("among the best" if p >= 85 else "among the worst")
            unit = {"pct1": "%"}.get(s["unit"], "")
            shown = f"{val:+.1f}" if s["unit"].startswith("sgn") else (f"{val:.1f}{unit}" if isinstance(val, float) else f"{val}{unit}")
            settled = n >= s["thr"]
            sample = f"{n:,} {'games' if s['thr'] in (41, 82) else 'in the sample'}" if isinstance(n, int) or float(n).is_integer() else f"{n:,.0f} in the sample"
            lines.append(dict(group=group, key=key, pct=p, value=val, n=n, settled=settled,
                              text=f"{s['label']}: {shown}, {how} of {pools.get(key, 0)} coaches in {season} ({ordinal(p)} percentile), over {sample}"
                                   + ("." if settled else f"; it settles at {s['thr']:,}, so this can still move.")))
    return lines
