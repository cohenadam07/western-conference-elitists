"""CFB Savant 1.4.0: who is playing. Player availability in the power rating, win probabilities and playoff odds.

    python -m pipeline.cfb.avail participation      # step 2: who played, who was absent, who is unknown (2014-2026)
    python -m pipeline.cfb.avail rates              # step 3: every player's rate per opportunity as of before each game
    python -m pipeline.cfb.avail prior              # step 3: the prior rate for players with little sample, fit on fill-ins
    python -m pipeline.cfb.avail refill             # step 4: the two refill rules against where the opportunities went
    python -m pipeline.cfb.avail dg                 # step 4: each team-game's change in group value from its absences
    python -m pipeline.cfb.avail fit                # step 6: market-implied priors and the weights

Brief: research/cfb/BUILD-1.2-AVAILABILITY.md (shipped as 1.4.0, Adam's call). Results: research/cfb/AVAILABILITY.md.

Rates, never totals (Adam, Dec 2 2026). Savant value is a season TOTAL (rate x plays), so a backup who
has barely played has a total near zero whatever he is worth. Everything here is a RATE per opportunity:
per dropback (QB), per rush (every carry, QB runs and scrambles included), per target (WR, TE, RB in one
pool), per team defensive play (defenders), per kick, per punt, per return. A player's worth in a game is
his rate times the opportunities he would get in it; no season Savant value is ever subtracted from another.

Nothing about a game is used to value the players in it: a rate, a share, an opponent adjustment are all
built from games dated before kickoff (`assert_before`, and the leakage test in `test`).
"""
import sys
import json
import gzip
import numpy as np
import pandas as pd
from .paths import WORK, OUT, REPO
from . import teamgame

FIRST, LAST = 2014, 2026
SEASONS = list(range(FIRST, LAST + 1))
DEF_FROM = 2024                 # full defensive box scores (BUILD 1e): defenders' absences are only known from here
POISSON_P0 = 0.05               # absent only when a player with his usual share would get zero this rarely (BUILD 2.1)
OFF_GROUPS = ["QB", "QRUSH", "RUSH", "REC"]   # QRUSH: QBs' carries, a chain of the rushing group (WEIGHT_GROUP)
WEIGHT_GROUP = {"QRUSH": "RUSH"}
ST_GROUPS = ["K", "P", "RET"]
DEF_GROUPS = ["EDGE", "IDL", "LB", "CB", "S"]
DEF_STARTERS = {"EDGE": 2, "IDL": 2, "LB": 3, "CB": 2, "S": 2}      # value.SHAPE's starters at each defensive slot
# settle points, in each group's own opportunities: research/cfb/out/player_stability.csv (qb_epa_db 224,
# rb_epa_rush 266, wr_epa_tgt 158, te 126 -> 150 for the pooled targets) and value.KSET for defenders and specialists
SETTLE = {"QB": 224.0, "RUSH": 266.0, "QRUSH": 119.0, "REC": 150.0, "K": 130.0, "P": 165.0, "RET": 40.0,
          "EDGE": 670.0, "IDL": 670.0, "LB": 890.0, "CB": 2000.0, "S": 2000.0}
OPP_K = 300.0                   # plays of shrinkage on a defence's season-to-date effect (about four games)
USUAL_N = 8                     # the Poisson test's "usual share": median over his last 8 full-strength games
ORDER_TAU = {"QB": 1.0, "QRUSH": 1.0, "*": 2.0}   # depth order: recency in games (Adam: the last one or two, QB most)
RECENCY = 4.0                   # usage shares: a game k games ago weighs exp(-k / RECENCY)
SCRATCH = WORK / "avail"
SCRATCH.mkdir(exist_ok=True)


# ---------------------------------------------------------------- the refresh without history (avail_seed.py)
SEED = None          # avail_seed.load(): what the season being played takes from earlier seasons, frozen
TAG = ""             # "_cur" in a refresh: its tables sit beside the full build's instead of replacing them
PREV_FINAL = {}      # the walk's end-of-season depth state, kept for avail_seed.build
LEAGUE_FOR = {}      # season -> the league constants that season read from earlier ones (avail_seed.build)


def use_seed(seed, tag):
    """Run on the season being played alone, with `seed` in place of every earlier season."""
    global SEED, TAG, FIRST, LAST, SEASONS
    SEED, TAG = seed, tag
    FIRST = LAST = int(seed["season"])
    SEASONS = [LAST]
    SCRATCH.mkdir(parents=True, exist_ok=True)


def wpath(name):
    """The work table `name` for this run: the full build's, or a refresh's own (TAG)."""
    return WORK / f"{name}{TAG}.parquet"


def _league(y, key, value):
    LEAGUE_FOR.setdefault(int(y), {})[key] = value
    return value


def prev_season(tab, by):
    """A per-season league table re-keyed so each season holds the latest EARLIER season's values for the same
    `by` key (there is no 2013: 2014 takes 2012's). A key's first season keeps its own here; callers whose first
    season is used for predictions replace it with the league before kickoff (before_kickoff: team_env, expected_n,
    opp_effects), which check 1 tests on the first slates of 2014 and 2024."""
    out = []
    for _, x in tab.groupby(by, sort=True):
        ys = sorted(int(y) for y in x.season.unique())
        src = {y: max([v for v in ys if v < y], default=y) for y in ys}
        out += [x[x.season == src[y]].assign(season=y) for y in ys]
    return pd.concat(out, ignore_index=True)


def before_kickoff(x, src, by, num, den):
    """For each row of x (a `date` and the `by` key): sum(num) / sum(den) over src's rows with the same key and an
    EARLIER kickoff (never the same one). A group's first season has no earlier season to take a league value
    from, so it takes the league's games before kickoff instead; NaN where nothing came earlier (check 1, Dec 2
    2026: 2024's defenders and 2014's openers had been taking their own whole season's mean)."""
    a = src.groupby([by, "date"])[[num, den]].sum().groupby(level=0).cumsum().reset_index()
    a["_v"] = np.where(a[den] > 0, a[num] / a[den].where(a[den] > 0), np.nan)
    a = a[[by, "date", "_v"]].sort_values("date", kind="mergesort")
    x = x.assign(_i=np.arange(len(x))).sort_values("date", kind="mergesort")
    m = pd.merge_asof(x, a, on="date", by=by, allow_exact_matches=False)
    return m.sort_values("_i")["_v"].to_numpy()


def fw_of(date):
    return ((date - pd.Timestamp("2000-01-04", tz="UTC")).dt.days // 7).astype(int)


# ---------------------------------------------------------------- opponent adjustment, before kickoff only
def opp_effects():
    """For every team-game, the opponent defence's EPA per dropback and per rush above the league, from that
    defence's games BEFORE this one (football weeks strictly earlier), shrunk toward last season's final effect.
    The league level is last season's; the first season (no earlier one) measures both the defence and the league
    over the weeks before this one (check 1: until Dec 2 2026 it used its own whole season)."""
    t = teamgame.load("cfbd", range(FIRST - 1 if FIRST > 2014 else FIRST, LAST + 1))
    t["fw"] = fw_of(t.date)
    out = []
    lg_prev, fin_prev = None, {}
    if SEED is not None:
        o_ = SEED["league"]["opp"]
        lg_prev, fin_prev = tuple(o_["L"]), {int(k_): tuple(v) for k_, v in o_["fin_prev"].items()}
    for y in SEASONS:
        s = t[t.season == y].sort_values(["date", "game_id"])
        lg = (s.epa_pass.sum() / s.db.sum(), s.epa_rush.sum() / s.rush.sum())
        L = lg_prev or lg
        if SEED is None:
            _league(y, "opp", {"L": [float(L[0]), float(L[1])], "fin_prev": {str(int(k_)): [float(v[0]), float(v[1])] for k_, v in fin_prev.items()}})
        # the defence is s.opp; what it allowed is this row's offence
        d = s[["game_id", "fw", "opp", "epa_pass", "db", "epa_rush", "rush"]].rename(columns={"opp": "dteam"})
        d["xp"] = d.epa_pass - L[0] * d.db
        d["xr"] = d.epa_rush - L[1] * d.rush
        wk = d.groupby(["dteam", "fw"])[["xp", "db", "xr", "rush"]].sum().reset_index().sort_values(["dteam", "fw"])
        c = wk.groupby("dteam")[["xp", "db", "xr", "rush"]].cumsum() - wk[["xp", "db", "xr", "rush"]]
        wk[["cxp", "cdb", "cxr", "cru"]] = c.to_numpy()
        if lg_prev is None:
            raw = s[["opp", "fw", "epa_pass", "db", "epa_rush", "rush"]].rename(columns={"opp": "dteam"})
            rk = raw.groupby(["dteam", "fw"])[["epa_pass", "epa_rush"]].sum().reset_index().sort_values(["dteam", "fw"])
            ce = rk.groupby("dteam")[["epa_pass", "epa_rush"]].cumsum() - rk[["epa_pass", "epa_rush"]]
            lw = s.groupby("fw")[["epa_pass", "db", "epa_rush", "rush"]].sum().sort_index().cumsum().shift(1)
            Lp = (lw.epa_pass / lw.db.where(lw.db > 0)).reindex(wk.fw).to_numpy()
            Lr = (lw.epa_rush / lw.rush.where(lw.rush > 0)).reindex(wk.fw).to_numpy()
            wk["cxp"] = np.where(wk.cdb > 0, ce.epa_pass.to_numpy() - Lp * wk.cdb, 0.0)
            wk["cxr"] = np.where(wk.cru > 0, ce.epa_rush.to_numpy() - Lr * wk.cru, 0.0)
        pp = np.array([fin_prev.get(x, (0.0, 0.0))[0] for x in wk.dteam])
        pr = np.array([fin_prev.get(x, (0.0, 0.0))[1] for x in wk.dteam])
        wk["ep"] = (wk.cxp + OPP_K * 0.5 * pp) / (wk.cdb + OPP_K)
        wk["er"] = (wk.cxr + OPP_K * 0.5 * pr) / (wk.cru + OPP_K)
        out.append(wk[["dteam", "fw", "ep", "er"]].assign(season=y, lg_pass=L[0], lg_rush=L[1]))
        tot = d.groupby("dteam")[["xp", "db", "xr", "rush"]].sum()
        fin_prev = {k: ((r.xp / (r.db + OPP_K)), (r.xr / (r.rush + OPP_K))) for k, r in tot.iterrows()}
        lg_prev = lg
    return pd.concat(out, ignore_index=True)


# ---------------------------------------------------------------- the player-game frames
def slots():
    """Every player's slot by season, from the site's season files (numbers.py's classification, 2026 included)."""
    rows = []
    for y in SEASONS:
        d = json.load(gzip.open(REPO / "public" / "cfb" / "s" / f"{y}.json.gz"))
        for p in d["players"]:
            rows.append((y, int(p[0]), p[3]))
    return pd.DataFrame(rows, columns=["season", "pid", "slot"]).drop_duplicates(["season", "pid"])


def games():
    g = pd.read_parquet(WORK / "games.parquet")
    g = g[g.season.between(FIRST, LAST) & (g.home_fbs | g.away_fbs)].copy()
    g["fw"] = fw_of(g.date)
    return g


def frames(suffix):
    """Long player-game rows: (season, game_id, team, date, pid, group, n opportunities, num adjusted numerator).
    suffix "" = garbage time out (rates), "_all" = every play (who touched the ball)."""
    rd = lambda n: pd.read_parquet(WORK / f"{n}{suffix}.parquet")
    cols = ["season", "game_id", "team", "date", "opp", "pid"]
    out = []
    q = rd("pg_qb")
    out.append(q[cols].assign(group="QB", n=q.db.astype(float), epa=q.epa.astype(float)))
    r = rd("pg_rush")
    # QB runs are their own chain inside the rushing group: QBs gain +0.118 EPA a carry and backs -0.019 (2014-2025),
    # so a back's absence must not promote the quarterback into his carries, nor the reverse
    isq = r.merge(qb_pos(), on=["season", "pid"], how="left").isq.fillna(False).to_numpy()
    out.append(r[cols].assign(group=np.where(isq, "QRUSH", "RUSH"), n=r.rush.astype(float), epa=r.epa.astype(float)))
    c = rd("pg_rec")
    tm = rd("pg_team")[["game_id", "team", "cmp", "un", "un_epa"]].rename(columns={"cmp": "t_cmp"})
    c = c.merge(tm, on=["game_id", "team"], how="left")
    # un-named incompletions shared out by catches (value.py's rule), so a crew that names only catches flatters no one
    share = np.where(c.t_cmp > 0, c.rec / c.t_cmp.clip(lower=1), 0.0)
    out.append(c[cols].assign(group="REC", n=(c.tgt + share * c.un.fillna(0)).astype(float),
                              epa=(c.epa + share * c.un_epa.fillna(0)).astype(float), named=c.tgt.astype(float)))
    k = rd("pg_kick")
    k = k[k.dist.between(17, 70)].copy()
    # League curves are fit on EARLIER seasons only (Dec 2 2026: the leakage test, check 1, caught a 2014-2024 fit
    # valuing 2016 kicks with kicks from 2017 on). The first season fits on itself: a league constant, no team's.
    from sklearn.linear_model import LogisticRegression
    from scipy.special import expit
    k["poe"] = np.nan
    for y in sorted(k.season.unique()):
        if SEED is not None:
            c = SEED["league"]["kick"]
        else:
            fit = k[k.season < y] if (k.season < y).any() else k[k.season == y]
            lr = LogisticRegression(C=1e6, max_iter=2000).fit(np.column_stack([fit.dist, fit.dist ** 2]), fit.made.astype(int))
            c = _league(y, "kick", [float(lr.coef_[0][0]), float(lr.coef_[0][1]), float(lr.intercept_[0])])
        m = (k.season == y).to_numpy()
        d_ = k.dist[m].to_numpy(dtype=float)
        k.loc[m, "poe"] = 3.0 * (k.made[m].astype(float) - expit(c[0] * d_ + c[1] * d_ ** 2 + c[2]))
    kg = k.groupby(cols).agg(n=("poe", "size"), epa=("poe", "sum")).reset_index()
    out.append(kg.assign(group="K", n=kg.n.astype(float)))
    p = rd("pg_punt")
    p = p[p.epa.notna() & p.ytg.between(1, 99)].copy()
    p["poe"] = np.nan
    for y in sorted(p.season.unique()):
        if SEED is not None:
            co = np.array(SEED["league"]["punt"])
        else:
            fp = p[p.season < y] if (p.season < y).any() else p[p.season == y]
            co = np.array(_league(y, "punt", [float(v) for v in np.polyfit(fp.ytg, fp.epa, 3)]))
        m = (p.season == y).to_numpy()
        p.loc[m, "poe"] = p.epa[m] - np.polyval(co, p.ytg[m])
    pg = p.groupby(cols).agg(n=("poe", "size"), epa=("poe", "sum")).reset_index()
    out.append(pg.assign(group="P", n=pg.n.astype(float)))
    rt = rd("pg_ret")
    rt = rt[rt.epa.notna()].copy()
    # above LAST season's league return (this season's mean would hold returns after kickoff); the first its own
    lgr = rt.groupby(["season", "kind"]).epa.mean().rename("lgr").reset_index()
    if SEED is not None:
        lgr = pd.DataFrame([(LAST, k_, v) for k_, v in SEED["league"]["ret"].items()], columns=["season", "kind", "lgr"])
    else:
        lgr = prev_season(lgr, "kind")
        x_ = lgr[lgr.season == LAST]
        _league(LAST, "ret", {str(k_): float(v) for k_, v in zip(x_.kind, x_.lgr)})
    rt = rt.merge(lgr, on=["season", "kind"], how="left")
    rt["above"] = rt.epa - rt.lgr
    rg = rt.groupby(cols).agg(n=("above", "size"), epa=("above", "sum")).reset_index()
    out.append(rg.assign(group="RET", n=rg.n.astype(float)))
    f = pd.concat(out, ignore_index=True)
    f = f[f.season.between(FIRST, LAST)]
    f["named"] = f.named.fillna(f.n) if "named" in f else f.n
    return f


def qb_pos():
    """(season, pid, isq): roster quarterbacks by season."""
    ro = pd.read_parquet(WORK / "pg_roster_all.parquet", columns=["season", "pid", "pos", "games_rostered"])
    ro = ro.sort_values("games_rostered", ascending=False).drop_duplicates(["season", "pid"])
    return ro.assign(isq=ro.pos == "QB")[["season", "pid", "isq"]]


def defenders(suffix="_all"):
    """Defender-game rows from 2024 on (the box score names everyone with a stat): disruption value and tackles."""
    d = pd.read_parquet(WORK / f"pg_dfn{suffix}.parquet")
    d = d[d.season.between(DEF_FROM, LAST)].copy()
    return d


# ---------------------------------------------------------------- step 2: participation
REPORT_OUT_MIDWEEK = ("Out", "Doubtful")      # the latest midweek report
REPORT_OUT_GAMEDAY = ("Out",)                  # the game-day report, about two hours before kickoff


def known_injured(sched, touched, sources=False):
    """Absences known to be injuries BEFORE kickoff (Adam, Dec 3 2026), as (game_id, team, pid), from three sources:
      - an availability report for that game (Big 12, ACC; 2025 on) listing him out or doubtful on the latest
        midweek report, or out on the game-day report. Every report in the archive is a pregame report.
      - an injury note in an EARLIER game of the team's season, after which he was not named again in that game:
        every later game of that season up to and including the next one he plays in (2025 on: ESPN's play text has
        no notes before)
      - the manual file (pipeline/cfb/manual/availability_overrides.csv), status out or doubtful
    A known-injured man is priced at the depth position he held in the last game he played, not where the recency
    order has slid him while he sat (151 of 234 reported-out former starters had slid to backup; the reports-era
    results test priced reported absences at a quarter of what they cost). Everyone else keeps the recency order."""
    from . import avail_live
    inj = set()
    f = WORK / "avail_reports.parquet"
    if f.exists():
        R = pd.read_parquet(f, columns=["game_id", "team", "pid", "midweek", "gameday"])
        R = R[R.pid.notna() & R.game_id.notna() & (R.midweek.isin(REPORT_OUT_MIDWEEK) | R.gameday.isin(REPORT_OUT_GAMEDAY))]
        inj |= set(zip(R.game_id.astype(int), R.team.astype(int), R.pid.astype(int)))
    else:
        print("known injuries: no availability-report table (avail_reports.parquet): report-listed absences stay on the recency order")
    n_rep = len(inj)
    src = {"reports": set(inj), "notes": set(), "manual": set()}
    seasons = sorted({int(y) for y in sched.season.unique()} & set(range(2025, LAST + 1)))
    N = avail_live.notes_raw(seasons, quiet=True) if seasons else pd.DataFrame(columns=["game_id", "team", "pid", "returned"])
    N = N[N.returned == False]                                    # noqa: E712  (None: unresolved, already dropped)
    order = {}
    for (y, t), sg in sched.sort_values(["date", "game_id"]).groupby(["season", "team"], sort=False):
        order[t, y] = list(sg.game_id)
    gseason = dict(zip(sched.game_id, sched.season))
    n_note = 0
    for r in N.itertuples():
        gl = order.get((int(r.team), gseason.get(r.game_id)), [])
        if r.game_id not in gl:
            continue
        for g in gl[gl.index(r.game_id) + 1:]:
            inj.add((int(g), int(r.team), int(r.pid)))
            src["notes"].add((int(g), int(r.team), int(r.pid)))
            n_note += 1
            if (g, int(r.pid)) in touched:
                break
    M = avail_live.manual_overrides()
    M = M[M.status.isin(["out", "doubtful"]) & (M.pid.str.strip() != "")]     # a row naming no pid is priced live only
    n_man = 0
    if len(M):
        sd = sched.assign(day=[str(pd.Timestamp(d).date()) for d in sched.date])      # as avail_live._manual_live reads it
        gid = dict(zip(zip(sd.team.astype(int), sd.day), sd.game_id))
        for r in M.itertuples():
            g = gid.get((int(r.team), r.game_date))
            if g is not None:
                inj.add((int(g), int(r.team), int(r.pid)))
                src["manual"].add((int(g), int(r.team), int(r.pid)))
                n_man += 1
    print(f"known injuries before kickoff: {len(inj)} man-games (reports {n_rep}, injury-note chains {n_note}, manual {n_man})")
    return src if sources else inj


def known_injured_sources():
    """known_injured's three sets apart, over the full build's schedule (for the tests in avail_reports.fix_tests)."""
    fall = frames("_all")
    touched = set(zip(fall.game_id, fall.pid))
    dfa = pd.read_parquet(WORK / "pg_dfn_all.parquet", columns=["game_id", "pid"])
    touched |= set(zip(dfa.game_id, dfa.pid))
    sched = (pd.read_parquet(WORK / "pg_team_all.parquet", columns=["season", "game_id", "team", "date"])
             .query(f"season >= {FIRST} and season <= {LAST}").drop_duplicates(["game_id", "team"]))
    sched = pd.concat([sched, upcoming()], ignore_index=True)
    return known_injured(sched, touched, sources=True)


def _restore_role(order, inj_here, last_rank):
    """Put each known-injured man back at the depth position he held in the last game he played (best first)."""
    movers = sorted((last_rank[p], p) for p in order if p in inj_here and p in last_rank)
    if not movers:
        return order
    rest = [p for p in order if p not in {p for _, p in movers}]
    for r, p in movers:
        rest.insert(min(r - 1, len(rest)), p)
    return rest


def participation(write=True):
    """Who played, who was absent, who is unknown, for every listed player in every FBS team-game 2014-2026.

    "Listed" = the team's players in a group, ordered by their usage share so far this season (recency-weighted,
    counted only over games they played), plus, before a player's first game of a season, last season's share
    for the same team if he is on this season's roster.
    A player PLAYED if he touched the ball, kicked, returned, or (2024 on) appeared in the defensive box score.
    Otherwise he is ABSENT only if, given his usual share and this game's actual opportunities, a player who
    was playing would get none less than 5% of the time (Poisson); else he is UNKNOWN (BUILD 2.1).
    """
    # Shares and expected opportunities count garbage time OUT: a backup's snaps in a blowout are not a share of
    # the game he'd get (found on Alabama 2019: Mac Jones, 35% of all dropbacks in games he entered, came out
    # "absent" from every close game Tua Tagovailoa finished). Touching the ball at any time still means he played.
    fa = frames("")
    ro = pd.read_parquet(WORK / "pg_roster_all.parquet", columns=["season", "team", "pid"]).drop_duplicates()
    onroster = set(zip(ro.season, ro.team, ro.pid))
    fall = frames("_all")
    touched = set(zip(fall.game_id, fall.pid))
    del fall
    dfa = pd.read_parquet(WORK / "pg_dfn_all.parquet", columns=["season", "game_id", "team", "pid", "has_box"])
    touched |= set(zip(dfa.game_id, dfa.pid))
    tg = fa.groupby(["season", "game_id", "team", "date", "group"]).agg(N=("n", "sum"), NN=("named", "sum")).reset_index()
    sched = (pd.read_parquet(WORK / "pg_team_all.parquet", columns=["season", "game_id", "team", "date"])
             .query(f"season >= {FIRST} and season <= {LAST}").drop_duplicates(["game_id", "team"]))
    U = upcoming()
    sched = pd.concat([sched, U], ignore_index=True)
    UP = set(zip(U.game_id, U.team))
    INJ = known_injured(sched, touched)
    # Players only: a negative id is the play-by-play's stand-in for an unidentified man (Dec 2: pid -103071 and
    # friends carried -0.9 EPA a dropback and made ±30-point group swings). Their plays stay in the team's totals.
    fa = fa[fa.pid > 0]
    # the QB depth chart is quarterbacks: 0.8% of dropbacks are trick passes by receivers, backs and punters (+0.23,
    # +0.14, +0.56 EPA a dropback), and a receiver who threw once must not be the next man up
    fa = fa[(fa.group != "QB") | fa.merge(qb_pos(), on=["season", "pid"], how="left").isq.fillna(False).to_numpy()]
    # the walk: per (season, team, group), games in order, a running recency-weighted usage per player
    fa["opp_n"] = np.where(fa.group == "REC", fa.named, fa.n)
    key = fa.groupby(["season", "team", "group"])
    tgk = tg.assign(NG=np.where(tg.group == "REC", tg.NN, tg.N)).set_index(["season", "team", "group"])
    prev_final = dict(SEED["prev_final"]) if SEED is not None else {}   # (season, team, group) -> order keys, usual shares and slot shares at season end
    out = []
    for (y, team), sg in sched.sort_values(["date", "game_id"]).groupby(["season", "team"], sort=False):
        gids = list(sg.game_id)
        dates = list(sg.date)
        for grp in OFF_GROUPS + ST_GROUPS:
            try:
                rows_g = key.get_group((y, team, grp))
            except KeyError:
                rows_g = fa.iloc[:0]
            byg = {g: dict(zip(x.pid, x.opp_n)) for g, x in rows_g.groupby("game_id")}
            try:
                NG = tgk.loc[(y, team, grp)]
                NG = dict(zip(NG.game_id, NG.NG)) if isinstance(NG, pd.DataFrame) else {NG.game_id: NG.NG}
            except KeyError:
                NG = {}
            # The depth order is the coach's latest: each man's share of the group in the team's recent games, a game
            # k games ago weighing exp(-k / ORDER_TAU) (one game at QB, two elsewhere: Adam, Dec 2 2026), games he
            # missed counting as zero. A starter who lost his job stops being the starter within a game or two.
            # Shares belong to depth SLOTS, not to men: the team's recent split of the group by depth position
            # (its per-game shares sorted high to low, recency-weighted), so a demoted starter holds a backup's slot.
            # The Poisson test uses his USUAL share: the median of his per-game shares over his last USUAL_N games
            # in which no one above him was absent. A ratio of sums is bursty for backups (Mac Jones took 12 of 25
            # dropbacks after Tua Tagovailoa was hurt mid-game at Tennessee, which made him "absent" from LSU).
            tau = ORDER_TAU.get(grp, ORDER_TAU["*"])
            dec_o, dec_s = np.exp(-1.0 / tau), np.exp(-1.0 / RECENCY)
            sd = prev_final.get((y - 1, team, grp), {})
            seed = {p: v for p, v in sd.get("key", {}).items() if (y, team, p) in onroster}
            seed_u = {p: u for p, u in sd.get("usual", {}).items() if p in seed}
            rk, rk_w, hist, played_yet = dict(seed), (1.0 if seed else 0.0), {}, set()
            slot_acc = np.array(sd.get("slots", []), float)
            slot_w = 1.0 if len(slot_acc) else 0.0
            # The Poisson evidence is capped at the team's EXPECTED volume (its earlier games' mean, else last season's):
            # with the game's actual volume, absences were easiest to detect in games with many opportunities, which
            # are not random (a punter's in losses, a backup back's in wins) and the results test showed it as a
            # constant offset (punters -3 points even where the predicted loss was zero). Dec 2 2026.
            vols = []
            nprev = sd.get("nmean")
            last_rank = {}            # his depth position (1 = first) in the last game he played, this season
            for i, g in enumerate(gids):
                Ngame = float(NG.get(g, 0.0))
                Nexp_ = float(np.mean(vols)) if vols else (nprev if nprev else Ngame)
                Nev = Nexp_ if (g, team) in UP else min(Ngame, Nexp_)
                key_ = {p: rk[p] / rk_w for p in rk} if rk_w > 0 else {}
                order = sorted(key_, key=lambda p: (-key_[p], -(np.median(hist[p]) if hist.get(p) else 0.0), p))
                inj_here = {p for p in key_ if (g, team, p) in INJ}
                order = [p for p in order if key_[p] > 1e-4 or p in seed or (p in inj_here and p in last_rank)]
                order = _restore_role(order, inj_here, last_rank)
                S = slot_acc / slot_w if slot_w > 0 else np.zeros(0)
                S = np.concatenate([S, np.zeros(max(0, len(order) - len(S)))])
                gotg = byg.get(g, {})
                status = {}
                for rank, p in enumerate(order):
                    got = gotg.get(p, 0.0)
                    usual = float(np.median(hist[p])) if hist.get(p) else (seed_u.get(p, 0.0) if p not in played_yet else 0.0)
                    lam = usual * Nev
                    if (g, team) in UP:
                        st = "upcoming"
                    elif got > 0 or (g, p) in touched:
                        st = "played"
                    elif Ngame > 0 and np.exp(-lam) < POISSON_P0:
                        st = "absent"
                    else:
                        st = "unknown"
                    status[p] = st
                    if st == "played":
                        last_rank[p] = rank + 1
                    out.append((y, team, g, grp, p, rank + 1, float(S[rank]), lam, got, Ngame, st,
                                p in seed and p not in played_yet, key_[p]))
                if Ngame <= 0:
                    continue
                vols.append(Ngame)
                first_absent = next((k for k, p in enumerate(order) if status[p] == "absent"), len(order))
                for p in list(rk):
                    rk[p] *= dec_o
                rk_w = rk_w * dec_o + 1.0
                players = set(gotg) | {p for p in order if (g, p) in touched}
                for p in players:
                    n = gotg.get(p, 0.0)
                    rk[p] = rk.get(p, 0.0) + n / Ngame
                    played_yet.add(p)
                    k = order.index(p) if p in order else len(order)
                    if k <= first_absent:
                        hist[p] = (hist.get(p, []) + [n / Ngame])[-USUAL_N:]
                vec = np.sort(np.array([v / Ngame for v in gotg.values()]))[::-1]
                L = max(len(vec), len(slot_acc))
                slot_acc = np.pad(slot_acc, (0, L - len(slot_acc))) * dec_s + np.pad(vec, (0, L - len(vec)))
                slot_w = slot_w * dec_s + 1.0
            prev_final[(y, team, grp)] = {"key": {p: rk[p] / rk_w for p in rk} if rk_w > 0 else {},
                                          "usual": {p: float(np.median(h)) for p, h in hist.items() if h},
                                          "slots": (slot_acc / slot_w).tolist() if slot_w > 0 else [],
                                          "nmean": float(np.mean(vols)) if vols else None}
    P = pd.DataFrame(out, columns=["season", "team", "game_id", "group", "pid", "rank", "share", "lam", "got", "N", "status", "seeded",
                                  "order_key"])
    P = P.merge(sched[["game_id", "team", "date"]], on=["game_id", "team"], how="left")
    D = def_participation(touched, U, INJ)
    P = pd.concat([P, D], ignore_index=True)
    # known before kickoff to be hurt (reports, earlier injury notes, the manual file): priced at the known-injury
    # weight when absent (Adam, Dec 3 2026). Never a hindsight label: those only fit the weight (known_injury_fit).
    P["known_inj"] = [(g, t, p) in INJ for g, t, p in zip(P.game_id.astype(int), P.team.astype(int), P.pid.astype(int))]
    global PREV_FINAL
    PREV_FINAL = prev_final
    if write:
        P.to_parquet(wpath("avail_participation"), index=False)
    cls = P.groupby(["group", "status"]).size().unstack(fill_value=0)
    cls["absent share of listed"] = (cls.absent / cls.sum(axis=1)).round(4)
    print(cls.to_string())
    by = P[P.group.isin(["QB"]) & (P["rank"] == 1)].groupby("season").status.value_counts().unstack(fill_value=0)
    print("\nQB1 by season:\n", by.to_string())
    return P


def upcoming():
    """Each team's next game not yet played (this season): the live rows. They carry the depth order, shares,
    usual shares and expected volume as of today, with status "upcoming", and are never judged."""
    g = pd.read_parquet(WORK / "games.parquet", columns=["game_id", "season", "date", "home", "away", "final"])
    now = pd.Timestamp.now(tz="UTC") - pd.Timedelta(hours=12)
    g = g[(g.season == LAST) & ~g.final.astype(bool) & (g.date >= now)]     # stale unplayed rows are not "next"
    x = pd.concat([g.rename(columns={"home": "team"})[["season", "game_id", "team", "date"]],
                   g.rename(columns={"away": "team"})[["season", "game_id", "team", "date"]]])
    return x.sort_values(["date", "game_id"]).drop_duplicates("team").reset_index(drop=True)


def def_participation(touched, U=None, INJ=frozenset()):
    """Defenders, 2024 on: starters at each slot by recent appearances (ties: credited events), and the Poisson
    rule on box-score tackles for who was absent: his tackles per defensive play over the games he played, times
    the defensive plays of this game capped at the team's expected (its earlier games' mean). Per GAME, a healthy
    defender facing a short game was called absent, and those short games are the good ones: the results test
    caught it (edge rushers and interior linemen "out" beat the prediction by ~2 points in every bin). Dec 2 2026."""
    d = defenders("_all")
    sl = slots()
    d = d.merge(sl, on=["season", "pid"], how="left")
    d["slot"] = d.slot.where(d.slot.isin(DEF_GROUPS))
    d = d[d.slot.notna()]
    d["tk"] = d.b_tkl.fillna(0.0)                  # box-score total tackles
    d["ev"] = d.b_tkl.fillna(0) + d.b_sack.fillna(0) + d.b_pd.fillna(0) + d.b_hur.fillna(0)
    sched = (pd.read_parquet(WORK / "pg_team_all.parquet", columns=["season", "game_id", "team", "date", "dplays"])
             .query(f"season >= {max(DEF_FROM, FIRST)} and season <= {LAST}").drop_duplicates(["game_id", "team"]))
    U = upcoming() if U is None else U
    UP = set(zip(U.game_id, U.team))
    sched = pd.concat([sched, U.assign(dplays=np.nan)], ignore_index=True)
    dpl = dict(zip(zip(sched.game_id, sched.team), sched.dplays.astype(float)))
    box = set(d.game_id)
    out = []
    for (y, team), sg in sched.sort_values(["date", "game_id"]).groupby(["season", "team"], sort=False):
        x = d[(d.season == y) & (d.team == team)]
        slot_of = dict(zip(x.pid, x.slot))
        byg = {g: dict(zip(z.pid, z.tk)) for g, z in x.groupby("game_id")}
        evg = {g: dict(zip(z.pid, z.ev)) for g, z in x.groupby("game_id")}
        gp, ev, tk, rk, dp = {}, {}, {}, {}, {}
        last_rank = {}                # (slot, pid) -> his place in the slot's order in the last game he played
        vols = []
        dec = np.exp(-1.0 / ORDER_TAU["*"])
        for g in sg.game_id:
            if g not in box and (g, team) not in UP:
                continue
            Dg = dpl.get((g, team), np.nan)
            Dg = Dg if Dg == Dg else (np.mean(vols) if vols else 65.0)
            Dev = min(Dg, np.mean(vols)) if vols else Dg
            for s in DEF_GROUPS:
                # order: recent appearances (Adam: the last one or two games), then credited events
                listed = [p for p in gp if slot_of.get(p) == s]
                listed.sort(key=lambda p: (-rk[p], -ev[p], p))
                lr = {p: last_rank[s, p] for p in listed if (s, p) in last_rank}
                listed = _restore_role(listed, {p for p in listed if (g, team, p) in INJ}, lr)
                for rank, p in enumerate(listed):
                    lam = tk[p] / dp[p] * Dev if dp.get(p, 0) > 0 else 0.0
                    if (g, team) in UP:
                        st = "upcoming"
                    elif p in byg.get(g, {}) or (g, p) in touched:
                        st = "played"
                    elif np.exp(-lam) < POISSON_P0:
                        st = "absent"
                    else:
                        st = "unknown"
                    if st == "played":
                        last_rank[s, p] = rank + 1
                    out.append((y, team, g, s, p, rank + 1, gp[p], lam, byg.get(g, {}).get(p, 0.0), np.nan, st, False))
            for p in rk:
                rk[p] *= dec
            for p, t in byg.get(g, {}).items():
                rk[p] = rk.get(p, 0.0) + 1.0
                gp[p] = gp.get(p, 0) + 1
                tk[p] = tk.get(p, 0.0) + t
                dp[p] = dp.get(p, 0.0) + Dg
                ev[p] = ev.get(p, 0.0) + evg[g][p]
            vols.append(Dg)
    D = pd.DataFrame(out, columns=["season", "team", "game_id", "group", "pid", "rank", "share", "lam", "got", "N", "status", "seeded"])
    return D.merge(sched[["game_id", "team", "date"]], on=["game_id", "team"], how="left")


# ---------------------------------------------------------------- step 3: rates as of before each game
HIST_FROM = 2009                # a player's career starts counting from the first season we hold (no 2013 data)


def game_rows():
    """One row per player, game and group: adjusted numerator `adj` and opportunities `n`, garbage time out.
    Opponent adjustment: the defence's effect from its games before this one (opp_effects). Defenders, 2024 on:
    disruption value (value.py's event weights, LAST season's, so nothing of this season leaks) per team
    defensive play, over the games he appears in the box score."""
    global FIRST
    keep = FIRST
    FIRST = HIST_FROM if SEED is None else FIRST
    try:
        f = frames("")
    finally:
        FIRST = keep
    f["fw"] = fw_of(f.date)
    eff = opp_effects()
    f = f.merge(eff.rename(columns={"dteam": "opp"})[["season", "opp", "fw", "ep", "er"]], on=["season", "opp", "fw"], how="left")
    f[["ep", "er"]] = f[["ep", "er"]].fillna(0.0)
    f["adj"] = np.select([f.group.isin(["QB", "REC"]), f.group.isin(["RUSH", "QRUSH"])], [f.epa - f.n * f.ep, f.epa - f.n * f.er], default=f.epa)
    f = f[(f.n > 0) & (f.pid > 0)][["season", "game_id", "team", "date", "pid", "group", "n", "adj", "epa"]]
    return pd.concat([f, defender_rows()], ignore_index=True)


def defender_rows():
    from .value import event_weights
    if SEED is not None:
        W = {LAST - 1: SEED["league"]["W_prev"]}
    else:
        W = event_weights()
        wl = W.get(LAST - 1, W.get(LAST))
        if wl is not None:
            _league(LAST, "W_prev", {k_: float(v) for k_, v in wl.items()})
    d = pd.read_parquet(WORK / "pg_dfn.parquet")
    d = d[(d.season >= DEF_FROM) & d.season.between(FIRST, LAST)].copy()
    tm = pd.read_parquet(WORK / "pg_team.parquet", columns=["game_id", "team", "dplays"])
    d = d.merge(tm, on=["game_id", "team"], how="left")
    hb = d.has_box.fillna(False).to_numpy()
    e_sack = np.where(hb, d.b_sack.fillna(0), d.sack)
    e_tfl = np.where(hb, (d.b_tfl.fillna(0) - d.b_sack.fillna(0)).clip(lower=0), d.tfl)
    e_pbu = np.where(hb, (d.b_pd.fillna(0) - d["int"]).clip(lower=0), d.pbu)
    e_hur = np.where(hb, d.b_hur.fillna(0), 0.0)
    e_stop = (d.stop - d.tfl).clip(lower=0)
    w = lambda k: d.season.map(lambda s: W[s - 1][k] if (s - 1) in W else W[s][k]).to_numpy()
    d["adj"] = (w("sack") * e_sack + w("hur") * e_hur + w("tfl") * e_tfl + w("stop") * e_stop
                + w("int") * d["int"].fillna(0) + w("pbu") * e_pbu + w("ff") * d.ff.fillna(0))
    sl = slots()
    d = d.merge(sl, on=["season", "pid"], how="left")
    d = d[d.slot.isin(DEF_GROUPS)]
    return d.assign(group=d.slot, n=d.dplays.astype(float), epa=d.adj)[["season", "game_id", "team", "date", "pid", "group", "n", "adj", "epa"]]


def pregame(rows, need, decay, carry=None):
    """For each row of `need` (pid, group, season, date): the player's adjusted numerator and opportunities from
    every game BEFORE that date. Earlier seasons count at decay ** (seasons back)."""
    # a stable order, ties broken by game: a man with two rows at one kickoff time (a data duplicate, or a team-row
    # pair) must sum the same whatever else is in the frame (avail_seed check, Dec 2 2026)
    rows = rows.sort_values(["date", "game_id"], kind="mergesort")
    cur = rows.copy()
    cur[["c_adj", "c_n"]] = cur.groupby(["pid", "group", "season"])[["adj", "n"]].cumsum().to_numpy()
    need = need.copy()
    need["_i"] = np.arange(len(need))
    m = pd.merge_asof(need.sort_values("date", kind="mergesort"), cur[["pid", "group", "season", "date", "c_adj", "c_n"]],
                      on="date", by=["pid", "group", "season"], allow_exact_matches=False)
    m = m.sort_values("_i")
    pre_adj = m.c_adj.fillna(0.0).to_numpy().copy()
    pre_n = m.c_n.fillna(0.0).to_numpy().copy()
    c = carry_of(rows, need, decay) if carry is None else \
        need[["pid", "group", "season"]].merge(carry, on=["pid", "group", "season"], how="left").fillna({"c_adj": 0.0, "c_n": 0.0})
    out = need.drop(columns="_i").copy()
    out["pre_adj"], out["pre_n"] = pre_adj + c.c_adj.to_numpy(), pre_n + c.c_n.to_numpy()
    return out


def carry_of(rows, need, decay):
    """Each need row's earlier seasons, decayed: sum over seasons back of decay ** back x that season's totals."""
    tot = rows.groupby(["pid", "group", "season"])[["adj", "n"]].sum().reset_index()
    ca, cn = np.zeros(len(need)), np.zeros(len(need))
    for back in range(1, LAST - HIST_FROM + 1):
        t = tot.assign(season=tot.season + back)
        x = need[["pid", "group", "season"]].merge(t, on=["pid", "group", "season"], how="left")
        ca += decay ** back * x.adj.fillna(0.0).to_numpy()
        cn += decay ** back * x.n.fillna(0.0).to_numpy()
    return need[["pid", "group", "season"]].assign(c_adj=ca, c_n=cn).reset_index(drop=True)


# ---------------------------------------------------------------- step 3b: the prior rate, fit on fill-ins
STARTERS = {"QB": 1, "QRUSH": 1, "RUSH": 1, "REC": 3, "K": 1, "P": 1, "RET": 2, **DEF_STARTERS}
POS_OF = {"QB": "QB", "RB": "RB", "FB": "RB", "WR": "WR", "TE": "TE", "PK": "K", "K": "K", "P": "P"}


def profiles():
    """(season, pid) -> roster position, class, stars (247 composite via identity; unrated = 0)."""
    ro = pd.read_parquet(WORK / "pg_roster_all.parquet", columns=["season", "pid", "pos", "cls", "games_rostered"])
    ro = ro.sort_values("games_rostered", ascending=False).drop_duplicates(["season", "pid"])
    idn = pd.read_parquet(WORK / "identity.parquet", columns=["pid", "stars"]) if SEED is None else SEED["stars"]
    x = ro.merge(idn, on="pid", how="left")
    x["stars"] = x.stars.fillna(0).clip(lower=0).astype(int).replace({1: 2})
    x["cls"] = x.cls.where(x.cls.isin(["FR", "SO", "JR", "SR"]), "SR")
    x["pos"] = x.pos.map(POS_OF).fillna("other")
    return x[["season", "pid", "pos", "cls", "stars"]]


def fillins(P, R):
    """Player-games where a starter in the group was absent and this man, not a starter, got opportunities."""
    st = P[P.status == "absent"].copy()
    st = st[st["rank"] <= st.group.map(STARTERS)]
    hit = st[["game_id", "team", "group"]].drop_duplicates()
    top = P[P["rank"] <= P.group.map(STARTERS)][["game_id", "team", "group", "pid"]].assign(starter=True)
    x = R.merge(hit, on=["game_id", "team", "group"]).merge(top, on=["game_id", "team", "group", "pid"], how="left")
    return x[x.starter.isna()].drop(columns="starter")


def prior_design(x, cats):
    cols = {}
    for c, levels in cats.items():
        for lv in levels[1:]:
            cols[f"{c}={lv}"] = (x[c] == lv).astype(float).to_numpy()
    if "envc" in x:
        cols["envc"] = x.envc.to_numpy(dtype=float)
    return pd.DataFrame(cols, index=x.index)


def team_rows(R):
    """Each team's own rows by game and group, as a player whose id is the team's."""
    return R.groupby(["season", "game_id", "team", "date", "group"])[["adj", "n"]].sum().reset_index().assign(pid=lambda d: d.team)


def team_env(R, need):
    """The team's own rate in the group before this game (every man who played it, earlier seasons at the same
    decay as players), shrunk toward the league with the group's settle point, as a difference from the league.
    A backup plays behind the same line, in the same scheme, to the same receivers as the man he replaces:
    this is that context, and the prior learns how much of it a fill-in carries (measured, `prior`)."""
    # the league is LAST season's (Dec 2 2026: one rate over every season read games after kickoff; check 1)
    if SEED is not None:
        lg = pd.DataFrame([(LAST, g_, v) for g_, v in SEED["league"]["env_lg"].items()], columns=["season", "group", "lg"])
    else:
        lg = R.groupby(["season", "group"]).apply(lambda d: d.adj.sum() / d.n.sum(), include_groups=False).rename("lg").reset_index()
        lg = prev_season(lg, "group")
        x_ = lg[lg.season == LAST]
        _league(LAST, "env_lg", {str(g_): float(v) for g_, v in zip(x_.group, x_.lg)})
    Rt = team_rows(R)
    nd = need[["season", "team", "group", "date"]].drop_duplicates().assign(pid=lambda d: d.team)
    e = pregame(Rt, nd, DECAY_DEFAULT, carry=None if SEED is None else SEED["carry_t"])
    e = e.merge(lg, on=["season", "group"], how="left")
    if SEED is None:
        # a group's first season (QB runs 2014, defenders 2024) has no earlier season: the league before kickoff
        first = R.groupby("group").season.min()
        f_ = (e.season.to_numpy() == e.group.map(first).to_numpy())
        if f_.any():
            src = R.merge(first.rename("season").reset_index(), on=["group", "season"])
            e.loc[f_, "lg"] = before_kickoff(e.loc[f_, ["group", "date"]], src, "group", "adj", "n")
    k = e.group.map(SETTLE)
    e["envc"] = (e.pre_adj + k * e.lg) / (e.pre_n + k) - e.lg
    e.loc[e.pre_n == 0, "envc"] = 0.0       # no sample of its own: the team is the league, whatever the league is
    return need.merge(e[["season", "team", "group", "date", "envc"]], on=["season", "team", "group", "date"], how="left")


PRIOR_CATS = {"pos": ["other", "QB", "RB", "WR", "TE"], "stars": [0, 2, 3, 4, 5], "cls": ["FR", "SO", "JR", "SR"]}


def prior_fit(x, alpha):
    """Weighted ridge of a fill-in's game rate on his profile and team context (one model per group).
    The context is standardised for the fit so the penalty treats every group's scale alike (a defender's rate
    per team play is a hundredth of a quarterback's per dropback); the coefficient is stored in rate units.
    Returns (intercept, coef dict)."""
    from sklearn.linear_model import Ridge
    X = prior_design(x, PRIOR_CATS)
    sd = float(X["envc"].std()) if "envc" in X and X["envc"].std() > 0 else 1.0
    if "envc" in X:
        X = X.assign(envc=X.envc / sd)
    m = Ridge(alpha=alpha).fit(X, x.y, sample_weight=x.n)
    co = dict(zip(X.columns, m.coef_.astype(float)))
    if "envc" in co:
        co["envc"] /= sd
    return float(m.intercept_), co


def prior_predict(x, model):
    b0, co = model
    X = prior_design(x, PRIOR_CATS)
    return b0 + sum(X[c].to_numpy() * co.get(c, 0.0) for c in X.columns)


def fillin_table():
    """The fill-in player-games the prior is fit on: a starter in the group was absent, this man stepped in, and he
    had less than one settle point of his own sample before the game. With his profile and team context."""
    P = pd.read_parquet(wpath("avail_participation"))
    R = pd.read_parquet(SCRATCH / f"game_rows{TAG}.parquet")         # 2009 on: a career's history
    F = fillins(P, R[R.season >= FIRST])
    F = pregame(R, F, DECAY_DEFAULT)
    F = F[F.pre_n < F.group.map(SETTLE)].copy()
    F = team_env(R, F)
    F = F.merge(profiles(), on=["season", "pid"], how="left")
    F[["pos", "cls"]] = F[["pos", "cls"]].fillna({"pos": "other", "cls": "SR"})
    F["stars"] = F.stars.fillna(0).astype(int)
    F["y"] = F.adj / F.n
    lg = R.groupby("group").apply(lambda d: d.adj.sum() / d.n.sum(), include_groups=False)
    return F[np.isfinite(F.y)], lg


def prior_models(F, lg, exclude=None, alphas=None):
    """One prior per group, fit on fill-ins outside season `exclude`. alphas: {group: alpha} to skip the search.
    Returns ({group: {b0, coef, fm}}, report, table rows)."""
    if exclude is not None:
        F = F[F.season != exclude]
    res, models, rows = {}, {}, []
    for grp, x in F.groupby("group"):
        fm = float(np.average(x.y, weights=x.n))
        if alphas is not None and alphas.get(grp, {}).get("alpha") is None:
            alpha, use, e = None, False, None
        elif alphas is not None:
            alpha = alphas[grp]["alpha"]
            use = alphas[grp]["profile_used"]
            e = None
        else:
            best = None
            for alpha in (1.0, 10.0, 100.0, 1000.0):
                err = []
                for s_ in sorted(x.season.unique()):
                    tr, te = x[x.season != s_], x[x.season == s_]
                    if len(tr) < 30 or len(te) == 0:
                        continue
                    p_ = prior_predict(te, prior_fit(tr, alpha * tr.n.mean()))
                    err.append((np.sum(te.n * (te.y - p_) ** 2), np.sum(te.n * (te.y - np.average(tr.y, weights=tr.n)) ** 2),
                                np.sum(te.n * (te.y - lg[grp]) ** 2), te.n.sum()))
                if not err:          # too few fill-ins to hold a season out (kickers once the evidence is capped)
                    continue
                e_ = np.array(err).sum(0)
                if best is None or e_[0] < best[1][0]:
                    best = (alpha, e_)
            if best is None:
                alpha, e, use = None, None, False
                res[grp] = {"fill_in_games": int(len(x)), "players": int(x.pid.nunique()), "profile_used": False,
                            "fillin_mean": fm, "group_mean_all_players": float(lg[grp]), "note": "too few fill-ins to test"}
            else:
                alpha, e = best
                use = bool(e[0] < e[1])     # the profile must beat the plain fill-in mean on held-out seasons
        b0, co = prior_fit(x, alpha * x.n.mean()) if use else (fm, {})
        models[grp] = {"b0": b0, "coef": co, "fm": fm}
        if e is not None:
            res[grp] = {"fill_in_games": int(len(x)), "players": int(x.pid.nunique()), "opportunities": float(x.n.sum()),
                        "alpha": alpha, "heldout_mse_profile": e[0] / e[3], "heldout_mse_fillin_mean": e[1] / e[3],
                        "heldout_mse_group_mean": e[2] / e[3], "profile_used": use, "fillin_mean": fm,
                        "group_mean_all_players": float(lg[grp])}
            xp = x.assign(pred=prior_predict(x, (b0, co)))
            for (pos, stars), z in xp.groupby(["pos", "stars"]):
                if z.n.sum() >= 20:
                    rows.append(dict(group=grp, pos=pos, stars=stars, players=z.pid.nunique(), games=len(z), opps=z.n.sum(),
                                     prior=np.average(z.pred, weights=z.n), observed=np.average(z.y, weights=z.n)))
    return models, res, rows


def prior():
    """Fit the prior rate on players who actually stepped in for a missing starter (Adam, Dec 2 2026), only those
    with less than one settle point of their own sample before the game, and check it season by season on
    fill-in games it was not fit on, against two plain alternatives: the mean of all fill-ins, and the mean
    rate of every player in the group (what a backup would be credited with if backups were average)."""
    F, lg = fillin_table()
    models, res, rows = prior_models(F, lg)
    (STATE_DIR / "avail_prior.json").write_text(json.dumps(models, indent=1))
    pd.DataFrame(rows).to_csv(OUT / "avail_prior.csv", index=False)
    (OUT / "avail_prior.json").write_text(json.dumps(res, indent=1, default=float))
    print(pd.DataFrame(res).T[["fill_in_games", "players", "fillin_mean", "group_mean_all_players", "profile_used", "alpha"]].to_string())


# Earlier seasons' plays count at DECAY per season back. Measured Dec 2 2026 on 150,000 held-out player-games
# 2015-2025 (weighted squared error of the game rate): 0.6 and 0.8 tie to the fourth decimal for every group,
# 0.6 is best for QBs, 0 (this season only) is worst everywhere. Recorded, not tuned further.
DECAY_DEFAULT = 0.6
STATE_DIR = REPO / "pipeline" / "cfb" / "state"


# ---------------------------------------------------------------- step 4: depth chains, the refill, group values
def load_prior(models=None):
    m = models or json.loads((STATE_DIR / "avail_prior.json").read_text())
    return {g: (v["b0"], v["coef"]) for g, v in m.items()}


def repl_rates(models=None):
    """The rate of a man past the last measured player: the group's mean fill-in, measured on players who stepped
    in for a missing starter (team context is added where it is used, in dg)."""
    m = models or json.loads((STATE_DIR / "avail_prior.json").read_text())
    return {g: float(v["fm"]) for g, v in m.items()}


def rates_for(P, R, models=None, decay=DECAY_DEFAULT):
    """Every listed player-game's rate per opportunity as of before kickoff: (his adjusted numerator + k x prior)
    / (his opportunities + k), k the group's settle point, the prior from his profile (fit on fill-ins)."""
    M = load_prior(models)
    x = pregame(R, P[["season", "team", "game_id", "date", "group", "pid"]], decay,
                carry=None if SEED is None else SEED["carry_p"])
    x = team_env(R, x)
    x = x.merge(profiles(), on=["season", "pid"], how="left")
    x[["pos", "cls"]] = x[["pos", "cls"]].fillna({"pos": "other", "cls": "SR"})
    x["stars"] = x.stars.fillna(0).astype(int)
    x["prior"] = np.nan
    for g, idx in x.groupby("group").groups.items():
        x.loc[idx, "prior"] = prior_predict(x.loc[idx], M[g])
    k = x.group.map(SETTLE)
    x["rate"] = (x.pre_adj + k * x.prior) / (x.pre_n + k)
    return x


def expected_n(P):
    """Each team-game-group's expected opportunities before kickoff: the mean of its earlier games this season,
    else last season's mean, else the league's."""
    t = P[P.group.isin(OFF_GROUPS + ST_GROUPS)].drop_duplicates(["season", "team", "game_id", "group"])[
        ["season", "team", "game_id", "group", "date", "N"]].sort_values("date")
    t["cum"] = t.groupby(["season", "team", "group"]).N.cumsum() - t.N
    t["k"] = t.groupby(["season", "team", "group"]).cumcount()
    real = t.N > 0
    last = t[real].groupby(["season", "team", "group"]).N.mean().rename("prev").reset_index().assign(season=lambda d: d.season + 1)
    # the league fallback is LAST season's league mean (this season's would include games after kickoff)
    lg = t[real].groupby(["season", "group"]).N.mean().rename("lg").reset_index()
    lg = lg.assign(season=lg.season + 1)       # a group's first season: the league before kickoff (below)
    if SEED is not None:
        L_ = SEED["league"]
        last = pd.DataFrame([(LAST, int(k_.split("|")[0]), k_.split("|")[1], v) for k_, v in L_["exp_prev"].items()],
                            columns=["season", "team", "group", "prev"])
        lg = pd.DataFrame([(LAST, g_, v) for g_, v in L_["exp_lg"].items()], columns=["season", "group", "lg"])
    else:
        x_ = last[last.season == LAST]
        _league(LAST, "exp_prev", {f"{int(a)}|{b}": float(v) for a, b, v in zip(x_.team, x_.group, x_.prev)})
        x_ = lg[lg.season == LAST]
        _league(LAST, "exp_lg", {str(g_): float(v) for g_, v in zip(x_.group, x_.lg)})
    t = t.merge(last, on=["season", "team", "group"], how="left").merge(lg, on=["season", "group"], how="left")
    if SEED is None:
        first = t.groupby("group").season.min()
        f_ = (t.season.to_numpy() == t.group.map(first).to_numpy())
        if f_.any():
            src = t[t.N > 0].assign(one=1.0)
            src = src.merge(first.rename("season").reset_index(), on=["group", "season"])
            t.loc[f_, "lg"] = before_kickoff(t.loc[f_, ["group", "date"]], src, "group", "N", "one")
    t["Nexp"] = np.where(t.k > 0, t.cum / t.k.clip(lower=1), t.prev.fillna(t.lg))
    d = pd.read_parquet(WORK / "pg_team.parquet", columns=["season", "game_id", "team", "date", "dplays"])
    U = upcoming()
    d = pd.concat([d, U[~U.game_id.isin(d.game_id)].assign(dplays=np.nan)], ignore_index=True).sort_values("date")
    d["_dp"] = d.dplays.fillna(0.0)          # an upcoming game adds nothing to the running total
    d["cum"] = d.groupby(["season", "team"])._dp.cumsum() - d._dp
    d["k"] = d.groupby(["season", "team"]).cumcount()
    lgd = d.groupby("season").dplays.mean().rename("lg").reset_index()
    lgd = pd.concat([lgd.assign(season=lgd.season + 1), lgd[lgd.season == lgd.season.min()]]).drop_duplicates("season")
    if SEED is not None:
        d = d[d.season == LAST]
        lgd = pd.DataFrame([(LAST, SEED["league"]["lgd"])], columns=["season", "lg"])
    elif (lgd.season == LAST).any():        # (the leak test cuts every season at a past kickoff: nothing to record)
        _league(LAST, "lgd", float(lgd[lgd.season == LAST].lg.iloc[0]))
    d = d.merge(lgd, on="season")
    d["Dexp"] = np.where(d.k > 0, d.cum / d.k.clip(lower=1), d.lg)
    return t[["game_id", "team", "group", "Nexp"]], d[["game_id", "team", "Dexp"]]


def refill_shares(s, absent, rule, f=0.5):
    """Shares after the absent men leave. s: full-strength shares in depth order (ranked), absent: bool array.
    Returns (new shares for every listed man, absent ones 0; new replacement-level share).
    rule "shift": everyone below moves up a slot and takes that slot's share; the slots left at the bottom go to
      replacement level.
    rule "prop": each absent man's share: a part f to the next man up below him who is playing, the rest spread
      over everyone still playing (and the replacement-level remainder) in proportion to their shares."""
    s = np.asarray(s, float)
    tot = s.sum()
    if tot > 1:
        s = s / tot
    rest = max(0.0, 1.0 - s.sum())
    keep = ~absent
    new = np.zeros_like(s)
    if rule == "shift":
        k = int(keep.sum())
        new[np.where(keep)[0]] = s[:k]
        return new, rest + s[k:].sum()
    new[keep] = s[keep]
    rest_new = rest
    m_prop = 0.0
    idx = np.where(keep)[0]
    for a in np.where(absent)[0]:
        below = idx[idx > a]
        if len(below):
            new[below[0]] += f * s[a]
        else:
            rest_new += f * s[a]
        m_prop += (1 - f) * s[a]
    base = s[keep].sum() + rest
    if base > 0:
        new[keep] += m_prop * s[keep] / base
        rest_new += m_prop * rest / base
    else:
        rest_new += m_prop
    return new, rest_new


def refill():
    """Test the refill rules on 2014-2025 games where a listed player with a big share (QB: the starter; others:
    a full-strength share of 15% or more) did not play: which rule best predicts where the opportunities went?
    Loss: squared error between predicted and actual shares of everyone still listed plus the rest, weighted by
    the game's opportunities."""
    P = pd.read_parquet(wpath("avail_participation"))
    P = P[P.group.isin(OFF_GROUPS + ST_GROUPS) & P.season.between(2014, 2025)]
    keyg = P.groupby(["game_id", "team", "group"])
    hit = P[(P.status == "absent") & ((P.share >= 0.15) | ((P.group == "QB") & (P["rank"] == 1)))][["game_id", "team", "group"]].drop_duplicates()
    rules = [("shift", None)] + [("prop", f) for f in np.round(np.arange(0, 1.01, 0.1), 1)]
    loss = {(g, r, f): [0.0, 0.0] for g in OFF_GROUPS + ST_GROUPS for r, f in rules}
    for row in hit.itertuples(index=False):
        x = keyg.get_group(tuple(row)).sort_values("rank")
        N = float(x.N.iloc[0])
        if N <= 0:
            continue
        ab = (x.status == "absent").to_numpy()
        act = (x.got / N).to_numpy()
        act_rest = max(0.0, 1.0 - act[~ab].sum())
        for r, f in rules:
            new, rest = refill_shares(x.share.to_numpy(), ab, r, f if f is not None else 0.5)
            e = np.sum((new[~ab] - act[~ab]) ** 2) + (rest - act_rest) ** 2
            L = loss[(row.group, r, f)]
            L[0] += N * e
            L[1] += N
    out = pd.DataFrame([dict(group=g, rule=r, f=f, loss=v[0] / v[1] if v[1] else np.nan, weight=v[1]) for (g, r, f), v in loss.items()])
    out = out[out.weight > 0]
    games = hit.groupby("group").size()
    best = {}
    for g, z in out.groupby("group"):
        b = z.sort_values("loss").iloc[0]
        best[g] = {"rule": b.rule, "f": None if pd.isna(b.f) else float(b.f), "loss": float(b.loss),
                   "loss_shift": float(z[z.rule == "shift"].loss.iloc[0]),
                   "loss_prop_f0": float(z[(z.rule == "prop") & (z.f == 0.0)].loss.iloc[0]),
                   "best_prop_f": float(z[z.rule == "prop"].sort_values("loss").f.iloc[0]),
                   "loss_best_prop": float(z[z.rule == "prop"].loss.min()),
                   "games": int(games.get(g, 0))}
    (OUT / "avail_refill.json").write_text(json.dumps(best, indent=1))
    (STATE_DIR / "avail_refill.json").write_text(json.dumps({g: {"rule": v["rule"], "f": v["f"]} for g, v in best.items()}, indent=1))
    print(pd.DataFrame(best).T.to_string())
    return best


def group_dg(x, ab, grp, rr, rep, M):
    """One team-game-group's raw ΔG (points; positive where the cap will bind) for the absent mask `ab` over the
    group's listed men `x` (sorted by rank, with rate, share, Nexp/Dexp and envc). Shared by the historical walk
    (dg) and the live scenario draws (scenario_dr), so both price a lineup the same way."""
    # replacement level in this team's context: the fill-in mean plus the prior's team-context term
    rep_g = rep[grp] + M[grp][1].get("envc", 0.0) * float(np.nan_to_num(x.envc.iloc[0]))
    r = x.rate.to_numpy()
    names = x.pid.to_numpy()
    if grp in DEF_GROUPS:
        S = DEF_STARTERS[grp]
        D = float(x.Dexp.iloc[0])
        st_ab = [i for i in range(min(S, len(x))) if ab[i]]
        bench = [i for i in range(S, len(x)) if not ab[i]]
        d_raw = 0.0
        for j, i in enumerate(st_ab):
            rb = r[bench[j]] if j < len(bench) else rep_g
            d_raw += (rb - r[i]) * D
        return d_raw, len(st_ab), names[st_ab].tolist()
    rule = rr[grp]
    s = x.share.to_numpy()
    N = float(x.Nexp.iloc[0])
    new, rest = refill_shares(s, ab, rule["rule"], rule["f"] if rule["f"] is not None else 0.5)
    s0 = s / s.sum() if s.sum() > 1 else s
    rest0 = max(0.0, 1.0 - s0.sum())
    d_raw = N * (np.sum((new - s0) * r) + (rest - rest0) * rep_g)
    return d_raw, int(ab[:STARTERS[grp]].sum()), names[ab].tolist()


def dg(P=None, R=None, models=None, refill_rule=None, write=True):
    """Each team-game's change in every group's value from its absences, in points per game (ΔG <= 0).
    Offence and specialists: shares refill by the chosen rule; value = expected opportunities x sum(share x rate)
    with the replacement-level remainder at the fill-in mean. Defence (2024 on): each absent starter's slot goes
    to the next man at his position by games played, then to replacement level:
    (backup's rate - starter's rate) x the team's defensive plays per game (BUILD 1e)."""
    P = pd.read_parquet(wpath("avail_participation")) if P is None else P
    R = pd.read_parquet(SCRATCH / f"game_rows{TAG}.parquet") if R is None else R
    rr = json.loads((STATE_DIR / "avail_refill.json").read_text()) if refill_rule is None else refill_rule
    rep = repl_rates(models)
    X = rates_for(P, R, models)
    P = P.merge(X[["game_id", "group", "pid", "rate", "pre_n", "prior", "envc"]], on=["game_id", "group", "pid"], how="left")
    M = load_prior(models)
    ne, de = expected_n(P)
    P = P.merge(ne, on=["game_id", "team", "group"], how="left").merge(de, on=["game_id", "team"], how="left")
    has = P[P.status == "absent"][["game_id", "team", "group"]].drop_duplicates()
    H = P.merge(has, on=["game_id", "team", "group"])
    # nothing before kickoff to measure the volume from (the first kickoffs of a group's first season): no adjustment
    nv = H.group.isin(OFF_GROUPS + ST_GROUPS).to_numpy() & H.Nexp.isna().to_numpy()
    nv |= H.group.isin(DEF_GROUPS).to_numpy() & H.Dexp.isna().to_numpy()
    if nv.any():
        print("no expected volume before kickoff (left unadjusted):", H[nv][["game_id", "team", "group"]].drop_duplicates().shape[0], "team-game-groups")
        H = H[~nv]
    out = []
    for (gid, team, grp), x in H.groupby(["game_id", "team", "group"], sort=False):
        x = x.sort_values("rank")
        ab = (x.status == "absent").to_numpy()
        d_raw, n_ab_st, out_ab = group_dg(x, ab, grp, rr, rep, M)
        known = bool(x.known_inj.to_numpy()[ab].any()) if "known_inj" in x else False
        out.append((int(x.season.iloc[0]), gid, team, grp, min(0.0, d_raw), d_raw, int(ab.sum()), n_ab_st,
                    " ".join(str(int(p)) for p in out_ab), known))
    G = pd.DataFrame(out, columns=["season", "game_id", "team", "group", "dG", "dG_raw", "n_absent", "n_absent_starters", "absent",
                                   "known"])
    if write:
        G.to_parquet(wpath("avail_dg"), index=False)
        cap = G.assign(binds=G.dG_raw > 0)
        st = cap[cap.n_absent_starters > 0]
        print("cap binds where a STARTER was absent:", round(float(st.binds.mean()), 4), "of", len(st),
              "| backups only:", round(float(cap[cap.n_absent_starters == 0].binds.mean()), 4), "of", int((cap.n_absent_starters == 0).sum()))
        print(st.groupby("group").binds.mean().round(4).to_dict())
        rep_ = cap.groupby("group").agg(team_games_with_absence=("dG", "size"), cap_binds=("binds", "mean"),
                                        mean_dG=("dG", "mean"), p10_dG=("dG", lambda s: s.quantile(0.1)))
        rep_.loc["ALL"] = [len(cap), cap.binds.mean(), cap.dG.mean(), cap.dG.quantile(0.1)]
        (OUT / "avail_cap.csv").write_text(rep_.to_csv()) if SEED is None else None    # a refresh never rewrites research
        print(rep_.round(4).to_string())
    return G


# ---------------------------------------------------------------- step 6: the weights
# Kickers carry no weight: with the Poisson evidence capped at expected volume (about 1.5 field-goal tries a
# game) a kicker's absence is almost never detectable from play-by-play (2 fill-in games in 2014-2026), and both
# fits put the weight at zero while they could see him (market 0.000, data 0.000, Dec 2 2026). OL: AVAILABILITY.md.
# Punters the same, found by the results test (Dec 2 2026): a punter's absence is only visible in games his team
# punts, which are its bad games, so teams "without their punter" ran -3 points against prediction in every bin,
# including the bins where the predicted loss was zero (chi-square p < 0.0001). That is selection, not a value.
WGROUPS = ["QB", "RUSH", "REC", "EDGE", "IDL", "LB", "CB", "S", "RET"]
OFF_W, DEF_W, ST_W = ["QB", "RUSH", "REC"], ["EDGE", "IDL", "LB", "CB", "S"], ["RET"]
FIT_SEASONS = list(range(2014, 2026))


KNOWN_KEY = "known_injury"     # avail_weights.json: the known-injury multiplier (absent = 1, no change)
KNOWN_FIT = list(range(2014, 2025))


def known_m(w):
    return float(w.get(KNOWN_KEY, 1.0))


def _known(G):
    return G.known.fillna(False).astype(bool).to_numpy() if "known" in G else np.zeros(len(G), bool)


def team_dg(G, m=1.0):
    """(game_id, team) x weight group: ΔG in points, the QB-run chain folded into rushing. A group priced as a known
    injury (G.known) counts m times (the known-injury multiplier; m = 1 is the plain ΔG)."""
    G = G.assign(wg=G.group.map(lambda g: WEIGHT_GROUP.get(g, g)))
    if m != 1.0:
        G = G.assign(dG=G.dG * np.where(_known(G), m, 1.0))
    W_ = G.pivot_table(index=["game_id", "team"], columns="wg", values="dG", aggfunc="sum", fill_value=0.0)
    for c in WGROUPS:
        if c not in W_:
            W_[c] = 0.0
    return W_[WGROUPS].reset_index()


def game_table(G, preds):
    """FBS-vs-FBS games with: actual home margin, the full-strength prediction, the closing line, and per group
    the home side's ΔG minus the away side's (so a positive weight lowers the margin of the side that lost men)."""
    D = team_dg(G)
    p = preds[preds.season.isin(FIT_SEASONS + [LAST])].copy()
    h = p[["game_id", "home"]].rename(columns={"home": "team"}).merge(D, on=["game_id", "team"], how="left").fillna(0.0)
    a = p[["game_id", "away"]].rename(columns={"away": "team"}).merge(D, on=["game_id", "team"], how="left").fillna(0.0)
    for c in WGROUPS:
        p["x_" + c] = h[c].to_numpy() - a[c].to_numpy()
    # the same, counting only groups priced as a known injury (G.known): the known-injury term's columns
    K = team_dg(G.assign(dG=G.dG * _known(G)))
    hk = p[["game_id", "home"]].rename(columns={"home": "team"}).merge(K, on=["game_id", "team"], how="left").fillna(0.0)
    ak = p[["game_id", "away"]].rename(columns={"away": "team"}).merge(K, on=["game_id", "team"], how="left").fillna(0.0)
    for c in WGROUPS:
        p["xi_" + c] = hk[c].to_numpy() - ak[c].to_numpy()
    p["bowl"] = (p.season_type == 3).astype(float)
    p["x_bowl"] = p.bowl * p[["x_" + c for c in WGROUPS]].sum(axis=1)
    p["mkt"] = -p.spread_home
    return p


XCOLS = ["x_" + c for c in WGROUPS] + ["x_bowl"]


def nn_ridge(X, y, prior, lam, lower):
    """min |y - Xw|^2 + lam |w - prior|^2 subject to w >= lower (lower = 0 for every group, -inf for the bowl term)."""
    from scipy.optimize import lsq_linear
    k = X.shape[1]
    A = np.vstack([X, np.sqrt(lam) * np.eye(k)])
    b = np.concatenate([y, np.sqrt(lam) * prior])
    return lsq_linear(A, b, bounds=(lower, np.full(k, np.inf))).x


DEF_IX = [WGROUPS.index(c) for c in DEF_W]


def market_fit(Xm, ym, lower):
    """The market-implied weights. The five defensive groups share ONE market weight: with two seasons of
    defensive data (about 150-300 games with an absence per group) the line cannot tell them apart, and fit
    separately the safeties' came out at 4.7 (90%: 1.6-7.1), five times a safety's credited value, which then
    failed the results test in its largest bin (Dec 2 2026). Each group's own weight is still fit toward it."""
    k = Xm.shape[1]
    keep = [i for i in range(k) if i not in DEF_IX]
    Xp = np.column_stack([Xm[:, keep], Xm[:, DEF_IX].sum(axis=1)])
    lw = np.concatenate([lower[keep], [0.0]])
    wp = nn_ridge(Xp, ym, np.zeros(Xp.shape[1]), 1e-6, lw)
    w = np.empty(k)
    w[keep] = wp[:-1]
    w[DEF_IX] = wp[-1]
    return w


def weights_fit(T, write=True, seed=20261202, boot_n=1000):
    """Market-implied priors (the same regression with the closing line in place of the result), then the real
    weights: ridge toward the market's, every group weight >= 0, the prior's strength from leave-one-season-out
    cross-validation on 2014-2025. 90% intervals from 1,000 bootstrap resamples of games."""
    T = T[T.season.isin(FIT_SEASONS)]
    lower = np.array([0.0] * len(WGROUPS) + [-np.inf])
    tm = T[T.mkt.notna()]
    Xm, ym = tm[XCOLS].to_numpy(), (tm.mkt - tm.pred).to_numpy()
    w_mkt = market_fit(Xm, ym, lower)
    X, y = T[XCOLS].to_numpy(), (T.margin - T.pred).to_numpy()
    cv = {}
    for lam in (0.0, 10.0, 30.0, 100.0, 300.0, 1000.0, 3000.0, 1e4, 1e5):
        err = 0.0
        for s in FIT_SEASONS:
            tr, te = T.season != s, T.season == s
            w = nn_ridge(X[tr.to_numpy()], y[tr.to_numpy()], w_mkt, lam, lower)
            err += float(np.sum((y[te.to_numpy()] - X[te.to_numpy()] @ w) ** 2))
        cv[lam] = err / len(T)
    lam = min(cv, key=cv.get)
    w = nn_ridge(X, y, w_mkt, lam, lower)
    # intervals: every resample refits the market's weights too, so a group whose market weight rests on a
    # handful of games carries that uncertainty (a fixed prior made 2024-25 safeties look known to +-0.02)
    rng = np.random.default_rng(seed)
    hasm = T.mkt.notna().to_numpy()
    ym_all = (T.mkt - T.pred).to_numpy()
    boot, bootm = [], []
    for _ in range(boot_n):
        i = rng.integers(0, len(T), len(T))
        im = i[hasm[i]]
        wm = market_fit(X[im], ym_all[im], lower)
        bootm.append(wm)
        boot.append(nn_ridge(X[i], y[i], wm, lam, lower))
    boot, bootm = np.array(boot).reshape(-1, len(XCOLS)), np.array(bootm).reshape(-1, len(XCOLS))
    if not boot_n:
        boot = bootm = np.tile(w, (2, 1))
    n_abs = {c: int(((T["x_" + c] != 0)).sum()) for c in WGROUPS}
    res = {"lambda": lam, "cv_mse": cv, "games": int(len(T)), "games_with_line": int(len(tm)),
           "weights": {c: {"w": float(w[i]), "lo90": float(np.quantile(boot[:, i], 0.05)), "hi90": float(np.quantile(boot[:, i], 0.95)),
                           "market": float(w_mkt[i]), "market_lo90": float(np.quantile(bootm[:, i], 0.05)),
                           "market_hi90": float(np.quantile(bootm[:, i], 0.95)), "games_with_absence": n_abs.get(c, int((T.bowl > 0).sum()))}
                       for i, c in enumerate(WGROUPS + ["bowl"])}}
    if write:
        # the shipped weights (state/avail_weights.json) are written by fullstrength, after check 4's fallback
        (OUT / "avail_weights.json").write_text(json.dumps(res, indent=1))
    return res


def fit():
    G = pd.read_parquet(wpath("avail_dg"))
    pf = WORK / "rating_preds_fs.parquet"
    preds = pd.read_parquet(pf if pf.exists() else WORK / "rating_preds.parquet")
    T = game_table(G, preds)
    res = weights_fit(T)
    t = pd.DataFrame(res["weights"]).T
    print("lambda", res["lambda"], "games", res["games"], "| cv", {k: round(v, 3) for k, v in res["cv_mse"].items()})
    print(t.round(3).to_string())


_HINDSIGHT = None


def hindsight_flags(G):
    """FIT ONLY (Adam, Dec 3 2026): each row of G flagged where a man absent from it is a 2014-2024 starter who came
    back that season to at least half his usual share (hindsight_injuries). Never a pregame input."""
    global _HINDSIGHT
    if _HINDSIGHT is None:
        _HINDSIGHT = hindsight_injuries()
    L = _HINDSIGHT
    return np.array([any((int(g), int(t), int(p)) in L for p in str(a).split())
                     for g, t, a in zip(G.game_id, G.team, G.absent)], bool)


def known_injury_fit(G, preds, w, exclude=None, boot_n=1000, seed=20261203):
    """Adam, Dec 3 2026: a separate weight for absences known to be injuries. ONE multiplier m across groups, not one
    per group: the fit labels exist only for offense (2014-2024: QB 777 team-game-groups, running game 1,088,
    receivers 923, returners 26; defenders have no 2014-2023 data and no hindsight labels), while the reports price
    defenders too. A group priced as a known injury counts m x its weight.
    Fit only on 2014-2024 games, on the groups where a starter out came back to at least half his usual share (the
    hindsight label, which never reaches a pregame input; live and in 2025-26 "known" comes from reports, injury notes
    or the manual file). The method is the weights': y = margin - full-strength prediction - the base absence term,
    z = the hindsight-flagged groups' weighted term, y = (m - 1) z; the market's (m - 1) from the same regression on
    the closing line; ridge toward it, m >= 0, the strength from leave-one-season-out cross-validation; 90% interval
    from bootstrap resamples of games, the market refit in each."""
    Gh = G.assign(known=hindsight_flags(G))
    T = game_table(Gh, preds)
    T = T[T.season.isin(KNOWN_FIT)]
    if exclude is not None:
        T = T[T.season != exclude]
    wv = np.array([w[c] for c in WGROUPS])
    mult = (1.0 + T.bowl * w["bowl"]).to_numpy()
    base = T[XCOLS[:-1]].to_numpy() @ wv * mult
    z = T[["xi_" + c for c in WGROUPS]].to_numpy() @ wv * mult
    keep = z != 0
    T, z, base = T[keep], z[keep], base[keep]
    Z = z[:, None]
    y = (T.margin - T.pred).to_numpy() - base
    ym = (T.mkt - T.pred).to_numpy() - base
    hasm = T.mkt.notna().to_numpy()
    lo = np.array([-1.0])
    c_mkt = float(nn_ridge(Z[hasm], ym[hasm], np.zeros(1), 1e-6, lo)[0])
    seas = T.season.to_numpy()
    cv = {}
    for lam in (0.0, 10.0, 30.0, 100.0, 300.0, 1000.0, 3000.0, 1e4, 1e5):
        err = 0.0
        for s in sorted(set(seas)):
            tr, te = seas != s, seas == s
            c = nn_ridge(Z[tr], y[tr], np.array([c_mkt]), lam, lo)
            err += float(np.sum((y[te] - Z[te] @ c) ** 2))
        cv[lam] = err / len(T)
    lam = min(cv, key=cv.get)
    c = float(nn_ridge(Z, y, np.array([c_mkt]), lam, lo)[0])
    res = {"m": 1.0 + c, "market": 1.0 + c_mkt, "lambda": lam, "cv_mse": cv, "games": int(len(T)),
           "games_with_line": int(hasm.sum()), "seasons": sorted(int(x) for x in set(seas))}
    if boot_n:
        rng = np.random.default_rng(seed)
        bc, bm = [], []
        for _ in range(boot_n):
            i = rng.integers(0, len(T), len(T))
            im = i[hasm[i]]
            cm = float(nn_ridge(Z[im], ym[im], np.zeros(1), 1e-6, lo)[0])
            bm.append(1.0 + cm)
            bc.append(1.0 + float(nn_ridge(Z[i], y[i], np.array([cm]), lam, lo)[0]))
        res.update(lo90=float(np.quantile(bc, 0.05)), hi90=float(np.quantile(bc, 0.95)),
                   market_lo90=float(np.quantile(bm, 0.05)), market_hi90=float(np.quantile(bm, 0.95)))
    return res


# ---------------------------------------------------------------- step 7: the full-strength rating
def team_dr(G, w, games_=None):
    """Per team-game: absence points by side (offence, defence, special teams), weights applied, bowls and the
    playoff at (1 + the bowl weight)."""
    D = team_dg(G, known_m(w))
    g = (games_ if games_ is not None else games())[["game_id", "season_type"]]
    D = D.merge(g, on="game_id", how="left")
    mult = 1.0 + np.where(D.season_type == 3, w.get("bowl", 0.0), 0.0)
    for side, grp in (("A_off", OFF_W), ("A_def", DEF_W), ("A_st", ST_W)):
        D[side] = mult * sum(w[c] * D[c] for c in grp)
    D["dR"] = D.A_off + D.A_def + D.A_st
    return D[["game_id", "team", "A_off", "A_def", "A_st", "dR"]]


def adjustments(G, w):
    """Rows for rating.run_fs: team i's offence row against j is lifted by what i's missing men cost its offence and
    lowered by what j's missing defenders gave it; special teams the same, net."""
    D = team_dr(G, w)
    tg = pd.read_parquet(WORK / "teamgame.parquet", columns=["game_id", "team", "opp", "filt"])
    tg = tg[tg.filt == "cfbd"].drop(columns="filt")
    x = tg.merge(D.add_prefix("i_").rename(columns={"i_game_id": "game_id", "i_team": "team"}), on=["game_id", "team"], how="left")
    x = x.merge(D.add_prefix("j_").rename(columns={"j_game_id": "game_id", "j_team": "opp"}), on=["game_id", "opp"], how="left").fillna(0.0)
    x["a_pts"] = -x.i_A_off + x.j_A_def
    x["a_st"] = -x.i_A_st + x.j_A_st
    return x[["game_id", "team", "a_pts", "a_st"]]


def fullstrength(iters=3):
    from . import rating
    G = pd.read_parquet(wpath("avail_dg"))
    preds = pd.read_parquet(WORK / "rating_preds.parquet")
    hist = []
    fb = json.loads((OUT / "avail_fallback.json").read_text()) if (OUT / "avail_fallback.json").exists() else []
    for it in range(iters):
        res = weights_fit(game_table(G, preds), write=True)
        w = {c: (v["market"] if c in fb else v["w"]) for c, v in res["weights"].items()}
        w[KNOWN_KEY] = known_injury_fit(G, preds, w, boot_n=0)["m"]
        (STATE_DIR / "avail_weights.json").write_text(json.dumps(w, indent=1))
        hist.append(w)
        print("iteration", it, {k: round(v, 3) for k, v in w.items()}, flush=True)
        preds, _ = rating.run_fs(adjustments(G, w))
    (OUT / "avail_iterations.json").write_text(json.dumps(hist, indent=1))
    res = weights_fit(game_table(G, preds), write=True)
    w = {c: (v["market"] if c in fb else v["w"]) for c, v in res["weights"].items()}
    ki = known_injury_fit(G, preds, w)
    w[KNOWN_KEY] = ki["m"]
    (OUT / "avail_known_injury.json").write_text(json.dumps(ki, indent=1))
    print("known-injury multiplier", {k: (round(v, 3) if isinstance(v, float) else v) for k, v in ki.items() if k != "cv_mse"})
    (STATE_DIR / "avail_weights.json").write_text(json.dumps(w, indent=1))
    # the published full-strength rating (and the refresh's prior, rating_state_fs.json) must be built with the
    # weights the live chances use. Until Dec 2 2026 the last run_fs used the previous pass's weights: the refresh
    # path (avail_seed.current) disagreed with history by 3e-5 points of rating, which is how it was found.
    rating.run_fs(adjustments(G, w))
    print("final", {c: round(v, 3) for c, v in w.items()}, "| fell back to the market:", fb)


# ---------------------------------------------------------------- step 8: held-out evaluation
def team_terms(G, w):
    """Per (game_id, team, weight group): the weighted points, capped and raw (raw > 0 is where the cap bound)."""
    f = np.where(_known(G), known_m(w), 1.0)          # a known injury's group counts at the multiplier
    G = G.assign(wg=G.group.map(lambda g: WEIGHT_GROUP.get(g, g)), dG=G.dG * f, dG_raw=G.dG_raw * f)
    t = G.groupby(["season", "game_id", "team", "wg"]).agg(dG=("dG", "sum"), dG_raw=("dG_raw", "sum"),
                                                          n_abs=("n_absent", "sum"), n_st=("n_absent_starters", "sum")).reset_index()
    t["wt"] = t.wg.map(w).fillna(0.0)
    return t


def holdout():
    """Leave-one-season-out, 2014-2025, then 2026 to date as the final holdout. For each held-out season: the
    fill-in prior is refit without it (its alpha is the full-sample choice), that season's ΔG recomputed with it,
    the weights refit without it, and the full-strength chain rerun with those weights. Predictions for the held-out
    season use nothing fit on it. Writes WORK/avail_holdout.parquet (one row per held-out game) and
    WORK/avail_holdout_terms.parquet (team x group terms, for the results test)."""
    from . import rating
    F, lg = fillin_table()
    alphas = json.loads((OUT / "avail_prior.json").read_text())
    P = pd.read_parquet(wpath("avail_participation"))
    R = pd.read_parquet(SCRATCH / f"game_rows{TAG}.parquet")
    G0 = pd.read_parquet(wpath("avail_dg"))
    pfs = pd.read_parquet(WORK / "rating_preds_fs.parquet")
    p0 = pd.read_parquet(WORK / "rating_preds.parquet")[["game_id", "pred"]].rename(columns={"pred": "pred_today"})
    Tg = game_table(G0, pfs)
    games_out, terms_out = [], []
    for s in FIT_SEASONS + [LAST]:
        m_s, _, _ = prior_models(F, lg, exclude=s, alphas=alphas)
        Ps = P[P.season.isin([s - 1, s])]
        G_s = dg(Ps, R, models=m_s, write=False)
        G_s = G_s[G_s.season == s]
        # check 4's fallback, inside every fold: a group that did not earn its place takes the fold's market weight
        fb = json.loads((OUT / "avail_fallback.json").read_text()) if (OUT / "avail_fallback.json").exists() else []
        res = weights_fit(Tg[Tg.season != s] if s != LAST else Tg, write=False, boot_n=0)
        w = {c: (v["market"] if c in fb else v["w"]) for c, v in res["weights"].items()}
        w[KNOWN_KEY] = known_injury_fit(G0, pfs, w, exclude=s, boot_n=0)["m"]     # 2014-2024 hindsight, the fold left out
        Gall = pd.concat([G0[G0.season != s], G_s])
        ps, _ = rating.run_fs(adjustments(Gall, w), write=False)
        T = game_table(G_s, ps[ps.season == s])
        T = T[T.season == s].merge(p0, on="game_id", how="left")
        wv = np.array([w[c] for c in WGROUPS])
        T["adj"] = (T[XCOLS[:-1]].to_numpy() @ wv + (known_m(w) - 1.0) * (T[["xi_" + c for c in WGROUPS]].to_numpy() @ wv)) \
            * (1.0 + T.bowl * w["bowl"])
        T["pred_adj"] = T.pred + T.adj
        T["w_json"] = json.dumps(w)
        T["fallback"] = json.dumps(fb)
        games_out.append(T)
        terms_out.append(team_terms(G_s, w).assign(bowlw=w["bowl"]))
        print(s, "games", len(T), "w", {k: round(v, 2) for k, v in w.items()}, flush=True)
    H = pd.concat(games_out, ignore_index=True)
    H.to_parquet(WORK / "avail_holdout.parquet", index=False)
    pd.concat(terms_out, ignore_index=True).to_parquet(WORK / "avail_holdout_terms.parquet", index=False)


def _ll(p, y):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def _paired(a, b, rng, n=2000):
    """Mean of a - b and its 90% interval, resampling games."""
    d = np.asarray(a) - np.asarray(b)
    if len(d) == 0:
        return (np.nan, np.nan, np.nan)
    m = np.array([d[rng.integers(0, len(d), len(d))].mean() for _ in range(n)])
    return (float(d.mean()), float(np.quantile(m, 0.05)), float(np.quantile(m, 0.95)))


RESULT_BINS = [-np.inf, -4.0, -2.0, -1.0, -0.25, -1e-9, 1e-9, np.inf]


def results_table(Z, xcol, rcol, ycol):
    """Adam's results test (Dec 2 2026), replacing the 2% cap bar: team-games binned by the raw predicted loss
    (raw > 0 is where the cap bound, so the prediction there is 0); in each bin the mean predicted loss against
    the mean actual residual. Passes if the bins jointly agree: chi-square of (actual - predicted) / se over the
    bins, p > 0.10."""
    from scipy.stats import chi2
    Z = Z[Z[rcol] != 0].copy()
    Z["bin"] = pd.cut(Z[rcol], RESULT_BINS)
    b = Z.groupby("bin", observed=True).agg(team_games=(ycol, "size"), predicted=(xcol, "mean"), actual=(ycol, "mean"),
                                           sd=(ycol, "std")).reset_index()
    b = b[b.team_games >= 10]
    b["se"] = b.sd / np.sqrt(b.team_games)
    b["z"] = (b.actual - b.predicted) / b.se
    stat = float((b.z ** 2).sum())
    pval = float(chi2.sf(stat, len(b))) if len(b) else np.nan
    return b.drop(columns="sd"), stat, pval


def results_frame(H, TT, S):
    """The results test's rows: one per team-game and weight group, x the priced term (capped), r the raw one, y
    what happened net of everything predicted except this term. S is the team-side frame report() builds."""
    S2 = S.merge(TT.assign(mult=1.0).merge(H[["game_id", "bowl"]], on="game_id").assign(
        x=lambda d: d.wt * d.dG * (1 + d.bowl * d.bowlw), r=lambda d: d.wt * d.dG_raw * (1 + d.bowl * d.bowlw)),
        on=["game_id", "team"], how="inner")
    S2["y"] = S2.margin - S2.pred_adj + S2.x          # what happened, net of everything predicted except this term
    return S2


def team_sides(H, TT):
    """report()'s team-side frame: each game twice, from each team's side."""
    from scipy.stats import norm
    side = []
    for hs, sgn in (("home", 1), ("away", -1)):
        z = H[["game_id", hs, "margin", "pred_today", "pred_adj", "sigma", "season"]].rename(columns={hs: "team"})
        z["margin"], z["pred_today"], z["pred_adj"] = sgn * z.margin, sgn * z.pred_today, sgn * z.pred_adj
        side.append(z)
    return pd.concat(side)


POOLED_BINS = [-np.inf, -1.0, -0.25, -1e-9, 1e-9, np.inf]   # the pooled variant: every predicted loss past a point in one bin


def results_on(Z, label):
    """Adam's results test on a chosen set of team-game-groups Z (rows of results_frame), three ways, at the team
    total: the standard bins (RESULT_BINS, cells under 10 team-games dropped), the pooled bins (POOLED_BINS: the
    big predicted losses, too few for a bin each, in one) and the slope of what happened on what was priced
    (1 = priced right; ordinary least squares, 90% interval). Plus the held-out log-loss of those team-games' games."""
    global RESULT_BINS
    from scipy.stats import norm
    tot = Z.groupby(["game_id", "team"]).agg(x=("x", "sum"), margin=("margin", "first"), pred_adj=("pred_adj", "first"),
                                              sigma=("sigma", "first")).reset_index()
    tot["y"] = tot.margin - tot.pred_adj + tot.x
    b1, s1, p1 = results_table(tot, "x", "x", "y")
    keep = RESULT_BINS
    RESULT_BINS = POOLED_BINS
    try:
        b2, s2, p2 = results_table(tot, "x", "x", "y")
    finally:
        RESULT_BINS = keep
    t = tot[tot.x != 0]
    X = np.column_stack([np.ones(len(t)), t.x])
    beta = np.linalg.lstsq(X, t.y.to_numpy(), rcond=None)[0]
    e = t.y.to_numpy() - X @ beta
    se = float(np.sqrt((e @ e / max(len(t) - 2, 1)) * np.linalg.inv(X.T @ X)[1, 1])) if len(t) > 2 else np.nan
    ll = float(np.mean(_ll(norm.cdf(tot.pred_adj / tot.sigma), (tot.margin > 0).astype(float))))
    return dict(test=label, team_games=int(len(t)), p_standard=p1, bins_standard=len(b1), p_pooled=p2, bins_pooled=len(b2),
                slope=float(beta[1]), slope_lo90=float(beta[1] - 1.645 * se), slope_hi90=float(beta[1] + 1.645 * se),
                logloss=ll), pd.concat([b1.assign(test=label, bins="standard"), b2.assign(test=label, bins="pooled")])


def _frame():
    H = pd.read_parquet(WORK / "avail_holdout.parquet")
    H = H[H.pred_today.notna() & H.pred.notna()]
    TT = pd.read_parquet(WORK / "avail_holdout_terms.parquet")
    S = team_sides(H, TT)
    return H, TT, results_frame(H, TT, S)


def _hit(D, listed):
    D = D.copy()
    D["wg"] = D.group.map(lambda g: WEIGHT_GROUP.get(g, g))
    return {(int(r.game_id), int(r.team), r.wg) for r in D.itertuples()
            if any((int(r.game_id), int(r.team), int(p)) in listed for p in str(r.absent).split())}


def results_injury_hindsight():
    """Adam's diagnostic (Dec 3 2026), 2014-2024, today's model, a check only: starter absences where the man came
    back later that season to at least half his usual share (an injury in hindsight; the label never feeds the
    model). Does the model underprice them the way it underprices reported absences? Offense only (defenders start
    in 2024; 2024 included)."""
    listed = hindsight_injuries()
    D = pd.read_parquet(WORK / "avail_dg.parquet")
    D = D[D.season.between(2014, 2024) & (D.n_absent > 0)]
    hit = _hit(D, listed)
    H, TT, S2 = _frame()
    Z = S2[[k in hit for k in zip(S2.game_id.astype(int), S2.team.astype(int), S2.wg)]]
    r, b = results_on(Z, "2014-2024: starters out who came back (injury in hindsight)")
    print(f"absences: {len(listed)}, team-game-groups: {len(hit)}")
    return r, b


def hindsight_injuries():
    """2014-2024, offense: (game_id, team, pid) of a starter (when he last played) absent, who played again later
    that season with at least half his usual share (median of his last four games before). For a check only."""
    P = pd.read_parquet(wpath("avail_participation"), columns=["season", "game_id", "team", "group", "pid", "rank", "status", "date", "got", "N"])
    P = P[P.season.between(2014, 2024) & P.group.isin(OFF_GROUPS)].sort_values(["date", "game_id"])
    listed = set()
    for (y, t, g, p), x in P.groupby(["season", "team", "group", "pid"], sort=False):
        st, sh = x.status.to_numpy(), (x.got / x.N.where(x.N > 0)).to_numpy()
        rk = x["rank"].to_numpy()
        gid = x.game_id.to_numpy()
        played = [i for i in range(len(x)) if st[i] == "played" and sh[i] == sh[i]]
        for i in range(len(x)):
            if st[i] != "absent":
                continue
            before = [j for j in played if j < i]
            after = [j for j in played if j > i]
            if not before or not after:
                continue
            j0 = before[-1]
            if rk[j0] > STARTERS.get(g, 2):           # a starter when he last played
                continue
            usual = float(np.median([sh[j] for j in before[-4:]]))
            if usual > 0 and sh[after[0]] >= 0.5 * usual:
                listed.add((int(gid[i]), int(t), int(p)))
    return listed


def report():
    from scipy.stats import norm
    rng = np.random.default_rng(20261202)
    H = pd.read_parquet(WORK / "avail_holdout.parquet")
    H = H[H.pred_today.notna() & H.pred.notna()]      # a game today's file never predicted is compared nowhere
    TT = pd.read_parquet(WORK / "avail_holdout_terms.parquet")
    H["y"] = (H.margin > 0).astype(float)
    for k, c in (("today", "pred_today"), ("fs", "pred"), ("adj", "pred_adj")):
        H["p_" + k] = norm.cdf(H[c] / H.sigma)
        H["ll_" + k] = _ll(H["p_" + k], H.y)
        H["br_" + k] = (H["p_" + k] - H.y) ** 2
    ab = TT[TT.n_abs > 0]
    any_abs = set(ab.game_id)
    qb = set(ab[(ab.wg == "QB") & (ab.n_st > 0)].game_id)
    multi = set(ab[ab.n_abs >= 2].game_id)
    subsets = {"all": H.index == H.index, "any absence": H.game_id.isin(any_abs), "QB change": H.game_id.isin(qb),
               "2+ out in one group": H.game_id.isin(multi), "bowls and playoff": H.bowl > 0,
               "no absences": ~H.game_id.isin(any_abs)}
    rows = []
    for name, m in subsets.items():
        for part, mm in (("2014-2025 LOSO", m & (H.season < LAST)), ("2026 to date", m & (H.season == LAST))):
            h = H[mm]
            if not len(h):
                continue
            d_ll = _paired(h.ll_adj, h.ll_today, rng)
            d_br = _paired(h.br_adj, h.br_today, rng)
            rows.append(dict(subset=name, holdout=part, games=len(h), ll_today=h.ll_today.mean(), ll_fs=h.ll_fs.mean(),
                             ll_adj=h.ll_adj.mean(), d_ll=d_ll[0], d_ll_lo=d_ll[1], d_ll_hi=d_ll[2],
                             br_today=h.br_today.mean(), br_adj=h.br_adj.mean(), d_br=d_br[0], d_br_lo=d_br[1], d_br_hi=d_br[2]))
    acc = pd.DataFrame(rows)
    # check 8: the full-strength rating alone (no ΔR) against today's rating
    fs_rows = []
    for part, mm in (("2014-2025 LOSO", H.season < LAST), ("2026 to date", H.season == LAST)):
        h = H[mm]
        d = _paired(h.ll_fs, h.ll_today, rng)
        fs_rows.append(dict(holdout=part, games=len(h), ll_today=h.ll_today.mean(), ll_fs=h.ll_fs.mean(), d_ll=d[0], lo=d[1], hi=d[2],
                            mae_today=(h.margin - h.pred_today).abs().mean(), mae_fs=(h.margin - h.pred).abs().mean()))
    fsr = pd.DataFrame(fs_rows)
    # check 3: calibration by decile of the adjusted probability (home side)
    H["dec"] = pd.qcut(H.p_adj, 10, labels=False)
    cal = H.groupby("dec").agg(games=("y", "size"), predicted=("p_adj", "mean"), actual=("y", "mean")).reset_index()
    cal["se"] = np.sqrt(cal.predicted * (1 - cal.predicted) / cal.games)
    from scipy.stats import chi2 as _c2
    cal_p = float(_c2.sf(float((((cal.actual - cal.predicted) / cal.se) ** 2).sum()), len(cal)))
    cal["chi2_p_all_deciles"] = cal_p
    # check 4: every group earns its place: held-out log-loss with the group's term removed
    W_ = H.w_json.map(json.loads)
    mult = 1.0 + H.bowl * W_.map(lambda w: w["bowl"])
    earn = []
    for c in WGROUPS:
        wc = W_.map(lambda w: w[c])
        mi = W_.map(known_m)
        h = H[H["x_" + c] != 0]
        if not len(h):
            continue
        xi = h["xi_" + c] if "xi_" + c in h else 0.0
        without = h.pred_adj - ((h["x_" + c] + (mi[h.index] - 1.0) * xi) * wc[h.index] * mult[h.index])
        ll_wo = _ll(norm.cdf(without / h.sigma), h.y)
        d = _paired(h.ll_adj, ll_wo, rng)
        earn.append(dict(group=c, games=len(h), d_ll=d[0], lo=d[1], hi=d[2], earns=bool(d[0] <= 0)))
    earn = pd.DataFrame(earn)
    # check 5: stacking table, team-games by the most men out in any one group
    side = []
    for hs, sgn in (("home", 1), ("away", -1)):
        z = H[["game_id", hs, "margin", "pred_today", "pred_adj", "sigma", "season"]].rename(columns={hs: "team"})
        z["margin"], z["pred_today"], z["pred_adj"] = sgn * z.margin, sgn * z.pred_today, sgn * z.pred_adj
        side.append(z)
    S = pd.concat(side)
    mx = TT.groupby(["game_id", "team"]).n_abs.max().rename("most_out").reset_index()
    S = S.merge(mx, on=["game_id", "team"], how="left").fillna({"most_out": 0})
    S["k"] = S.most_out.clip(upper=3).astype(int)
    S["won"] = (S.margin > 0).astype(float)
    S["p_today"], S["p_adj"] = norm.cdf(S.pred_today / S.sigma), norm.cdf(S.pred_adj / S.sigma)
    stack = S.groupby("k").agg(team_games=("won", "size"), won=("won", "mean"), p_today=("p_today", "mean"),
                               p_adj=("p_adj", "mean"), margin=("margin", "mean"), pred_today=("pred_today", "mean"),
                               pred_adj=("pred_adj", "mean")).reset_index()
    # check 9 (internal only): the gap to the closing line
    L = H[H.mkt.notna()]
    qbm = L.game_id.isin(qb)
    line = pd.DataFrame([dict(subset=n, games=int(m.sum()), mae_today=float((L.pred_today - L.mkt)[m].abs().mean()),
                              mae_adj=float((L.pred_adj - L.mkt)[m].abs().mean()),
                              mse_today=float(((L.pred_today - L.mkt)[m] ** 2).mean()), mse_adj=float(((L.pred_adj - L.mkt)[m] ** 2).mean()))
                         for n, m in (("all", L.index == L.index), ("QB change", qbm), ("any absence", L.game_id.isin(any_abs)))])
    line["mse_gap_closed"] = 1 - line.mse_adj / line.mse_today
    # Adam's results test: per weight group and for the team total, team-games, held out
    S2 = results_frame(H, TT, S)
    res_rows, res_bins = [], []
    for c in WGROUPS:
        for era, z in (("all", S2[S2.wg == c]), ("starter absent", S2[(S2.wg == c) & (S2.n_st > 0)])):
            if c not in OFF_W and era != "all":
                continue
            b, stat, pv = results_table(z, "x", "r", "y")
            res_rows.append(dict(group=c, absences=era, team_games=int((z.r != 0).sum()), chi2=stat, bins=len(b), p=pv,
                                 passes=bool(pv > 0.10) if np.isfinite(pv) else None))
            res_bins.append(b.assign(group=c, absences=era))
    tot = S2.groupby(["game_id", "team"]).agg(x=("x", "sum"), r=("r", lambda s: s.clip(upper=0).sum() + 0.0),
                                              margin=("margin", "first"), pred_adj=("pred_adj", "first")).reset_index()
    tot["y"] = tot.margin - tot.pred_adj + tot.x
    b, stat, pv = results_table(tot, "x", "x", "y")
    res_rows.append(dict(group="TEAM TOTAL", absences="all", team_games=int((tot.x != 0).sum()), chi2=stat, bins=len(b), p=pv, passes=bool(pv > 0.10)))
    res_bins.append(b.assign(group="TEAM TOTAL", absences="all"))
    results = pd.DataFrame(res_rows)
    if len(earn) and H.fallback.iloc[0] == "[]":     # decided once, on the run with every group's own weight
        (OUT / "avail_fallback.json").write_text(json.dumps(sorted(earn[~earn.earns].group.tolist())))
    out = {"accuracy": acc, "fullstrength_vs_today": fsr, "calibration": cal, "groups_earn": earn, "stacking": stack, "closing_line": line,
           "results_test": results, "results_bins": pd.concat(res_bins)}
    for k, v in out.items():
        v.to_csv(OUT / f"avail_check_{k}.csv", index=False)
        print("\n==", k)
        print(v.round(4).to_string(index=False))


def cap_causes():
    """Why the cap binds (Adam, Dec 2 2026): every team-game where a starter was absent, sorted into one cause by
    what the record shows, in this order:
      platoon      the next man's recent share of the group was at least half the starter's: two men shared it
      season over  the starter never played for the team again that season (season-ending injury, left the team)
      job lost     he played again but never got back to half his usual share (benched, demoted)
      short        he came back to at least half his usual share (an injury or suspension of a few games)
    The cause uses games after this one, so it describes, it never feeds a prediction."""
    P = pd.read_parquet(wpath("avail_participation"))
    G = pd.read_parquet(wpath("avail_dg"))
    G = G[G.n_absent_starters > 0].copy()
    P = P.sort_values(["season", "team", "group", "date"])
    P["frac"] = np.where(P.N > 0, P.got / P.N, np.nan)
    later = {}
    for (y, team, grp, pid), x in P[P.status == "played"].groupby(["season", "team", "group", "pid"]):
        later[(y, team, grp, pid)] = (x.date.to_numpy(), x.frac.to_numpy())
    key = P.set_index(["game_id", "team", "group", "pid"])
    rows = []
    for r in G.itertuples(index=False):
        ab = [int(p) for p in r.absent.split()] if r.absent else []
        try:
            g = key.loc[(r.game_id, r.team, r.group)].sort_values("rank")
        except KeyError:
            continue
        st = [p for p in g.index[:STARTERS[r.group]] if p in ab]
        if not st:
            continue
        p = st[0]
        me = g.loc[p]
        nxt = g[(~g.index.isin(ab)) & (g["rank"] > me["rank"])]
        usual = me.lam / me.N if me.N > 0 else np.nan
        if r.group not in DEF_GROUPS and len(nxt) and nxt.order_key.iloc[0] >= 0.5 * me.order_key:
            cause = "platoon"
        else:
            d, f = later.get((r.season, r.team, r.group, p), (np.array([]), np.array([])))
            fut = f[d > me.date] if len(d) else f
            if not len(fut):
                cause = "season over"
            elif r.group in DEF_GROUPS or not np.isfinite(usual) or usual <= 0:
                cause = "short"
            elif np.nanmax(fut) >= 0.5 * usual:
                cause = "short"
            else:
                cause = "job lost"
        rows.append((r.season, r.game_id, r.team, r.group, cause, r.dG_raw > 0, bool(me.seeded)))
    C = pd.DataFrame(rows, columns=["season", "game_id", "team", "group", "cause", "binds", "first_game_from_last_season"])
    t = C.groupby(["group", "cause"]).agg(team_games=("binds", "size"), binds=("binds", "mean")).reset_index()
    tot = C.groupby("cause").agg(team_games=("binds", "size"), binds=("binds", "mean")).reset_index().assign(group="ALL")
    t = pd.concat([t, tot])
    t.to_csv(OUT / "avail_cap_causes.csv", index=False)
    print(t.pivot(index="group", columns="cause", values="binds").round(3).to_string())
    print(t.pivot(index="group", columns="cause", values="team_games").fillna(0).astype(int).to_string())
    print("seeded from last season:", C.groupby("first_game_from_last_season").binds.agg(["size", "mean"]).round(3).to_dict())


def rows_cache(R):
    R.to_parquet(SCRATCH / f"game_rows{TAG}.parquet", index=False)


def rows():
    """The per-player game rows every rate is built from (2009 on), kept in the scratch folder."""
    R = game_rows()
    R.to_parquet(SCRATCH / f"game_rows{TAG}.parquet", index=False)
    print("game rows:", len(R), "| seasons", int(R.season.min()), "-", int(R.season.max()))


# ---------------------------------------------------------------- step 9: live, before kickoff
N_SCEN = 2000                     # scenario draws per team-game (the brief's minimum)


def live_frame(P=None, R=None):
    """The upcoming rows with everything group_dg needs: rate, share, Nexp/Dexp, envc."""
    P = pd.read_parquet(wpath("avail_participation")) if P is None else P
    R = pd.read_parquet(SCRATCH / f"game_rows{TAG}.parquet") if R is None else R
    U = P[P.status == "upcoming"].copy()
    X = rates_for(U, R)
    U = U.merge(X[["game_id", "group", "pid", "rate", "pre_n", "prior", "envc"]], on=["game_id", "group", "pid"], how="left")
    ne, de = expected_n(P)
    return U.merge(ne, on=["game_id", "team", "group"], how="left").merge(de, on=["game_id", "team"], how="left")


def scenario_dr(U, probs, w=None, n=N_SCEN, seed=20261202, bowl=False):
    """One team-game's ΔR (points) over n scenario draws. `U`: that team-game's upcoming rows (live_frame).
    `probs`: {pid: P(out)}. Each man is drawn once per scenario and the draw applies to every group he is listed in
    (a quarterback out is out of the QB-run chain too). Returns (draws, solo) where solo[pid] is the ΔR with only him
    out: how much each one moves it."""
    w = w or json.loads((STATE_DIR / "avail_weights.json").read_text())
    rr = json.loads((STATE_DIR / "avail_refill.json").read_text())
    rep, M = repl_rates(), load_prior()
    mult = 1.0 + (w.get("bowl", 0.0) if bowl else 0.0)
    pids = [p for p, q in probs.items() if q > 0 and p in set(U.pid)]
    rng = np.random.default_rng(seed)
    D = rng.random((n, len(pids))) < np.array([probs[p] for p in pids])[None, :] if pids else np.zeros((n, 0), bool)
    groups = {g: x.sort_values("rank") for g, x in U.groupby("group")}
    cache = {}

    def price(outset):
        if outset in cache:
            return cache[outset]
        tot = 0.0
        for g, x in groups.items():
            wg = w.get(WEIGHT_GROUP.get(g, g), 0.0)
            if not wg:
                continue
            ab = x.pid.isin(outset).to_numpy()
            if not ab.any():
                continue
            raw, _, _ = group_dg(x, ab, g, rr, rep, M)
            if "known_inj" in x and x.known_inj.to_numpy()[ab].any():
                wg *= known_m(w)                          # a known injury's group, as in history (dg's G.known)
            tot += wg * min(0.0, raw)
        cache[outset] = mult * tot
        return cache[outset]

    draws = np.array([price(frozenset(np.array(pids)[row].tolist())) for row in D]) if pids else np.zeros(n)
    solo = {p: price(frozenset([p])) for p in pids}
    return draws, solo


def site_table(seasons=None, L=None, F=None):
    """What the pages show (1.4.0), one row per team-game, written to WORK/avail_site.parquet:
      finished games   kind "past": the team's ΔR (points, weights applied, bowls at 1 + the bowl weight) from the men
                       who actually missed it, and per group [group, points, [ids out]]
      the next game    kind "live": the mean ΔR over the scenario draws, the draws themselves, and per listed man
                       [id, chance out, points if out alone, source]
    Kickers and punters are listed where they are out but carry no points (AVAILABILITY.md)."""
    from . import avail_live as AL
    w = json.loads((STATE_DIR / "avail_weights.json").read_text())
    G = pd.read_parquet(wpath("avail_dg"))
    if seasons is not None:
        G = G[G.season.isin(seasons)]
    gm = games()[["game_id", "season_type"]]
    G = G.merge(gm, on="game_id", how="left")
    G["wg"] = G.group.map(lambda g: WEIGHT_GROUP.get(g, g))
    G["pts"] = (G.wg.map(w).fillna(0.0) * G.dG * np.where(_known(G), known_m(w), 1.0)
                * (1.0 + np.where(G.season_type == 3, w.get("bowl", 0.0), 0.0)))
    rows = []
    for (y, gid, team), x in G.groupby(["season", "game_id", "team"], sort=False):
        det = []
        for wg, z in x.groupby("wg"):
            ids = sorted({int(p) for a in z.absent for p in str(a).split()})
            if ids:
                det.append([wg, round(float(z.pts.sum()), 2) + 0.0, ids])
        rows.append((int(y), int(gid), int(team), "past", round(float(x.pts.sum()), 2), None, json.dumps(det)))
    L = AL.live_probs() if L is None else L
    F = live_frame() if F is None else F
    for (gid, team), u in F.groupby(["game_id", "team"]):
        if seasons is not None and int(u.season.iloc[0]) not in seasons:
            continue
        pr = L[(L.game_id == gid) & (L.team == team)]
        st = int(gm.set_index("game_id").season_type.get(gid, 2))
        draws, solo = scenario_dr(u, dict(zip(pr.pid, pr.p_out)), w=w, bowl=st == 3, seed=[int(team), 0, 20261202])
        det = [[int(q.pid), round(float(q.p_out), 2), round(float(solo.get(q.pid, 0.0)), 2) + 0.0, q.source] for q in pr.itertuples()]
        rows.append((int(u.season.iloc[0]), int(gid), int(team), "live", round(float(draws.mean()), 2),
                     np.round(draws, 2).tolist(), json.dumps(det)))
    T = pd.DataFrame(rows, columns=["season", "game_id", "team", "kind", "dR", "draws", "detail"])
    T.to_parquet(wpath("avail_site"), index=False)
    print("site rows:", T.kind.value_counts().to_dict())
    return T


def leak_test(n_slates=10, per=5, seed=20261202):
    """Check 1 (BUILD 6.1), black box. Pick kickoff slates (one timestamp, several FBS games: ten at random from the
    2015-2025 regular seasons, the first two of 2014 and of 2024, and two 2025 slates whose availability reports
    listed men out, where the known-injury rule moves men back to their old place); for each, re-read EVERY input file with all rows dated at or after that kickoff deleted, except the
    slate's own games, whose numbers are scrambled (each float column x U(0.5, 1.5)). Rebuild participation and
    the player-game rows from that, and require every pregame input of the slate's games to be unchanged: each
    man's depth-order key and rank, his rate (numerator, opportunities, team context, prior, rate), the group's
    expected volume and the defence's expected plays. Anything that read a later game, or the game itself, moves.
    Not covered here, by design: the season roster (position, class, stars: known before a season) and the fitted
    constants (prior coefficients, weights), which the held-out checks refit per season."""
    import pandas as _pd
    from pathlib import Path as _P
    rng = np.random.default_rng(seed)
    real_read, real_write = _pd.read_parquet, _pd.DataFrame.to_parquet
    _pd.DataFrame.to_parquet = lambda *a, **k: None          # never overwrite the real tables while testing
    try:
        gall = real_read(WORK / "games.parquet")
        gdate = dict(zip(gall.game_id, _pd.to_datetime(gall.date, utc=True)))

        def inputs(P, R):
            for F in (P, R):         # an empty defender frame (a slate before 2024) concatenates as object columns
                for c in ("season", "team", "game_id", "pid"):
                    F[c] = F[c].astype("int64")
                F["group"] = F.group.astype(str)
                for c in ("n", "adj", "epa", "rank", "share", "lam", "got", "N", "order_key"):
                    if c in F.columns:
                        F[c] = pd.to_numeric(F[c], errors="coerce").astype(float)
                F["date"] = pd.to_datetime(F.date, utc=True)
            X = rates_for(P, R)
            ne, de = expected_n(P)
            k = ["game_id", "team", "group", "pid"]
            a = P[k + ["rank", "order_key"]].merge(X[k + ["pre_adj", "pre_n", "envc", "prior", "rate"]], on=k, how="left")
            a = a.merge(ne, on=["game_id", "team", "group"], how="left").merge(de, on=["game_id", "team"], how="left")
            return a

        base = inputs(participation(), game_rows())
        g = games()
        g = g[g.season.between(2014, 2025) & (g.season_type == 2) & g.home_fbs & g.away_fbs]
        have = set(base.game_id)
        g = g[g.game_id.isin(have)]
        slates = g.groupby("date").game_id.apply(list)
        slates = slates[slates.map(len) >= per]
        ys = _pd.to_datetime(_pd.Series(slates.index), utc=True).dt.year.to_numpy()
        rand = np.flatnonzero(ys >= 2015)
        pick = list(rand[rng.choice(len(rand), size=n_slates, replace=False)])
        # and the first two full slates of each group's first season, where there is no earlier season to lean on
        # (2014: everything, QB runs as their own chain; 2024: the defenders). Added Dec 2 2026 after 2024 failed.
        pick += list(np.flatnonzero(ys == 2014)[:2]) + list(np.flatnonzero(ys == 2024)[:2])
        # and two slates where a known injury moves a man back to his old place (Adam, Dec 3 2026: known before
        # kickoff, from a pregame report or an earlier game's injury note): two 2025 slates with Big 12 or ACC
        # games whose reports listed men out, those games first among the five
        rep = real_read(WORK / "avail_reports.parquet", columns=["game_id", "pid", "midweek", "gameday"])
        rep = rep[rep.pid.notna() & (rep.midweek.isin(REPORT_OUT_MIDWEEK) | rep.gameday.isin(REPORT_OUT_GAMEDAY))]
        rg = set(rep.game_id.astype(int))
        cand = [j for j in np.flatnonzero(ys == 2025) if sum(x in rg for x in slates.iloc[j]) >= 2]
        inj_pick = [cand[len(cand) // 3], cand[2 * len(cand) // 3]] if len(cand) >= 2 else []
        pick = [j for j in pick if j not in inj_pick] + inj_pick
        rows_, bad = [], []
        for j in pick:
            if j in inj_pick:
                first = [x for x in slates.iloc[j] if x in rg][:per]
                more = [x for x in slates.iloc[j] if x not in first]
                gids = first + list(rng.choice(more, size=max(0, per - len(first)), replace=False)) if more else first
                T = slates.index[j]
            else:
                T, gids = slates.index[j], list(rng.choice(slates.iloc[j], size=per, replace=False))
            T = _pd.Timestamp(T)
            T = T.tz_localize("UTC") if T.tzinfo is None else T

            def rp(path, *a, **k):
                df = real_read(path, *a, **k)
                name = _P(str(path)).name
                # the model's own tables are rebuilt, not read; the availability reports are an input (Dec 3 2026)
                if (name.startswith("avail_") and name != "avail_reports.parquet") or "game_id" not in df.columns and "date" not in df.columns:
                    return df
                if "game_id" in df.columns:          # one clock for every file: the game's own kickoff
                    d = df.game_id.map(gdate)
                    if "date" in df.columns:
                        d = d.fillna(_pd.to_datetime(df.date, utc=True))
                else:
                    d = _pd.to_datetime(df.date, utc=True)
                mine = df.game_id.isin(gids) if "game_id" in df.columns else _pd.Series(False, index=df.index)
                df = df[((d < T) | mine).fillna(False).to_numpy()].copy()
                if "game_id" in df.columns:
                    m = df.game_id.isin(gids).to_numpy()
                    for c in df.columns:
                        if df[c].dtype.kind == "f" and c not in ("season", "pid"):
                            v = df[c].to_numpy().copy()
                            v[m] = v[m] * rng.uniform(0.5, 1.5, m.sum())
                            df[c] = v
                return df
            _pd.read_parquet = rp
            try:
                cut = inputs(participation(), game_rows())
            finally:
                _pd.read_parquet = real_read
            k = ["game_id", "team", "group", "pid"]
            A = base[base.game_id.isin(gids)].merge(cut[cut.game_id.isin(gids)], on=k, how="outer", suffixes=("", "_cut"), indicator=True)
            miss = A[A._merge != "both"]
            for c in ["rank", "order_key", "pre_adj", "pre_n", "envc", "prior", "rate", "Nexp", "Dexp"]:
                x, y = A[c].astype(float), A[c + "_cut"].astype(float)
                diff = ~(np.isclose(x, y, rtol=1e-9, atol=1e-9) | (x.isna() & y.isna()))
                diff &= (A._merge == "both").to_numpy()
                if diff.any():
                    bad.append((str(T), c, int(diff.sum()), A.loc[diff].group.value_counts().to_dict(),
                                float(np.nanmax(np.abs((x - y)[diff]))), A.loc[diff, k].head(2).to_dict("records")))
            if len(miss):
                bad.append((str(T), "listed players differ", len(miss), miss[k + ["_merge"]].head(3).to_dict("records")))
            rows_.append({"kickoff": str(T), "games": len(gids), "player_rows": int((A._merge == "both").sum()), "ok": not any(b[0] == str(T) for b in bad)})
            print(rows_[-1], flush=True)
    finally:
        _pd.DataFrame.to_parquet = real_write
    out = _pd.DataFrame(rows_)
    out.to_csv(OUT / "avail_check_leakage.csv", index=False)
    for b in bad:
        print("LEAK", b)
    print("games", int(out.games.sum()), "| slates passing", int(out.ok.sum()), "of", len(out))
    return out, bad


def main(argv):
    {"participation": participation, "prior": prior, "refill": refill, "dg": dg, "fit": fit, "fullstrength": fullstrength,
     "holdout": holdout, "report": report, "causes": cap_causes, "rows": rows,
     "site": site_table, "leak": leak_test}[argv[0]]()


if __name__ == "__main__":
    main(sys.argv[1:])
