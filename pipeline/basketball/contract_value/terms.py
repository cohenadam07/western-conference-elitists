#!/usr/bin/env python3
"""
terms.py: what each contract still has on it, season by season, for the whole-contract numbers (used by forecast.py).

The salaries are the Contract tab's (public/contracts/p). This adds what the tab does not hold in one place: who decides each
season, how much is owed if the team walks away, and where an extension that has not started begins.

  - an option already picked up is a plain season, and so is one an extension was signed on top of
  - terms_reported.json holds terms the contract files leave blank, each with its report
  - Basketball-Reference's guaranteed total, on file with each contract, is the check: when it is smaller than the seasons
    counted here as guaranteed, the player is marked `unsure` and the page says so
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
AHEAD = 5                         # seasons after this one that can be priced (forecast.py)
CLOSE = 0.25                      # a reported term belongs to a salary within this of the one it was read with
SLACK = 1_000_000                 # dollars of guaranteed money two sources may differ by before it is said
CODES = {"player": "p", "team": "t", "mutual": "m"}


def load(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return json.load(f)


def reported():
    with open(os.path.join(HERE, "terms_reported.json"), encoding="utf-8") as f:
        return {(t["id"], t["season"]): t for t in json.load(f)["terms"]}


def seasons_left(years, now, starts, told, sure):
    """[[salary, who, guaranteed]] from this season on. who: "" nobody, "p" his option, "t" the team's option or a season it can
    cancel, "m" both must agree. guaranteed: what the team still owes if it lets him go (seasons with "t" or "p" only)."""
    out, y = [], int(now[:4])
    by = {q["season"]: q for q in years or [] if q.get("salary") and not q.get("two_way") and not q.get("dead_money")}
    while len(out) <= AHEAD:
        s = f"{y}-{(y + 1) % 100:02d}"
        q, y = by.get(s), y + 1
        t = told.get(s)
        if t and q and abs(q["salary"] / t["salary"] - 1) > CLOSE:
            t = None
        if q is None or (t and t.get("declined")):
            break
        who, owed = CODES.get(q.get("option"), ""), None
        if (q.get("option_status") or "").startswith("exercised"):
            who = ""
        if q.get("guarantee") == "not guaranteed":
            who, owed = who or "t", 0
        elif q.get("guarantee") == "partially guaranteed":
            who = who or "t"
        if t:
            who, owed = CODES.get(t.get("option"), who), t.get("guaranteed", owed)
            if "guaranteed" in t and not who:
                who = "t"
        if s == now or (starts and s <= starts):       # this one is being played, or an extension was signed on top of it
            who, owed = "", None
        out.append([q["salary"], who, owed])
    # a partial guarantee with no figure on file: what Basketball-Reference's total leaves for it, when it is the only one
    blank = [i for i, r in enumerate(out) if r[1] == "t" and r[2] is None and by.get(f"{int(now[:4]) + i}-{(int(now[:4]) + i + 1) % 100:02d}", {}).get("guarantee")]
    if len(blank) == 1 and sure is not None:
        out[blank[0]][2] = int(min(max(sure - firm(out), 0), out[blank[0]][0]))
    return out


def firm(rows):
    """Dollars the team owes whatever happens."""
    return sum(r[2] or 0 if r[1] else r[0] for r in rows)


def terms(now):
    """{player id: {"y": seasons left, "x": the first one that is an extension not started yet, "k": the
    contract's type where the league may have set the pay (savant-paid.js, kindOf), "unsure": dollars}}."""
    told = {}
    for (i, s), t in reported().items():
        told.setdefault(i, {})[s] = t
    file = {c["nba_id"]: c for c in load("pipeline", "basketball", "contracts", "data", "contracts_current.json")["contracts"] if c.get("nba_id")}
    out = {}
    for i in load("public", "contracts", "s", now + ".json")["players"]:
        path = os.path.join(ROOT, "public", "contracts", "p", i + ".json")
        c = load("public", "contracts", "p", i + ".json") if os.path.exists(path) else {}
        if c.get("season") != now:
            continue
        f = file.get(int(i), {})
        starts, sure = (f.get("contract_check") or {}).get("starts"), f.get("guaranteed_remaining")
        starts = starts if starts and starts > now else None
        rows = seasons_left(c.get("years"), now, starts, told.get(int(i), {}), sure)
        if not rows:
            continue
        kind = (c.get("current") or {}).get("type")
        o = {"y": [r if r[2] is not None else r[:2] if r[1] else r[:1] for r in rows]}
        if kind in ("minimum", "rookie_scale", "extension"):
            o["k"] = kind
        if starts and int(starts[:4]) - int(now[:4]) < len(rows):
            o["x"] = int(starts[:4]) - int(now[:4])
        whole = sum(r[0] for r in rows if not r[1])          # partial guarantees left out: the source counts some of them and not others
        if sure and whole - sure > SLACK and len(rows) > 1:
            o["unsure"] = int(whole - sure)
        out[i] = o
    return out
