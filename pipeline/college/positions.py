"""
positions.py — Guard, Wing, Forward, Center: ESPN's listing, sorted by height, with three tie-breaks.

ESPN lists nearly every college player only as G, F or C. That says who handles the ball and who doesn't, but its
forwards run from 6'4" wings to seven-footers. Height splits them, and where height alone is wrong too often one more
fact decides:

    listed guard      6'6" or shorter Guard; taller, Guard if he runs the offense, otherwise Wing
    listed forward    6'4" or shorter Guard (ESPN lists a few point guards as forwards)
                      6'5" to 6'7" Wing, but at 6'7" and 230 lb or more Forward
                      6'8" or 6'9" Forward, but at 6'8" and under 215 lb Wing
                      6'10" or 6'11" Forward if he shoots threes or runs the offense, otherwise Center
                      7'0" or taller Center
    listed center     Center, but 6'5" or shorter Guard, and at 6'6" or 6'7" Wing if he runs the offense

Runs the offense: a career assist rate of 18% or more. Shoots threes: 20% or more of his career shots. Both are his
seasons so far, garbage time in, each weighed by its possessions and pulled toward an average player by 300 possessions
(12% and 17.3%), so one hot week doesn't move him. A stat never turns a listed guard of 6'6" or shorter into anything else.

The few finer listings (PG, SG, SF, PF, G-F, F-C) are read as the family they belong to. A player with a listing and no
height gets the listing's own name; one with a height and no listing goes by the height; with neither he has no label
and joins no position pool. A missing weight leaves the height's answer.

position_fixes.json holds the few players corrected by hand, all their seasons: only where two or more published
sources agree with each other and not with the rule. One source is not enough; tested, the rule beat it.

Until Dec 2026 a blend of box score (50%), height (30%) and listing (20%) decided, and it called a third of ESPN's
guards wings, most of them for rebounding (Caleb Holt, 6'5"). How this rule was picked, what it scores against the NBA,
scouts, award lists and draft boards, and what it can't settle: research/cbb-positions/README.md.

    positions.py SEASONS                       writes positions/<season>.json: {player id: [[poss, ast_pct, tpar], label]}
    positions.py gate SEASONS --public DIR     holds what was published to the rule, by a second calculation

The three numbers are his own season's; the next season's run reads them for his career, so every earlier season's
file has to be here (cbb-bundles carries them to the cloud). settle.py, build.py and the bundles read the label.
"""
import gzip
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cbbd_client as CC  # noqa: E402
import config as C  # noqa: E402

OUT = os.path.join(CC.HOME, "positions")
SITE = os.path.join(HERE, "..", "..", "public")
POSITIONS = ["Guard", "Wing", "Forward", "Center"]

GUARD_MAX_HT = 78            # 6'6"
SHORT_F_MAX_HT = 76          # 6'4": a listed forward this short is a guard
SHORT_C_MAX_HT = 77          # 6'5": a listed center this short goes by height
WING_MAX_HT = 79             # 6'7"
FORWARD_MAX_HT = 81          # 6'9"
STRETCH_MAX_HT = 83          # 6'11": the last height at which a shooter is still a Forward
LIGHT_LB, HEAVY_LB = 215, 230
RUNS_OFFENSE, SHOOTS_THREES = 18.0, 20.0         # career assist rate; threes as a share of career shots
PULL, AVG_AST, AVG_THREES = 300.0, 12.0, 17.3
FAMILY = {"PG": "G", "SG": "G", "G": "G", "SF": "F", "PF": "F", "F": "F", "GF": "F", "FG": "F", "FC": "F", "CF": "F", "C": "C"}
with open(os.path.join(HERE, "position_fixes.json"), encoding="utf-8") as _fh:
    FIXES = json.load(_fh)["players"]


def family(listed):
    """G, F or C for whatever ESPN printed, None for a listing that names no position (NA, a blank)."""
    return FAMILY.get("".join(ch for ch in str(listed or "").upper() if ch.isalpha()))


def number(x, lo=60, hi=96):
    """Inches (or pounds), or None. One that is missing in any of its spellings must not compare as tall or heavy."""
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if lo <= v <= hi else None


def career(seasons):
    """[(possessions, assist rate, three-point share)] of his seasons so far -> his career rates, pulled toward average."""
    n = ast = threes = 0.0
    for poss, a, t in seasons:
        n, ast, threes = n + poss, ast + poss * a, threes + poss * t
    return (ast + PULL * AVG_AST) / (n + PULL), (threes + PULL * AVG_THREES) / (n + PULL)


def label(listed, ht, wt=None, ast=AVG_AST, threes=AVG_THREES):
    f, h, w = family(listed), number(ht), number(wt, 120, 400)
    if h is None:
        return {"G": "Guard", "F": "Forward", "C": "Center"}.get(f)
    runs = ast >= RUNS_OFFENSE
    if f == "G":
        return "Guard" if h <= GUARD_MAX_HT or runs else "Wing"
    if f == "C":
        if h > WING_MAX_HT or (h > SHORT_C_MAX_HT and not runs):
            return "Center"
        f = None                             # too short for the listing: by height
    if h <= (SHORT_F_MAX_HT if f == "F" else SHORT_C_MAX_HT):
        return "Guard"
    if h <= WING_MAX_HT:
        return "Forward" if f == "F" and h == WING_MAX_HT and w is not None and w >= HEAVY_LB else "Wing"
    if h <= FORWARD_MAX_HT:
        return "Wing" if f == "F" and h == WING_MAX_HT + 1 and w is not None and w < LIGHT_LB else "Forward"
    return "Forward" if f == "F" and h <= STRETCH_MAX_HT and (threes >= SHOOTS_THREES or runs) else "Center"


def season_rates(season):
    """{player id: [possessions, assist rate, three-point share]}, D1 games, garbage time in."""
    import aggregate as A
    d = A.frame(season)
    d = d[d.non_d1 == 0]
    r = A.rates(A.sumby(d, gt=True, by=d.eid.values))
    ok = lambda x: 0.0 if x != x or x is None else float(x)  # noqa: E731
    return {str(e): [round(ok(p)), round(ok(a), 2), round(ok(t), 2)] for e, p, a, t in zip(r.index, r.poss, r.ast_pct, r.tpar)}


def before(season):
    """{player id: [his earlier seasons' three numbers]}, from the files earlier runs wrote. One missing or from before
    the rule stops the run: without it a senior would be read as a freshman."""
    out = {}
    for s in C.SEASONS:
        if s >= season:
            continue
        path = os.path.join(OUT, f"{s}.json")
        if not os.path.exists(path):
            raise SystemExit(f"{season}: positions need {s}'s file for careers, and it is not here. Run positions.py {s} first.")
        with open(path) as fh:
            old = json.load(fh)
        check_labels(s, (v[1] for v in old.values()))
        for e, (own, _) in old.items():
            if own is not None and not isinstance(own, list):
                raise SystemExit(f"{s}: positions file is from before the career rates. Run positions.py {s}; every season has to change together.")
            if own:
                out.setdefault(e, []).append(own)
    return out


def write(seasons, log=print):
    os.makedirs(OUT, exist_ok=True)
    for season in sorted(seasons):
        with open(os.path.join(CC.HOME, "identity", f"{season}.json")) as fh:
            ident = json.load(fh)
        own, past, new = season_rates(season), before(season), {}
        for e, v in ident.items():
            rates = career(past.get(e, []) + ([own[e]] if e in own else []))
            fix = FIXES.get(e)
            new[e] = [own.get(e), fix["label"] if fix else label(v.get("listed"), v.get("ht"), v.get("wt"), *rates)]
        path = os.path.join(OUT, f"{season}.json")
        old = {}
        if os.path.exists(path):
            with open(path) as fh:
                old = json.load(fh)
        with open(path, "w") as fh:
            json.dump(new, fh, separators=(",", ":"))
        moved = sum(1 for e, v in new.items() if e in old and old[e][1] != v[1])
        none = sum(1 for v in new.values() if v[1] is None)
        log(f"{season}: positions for {len(new)} players ({moved} changed, {none} with no listing and no height, {sum(e in FIXES for e in new)} by hand)")


def check_labels(season, labels):
    """Stops a build that would mix these four labels with the old three (a bundle or a table from before Dec 2026)."""
    odd = sorted({str(x) for x in labels if x is not None} - set(POSITIONS))
    if odd:
        raise SystemExit(f"{season}: positions hold {', '.join(odd)}, not only {', '.join(POSITIONS)}. "
                         f"Run positions.py {season} and rebuild the season; every season has to change together.")


# The gate's own copy of the rule, on purpose not label(): for each family, (shorter than, answer), where an answer that
# depends on more than height is a function of weight, "runs the offense" and "shoots threes".
SECOND = {
    "G": [(79, "Guard"), (99, lambda w, runs, shoots: "Guard" if runs else "Wing")],
    "F": [(77, "Guard"), (79, "Wing"), (80, lambda w, runs, shoots: "Forward" if w and w >= 230 else "Wing"),
          (81, lambda w, runs, shoots: "Wing" if w and w < 215 else "Forward"), (82, "Forward"),
          (84, lambda w, runs, shoots: "Forward" if shoots or runs else "Center"), (99, "Center")],
    "C": [(78, "Guard"), (80, lambda w, runs, shoots: "Wing" if runs else "Center"), (99, "Center")],
}
SHARES = {"Guard": (0.45, 0.65), "Wing": (0.12, 0.27), "Forward": (0.11, 0.24), "Center": (0.06, 0.17)}
CLOSE = 0.05                 # the published rates are rounded: nearer a line than this, either side is right


def second(listed, h, w, ast, threes):
    """Every label the rule allows him, from SECOND."""
    row = next(a for top, a in SECOND[listed] if h < top)
    if isinstance(row, str):
        return {row}
    sides = lambda x, line: {x + d >= line for d in (-CLOSE, CLOSE)}  # noqa: E731
    return {row(w, runs, shoots) for runs in sides(ast, 18) for shoots in sides(threes, 20)}


def published(public, season):
    with gzip.open(os.path.join(public, "cbb", "s", f"{season}.json.gz")) as fh:
        return json.load(fh)


def published_careers(public, upto):
    """{player id: [possessions, assist sum, threes sum]} through a season, from the published tables."""
    tot = {}
    for s in C.SEASONS:
        if s > upto:
            break
        d = published(public, s)
        n, a, t = d["samples"]["poss_g"], d["values"]["ast_pct"], d["values"]["tpar"]
        a, t = a.get("rg") or a["r"], t.get("rg") or t["r"]
        for i, p in enumerate(d["players"]):
            x = tot.setdefault(p[0], [0.0, 0.0, 0.0])
            k = n[i] or 0
            x[0] += k
            x[1] += k * (a[i] or 0)
            x[2] += k * (t[i] or 0)
    return tot


def gate(seasons, public):
    """What was published, against ESPN's listing and the published height, weight and rates, without calling label()
    or reading what write() stored. -> problems"""
    out = []
    for season in seasons:
        d, tot = published(public, season), published_careers(public, season)
        with open(os.path.join(CC.HOME, "identity", f"{season}.json")) as fh:
            ident = json.load(fh)
        c = {k: i for i, k in enumerate(d["cols"])}
        n, count, fixed = 0, dict.fromkeys(POSITIONS, 0), 0
        for p in d["players"]:
            e, pos, h, name = p[c["id"]], p[c["pos"]], p[c["ht"]], p[c["name"]]
            listed = str((ident.get(e) or {}).get("listed") or "")
            if pos not in count:
                if listed in SECOND or h:
                    out.append(f"{season}: {name} is published as {pos}")
                continue
            count[pos] += 1
            n += bool(family(listed) and h)
            fix = FIXES.get(e)
            if fix:
                fixed += 1
                if fix["name"] != name:
                    out.append(f"{season}: position_fixes.json has {fix['name']} under {e}, and that is {name}")
                if pos != fix["label"]:
                    out.append(f"{season}: {name} is published as a {pos}, and position_fixes.json says {fix['label']}")
            elif listed in SECOND and h:
                k, a, t = tot[e]
                want = second(listed, h, p[c["wt"]], (a + 3600) / (k + 300), (t + 5190) / (k + 300))
                if pos not in want:
                    out.append(f"{season}: {name} is listed {listed} at {h:.0f} in and published as a {pos}, not a {' or '.join(sorted(want))}")
        total = len(d["players"])
        if n < 0.9 * total:
            out.append(f"{season}: only {n} of {total} players have an ESPN listing and a height, so the labels could not be checked")
        for k, (lo, hi) in SHARES.items():
            if not lo <= count[k] / max(1, total) <= hi:
                out.append(f"{season}: {k}s are {100 * count[k] / max(1, total):.0f}% of the table, outside {100 * lo:.0f} to {100 * hi:.0f}%")
        print(f"{season}: {n} of {total} labels checked against ESPN's listing, height, weight and career rates, {fixed} by hand; " + ", ".join(f"{k} {v}" for k, v in count.items()))
    return out


if __name__ == "__main__":
    if sys.argv[1:2] == ["gate"]:            # positions.py gate SEASONS --public DIR
        a = sys.argv[2:]
        where = a.pop(a.index("--public") + 1) if "--public" in a else SITE
        bad = gate([x for x in a if x != "--public"], where)
        for x in bad[:40]:
            print("  " + x)
        print(f"FAIL positions: {len(bad)} problem(s), first: {bad[0]}" if bad else "OK positions")
        sys.exit(1 if bad else 0)
    write(sys.argv[1:], log=lambda m: print(str(m), flush=True))
