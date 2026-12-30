"""
playmaking.py: how good the shots a man's assists made were, for the men who took them (Dec 2026).

A PASS IS WORTH THE LOOK IT MADE. Every assisted basket gets the points it was worth BEFORE it went in: its value times
the chance that shooter makes that shot. The chance has two halves. The league half is how often an
average NBA player makes it: the spot, the kind of shot, the clock. The shooter half moves it by how he has done on that
kind before that day, so an open three is worth more to Buddy Hield than to Rudy Gobert, and a lob more to Giannis than to
Trae Young. Both are fitted by playmaking_fit.py. Nothing about the pass itself is guessed, and nothing here says the ball went in because of it.

    look       average points a look was worth, over his assists
    good       share of his assists worth more than the season's average NBA shot (about 1.08 points)
    gain       look, less what those same shooters' average shot is worth
    open       share of his assists that went to a shooter with no defender within 4 feet

WHO THREW IT. ESPN's play-by-play names the passer on every assisted basket, and on nothing else: the passes that led to
a miss are not in look, good or gain. A man's number is about the assists he got, not every pass he threw.

HOW OPEN. The NBA counts each player's shots by closest defender, never shot by shot. The Mac asks for one day, one
quarter and one range at a time (openness_days.py), so when a man's makes of that value that quarter all sit in one
range, the range is known; when they sit in more than one, it is not, unless all are on the same side of 4 feet.
An unsettled assist counts by the odds: two makes, one open and one not, are half an open assist each. Leaving them out
would tilt the share toward quiet quarters. How many were certain is always given beside the share. Days the Mac has not read yet are "not tracked", never 0.

THE COUNTS STAY ON THE MAC (Adam, Dec 30 2026: "keep them private"). label() and open_totals() run there, on the counts
as the NBA gave them, and only open_totals()'s season totals are uploaded: for a passer the page grades, the share, how
many assists it covers, the average for his kinds of shots, and the open count of his few most common setups. No day,
quarter, range, defender distance or single shot leaves the Mac. The cloud (Live) puts those totals beside the rest.
"""
import datetime as dt
import json
import math
import os

import numpy as np
import pandas as pd

import xfg_model as X

HERE = os.path.dirname(os.path.abspath(__file__))
SEED = os.path.join(HERE, "seed", "playmaking.json")
LEAGUE = os.path.join(HERE, "seed", "playmaking_league.joblib")
KINDS = ["set3", "off3", "mid", "paint", "rim", "lob"]
FAMILY = {"set3": "three", "off3": "three", "mid": "mid", "paint": "mid", "rim": "rim", "lob": "rim"}
SHRINK = 30          # league-average shots added to a shooter's own when his usual shot is worked out
EPOCH = dt.date(2020, 1, 1).toordinal()


def _logit(p):
    return np.log(p / (1 - p))


def kinds(action, three, zone):
    """Six kinds of shot. A three is `off3` when its name says it came off a move, `set3` otherwise."""
    a = action.astype(str).str.lower()
    move = a.str.contains("pull|step back|fade|turnaround|running|driving")
    lob = a.str.contains("alley|dunk")
    return np.select([three & move, three, lob, zone == "Restricted Area", zone == "In The Paint (Non-RA)"],
                     ["off3", "set3", "lob", "rim", "paint"], "mid")


def spot_features(df):
    three = df.SHOT_TYPE.astype(str).str.startswith("3")
    return np.c_[df.LOC_X.astype(float), df.LOC_Y.astype(float), df.SHOT_DISTANCE.astype(float), np.where(three, 3., 2.)]


def score_league(df, model):
    """One season's shot-chart rows -> made, value, kind, day and p0, the chance an average NBA player makes it,
    centred so the season's average chance is what the season has made (one shift, as xfg_model does for the card)."""
    three = df.SHOT_TYPE.astype(str).str.startswith("3")
    df = df.assign(LOC_X=df.LOC_X.astype(float), LOC_Y=df.LOC_Y.astype(float))
    p = model["clf"].predict_proba(X.features(df, model["actions"]))[:, 1]
    y = df.SHOT_MADE_FLAG.astype(int).values
    p = X.apply_shift(p, X.season_shift(p, y))
    q = model["spot"].predict_proba(spot_features(df))[:, 1]
    q = X.apply_shift(q, X.season_shift(q, y))
    d = pd.to_datetime(df.GAME_DATE.astype(str), format="%Y%m%d")
    return pd.DataFrame(dict(pid=df.PLAYER_ID.astype(int).values, made=y, value=np.where(three, 3, 2), day=(d.map(dt.datetime.toordinal) - EPOCH).values,
                             kind=kinds(df.ACTION_TYPE, three, df.SHOT_ZONE_BASIC), p0=np.clip(p, .01, .99),
                             spot=np.clip(q, .01, .99)))


def features(s, prior, half, K):
    """One row per shot: what the shooter half reads, from the league's chance and his shots on EARLIER days. `prior`
    is seed/playmaking.json's (ref, past), his sums when the season began."""
    ref, past = prior.get("ref"), prior.get("past", {})
    q = pd.DataFrame(dict(pid=s.pid.values, kind=s.kind.values, day=s.day.values, r=s.made.values - s.p0.values,
                          v=s.p0.values * (1 - s.p0.values), n=1.0))
    cols = {}
    for key in ("kind", "fam", "all"):
        q["key"] = q.kind if key == "kind" else q.kind.map(FAMILY) if key == "fam" else "all"
        g = q.groupby(["pid", "key", "day"], sort=True)[["r", "v", "n"]].sum().reset_index()
        up = np.exp(np.log(2) * (g.day - g.day.min()) / half)
        c = g[["r", "v", "n"]].mul(up, axis=0)
        c = (c.groupby([g.pid, g.key]).cumsum() - c).div(up, axis=0)
        if past:
            down = np.exp(-np.log(2) * (g.day - ref) / half)
            old = {}
            for p, ks in past.items():
                for k, v in ks.items():
                    o = old.setdefault((int(p), k if key == "kind" else FAMILY[k] if key == "fam" else "all"), [0, 0, 0])
                    for i in range(3):
                        o[i] += v[i]
            z = [0, 0, 0]
            add = np.array([old.get((p, k), z) for p, k in zip(g.pid, g.key)], float)
            c = c + add * down.values[:, None]
        g[["r", "v", "n"]] = c.values
        cols[key] = q[["pid", "key", "day"]].merge(g, on=["pid", "key", "day"], how="left")[["r", "v", "n"]].values
    k, f, a = cols["kind"], cols["fam"], cols["all"]
    return np.c_[_logit(s.p0.values), k[:, 0] / (k[:, 1] + K), f[:, 0] / (f[:, 1] + K), np.log((k[:, 2] + 3) / (a[:, 2] + 30)), np.log(k[:, 2] + 5)]


def predict(F, kind, fits):
    out = np.zeros(len(F))
    for k, c in fits.items():
        m = kind == k
        out[m] = 1 / (1 + np.exp(-(((F[m] - np.array(c["mu"])) / np.array(c["sd"])) @ np.array(c["coef"]) + c["b"])))
    return np.clip(out, .01, .99)


# ----------------------------------------------------------------------------------- how open: the Mac's half
OPEN_LAB, TIGHT_LAB = (2, 3, 9), (0, 1, 8)      # the labels that settle the side of 4 feet
GAME_OFF = 0.5       # a game the NBA's ranges miss more than this share of was not tracked
EXTRA = 0.002        # makes the NBA has and ESPN doesn't, as a share of ESPN's: over this no openness is used at all


def open_labels(s, od):
    """One label per shot: 3 = 6+ feet, 2 = 4-6, 1 = 2-4, 0 = 0-2 (the range is certain); 9 = 4 feet or more, 8 = under 4
    (the side is certain, the range is not); 7 = it could be either; -1 = not a made shot, or a day not read, or a
    player-quarter whose counts don't match ESPN's (never forced to fit)."""
    lab, odds = np.full(len(s), -1), np.full(len(s), np.nan)      # odds: the chance it was open, 1 or 0 when settled
    days, bad = od["days"], 0
    made = s[s.made == 1]
    for (day, q, pid, v), ix in made.groupby(["date", "period", "pid", "value"]).groups.items():
        g = days.get(day)
        if g is None:
            continue
        row = (g.get(str(q)) or {}).get(str(pid))
        n = [b[0 if v == 2 else 1] for b in row] if row else [0, 0, 0, 0]
        if sum(n) != len(ix):
            bad += len(ix)
            continue
        has = [b for b in range(4) if n[b]]
        at = s.index.get_indexer(ix)
        odds[at] = (n[2] + n[3]) / sum(n)
        lab[at] = has[0] if len(has) == 1 else 8 if max(has) < 2 else 9 if min(has) >= 2 else 7
    return lab, odds, bad


def untracked_games(s, od):
    """Games on the days read where the NBA's ranges cover under half of ESPN's makes: its cameras missed the game (six
    of 481 through Dec 28 2026: five nearly whole, one two thirds). The few player-quarters of such a game that do match
    are left out too. In any other game a shot is used only where the NBA's makes for that player, quarter and two or
    three equal ESPN's exactly (open_labels)."""
    m = s[(s.made == 1) & s.date.isin(od["days"])]
    off = (m.lab < 0).groupby(m.gid).mean()
    return {g: float(v) for g, v in off.items() if v > GAME_OFF}


def extra_makes(s, od):
    """Makes the NBA's ranges have that ESPN does not. ESPN has every basket, so more than a stray one means the two are
    not talking about the same games."""
    have = s[(s.made == 1) & s.date.isin(od["days"])].groupby(["date", "period", "pid", "value"]).size().to_dict()
    n = 0
    for d, qs in od["days"].items():
        for q, ps in qs.items():
            for p, r in ps.items():
                for v, c in ((2, 0), (3, 1)):
                    n += max(0, sum(b[c] for b in r) - have.get((d, int(q), int(p), v), 0))
    return n


def label(s, od):
    """Shots (facts or score) with the Mac's counts -> the same rows with `lab` and `op`, the chance it was open. Games the
    NBA's cameras missed are left out whole. Refuses counts that are not about the same games."""
    s = s.copy()
    s["lab"], s["op"], _ = open_labels(s, od)
    extra, makes = extra_makes(s, od), int(((s.made == 1) & s.date.isin(od["days"])).sum())
    if extra > EXTRA * max(makes, 1000):
        raise ValueError(f"the NBA's ranges have {extra} makes ESPN doesn't ({makes} in all), so they are not about the same games")
    off = untracked_games(s, od)
    s.loc[s.gid.isin(off), "lab"], s.loc[s.gid.isin(off), "op"] = -1, np.nan
    s.attrs["untracked"] = len(off)
    return s


def _whole(p):
    """A share at the page's own rounding (its pc(): whole percents, halves up)."""
    return math.floor(100 * round(p, 4) + .5) / 100


def open_totals(s, od, season):
    """Labelled shots -> all that leaves the Mac. Nothing for a man under SHOW assists (the page gives him no grade), and
    nothing by kind or setup for lobs and dunks (the page leaves their open count off)."""
    a = s[s.who > 0]
    read = a[a.lab >= 0]
    if not len(read):
        raise ValueError("not one assist could be matched")
    openk = {k: float(read.op[read.kind == k].mean()) for k in KINDS if (read.kind == k).any()}
    men = {}
    for w, x in a.groupby("who"):
        r = x[x.lab >= 0]
        if len(x) < SHOW or not len(r):
            continue
        pairs = [(len(g), int(p), k, g) for (p, k), g in x.groupby(["pid", "kind"]) if len(g) >= PAIR_MIN]
        cut = sorted((n for n, *_ in pairs), reverse=True)[:PAIRS][-1:] or [0]       # ties for the last place all go
        men[str(int(w))] = dict(
            read=len(r), settled=int((r.lab != 7).sum()), share=round(float(r.op.mean()), 4), mix=round(float(r.kind.map(openk).mean()), 4),
            kinds={k: _whole(float(r.op[r.kind == k].mean())) for k in KINDS if k != "lob" and (r.kind == k).any()},
            pairs=[[p, k, int(g.lab.isin(OPEN_LAB).sum()), int(g.lab.isin(TIGHT_LAB).sum())]
                   for n, p, k, g in sorted(pairs, key=lambda v: (-v[0], v[1], v[2])) if n >= cut[0] and k != "lob"])
    days = sorted(set(od["days"]) & set(s.date))
    return dict(schema=2, season=season, through=days[-1], missing=sorted({d for d in s.date if d < days[-1]} - set(days)), days=len(days),
                untracked=int(s.attrs.get("untracked", 0)),
                lg=dict(open=float(read.op.mean()), settled=float((read.lab != 7).mean()), openk=openk), men=men)


def open_check(s, red):
    """The second count, on the Mac: every total again from the labelled shots, one at a time, in plain Python."""
    tot, kd, prs, out = {}, {}, {}, []
    for who, p, k, lab, op in zip(s.who, s.pid, s.kind, s.lab, s.op):
        if who and lab >= 0:
            t = tot.setdefault(str(int(who)), [0, 0, 0.0, {}])
            t[0], t[1], t[2] = t[0] + 1, t[1] + (lab != 7), t[2] + op
            t[3][k] = t[3].get(k, 0) + 1
            z = kd.setdefault(k, [0, 0.0])
            z[0], z[1] = z[0] + 1, z[1] + op
            if lab != 7:
                prs.setdefault((str(int(who)), int(p), k), [0, 0])[0 if lab in OPEN_LAB else 1] += 1
    n = sum(z[0] for z in kd.values())
    if abs(red["lg"]["open"] - sum(z[1] for z in kd.values()) / n) > 1e-9 or any(abs(red["lg"]["openk"][k] - z[1] / z[0]) > 1e-9 for k, z in kd.items()):
        out.append("the league's openness doesn't add up")
    for i, m in red["men"].items():
        t = tot.get(i)
        if t is None or (m["read"], m["settled"]) != (t[0], t[1]) or abs(m["share"] - t[2] / t[0]) > 6e-5 \
                or abs(m["mix"] - sum(c * kd[k][1] / kd[k][0] for k, c in t[3].items()) / t[0]) > 6e-5 \
                or any([yes, no] != prs.get((i, p, k), [0, 0]) for p, k, yes, no in m["pairs"]):
            out.append(f"the second count disagrees on passer {i}'s openness")
    return out


RED = {"schema", "season", "through", "missing", "days", "untracked", "lg", "men"}
MAN = {"read", "settled", "share", "mix", "kinds", "pairs"}


def read_totals(path, season):
    """The Mac's upload -> open_totals()'s dict, or None when there is no file. Anything else in it, the NBA's own counts
    above all, is refused: this is what stands between a slip on the Mac and the public site."""
    if not path or not os.path.exists(path):
        return None
    d = json.load(open(path))
    if set(d) != RED or d["schema"] != 2 or d["season"] != season or any(set(m) != MAN for m in d["men"].values()):
        raise ValueError("not the season's openness totals")
    return d


def published(root, season):
    """The openness totals already on the site, read back from the published files: what a night without the Mac's upload
    goes on showing, with its date. None when the site has none for this season."""
    try:
        idx = json.load(open(os.path.join(root, "index.json")))
        if idx["season"] != season or not idx["open"]:
            return None
        men = {}
        for i in idx["players"]:
            pg = json.load(open(os.path.join(root, "p", i + ".json")))
            if pg["open"]:       # a share already withheld (OPEN_MIN) stays None: he only gets more assists
                men[i] = dict({k: pg["open"][k] for k in ("read", "settled", "share", "mix", "kinds")},
                              pairs=[[pg["mates"][m][0], idx["kinds"][k], yes, no] for m, k, _, _, yes, no in pg["pairs"] if yes + no])
        return dict(idx["open"], schema=2, season=season, lg={k: idx["lg"][k] for k in ("open", "settled", "openk")}, men=men)
    except (OSError, KeyError, ValueError, TypeError):
        return None


def fits(red, s):
    """The totals held against tonight's assists: a man whose openness covers more than he has is left out. (totals, how many)"""
    n, prs = {}, {}
    for w, p, k in zip(s.who, s.pid, s.kind):
        if w:
            n[str(w)] = n.get(str(w), 0) + 1
            prs[(str(w), p, k)] = prs.get((str(w), p, k), 0) + 1
    ok = {i: m for i, m in red["men"].items()
          if m["settled"] <= m["read"] <= n.get(i, 0) and all(v is None or 0 <= v <= 1 for v in (m["share"], m["mix"], *m["kinds"].values()))
          and all(yes + no <= prs.get((i, p, k), 0) for p, k, yes, no in m["pairs"])}
    return dict(red, men=ok), len(red["men"]) - len(ok)


# ----------------------------------------------------------------------------------- every passer
POOL = 100           # assists it takes to be ranked, on the card, the leaderboard and in the Lab
SHOW = 25            # under this there is a map and counts, and no grade at all
MIN_POOL = 20        # ranked passers it takes for a percentile to mean anything
PAIRS, PAIR_MIN = 5, 3   # setups listed on a card, and the assists one needs
OPEN_MIN = 0.9       # the share of his assists on days the Mac has read before `open` is given


def facts(df):
    """What openness needs of the shot chart, and no model: who shot, who passed, when, for how much, what kind."""
    df = df.reset_index(drop=True)
    three = df.SHOT_TYPE.astype(str).str.startswith("3")
    return pd.DataFrame(dict(
        pid=df.PLAYER_ID.astype(int).values, made=df.SHOT_MADE_FLAG.astype(int).values, value=np.where(three, 3, 2),
        kind=kinds(df.ACTION_TYPE, three, df.SHOT_ZONE_BASIC), period=df.PERIOD.astype(int).values,
        date=pd.to_datetime(df.GAME_DATE.astype(str), format="%Y%m%d").dt.strftime("%Y-%m-%d").values,
        gid=df.GAME_ID.astype(str).values, who=pd.to_numeric(df.ASSIST_ID).fillna(0).astype(int).values))


def score(df, league=None, seed=None):
    """The season's shot chart (SHOT columns plus ASSIST_ID, the passer's NBA id or None) -> one scored row per shot."""
    import joblib
    league = league or joblib.load(LEAGUE)
    seed = seed or json.load(open(SEED))
    df = df.reset_index(drop=True)
    s = score_league(df, league)
    s["ps"] = predict(features(s, seed, seed["half"], seed["K"]), s.kind.values, seed["fits"])
    s["pts"] = s.value * s.ps
    f = facts(df)
    for c in ("period", "date", "gid", "who"):
        s[c] = f[c].values
    s["seq"] = pd.to_numeric(df.GAME_EVENT_ID).astype(int).values
    s["x"], s["y"] = df.LOC_X.astype(float).values, df.LOC_Y.astype(float).values
    return s


def pctile(v, pool):
    """The page's percentile: midrank in the pool, held to 1..99."""
    lo = sum(1 for x in pool if x < v)
    eq = sum(1 for x in pool if x == v)
    return max(1, min(99, int(math.floor(100 * (lo + eq / 2) / len(pool) + .5))))


def _range(x, col, seed):
    """95% range for a man's average: his games drawn again 1,000 times, whole games at a time."""
    g = x.groupby("gid")[col].agg(["sum", "size"]).values
    if len(g) < 5:
        return None
    b = g[np.random.default_rng(seed).integers(0, len(g), (1000, len(g)))].sum(1)
    return [float(v) for v in np.percentile(b[:, 0] / b[:, 1], [2.5, 97.5])]


def _steps(a, base):
    return [base, float((a.value * a.spot).mean()), float((a.value * a.p0).mean()), float(a.pts.mean())]


def _examples(a):
    """Up to four real assists that show the four different things a look can be: his best, the one the shooter lifted
    most, the one the shooter lowered most, his hardest. Newest first among equals, so a rerun picks the same ones."""
    a = a.assign(lift=a.value * (a.ps - a.p0)).sort_values(["date", "seq"], ascending=False)
    out, seen = [], set()
    for tag, col, up in (("best", "pts", True), ("up", "lift", True), ("down", "lift", False), ("hard", "pts", False)):
        for i, r in a.sort_values(col, ascending=not up, kind="stable").iterrows():
            if i in seen or r.pid in {o["p"] for o in out}:
                continue
            seen.add(i)
            out.append(dict(tag=tag, p=int(r.pid), d=r.date, q=int(r.period), k=r.kind, v=int(r.value), s=round(float(r.spot), 3),
                            l=round(float(r.p0), 3), c=round(float(r.ps), 3)))
            break
    return out


def _pairs(x, ix, o):
    """His most common setups: which teammate on which kind of shot, as [teammate's place in `mates`, kind, assists,
    average worth, surely open, surely guarded]. The last two are the Mac's (open_totals): a shot whose range could be
    either side of 4 feet, or was not tracked, is in the assists and in neither. Both are 0 where the Mac sent none."""
    sure = {(p, k): (yes, no) for p, k, yes, no in (o or {}).get("pairs", [])}
    out = []
    for (p, k), g in x.groupby(["pid", "kind"]):
        if len(g) >= PAIR_MIN:
            out.append([ix[int(p)], KINDS.index(k), len(g), float(g.pts.mean()), *sure.get((int(p), k), (0, 0))])
    return sorted(out, key=lambda r: (-r[2], -r[3], r[0], r[1]))[:PAIRS]


def summarize(s, red=None):
    """Scored shots, and the Mac's openness totals (open_totals) or None -> (doc for the season, {passer id: his page})."""
    men = (red or {}).get("men", {})
    base = float(s.pts.mean())
    # what each shooter's average shot is worth, leaning on the league until he has taken a few
    u = s.groupby("pid").pts.agg(["sum", "size"])
    usual = (u["sum"] + SHRINK * base) / (u["size"] + SHRINK)
    a = s[s.who > 0].copy()
    a["good"] = (a.pts > base).astype(int)
    a["usual"] = a.pid.map(usual)
    a["gain"] = a.pts - a.usual
    lg = dict(look=float(a.pts.mean()), good=float(a.good.mean()), gain=float(a.gain.mean()), shot=base, steps=_steps(a, base), n=len(a),
              kinds={k: [float((a.kind == k).mean()), float(a.pts[a.kind == k].mean())] for k in KINDS if (a.kind == k).any()})
    if red:
        lg.update(open=red["lg"]["open"], settled=red["lg"]["settled"], openk=red["lg"]["openk"])
    rows, pages = {}, {}
    for w, x in a.groupby("who"):
        r = dict(n=len(x), g=int(x.gid.nunique()), look=float(x.pts.mean()), good=float(x.good.mean()), gain=float(x.gain.mean()))
        o = men.get(str(int(w)))
        r["on"], r["os"] = (o["read"], o["settled"]) if o else (0, 0)
        r["open"] = o["share"] if o and o["read"] >= OPEN_MIN * len(x) else None
        rows[int(w)] = r
    pool = {i: r for i, r in rows.items() if r["n"] >= POOL}
    ranked = len(pool) >= MIN_POOL
    for i, r in rows.items():
        r["pct"] = {}
        if ranked and i in pool:
            for k in ("look", "good", "gain", "open"):
                vals = [q[k] for q in pool.values() if q[k] is not None]
                if r[k] is not None and len(vals) >= MIN_POOL:
                    r["pct"][k] = pctile(r[k], vals)
            r["rank"] = 1 + sum(1 for q in pool.values() if q["good"] > r["good"])
    for w, x in a.groupby("who"):
        r, w = rows[int(w)], int(w)
        mates = x.groupby("pid").agg(n=("pts", "size"), look=("pts", "mean"), usual=("usual", "first")).reset_index()
        mates = mates.sort_values(["n", "look", "pid"], ascending=[False, False, True]).reset_index(drop=True)
        ix = {int(p): i for i, p in enumerate(mates.pid)}
        pages[w] = dict(id=w, n=r["n"], g=r["g"], look=r["look"], good=r["good"], gain=r["gain"], pct=r["pct"], rank=r.get("rank"),
                        rng=_range(x, "good", w), steps=_steps(x, base),
                        # `mix`: what the league's assists on his mix of shots come to. Threes are left open far more than
                        # layups, so the plain share says as much about what he sets up as about who he finds
                        open=dict(read=r["on"], settled=r["os"], share=r["open"], mix=men[str(w)]["mix"], kinds=men[str(w)]["kinds"]) if r["on"] else None,
                        kinds={k: [int((x.kind == k).sum()), float(x.pts[x.kind == k].mean())] for k in KINDS if (x.kind == k).any()},
                        mates=[[int(m.pid), int(m.n), m.look, m.usual] for m in mates.itertuples()],
                        pairs=_pairs(x, ix, men.get(str(w))),
                        shots=[[int(v.x), int(v.y), ix[int(v.pid)], int(round(100 * v.pts)), KINDS.index(v.kind)]
                               for v in x.sort_values(["date", "gid", "seq"]).itertuples() if v.x == v.x and v.y == v.y],
                        ex=_examples(x) if r["n"] >= SHOW else [])
    return dict(lg=lg, pool=dict(min=POOL, n=len(pool), ranked=ranked), rows=rows), pages


# ----------------------------------------------------------------------------------- the checks
KEYS = ("pmgood", "pmlook", "pmgain", "pmopen")
WHY = {}             # {season: {key: why the stat is blank}}, read by refresh_current for the season file


def recount(s):
    """The second calculation: the same numbers from the scored shots, one at a time, in plain Python."""
    tot = [0.0, 0]
    own = {}
    for p, v in zip(s.pid, s.pts):
        tot[0] += v
        tot[1] += 1
        o = own.setdefault(p, [0.0, 0])
        o[0] += v
        o[1] += 1
    avg = tot[0] / tot[1]
    out = {}
    for who, p, v in zip(s.who, s.pid, s.pts):
        if not who:
            continue
        r = out.setdefault(int(who), dict(n=0, look=0.0, good=0, gain=0.0))
        r["n"] += 1
        r["look"] += v
        r["good"] += v > avg
        r["gain"] += v - (own[p][0] + SHRINK * avg) / (own[p][1] + SHRINK)
    return out


def logloss(y, p):
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def check(s, doc, pages, box=None):
    """Every reason not to publish. box: {passer id: his assists in the box scores}."""
    out = []
    rows = doc["rows"]
    if not (s.ps.between(.01, .99).all() and s.p0.between(.01, .99).all()):
        out.append("a make chance outside 1% to 99%")
    if len(s) >= 5000:
        lg, sh = logloss(s.made, s.p0), logloss(s.made, s.ps)
        if sh >= lg:
            out.append(f"knowing the shooter no longer helps ({sh:.4f} against {lg:.4f} for the average shooter)")
        if abs(s.ps.mean() - s.made.mean()) > .01:
            out.append(f"the chances average {s.ps.mean():.3f} and the shots went in {s.made.mean():.3f} of the time")
    two = recount(s)
    if set(two) != set(rows):
        out.append(f"the second count has {len(two)} passers, the first {len(rows)}")
    for i in set(two) & set(rows):
        a, b = rows[i], two[i]
        if a["n"] != b["n"] or any(abs(a[k] - b[k] / b["n"]) > 1e-9 for k in ("look", "good", "gain")):
            out.append(f"the second count disagrees on passer {i}")
        pg = pages[i]
        for m, k, n, _, yes, no in pg["pairs"]:
            if n > pg["mates"][m][1] or n > pg["kinds"][KINDS[k]][0] or yes + no > n:
                out.append(f"passer {i}'s setups count more than his assists")
        if sum(v[0] for v in pg["kinds"].values()) != a["n"] or sum(m[1] for m in pg["mates"]) != a["n"] or len(pg["shots"]) > a["n"]:
            out.append(f"passer {i}'s parts don't add up to his {a['n']} assists")
    if box is not None:
        off = {i: (rows.get(i, {}).get("n", 0), n) for i, n in box.items() if n != rows.get(i, {}).get("n", 0)}
        total = sum(box.values()) or 1
        gap = sum(abs(a - b) for a, b in off.values())
        if gap > .005 * total:
            out.append(f"assists off the box scores by {gap} of {total}")
    return out


# ----------------------------------------------------------------------------------- the season in progress
def _round(o, nd=4):
    if isinstance(o, float):
        return None if math.isnan(o) else round(o, nd)
    if isinstance(o, dict):
        return {k: _round(v, nd) for k, v in o.items()}
    return [_round(v, nd) for v in o] if isinstance(o, (list, tuple)) else o


class Live:
    """ext_engine.PLAYMAKING_SOURCE in the cloud (cloud_refresh.py): scores the season's shots, checks them, writes
    out/ext-playmaking/ for cloud_publish.stage and gives the leaderboard its values. A failed check publishes nothing
    new: the last files stay, dated, and the run's alarm goes off."""

    def __init__(self, shots, box, names, tracking, alarm, warn=print, out="out", site=None):
        self.shots, self.box, self.names, self.alarm, self.warn, self.out = shots, box, names, alarm, warn, out
        self.dir, self.site = tracking, site      # the Mac's upload; the site's own savant-ext/playmaking

    def __call__(self, season):
        df = self.shots()
        WHY.pop(season, None)
        if df is None or not len(df) or not df.ASSIST_ID.notna().any():
            return None
        s, red = score(df), None
        try:
            red = read_totals(os.path.join(self.dir, "openness", season + ".json") if self.dir else None, season)
        except Exception as e:  # noqa: openness is one line of the section, never the reason the rest is missing
            self.warn(f"playmaking: the openness totals could not be used ({repr(e)[:80]}); the last published ones stay")
        old = published(self.site, season) if self.site else None
        if old and (red is None or old["through"] > red["through"]):
            red = old
        if red:
            red, out = fits(red, s)
            if out > .02 * max(len(red["men"]) + out, 50):
                self.warn(f"playmaking: openness covers more assists than {out} passers have, so it is not about the same games; shown as not tracked")
                red = None
        doc, pages = summarize(s, red)
        problems = check(s, doc, pages, self.box())
        if problems:
            self.alarm(f"playmaking {season}: {len(problems)} check(s) failed, nothing new published: " + "; ".join(problems[:3]))
            WHY[season] = {k: f"not shown: tonight's {season} numbers failed a check" for k in KEYS}
            return None
        if not any(r["n"] >= POOL and r["open"] is not None for r in doc["rows"].values()):
            WHY[season] = {"pmopen": f"not tracked yet: the NBA's {season} defender ranges have not been read for enough days"}
        self.write(season, doc, pages, s, red)
        return doc

    def write(self, season, doc, pages, s, red):
        d = os.path.join(self.out, "ext-playmaking")
        os.makedirs(os.path.join(d, "p"), exist_ok=True)
        through = str(s.date.max())
        head = dict(schema=2, season=season, through=through, open={k: red[k] for k in ("through", "days", "missing", "untracked")} if red else None)
        idx = dict(head, lg=doc["lg"], pool=doc["pool"], kinds=KINDS,
                   cols=["n", "g", "good", "look", "gain", "open", "settled", "rank", "pgood", "plook", "pgain", "popen"],
                   players={str(i): [r["n"], r["g"], r["good"], r["look"], r["gain"], r["open"], r["os"], r.get("rank")]
                            + [r["pct"].get(k) for k in ("good", "look", "gain", "open")] for i, r in sorted(doc["rows"].items())})
        names = self.names() if self.names else {}
        for i, pg in pages.items():
            # what moves every night for everyone (rank, percentiles, dates) is in index.json alone, so a man who
            # didn't play keeps nearly the same file
            pg = {k: v for k, v in pg.items() if k not in ("pct", "rank", "look", "good", "gain")}
            pg["mates"] = [[m[0], names.get(m[0], "")] + m[1:] for m in pg["mates"]]
            with open(os.path.join(d, "p", f"{i}.json"), "w") as g:
                json.dump(_round(pg), g, separators=(",", ":"))
        with open(os.path.join(d, "index.json"), "w") as g:      # last: cloud_publish.stage copies nothing without it
            json.dump(_round(idx), g, separators=(",", ":"))


def put(season, players, doc, setter):
    """The leaderboard's and the Lab's values: ranked passers only, so every number there has 100 assists behind it."""
    n = 0
    for p in players:
        r = (doc or {}).get("rows", {}).get(p["id"])
        if not r or r["n"] < POOL:
            continue
        n += 1
        for key, k, m, nd in (("pmgood", "good", 100, 1), ("pmlook", "look", 1, 3), ("pmgain", "gain", 1, 3), ("pmopen", "open", 100, 1)):
            if r[k] is not None:
                setter(p, key, "season", m * r[k], r["n"] if k != "open" else r["on"], nd)
    return n
