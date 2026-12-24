"""
positions.py — Guard, Wing, Forward, Center: ESPN's listing, sorted by height.

ESPN lists nearly every college player only as G, F or C. That says who handles the ball and who doesn't, but its
forwards run from 6'4" wings to seven-footers. Height splits them:

    listed guard      6'5" or shorter Guard, taller Wing
    listed forward    6'7" or shorter Wing, 6'8" or 6'9" Forward, 6'10" or taller Center
    listed center     Center

The few finer listings (PG, SG, SF, PF, G-F, F-C) are read as the family they belong to. A player with a listing and no
height gets the listing's own name; one with a height and no listing goes by the height; with neither he has no label
and joins no position pool.

No stat goes in, so a hot rebounding week can't move anybody and nothing has to be carried over from last season. Until
Dec 2026 a blend of box score (50%), height (30%) and listing (20%) decided, and it called a third of ESPN's guards
wings, most of them for rebounding (Caleb Holt, 6'5", 13.8% of available rebounds). The rule was picked over it, over
ESPN's listing alone and over lineup and stat models on four outside tests: research/cbb-positions/README.md.

    positions.py SEASONS                       writes positions/<season>.json: {player id: [None, label]}
    positions.py gate SEASONS --public DIR     holds what was published to the rule, by a second calculation

The None is where the old blend's score was; settle.py, build.py and the bundles read the label beside it.
"""
import gzip
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cbbd_client as CC  # noqa: E402

OUT = os.path.join(CC.HOME, "positions")
SITE = os.path.join(HERE, "..", "..", "public")
POSITIONS = ["Guard", "Wing", "Forward", "Center"]

GUARD_MAX_HT = 77            # 6'5"
WING_MAX_HT = 79             # 6'7"
FORWARD_MAX_HT = 81          # 6'9"
FAMILY = {"PG": "G", "SG": "G", "G": "G", "SF": "F", "PF": "F", "F": "F", "GF": "F", "FG": "F", "FC": "F", "CF": "F", "C": "C"}


def family(listed):
    """G, F or C for whatever ESPN printed, None for a listing that names no position (NA, a blank)."""
    return FAMILY.get("".join(ch for ch in str(listed or "").upper() if ch.isalpha()))


def number(ht):
    """Inches, or None. A height that is missing in any of its spellings must not compare as tall."""
    try:
        h = float(ht)
    except (TypeError, ValueError):
        return None
    return h if 60 <= h <= 96 else None


def label(listed, ht):
    f, h = family(listed), number(ht)
    if f == "C":
        return "Center"
    if h is None:
        return {"G": "Guard", "F": "Forward"}.get(f)
    if f != "F" and h <= GUARD_MAX_HT:
        return "Guard"
    if f == "G" or h <= WING_MAX_HT:
        return "Wing"
    return "Forward" if h <= FORWARD_MAX_HT else "Center"


def write(seasons, log=print):
    os.makedirs(OUT, exist_ok=True)
    for season in seasons:
        with open(os.path.join(CC.HOME, "identity", f"{season}.json")) as fh:
            ident = json.load(fh)
        new = {e: [None, label(v.get("listed"), v.get("ht"))] for e, v in ident.items()}
        path = os.path.join(OUT, f"{season}.json")
        old = {}
        if os.path.exists(path):
            with open(path) as fh:
                old = json.load(fh)
        with open(path, "w") as fh:
            json.dump(new, fh, separators=(",", ":"))
        moved = sum(1 for e, v in new.items() if e in old and old[e][1] != v[1])
        none = sum(1 for v in new.values() if v[1] is None)
        log(f"{season}: positions for {len(new)} players ({moved} changed, {none} with no listing and no height)")


def check_labels(season, labels):
    """Stops a build that would mix these four labels with the old three (a bundle or a table from before Dec 2026)."""
    odd = sorted({str(x) for x in labels if x is not None} - set(POSITIONS))
    if odd:
        raise SystemExit(f"{season}: positions hold {', '.join(odd)}, not only {', '.join(POSITIONS)}. "
                         f"Run positions.py {season} and rebuild the season; every season has to change together.")


# What each family's label must be at each height, written out: the gate's own copy of the rule, on purpose not label().
SECOND = {"G": lambda h: "Guard" if h < 78 else "Wing",
          "F": lambda h: "Wing" if h < 80 else "Forward" if h < 82 else "Center",
          "C": lambda h: "Center"}
SHARES = {"Guard": (0.35, 0.60), "Wing": (0.15, 0.35), "Forward": (0.08, 0.25), "Center": (0.06, 0.22)}


def gate(seasons, public):
    """What was published, against ESPN's listing and the published height, without calling label(). -> problems"""
    out = []
    for season in seasons:
        with gzip.open(os.path.join(public, "cbb", "s", f"{season}.json.gz")) as fh:
            d = json.load(fh)
        with open(os.path.join(CC.HOME, "identity", f"{season}.json")) as fh:
            ident = json.load(fh)
        c = {k: i for i, k in enumerate(d["cols"])}
        n, count = 0, dict.fromkeys(POSITIONS, 0)
        for p in d["players"]:
            pos, h = p[c["pos"]], p[c["ht"]]
            listed = str((ident.get(p[c["id"]]) or {}).get("listed") or "")
            if pos not in count:
                if listed in SECOND or h:
                    out.append(f"{season}: {p[c['name']]} is published as {pos}")
                continue
            count[pos] += 1
            n += bool(family(listed) and h)
            if listed in SECOND and h:
                want = SECOND[listed](h)
                if pos != want:
                    out.append(f"{season}: {p[c['name']]} is listed {listed} at {h:.0f} in and published as a {pos}, not a {want}")
        total = len(d["players"])
        if n < 0.9 * total:
            out.append(f"{season}: only {n} of {total} players have an ESPN listing and a height, so the labels could not be checked")
        for k, (lo, hi) in SHARES.items():
            if not lo <= count[k] / max(1, total) <= hi:
                out.append(f"{season}: {k}s are {100 * count[k] / max(1, total):.0f}% of the table, outside {100 * lo:.0f} to {100 * hi:.0f}%")
        print(f"{season}: {n} of {total} labels checked against ESPN's listing and height; " + ", ".join(f"{k} {v}" for k, v in count.items()))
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
