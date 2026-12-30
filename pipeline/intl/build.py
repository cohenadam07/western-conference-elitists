"""build.py — everything under public/intl/, from the private season outputs. Step 8.

WCE-derived numbers only: rates, percentiles, ratings, lineups, WCE shot zones and binned shot
charts, box-score game logs. Never a raw play-by-play row, a raw shot row or a birthdate.

    python3 pipeline/intl/build.py                 every published league-season
    python3 pipeline/intl/build.py --merge euroleague 2026-27 eurocup 2026-27
                                                   rebuild those seasons, then the cross-season files

Layout (every file gzipped as <name>.json.gz; vercel.json serves /intl/<name>.json with
Content-Encoding: gzip, the CBB pattern):
  index.json            the registry the page and connector read: leagues, seasons, what each
                        covers (families), data dates, countries. Nothing else lists leagues.
  registry.json         the stat registry (config.py)
  people.json           the search index: id, name, flag, latest league/season/team, minor
  countries.json        nationality -> players by league-season
  movers.json           players in two or more of EuroLeague, EuroCup, Next Gen, NBA, D1
  front.json            this week's leaders and the top teams per league
  careers/<shard>.json  each player's seasons across leagues, sharded 64 ways by id
  <league>/<season>/players.json   values, adjusted values, samples, percentiles by pool, settle
  <league>/<season>/teams.json     ratings, four factors, pace, shot diet, luck, schedule, rosters
  <league>/<season>/games.json     the schedule with scores
  <league>/<season>/team/<TEAM>.json   game logs, splits, binned shot charts, lineups, With/Without
"""
import datetime as dt
import gzip
import hashlib
import json
import math
import os
import sys
from collections import defaultdict

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from intl import adjust as AJ  # noqa: E402
from intl import aggregate as A  # noqa: E402
from intl import config as C  # noqa: E402
from intl import flags as F  # noqa: E402
from intl import identity as ID  # noqa: E402
from intl import leagues as L  # noqa: E402
from intl import positions as P  # noqa: E402
from intl import ratings as RT  # noqa: E402
from intl import season as SZ  # noqa: E402
from intl import settle as ST  # noqa: E402
from intl import xfg as XF  # noqa: E402
from intl import zones as Z  # noqa: E402
from intl.sources import euroleague as el  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
PUBLIC = os.path.normpath(os.path.join(HERE, "..", "..", "public", "intl"))
SHARDS = 64
GRID_CM = 75            # shot-chart bins: 75 cm squares, WCE's own aggregation of the shot file
POOLS = ["pos", "raw", "all", "age"]
TODAY = dt.date.today()


# ------------------------------------------------------------------ helpers

def write(rel, obj):
    p = os.path.join(PUBLIC, rel + ".json.gz")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    raw = json.dumps(obj, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")
    with open(p, "wb") as f:
        f.write(gzip.compress(raw, 9, mtime=0))     # mtime 0: identical input -> identical bytes
    return len(raw)


def r1(x, d=1):
    if x is None:
        return None
    try:
        if isinstance(x, (float, np.floating)) and not math.isfinite(float(x)):
            return None
        return round(float(x), d)
    except (TypeError, ValueError):
        return None


def shard(pid):
    return int(hashlib.md5(pid.encode()).hexdigest()[:4], 16) % SHARDS


_SMALL = {"de", "da", "di", "del", "della", "van", "von", "der", "den", "la", "le", "dos", "das", "do", "du", "y", "e"}


_ROMAN = {"ii", "iii", "iv", "vi", "vii"}
_INITIALS = {"aj", "cj", "dj", "ej", "jj", "kj", "oj", "pj", "rj", "tj", "bj", "jd", "jt", "jp", "jc", "dk", "tk", "pk"}


def _cap(w):
    if not w:
        return w
    lw = w.lower()
    if lw in _ROMAN or lw in _INITIALS:
        return lw.upper()
    for pre in ("mc", "mac"):
        if lw.startswith(pre) and len(lw) > len(pre) + 2 and pre == "mc":
            return "Mc" + lw[2:].capitalize()
    if "'" in lw:
        return "'".join(_cap(p) for p in lw.split("'"))
    if "." in lw:                                   # initials: "A.J.", "T.J."
        return ".".join(_cap(p) for p in lw.split("."))
    if "-" in lw:
        return "-".join(_cap(p) for p in lw.split("-"))
    return lw.capitalize()


def display_name(p):
    """'JONES, KAI' -> 'Kai Jones'. The engine's abbreviatedName ('Beaubois, R.') carries the
    surname's own casing; given names are title-cased."""
    import re
    name = (p or {}).get("name") or ""
    name = re.sub(r"\s*-\s*", "-", name)                       # "COLEMAN -JONES"
    name = re.sub(r"\bMC (?=[A-Z])", "MC", name)                 # "MC CREARY"
    if "," not in name:
        return " ".join(_cap(w) for w in name.split())
    sur, given = [x.strip() for x in name.split(",", 1)]
    ab = ((p or {}).get("abbr") or "").split(",")[0].strip()
    if ab and ab.replace(" ", "").lower() == sur.replace(" ", "").lower() and not ab.isupper():
        sur_d = ab
    else:
        sur_d = " ".join(w.lower() if w.lower() in _SMALL and i else _cap(w) for i, w in enumerate(sur.split()))
    given_d = " ".join(_cap(w) for w in given.split())
    return f"{given_d} {sur_d}".strip()


def pct(values, v, lower=False):
    """CBB's percentile (pipeline/college/build.py): share below plus half the ties, 0-100."""
    if v is None:
        return None
    # ranked on the published values (6 decimals): 50/99 reached by two different sums is still a tie
    a = np.round(np.asarray(values, float), 6)
    v = round(float(v), 6)
    if not len(a):
        return None
    less = (a < v).sum()
    eq = (a == v).sum()
    p = 100 * (less + 0.5 * eq) / len(a)
    return int(round(100 - p if lower else p))


# ------------------------------------------------------------------ one league-season

def families(gates, fit):
    full = gates.get("tier") == "full"
    # spec: "a season that fails keeps its box stats" -- the box family is the official box, always kept
    return {"box": True,
            "pbp": full and bool(gates.get("pass_box")),
            "court": full and bool(gates.get("pass_court")),
            "shots": full and bool(gates.get("pass_shotfile")) and bool(fit and fit.get("pass"))}


def no_fouls_drawn(df):
    """More than one game in twenty whose box score leaves fouls drawn out: the season has no fouls drawn stat."""
    return "has_fd" in df and (~df.drop_duplicates("gid").has_fd).mean() > 0.05


def no_seconds(gates):
    """The feed stamps whole minutes only (2007-08 to 2010-11), so six seconds after a change of hands cannot be told."""
    return (gates.get("whole_minutes") or 0) > 0.5


def minor_of(person, league, lbl=None):
    """Under 18 today: no headshot, not indexed, flagged as a minor.
    A trusted birthdate decides. Without one (none on file, or one identity.age_check does not trust: a
    placeholder, or impossible in some season) the man is a minor if he has a youth-competition season in the
    last three (this one included); with no birthdate at all a youth competition still means minor, as before.
    An untrusted date from a 2008 U18 tournament does not make today's 38-year-old a minor (Adam, Dec 2)."""
    person = person or {}
    youth = bool(L.LEAGUES[league].get("minors"))
    if person.get("bdate") and not person.get("age_withheld"):
        return ID.age_today(person["bdate"]) < 18.0
    if not person.get("bdate") and person.get("age_cur"):
        return person["age_cur"]["minor"]    # the cloud: the full build's verdict from the date it had
    keys = list(person.get("seasons") or {}) + ([f"{league}/{lbl}"] if lbl else [])
    recent = any(L.LEAGUES.get(k.split("/")[0], {}).get("minors") and L.year_of(k.split("/")[1]) >= C.CURRENT_YEAR - 2
                 for k in keys) or bool(person.get("youth_last") and L.year_of(person["youth_last"]) >= C.CURRENT_YEAR - 2)
    if not person.get("bdate"):
        return youth or recent
    return recent


def season_frame(league, lbl, people, model, rapm_mod, links):
    df = A.frame(league, lbl)
    if df is None or df.empty:
        return None
    gates = json.load(open(os.path.join(SZ.OUT, league, lbl, "gates.json")))
    if gates.get("pass_poss") is False:
        raise SystemExit(f"{league} {lbl}: rebuilt possessions are {gates['poss_ratio']['season']} of the box formula's; nothing published")
    shots = A.load(league, lbl, "shots") or []
    fit = Z.fit(shots, lbl) if shots else None
    fam = families(gates, fit)
    # a league with no shot locations still has its plays: who made it, whether a pass is credited
    use = shots if fam["shots"] or (fam["pbp"] and L.LEAGUES[league].get("shots_from") is None) else None
    t, raw = A.player_table(league, lbl, gt=False, df=df, shots=use)
    t_all, raw_gt = A.player_table(league, lbl, gt=True, df=df, shots=use)
    method = AJ.chosen()
    adj_vals, sched = AJ.values(league, lbl, method=method, gt=False)
    pos = P.load(league, lbl)
    st = ST.load(league)
    # extras
    if fam["shots"] and model:
        for table, gt in ((raw, False), (raw_gt, True)):
            sm = XF.shotmaking(league, lbl, model, gt=gt)
            table["shotmk"] = pd.Series({e: v[0] for e, v in sm.items()}, dtype=float)
    rp = {}
    if rapm_mod is not None:
        try:
            rp = rapm_mod.load(league, lbl) or {}
        except Exception as e:  # noqa
            print("rapm unavailable:", e)
    # RAPM shows only above the measured pool threshold
    rp = {e: (dict(v, **({} if (v or {}).get("rapm_n", 0) >= C.RAPM_SHOW_POSS else {"rapm": None, "rapm_o": None, "rapm_d": None})))
          for e, v in rp.items()}
    for k in ("rapm", "rapm_o", "rapm_d", "bi", "onoff_luck"):
        raw[k] = pd.Series({e: (v or {}).get(k) for e, v in rp.items()}, dtype=float) if rp else np.nan
    if not fam["court"]:
        for k in ("rapm", "rapm_o", "rapm_d", "onoff", "onoff_luck"):
            raw[k] = np.nan
    # team-ratings context: schedule strength faced
    rt = RT.build(league, lbl)
    if rt:
        net = rt["table"].net
        opp_net = df.opp.map(net)
        w = A.counts(df).poss
        raw["sos"] = (opp_net * w).groupby(df.eid).sum() / w.groupby(df.eid).sum().replace(0, np.nan)
    main = df.groupby(["eid", "team"])["min"].sum().reset_index().sort_values("min", ascending=False)
    team_of = main.drop_duplicates("eid").set_index("eid").team
    teams_of = main.groupby("eid").team.apply(list)
    starts = starts_of(df)
    gp = df.groupby("eid").gid.nunique()
    gp_min = df[df["min"].notna()].groupby("eid").gid.nunique()      # games whose minutes are known (rebuild.py)
    return {"df": df, "t": t, "min_all": t_all["min"], "raw": raw, "raw_gt": raw_gt, "adj": adj_vals, "sched": sched, "pos": pos, "settle": st,
            "fam": fam, "gates": gates, "fit": fit, "team_of": team_of, "teams_of": teams_of, "gp": gp, "gp_min": gp_min, "gs": starts,
            "ratings": rt, "shots": shots, "method": method, "rapm": rp}


def qualified(sf, league):
    t = sf["t"]
    short = bool(L.LEAGUES[league].get("minors"))
    games = C.QUAL_MIN_GAMES_SHORT if short else C.QUAL_MIN_GAMES
    share = (t["min"] / t.tm_min5.replace(0, np.nan)).fillna(0)
    return (share >= C.QUAL_MIN_SHARE) & (sf["gp"].reindex(t.index).fillna(0) >= games)


def stat_values(sf):
    """{key: (raw Series, adjusted Series)} in display units, for every registry stat."""
    raw = sf["raw"]
    out = {}
    for s in C.STATS:
        rv = raw[s.key] if s.key in raw else pd.Series(dtype=float)
        av = sf["adj"].get(s.key)
        if av is not None and len(rv):
            # no raw value (a man with no possessions) means no adjusted one: the schedule fit would
            # otherwise hand him its intercept (0.2227 points a possession for three 0-minute men in 2026-27)
            av = av.where(rv.reindex(av.index).notna())
        av = av if av is not None else rv
        if len(rv) and s.unit != "per":
            # the same rule as the published row: a rate over no sample is no value, so it is in no pool
            # (Next Gen 2008-09: eleven qualified men with minutes and no possessions were ranked, then nulled)
            n = sample_of(sf, s).reindex(rv.index)
            rv = rv.where(~(n <= 0))
            av = av.where(~(n.reindex(av.index) <= 0))
        out[s.key] = (rv, av)
    return out


def sample_of(sf, s):
    col = A.SAMPLE.get(s.n) if s.n else None
    t = sf["t"]
    if s.n == "rapm_n":
        # the RAPM pool spans five seasons (and both pro competitions when fitted jointly)
        return pd.Series({e: (v or {}).get("rapm_n") for e, v in (sf.get("rapm") or {}).items()}, dtype=float).reindex(t.index)
    if col and col in t:
        return t[col]
    return t.poss


def build_season(league, lbl, people, model, rapm_mod, links):
    sf = season_frame(league, lbl, people, model, rapm_mod, links)
    if sf is None:
        return None
    lgcfg = L.LEAGUES[league]
    q = qualified(sf, league)
    vals = stat_values(sf)
    fam = sf["fam"]
    ids = list(sf["t"].index)
    bucket = pd.Series({e: (sf["pos"].get(e) or [None, None])[1] for e in ids})
    keys = [s.key for s in C.STATS]
    tracked = {s.key: fam.get(s.family, False) for s in C.STATS}
    if no_seconds(sf["gates"]):
        tracked["tr_freq"] = False
    if no_fouls_drawn(sf["df"]):
        tracked["fd"] = False
    # pools
    pool_info = {}
    pos_n = bucket[q].value_counts().to_dict()
    widened = {b: int(n) for b, n in pos_n.items() if n < C.MIN_POOL}
    for b in ("Guard", "Wing", "Big"):
        if pos_n.get(b, 0) < C.MIN_POOL:
            widened[b] = int(pos_n.get(b, 0))
    pool_info["pos"] = {"label": f"vs {lgcfg['name']} {{pos}}s, schedule-adjusted, {lbl}", "n": {k: int(v) for k, v in pos_n.items()},
                        "widened": widened, "widened_label": f"vs all {lgcfg['name']} players (too few {{pos}}s), schedule-adjusted, {lbl}"}
    pool_info["raw"] = {"label": f"vs {lgcfg['name']} {{pos}}s, raw, {lbl}", "n": pool_info["pos"]["n"], "widened": widened}
    pool_info["all"] = {"label": f"vs all {lgcfg['name']} players, schedule-adjusted, {lbl}", "n": {"all": int(q.sum())}}
    pool_info["age"] = {"label": f"vs {lgcfg['name']} players the same age (±0.5), schedule-adjusted", "n": {}}
    pc = {p: {} for p in POOLS}
    def _age(e):
        per = people.get(ID.wid_for(league, e)) or {}
        if per.get("age_withheld"):          # identity.age_check: a placeholder or impossible birthdate
            return None
        ac = per.get("age_cur")              # the cloud: the full build's age where this season's list has no date
        if not per.get("bdate") and ac and ac["season"] == lbl:
            return ac["age"] if league in ac["leagues"] else None
        a = ID.age_on(per.get("bdate"), lbl)
        lo, hi = lgcfg.get("age_plausible") or (14.5, 46.0)
        return a if a is not None and lo <= a <= hi else None
    ages = {e: _age(e) for e in ids}
    for s in C.STATS:
        rv, av = vals[s.key]
        if not tracked[s.key] or rv is None or len(rv) == 0:
            continue
        rv = rv.reindex(ids)
        av = av.reindex(ids)
        for b in ("Guard", "Wing", "Big"):
            m_b = (bucket == b) & q
            if b in widened:
                m_b = q
            dist_a = av[m_b].dropna().values
            dist_r = rv[m_b].dropna().values
            for e in bucket.index[bucket == b]:
                pc["pos"].setdefault(e, {})[s.key] = pct(dist_a, av.get(e), s.lower) if pd.notna(av.get(e)) else None
                pc["raw"].setdefault(e, {})[s.key] = pct(dist_r, rv.get(e), s.lower) if pd.notna(rv.get(e)) else None
        dist_all = av[q].dropna().values
        for e in ids:
            if pd.notna(av.get(e)):
                pc["all"].setdefault(e, {})[s.key] = pct(dist_all, av.get(e), s.lower)
            if bucket.get(e) not in ("Guard", "Wing", "Big"):   # no bucket (box-only player): the all-positions pool
                pc["pos"].setdefault(e, {})[s.key] = pc["all"].get(e, {}).get(s.key)
                pc["raw"].setdefault(e, {})[s.key] = pct(rv[q].dropna().values, rv.get(e), s.lower) if pd.notna(rv.get(e)) else None
    # settle: the likely value and k per stat
    st = sf["settle"]
    settle_k = {k: (v or {}).get("k") for k, v in st.items() if not k.startswith("_")}
    three = st.get("_three_prior") or [0.0, 0.45, 0.05]
    # position means (qualified, raw) for priors
    players = []
    for e in ids:
        per = people.get(ID.wid_for(league, e)) or {}
        pid = ID.wid_for(league, e)
        seas = per.get("seasons", {}).get(f"{league}/{lbl}") or {}
        minor = minor_of(per, league, lbl)
        age = ages.get(e)                                # an implausible age is withheld, not shown
        rawv, adjv, nv, lk, gtv = [], [], [], [], []
        for s in C.STATS:
            rv, av = vals[s.key]
            x = rv.get(e) if tracked[s.key] and rv is not None and e in rv.index else None
            y = av.get(e) if tracked[s.key] and av is not None and e in av.index else None
            dp = 6                              # 4 decimals made false ties (per-possession ~0.03, TS% 52.0833)
            rawv.append(r1(x, dp))
            rg = sf["raw_gt"]
            gtv.append(r1(rg[s.key].get(e), dp) if tracked[s.key] and s.key in rg and sf["fam"]["pbp"] else None)
            adjv.append(r1(y, dp) if s.key in AJ.RATE else None)
            n = sample_of(sf, s).get(e) if tracked[s.key] else None
            nv.append(r1(n, 1))
            if n is not None and not pd.isna(n) and n <= 0 and s.unit != "per":
                rawv[-1] = None                  # a rate over no sample is not zero: there is no sample
                gtv[-1] = None
                adjv[-1] = None
            k = settle_k.get(s.settle) if s.settle in settle_k else settle_k.get(s.key)
            likely = None
            if k and n is not None and x is not None and n < k and (s.key in ST.STATS or s.key in ST.ONOFF):
                if s.key == "fg3":
                    ftp = (rv.get(e) if False else (sf["raw"]["ft"].get(e) if "ft" in sf["raw"] else None))
                    tpr = sf["raw"]["tpar"].get(e) if "tpar" in sf["raw"] else None
                    prior = (three[0] + three[1] * ((ftp or 72) / 100) + three[2] * ((tpr or 35) / 100)) * 100
                else:
                    b = bucket.get(e)
                    msk = q & ((bucket == b) if b else True)
                    prior = float(rv[msk].mean()) if msk.any() else None
                likely = r1(ST.likely(float(x), float(n), float(k), prior), 4)
            lk.append(likely)
        tm = sf["team_of"].get(e)
        img = None if minor else seas.get("img")
        gp, timed = int(sf["gp"].get(e, 0)), int(sf["gp_min"].get(e, 0))
        players.append({
            "id": pid, "name": display_name(per) if per.get("name") else display_name({"name": sf["df"][sf["df"].eid == e].name.iloc[0]}),
            "team": tm, "teams": sf["teams_of"].get(e, [tm]), "pos": bucket.get(e), "listed": seas.get("pos"),
            "nat": per.get("nat"), "iso": F.iso(per.get("nat")), "nat_name": per.get("nat_name"),
            "age": r1(age, 1), "ht": per.get("ht"), "wt": per.get("wt"), "minor": bool(minor), "img": img,
            "gp": gp, "gs": None if sf["gs"] is None else int(sf["gs"].get(e, 0)), "min": r1(sf["t"]["min"].get(e), 1) if timed else None,
            "min_all": r1(sf["min_all"].get(e), 1) if timed else None,   # minutes played; min goes with poss (garbage time out) for per 40
            **({"gp_min": timed} if timed < gp else {}),                 # minutes a game is over these
            "poss": r1(sf["t"].poss.get(e), 1) if timed else None, "q": bool(q.get(e)),
            "raw": rawv, "adj": adjv, "gt": gtv, "n": nv, "likely": lk,
            "pc": {p: [None if rawv[i] is None else (pc[p].get(e) or {}).get(k) for i, k in enumerate(keys)] for p in POOLS},
            "links": (links or {}).get(pid) or {},
        })
    return {"sf": sf, "players": players, "keys": keys, "tracked": tracked, "pool_info": pool_info, "settle_k": settle_k,
            "q": q, "bucket": bucket, "vals": vals, "ages": ages}


def age_pools(pubs):
    """The age pool, from published values only (so a merge rebuild reproduces it exactly): same
    competition and season, qualified, age within ±0.5 of his (ages as published, to 0.1); under 20
    there, every season of the competition. Schedule-adjusted where the stat has an adjusted value."""
    by_lg = defaultdict(list)
    for (lg, lbl), pub in pubs.items():
        by_lg[lg].append((lbl, pub))
    for lg, items in by_lg.items():
        keys = items[0][1]["stats"]
        pool = defaultdict(list)          # key -> [(season, age, value)]
        for lbl, pub in items:
            for p in pub["players"]:
                if not p["q"] or p["age"] is None:
                    continue
                for i, k in enumerate(keys):
                    v = p["adj"][i] if p["adj"][i] is not None else p["raw"][i]
                    if v is not None and pub["tracked"].get(k):
                        pool[k].append((lbl, p["age"], v))
        arr = {k: (np.array([x[0] for x in v]), np.array([x[1] for x in v], float), np.array([x[2] for x in v], float))
               for k, v in pool.items()}
        for lbl, pub in items:
            pub["pools"]["age"]["n"] = {}
            for p in pub["players"]:
                out = []
                for i, k in enumerate(keys):
                    v = p["adj"][i] if p["adj"][i] is not None else p["raw"][i]
                    if v is None or p["age"] is None or k not in arr or not pub["tracked"].get(k):
                        out.append(None)
                        continue
                    se, ag, val = arr[k]
                    near = np.abs(ag - p["age"]) <= 0.5 + 1e-9
                    same = near & (se == lbl)
                    d = val[same] if same.sum() >= C.MIN_POOL else val[near]
                    out.append(pct(d, v, C.BY_KEY[k].lower) if len(d) >= C.MIN_POOL else None)
                p["pc"]["age"] = out


def _wce_ids(obj, league, codes):
    """Lineup files carry source person codes; the public files carry WCE ids everywhere."""
    if isinstance(obj, dict):
        return {k: _wce_ids(v, league, codes) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_wce_ids(v, league, codes) for v in obj]
    if isinstance(obj, str) and obj in codes:
        return ID.wid_for(league, obj)
    return obj


def starts_of(df):
    """{eid: games started}, or None for a season whose box scores name no starter: not tracked is not zero (B617)."""
    return df.groupby("eid").starter.sum() if df.starter.any() else None


def without_pm(g):
    """One team's games with no plus-minus: the feed sends 0 for every man (EuroLeague to 2011-12, ABA to 2013-14).
    A real one is never all zeros, because a team's plus-minuses add up to five times its margin (B617)."""
    real = g.pm.fillna(0).ne(0).groupby(g.gid).any()
    return set(real[~real].index)


def team_files(league, lbl, out, people):
    """Per team: game logs, splits, binned shot charts (WCE aggregation), lineups."""
    sf = out["sf"]
    df = sf["df"]
    meta = A.load(league, lbl, "games") or {}
    rt = sf["ratings"]
    net = rt["table"].net if rt else pd.Series(dtype=float)
    top_half = set(net[net >= net.median()].index) if len(net) else set()
    sizes = {}
    lineup_dir = os.path.join(SZ.OUT, "lineups", league, lbl)
    for team, g in df.groupby("team"):
        logs = defaultdict(list)
        no_pm = without_pm(g)
        for r in g.sort_values(["date", "gid"]).itertuples():
            logs[ID.wid_for(league, r.eid)].append([r.gid, r.date, r.opp, int(bool(r.home)), r1(r.min, 1), int(r.pts), int(r.reb),
                                                      int(r.ast), int(r.stl), int(r.blk), int(r.tov), int(r.fgm), int(r.fga),
                                                      int(r.fg3m), int(r.fg3a), int(r.ftm), int(r.fta), int(r.pf), r1(r.poss, 1),
                                                      None if r.gid in no_pm else r1(r.pm, 0), r1(r.pir, 0)])
        # splits
        splits = {}
        sp_defs = {
            "home": g.home.astype(bool), "away": ~g.home.astype(bool),
            "regular": g.phase.isin(["RS"]), "second": g.phase.isin(["TS", "PT"]) & (league == "aba"), "playin": g.phase.isin(["PI"]),
            "playoffs": g.phase.isin(["PO", "QF", "SF", "F"]), "finalfour": g.phase.isin(["FF"]),
            "vs_top_half": g.opp.isin(top_half),
        }
        for mth in sorted({(d or "")[:7] for d in g.date if d}):
            sp_defs["m" + mth] = g.date.str[:7] == mth
        for name, m in sp_defs.items():
            if not m.any():
                continue
            t, r = A.player_table(league, lbl, df=g[m.values])
            for e in t.index:
                splits.setdefault(ID.wid_for(league, e), {})[name] = {
                    "gp": int(g[m.values & (g.eid == e).values].gid.nunique()), "min": r1(t["min"][e]), "poss": r1(t.poss[e]),
                    "pts": r1(r.pts[e], 4), "ts": r1(r.ts[e]), "efg": r1(r.efg[e]), "fg3": r1(r.fg3[e]), "ft": r1(r.ft[e]),
                    "ast": r1(r.ast[e], 4), "reb": r1(r.reb[e], 4), "tov_pct": r1(r.tov_pct[e]), "usg": r1(r.usg[e]),
                    "stl_pct": r1(r.stl_pct[e]), "blk_pct": r1(r.blk_pct[e]), "pir": r1(r.pir[e]),
                    "onoff": r1(r.onoff[e]) if sf["fam"]["court"] else None}
        # shot charts: zone table and 75 cm bins, plus the team's
        charts = {}
        if sf["fam"]["shots"]:
            for s in sf["shots"]:
                if s["team"] != team or s.get("x") is None or not s.get("eid"):
                    continue
                pid = ID.wid_for(league, s["eid"])
                c = charts.setdefault(pid, {"z": {}, "bins": {}})
                z, _ = Z.zone(s["x"], s["y"], s["three"], lbl)
                zz = c["z"].setdefault(z, [0, 0])
                zz[0] += 1
                zz[1] += int(s["made"])
                bx, by = int(math.floor(s["x"] / GRID_CM)), int(math.floor(s["y"] / GRID_CM))
                bb = c["bins"].setdefault(f"{bx},{by}", [0, 0])
                bb[0] += 1
                bb[1] += int(s["made"])
            for pid, c in charts.items():
                c["bins"] = [[int(k.split(",")[0]), int(k.split(",")[1]), v[0], v[1]] for k, v in sorted(c["bins"].items())]
        lu = None
        lp = os.path.join(lineup_dir, f"{team}.json")
        if os.path.exists(lp) and sf["fam"]["court"]:
            lu = _wce_ids(json.load(open(lp)), league, set(df.eid))
        obj = {"league": league, "season": lbl, "team": team, "logs": logs, "splits": splits, "charts": charts,
               "grid_cm": GRID_CM, "lineups": lu,
               "log_cols": ["gid", "date", "opp", "home", "min", "pts", "reb", "ast", "stl", "blk", "tov", "fgm", "fga",
                            "fg3m", "fg3a", "ftm", "fta", "pf", "poss", "pm", "pir"]}
        sizes[team] = write(f"{league}/{lbl}/team/{team}", obj)
    return sizes


def rosters(league, df):
    """{club: [[player, his minutes for it, his games for it]]}, most minutes first, from its own games. A man who moved is
    on both rosters with what he did for each (B526): the season row has only his totals, under his last club."""
    out = {}
    df = df.assign(pid=df.eid.map(lambda e: ID.wid_for(league, e)))         # two of the feed's ids can be one man
    for team, g in df.groupby("team"):
        rows = [[i, r1(x["min"].sum(min_count=1), 1), int(x.gid.nunique())] for i, x in g.groupby("pid")]
        out[team] = sorted(rows, key=lambda z: (-(z[1] or 0), z[0]))
    return out


def shown(p, i):
    """The value on his card: schedule-adjusted where the stat has one. His percentile is this number's, so a career row or a
    draft card that prints the raw one beside it shows two numbers for one season (B525)."""
    return p["adj"][i] if p["adj"][i] is not None else p["raw"][i]


def teams_file(league, lbl, out):
    sf = out["sf"]
    rt = sf["ratings"]
    tm = pd.DataFrame(A.load(league, lbl, "team") or [])
    meta = A.load(league, lbl, "games") or {}
    names = {}
    records = RT.records(meta)
    for m in meta.values():
        for code, t in (m.get("teams") or {}).items():
            names[code] = {"name": t.get("name"), "short": t.get("short"), "abbr": t.get("abbr")}
    rows = []
    if tm.empty:
        return 0
    g = tm.groupby("team").sum(numeric_only=True)
    ros = rosters(league, sf["df"])
    here = {p["id"] for p in out["players"]}
    ros = {t: [r for r in rows if r[0] in here] for t, rows in ros.items()}
    have = {t for t, rows in ros.items() if rows}       # every club with a man on file, his last or not (Next Gen's select side)
    for team in g.index:
        if team not in have:
            continue        # no player on the box all season (Next Gen 2004-05 JPU: two empty boxes)
        x = g.loc[team]
        efg = (x.fgm + 0.5 * x.fg3m) / max(1, x.fga)
        tovp = (x.tov + x.team_tov) / max(1, x.fga + C.FT_FACTOR * x.fta + x.tov + x.team_tov)
        orb = (x.oreb + x.team_oreb) / max(1, x.oreb + x.team_oreb + x.opp_dreb)
        ftr = x.fta / max(1, x.fga)
        oefg = (x.opp_fgm + 0.5 * x.opp_fg3m) / max(1, x.opp_fga)
        otov = x.opp_tov / max(1, x.opp_fga + C.FT_FACTOR * x.opp_fta + x.opp_tov)
        drb = x.dreb / max(1, x.dreb + x.opp_oreb)
        oftr = x.opp_fta / max(1, x.opp_fga)
        r = rt["table"].loc[team] if rt is not None and team in rt["table"].index else None
        roster = ros[team]
        # shot diet from the rebuilt shots
        diet = {}
        if sf["fam"]["shots"]:
            zs = defaultdict(int)
            n = 0
            for s in sf["shots"]:
                if s["team"] == team and s.get("x") is not None:
                    z, _ = Z.zone(s["x"], s["y"], s["three"], lbl)
                    zs[z] += 1
                    n += 1
            diet = {z: r1(100 * zs[z] / n) for z in Z.ZONES} if n else {}
        rec = records[team]
        rows.append({"team": team, **names.get(team, {}), "gp": rec["gp"], "w": rec["w"], "l": rec["l"],
                     **({"d": rec["d"]} if rec["d"] else {}),
                     "adjo": r1(r.adjo) if r is not None else None, "adjd": r1(r.adjd) if r is not None else None,
                     "net": r1(r.net) if r is not None else None, "ortg": r1(r.ortg) if r is not None else None,
                     "drtg": r1(r.drtg) if r is not None else None, "tempo": r1(r.tempo) if r is not None else None,
                     "sos": r1(r.sos) if r is not None else None, "luck": r1(rec["luck"]),
                     "four": {"efg": r1(100 * efg), "tov": r1(100 * tovp), "orb": r1(100 * orb), "ftr": r1(100 * ftr),
                              "oefg": r1(100 * oefg), "otov": r1(100 * otov), "drb": r1(100 * drb), "oftr": r1(100 * oftr)},
                     "diet": diet, "roster": roster})
    rows.sort(key=lambda z: -(z["net"] or -99))
    return write(f"{league}/{lbl}/teams", {"league": league, "season": lbl,
                                          "home_per100": r1(rt["home_per100"], 2) if rt else None,
                                          "test": rt["test"] if rt else None, "teams": rows})


def games_file(league, lbl):
    meta = A.load(league, lbl, "games") or {}
    rows = []
    for gid, m in sorted(meta.items(), key=lambda kv: (kv[1].get("date") or "", kv[0])):
        t = m["teams"]
        rows.append([gid, m.get("date"), (m.get("meta") or {}).get("phase"), m["home"], m["away"],
                     t[m["home"]]["score"], t[m["away"]]["score"], int(bool((m.get("meta") or {}).get("neutral"))),
                     (m.get("meta") or {}).get("round")])
    return write(f"{league}/{lbl}/games", {"league": league, "season": lbl,
                                          "cols": ["gid", "date", "phase", "home", "away", "hs", "as", "neutral", "round"], "games": rows}), rows


def season_pub(league, lbl, out):
    """The published season object (players.json) and its index entry."""
    sf = out["sf"]
    pub = {"league": league, "season": lbl, "tier": sf["gates"].get("tier"), "families": sf["fam"],
           "stats": out["keys"], "tracked": out["tracked"], "pools": out["pool_info"], "settle": out["settle_k"],
           "settle_beyond": sorted(k for k, v in out["sf"]["settle"].items() if not k.startswith("_") and (v or {}).get("beyond")),
           "adjust_method": sf["method"], "per_display": C.PER_DISPLAY, "drops": drops_of(sf), "players": out["players"]}
    dates = [d for d in sf["df"].date if d]
    arc, corner = L.three_line(lbl)
    meta = {"season": lbl, "tier": sf["gates"].get("tier"), "families": sf["fam"], "games": sf["gates"].get("games"),
            "three_line": {"arc": int(round(arc * 100)), "corner": int(round(corner * 100))},
            "through": max(dates) if dates else None, "players": len(out["players"]), "qualified": int(out["q"].sum()),
            "teams": int(sf["df"].team.nunique()), "drops": drops_of(sf), "pool_n": out["pool_info"]["pos"]["n"]}
    return pub, meta


def drops_of(sf):
    fam, g = sf["fam"], sf["gates"]
    d = []
    if g.get("tier") == "box":
        d.append("box scores only: play-by-play starts in a later season")
        if no_fouls_drawn(sf["df"]):
            d.append("fouls drawn not tracked: many of the season's box scores leave them out")
    else:
        pc = lambda k: f"{100 * ((g.get(k) or {}).get('share') or 0):.1f}%"
        if not fam["pbp"]:
            d.append(f"play-by-play stats, on/off, lineups and RAPM dropped: the season's play-by-play matched the "
                     f"official box on {pc('box')} of player-games (the gate is 99%)")
        elif g.get("court_held"):
            d.append("lineups, on/off and RAPM not published: the game clock they need was wrong in the league's feed and "
                     "has been repaired, and RAPM has not been fitted on it yet")
        elif not fam["court"]:
            d.append(f"lineups, on/off and RAPM dropped: five on the floor in {pc('five')} of team-games and stint "
                     f"minutes within a minute of the box on {pc('minutes')} of player-games (the gates are 95%)")
        if not fam["shots"] and L.LEAGUES.get(g.get("league"), {"shots_from": 0})["shots_from"] is None:
            d.append("shot locations not tracked: the league does not open them")
        elif not fam["shots"]:
            d.append("shot maps dropped: the season's coordinates failed the zone fit")
        if no_seconds(g):
            d.append("transition share of shots not tracked: the feed's clock has whole minutes only")
        n = len(g.get("poss_from_box") or [])
        if n:
            d.append(f"possessions estimated from the box score in {n} game{'' if n == 1 else 's'} whose play-by-play has no usable order")
    return d


# ------------------------------------------------------------------ cross-season files

def opens_on(seasons):
    """The season a search opens: his latest; in a season with two leagues, not the one that yields (leagues.py)."""
    now = [s for s in seasons if s["season"] == seasons[-1]["season"]]
    return ([s for s in now if not L.LEAGUES[s["league"]].get("yields")] or now)[-1]


def careers_and_people(pubs):
    car = defaultdict(lambda: {"seasons": []})
    for (league, lbl), out in pubs.items():
        keys = out["stats"]
        ix = {k: i for i, k in enumerate(keys)}
        for p in out["players"]:
            c = car[p["id"]]
            if "name" not in c or not L.LEAGUES[league].get("yields"):
                c["name"], c["nat"], c["iso"] = p["name"], p["nat"], p["iso"]
            c["minor"] = p["minor"] or c.get("minor", False)
            c["links"] = p["links"]
            c["seasons"].append({"league": league, "season": lbl, "team": p["team"], "pos": p["pos"], "gp": p["gp"],
                                 "min": p["min"], "min_all": p.get("min_all"), "poss": p["poss"], "age": p["age"], "q": p["q"],
                                 **{k: shown(p, ix[k]) for k in ("pts", "ts", "ast", "reb", "usg", "fg3", "bi", "rapm", "pir") if k in ix},
                                 "pc": {k: p["pc"]["pos"][ix[k]] for k in ("pts", "ts", "ast", "reb", "usg", "fg3", "bi", "rapm") if k in ix}})
    shards = defaultdict(dict)
    for pid, c in car.items():
        c["seasons"].sort(key=lambda s: (s["season"], L.LEAGUES[s["league"]]["tier"]))
        shards[shard(pid)][pid] = c
    for i in range(SHARDS):
        write(f"careers/{i:02d}", shards.get(i, {}))
    idx = []
    for pid, c in car.items():
        last = opens_on(c["seasons"])
        idx.append([pid, c["name"], c["iso"], last["league"], last["season"], last["team"], int(bool(c.get("minor"))), last["pos"],
                    sorted({s["league"] for s in c["seasons"]})])
    idx.sort(key=lambda r: r[1])
    # ids retired by manual/same_player.csv -> the id he keeps, so an old link still opens his card
    moved = {ID.wid("euroleague", o): ID.wid("euroleague", n) for o, n in sorted(el.same_player().items())}
    write("people", {"cols": ["id", "name", "iso", "league", "season", "team", "minor", "pos", "leagues"], "people": idx,
                     "moved": {o: n for o, n in moved.items() if n in car}})
    return car


def countries_file(car):
    out = defaultdict(lambda: {"players": []})
    names = {}
    for pid, c in car.items():
        code = c.get("nat")
        if not code:
            continue
        for s in c["seasons"]:
            out[code]["players"].append([pid, s["league"], s["season"], s["team"]])
    for code, v in out.items():
        v["iso"] = F.iso(code)
        v["n"] = len({x[0] for x in v["players"]})
    write("countries", dict(out))
    return {k: v["n"] for k, v in out.items()}


def read_pub(rel):
    p = os.path.join(PUBLIC, rel + ".json.gz")
    return json.load(gzip.open(p)) if os.path.exists(p) else None


def front_file(pubs):
    """The latest round's leaders (per game, from the published game logs) and the top five teams by
    adjusted net rating, per league. The latest round is every game sharing the round number of the
    league's newest game, in that game's competition (a Next Gen tournament is its own competition);
    its first and last dates go with it, so a league between rounds still says when it last played."""
    front = {"leagues": {}}
    for l in L.published():
        lg = l["key"]
        seasons = sorted(s for (g, s) in pubs if g == lg)
        if not seasons:
            continue
        cur = seasons[-1]
        teams = read_pub(f"{lg}/{cur}/teams") or {"teams": []}
        gf = read_pub(f"{lg}/{cur}/games") or {"cols": [], "games": []}
        gi = {k: i for i, k in enumerate(gf["cols"])}
        games = [g for g in gf["games"] if g[gi["date"]]]
        lead, rnd = {}, None
        if games:
            last = max(games, key=lambda g: (g[gi["date"]], g[gi["gid"]]))
            comp = last[gi["gid"]].rsplit("_", 1)[0]
            rno = last[gi["round"]] if "round" in gi else None
            ids = {g[gi["gid"]] for g in games if g[gi["gid"]].rsplit("_", 1)[0] == comp
                   and (rno is None or g[gi["round"]] == rno)}
            dates = sorted(g[gi["date"]] for g in games if g[gi["gid"]] in ids)
            rnd = {"round": rno, "first": dates[0], "last": dates[-1], "games": len(ids)}
            agg = defaultdict(lambda: [0, 0.0, 0, 0, 0, 0])
            for t in teams["teams"]:
                tf = read_pub(f"{lg}/{cur}/team/{t['team']}") or {}
                for pid, rows in (tf.get("logs") or {}).items():
                    for g in rows:
                        if g[0] in ids:
                            a = agg[pid]
                            a[0] += 1; a[1] += g[4] or 0; a[2] += g[5]; a[3] += g[6]; a[4] += g[7]; a[5] += g[20] or 0
            ok = {pid: a for pid, a in agg.items() if a[1] >= 15 * a[0]}
            for j, k in ((2, "pts"), (3, "reb"), (4, "ast"), (5, "pir")):
                top = sorted(ok.items(), key=lambda kv: (-kv[1][j] / kv[1][0], kv[0]))[:5]
                lead[k] = [[pid, r1(a[j] / a[0], 1), a[0]] for pid, a in top]
        top = [[t["team"], t["net"], t["w"], t["l"]] for t in teams["teams"][:5]]
        front["leagues"][lg] = {"season": cur, "round": rnd, "week": [rnd["first"], rnd["last"]] if rnd else None,
                                "leaders": lead, "top_teams": top}
    write("front", front)


DRAFT_KEYS = ["pts", "ts", "usg", "ast_pct", "tov_pct", "reb", "orb_pct", "drb_pct", "stl_pct", "blk_pct", "fg3", "ft", "bi"]


def draft_file(pubs, links):
    """NBA Draft Savant's international prospects (§10): the 2027 class on, plus the 2026 class's
    non-NCAA picks. Each reads his pre-draft season (the season ending in his draft year) from here,
    with International Savant's own pool. NOT ranked in Draft Savant's NCAA-heavy class pool; the card
    says so. Served as /intl/draft.json and fetched by public/draft-savant.html like /cbb/links.json."""
    dp = os.path.join(PUBLIC, "..", "data.json")
    if not os.path.exists(dp):
        return 0
    draft = {p["id"]: p for p in json.load(open(dp))["players"]}
    by_intl = {pid: v["draft"] for pid, v in links.items() if v.get("draft")}
    reg = {s.key: s for s in C.STATS}
    out = {}
    for pid, did in by_intl.items():
        p = draft.get(did)
        if not p or (p.get("draft_year") or 0) < 2026:
            continue
        if p["draft_year"] == 2026 and "not NCAA" not in (p.get("college") or ""):
            continue
        lbl = L.label(p["draft_year"] - 1)
        best = None
        for (lg, s), o in pubs.items():
            if s != lbl:
                continue
            me = next((x for x in o["players"] if x["id"] == pid), None)
            if me and (best is None or (L.LEAGUES[lg]["tier"], -(me["min"] or 0)) < (L.LEAGUES[best[0]]["tier"], -(best[2]["min"] or 0))):
                best = (lg, o, me)
        if not best:
            continue
        lg, o, me = best
        ix = {k: i for i, k in enumerate(o["stats"])}
        lab = o["pools"]["pos"]["label"].replace("{pos}", (me["pos"] or "player").lower())
        if me["pos"] in o["pools"]["pos"].get("widened", {}):
            lab = o["pools"]["pos"]["widened_label"].replace("{pos}", me["pos"].lower())
        stats = []
        for k in DRAFT_KEYS:
            if k not in ix or not o["tracked"].get(k):
                continue
            v = shown(me, ix[k])
            if v is None:
                continue
            s = reg[k]
            stats.append([k, s.label, s.unit, round(v * C.PER_DISPLAY, 1) if s.unit == "per" else v, me["pc"]["pos"][ix[k]],
                          bool(me["n"][ix[k]] is not None and (o["settle"].get(s.settle) or 0) > (me["n"][ix[k]] or 0))])
        out[did] = {"id": pid, "league": lg, "league_name": L.LEAGUES[lg]["name"], "season": lbl, "team": me["team"],
                    "gp": me["gp"], "min": me["min_all"] if me.get("min_all") is not None else me["min"], "pos": me["pos"], "pool": lab, "per": C.PER_DISPLAY, "stats": stats,
                    "url": f"/international-savant?league={lg}&season={lbl}&p={pid}"}
    return write("draft", {"note": "International Savant numbers for NBA Draft Savant prospects. Percentiles are vs "
                                   "International Savant's own pool, not the draft class.", "by_draft": out,
                           "by_intl": {v["id"]: k for k, v in out.items()}})


def index_file(pubs, metas, country_counts):
    leagues = []
    for key, l in L.LEAGUES.items():
        seasons = [metas[(lg, lbl)] for (lg, lbl) in sorted(metas, key=lambda k: k[1], reverse=True) if lg == key]
        top_nat = []
        if seasons and (key, seasons[0]["season"]) in pubs:
            cnt = pd.Series([p["nat"] for p in pubs[(key, seasons[0]["season"])]["players"] if p["nat"]]).value_counts()
            cnt = cnt.sort_index().sort_values(ascending=False, kind="stable").head(3)
            top_nat = [[c, F.iso(c)] for c in cnt.index]
        leagues.append({k: l.get(k) for k in ("key", "name", "short", "region", "level", "tier", "minors", "pir_label",
                                              "default_pool", "pools", "publish", "terms")}
                       | {"phases": l.get("phases"), "box_from": L.label(l["box_from"]) if l.get("box_from") is not None else None,
                          "pbp_from": L.label(l["pbp_from"]) if l.get("pbp_from") is not None else None,
                          "shots_from": L.label(l["shots_from"]) if l.get("shots_from") is not None else None,
                          "seasons": seasons, "top_nat": top_nat})
    published = [x for x in leagues if x["publish"] and x["seasons"]]
    through = max((s["through"] for x in published for s in x["seasons"] if s["through"]), default=None)
    cc = sorted(country_counts.items(), key=lambda kv: (-kv[1], kv[0]))
    # `built` is the newest data date, not the clock: a rebuild of unchanged data writes identical bytes
    credit = ("Data: " + ", ".join(sorted({L.LEAGUES[x["key"]]["source_name"] for x in published if L.LEAGUES[x["key"]].get("source_name")}))
              + ". Derived by WCE: rates, percentiles, ratings, lineups and zones.")
    write("index", {"product": "International Savant", "version": C.VERSION, "built": through, "through": through,
                    "credit": credit,
                    "leagues": published,
                    "countries": [{"code": c, "iso": F.iso(c), "n": n} for c, n in cc],
                    "per_display": C.PER_DISPLAY, "files": {"registry": "registry", "people": "people", "countries": "countries",
                                                              "movers": "movers", "front": "front", "draft": "draft",
                                                              "careers_shards": SHARDS}})


def build(pairs=None, merge=False, log=print):
    """Full build: every published league-season with private outputs. Merge (`pairs` given, merge=True):
    rebuild those seasons from private outputs and read every other season back from public/intl, so the
    cross-season files come out exactly as a full build would write them."""
    people = ID.load()
    model = XF.load_model()
    try:
        from intl import rapm as RP
    except Exception:  # noqa
        RP = None
    links = ID.load_links()
    have = [(l["key"], lbl) for l in L.published() for lbl in L.season_labels(l["key"]) if A.load(l["key"], lbl, "rows")]
    todo = pairs if pairs else have
    write("registry", C.registry(L.LEAGUES))
    pubs, metas, sizes = {}, {}, {}
    for lg, lbl in todo:
        out = build_season(lg, lbl, people, model, RP, links)
        if out is None:
            continue
        pubs[(lg, lbl)], metas[(lg, lbl)] = season_pub(lg, lbl, out)
        sizes[f"{lg}/{lbl}/teams"] = teams_file(lg, lbl, out)
        sizes[f"{lg}/{lbl}/games"], _ = games_file(lg, lbl)
        for t, n in team_files(lg, lbl, out, people).items():
            sizes[f"{lg}/{lbl}/team/{t}"] = n
        log(f"{lg} {lbl}: {len(out['players'])} players, {int(out['q'].sum())} qualified, families {out['sf']['fam']}")
    if merge:
        old = read_pub("index") or {"leagues": []}
        old_meta = {(x["key"], s["season"]): s for x in old["leagues"] for s in x["seasons"]}
        for l in L.published():
            for lbl in L.season_labels(l["key"]):
                k = (l["key"], lbl)
                if k in pubs:
                    continue
                pub = read_pub(f"{l['key']}/{lbl}/players")
                if pub and k in old_meta:
                    pubs[k], metas[k] = pub, old_meta[k]
    order = [(l["key"], lbl) for l in L.published() for lbl in L.season_labels(l["key"]) if (l["key"], lbl) in pubs]
    pubs = {k: pubs[k] for k in order}
    age_pools(pubs)
    for (lg, lbl), pub in pubs.items():
        sizes[f"{lg}/{lbl}/players"] = write(f"{lg}/{lbl}/players", pub)
    car = careers_and_people(pubs)
    cc = countries_file(car)
    front_file(pubs)
    index_file(pubs, metas, cc)
    from intl import movers as MV
    MV.build(pubs, log=log)
    draft_file(pubs, links)
    big = {k: v for k, v in sizes.items() if v > 5_000_000}
    log(f"files {len(sizes)}, largest raw {max(sizes.values()) if sizes else 0} bytes, over 5 MB raw: {big}")
    return pubs, sizes


if __name__ == "__main__":
    args = sys.argv[1:]
    if args and args[0] == "--merge":
        rest = args[1:]
        build(list(zip(rest[::2], rest[1::2])), merge=True)
    else:
        build()
