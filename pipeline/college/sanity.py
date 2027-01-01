"""
sanity.py — does every number on CBB Savant look like a basketball number? (1.7.0, Adam, Dec 17 2026:
"build in checks anywhere you can to make sure we catch when any numbers don't look right")

The audits (audit_onoff.py, audit_shotstats.py) prove numbers were computed as defined. This asks the
other question: could the number be true? It reads only the published files, so it catches a bad
source, a broken parser or a unit slip whatever code wrote them. For every stat in the registry, in a
season file, over qualified players:

  1. bounds     no value outside what the game allows (a percentage over 100, 60 dunks a game, a
                6-inch player). Per-stat limits below; the unit decides the rest.
  2. coverage   a stat the season tracks has a value for most qualified players (a stat that went
                empty fails), and a stat it doesn't track has none (never a zero where nothing was
                measured).
  3. drift      the qualified median sits within half the reference season's interquartile range of
                the reference median (the last finished season; for that season, the one before), and
                the spread is between a fifth and five times the reference spread. Measured on the
                distribution, so no per-stat tolerance is hand-picked. The season in progress is held
                to it once it has 300 qualified players.
  4. pools      every qualified player has a position and a Savant value: without a position he is in no
                pool and his card has no percentiles (Dec 24 2026: 245 player-seasons were about to ship so).
  5. identities a handful of relations that must hold for every player (made <= tried, parts <= the
                whole, the sample behind a rate is not negative).

Team files: a team's points per game, pace and record add up, and every assist pair is a teammate. In the season
in progress ESPN's box scores name five starters a team (WCE Lab's Role filter counts them).

    python3 sanity.py [S...] [--public DIR]     the seasons the index lists (default), exit 1 on a problem
    python3 sanity.py --selftest                break the last finished season eleven ways in memory: each must be caught
    npm run check:cbb-sanity                    the selftest, then every season on the repo's public/

Run in cloud_run.sh's audit gate (nothing publishes on a failure) and at the end of full_build.sh.
"""
import argparse
import gzip
import json
import math
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import config as C  # noqa: E402

ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
PUBLIC = os.path.join(ROOT, "public")

# (low, high) on the stored value (per-possession stats as stored, x70 is the shown value)
P70 = 1 / 70.0
BOUNDS = {
    "pts": (0, 45 * P70), "ast": (0, 15 * P70), "reb": (0, 25 * P70), "pf": (0, 12 * P70), "uast70": (0, 15 * P70),
    "dunk70": (0, 8 * P70), "pbm70": (0, 8 * P70), "trpts70": (0, 20 * P70), "astrim70": (0, 8 * P70), "ast3_70": (0, 8 * P70), "astpts70": (0, 40 * P70),
    "ts": (20, 90), "efg": (15, 90), "fg2": (15, 95), "fg3": (0, 70), "ft": (20, 100), "tr_fg": (0, 100), "late_efg": (0, 120),
    "usg": (3, 45), "min_share": (5, 100), "pace": (50, 95), "tpar": (0, 100), "ftr": (0, 150),
    "ast_pct": (0, 70), "tov_pct": (0, 50), "orb_pct": (0, 30), "drb_pct": (0, 45), "stl_pct": (0, 10), "blk_pct": (0, 25), "ast_to": (0, 15),
    "sdist": (0, 30), "xefg": (25, 80), "shotmk": (-35, 35), "height": (60, 96), "weight": (120, 400), "sos": (-40, 40), "def_faced": (80, 130),
    "rapm": (-25, 25), "rapm_o": (-20, 20), "rapm_d": (-20, 20), "bi": (-25, 25), "onoff": (-80, 80), "onoff_luck": (-80, 80), "value": (-200, 800), "prtg": (-20, 30), "prtg_o": (-15, 22), "prtg_d": (-15, 18),
    "rimp_fg": (-60, 60), "rimp_rate": (-40, 40),
}
UNIT_BOUNDS = {"pct1": (0, 100), "sgn1": (-100, 100), "per": (0, 1.0), "num1": (-500, 500), "num2": (0, 100), "ftin": (60, 96), "lb": (120, 400)}
# what arithmetic allows, whatever the sample: a value outside these is a bug
HARD = {"ts": (0, 150), "efg": (0, 150), "late_efg": (0, 150), "ftr": (0, 1000), "ast_to": (0, 1000), "value": (-1000, 1000), "prtg": (-60, 60), "prtg_o": (-40, 40), "prtg_d": (-40, 40), "pace": (0, 200),
        "sos": (-100, 100), "def_faced": (0, 200), "xefg": (0, 150), "shotmk": (-150, 150), "sdist": (0, 94), "onoff": (-300, 300), "onoff_luck": (-300, 300),
        "rapm": (-100, 100), "rapm_o": (-100, 100), "rapm_d": (-100, 100), "bi": (-100, 100), "height": (60, 96), "weight": (120, 400)}
# samples estimated from minutes shares in box-score seasons (aggregate.py): one can dip below zero for a man
# who made more baskets than his share of the team's. The rate must then show no value (checked), so this only
# warns, with garbage time out and in (the same count with _g)
# sample -> the rate that divides by it (AST/TO is counted assists over counted turnovers; it only borrows n_astd
# to say when it settles)
ESTIMATED = {"n_astd": "ast_pct", "n_orbd": "orb_pct", "n_drbd": "drb_pct", "n_blkd": "blk_pct"}
NO_SETTLE = {"rapm", "rapm_o", "rapm_d", "bi"}          # RAPM shrinks inside its own fit, box impact is its prior
EMPTY_BOX_MAX = 3       # players whose every box line is empty while the plays show them shooting; more is a broken feed
PLAUSIBLE_N = 100       # BOUNDS (what the game allows in practice) apply once the stat's own sample reaches this
# real seasons past a BOUND, counted by hand from two box scores each: turnovers, shots, free throws. A man is let through only
# while the table holds exactly what these counts give, and nobody else is.
#   Justin Newton, St. Francis Brooklyn: the NCAA's 30 games have 69 turnovers, ESPN's 29 of them 68
#   Tom Maayan, Seton Hall: the NCAA's 33 games have 92 turnovers, ESPN's 26 of them 76
COUNTED = {("2011-12", "42230"): {"tov_pct": (69, 43, 26)}, ("2012-13", "61221"): {"tov_pct": (92, 61, 17)}}
# rule changes the drift test would flag, rightly: the season and the stats they moved
RULE_CHANGES = {"2013-14": {"def_faced"},                                                          # hand-checking called: free throws up a tenth, and scoring with them
                "2015-16": {"pace", "def_faced", "sos"},                                          # 30-second shot clock
                "2019-20": {"tpar", "fg3", "c3_fg", "ab3_fg", "fg2", "efg", "ts", "sdist"}}      # the three-point line moved back
COVER = {"box": 0.95, "pbp": 0.85, "court": 0.60}      # share of qualified players with a value, where tracked
DRIFT_FROM = 300                                       # qualified players before the season in progress is held to drift
# ESPN's starters: every team-game of 2025-26 and 2026-27 but two names five. Past seasons are short by up to a quarter (2009-10)
# and WCE Lab says so; the season in progress is held to this once it has the games
STARTERS_MIN, STARTERS_FROM = 0.95, 300
SKIP_DRIFT = {"value"}                                 # a standing that grows through the season, by design


def load(public, rel):
    p = os.path.join(public, "cbb", rel + ".gz")
    if not os.path.exists(p):
        return None
    with gzip.open(p, "rt") as fh:
        return json.load(fh)


def ok(v):
    return v is not None and isinstance(v, (int, float)) and math.isfinite(v)


def qcol(doc, key, which="r"):
    c = (doc["values"].get(key) or {}).get(which)
    if c is None:
        return None
    return [c[i] for i, p in enumerate(doc["players"]) if p[11]]


def counted(season, doc, key):
    """For each qualified player: is he a real season past the bound (COUNTED), with the table still saying so?"""
    out, r = [], (doc["values"].get(key) or {}).get("r")
    for i, p in enumerate(doc["players"]):
        if p[11]:
            c = COUNTED.get((season, str(p[0])), {}).get(key)
            out.append(bool(c and ok(r[i]) and abs(r[i] - 100 * c[0] / (c[1] + 0.475 * c[2] + c[0])) < 0.006))
    return out


def qsample(doc, stat):
    """The stat's own sample for each qualified player (None where the stat names none)."""
    c = doc.get("samples", {}).get(stat.get("sample")) if stat.get("sample") else None
    if c is None:
        return None
    return [c[i] for i, p in enumerate(doc["players"]) if p[11]]


def quart(v):
    v = sorted(v)
    q = statistics.quantiles(v, n=4) if len(v) >= 4 else [v[0], statistics.median(v), v[-1]]
    return q[0], statistics.median(v), q[2]


def tracked(season, stat, idx_row):
    if season < stat["start"]:
        return False
    if stat.get("family") == "court" and not idx_row.get("court", True):
        return False
    if stat.get("family") == "pbp" and idx_row.get("tier") == "box":
        return False
    return True


def check_season(season, doc, ref, reg, idx_row):
    probs, facts = [], {"stats": 0}
    nq = sum(1 for p in doc["players"] if p[11])
    facts["qualified"] = nq
    if not nq:
        return [f"{season}: no qualified players"], facts
    for st in reg["stats"]:
        k = st["key"]
        if k not in doc["values"]:
            if tracked(season, st, idx_row) and season >= "2022-23":
                probs.append(f"{season}: {k} is in the registry but not in the season file")
            continue
        for which in ("r", "a"):
            col = qcol(doc, k, which)
            if col is None:
                continue
            vals = [v for v in col if ok(v)]
            sm = qsample(doc, st)
            facts["stats"] += which == "r"
            # 2. coverage
            if which == "r":
                if not tracked(season, st, idx_row):
                    if vals:
                        probs.append(f"{season}: {k} is not tracked this season but {len(vals)} qualified players have a value")
                    continue
                # of the players the stat could have a value for: those with any of its sample
                base = nq if sm is None else sum(1 for x in sm if ok(x) and x > 0)
                if not base:
                    continue
                share = sum(1 for v, x in zip(col, sm or [1] * len(col)) if ok(v) and (sm is None or (ok(x) and x > 0))) / base
                need = COVER.get(st.get("family"), 0.95)
                if k in ("height", "weight"):
                    need = 0.80
                if k.startswith("rapm") or k in ("rimp_fg", "rimp_rate", "late_efg", "tr_fg"):
                    need = 0.50          # need a minimum sample or a team with clean games
                # on-court splits need enough play with him OFF the floor, which a starter reaches in midwinter, so a
                # low share is right early in a season. audit_shotstats.py gate recounts every one of them, blanks too
                if season == C.CURRENT and k.startswith(("rimp_", "oc_")):
                    need = 0.0
                if share < need:
                    probs.append(f"{season}: {k} has a value for {100 * share:.0f}% of qualified players, under {100 * need:.0f}%")
            if not vals:
                continue
            # 1. bounds: what arithmetic allows, always; what the game allows, on a real sample
            lo, hi = HARD.get(k) or UNIT_BOUNDS.get(st["unit"], (-1e9, 1e9))
            if st["unit"] == "per":
                lo, hi = 0, 1.0
            bad = [v for v in vals if not lo <= v <= hi]
            if bad:
                probs.append(f"{season}: {k} ({which}) has {len(bad)} qualified value(s) outside {lo:g}..{hi:g}, impossible, e.g. {bad[0]}")
                continue
            lo, hi = BOUNDS.get(k) or UNIT_BOUNDS.get(st["unit"], (-1e9, 1e9))
            big = [v for v, x, real in zip(col, sm or [None] * len(col), counted(season, doc, k)) if ok(v) and not real and (sm is None or (ok(x) and x >= PLAUSIBLE_N))]
            bad = [v for v in big if not lo <= v <= hi]
            if bad:
                probs.append(f"{season}: {k} ({which}) has {len(bad)} value(s) on {PLAUSIBLE_N}+ of sample outside {lo:g}..{hi:g}, e.g. {bad[0]}")
            # 3. drift, against the reference season
            if which != "r" or ref is None or k in SKIP_DRIFT or k in RULE_CHANGES.get(season, ()) or len(vals) < 50 or (season == C.CURRENT and nq < DRIFT_FROM):
                continue
            rc = qcol(ref, k)
            rv = [v for v in (rc or []) if ok(v)]
            if len(rv) < 50:
                continue
            q1, m, q3 = quart(vals)
            r1, rm, r3 = quart(rv)
            iqr, riqr = q3 - q1, r3 - r1
            if riqr <= 0:
                continue
            if abs(m - rm) > 0.5 * riqr:
                probs.append(f"{season}: {k} median {m:.4g} vs {rm:.4g} in the reference season, more than half its spread ({riqr:.4g}) away")
            if not 0.2 * riqr <= iqr <= 5 * riqr:
                probs.append(f"{season}: {k} spread {iqr:.4g} vs {riqr:.4g} in the reference season")
    # 4. pools: nobody qualified without a position or a value
    at = {id(p): i for i, p in enumerate(doc["players"])}
    worth = (doc["values"].get("value") or {}).get("r") or []
    rated = {k: (doc["values"].get(k) or {}).get("r") for k in ("prtg", "prtg_o", "prtg_d")}      # None: a table from before the player rating
    pr = rated["prtg"]
    if pr is not None:
        off = [p[1] for p, a, o, d in zip(doc["players"], pr, rated["prtg_o"] or [], rated["prtg_d"] or []) if ok(a) and (not ok(o) or not ok(d) or abs(o + d - a) > 0.051)]
        if off or not rated["prtg_o"] or not rated["prtg_d"]:
            probs.append(f"{season}: {len(off)} player ratings are not their two halves added up, e.g. {off[:1]}")
    for what, gone in (("player rating", [] if pr is None else [p for p in doc["players"] if p[11] and not ok(pr[at[id(p)]])]),
                       ("position", [p for p in doc["players"] if p[11] and not p[3]]),
                       ("Savant value", [p for p in doc["players"] if p[11] and (at[id(p)] >= len(worth) or not ok(worth[at[id(p)]]))])):
        if gone:
            probs.append(f"{season}: {len(gone)} qualified players have no {what}, e.g. {gone[0][1]}")
    # 5. identities, every player
    V, N = doc["values"], doc.get("samples", {})
    n = len(doc["players"])

    def g(key, i, src=V):
        c = (src.get(key) or {}).get("r") if src is V else src.get(key)
        return c[i] if c is not None and i < len(c) else None
    pairs = [("n_fg3a", "n_fga", "3PA above FGA"), ("n_rim", "n_fg", "rim tries above located-zone FGA"), ("n_tr", "n_fga", "transition FGA above FGA"),
             ("n_late", "n_clk", "late-clock FGA above clocked FGA"), ("poss_pbp", "poss", "play-by-play possessions above possessions")]
    for a, b, what in pairs:
        if a in N and b in N:
            off = [i for i in range(n) if ok(N[a][i]) and ok(N[b][i]) and N[a][i] > N[b][i] + 1]
            if b == "n_fga":             # the box's own count against the plays': an empty box line is ESPN's, not ours
                blank = [i for i in off if not doc["players"][i][10] and not N[b][i]]
                if 0 < len(blank) <= EMPTY_BOX_MAX:
                    facts.setdefault("warnings", []).append("ESPN's box line is empty (no minutes, no shots) but its plays have shots: "
                                                            + ", ".join(doc["players"][i][1] for i in blank))
                    off = [i for i in off if i not in blank]
            if off:
                probs.append(f"{season}: {len(off)} players with {what}, e.g. {doc['players'][off[0]][1]}")
    for k, v in N.items():
        if isinstance(v, list):
            neg = [i for i, x in enumerate(v) if ok(x) and x < 0]
            base, sides = (k[:-2], ("rg", "ag")) if k.endswith("_g") else (k, ("r", "a"))      # _g: garbage time in
            if neg and base in ESTIMATED:
                rate = V.get(ESTIMATED[base]) or {}
                shown = [doc["players"][i][1] for i in neg if any(ok((rate.get(c) or [None] * n)[i]) for c in sides)]
                if shown:
                    probs.append(f"{season}: {ESTIMATED[base]} shown on a negative sample ({k}): {', '.join(shown[:3])}")
                facts.setdefault("warnings", []).append(f"sample {k} (an estimate) negative for {len(neg)} players; their rate shows no value")
            elif neg:
                probs.append(f"{season}: sample {k} negative for {len(neg)} players")
    if "astpts70" in V and "astrim70" in V and "ast3_70" in V:
        off = [i for i in range(n) if all(ok(g(x, i)) for x in ("astpts70", "astrim70", "ast3_70")) and g("astpts70", i) + 1e-3 < 2 * g("astrim70", i) + 3 * g("ast3_70", i)]
        if off:
            probs.append(f"{season}: {len(off)} players whose assist points are below what their rim and three assists alone give, e.g. {doc['players'][off[0]][1]}")
    gp = [p[8] for p in doc["players"]]
    gs = [p[9] for p in doc["players"]]
    if any(ok(a) and ok(b) and b > a for a, b in zip(gp, gs)):
        probs.append(f"{season}: a player with more starts than games")
    return probs, facts


def check_teams(season, public):
    probs = []
    tb = load(public, f"teams/{season}.json")
    if not tb:
        return [f"{season}: no teams file"]
    for r in tb["teams"]:
        if (r.get("w") or 0) + (r.get("l") or 0) < 10:
            continue                   # a team new to D1 with a handful of games: its ratings are thin by nature
        for k, lo, hi in (("tempo", 50, 90), ("adjo", 70, 140), ("adjd", 70, 140)):
            v = r.get(k)
            if ok(v) and not lo <= v <= hi:
                probs.append(f"{season}: {r.get('name')} {k} {v} outside {lo}..{hi}")
        if ok(r.get("w")) and ok(r.get("l")) and r["w"] + r["l"] > 45:
            probs.append(f"{season}: {r.get('name')} has {r['w'] + r['l']} D1 games")
    # assist pairs, a sample of team files: every pair two roster men, assists <= points / 2
    for r in tb["teams"][::25]:
        t = load(public, f"t/{season}/{r['id']}.json")
        if not t or not t.get("assists"):
            continue
        nr = len(t["roster"])
        for a, b, n_, pts in t["assists"]:
            if not (0 <= a < nr and 0 <= b < nr) or a == b or not 2 * n_ <= pts <= 3 * n_:
                probs.append(f"{season}: {r.get('name')} assist pair {a}->{b} ({n_}, {pts}) does not add up")
                break
    return probs


def five_named(logs):
    """One team's game logs ({man: rows}) -> (D1 games, games with exactly five starters named)."""
    five = {}
    for rows in logs.values():
        for g in rows:
            if not g[22]:
                five[g[0]] = five.get(g[0], 0) + (1 if g[21] else 0)
    return len(five), sum(1 for n in five.values() if n == 5)


def starters_problem(season, games, whole):
    if games >= STARTERS_FROM and whole < STARTERS_MIN * games:
        return [f"{season}: {games - whole} of {games} team box scores do not name five starters: ESPN's starters are broken, "
                "and a man who starts would be listed off the bench"]
    return []


def check_starters(season, public):
    games = whole = 0
    d = os.path.join(public, "cbb", "t", season)
    for fn in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        t = load(public, f"t/{season}/{fn[:-3]}") if fn.endswith(".gz") else None
        a, b = five_named((t or {}).get("log") or {})
        games, whole = games + a, whole + b
    return starters_problem(season, games, whole) if games else [f"{season}: no game logs to count starters in"]


def check_settle(reg):
    """Every stat but the RAPM trio and box impact says how much sample it needs. A settle.json from before a stat existed
    (the cloud's comes with the cbb-bundles branch) would write the registry without, and the page would call a thin
    sample settled."""
    gone = [st["key"] for st in reg["stats"] if not st.get("k") and st["key"] not in NO_SETTLE]
    return [f"registry: no settle point for {', '.join(gone)} (is settle.json, from the cbb-bundles branch, up to date?)"] if gone else []


def selftest(public):
    """Break a real season file eleven ways in memory; each must be caught, and the untouched file must pass."""
    import copy
    reg, idx = load(public, "registry.json"), load(public, "index.json")
    rows = {x["season"]: x for x in idx["seasons"]}
    s = C.LAST_FINAL
    doc, ref = load(public, f"s/{s}.json"), load(public, f"s/{sorted(x for x in rows if x < s)[-1]}.json")
    clean, _ = check_season(s, doc, ref, reg, rows[s])
    fails = [f"the untouched {s} file fails: {clean[:3]}"] if clean else []

    tried = []

    def broken(what, f):
        tried.append(what)
        d = copy.deepcopy(doc)
        f(d)
        p, _ = check_season(s, d, ref, reg, rows[s])
        if not p:
            fails.append(f"not caught: {what}")
        return p
    scale = lambda k, x: lambda d: d["values"][k].__setitem__("r", [v * x if ok(v) else v for v in d["values"][k]["r"]])  # noqa: E731
    shift = lambda k, x: lambda d: d["values"][k].__setitem__("r", [v + x if ok(v) else v for v in d["values"][k]["r"]])  # noqa: E731
    broken("points per possession x10 (a unit slip)", scale("pts", 10))
    broken("true shooting % +8 for everyone (a formula drift)", shift("ts", 8))
    broken("three-point % emptied (a stat that went missing)", lambda d: d["values"]["fg3"].__setitem__("r", [None] * len(d["players"])))
    broken("rebound % halved for everyone", scale("drb_pct", 0.5))
    broken("one player's free-throw % at 140", lambda d: d["values"]["ft"]["r"].__setitem__(next(i for i, p in enumerate(d["players"]) if p[11]), 140.0))
    first = lambda d: next(i for i, p in enumerate(d["players"]) if p[11])  # noqa: E731
    broken("one qualified player with no position", lambda d: d["players"][first(d)].__setitem__(3, None))
    if "prtg" in doc["values"]:
        broken("one qualified player with no player rating", lambda d: d["values"]["prtg"]["r"].__setitem__(first(d), None))
        broken("player ratings x10 (a unit slip)", scale("prtg", 10))
        broken("an offensive rating that no longer adds up", shift("prtg_o", 0.5))
    broken("one qualified player with no Savant value", lambda d: d["values"]["value"]["r"].__setitem__(first(d), None))

    def under_zero(show):
        def f(d):
            i = next(i for i, p in enumerate(d["players"]) if ok(d["values"]["ast_pct"]["rg"][i]))
            d["samples"]["n_astd_g"][i] = -1
            for c in ("rg", "ag"):
                d["values"]["ast_pct"][c][i] = 12.0 if show else None
        return f
    broken("an assist % shown on a negative estimated sample, garbage time in", under_zero(True))
    d = copy.deepcopy(doc)
    under_zero(False)(d)
    p, _ = check_season(s, d, ref, reg, rows[s])
    if p:
        fails.append(f"a negative estimated sample with no rate shown must only warn: {p[:2]}")
    # an empty box line: a few are ESPN's and only warn, many are a broken feed; with minutes it is a real mismatch
    def shots_without_a_box(many, mins=0):
        def f(d):
            for i in range(many):
                d["players"][i][10], d["samples"]["n_fga"][i], d["samples"]["n_tr"][i], d["players"][i][11] = mins, 0, 5, 0
                d["samples"]["n_fg3a"][i] = 0
        return f
    broken("shots in the plays for more players than a few empty box lines explain", shots_without_a_box(EMPTY_BOX_MAX + 1))
    broken("a player with minutes and more transition shots than shots", shots_without_a_box(1, 12))
    d = copy.deepcopy(doc)
    shots_without_a_box(1)(d)
    p, f = check_season(s, d, ref, reg, rows[s])
    if p or not any("box line is empty" in w for w in f.get("warnings", [])):
        fails.append(f"one empty box line must warn and pass: {p[:2]}")
    # rim protection blank for most players: right in midwinter, a fault in a finished season
    thin = lambda d: d["values"]["rimp_fg"].__setitem__("r", [v if i % 3 == 0 else None for i, v in enumerate(d["values"]["rimp_fg"]["r"])])  # noqa: E731
    broken("rim protection blank for two players in three, in a finished season", thin)
    d = copy.deepcopy(doc)
    thin(d)
    p, _ = check_season(C.CURRENT, d, ref, reg, rows[s])
    if any("rimp_fg has a value" in x for x in p):
        fails.append("rim protection blank for two players in three must pass while the season is in progress")
    log = {str(i): [["g1"] + [0] * 20 + [int(i < 5), 0, 0], ["g2"] + [0] * 20 + [int(i < 4), 0, 0], ["g3"] + [0] * 20 + [0, 1, 0]] for i in range(8)}
    if five_named(log) != (2, 1) or not starters_problem("x", 1000, 940) or starters_problem("x", 1000, 960) or starters_problem("x", 200, 0):
        fails.append("box scores that name no starters must be refused once there are enough of them")
    old = copy.deepcopy(reg)
    next(st for st in old["stats"] if st["key"] == "dunk70")["k"] = None
    if check_settle(reg) or not check_settle(old):
        fails.append("a registry without a stat's settle point must be refused, and the published one pass")
    print("FAIL selftest" if fails else f"OK selftest: {len(tried)} breaks caught, the clean file passes")
    for f in fails:
        print("  " + f)
    return 1 if fails else 0


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("seasons", nargs="*")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--public", default=PUBLIC)
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest(a.public)
    reg, idx = load(a.public, "registry.json"), load(a.public, "index.json")
    if not reg or not idx:
        print("FAIL sanity: no registry or index")
        return 1
    rows = {x["season"]: x for x in idx["seasons"]}
    seasons = a.seasons or list(rows)
    order = sorted(rows)
    probs = check_settle(reg)
    for s in seasons:
        doc = load(a.public, f"s/{s}.json")
        if doc is None:
            probs.append(f"{s}: no season file")
            continue
        # reference: the last finished season; for it (and earlier), the season before it
        prev = [x for x in order if x < s and (rows[x].get("tier") == rows.get(s, {}).get("tier"))]
        refs = C.LAST_FINAL if s > C.LAST_FINAL else (prev[-1] if prev else None)
        ref = load(a.public, f"s/{refs}.json") if refs else None
        p, f = check_season(s, doc, ref, reg, rows.get(s, {}))
        p += check_teams(s, a.public)
        if s == C.CURRENT:
            p += check_starters(s, a.public)
        print(s, "vs", refs, json.dumps(f))
        probs += p
    if probs:
        print(f"FAIL sanity: {len(probs)} problem(s)")
        for x in probs[:400]:
            print("  " + x)
        return 1
    print("OK sanity")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
