"""
predictions.py: the data of CBB Savant's Predictions tab (/cbb-savant#predictions). Every coming D1 game predicted by forecast.py, each
prediction locked before tip, and a scoreboard that counts only the locked ones.

    python3 predictions.py refresh [--sched FILE]     the coming games, the ledger, the page's file (cloud_run.sh)
    python3 predictions.py replay                     the season so far, replayed (forecast.py; under a minute)
    python3 predictions.py past S [S ...]             finished seasons, replayed, for the accuracy charts (once a year)
    python3 predictions.py rivals                     other sites' predictions beside ours (cloud_run.sh, after refresh)
    python3 predictions.py published                  our score under the rules of EvanMiya's test (PUBLISHED; about a minute)

Files in public/cbb/predictions/:
  locked-<season>.json.gz  the ledger: one row a game. A row is rewritten by each refresh until LOCK_MINUTES before
                           tip, then never again. It is committed to a public repository before the game, so its git
                           history shows what was said and when. Games are never added once that time has passed.
  replay-<season>.json.gz  games played before the ledger began, predicted after the fact from earlier games only
  now.json.gz              what the page opens with: the next three days, the locked scoreboard, and the replay's
  games-locked-<season>.json.gz, games-replay-<season>.json.gz     every graded game, one array a column: the accuracy charts
  accuracy.json.gz         the list of those files, with each one's totals
  rivals.json.gz           the season's typical miss beside ESPN's and the closing line's on the same games, and what EvanMiya's
                           blog found for his, KenPom's and Torvik's. One number a season: no site's game-by-game picks

Checks (check): any failure raises and nothing is written, so the page keeps its last good file and cloud_run.sh turns
the Control Room red. Rules for the count (graded): a game whose tip was moved ahead of its lock, or whose teams or
site changed, is void, never counted, and the page says how many; so is how many finals had no row at all.
"""
import datetime as dt
import gzip
import json
import os
import sys
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import forecast as F  # noqa: E402
import ratings as RT  # noqa: E402

OUT = os.path.join(HERE, "..", "..", "public", "cbb", "predictions")
ET = ZoneInfo("America/New_York")
WINDOW = 3                # days shown, today first
LOCK_MINUTES = 60         # a refresh takes up to half an hour to reach the repository
# the row: tip, home, away, neutral floor, home margin, points, home's chance, the typical miss for this game (sd), and the
# reasons in points toward home: its court (hc), who has been playing (who), rest. What is left of m is team strength.
COLS = ["start", "h", "a", "n", "m", "hp", "ap", "w", "sd", "hc", "who", "rest", "made"]
PARTS = {"hc": ("home", "home_early", "building", "travel", "altitude"), "who": ("lineup", "sat_out"), "rest": ("back_to_back",)}
FEW = 100                 # locked games before the scoreboard's averages mean much
# forecast.ridge against ratings.fit on one game, in points. Over 2023-24 to 2026-27 the widest gap was 6.3 in November
# and 2.8 from December on.
SOLVERS_APART = {"11": 8.0, "later": 4.0}


def stamp(t):
    return t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")


def when(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def et_day(s):
    return when(s).astimezone(ET).date().isoformat()


def load(name, default=None):
    p = os.path.join(OUT, name)
    return json.load(gzip.open(p)) if os.path.exists(p) else default


def save(name, doc):
    os.makedirs(OUT, exist_ok=True)
    raw = json.dumps(doc, separators=(",", ":"), ensure_ascii=False).encode()
    with open(os.path.join(OUT, name), "wb") as f:
        f.write(gzip.compress(raw, 9, mtime=0))


# ---------- the schedule ----------
def sched_row(e):
    """One event of ESPN's scoreboard."""
    c = e["competitions"][0]
    side = {t["homeAway"]: str(t["team"]["id"]) for t in c["competitors"]}
    v = c.get("venue") or {}
    st = e.get("status") or c.get("status") or {}
    return dict(gid=str(e["id"]), start=e["date"], valid=c.get("timeValid", True) is not False, neutral=bool(c.get("neutralSite")),
                home=side.get("home"), away=side.get("away"), tv=[n for b in c.get("broadcasts") or [] for n in b.get("names") or []][:1],
                venue=v.get("fullName"), city=(v.get("address") or {}).get("city"), status=(st.get("type") or {}).get("name"))


def schedule(today):
    import espn_cbb as E
    out = {}
    for i in range(WINDOW):
        for e in E.scoreboard(today + dt.timedelta(i)).get("events") or []:
            r = sched_row(e)
            out[r["gid"]] = r
    return list(out.values())


# ---------- the model, as of now ----------
class Model:
    """forecast.py with every final in. predict() is the one path to a prediction, the page's and the checks'."""

    def __init__(self, season, today, fc=None):
        self.season, self.L = season, F.model(season)
        self.S = F.Season(season, fc=fc)
        self.gm = self.S.gm
        self.T = {str(t["id"]): t for t in F.rd("cbb", "teams", season)["teams"]}
        prior = self.S.prior("9999")            # every man who has played
        self.fits = [F.rate(self.S.clean, today.isoformat(), prior, solver) for solver in (None, F.ridge)]
        r = self.fits[0][0]
        self.r = r[r.index.isin(self.T)]

    def predict(self, sched):
        """{gid: what is said of it} for D1 games in sched. Rest counts the games in between, played or not."""
        g = pd.DataFrame([x for x in sched if x["home"] in self.r.index and x["away"] in self.r.index])
        if not len(g):
            return {}
        g = g.assign(day=g.start.map(et_day))
        booked = {}
        for x in g.itertuples():
            for t in (x.home, x.away):
                booked.setdefault(t, []).append(x.day)
        out = {}
        for day, q in g.groupby("day"):
            m = []
            for r, lg, lt in self.fits:
                hp, ap, poss = F.points(r, lg, lt, q.home, q.away, q.neutral)
                if not m:
                    gp = np.minimum(r.gp.reindex(q.home).values, r.gp.reindex(q.away).values)
                    x = F.extras(day, q, poss, gp, self.S, self.L["building"], booked)
                    tot = self.L["total"][0] * (hp + ap) + self.L["total"][1]
                x["m"], x["m_early"] = hp - ap, (hp - ap) * x.early
                m.append(F.apply(x, self.L))
                if len(m) == 1:
                    w = self.L["w"]
                    part = {k: sum(x[c] * w[c] for c in cs).values for k, cs in PARTS.items()}
                    nh, na, _ = F.points(r, lg, lt, q.home, q.away, np.ones(len(q), bool))      # the same game on a neutral floor
                    part["hc"] = part["hc"] + ((hp - ap) - (nh - na)) * (w["m"] + w["m_early"] * x.early.values)
            pred, sd, w = m[0]
            for i, gid in enumerate(q.gid):
                p = round(float(pred.iloc[i]), 1)
                h = round((float(tot[i]) + p) / 2, 1)
                hc, who, rest = (round(float(part[k][i]), 1) for k in ("hc", "who", "rest"))
                out[gid] = dict(m=p, hp=h, ap=round(h - p, 1), w=round(100 * float(w.iloc[i]), 1), sd=round(float(sd.iloc[i]), 1), hc=hc, who=who, rest=rest,
                                second=float(m[1][0].iloc[i]))
        return out

    def team(self, t):
        n = int(self.r.gp.get(t, 0))
        k = F.P["prior_games"] * max(0.0, (F.P["fade"] - n) / F.P["fade"])
        x = self.T[t]
        return dict(s=x["name"], ab=x["abbr"], c=x["color"], w=x["w"], l=x["l"], net=round(float(self.r.net[t]), 1), pre=round(100 * k / (k + n)),
                    rk=int((self.r.net > self.r.net[t]).sum()) + 1, o=int((self.r.adjo > self.r.adjo[t]).sum()) + 1, d=int((self.r.adjd < self.r.adjd[t]).sum()) + 1)


# ---------- the ledger ----------
def lock(ledger, sched, model, now):
    """The ledger with every game that can still be predicted predicted again. -> (ledger, the page's rows, not D1)"""
    cut, games, void = now + dt.timedelta(minutes=LOCK_MINUTES), dict(ledger.get("games") or {}), dict(ledger.get("void") or {})
    up, other, said = [], 0, model.predict(sched)
    for g in sched:
        h, a, gid = g["home"], g["away"], g["gid"]
        if gid not in said:
            other += 1
            continue
        old = games.get(gid)
        if g["status"] == "STATUS_SCHEDULED" and g["valid"] and when(g["start"]) > cut:
            p = said[gid]
            games[gid] = [stamp(when(g["start"])), h, a, int(g["neutral"]), *(p[k] for k in COLS[4:-1]), stamp(now)]
            void.pop(gid, None)
        elif old and when(g["start"]) <= when(old[-1]):
            void[gid] = "tip moved ahead of the lock"
        if gid in games and gid not in void and g["status"] not in ("STATUS_POSTPONED", "STATUS_CANCELED"):
            x = dict(zip(COLS, games[gid]))
            up.append(dict(gid=gid, **{k: x[k] for k in COLS[:-1]}, tv=g["tv"], c=g["city"]))
    up.sort(key=lambda x: (x["start"], x["gid"]))
    return dict(season=model.season, cols=COLS, games=dict(sorted(games.items())), void=dict(sorted(void.items()))), up, other


def graded(ledger, gm):
    """The locked games that are final: gid, date, pred, actual, spread, h, a, n, hp, ap. Marks changed games void."""
    fin, out = gm.set_index("gid"), []
    for gid, row in ledger["games"].items():
        x = dict(zip(COLS, row))
        if gid in ledger["void"] or gid not in fin.index:
            continue
        g = fin.loc[gid]
        if (g.home, g.away, int(g.neutral)) != (x["h"], x["a"], x["n"]):
            ledger["void"][gid] = "teams or site changed"
            continue
        out.append((gid, g.date, x["m"], g.hp - g.ap, g.spread, x["h"], x["a"], x["n"], int(g.hp), int(g.ap), x["w"] / 100))
    return pd.DataFrame(out, columns=["gid", "date", "pred", "actual", "spread", "h", "a", "n", "hp", "ap", "win"])


# ---------- the scoreboard ----------
def ms(e):
    return round(float(np.sqrt((np.asarray(e, float) ** 2).mean())), 2)


def stats(x):
    """Our misses and the closing line's, on the same games: those with a line."""
    q = x[x.spread.notna()].copy()
    q["spread"] = q.spread.astype(float)
    if not len(q):
        return dict(n=0, no_line=len(x))
    us, li = (q.pred - q.actual).astype(float), (-q.spread - q.actual).astype(float)
    p = q.win.astype(float)
    f, won = np.maximum(p, 1 - p), np.where(p >= .5, q.actual > 0, q.actual < 0)
    fav = q.spread != 0
    out = dict(n=len(q), no_line=len(x) - len(q), few=len(q) < FEW, first=q.date.min(), last=q.date.max(), us=ms(us), line=ms(li), closer=int((us.abs() < li.abs()).sum()), farther=int((us.abs() > li.abs()).sum()),
               win=round(100 * float(won[fav].mean()), 1) if fav.any() else None, lwin=round(100 * float(((q.spread < 0) == (q.actual > 0))[fav].mean()), 1) if fav.any() else None, weeks=[], cal=[])
    if "old" in q:
        out["old"] = ms(q.old - q.actual)
    day0 = pd.Timestamp(q.date.min()[:4] + "-11-01")
    for w, i in q.groupby((pd.to_datetime(q.date) - day0).dt.days // 7).groups.items():
        out["weeks"].append(dict(d=str((day0 + pd.Timedelta(days=7 * int(w))).date()), n=len(i), us=ms(us[i]), line=ms(li[i])))
    for lo, hi in ((50, 60), (60, 70), (70, 80), (80, 90), (90, 100)):
        k = ((f >= lo / 100) & ((f < hi / 100) | (hi == 100))).values
        if k.any():
            out["cal"].append(dict(lo=lo, hi=hi, n=int(k.sum()), said=round(100 * float(f[k].mean()), 1), won=round(100 * float(won[k].mean()), 1)))
    return out


def recent(x, days=3):
    q = x[x.spread.notna()]
    q = q[q.date.isin(sorted(q.date.unique())[-days:])]
    return [dict(d=g.date, h=g.h, a=g.a, n=int(g.n), hp=int(g.hp), ap=int(g.ap), m=round(float(g.pred), 1), l=-float(g.spread)) for g in q.itertuples()]


def missed(ledger, gm):
    """D1 finals since the ledger's first day with no row: a refresh that failed, or a game listed too late."""
    if not ledger["games"]:
        return 0
    first = min(et_day(r[0]) for r in ledger["games"].values())
    return int((~gm[gm.date >= first].gid.isin(ledger["games"])).sum())


# ---------- every graded game, for the accuracy charts ----------
def tenths(v):
    return [None if pd.isna(x) else int(round(float(x) * 10)) for x in v]


def threes(lg):
    """{(gid, team): (made, tried)} from three, from the box scores."""
    t = lg.groupby(["gid", "team"])[["fg3m", "fg3a"]].sum()
    return {k: (int(a), int(b)) for k, a, b in zip(t.index, t.fg3m, t.fg3a)}


def columns(x, season, kind, names, t3):
    """The graded games as columns. m, the line (l) and the win chance (w, home's) are in tenths; m and l are home margins.
    h3, h3a, a3, a3a: threes made and tried, home then away, null where the box score is missing.
    old: the site's team ratings' mean squared miss, on all these games and on those with a line, where a replay has it."""
    x = x.sort_values(["date", "gid"])
    T, days = sorted({*x.h, *x.a}), sorted(set(x.date))
    ti, di = {t: i for i, t in enumerate(T)}, {d: i for i, d in enumerate(days)}
    return dict(season=season, kind=kind, teams=[[t, *names(t)] for t in T], days=days, d=[di[v] for v in x.date], h=[ti[v] for v in x.h], a=[ti[v] for v in x.a],
                n=[int(v) for v in x.n], m=tenths(x.pred), w=tenths(100 * x.win.astype(float)), hp=[int(v) for v in x.hp], ap=[int(v) for v in x.ap],
                l=tenths(-pd.to_numeric(x.spread)), **{k: [(t3.get((g, t)) or (None, None))[i] for g, t in zip(x.gid, x[c])] for k, c, i in (("h3", "h", 0), ("h3a", "h", 1), ("a3", "a", 0), ("a3a", "a", 1))},
                **({"old": [None if not len(q) else round(float(((q.old - q.actual) ** 2).mean()), 3) for q in (x, x[x.spread.notna()])]} if "old" in x else {}))


def totals(d):
    """A file's own headline, worked out from its columns and nothing else."""
    m, w, act = np.array(d["m"]) / 10, np.array(d["w"]) / 10, np.array(d["hp"]) - np.array(d["ap"])
    if not (len({len(d[k]) for k in ("d", "h", "a", "n", "m", "w", "hp", "ap", "l", "h3", "h3a", "a3", "a3a")}) == 1 and (act != 0).all() and (np.abs(m) < 75).all() and ((w >= 0) & (w <= 100)).all()):
        raise SystemExit(f"predictions: the {d['kind']} games of {d['season']} do not add up")
    if any(a is not None and not 0 <= a <= b <= 90 for k in "ha" for a, b in zip(d[k + "3"], d[k + "3a"])):
        raise SystemExit(f"predictions: a {d['kind']} game of {d['season']} has impossible three-point shooting")
    if (((m > 0) & (w < 50)) | ((m < 0) & (w > 50))).any():
        raise SystemExit(f"predictions: a {d['kind']} game of {d['season']} has a favorite with the smaller chance")
    pick = np.where(w == 50, np.sign(m), np.sign(w - 50))
    return dict(f=f"games-{d['kind']}-{d['season']}", season=d["season"], kind=d["kind"], n=len(m), lines=sum(v is not None for v in d["l"]), first=d["days"][0], last=d["days"][-1],
                won=int((pick == np.sign(act)).sum()), picks=int((pick != 0).sum()), miss=ms(m - act))


def names(season):
    T = {str(t["id"]): t for t in F.rd("cbb", "teams", season)["teams"]}
    return lambda t: (T[t]["name"], T[t]["abbr"])


def list_files(new):
    """accuracy.json: every games file there is, newest season first, the locked record ahead of a replay. new: {file: columns}"""
    have = {f[:-8] for f in os.listdir(OUT) if f.startswith("games-")} if os.path.isdir(OUT) else set()
    docs = [new.get(f) or load(f + ".json.gz") for f in have | set(new)]
    return dict(files=[totals(d) for d in sorted(docs, key=lambda d: (d["season"], d["kind"] == "locked"), reverse=True)])


def replayed(season):
    """A season's replay as the scoreboard's rows: each day from earlier games only, rounded as the page rounds."""
    x, _ = F.judged(F.replays(season), season)
    gm = F.games(season).set_index("gid")
    return x.assign(old=x.gid.map(F.site(season)), n=(x.home == 0).astype(int), hp=x.gid.map(gm.hp), ap=x.gid.map(gm.ap), pred=x.pred.round(1), win=x.win.round(3))


def save_games(docs):
    index = list_files(docs)         # raises before anything is written
    for f, d in docs.items():
        save(f + ".json.gz", d)
    save("accuracy.json.gz", index)


def past(seasons):
    save_games({f"games-replay-{s}": columns(replayed(s), s, "replay", names(s), threes(F.logs(s))) for s in seasons})


# ---------- other sites' predictions ----------
# "CBB Supercomputers Square Off", Evan Miyakawa, Oct 6, 2026, from the text and pictures Adam sent. Nothing is read from
# his site, KenPom's or Torvik's: the first two's terms bar it, and T-Rank is asked for birthdates only. EvanMiya's miss
# is his footnote's three seasons put together (11.343, 11.382 and 11.526 over 5,698, 5,727 and 5,732 games). KenPom's
# and Torvik's are read off his charts, where two different charts agree to within .01. us and us_n are ours by his
# rules, scores rounded to whole numbers (`published`).
PUBLISHED = dict(by="Evan Miyakawa", title="CBB Supercomputers Square Off", url="https://blog.evanmiya.com/p/which-cbb-supercomputer-should-you", on="2026-10-06",
                 first="2023-24", last="2025-26", n=17157, us=11.26, us_n=17242,
                 rows=[dict(k="evanmiya", miss=11.42), dict(k="kenpom", miss=11.43, read=1), dict(k="torvik", miss=11.51, read=1)])
RIVAL_COVER = .9          # the share of our graded games a comparison needs before it stands for the season


def published(seasons=("2023-24", "2024-25", "2025-26")):
    """Our replay by the blog's rules: each team's predicted score rounded to a whole number, then the margin."""
    e = []
    for s in seasons:
        x, _ = F.judged(F.replays(s), s)
        e.append(np.floor((x.tot + x.pred) / 2 + .5) - np.floor((x.tot - x.pred) / 2 + .5) - x.actual)
    e = pd.concat(e)
    print(f"ours by the blog's rules: {ms(e)} over {len(e):,} games; PUBLISHED says {PUBLISHED['us']} over {PUBLISHED['us_n']:,}")
    if (ms(e), len(e)) != (PUBLISHED["us"], PUBLISHED["us_n"]):
        raise SystemExit("predictions: PUBLISHED is out of date")


def beside(d, gids, espn, tips):
    """One games file beside ESPN and the closing line, on the games all three have. ESPN's number must have stopped
    changing by the tip. gids: {(day, home, away): gid}. tips: {gid: tip}."""
    late, rows = 0, []
    for i, m in enumerate(d["m"]):
        g = gids.get((d["days"][d["d"][i]], d["teams"][d["h"][i]][0], d["teams"][d["a"][i]][0]))
        q = espn.get(g) or {}
        if q.get("home_mov") is None or not q.get("at") or g not in tips or d["l"][i] is None:
            continue
        if when(q["at"]) > when(tips[g]):
            late += 1
            continue
        rows.append((d["days"][d["d"][i]], m / 10, float(q["home_mov"]), d["l"][i] / 10, d["hp"][i] - d["ap"][i]))
    out = dict(f=f"games-{d['kind']}-{d['season']}", season=d["season"], kind=d["kind"], n=len(rows), of=len(d["m"]), late=late)
    if len(d["m"]) >= FEW and len(rows) < RIVAL_COVER * len(d["m"]):
        raise SystemExit(f"predictions: ESPN and the line cover {len(rows)} of {len(d['m'])} {d['kind']} games of {d['season']}")
    if not rows:
        return out
    x = pd.DataFrame(rows, columns=["d", "us", "espn", "line", "act"])
    out.update(first=x.d.min(), last=x.d.max(), **{k: ms(x[k] - x.act) for k in ("us", "espn", "line")})
    for j, k in ((1, "us"), (2, "espn"), (3, "line")):         # again, without pandas
        t = (sum((r[j] - r[4]) ** 2 for r in rows) / len(rows)) ** .5
        if abs(t - out[k]) > .0051:
            raise SystemExit(f"predictions: two ways of scoring {k} give {t:.3f} and {out[k]}")
    if len(rows) >= FEW and not x.espn.corr(x.line) > .8:      # home and away the wrong way round, or another game's number
        raise SystemExit(f"predictions: ESPN's margins do not follow the line ({x.espn.corr(x.line):.2f})")
    return out


def rivals(season, espn=None, tips=None):
    if espn is None:
        import bpi_pull as B
        import espn_cbb as E
        espn = json.load(open(B.kept(season)))
        tips = {e["id"]: e["start"] for e in E.finals(json.load(open(os.path.join(E.ROOT, season, "days.json")))) if e.get("start")}
    gm = F.games(season)
    gids = {(g.date, g.home, g.away): g.gid for g in gm.itertuples()}
    live = [beside(load(t["f"] + ".json.gz"), gids, espn, tips) for t in load("accuracy.json.gz")["files"] if t["season"] == season]
    save("rivals.json.gz", dict(live=[x for x in live if x["n"]], published=PUBLISHED))
    print("rivals:", "; ".join(f"{x['kind']} {x['n']} of {x['of']} games, ours {x.get('us')}, ESPN {x.get('espn')}, line {x.get('line')}, {x['late']} changed after tip" for x in live))


# ---------- the gate ----------
def check(old, new, up, sched, model, now):
    cut = now + dt.timedelta(minutes=LOCK_MINUTES)
    again = {g["gid"] for g in sched if g["status"] == "STATUS_SCHEDULED" and g["valid"] and when(g["start"]) > cut}
    for gid, row in (old.get("games") or {}).items():
        if new["games"].get(gid) != row and gid not in again:
            raise SystemExit(f"predictions: the locked row of game {gid} changed")
    for gid, row in new["games"].items():
        x = dict(zip(COLS, row))
        if gid not in new["void"] and when(x["made"]) + dt.timedelta(minutes=LOCK_MINUTES) > when(x["start"]):
            raise SystemExit(f"predictions: game {gid} was predicted too close to its tip")
        sane = abs(x["m"]) < 75 and 25 < x["hp"] < 140 and 25 < x["ap"] < 140 and abs(x["hp"] - x["ap"] - x["m"]) < .11
        if x["n"] and x["hc"]:
            raise SystemExit(f"predictions: game {gid} is on a neutral floor and has home court")
        if not sane or (x["m"] and (x["w"] >= 50) != (x["m"] > 0) and x["w"] != 50):
            raise SystemExit(f"predictions: game {gid} does not add up: {x}")
    apart = SOLVERS_APART["11" if now.astimezone(ET).month == 11 else "later"]
    for gid, p in model.predict(sched).items():
        d = abs(p["m"] - p["second"])
        if not d <= apart:
            raise SystemExit(f"predictions: the two solvers are {d:.1f} points apart on game {gid}")


def refresh(season, sched=None, now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    today = now.astimezone(ET).date()
    sched = schedule(today) if sched is None else sched
    model = Model(season, today)
    old = load(f"locked-{season}.json.gz", {})
    ledger, up, other = lock(old, sched, model, now)
    done = graded(ledger, model.gm)
    check(old, ledger, up, sched, model, now)
    replay = load(f"replay-{season}.json.gz")
    if len(done):
        score, rec = stats(done), recent(done)
    else:
        score, rec = dict(n=0, no_line=0), []
    score.update(locked=len(ledger["games"]), void=len(ledger["void"]), missed=missed(ledger, model.gm))
    used = {t for g in up + rec + (replay or {}).get("rec", []) for t in (g["h"], g["a"])}
    doc = dict(season=season, made=stamp(now), through=model.gm.date.max(), n_teams=len(model.r), lock=LOCK_MINUTES, other=other,
               teams={t: model.team(t) for t in sorted(used)}, up=up, score=score, rec=rec, replay=replay)
    games = {f"games-locked-{season}": columns(done, season, "locked", lambda t: (model.T[t]["name"], model.T[t]["abbr"]), threes(model.S.lg))} if len(done) else {}
    index = list_files(games)
    mine = [t for t in index["files"] if t["season"] == season and t["kind"] == "locked"]
    if len(done) and (mine[0]["n"] != len(done) or (not score["no_line"] and abs(mine[0]["miss"] - score["us"]) > .011)):
        raise SystemExit(f"predictions: the accuracy charts say {mine[0]}, the scoreboard {score['n']} games and {score['us']}")
    save(f"locked-{season}.json.gz", ledger)
    save("now.json.gz", doc)
    for f, d in games.items():
        save(f + ".json.gz", d)
    save("accuracy.json.gz", index)
    print(f"predictions: {len(up)} coming games, {other} against teams outside D1, {len(ledger['games'])} locked, {score['n']} graded, {score['missed']} missed, {score['void']} void")


def replay(season):
    """What the page shows until the ledger has games: the season so far, each day from earlier games only."""
    x = replayed(season)
    save_games({f"games-replay-{season}": columns(x, season, "replay", names(season), threes(F.logs(season)))})
    save(f"replay-{season}.json.gz", dict(score=stats(x), rec=recent(x)))
    print({k: v for k, v in stats(x).items() if k not in ("weeks", "cal")})


def corrected(season):
    """ESPN corrects box scores days later. The locked games are graded again by every refresh, the replay is written once:
    this gives its games the results, lines and threes of today's files and scores it again. What was predicted stays.
    Runs before refresh, whose charts and page read these files. -> the games that changed"""
    f = f"games-replay-{season}"
    d = load(f + ".json.gz")
    if not d:
        return []
    now, ids, rows = {(g.date, g.home, g.away): g for g in F.games(season).itertuples()}, [t[0] for t in d["teams"]], []
    for i, m in enumerate(d["m"]):
        key = d["days"][d["d"][i]], ids[d["h"][i]], ids[d["a"][i]]
        g = now.get(key)
        if g is None or int(g.neutral) != d["n"][i]:
            raise SystemExit(f"predictions: the replayed game {key} has another day, team or floor now: run predictions.py replay")
        rows.append((g.gid, g.date, m / 10, g.hp - g.ap, g.spread, g.home, g.away, d["n"][i], int(g.hp), int(g.ap), d["w"][i] / 1000))
    x = pd.DataFrame(rows, columns=["gid", "date", "pred", "actual", "spread", "h", "a", "n", "hp", "ap", "win"])
    new = columns(x, season, "replay", names(season), threes(F.logs(season)))
    if any(new[k] != d[k] for k in ("days", "d", "n", "m", "w")) or [t[0] for t in new["teams"]] != ids or new["h"] != d["h"] or new["a"] != d["a"]:
        raise SystemExit("predictions: a correction would change more than results")
    said = lambda t: "{hp}-{ap}, line {l}, threes {h3}/{h3a} and {a3}/{a3a}".format(**t)  # noqa: E731
    keys = ("hp", "ap", "l", "h3", "h3a", "a3", "a3a")
    was, are = ([{k: q[k][i] for k in keys} for i in range(len(x))] for q in (d, new))
    out = [dict(gid=x.gid[i], date=x.date[i], was=p, now=q) for i, (p, q) in enumerate(zip(was, are)) if p != q]
    if any(c["was"][k] != c["now"][k] for c in out for k in ("hp", "ap", "l")):      # the misses move, the old ratings' too
        x["old"] = x.gid.map(F.site(season))
        new = columns(x, season, "replay", names(season), threes(F.logs(season)))
        save_games({f: new})
        save(f"replay-{season}.json.gz", dict(score=stats(x), rec=recent(x)))
    elif out:
        save_games({f: dict(new, old=d["old"])})
    for c in out:
        print(f"corrected: game {c['gid']} of {c['date']}, {said(c['was'])}; now {said(c['now'])}")
    print(f"corrected: {len(out)} of {len(x)} replayed games")
    return out


if __name__ == "__main__":
    import config as C
    S = os.environ.get("CBB_SEASON") or C.CURRENT
    if sys.argv[1] == "replay":
        replay(S)
    elif sys.argv[1] == "past":
        past(sys.argv[2:])
    elif sys.argv[1] == "corrected":
        corrected(S)
    elif sys.argv[1] == "rivals":
        rivals(S)
    elif sys.argv[1] == "published":
        published()
    else:
        refresh(S, json.load(open(sys.argv[sys.argv.index("--sched") + 1])) if "--sched" in sys.argv else None)
