"""
events.py: each team's conference tournament, NIT, CBI, CIT and the others, in wins, losses and whether it won the event.

The last game played was once taken for the final (B676, Jan 1 2027): that crowned the winner of the NIT's 2021 third-place
game, champions for the tournaments called off in March 2020, and, with leagues mislabeled in 2009-10 and 2010-11
(confrec.leagues), one team for two tournaments. Now a third-place game never decides an event, and an event needs its
final: a game ESPN calls one, or a full bracket (every team but one knocked out).

Every finished season since 2009-10 is worked out here from the repo's own games (seed/postseason.json.gz), on the Mac and
in the cloud. The cloud's nightly build takes each finished season from a stored bundle, and its first run after the fix
brought the old champions back with them (B686, the same day): build.main() now puts every bundle right (put_on), and
cloud_cbcs.refresh() publishes nothing that differs from what is worked out here (wrong). tools/savant-cbb/finishes_check.py
compares what is served with finishes.py, which walks each bracket back from its final: different code.

    python3 pipeline/college/coaching/events.py          put the served coach files right (public/cbcs/c)
    python3 pipeline/college/coaching/events.py check    nothing written; fails if a file would change
"""
import glob
import gzip
import json
import os
import re
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
SEED = os.path.join(HERE, "..", "seed", "postseason.json.gz")
OTHER = re.compile(r"\bNIT\b|CBI|\bCIT\b|CROWN|BASKETBALL CLASSIC|VEGAS 16|COLLEGEINSIDER", re.I)
CONF_TOURNEY = re.compile(r"TOURNAMENT|CHAMPIONSHIP|\bCHAMP\b|\bTR\b|PLAYOFFS", re.I)
SIDE = re.compile(r"THIRD|\b3RD[ -]PLACE|CONSOLATION", re.I)
EARLY = re.compile(r"SEMI|QUARTER|ROUND|\bR\d", re.I)
FINAL = re.compile(r"\bFINALS?\b|CHAMPIONSHIP|TITLE GAME", re.I)
NAMES = (("CROWN", "College Basketball Crown"), ("CBI", "CBI"), ("CIT", "CIT"), ("COLLEGEINSIDER", "CIT"),
         ("BASKETBALL CLASSIC", "The Basketball Classic"), ("VEGAS 16", "Vegas 16"), ("NIT", "NIT"))


def event(note):
    return next((v for k, v in NAMES if re.search(r"\b" + k + r"\b", note.upper())), None)


def last_part(note):
    """ "BIG SOUTH MEN'S CHAMPIONSHIP - SEMIFINALS AT CONWAY SC" -> "SEMIFINALS AT CONWAY SC" """
    return re.split(r"\s-\s", note)[-1]


def champion(games):
    """The team that won the event, or None: [(date, gid, home, away, home points, away points, note)]."""
    main = sorted((g for g in games if not SIDE.search(g[6])), key=lambda g: (g[0], int(g[1])))
    if not main:
        return None
    _, _, h, a, hs, as_, note = main[-1]
    full = len(main) >= 3 and len(main) == len({t for g in main for t in g[2:4]}) - 1
    what = last_part(note)
    if not (full or "CHAMPIONSHIP SERIES" in note.upper() or (FINAL.search(what) and not EARLY.search(what))):      # the CBI's final was best of three
        return None
    return h if hs > as_ else a


def others(rows, conf):
    """{team: [{event, conf, w, l, champion}]}. rows: [gid, date, home, away, home points, away points, season type, .., note];
    conf: {team: its league that season}."""
    by = defaultdict(list)
    for r in rows:
        gid, date, h, a, hs, as_, stype, note = str(r[0]), r[1], r[2], r[3], r[4], r[5], r[6], r[8] or ""
        if "PRESEASON" in note.upper():
            continue
        if stype == 3 and OTHER.search(note) and event(note):
            by[event(note), None].append((date, gid, h, a, hs, as_, note))
        elif stype == 2 and date[5:] >= "02-20" and date[5:7] < "05" and CONF_TOURNEY.search(note) and conf.get(h) and conf.get(h) == conf.get(a):
            by["Conference tournament", str(conf[h])].append((date, gid, h, a, hs, as_, note))
    out = defaultdict(list)
    for (ev, c), games in sorted(by.items(), key=lambda x: (x[0][1] is not None, x[1][0])):
        w, lo, top = Counter(), Counter(), champion(games)
        for _, _, h, a, hs, as_, _ in games:
            w[h if hs > as_ else a] += 1
            lo[a if hs > as_ else h] += 1
        for t in sorted(set(w) | set(lo)):
            out[t].append(dict(event=ev, conf=c, w=w[t], l=lo[t], champion=t == top))
    return dict(out)


def rd(p):
    with gzip.open(p, "rb") as fh:
        return json.loads(fh.read())


def finished(teams_dir=os.path.join(REPO, "public", "cbb", "teams")):
    """{season: others()} for every season in the repo's own list of games."""
    out = {}
    for s, rows in rd(SEED).items():
        p = os.path.join(teams_dir, f"{s}.json.gz")
        if os.path.exists(p):
            out[s] = others(rows, {t["id"]: t["conf"] for t in rd(p)["teams"]})
    return out


def same(a, b):
    return sorted(map(str, a or [])) == sorted(map(str, b or []))


def put_on(b, now):
    """A season's bundle with its coaches' events as finished() has them, in place; a season it lacks stays as it is."""
    if b["season"] in now:
        for (team, _), c in b["cts"].items():
            if c.get("tournament") is not None:
                c["tournament"]["other"] = now[b["season"]].get(str(team)) or []
    return b


def wrong(coaches, now):
    """[(path, coach file, [(his season, its events as they should be)])] for the coach files in a folder that differ."""
    out = []
    for p in sorted(glob.glob(os.path.join(coaches, "*.json.gz"))):
        d = rd(p)
        fix = [(s, now[s["season"]].get(str(s["team"])) or []) for s in d.get("seasons") or []
               if s.get("tournament") is not None and s.get("season") in now]
        fix = [(s, new) for s, new in fix if not same(s["tournament"].get("other"), new)]
        if fix:
            out.append((p, d, fix))
    return out


def main(argv):
    files = wrong(os.path.join(REPO, "public", "cbcs", "c"), finished())
    for p, d, fix in files:
        for s, new in fix:
            if "-v" in argv:
                print(s["season"], d.get("name"), s["team"], s["tournament"].get("other"), "->", new)
            s["tournament"]["other"] = new
        if "check" not in argv:
            with open(p, "wb") as fh:
                fh.write(gzip.compress(json.dumps(d, separators=(",", ":"), ensure_ascii=False).encode(), 6, mtime=0))
    print(f"events: {sum(len(f) for _, _, f in files)} team-seasons in {len(files)} coach files " + ("differ" if "check" in argv else "put right"))
    return "check" in argv and bool(files)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
