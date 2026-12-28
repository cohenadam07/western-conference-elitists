"""
draft_from_cbb.py: NBA Draft Savant's college numbers, checked against our own games.

    python3 draft_from_cbb.py                       # print what the gates change: old, new, source
    python3 draft_from_cbb.py --write               # and write it to public/data.json
    python3 draft_from_cbb.py --only school,twop    # one or more of the gates below

The 2021-2026 classes were typed in by hand (draft_config.py) and 2010-2020 were scraped
(draft_backfill.py). Both let wrong numbers through: another man's season, a 2-point % that cannot
go with the eFG on the same card, a per-game figure typed in as a percent. These gates hold every
card against public/cbb (College Basketball Savant's files: every game log since 2009-10, but for
2011-12 and 2012-13, which it does not hold). A number that fails is replaced by ours. A number that
passes is left alone, and so is a man our files do not hold. draft_data.build_players() runs them on
every build, so a wrong number typed in later is caught too.

    school  the card's games and points are not his at the school the card names: the whole season
            is another man's. Refilled from ours; what we do not hold is left empty.
    empty   a card with no shooting, usage or rebounding rate at all, though our games hold his season: ours fill
            what is missing, and his games count. Never a number the card already has (B528).
    twop    eFG, 3-point %, 3-point rate and 2-point % must agree (three of them give the fourth).
    ator    assists over turnovers must match his games.
    rates   assist, steal, block and rim-finishing rates far from ours.
    bpm     BPM must be its offensive half plus its defensive half. About 70 typed cards held
            DraftBallr's "BPM+" column, which is another stat, in place of BPM, some in all three rows
            (B480). draft_bpm.json holds the three as printed on his DraftBallr page (Barttorvik's
            numbers) for every college man of every class, the scraped ones too, so all are one column
            of one source. A new man goes in that file; three that do not add up and are not in it are
            emptied.
    sos     schedule strength: CBB Savant's rank of the school, one number per school.

The replacement is CBB Savant's own figure over all his minutes against Division I teams (its "rg"
side), because that is what the cards already hold: on the 392 men found in both, the typical gap is
0.00 for TS, eFG, FT%, 3P% and 2P%, 0.02 to 0.04 for steal % and 0.01 for block %, 0.1 for assist %
and 0.3 for rim finishing (Dec 22 2026). Turnover % is NOT the same stat (2.3 above ours in the
scraped classes, 2.2 below in the typed ones) and is never touched here.
"""
import gzip
import json
import os
import re
import sys
import unicodedata

PUBLIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "public")
GATES = ("school", "empty", "twop", "ator", "rates", "bpm", "sos")
SOS_FROM = 2026              # the first class with a schedule rank
TYPED_FROM = 2021            # the hand-typed classes; before them the rates are Barttorvik's own

BPM_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "draft_bpm.json")
BPM_OFF = 0.15               # the page cuts each of the three to one decimal, so they can miss by 0.1

# The names one school goes by on the cards, on Barttorvik and in CBB Savant
ALIASES = {"unc": "north carolina", "connecticut": "uconn", "pitt": "pittsburgh", "mississippi": "ole miss",
           "miami fl": "miami", "miami (fl)": "miami", "n.c. state": "nc state", "southern california": "usc",
           "loyola (md)": "loyola maryland", "loyola md": "loyola maryland"}

# A card the season gate flags but a script should not rewrite: his written take is about those games.
HELD = {"hopkins": "the card says 3 games in 2025-26, our games say 37: his written take rests on the 3, so a person has to redo it"}


def fold(s):
    s = unicodedata.normalize("NFKD", (s or "").replace("đ", "d").replace("&amp;", "&")).encode("ascii", "ignore").decode()
    s = re.sub(r"\b(jr|sr|ii|iii|iv)\b\.?", "", s.lower())
    return re.sub(r"[^a-z]", "", s)


def school(s):
    s = (s or "").replace("&amp;", "&").strip().lower()
    s = ALIASES.get(s, s)
    s = re.sub(r"\buniversity\b", "", s)
    return fold(re.sub(r"\bstate\b", "st", re.sub(r"\bsaint\b", "st", s)))


class Games:
    """public/cbb, read once per file."""

    def __init__(self, public=PUBLIC):
        self.public, self._f = public, {}
        self.seasons = {s["season"] for s in self.read("index")["seasons"]}

    def read(self, rel):
        if rel not in self._f:
            with gzip.open(os.path.join(self.public, "cbb", rel + ".json.gz"), "rt") as fh:
                self._f[rel] = json.load(fh)
        return self._f[rel]

    def teams(self, season):
        return self.read(f"teams/{season}")["teams"]

    def team(self, name, season):
        """The one D1 school of that name, or None. "Texas" is never "North Texas"."""
        want = school(name)
        hit = [t for t in self.teams(season) if want and school(t["name"]) == want]
        if not hit:   # a card that gives the full name: "Morehead State Eagles"
            hit = [t for t in self.teams(season) if want and school(t.get("full")) == want]
        return hit[0] if len(hit) == 1 else None

    def find(self, p):
        """(season, his index in that season's file) at the school his card names, or None."""
        season = f"{p['draft_year'] - 1}-{p['draft_year'] % 100:02d}"
        if season not in self.seasons or not p.get("college"):
            return None
        t = self.team(p["college"], season)
        if not t:
            return None
        hit = [i for i, x in enumerate(self.read(f"s/{season}")["players"]) if x[2] == t["id"] and fold(x[1]) == fold(p["name"])]
        return (season, hit[0]) if len(hit) == 1 else None

    def rate(self, season, i, key):
        """His rate over every minute against D1 teams (raw, garbage time in), as the cards count it."""
        v = (self.read(f"s/{season}")["values"].get(key) or {}).get("rg")
        return v[i] if v else None

    def sums(self, season, i):
        """His season added up from his games, every opponent included."""
        pid, _, team = self.read(f"s/{season}")["players"][i][:3]
        doc = self.read(f"t/{season}/{team}")
        ix = next(n for n, r in enumerate(doc["roster"]) if r[0] == pid)
        rows = [r for r in doc["log"][str(ix)] if r[7] is None or r[7] > 0]
        s = {k: sum(r[c] or 0 for r in rows) for k, c in
             dict(pts=8, fgm=9, fga=10, m3=11, a3=12, ftm=13, fta=14, reb=15, ast=16, tov=17).items()}
        s["g"] = len(rows)
        return s

    def sos_rank(self, name, season):
        """CBB Savant's schedule rank: 1 = the toughest set of opponents in D1. Equal figures share a rank."""
        t = self.team(name, season)
        if not t or t.get("sos") is None:
            return None
        return 1 + sum(1 for x in self.teams(season) if x.get("sos") is not None and x["sos"] > t["sos"])


def _v(p, k):
    return (p["m"].get(k) or {}).get("v")


def _pct(a, b, d=2):
    return round(100 * a / b, d) if b else None


def _same_season(p, s):
    """The card and our games are the same season: its points per game and its games are ours."""
    ppg = (p.get("line") or {}).get("ppg")
    return (ppg is None or abs(ppg - s["pts"] / s["g"]) <= 0.3) and (p.get("gp") is None or abs(p["gp"] - s["g"]) <= 2)


def implied_twop(efg, tp3, tp3r):
    """2-point % from the other three: eFG = 1.5 x 3P% x (3-point rate) + 2P% x (the rest)."""
    r = tp3r / 100
    return (efg - 1.5 * tp3 * r) / (1 - r)


RATES = dict(ts="ts", efg="efg", ft="ft", tp3="fg3", twop="fg2", tp3r="tpar", ftr="ftr", usg="usg", ast="ast_pct",
             oreb="orb_pct", dreb="drb_pct", stl="stl_pct", blk="blk_pct")      # the card's name for it: ours


def _ours(p, k, c, hit, G, put):
    v = G.rate(*hit, c)
    put(k, None if v is None else round(v / 100, 4) if k == "ts" else round(v, 1), G.sums(*hit)["g"], f"public/cbb/s/{hit[0]} {c}")


def _empty(p, hit, G, put):
    s = G.sums(*hit)
    if p["id"] in HELD or not _same_season(p, s):
        return
    if p.get("gp") is None:
        put("gp", s["g"], None, f"public/cbb/t/{hit[0]} game logs", "top")
    if any(_v(p, k) is not None for k in ("ts", "efg", "usg", "dreb")):
        return
    for k, c in RATES.items():
        if _v(p, k) is None:
            _ours(p, k, c, hit, G, put)
    if (p.get("line") or {}).get("ppg") is None:
        g = s["g"]
        put("line", dict(ppg=round(s["pts"] / g, 4), rpg=round(s["reb"] / g, 4), apg=round(s["ast"] / g, 4), tpg=None), None,
            f"public/cbb/t/{hit[0]} game logs", "top")


def _school(p, hit, G, put):
    season, i = hit
    s = G.sums(season, i)
    ppg = (p.get("line") or {}).get("ppg")
    # The two sources never differ by more than 1.0 points or 3 games on a man who is himself.
    if not ((ppg is not None and abs(ppg - s["pts"] / s["g"]) > 1.0) or (p.get("gp") is not None and abs(p["gp"] - s["g"]) > 3)):
        return
    if p["id"] in HELD:
        put(None, None, None, HELD[p["id"]])
        return
    g, src, cs = s["g"], f"public/cbb/t/{season} game logs", f"public/cbb/s/{season}"
    row = G.read(f"s/{season}")["players"][i]
    for k, c in RATES.items():
        _ours(p, k, c, hit, G, put)
    # Not ours to fill: Torvik's own models, shot spots we do not have that far back, and its turnover
    # rate, which is not our turnover rate (see SOURCE_BREAKS in draft-savant.html).
    for k in ("ortg", "bpm", "obpm", "dbpm", "rimfg", "midfg", "tov", "ator"):
        put(k, None, None, "not held for him")
    put("gp", g, None, src, "top")
    put("line", dict(ppg=round(s["pts"] / g, 4), rpg=round(s["reb"] / g, 4), apg=round(s["ast"] / g, 4), tpg=None), None, src, "top")
    put("pos", row[3], None, cs, "top")
    put("archetype", None, None, "Torvik's role label was the other man's", "top")


def _twop(p, hit, G, put):
    s = G.sums(*hit)
    tw, efg = _v(p, "twop"), _v(p, "efg")
    if tw is None or efg is None or not _same_season(p, s):
        return
    tp3 = _v(p, "tp3") if _v(p, "tp3") is not None else _pct(s["m3"], s["a3"])
    rate = _v(p, "tp3r") if _v(p, "tp3r") is not None else _pct(s["a3"], s["fga"])
    # Rounding, and a game more or less in one source, never move this by 0.5.
    if tp3 is None or abs(tw - implied_twop(efg, tp3, rate)) <= 0.5:
        return
    put("twop", round(G.rate(*hit, "fg2"), 1), None, f"public/cbb/s/{hit[0]} fg2")


def _ator(p, hit, G, put):
    v, o = _v(p, "ator"), G.rate(*hit, "ast_to")
    if v is None or o is None or not _same_season(p, G.sums(*hit)):
        return
    # The typed ratios run 0.06 above ours on the median man, and within 0.17 of that on the men who are right.
    if abs(v - o - 0.06) > 0.17:
        put("ator", round(o, 2), None, f"public/cbb/s/{hit[0]} ast_to")


def _rates(p, hit, G, put):
    if p["draft_year"] < TYPED_FROM or not _same_season(p, G.sums(*hit)):
        return
    for k, c in dict(ast="ast_pct", stl="stl_pct", blk="blk_pct").items():
        v, o = _v(p, k), G.rate(*hit, c)
        # The men who are right are inside 20%: what is outside is mostly a per-game figure typed in as a percent.
        if v is not None and o is not None and abs(v - o) > 0.5 and abs(v - o) > 0.2 * o:
            put(k, round(o, 1), None, f"public/cbb/s/{hit[0]} {c}")
    v, o = _v(p, "rimfg"), G.rate(*hit, "rim_fg")
    # 120 men: the typical gap is 0.6 points and the widest of the rest is 5.9.
    if v is not None and o is not None and abs(v - o) > 10:
        put("rimfg", round(o, 1), None, f"public/cbb/s/{hit[0]} rim_fg")


def _bpm(p, read, put):
    if p["id"] in read:
        for k, v in zip(("bpm", "obpm", "dbpm"), read[p["id"]]):
            put(k, v, p.get("gp"), "his DraftBallr page (draft_bpm.json)")
        put("bpm_torvik", None, None, "the BPM on the card is Barttorvik's now", "top")
    b, o, d = (_v(p, k) for k in ("bpm", "obpm", "dbpm"))
    if (b, o, d) != (None, None, None) and (None in (b, o, d) or abs(b - o - d) > BPM_OFF):
        for k in ("bpm", "obpm", "dbpm"):
            put(k, None, None, f"BPM {b} is not {o} plus {d}: read his page and add him to draft_bpm.json")


def correct(players, public=PUBLIC, only=GATES):
    """Run the gates on data.json's players in place. -> [(player, key, old, new, source)]"""
    G, out = Games(public), []
    with open(BPM_FILE) as fh:
        read = json.load(fh)["players"]
    for p in players:
        def put(k, v, n, src, where="m"):
            if k is None:
                out.append((p, "season", None, None, "NOT FIXED: " + src))
                return
            old = p.get(k) if where == "top" else _v(p, k)
            if old == v:
                return
            if where == "top":
                p[k] = v
            else:
                p["m"][k] = {"v": v, "n": None if v is None else (n or (p["m"].get(k) or {}).get("n"))}
            out.append((p, k, old, v, src))
        hit = G.find(p)
        if hit:
            for name, gate in (("school", _school), ("empty", _empty), ("twop", _twop), ("ator", _ator), ("rates", _rates)):
                if name in only:
                    gate(p, hit, G, put)
        if "bpm" in only:
            _bpm(p, read, put)
        if "sos" in only and p["draft_year"] >= SOS_FROM:
            season = f"{p['draft_year'] - 1}-{p['draft_year'] % 100:02d}"
            r = G.sos_rank(p["college"], season) if season in G.seasons else None      # none for a man who played elsewhere
            put("sos", r, None, f"public/cbb/teams/{season} sos, ranked")
            put("sos_asof", f"{season} season" if r else None, None, "the season the rank is for", "top")
    # A man whose row was another man's also carries that man's conference: his teammates' card has the right one.
    for p in {id(c[0]): c[0] for c in out if c[1] == "archetype"}.values():
        mates = {q["conference"] for q in players if q is not p and q["draft_year"] == p["draft_year"] and q["college"] == p["college"]
                 and q["conference"] and not any(c[0] is q and c[1] == "archetype" for c in out)}
        new = mates.pop() if len(mates) == 1 else None
        out.append((p, "conference", p["conference"], new, "the same school's other card that year"))
        p["conference"] = new
    return out


def main(argv):
    only = argv[argv.index("--only") + 1].split(",") if "--only" in argv else GATES
    assert set(only) <= set(GATES), f"the gates are {', '.join(GATES)}"
    path = os.path.join(PUBLIC, "data.json")
    with open(path) as fh:
        d = json.load(fh)
    rows = correct(d["players"], only=only)
    for p, k, old, new, src in rows:
        print(f"{p['draft_year']}  {p['name']:24} {p['college']:16} {k:11} {old} -> {new}   [{src}]")
    print(f"{len(rows)} changes to {len({c[0]['id'] for c in rows})} men")
    if "--write" in argv:
        with open(path, "w") as fh:
            json.dump(d, fh, separators=(",", ":"))
        print("wrote", os.path.normpath(path))


if __name__ == "__main__":
    main(sys.argv[1:])
