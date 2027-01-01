#!/usr/bin/env python3
"""The second calculation of how good a rookie should be (pipeline/basketball/contract_value/rookies.py), off the same published files by code that shares nothing
with it: plain tables read here, and least squares on the rows themselves with the pull written in as rows of its own, solved by orthogonal steps, where the first one
solves normal equations.

    python3 tools/savant-paid/rookies.py 2026-27      {"men": {id: forecast}, "unseen": {...}, "count": {...}}

men: the class of that season, on the scale in rookies.json. unseen: how close the forecasts came on classes they had not seen, college men, classes of 2014-15 on:
year one, and seasons two to four learned from only what was known before the class played.
"""
import datetime
import gzip
import json
import math
import os
import re
import sys
import unicodedata
from collections import defaultdict

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PUB = os.path.join(HERE, "..", "..", "public")
SET = os.path.join(HERE, "..", "..", "pipeline", "basketball", "contract_value")
ON_FILE = "ts fg2 fg3 ft ast_pct ast_to tov_pct orb_pct drb_pct stl_pct blk_pct pf usg tpar ftr min_share pts bi".split()
HOME_ONLY = "prtg prtg_o prtg_d".split()
# how much of the usual man goes in with his own: tries for shooting, possessions for the rest
DOUBT = dict(fg3=180, ft=45, fg2=90, ts=150, ast_pct=300, tov_pct=500, orb_pct=300, drb_pct=300, stl_pct=900, blk_pct=300, usg=150, tpar=150, ftr=400, ast_to=600,
             prtg=800, prtg_o=800, prtg_d=800, bi=400, pf=300, pts=300, min_share=1, sos=300)
SHOTS = dict(fg3="n_fg3a", ft="n_fta", fg2="n_fg2a", ts="n_tsa")
BY_HAND = {202962: "46245"}
ABROAD_BY_HAND = {"elJUO": 2779, "el005159": 203475, "el008072": 1631215}
TWO_MEN = {1641890}


def read(*p):
    f = os.path.join(*p)
    with (gzip.open(f, "rt", encoding="utf-8") if f.endswith(".gz") else open(f, encoding="utf-8")) as h:
        return json.load(h)


def year(y):
    return f"{y}-{(y + 1) % 100:02d}"


def bare(name):
    s = "".join(c for c in unicodedata.normalize("NFKD", name) if ord(c) < 128).lower()
    s = re.sub(r"[^a-z]+", "-", s.replace(".", "").replace("'", "")).strip("-")
    for end in ("-jr", "-sr", "-iii", "-iv", "-ii"):
        if s.endswith(end):
            return s[:-len(end)]
    return s


def people():
    """Every man's first season of 2005-06 on, his birthday, slot and how he did each season: {id: {...}}."""
    slots, who = read(SET, "draft.json")["picks"], {}
    cards = {**read(PUB, "savant-data.json")["data"], **read(PUB, "savant-current.json")["data"]}
    for s in sorted(cards):
        for p in cards[s]["players"]:
            n = ((p.get("m", {}).get("pts") or {}).get("season") or {}).get("n")
            if n and s >= "1996-97" and str(p["id"]).isdigit():
                m = who.setdefault(int(p["id"]), {"first": int(s[:4]), "name": p["name"], "born": p.get("birthdate"), "age": p.get("age"), "poss": {}, "did": {}})
                m["poss"][int(s[:4])] = n
    who = {i: m for i, m in who.items() if m["first"] >= 2005}
    for i, m in who.items():
        m["slot"] = slots.get(str(i), 0)
        if m["born"]:
            m["age"] = (datetime.date(m["first"], 10, 20) - datetime.date.fromisoformat(m["born"][:10])).days / 365.25
    for y in range(2005, max(int(s[:4]) for s in cards) + 1):
        for i, c in read(PUB, "contract-value", "court", year(y) + ".json").items():
            if c[3] is not None and int(i) in who and y in who[int(i)]["poss"]:
                who[int(i)]["did"][y] = (c[3] + (c[4] or 0), who[int(i)]["poss"][y])
    return who


def before(who):
    """Each man's seasons in college and overseas before the NBA: who[id]["was"] = [(season, "college" or "overseas", line)]."""
    links = {int(v): k for k, v in read(PUB, "cbb", "links.json.gz")["nba"].items()}
    links.update({int(v): k for k, v in read(PUB, "dataroom", "pro_links.json.gz")["links"].items()})
    links.update(BY_HAND)
    at_school, called = defaultdict(dict), defaultdict(lambda: defaultdict(list))
    for f in sorted(os.listdir(os.path.join(PUB, "cbb", "s"))):
        if not re.fullmatch(r"\d{4}-\d\d\.json\.gz", f) or f[:7] in ("2011-12", "2012-13"):      # on file since Jan 1, 2027, after the 2026-27 scale was learned
            continue
        t, y = read(PUB, "cbb", "s", f), int(f[:4])
        for j, row in enumerate(t["players"]):
            p = dict(zip(t["cols"], row))
            called[y][bare(p["name"])].append(p["id"])
            at_school[p["id"]][y] = (t, j, p)
    def school(e, y):
        t, j, p = at_school[e][y]
        poss, says, n = t["samples"]["poss"][j] or 0, {}, {}
        for k in (*HOME_ONLY, *ON_FILE, "sos"):
            v = t["values"][k]
            says[k] = v["r"][j] if not v.get("a") or v["a"][j] is None else v["a"][j]
            n[k] = (t["samples"][SHOTS[k]][j] or 0) if k in SHOTS else poss
        return {"says": says, "n": n, "poss": poss, "tall": p["ht"], "pos": p["pos"], "rank": p["recruit_rank"], "starts": (p["gs"] or 0) / (p["gp"] or 1)}
    for i, m in who.items():
        y, e = m["first"], links.get(i)
        if i in TWO_MEN:
            e = None
        elif e is None or not {y - 1, y - 2, y - 3} & set(at_school.get(e, ())):
            same = called[y - 1][bare(m["name"])] if y - 1 in called else []
            e = same[0] if len(same) == 1 else None
        lines = [(s, "college", school(e, s)) for s in sorted(at_school.get(e, ())) if y - 12 <= s < y] if e else []
        m["was"] = [x for x in lines if x[2]["poss"]]
    for league in ("aba", "eurocup", "euroleague", "nextgen"):
        for s in sorted(os.listdir(os.path.join(PUB, "intl", league))):
            t = read(PUB, "intl", league, s, "players.json.gz")
            for p in t["players"]:
                i = (p.get("links") or {}).get("nba") or ABROAD_BY_HAND.get(p["id"])
                if i and int(i) in who and p.get("poss") and int(s[:4]) < who[int(i)]["first"]:
                    raw, adj, n = (dict(zip(t["stats"], p[k])) for k in ("raw", "adj", "n"))
                    who[int(i)]["was"].append((int(s[:4]), "overseas", {
                        "says": {k: raw[k] if adj[k] is None else adj[k] for k in ON_FILE}, "n": {k: (n[k] or 0) * (0.5 if league == "nextgen" else 1) for k in ON_FILE},
                        "poss": p["poss"], "tall": p["ht"] and p["ht"] / 2.54, "pos": "Center" if p["pos"] == "Big" else p["pos"]}))
    for m in who.values():
        m["was"].sort(key=lambda x: x[0])
        m["kind"] = "college" if any(k == "college" for _, k, _ in m["was"]) else "overseas" if m["was"] else "nothing"


def told(m, usual):
    """One man's columns, by name; None where nothing says."""
    age = min(m["age"] or 23.0, 25)
    top = math.log(61 / m["slot"]) if m["slot"] else 0.0
    c = {"picked": 1.0 if m["slot"] else 0.0, "top": top, "top^2": top * top, "age": age}
    if not m["was"]:
        return c
    latest = m["was"][-1][0]
    for k in (*HOME_ONLY, *ON_FILE, "sos"):
        got = [(x["n"][k] / 2 ** (latest - s), x["says"][k]) for s, _, x in m["was"] if x["says"].get(k) is not None]
        if got or k in ON_FILE or m["kind"] == "college":
            total = DOUBT[k] + sum(n for n, _ in got)
            c[k] = (DOUBT[k] * usual[k] + sum(n * v for n, v in got)) / total
    c["tall"] = next((x["tall"] for _, _, x in reversed(m["was"]) if x["tall"]), None)
    c["guard"], c["center"] = (1.0 if m["was"][-1][2]["pos"] == q else 0.0 for q in ("Guard", "Center"))
    if m["kind"] == "college":
        school = [(s, x) for s, k, x in m["was"] if k == "college"]
        end = school[-1][1]
        c["ranked"] = math.log(101 / min(end["rank"], 100)) if end["rank"] else 0.0
        c["began"], c["years"], c["started"], c["rose"] = (m["age"] or 23.0) - (m["first"] - school[0][0]), float(len(school)), end["starts"], 0.0
        if len(school) > 1 and end["says"]["prtg"] is not None and school[-2][1]["says"]["prtg"] is not None:
            few = min(end["poss"], school[-2][1]["poss"])
            c["rose"] = (end["says"]["prtg"] - school[-2][1]["says"]["prtg"]) * few / (few + 600)
    return c


FREE = ["picked", "top", "top^2", "age"]
REST = [*HOME_ONLY, *ON_FILE, "sos", "ranked", "rose", "began", "years", "started", "tall", "guard", "center"]


def solve(rows, truth, weight, held):
    """Weighted least squares with each column held toward nothing by `held`, on rows: the hold is a row of its own for each column."""
    rows, truth, weight = np.array(rows, float), np.array(truth), np.array(weight)
    mid = weight @ rows / weight.sum()
    wide = np.sqrt(weight @ (rows - mid) ** 2 / weight.sum()) + 1e-9
    level = weight @ truth / weight.sum()
    a = np.vstack([(rows - mid) / wide * np.sqrt(weight)[:, None], np.diag(np.sqrt(held))])
    b = np.concatenate([(truth - level) * np.sqrt(weight), np.zeros(len(held))])
    q, r = np.linalg.qr(a)
    c = np.linalg.solve(r, q.T @ b)
    return lambda x: float((np.array(x, float) - mid) / wide @ c + level)


def forecast(who, y, truth):
    """{id: forecast} for the class of season y. truth(man) -> (how good he turned out, possessions) as known before season y, or None."""
    old, new = [m for m in who.values() if m["first"] < y], [(i, m) for i, m in who.items() if m["first"] == y]
    lines = [x for m in old for _, k, x in m["was"] if k == "college"]
    usual = {k: float(np.mean([x["says"][k] for x in lines if x["says"][k] is not None])) for k in (*HOME_ONLY, *ON_FILE, "sos")} if lines else dict.fromkeys((*HOME_ONLY, *ON_FILE, "sos"), 0.0)
    learn = [(m, told(m, usual), truth(m)) for m in old]
    asked = [(i, m, told(m, usual)) for i, m in new]
    seen = [(m, c, t) for m, c, t in learn if t]
    plain = solve([[c[k] for k in FREE] for _, c, _ in seen], [t[0] for *_, t in seen], [t[1] / (t[1] + 1500) for *_, t in seen], [1.0] * 4)
    out = {i: plain([c[k] for k in FREE]) for i, _, c in asked}
    full = [(m, c, t) for m, c, t in seen if m["kind"] != "nothing"]
    if sum(m["kind"] == "college" for m, _, _ in full) < 60:
        return out
    # an overseas man's college ratings, off what the rest of his line says among college men
    says = [*ON_FILE, "guard", "center", "tall"]
    home = [c for m, c, _ in learn if m["kind"] == "college"]
    typical = {k: float(np.mean([c[k] for c in home if c[k] is not None])) for k in says}
    line = lambda c: [typical[k] if c[k] is None else c[k] for k in says]  # noqa: E731
    base = np.array([line(c) for c in home])
    mid, wide = base.mean(0), base.std(0, ddof=1)
    for k in HOME_ONLY:
        have = np.array([c[k] is not None for c in home])
        v = np.array([c[k] for c in home if c[k] is not None])
        a = np.vstack([(base[have] - mid) / wide, np.sqrt(20) * np.eye(len(says))])
        b = np.linalg.lstsq(a, np.concatenate([v - v.mean(), np.zeros(len(says))]), rcond=None)[0]
        for m, c in [(m, c) for m, c, _ in learn] + [(m, c) for _, m, c in asked]:
            if m["kind"] == "overseas":
                c[k] = float((np.array(line(c)) - mid) / wide @ b + v.mean())
    mean = {k: float(np.mean([c[k] for _, c, _ in full if c.get(k) is not None])) for k in REST}
    row = lambda c: [c[k] for k in FREE] + [mean[k] if c.get(k) is None else c[k] for k in REST]  # noqa: E731
    f = solve([row(c) for _, c, _ in full], [t[0] for *_, t in full], [t[1] / (t[1] + 1500) for *_, t in full], [1.0] * 4 + [100.0] * len(REST))
    out.update({i: f(row(c)) for i, m, c in asked if m["kind"] != "nothing"})
    return out


def rookie_year(y):
    return lambda m: m["did"].get(m["first"]) if m["first"] < y else None


def years_two_to_four(y):
    def of(m):
        v = [m["did"][t] for t in range(m["first"] + 1, m["first"] + 4) if t < y and t in m["did"]]
        return (sum(r * n for r, n in v) / sum(n for _, n in v), sum(n for _, n in v)) if v else None
    return of


def agree(pairs):
    """Correlation of a forecast with what came true, each man weighed by how much he played."""
    f, r, n = (np.array(q, float) for q in zip(*pairs))
    w = n / (n + 1500) / (n / (n + 1500)).sum()
    f, r = f - w @ f, r - w @ r
    return round(float(w @ (f * r) / math.sqrt(w @ f ** 2 * (w @ r ** 2))), 3)


def main(season):
    who, y, have = people(), int(season[:4]), read(SET, "rookies.json")["seasons"][season]
    before(who)
    out = {"men": {str(i): have["level"] + have["step"] * v for i, v in forecast(who, y, rookie_year(y)).items()}, "unseen": {}, "count": {}}
    for name, known, upto in (("early", rookie_year, y - 1), ("later", years_two_to_four, y - 2)):
        pairs, slots = [], []
        for t in range(2014, upto + 1):
            said = forecast(who, t, known(t))
            for i, v in said.items():
                came = known(y + 1)(who[i])
                if who[i]["kind"] == "college" and came:
                    pairs.append((v, *came))
                    slots.append((math.log(61 / who[i]["slot"]) if who[i]["slot"] else 0.0, *came))
        out["unseen"][name] = {"men": len(pairs), "forecast": agree(pairs), "slot": agree(slots)}
    for m in who.values():
        if m["first"] >= 2010:
            out["count"][m["kind"]] = out["count"].get(m["kind"], 0) + 1
    return out


if __name__ == "__main__":
    print(json.dumps(main(sys.argv[1])))
