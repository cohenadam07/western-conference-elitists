"""
predictions.py: the predictions page's data (/cbb-predictions). Every coming D1 game predicted by forecast.py, each
prediction locked before tip, and a scoreboard that counts only the locked ones.

    python3 predictions.py refresh [--sched FILE]     the coming games, the ledger, the page's file (cloud_run.sh)
    python3 predictions.py replay                     the season so far, replayed (CBB_PG_DIR, as forecast.py's --seen)

Three files in public/cbb/predictions/:
  locked-<season>.json.gz  the ledger: one row a game. A row is rewritten by each refresh until LOCK_MINUTES before
                           tip, then never again. It is committed to a public repository before the game, so its git
                           history shows what was said and when. Games are never added once that time has passed.
  replay-<season>.json.gz  games played before the ledger began, predicted after the fact from earlier games only
  now.json.gz              all the page reads: the next three days, the locked scoreboard, and the replay's

Checks (check): any failure raises and nothing is written, so the page keeps its last good file and cloud_run.sh turns
the Control Room red. Rules for the count (graded): a game whose tip was moved ahead of its lock, or whose teams or
site changed, is void, never counted, and the page says how many; so is how many finals had no row at all.
"""
import datetime as dt
import gzip
import json
import math
import os
import sys
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import forecast as F  # noqa: E402
import ratings as RT  # noqa: E402

VERSION = "1.0.0"
OUT = os.path.join(HERE, "..", "..", "public", "cbb", "predictions")
ET = ZoneInfo("America/New_York")
WINDOW = 3                # days shown, today first
LOCK_MINUTES = 60         # a refresh takes up to half an hour to reach the repository
COLS = ["start", "h", "a", "n", "m", "hp", "ap", "w", "made"]
FEW = 100                 # locked games before the scoreboard's averages mean much
# forecast.ridge against ratings.fit on one game, in points. Over 2024-25 to 2026-27 the widest gap was 17.9 in November,
# when a few days of games set the league's average, and 6.8 from December on.
SOLVERS_APART = {"11": 20.0, "later": 10.0}


def stamp(t):
    return t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")


def when(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def et_day(s):
    return when(s).astimezone(ET).date().isoformat()


def win(m):
    return 0.5 * (1 + math.erf(m / F.SIGMA / math.sqrt(2)))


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
    def __init__(self, season, today):
        self.season, self.gm = season, F.games(season)
        self.T = {str(t["id"]): t for t in F.rd("cbb", "teams", season)["teams"]}
        base, lg, lt = F.last_prior(season)
        table, score = F.Forecast(season).of(season)
        self.prior = F.to_prior(score(table), base, lg, lt)
        r, self.lg, self.lt = RT.fit(self.gm, today.isoformat(), self.prior, **F.P)
        self.r = r[r.index.isin(self.T)]
        self.second = F.ridge(self.gm, today.isoformat(), self.prior, home=F.P["home"], prior_games=F.P["prior_games"], fade=F.P["fade"])
        self.gp = pd.concat([self.gm.home, self.gm.away]).value_counts()

    def game(self, h, a, neutral):
        H, A, hc = self.r.loc[h], self.r.loc[a], 0.0 if neutral else F.P["home"]
        p = H.tempo * A.tempo / self.lt / 100
        hp, ap = H.adjo * A.adjd / self.lg * (1 + hc) * p, A.adjo * H.adjd / self.lg * (1 - hc) * p
        return hp, ap, hp - ap

    def check_game(self, h, a, neutral):
        r, lg, lt = self.second
        return RT.predict(r, lg, lt, h, a, neutral, hca=F.P["home"])

    def team(self, t):
        n = int(self.gp.get(t, 0))
        k = F.P["prior_games"] * max(0.0, (F.P["fade"] - n) / F.P["fade"])
        x = self.T[t]
        return dict(s=x["name"], ab=x["abbr"], c=x["color"], w=x["w"], l=x["l"], net=round(float(self.r.net[t]), 1), pre=round(100 * k / (k + n)),
                    rk=int((self.r.net > self.r.net[t]).sum()) + 1, o=int((self.r.adjo > self.r.adjo[t]).sum()) + 1, d=int((self.r.adjd < self.r.adjd[t]).sum()) + 1)


# ---------- the ledger ----------
def lock(ledger, sched, model, now):
    """The ledger with every game that can still be predicted predicted again. -> (ledger, the page's rows, not D1)"""
    cut, games, void = now + dt.timedelta(minutes=LOCK_MINUTES), dict(ledger.get("games") or {}), dict(ledger.get("void") or {})
    up, other = [], 0
    for g in sched:
        h, a, gid = g["home"], g["away"], g["gid"]
        if h not in model.r.index or a not in model.r.index:
            other += 1
            continue
        old = games.get(gid)
        if g["status"] == "STATUS_SCHEDULED" and g["valid"] and when(g["start"]) > cut:
            hp, ap, m = model.game(h, a, g["neutral"])
            games[gid] = [stamp(when(g["start"])), h, a, int(g["neutral"]), round(m, 1), round(hp, 1), round(ap, 1), round(100 * win(m), 1), stamp(now)]
            void.pop(gid, None)
        elif old and when(g["start"]) <= when(old[-1]):
            void[gid] = "tip moved ahead of the lock"
        if gid in games and gid not in void and g["status"] not in ("STATUS_POSTPONED", "STATUS_CANCELED"):
            x = dict(zip(COLS, games[gid]))
            x["hc"] = round(x["m"] - model.game(h, a, True)[2], 1) if not x["n"] else 0.0
            up.append(dict(gid=gid, **{k: x[k] for k in ("start", "h", "a", "n", "m", "hp", "ap", "w", "hc")}, tv=g["tv"], c=g["city"]))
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
        out.append((gid, g.date, x["m"], g.hp - g.ap, g.spread, x["h"], x["a"], x["n"], int(g.hp), int(g.ap)))
    return pd.DataFrame(out, columns=["gid", "date", "pred", "actual", "spread", "h", "a", "n", "hp", "ap"])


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
    p = q.pred.map(win)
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
        if not sane or (x["m"] and (x["w"] >= 50) != (x["m"] > 0) and x["w"] != 50):
            raise SystemExit(f"predictions: game {gid} does not add up: {x}")
    apart = SOLVERS_APART["11" if now.astimezone(ET).month == 11 else "later"]
    for u in up:
        d = abs(model.check_game(u["h"], u["a"], bool(u["n"])) - model.game(u["h"], u["a"], bool(u["n"]))[2])
        if d > apart:
            raise SystemExit(f"predictions: the two solvers are {d:.1f} points apart on game {u['gid']}")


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
    doc = dict(version=VERSION, season=season, made=stamp(now), through=model.gm.date.max(), sigma=F.SIGMA, n_teams=len(model.r), lock=LOCK_MINUTES, other=other,
               teams={t: model.team(t) for t in sorted(used)}, up=up, score=score, rec=rec, replay=replay)
    save(f"locked-{season}.json.gz", ledger)
    save("now.json.gz", doc)
    print(f"predictions: {len(up)} coming games, {other} against teams outside D1, {len(ledger['games'])} locked, {score['n']} graded, {score['missed']} missed, {score['void']} void")


def replay(season):
    """What the page shows until the ledger has games: the season so far, each day from earlier games only."""
    _, _, x = F.run((season, "seen", {}))
    _, _, now = F.run((season, "now", {}))
    assert list(x.gid) == list(now.gid)
    g = F.games(season).set_index("gid")
    x["old"] = now.pred.values
    x["n"] = x.neutral.astype(int)
    for a, b in (("h", "home"), ("a", "away"), ("hp", "hp"), ("ap", "ap")):
        x[a] = x.gid.map(g[b])
    save(f"replay-{season}.json.gz", dict(score=stats(x), rec=recent(x)))
    print({k: v for k, v in stats(x).items() if k not in ("weeks", "cal")})


if __name__ == "__main__":
    import config as C
    S = os.environ.get("CBB_SEASON") or C.CURRENT
    if sys.argv[1] == "replay":
        replay(S)
    else:
        refresh(S, json.load(open(sys.argv[sys.argv.index("--sched") + 1])) if "--sched" in sys.argv else None)
