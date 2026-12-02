"""CFB Savant 1.4.0: availability for the season being played, without history (the cloud refresh).

    python -m pipeline.cfb.avail_seed build     # on the Mac, after the full availability build: writes state/avail_seed/
    python -m pipeline.cfb.avail_seed check     # the season being played, from the seed vs from every season: identical
    python -m pipeline.cfb.avail_seed current   # what a refresh runs: participation, ΔG, full strength, the live rows

The refresh holds no past season (cloud_run.sh). Everything about the season being played that availability
LEARNED from earlier seasons is therefore computed once here, on the Mac, from the same code the full build
runs, and committed. The refresh then runs that code on the current season's tables alone with the seed in
place of history, so its numbers are the full build's to the last bit (`check`, and refresh_check for the files):

  prev_final   each team's depth order, usual shares and slot shares at last season's end, by group (the seeds)
  carry_p      each player's earlier seasons, decayed: the part of his pregame rate that is not this season
  carry_t      the same for each team (the team-context term of the fill-in prior)
  league       last season's league constants: the team-context league rate by group, each team-group's mean
               volume and the league's, defensive plays, returns by kind, the defence-adjustment level and
               every defence's final effect, the kicking and punting curves fit on earlier seasons, and the
               disruption weights of the defenders' values
  stars        recruiting stars by player (identity.parquet is the Mac's)

The fitted constants (fill-in prior, refill rules, weights) are already in state/ (avail_prior.json and friends),
and the full-strength rating's prior is state.json's "rating_fs" (state.py).
"""
import sys
import json
import numpy as np
import pandas as pd
from .paths import WORK, REPO
from . import config as C

DIR = REPO / "pipeline" / "cfb" / "state" / "avail_seed"
TAG = "_cur"            # the refresh's own tables beside the full build's, so a refresh on the Mac clobbers nothing


def build():
    """Run the full availability walk for every season through the current one and keep what the current season
    takes from the ones before it. Reads only the Mac's tables; writes state/avail_seed/."""
    from . import avail as A
    assert A.LAST == C.CURRENT, "avail.LAST must be the season being played"
    A.SEED, A.TAG = None, ""
    DIR.mkdir(parents=True, exist_ok=True)
    y = A.LAST
    # 1. the depth seeds: the walk itself, all seasons, its end-of-season state for last season
    P = A.participation(write=False)
    pf ={f"{t}|{g}": {"key": {str(p): float(v) for p, v in d["key"].items()}, "usual": {str(p): float(v) for p, v in d["usual"].items()},
                       "slots": [float(v) for v in d["slots"]], "nmean": None if d["nmean"] is None else float(d["nmean"])}
          for (yy, t, g), d in A.PREV_FINAL.items() if yy == y - 1}
    # 2. the decayed earlier seasons of every player and team who could appear this season (anyone with a
    # season in the last six; no college career skips more)
    R = A.game_rows()
    recent = R[R.season >= y - 6]
    need_p = recent[recent.season < y][["pid", "group"]].drop_duplicates().assign(season=y)
    cp = A.carry_of(R, need_p, A.DECAY_DEFAULT)
    cp = cp[(cp.c_adj != 0) | (cp.c_n != 0)]
    Rt = A.team_rows(R)
    need_t = Rt[(Rt.season < y) & (Rt.season >= y - 6)][["pid", "group"]].drop_duplicates().assign(season=y)
    ct = A.carry_of(Rt, need_t, A.DECAY_DEFAULT)
    ct = ct[(ct.c_adj != 0) | (ct.c_n != 0)]
    cp.to_parquet(DIR / "carry_p.parquet", index=False)
    ct.to_parquet(DIR / "carry_t.parquet", index=False)
    # 3. league constants for this season, each recorded by the function that uses it (frames, opp_effects,
    # defender_rows in game_rows; team_env in rates_for; expected_n)
    A.rates_for(P, R)
    A.expected_n(P)
    lg = A.LEAGUE_FOR.get(y, {})
    need = {"kick", "punt", "ret", "opp", "W_prev", "env_lg", "exp_prev", "exp_lg", "lgd"}
    assert need <= set(lg), f"league constants missing: {sorted(need - set(lg))}"
    idn = pd.read_parquet(WORK / "identity.parquet", columns=["pid", "stars"])
    idn = idn[idn.stars.fillna(0) > 0].astype({"pid": "int64"})
    idn["stars"] = idn.stars.astype(int)
    idn.drop_duplicates("pid").to_parquet(DIR / "stars.parquet", index=False)
    doc = {"season": y, "prev_final": pf, "league": lg}
    (DIR / "seed.json").write_text(json.dumps(doc, sort_keys=True))
    print("seed:", y, "| depth seeds", len(pf), "| player carries", len(cp), "| team carries", len(ct),
          "| league keys", sorted(lg), "| stars", len(idn))


def load():
    """The committed seed, in the form avail.py reads it."""
    doc = json.loads((DIR / "seed.json").read_text())
    y = int(doc["season"])
    pf = {}
    for k, d in doc["prev_final"].items():
        t, g = k.split("|")
        pf[(y - 1, int(t), g)] = {"key": {int(p): v for p, v in d["key"].items()}, "usual": {int(p): v for p, v in d["usual"].items()},
                                  "slots": d["slots"], "nmean": d["nmean"]}
    return {"season": y, "prev_final": pf, "league": doc["league"],
            "carry_p": pd.read_parquet(DIR / "carry_p.parquet"), "carry_t": pd.read_parquet(DIR / "carry_t.parquet"),
            "stars": pd.read_parquet(DIR / "stars.parquet")}


def current(state, write=True):
    """The refresh: the season being played from its own tables and the seed. Writes the *_cur tables and returns
    (predictions, weekly ratings) at full strength, the frames build.current_site hands the site."""
    from . import avail as A, avail_live as AL, rating
    A.use_seed(load(), TAG)
    P = A.participation()
    R = A.game_rows()
    A.rows_cache(R)
    G = A.dg(P, R)
    w = json.loads((A.STATE_DIR / "avail_weights.json").read_text())
    adj = A.adjustments(G, w)
    preds, weekly = rating.current(state["rating_fs"], adj=adj)
    AL.notes()
    A.site_table(seasons=[A.LAST])
    return preds, weekly


def check():
    """The seed's proof: the current season's availability tables from every season (the full build) and from the
    seed alone must be the same to the last bit: participation, the player rows, each team-game's ΔG and the rows
    the pages show. Runs both in this process."""
    from . import avail as A
    y = A.LAST
    A.SEED, A.TAG = None, ""
    full = {}
    P = A.participation(write=False)
    R = A.game_rows()
    full["P"] = P[P.season == y]
    full["R"] = R[R.season == y]
    full["G"] = A.dg(P, R, write=False)
    full["G"] = full["G"][full["G"].season == y]
    A.use_seed(load(), "_seedcheck")
    P2 = A.participation(write=False)
    R2 = A.game_rows()
    G2 = A.dg(P2, R2, write=False)
    bad, worst = [], {}
    for name, a, b, k in (("participation", full["P"], P2, ["game_id", "team", "group", "pid"]),
                          ("player rows", full["R"], R2, ["game_id", "team", "group", "pid"]),
                          ("ΔG", full["G"], G2, ["game_id", "team", "group"])):
        a = a.sort_values(k).reset_index(drop=True)
        b = b[b.season == y].sort_values(k).reset_index(drop=True)
        if len(a) != len(b):
            bad.append(f"{name}: {len(a)} rows from history, {len(b)} from the seed")
            continue
        for c in a.columns:
            if c not in b.columns:
                bad.append(f"{name}: no column {c} from the seed")
                continue
            x, z = a[c], b[c]
            if x.dtype.kind == "f" or z.dtype.kind == "f":
                # equal to 1e-9: the two paths add the same numbers, but numpy and pandas sum a long frame and a
                # short one in different orders (the last bit of a double). Measured Dec 2 2026: the largest gap in
                # any rate was 1.4e-14; nothing published carries more than four decimals.
                xv, zv = x.astype(float).to_numpy(), z.astype(float).to_numpy()
                same = np.isclose(xv, zv, rtol=1e-9, atol=1e-9) | (np.isnan(xv) & np.isnan(zv))
                gap = np.nanmax(np.abs(xv - zv)) if len(xv) else 0.0
                worst[f"{name}.{c}"] = float(gap)
            else:
                same = (x.astype(str).to_numpy() == z.astype(str).to_numpy())
            if not same.all():
                bad.append(f"{name}.{c}: {int((~same).sum())} rows differ")
    A.SEED, A.TAG = None, ""
    for b in bad:
        print("DIFFERS", b)
    print("largest gaps:", {k: v for k, v in worst.items() if v > 0})
    print("seed check:", "identical to 1e-9" if not bad else f"{len(bad)} differences")
    return not bad


if __name__ == "__main__":
    {"build": build, "check": check, "current": lambda: current(__import__("pipeline.cfb.state", fromlist=["load_state"]).load_state())}[sys.argv[1]]()
