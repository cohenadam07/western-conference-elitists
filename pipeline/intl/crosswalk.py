"""crosswalk.py: a source's players matched to the people International Savant already has.

    python3 pipeline/intl/crosswalk.py aba      -> seed/xwalk_aba.csv (ids and names only) and OUT/identity/crosswalk_aba.json
    python3 pipeline/intl/crosswalk.py aba --add   the nightly run: keep every row of the file, add tonight's new men

One man, one id: a player who left the ABA League for the EuroLeague is one card, one career, one search result.
identity.wid_for() reads the file; a man who is not in it keeps his own source's id ("ab..." for the ABA League).

Never a guess. The EuroLeague engine's birthdates are not needed: every season the site has published for a man
gives his age on Feb 1 to a tenth of a year, so all his seasons together leave a window of days his birthdate can
be in (about 37 for one season, a few for many). The source's own birthdate must fall in it, and:

  name     the same name, by links.py's spelling rules, whole or with a middle name missing
  near     names alike (Jaro-Winkler 0.92, links.py's surname and given-name guards) and heights within 3 cm

Exactly one man must fit, he must not already belong to another code, and the two may not have played on the same
day for clubs of two different names (no man does). Anything else is left apart and listed for a person to rule on in
manual/aba_same.csv (code, wce_intl_id, verdict: same or apart), which wins over every rule.
"""
import csv
import datetime as dt
import gzip
import json
import os
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from intl import leagues as L  # noqa: E402
from intl import links as LK  # noqa: E402
from intl import season as SZ  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
PUBLIC = os.path.join(HERE, "..", "..", "public", "intl")
HT = 3


def path(source):
    return os.path.join(HERE, "seed", f"xwalk_{source}.csv")


def known(root=PUBLIC, skip=("aba",)):
    """{id: {name, lo, hi, ht, days}} from the published files: the window his birthdate is in, as day numbers."""
    out = {}
    for lg in L.LEAGUES.values():
        if lg["key"] in skip or not lg["publish"]:
            continue
        for lbl in L.season_labels(lg["key"]):
            f = os.path.join(root, lg["key"], lbl, "players.json.gz")
            if not os.path.exists(f):
                continue
            ref = dt.date(L.year_of(lbl) + 1, 2, 1).toordinal()
            with gzip.open(f) as fh:
                for p in json.load(fh)["players"]:
                    o = out.setdefault(p["id"], {"name": p["name"], "lo": None, "hi": None, "ht": None})
                    o["ht"] = p.get("ht") or o["ht"]
                    if p.get("age") is not None:
                        lo, hi = ref - (p["age"] + 0.055) * 365.2425, ref - (p["age"] - 0.055) * 365.2425
                        o["lo"] = lo if o["lo"] is None else max(o["lo"], lo)
                        o["hi"] = hi if o["hi"] is None else min(o["hi"], hi)
    return out


def alike(a, b):
    """0 not one name, 1 the same name, 2 near enough to need the height too, 3 a question whatever else fits."""
    ta, tb = LK.tokens(a), LK.tokens(b)
    if not ta or not tb:
        return 0
    fa, fb = LK._forms(ta), LK._forms(tb)
    if fa[0] & fb[0] or fa[0] & (fb[1] | fb[2]) or fb[0] & (fa[1] | fa[2]):
        return 1
    if LK.given_ok(LK.given(a), LK.given(b)) and LK.surname_ok(LK.surnames(a), LK.surnames(b)) \
            and max(LK.jaro_winkler(x, y) for x in LK._strings(ta) for y in LK._strings(tb)) >= LK.JW_LINK:
        return 2
    sa, sb = LK.surnames(a), LK.surnames(b)
    if LK.surname_ok(sa, sb) or (set(sa) - {ta[0]}) & set(tb[1:]) or (set(sb) - {tb[0]}) & set(ta[1:]):
        return 3            # one surname, another first name: Nicholas and Nick Calathes, or twins. A person rules
    return 0


def match(men, have, ruled=None):
    """men: {code: {name, bdate, ht}}; have: known(). -> ({code: (id, rule)}, [open question rows])."""
    ruled = ruled or {}
    dated = sorted((o["lo"], i) for i, o in have.items() if o["lo"] is not None and o["lo"] <= o["hi"] + 1)
    out, ask = {}, []
    for code, m in sorted(men.items(), key=lambda kv: int(kv[0])):
        fixed = [i for (c, i), v in ruled.items() if c == code and v in ("same", "twice")]
        if fixed:
            out[code] = (fixed[0], ruled[(code, fixed[0])] if ruled[(code, fixed[0])] == "twice" else "ruled")
            continue
        if not m.get("bdate"):
            continue
        d = dt.date.fromisoformat(m["bdate"]).toordinal()
        fits = []
        for lo, i in dated:
            if lo > d + 1:
                break
            if have[i]["hi"] >= d - 1 and ruled.get((code, i)) != "apart":
                k = alike(m["name"], have[i]["name"])
                if k:
                    fits.append((k, i))
        same = [i for k, i in fits if k == 1]
        near = [i for k, i in fits if k == 2]
        hts = lambda i: abs(int(m["ht"] or 0) - (have[i]["ht"] or 0)) <= HT  # noqa: E731
        if len(same) == 1:
            out[code] = (same[0], "name")
        elif not same and len(near) == 1 and m.get("ht") and have[near[0]]["ht"] and hts(near[0]):
            out[code] = (near[0], "near")
        elif fits:
            ask.append([code, m["name"], "; ".join(f"{i} {have[i]['name']}" for _, i in fits), "more than one, or heights apart"])
    n = Counter(i for i, _ in out.values())
    for code in [c for c, (i, r) in out.items() if n[i] > 1 and r not in ("ruled", "twice")]:
        i, _ = out.pop(code)
        ask.append([code, men[code]["name"], f"{i} {have[i]['name']}", "two of the source's codes fit one man"])
    return out, ask


HOLD = 3            # exit code: a second card for one man; this league waits for a ruling (cloud_intl.py)
GATE_DAYS = 41      # two published ages (each to 0.1 of a year) can meet when the birthdates are this far apart


def twins(men, found, have, reviewed=None):
    """Men who would get a second card: not matched, but someone already on file, in any league, has the same name and a
    published age that can be the same birthdate. Two feeds can print one man's birthdate weeks apart. This is what
    identity.same_man_public stops the whole refresh for; found here, before the build, only this league waits."""
    from intl import identity as ID
    rows = {i: (o["name"], o["lo"], o["hi"]) for i, o in have.items() if o["lo"] is not None}
    mine = {}
    for code, m in men.items():
        if code not in found and m.get("bdate"):
            d = dt.date.fromisoformat(m["bdate"]).toordinal()
            mine[ID.wid("aba", code)] = code
            rows[ID.wid("aba", code)] = (m["name"], d - GATE_DAYS, d + GATE_DAYS)
    out = []
    for a, b, _ in ID.same_man(rows, reviewed):
        me, him = (a, b) if a in mine else (b, a)
        if me in mine:
            other = have.get(him) or men[mine[him]]
            out.append([mine[me], men[mine[me]]["name"], f"{him} {other['name']}", "one name, birthdates that can be the same"])
    return out


def rulings(source):
    p = os.path.join(HERE, "manual", f"{source}_same.csv")
    if not os.path.exists(p):
        return {}
    with open(p, newline="") as f:
        return {(r["code"], r["wce_intl_id"]): r["verdict"] for r in csv.DictReader(f)}


def busy(root, ids):
    """{id: {date: club name}} of the published game logs, for the men in `ids`."""
    out = defaultdict(dict)
    for lg in L.LEAGUES.values():
        if lg["key"] == "aba" or not lg["publish"]:
            continue
        for lbl in L.season_labels(lg["key"]):
            d = os.path.join(root, lg["key"], lbl)
            if not os.path.exists(os.path.join(d, "teams.json.gz")):
                continue
            for t in json.load(gzip.open(os.path.join(d, "teams.json.gz")))["teams"]:
                doc = json.load(gzip.open(os.path.join(d, "team", f"{t['team']}.json.gz")))
                for i, rows in doc["logs"].items():
                    if i in ids:
                        for r in rows:
                            if r[4]:                     # minutes: he played
                                out[i][r[1]] = t["name"]
    return out


def clashes(found, played, logs):
    """Men who would have to be in two games on one day: [(code, id, day)]. played: {code: {date}}.
    A pair ruled "twice" is a junior who did play for the club's first team and its U18s on one day."""
    return sorted((c, i, day) for c, (i, r) in found.items() if r != "twice" for day in played.get(c, ()) if day in logs.get(i, {}))


def run_aba():
    from intl import aggregate as A
    from intl.sources import aba
    men, played = {}, defaultdict(set)
    for y in range(L.LEAGUES["aba"]["seasons"]["first"], L.LEAGUES["aba"]["seasons"]["last"] + 1):
        for code in aba.season_codes("ABA", y):
            for r in aba.people("ABA", code):
                men[r["code"]] = {k: r.get(k) or (men.get(r["code"]) or {}).get(k) for k in ("name", "bdate", "ht")}
        dates = {g: m["date"] for g, m in (A.load("aba", L.label(y), "games") or {}).items()}
        for r in A.load("aba", L.label(y), "rows") or []:
            if r["min"]:
                played[r["eid"]].add(dates[r["gid"]])
    men = {c: m for c, m in men.items() if c in played}
    have = known()
    found, ask = match(men, have, rulings("aba"))
    logs = busy(PUBLIC, {i for i, _ in found.values()})
    for code, i, day in clashes(found, played, logs):
        if code in found:
            del found[code]
            ask.append([code, men[code]["name"], f"{i} {have[i]['name']}", f"both played on {day}"])
    return men, have, found, ask


if __name__ == "__main__":
    src = sys.argv[1]
    men, have, found, ask = {"aba": run_aba}[src]()
    if "--add" in sys.argv and os.path.exists(path(src)):      # the nightly run sees one season: the file's rows stand
        with open(path(src), newline="") as f:
            for r in csv.DictReader(f):
                found[r["source_person_id"]] = (r["wce_intl_id"], r["rule"])
                men.setdefault(r["source_person_id"], {"name": r["name"]})
    with open(path(src), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["source_person_id", "wce_intl_id", "rule", "name"])
        w.writerows([c, i, r, men[c]["name"]] for c, (i, r) in sorted(found.items(), key=lambda kv: int(kv[0])))
    os.makedirs(os.path.join(SZ.OUT, "identity"), exist_ok=True)
    with open(os.path.join(SZ.OUT, "identity", f"crosswalk_{src}.json"), "w") as f:
        json.dump({"men": len(men), "linked": len(found), "ask": ask}, f, indent=1, ensure_ascii=False)
    print(f"{len(men)} men, {len(found)} already on file {dict(Counter(r for _, r in found.values()))}, {len(ask)} for a person to rule on")
    for a in ask:                                              # until someone rules, he keeps a card of his own
        print(f"::warning::{src} {a[0]} {a[1]}: may be {a[2]} ({a[3]}). Rule on it in pipeline/intl/manual/{src}_same.csv")
    two = twins({c: m for c, m in men.items() if m.get("bdate")}, found, known(skip=()))
    for a in two:
        print(f"::error::{src} {a[0]} {a[1]}: would be a second card for {a[2]} ({a[3]}). Rule on it in pipeline/intl/manual/{src}_same.csv")
    sys.exit(HOLD if two else 0)
