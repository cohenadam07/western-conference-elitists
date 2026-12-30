#!/usr/bin/env python3
"""The second calculation of what every contract is worth from this season to its last (public/savant-paid.js, wholeDeal).

It shares no code with the page or with contract_value/terms.py. The contracts are read again from the pipeline's own file
(contracts_current.json), not the published ones; what an option is worth is added up over a fine grid of what may be known by
then, where the page uses a formula; and this season's worth is second.py's. Everything is worked in shares of each season's own cap and turned into this season's dollars at the end.

  python3 tools/savant-paid/whole.py        one JSON object on stdout: {player id: {net, pay, worth, owed, counts, stays, ...}}
"""
import datetime as dt
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import second  # noqa: E402

ROOT = os.path.join(HERE, "..", "..")
STEPS = 4000                     # slices of the bell curve, from 8 spreads below to 8 above
Z = [-8 + 16 * i / STEPS for i in range(STEPS + 1)]
MASS = [math.exp(-z * z / 2) for z in Z]
MASS = [m / sum(MASS) for m in MASS]


def pipeline(*p):
    with open(os.path.join(ROOT, "pipeline", "basketball", *p), encoding="utf-8") as f:
        return json.load(f)


def expect(fn, mean, sd):
    """The average of fn over what may be known by then."""
    if not sd:
        return fn(mean)
    return sum(m * fn(mean + z * sd) for z, m in zip(Z, MASS))


def follow(points, x, col):
    """A straight line between a table's rows; flat under the first, in proportion over the last."""
    if x < points[0][0]:
        return points[0][col]
    for a, b in zip(points, points[1:]):
        if x <= b[0]:
            share = (x - a[0]) / (b[0] - a[0])
            return (1 - share) * a[col] + share * b[col]
    return points[-1][col] / points[-1][0] * x


def contracts(now):
    """{id: [(season, salary, who decides, owed if he is let go, part of an extension not started)]}"""
    said = {}
    for t in pipeline("contract_value", "terms_reported.json")["terms"]:
        said[str(t["id"]), t["season"]] = t
    out = {}
    for c in pipeline("contracts", "data", "contracts_current.json")["contracts"]:
        rows, ext = [], (c.get("contract_check") or {}).get("starts") or ""
        year = int(now[:4])
        for q in sorted(c["seasons"], key=lambda q: q["season"]):
            if int(q["season"][:4]) != year or not q["cap_hit"] or q["two_way"] or q["dead_money"]:
                if q["season"] >= now:
                    break
                continue
            t = said.get((str(c["nba_id"]), q["season"]), {})
            if t and not 0.75 <= q["cap_hit"] / t["salary"] <= 1.25:
                t = {}
            if t.get("declined") or len(rows) == 6:
                break
            option, cut = t.get("option") or q["option"], t.get("guaranteed")
            # the third and fourth years of a rookie deal are decided by October 31 of the year before
            rookie = c["type"] == "rookie_scale" and year == int(now[:4]) + 1 and dt.date.today() > dt.date(int(now[:4]), 10, 31) and not t.get("option")
            if q["season"] == now or q["season"] <= ext and ext > now or rookie:
                option, cut = None, None
            elif cut is None and q["guarantee"] == "not guaranteed":
                cut = 0
            elif cut is None and q["guarantee"]:
                cut = "?"
            rows.append([q["season"], q["cap_hit"], option or ("cancel" if cut is not None else None), cut, bool(ext > now) and q["season"] >= ext])
            year += 1
        unknown = [r for r in rows if r[3] == "?"]
        for r in unknown:                  # what the source's guaranteed total has left over for it
            left = (c.get("guaranteed_remaining") or 0) - sum(x[1] if not x[2] else x[3] or 0 for x in rows if x[3] != "?")
            r[3] = int(min(max(left, 0), r[1])) if len(unknown) == 1 and c.get("guaranteed_remaining") is not None else None
        if rows:
            out[str(c["nba_id"])] = rows
    return out


def through(rows, worth, pay, caps, F, to_play):
    """What the seasons from each one on are worth to the team, and how likely each option season is to be played for it."""
    values, stays = [0.0] * (len(rows) + 1), [None] * len(rows)
    for k in reversed(range(len(rows))):
        gap, who, cut = worth[k] - pay[k] + values[k + 1], rows[k][2], (rows[k][3] or 0) / caps[k]
        if who == "mutual":
            values[k] = 0.0
            continue
        if who is None:
            values[k] = gap
            continue
        years = min(k - 1 + to_play, len(F["news"]))
        lo, hi = int(years), min(int(years) + 1, len(F["news"]))
        var = [(follow(F["news"][str(h)], worth[k], 1) if h else 0) ** 2 for h in (lo, hi)]
        sd = math.sqrt(var[0] + (years - lo) * (var[1] - var[0]))
        if who == "player":
            has = rows[k][3] is not None
            values[k] = expect(lambda x: 0 if x > 0 else max(x, -cut) if has else x, gap, sd)
            stays[k] = expect(lambda x: 1 if x < 0 else 0.5 if x == 0 else 0, gap, sd)
        else:
            values[k] = expect(lambda x: max(x, -cut), gap, sd)
            stays[k] = expect(lambda x: 1 if x > -cut else 0.5 if x == -cut else 0, gap, sd)
    return values, stays


def main():
    F = second.read("contract-value", "forecast.json")
    now = F["season"]
    two, sal = second.work(now), second.read("contracts", "s", now + ".json")
    json.dump({"season": now, "players": every(F, now, two, sal), "well": every(F, now, two, sal, True)}, sys.stdout, separators=(",", ":"))


def every(F, now, two, sal, well=False):
    """Every contract, priced. `well`: with injuries ignored, this season and after it."""
    book, floor, out = contracts(now), second.read("contract-value", "model.json")["floor"], {}
    to_play = 1 - F["games"] / 82
    # his return date is past the last game on the schedule: read from the injury and schedule files, not from forecast.json
    last = max(g[1] for g in pipeline("contract_value", "schedule.json")["games"])
    out_for_season = {i for i, day in pipeline("contract_value", "injuries.json").get("back", {}).items() if day > last}
    for i, (d, *_) in sal["players"].items():
        if not d or i not in two["worth"]:
            continue
        rows, p = book.get(i) or [[now, d, None, None, False]], F["players"].get(i)
        if well and i not in two["healthy"]:
            continue
        w = p and (p["well"]["w"] if well else p["w"])
        if len(rows) > 1 and not p:
            out[i] = {"none": True}
            continue
        growth, caps = F["cap"]["cap"] / sal["cap"], [sal["cap"]]
        for _ in rows[1:]:
            caps.append(caps[-1] * growth)
        salary = [d] + [r[1] for r in rows[1:]]
        goes, rest = two["rest"][i]           # from today: this season's pay for the games his team has left, and his play in the ones he should be in
        if not well and i in out_for_season:
            goes = 0
        year = two["healthy"][i] if well else two["worth"][i][0]
        pay = [a / c * (1 if k else rest) for k, (a, c) in enumerate(zip(salary, caps))]
        worth = [year * (rest if well or goes is None else goes)] + [w[k] for k in range(len(rows) - 1)]
        values, stays = through(rows, worth, pay, caps, F, to_play)
        now_ = sal["cap"]
        counts = [(values[k] - values[k + 1]) * now_ for k in range(len(rows))]
        x = [r[4] for r in rows]
        out[i] = {"net": values[0] * now_, "pay": sum(pay) * now_, "worth": sum(worth) * now_, "salary": sum(salary), "n": len(rows), "span": len(rows) - 1 + rest, "year": year * now_, "counts": counts, "stays": stays, "owed": sum((r[3] or 0) if r[2] else a for r, a in zip(rows, salary)),
                  "ext": sum(c for c, e in zip(counts, x) if e) if any(x) else None, "pool": d / sal["cap"] >= floor, "seasons": [r[0] for r in rows]}
        if p and len(rows) > 1:
            n = len(rows) - 1
            out[i]["miss"] = follow(F["range"][str(n)], sum(w[:n]) / n, 4) * n * now_
            out[i]["likely"] = [[max(0, min(follow(F["each"][str(k + 1)], w[k], 1), w[k])), max(follow(F["each"][str(k + 1)], w[k], 2), w[k])] for k in range(n)] if F.get("each") else None
    # the label at the top of the tab: worth against pay, a season, in shares of the cap
    for i, v in out.items():
        many = not v.get("none") and v["n"] > 1
        full = two["full"].get(i)                # [over 82 games, True when he has played too few]
        year = two["healthy"].get(i) if well else full[0] if full and not full[1] else None
        if many:
            gap = (v["worth"] - v["pay"]) / v["span"] / sal["cap"]
            gap = 0 if gap * v["net"] < 0 else gap
        elif year is None:
            continue
        else:
            gap = year - sal["players"][i][0] / sal["cap"]
        size = int(sum(bool(abs(gap) >= x) for x in (0.02, 0.05, 0.1)))
        v["call"] = size if gap > 0 else -size
    # his place among the contracts that pay most like his, a season, and what he gives over what they give on average, for all of his seasons
    held = [(math.log(v["pay"] / v["span"]), v["net"] / v["span"], i) for i, v in out.items() if v.get("pool")]
    for at, net, i in held:
        gaps = sorted(abs(at - x) for x, _, j in held if j != i)
        near = [q for x, q, j in held if j != i and abs(at - x) <= gaps[min(39, len(gaps) - 1)] + 1e-9]
        out[i]["like"] = [1 + sum(1 for q in near if q > net + 1), len(near) + 1]
        out[i]["gets"] = out[i]["pay"] / out[i]["span"] + sum(near) / len(near)
        out[i]["edge"] = out[i]["net"] - out[i]["span"] * sum(near) / len(near)
    # the league's list is ranked on that
    ranks = [v["edge"] for v in out.values() if v.get("pool")]
    for v in out.values():
        if v.get("pool"):
            v["rank"] = 1 + sum(1 for x in ranks if x > v["edge"] + 1)
            if "call" in v and (v["rank"] <= 5 and v["call"] > 0 or v["rank"] > len(ranks) - 5 and v["call"] < 0):
                v["end"] = "Top" if v["call"] > 0 else "Bottom"
    return out


if __name__ == "__main__":
    main()
