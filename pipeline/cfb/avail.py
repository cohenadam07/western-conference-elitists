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
OFF_GROUPS = ["QB", "RUSH", "REC"]
ST_GROUPS = ["K", "P", "RET"]
DEF_GROUPS = ["EDGE", "IDL", "LB", "CB", "S"]
DEF_STARTERS = {"EDGE": 2, "IDL": 2, "LB": 3, "CB": 2, "S": 2}      # value.SHAPE's starters at each defensive slot
# settle points, in each group's own opportunities: research/cfb/out/player_stability.csv (qb_epa_db 224,
# rb_epa_rush 266, wr_epa_tgt 158, te 126 -> 150 for the pooled targets) and value.KSET for defenders and specialists
SETTLE = {"QB": 224.0, "RUSH": 266.0, "REC": 150.0, "K": 130.0, "P": 165.0, "RET": 40.0,
          "EDGE": 670.0, "IDL": 670.0, "LB": 890.0, "CB": 2000.0, "S": 2000.0}
OPP_K = 300.0                   # plays of shrinkage on a defence's season-to-date effect (about four games)
USUAL_N = 8                     # the Poisson test's "usual share": median over his last 8 full-strength games
RECENCY = 4.0                   # usage shares: a game k games ago weighs exp(-k / RECENCY)
SCRATCH = WORK / "avail"
SCRATCH.mkdir(exist_ok=True)


def fw_of(date):
    return ((date - pd.Timestamp("2000-01-04", tz="UTC")).dt.days // 7).astype(int)


# ---------------------------------------------------------------- opponent adjustment, before kickoff only
def opp_effects():
    """For every team-game, the opponent defence's EPA per dropback and per rush above the league, from that
    defence's games BEFORE this one (football weeks strictly earlier), shrunk toward last season's final effect.
    The league level is last season's (2014 uses its own: the only place a season sees itself, a league constant)."""
    t = teamgame.load("cfbd", range(FIRST - 1 if FIRST > 2014 else FIRST, LAST + 1))
    t["fw"] = fw_of(t.date)
    out = []
    lg_prev, fin_prev = None, {}
    for y in SEASONS:
        s = t[t.season == y].sort_values(["date", "game_id"])
        lg = (s.epa_pass.sum() / s.db.sum(), s.epa_rush.sum() / s.rush.sum())
        L = lg_prev or lg
        # the defence is s.opp; what it allowed is this row's offence
        d = s[["game_id", "fw", "opp", "epa_pass", "db", "epa_rush", "rush"]].rename(columns={"opp": "dteam"})
        d["xp"] = d.epa_pass - L[0] * d.db
        d["xr"] = d.epa_rush - L[1] * d.rush
        wk = d.groupby(["dteam", "fw"])[["xp", "db", "xr", "rush"]].sum().reset_index().sort_values(["dteam", "fw"])
        c = wk.groupby("dteam")[["xp", "db", "xr", "rush"]].cumsum() - wk[["xp", "db", "xr", "rush"]]
        wk[["cxp", "cdb", "cxr", "cru"]] = c.to_numpy()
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
    out.append(r[cols].assign(group="RUSH", n=r.rush.astype(float), epa=r.epa.astype(float)))
    c = rd("pg_rec")
    tm = rd("pg_team")[["game_id", "team", "cmp", "un", "un_epa"]].rename(columns={"cmp": "t_cmp"})
    c = c.merge(tm, on=["game_id", "team"], how="left")
    # un-named incompletions shared out by catches (value.py's rule), so a crew that names only catches flatters no one
    share = np.where(c.t_cmp > 0, c.rec / c.t_cmp.clip(lower=1), 0.0)
    out.append(c[cols].assign(group="REC", n=(c.tgt + share * c.un.fillna(0)).astype(float),
                              epa=(c.epa + share * c.un_epa.fillna(0)).astype(float), named=c.tgt.astype(float)))
    k = rd("pg_kick")
    k = k[k.dist.between(17, 70)].copy()
    fit = k[k.season.between(2014, 2024)]
    from sklearn.linear_model import LogisticRegression
    lr = LogisticRegression(C=1e6, max_iter=2000).fit(np.column_stack([fit.dist, fit.dist ** 2]), fit.made.astype(int))
    k["poe"] = 3.0 * (k.made.astype(float) - lr.predict_proba(np.column_stack([k.dist, k.dist ** 2]))[:, 1])
    kg = k.groupby(cols).agg(n=("poe", "size"), epa=("poe", "sum")).reset_index()
    out.append(kg.assign(group="K", n=kg.n.astype(float)))
    p = rd("pg_punt")
    p = p[p.epa.notna() & p.ytg.between(1, 99)].copy()
    fp = p[p.season.between(2014, 2024)]
    co = np.polyfit(fp.ytg, fp.epa, 3)
    p["poe"] = p.epa - np.polyval(co, p.ytg)
    pg = p.groupby(cols).agg(n=("poe", "size"), epa=("poe", "sum")).reset_index()
    out.append(pg.assign(group="P", n=pg.n.astype(float)))
    rt = rd("pg_ret")
    rt = rt[rt.epa.notna()].copy()
    rt["above"] = rt.epa - rt.groupby(["season", "kind"]).epa.transform("mean")
    rg = rt.groupby(cols).agg(n=("above", "size"), epa=("above", "sum")).reset_index()
    out.append(rg.assign(group="RET", n=rg.n.astype(float)))
    f = pd.concat(out, ignore_index=True)
    f = f[f.season.between(FIRST, LAST)]
    f["named"] = f.named.fillna(f.n) if "named" in f else f.n
    return f


def defenders(suffix="_all"):
    """Defender-game rows from 2024 on (the box score names everyone with a stat): disruption value and tackles."""
    d = pd.read_parquet(WORK / f"pg_dfn{suffix}.parquet")
    d = d[d.season.between(DEF_FROM, LAST)].copy()
    return d


# ---------------------------------------------------------------- step 2: participation
def participation():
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
    # the walk: per (season, team, group), games in order, a running recency-weighted usage per player
    fa["opp_n"] = np.where(fa.group == "REC", fa.named, fa.n)
    key = fa.groupby(["season", "team", "group"])
    tgk = tg.assign(NG=np.where(tg.group == "REC", tg.NN, tg.N)).set_index(["season", "team", "group"])
    prev_final = {}          # (season, team, group) -> {pid: share} at season end, for next season's first games
    prev_usual = {}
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
            # Two running tallies per player (recency-weighted, garbage time out):
            #   full-strength share: his share of the group in games he played where NO ONE listed above him was
            #     absent. This is the share he holds when everyone is healthy (Alabama 2019: Mac Jones's share,
            #     learned from the games he started for Tua Tagovailoa, would otherwise make him "absent" from LSU).
            #   total usage: every game he played, for ordering the men who have only ever filled in.
            # The depth order is the full-strength share, then fill-in-only players by total usage.
            # The Poisson test uses his USUAL share: the median of his per-game shares over his last USUAL_N
            # full-strength games. A ratio of sums is bursty for backups (Mac Jones took 12 of 25 dropbacks after
            # Tua Tagovailoa was hurt mid-game at Tennessee, which made him "absent" from LSU two weeks later).
            fs_n, fs_d, tt_n, tt_d, hist = {}, {}, {}, {}, {}
            seed = {p: s for p, s in prev_final.get((y - 1, team, grp), {}).items() if (y, team, p) in onroster}
            seed_u = {p: u for p, u in prev_usual.get((y - 1, team, grp), {}).items() if p in seed}
            dec = np.exp(-1.0 / RECENCY)
            for i, g in enumerate(gids):
                Ngame = float(NG.get(g, 0.0))
                fs = {p: fs_n[p] / fs_d[p] for p in fs_d if fs_d[p] > 0}
                for p, s in seed.items():
                    if p not in fs and p not in tt_d:
                        fs[p] = s * 0.999          # last season's share stands in until he plays this season
                rest = {p: tt_n[p] / tt_d[p] for p in tt_d if tt_d[p] > 0 and p not in fs}
                order = sorted(fs.items(), key=lambda kv: (-kv[1], kv[0])) + \
                    sorted(((p, 0.0) for p in rest), key=lambda kv: (-rest[kv[0]], kv[0]))
                gotg = byg.get(g, {})
                status = {}
                for rank, (p, s) in enumerate(order):
                    got = gotg.get(p, 0.0)
                    usual = float(np.median(hist[p])) if hist.get(p) else seed_u.get(p, 0.0) if p not in tt_d else 0.0
                    lam = usual * Ngame
                    if got > 0 or (g, p) in touched:
                        st = "played"
                    elif Ngame > 0 and np.exp(-lam) < POISSON_P0:
                        st = "absent"
                    else:
                        st = "unknown"
                    status[p] = st
                    out.append((y, team, g, grp, p, rank + 1, s, lam, got, Ngame, st, p in seed and p not in tt_d,
                                rest.get(p, np.nan)))
                # update: decay everyone, then add this game for the men who played it
                for dct in (fs_n, fs_d, tt_n, tt_d):
                    for p in dct:
                        dct[p] *= dec
                ranked = [p for p, _ in order]
                first_absent = next((k for k, p in enumerate(ranked) if status[p] == "absent"), len(ranked))
                players = set(gotg) | {p for p in ranked if (g, p) in touched}
                for p in players:
                    n = gotg.get(p, 0.0)
                    tt_n[p] = tt_n.get(p, 0.0) + n
                    tt_d[p] = tt_d.get(p, 0.0) + Ngame
                    k = ranked.index(p) if p in ranked else len(ranked)
                    if k <= first_absent and (p in fs or first_absent == len(ranked)):
                        fs_n[p] = fs_n.get(p, 0.0) + n
                        fs_d[p] = fs_d.get(p, 0.0) + Ngame
                        if Ngame > 0:
                            hist[p] = (hist.get(p, []) + [n / Ngame])[-USUAL_N:]
            prev_final[(y, team, grp)] = {p: fs_n[p] / fs_d[p] for p in fs_d if fs_d[p] > 0}
            prev_usual[(y, team, grp)] = {p: float(np.median(h)) for p, h in hist.items() if h}
    P = pd.DataFrame(out, columns=["season", "team", "game_id", "group", "pid", "rank", "share", "lam", "got", "N", "status", "seeded",
                                  "fill_share"])
    P = P.merge(sched[["game_id", "team", "date"]], on=["game_id", "team"], how="left")
    D = def_participation(touched)
    P = pd.concat([P, D], ignore_index=True)
    P.to_parquet(WORK / "avail_participation.parquet", index=False)
    cls = P.groupby(["group", "status"]).size().unstack(fill_value=0)
    cls["absent share of listed"] = (cls.absent / cls.sum(axis=1)).round(4)
    print(cls.to_string())
    by = P[P.group.isin(["QB"]) & (P["rank"] == 1)].groupby("season").status.value_counts().unstack(fill_value=0)
    print("\nQB1 by season:\n", by.to_string())
    return P


def def_participation(touched):
    """Defenders, 2024 on: starters at each slot by games played so far (ties: credited events), and the Poisson
    rule on box-score tackles per game for who was absent."""
    d = defenders("_all")
    sl = slots()
    d = d.merge(sl, on=["season", "pid"], how="left")
    d["slot"] = d.slot.where(d.slot.isin(DEF_GROUPS))
    d = d[d.slot.notna()]
    d["tk"] = d.b_tkl.fillna(0.0)                  # box-score total tackles
    d["ev"] = d.b_tkl.fillna(0) + d.b_sack.fillna(0) + d.b_pd.fillna(0) + d.b_hur.fillna(0)
    sched = (pd.read_parquet(WORK / "pg_team_all.parquet", columns=["season", "game_id", "team", "date"])
             .query(f"season >= {DEF_FROM} and season <= {LAST}").drop_duplicates(["game_id", "team"]))
    box = set(d.game_id)
    out = []
    for (y, team), sg in sched.sort_values(["date", "game_id"]).groupby(["season", "team"], sort=False):
        x = d[(d.season == y) & (d.team == team)]
        slot_of = dict(zip(x.pid, x.slot))
        byg = {g: dict(zip(z.pid, z.tk)) for g, z in x.groupby("game_id")}
        evg = {g: dict(zip(z.pid, z.ev)) for g, z in x.groupby("game_id")}
        gp, ev, tk = {}, {}, {}
        for g in sg.game_id:
            if g not in box:
                continue
            for s in DEF_GROUPS:
                listed = [p for p in gp if slot_of.get(p) == s]
                listed.sort(key=lambda p: (-gp[p], -ev[p], p))
                for rank, p in enumerate(listed):
                    lam = tk[p] / gp[p]
                    if p in byg.get(g, {}) or (g, p) in touched:
                        st = "played"
                    elif np.exp(-lam) < POISSON_P0:
                        st = "absent"
                    else:
                        st = "unknown"
                    out.append((y, team, g, s, p, rank + 1, gp[p], lam, byg.get(g, {}).get(p, 0.0), np.nan, st, False))
            for p, t in byg.get(g, {}).items():
                gp[p] = gp.get(p, 0) + 1
                tk[p] = tk.get(p, 0.0) + t
                ev[p] = ev.get(p, 0.0) + evg[g][p]
    D = pd.DataFrame(out, columns=["season", "team", "game_id", "group", "pid", "rank", "share", "lam", "got", "N", "status", "seeded"])
    return D.merge(sched[["game_id", "team", "date"]], on=["game_id", "team"], how="left")


def main(argv):
    {"participation": participation}[argv[0]]()


if __name__ == "__main__":
    main(sys.argv[1:])
