"""
full_games.py: how many possessions each man's season counts for in Savant value, every season the same way.

Savant value is how good a man has been times how much he has played. Two things made "how much" unfair (Dec 30, 2026, found when
Zion Williamson lost Player of the Year by 28.7 points; research in B644):

  1. Lost games. Through 2021-22 a game is left out for BOTH teams when either team's box score does not add up to the final
     (aggregate.frame), and Zion had 31 of his 33. That is right for a rate and wrong for a season total. A team whose own box
     does add up gets the game back here, with the possessions its men played and what the game does to their ratings.
  2. Blowouts. Stars sit once a game is decided, most of all on good teams. A game decided by CUT or more counts at the share of
     a game he plays in his closer games, pulled toward his average over all his games as if he had PULL more of those. A man
     who played under HURT of that share got hurt, fouled out or was benched, and the night counts as he played it. This needs only
     minutes and the final score, so it works the same in 2009-10 and today. (From Dec 27 to Dec 30, 2026 it came from the
     lineups, which start in 2024-25, and older stars got nothing.)

A season's table gets doc["full"] = {"poss": [possessions, one a player], "back": {row: [games, possessions, rating points]}}:
poss counts everything above, back is what item 1 gave a man: games, the possessions he played in them, and what they add to
his rating without its recruiting part. public/savant-cbb.js (seasonValue) and season_value.py read it; a table without it
is worked out as before.

    python3 full_games.py fill PUBLIC [season ...]        writes it into season tables on file, from the teams' game logs. build.py
                                                          does the same for a table it builds
    python3 full_games.py lost PUBLIC BOXES > seed        seed/lost_games.json.gz again: BOXES holds ESPN's box score of each lost
                                                          game, <gid>.json (`games` lists them), and CC.HOME the bundle
    python3 full_games.py games PUBLIC                    the lost games
"""
import gzip
import json
import math
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import config as C  # noqa: E402
import same_player as SP  # noqa: E402

CUT, PULL, HURT = 15, 5, 0.4
SEED = os.path.join(HERE, "seed", "lost_games.json.gz")


def read(path):
    with gzip.open(path) as fh:
        return json.load(fh)


def lost_games(season, path=SEED):
    """{player id: {"g": [[gid, minutes, overtimes, margin, possessions]], "r": rating points}}"""
    return read(path).get(season, {}) if os.path.exists(path) else {}


def credit(g):
    """{player id: possessions counted for each one he played}. g: a row a man a game, with eid, min, ot and margin."""
    g = g[g["min"] > 0].copy()
    g["len"] = 40.0 + 5.0 * g.ot
    g["share"] = (g["min"] / g.len).clip(upper=1.0)
    g["close"] = g.margin.abs() < CUT
    by = g.groupby("eid")
    n = by.close.transform("sum")
    mean = g.share.where(g.close).groupby(g.eid).transform("mean").fillna(0.0)
    usual = (n * mean + PULL * by.share.transform("mean")) / (n + PULL)
    sat = ~g.close & (g.share >= HURT * usual)
    g["counts"], g["played"] = np.where(sat, usual, g.share) * g.len, g.share * g.len
    t = g.groupby("eid")[["counts", "played"]].sum()
    return (t.counts / t.played).to_dict()


def apply_doc(doc, rows, lost=None):
    """Writes doc["full"], in place. rows: his D1 games in the table, eid, gid, min, ot and margin."""
    lost = lost_games(doc["season"]) if lost is None else lost
    rows = rows[["eid", "gid", "min", "ot", "margin"]].assign(eid=rows.eid.astype(str), gid=rows.gid.astype(str))
    have = set(zip(rows.eid, rows.gid))
    ids = [str(p[0]) for p in doc["players"]]
    # a rebuild that takes a lost game back in makes its row here old: the whole man is left to the table then
    back = {e: lost[e] for e in ids if e in lost and not any((e, x[0]) in have for x in lost[e]["g"])}
    more = pd.DataFrame([[e, *x[:4]] for e, v in back.items() for x in v["g"]], columns=["eid", "gid", "min", "ot", "margin"])
    k = credit(pd.concat([rows, more], ignore_index=True) if len(more) else rows)
    S = doc["samples"]
    poss = S.get("poss_g") or S["poss"]
    out = {"poss": [], "back": {}}
    for i, e in enumerate(ids):
        add = sum(x[4] for x in back[e]["g"]) if e in back else 0
        out["poss"].append(None if poss[i] is None else math.floor((poss[i] + add) * k.get(e, 1.0) + 0.5))
        if e in back:
            out["back"][str(i)] = [len(back[e]["g"]), add, back[e]["r"]]
    doc["full"] = out
    return out


def logs(public, season, box=False):
    """A row a man a D1 game that is in his rates, from the teams' files on the site."""
    G = read(os.path.join(public, "cbb", "games", f"{season}.json.gz"))
    at = {c: i for i, c in enumerate(G["cols"])}
    game = {r[0]: r for r in G["rows"]}
    d, rows = os.path.join(public, "cbb", "t", season), []
    for f in sorted(os.listdir(d)):
        t = read(os.path.join(d, f))
        for i, log in t["log"].items():
            for x in log:
                m = game.get(x[0])
                if x[22] or not x[7] or (season in C.BOX_TIER and not (m and m[at["box_ok"]])):
                    continue
                r = [str(t["roster"][int(i)][0]), x[0], x[7], (m[at["ot"]] or 0) if m else 0, x[5] - x[6]]
                rows.append(r + ([str(t["team"]), str(x[2]), x[3], x[4], x[5], x[6], x[21], *x[8:15], x[15], *x[16:21]] if box else []))
    return pd.DataFrame(rows, columns=["eid", "gid", "min", "ot", "margin"] + (["team", "opp", "home", "neutral", "pts_t", "pts_o", "starter", "pts", "fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "reb", "ast", "tov", "stl", "blk", "pf"] if box else []))


def off(doc, rows):
    """How many men's games here are not the minutes the table has for them."""
    m = rows.groupby("eid")["min"].sum()
    return sum(abs(float(m.get(str(p[0]), 0)) - float(p[10] or 0)) > 5 for p in doc["players"])


def fill(public, seasons=None, log=print):
    for s in seasons or C.SEASONS:
        p = os.path.join(public, "cbb", "s", f"{s}.json.gz")
        doc, rows = read(p), logs(public, s)
        n = off(doc, rows)
        if n > 0.01 * len(doc["players"]):
            raise SystemExit(f"{s}: the game logs do not match the table for {n} men; nothing written")
        apply_doc(doc, rows)
        import build as B
        B.jdump(p[:-3], doc)
        log(f"{s}: {len(doc['full']['back'])} men got games back")


# ---------------------------------------------------------------- the lost games
def lost_ids(public, season):
    G = read(os.path.join(public, "cbb", "games", f"{season}.json.gz"))
    at = {c: i for i, c in enumerate(G["cols"])}
    return [dict(zip(G["cols"], r)) for r in G["rows"] if not r[at["non_d1"]] and not r[at["box_ok"]]] if season in C.BOX_TIER else []


def _int(x):
    x = str(x)
    return int(x) if x.lstrip("-").isdigit() else 0


def _pair(x):
    a = str(x).split("-")
    return [_int(a[0]), _int(a[1])] if len(a) == 2 else [0, 0]


def box_sides(game, box):
    """{team: (men, team totals)}: each side of ESPN's box score. The totals are the men's where they add up to the score, else the
    team line ESPN prints under them."""
    out = {}
    line = {str(t["team"]["id"]): {x["name"]: x.get("displayValue") for x in t.get("statistics", [])} for t in box.get("teams", [])}
    for t in box.get("players", []):
        tid, st = str(t["team"]["id"]), t["statistics"][0]
        men = {}
        for j, a in enumerate(st["athletes"]):
            v = dict(zip(st["names"], a.get("stats") or []))
            if not v or not _int(v.get("MIN")):
                continue
            (fgm, fga), (m3, a3), (ftm, fta) = _pair(v["FG"]), _pair(v["3PT"]), _pair(v["FT"])
            who = a["athlete"].get("id")
            e = SP.canon(str(who)) if who else f"?{j}"          # a line ESPN gives no player for counts for his team only
            men[e] = dict(min=_int(v["MIN"]), starter=int(bool(a.get("starter"))), pts=_int(v["PTS"]), fgm=fgm, fga=fga, fg3m=m3, fg3a=a3, ftm=ftm, fta=fta, oreb=_int(v["OREB"]), dreb=_int(v["DREB"]),
                          ast=_int(v["AST"]), tov=_int(v["TO"]), stl=_int(v["STL"]), blk=_int(v["BLK"]), pf=_int(v["PF"]))
        score = game["home_pts"] if tid == str(game["home"]) else game["away_pts"]
        keys = ("pts", "fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "oreb", "dreb", "ast", "tov", "stl", "blk", "pf")
        tot = {k: sum(m[k] for m in men.values()) for k in keys}
        full = bool(men) and sum(_int(dict(zip(st["names"], a.get("stats") or [])).get("PTS")) for a in st["athletes"]) == score
        L = line.get(tid) or {}
        if not full and L.get("fieldGoalsMade-fieldGoalsAttempted"):
            (tot["fgm"], tot["fga"]), (tot["fg3m"], tot["fg3a"]), (tot["ftm"], tot["fta"]) = (_pair(L.get(k)) for k in ("fieldGoalsMade-fieldGoalsAttempted", "threePointFieldGoalsMade-threePointFieldGoalsAttempted", "freeThrowsMade-freeThrowsAttempted"))
            for k, a in (("oreb", "offensiveRebounds"), ("dreb", "defensiveRebounds"), ("ast", "assists"), ("tov", "turnovers"), ("stl", "steals"), ("blk", "blocks"), ("pf", "fouls")):
                tot[k] = _int(L.get(a)) if L.get(a) is not None else tot[k]
            tot["pts"] = score
        out[tid] = (men if full else None, tot)
    return out


def _frame(rows, tot, share):
    """The frame aggregate.counts() and adjust.py read, for box-score seasons. tot: {(gid, team): totals}."""
    import aggregate as A
    d = rows.copy()
    sp = d.oreb.isna()                               # the site's game log has rebounds together: split as his season's are
    o = d.eid.map(share).fillna(0.3)
    d["oreb"], d["dreb"] = np.where(sp, d.reb * o, d.oreb), np.where(sp, d.reb * (1 - o), d.dreb)
    d = d.rename(columns={k: "b_" + k for k in A.BOX})
    t = d.groupby(["gid", "team"])[["b_" + k for k in A.BOX]].sum()
    for (g, k), v in tot.items():
        t.loc[(g, k), ["b_" + x for x in A.BOX]] = [v[x] for x in A.BOX]
    t["est"] = t.b_fga - t.b_oreb + t.b_tov + 0.475 * t.b_fta
    d = d.join(t.add_prefix("tm_"), on=["gid", "team"]).join(t.add_prefix("op_"), on=["gid", "opp"])
    d = d[d.op_est.notna()].reset_index(drop=True)
    d["tm_opp"], d["tm_home"], d["seat"] = d.opp, d.home, (d["min"] / (40.0 + 5.0 * d.ot)).clip(upper=1.0)
    d["neutral"], d["pbp_ok"], d["lineup_ok"] = d.neutral.astype(bool), False, False
    z = pd.DataFrame(0.0, index=d.index, columns=["c_" + k for k in A.PBPK] + ["g_" + k for k in A.PBPK + A.BOX] + ["pos_o", "pos_og", "pos_d", "pos_dg", "tm_poss", "tm_poss_g"])
    return pd.concat([d, z.loc[:, ~z.columns.duplicated()]], axis=1)


def _table(doc, d, base=None, keys=()):
    """The table's stats as frame d gives them: the raw samples, the adjusted stats and his share of the minutes."""
    import adjust as AJ
    import aggregate as A
    tot = A.sumby(d, gt=True, by=d.eid.values)
    r = A.rates(tot)
    a, _ = AJ.reg_values(d, AJ.columns(d, True), keys)
    cap = d.drop_duplicates(["gid", "team"]).groupby("team").ot.agg(lambda x: (40.0 + 5.0 * x).sum())
    ids = [str(p[0]) for p in doc["players"]]
    team = pd.Series([str(p[2]) for p in doc["players"]])
    num = lambda s: s.reindex(ids).values.astype(float)  # noqa: E731
    V = {k: num(a[k]) * (1.0 if k in ("pts", "ast", "reb") else 100.0) for k in keys}
    V.update({k: num(r[k]) for k in ("usg", "tpar")})
    V["min_share"] = 100 * num(tot.mins) / team.map(cap).values
    N = {k: num(r[k]) for k in ("poss", "n_fga", "n_u")}
    N.update(dposs=num(tot.dposs), n_tsa=num(2 * (tot.fga + 0.475 * tot.fta)), n_astd=num(tot.Tfgm - tot.fgm), n_orbd=num(tot.Toreb + tot.Odreb), n_drbd=num(tot.Tdreb + tot.Ooreb), n_blkd=num(tot.Ofga - tot.Ofg3a))
    return V, N


def lost(public, boxes, seasons=None, log=lambda m: print(m, file=sys.stderr)):
    """The seed: every lost game of a team whose own box adds up, and what a man's do to his rating. His rating is worked out twice by
    player_rating.py from this frame, without the games and with them, and only the difference is used, so nothing here
    has to match the published table to the last digit; `check` says how close it comes."""
    import adjust as AJ
    import cbbd_client as CC
    import college_value as CV
    import player_rating as PR
    settle, beta = json.load(open(os.path.join(CC.HOME, "settle.json"))), json.load(open(CV.MODEL))["beta"]
    model, use = json.load(open(PR.MODEL)), json.load(open(os.path.join(CC.HOME, "adjust-test.json")))
    if use["winner"] != "reg":
        raise SystemExit("adjust-test.json: another method won, and this file only knows the regression")
    keys = [k for k in use["adjust"] if k in ("pts", "ts", "ftr", "ast_pct", "tov_pct", "orb_pct", "drb_pct", "stl_pct", "blk_pct") and k in AJ.RATE]
    out = {}
    for s in seasons or C.BOX_TIER:
        doc, rows = CV.read_doc(s, public), logs(public, s, box=True)
        n = len(doc["players"])
        V, S = (lambda k: CV.nums(CV.col(doc, k), n)), (lambda k: CV.nums(doc["samples"][k], n))
        o, d_ = CV.nums(doc["values"]["orb_pct"]["r"], n) * S("n_orbd"), CV.nums(doc["values"]["drb_pct"]["r"], n) * S("n_drbd")
        share = {str(p[0]): x for p, x in zip(doc["players"], np.where(o + d_ > 0, o / np.where(o + d_ > 0, o + d_, 1), 0.3)) if np.isfinite(x)}
        rows["oreb"], rows["dreb"] = np.nan, np.nan
        new, tot, men = [], {}, {}
        for g in lost_ids(public, s):
            p = os.path.join(boxes, g["gid"] + ".json")
            if not os.path.exists(p):
                raise SystemExit(f"{s}: no box score for {g['gid']}")
            sides = box_sides(g, json.load(open(p)))
            for t, op, pt, po, h in ((g["home"], g["away"], g["home_pts"], g["away_pts"], 1), (g["away"], g["home"], g["away_pts"], g["home_pts"], 0)):
                t, op = str(t), str(op)
                if t not in sides or op not in sides or not sides[t][0] or not sides[op][1]["fga"]:
                    continue
                tot[g["gid"], t], tot[g["gid"], op] = sides[t][1], sides[op][1]
                T = sides[t][1]
                est = T["fga"] - T["oreb"] + T["tov"] + 0.475 * T["fta"]
                for e, m in sides[t][0].items():
                    if e[0] == "?":
                        continue
                    new.append(dict(m, eid=e, gid=g["gid"], ot=g["ot"] or 0, margin=pt - po, team=t, opp=op, home=h, neutral=g["neutral"], pts_t=pt, pts_o=po, reb=m["oreb"] + m["dreb"]))
                    men.setdefault(e, []).append([g["gid"], m["min"], g["ot"] or 0, pt - po, round(min(1.0, m["min"] / (40 + 5 * (g["ot"] or 0))) * est)])
        a, b = _frame(rows, {}, share), pd.concat([rows, pd.DataFrame(new)], ignore_index=True)
        # the other side of a game whose own box is broken has team totals and no men
        b = _frame(b, tot, share)
        (va, na), (vb, nb) = _table(doc, a, keys=keys), _table(doc, b, keys=keys)
        teams = PR.team_table(s)

        def rated(dv, dn):
            q = dict(doc, values=dict(doc["values"]), samples=dict(doc["samples"]))
            for k, x in dv.items():
                q["values"][k] = {"r": (V(k) + x).tolist()}
            for k, x in dn.items():
                q["samples"][k] = (S(k) + x).tolist()
            r, _ = PR.rate(PR.ingredients(q, settle, teams, beta), model)
            return r.r - r.recruiting
        zero = lambda x, y: np.where(np.isfinite(x - y), x - y, 0.0)  # noqa: E731
        was, now = rated({}, {}), rated({k: zero(vb[k], va[k]) for k in va}, {k: zero(nb[k], na[k]) for k in na})
        diff = now - was
        q = np.array([bool(p[11]) for p in doc["players"]])
        close = {k: round(float(np.nanmax(np.abs(va[k][q] - V(k)[q]))), 2) for k in va}
        other = diff[~diff.index.isin(men)]
        log(f"{s}: {len(set(x['gid'] for x in new))} games, {sum(str(p[0]) in men for p in doc['players'])} men; largest gap from the table before, qualified men: {close}; men who lost none move {other.abs().mean():.3f} on average, {other.abs().quantile(.99):.3f} at the 99th percentile")
        out[s] = {e: {"g": sorted(men[e]), "r": round(float(diff[e]), 2)} for e in sorted(men) if e in diff.index}
    return out


if __name__ == "__main__":
    what, pub = sys.argv[1:3]
    if what == "fill":
        fill(pub, sys.argv[3:])
    elif what == "games":
        print("\n".join(g["gid"] for s in C.BOX_TIER for g in lost_ids(pub, s)))
    elif what == "lost":
        z = bytearray(gzip.compress(json.dumps(lost(pub, sys.argv[3]), separators=(",", ":")).encode(), 9, mtime=0))
        z[9] = 255
        sys.stdout.buffer.write(bytes(z))
