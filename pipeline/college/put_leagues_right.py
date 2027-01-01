"""
Put the leagues of 2009-10 and 2010-11 right in the files the site already serves (B675, Jan 1 2027). Those seasons' raw
games are on the Mac; a rebuild there gives the same answer, because build.py now reads the leagues from the same place
(confrec.leagues). Nothing a player or team did is touched: only the league, and the two things worked out from it, how
much a league played the rest of D1 (links), the confidence in a man's adjusted numbers (adjconf), and the All-Savant teams of
each league with the honours they give (allsavant/, honours.json, draft_honours in links.json), by build.py's own rules.

    python3 pipeline/college/put_leagues_right.py           write, then run: node tools/savant-cbb/accolades.mjs, awards.mjs, titles.mjs
    python3 pipeline/college/put_leagues_right.py check     nothing written; fails if a file would change

Before it writes, the same sums with the leagues as they were served must give back the served numbers exactly.
"""
import gzip
import json
import os
import sys
from collections import namedtuple

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import allsavant as AS  # noqa: E402
import confidence as CF  # noqa: E402
import confrec as CR  # noqa: E402

CBB = os.path.join(os.environ.get("CBB_PUBLIC") or os.path.join(HERE, "..", "..", "public", "cbb"))
# D1 games the ratings' game table leaves out (ESPN has no usable team box for them), read from that table on the Mac. Until the
# full build of Jan 1 2027 these were worked out backwards, and 2010-11 had UNLV - UC Riverside in place of Hawai'i - Utah: the
# sums came out the same with the old leagues, and with the right ones the WAC was a game high (12.7 for 12.6).
NO_BOX = {"2009-10": {"293440179", "293442492", "300370301", "300372029", "300590016"},
          "2010-11": {"303190253", "303250183", "303552540", "303580062", "310622504"}}
Row = namedtuple("Row", "home away")


class Games(list):
    def itertuples(self):
        return iter(self)


def rd(p):
    with gzip.open(p, "rb") as fh:
        return json.loads(fh.read())


def dump(doc):
    return gzip.compress(json.dumps(doc, separators=(",", ":"), ensure_ascii=False).encode("utf8"), 9, mtime=0)


def links(season, conf):
    g = rd(os.path.join(CBB, "games", f"{season}.json.gz"))
    c = {k: i for i, k in enumerate(g["cols"])}
    rows = Games(Row(r[c["home"]], r[c["away"]]) for r in sorted(g["rows"], key=lambda r: (r[c["date"]], str(r[c["gid"]]))) if not r[c["non_d1"]] and str(r[c["gid"]]) not in NO_BOX[season])
    return CF.links(rows, conf)


def as_served(lk):
    return {str(k): round(v, 1) for k, v in lk.items() if k}


def changed(files):
    """[(path, bytes)] for the files whose contents are not these."""
    out = []
    for p, doc in files:
        raw = dump(doc)
        with open(p, "rb") as fh:
            if gzip.decompress(fh.read()) != gzip.decompress(raw):
                out.append((p, raw))
    return out


def honours(teams):
    """honours.json and the Draft cards' copy of it, with these seasons' teams: {season: allsavant.teams()}."""
    hp, lp = (os.path.join(CBB, f) for f in ("honours.json.gz", "links.json.gz"))
    hon, lnk = rd(hp), rd(lp)
    for s, t in teams.items():
        for e in hon:
            hon[e] = [r for r in hon[e] if r[0] != s]
        for e, key, label in AS.honours(t):
            hon.setdefault(str(e), []).append([s, key, label])
    hon = {e: sorted(r, key=lambda x: x[0]) for e, r in hon.items() if r}
    lnk["draft_honours"] = {d: hon[e] for e, d in lnk["draft"].items() if e in hon}
    return [x for x in changed([(hp, hon), (lp, lnk)]) if json.loads(gzip.decompress(x[1])) != rd(x[0])]


def run(season, table):
    tp, sp = (os.path.join(CBB, d, f"{season}.json.gz") for d in ("teams", "s"))
    T, D = rd(tp), rd(sp)
    i = D["cols"].index("conf")
    was = {t["id"]: t["conf"] for t in T["teams"]}
    right = {t: v["conf"] for t, v in CR.leagues(season, {t: {"conf": c} for t, c in was.items()}).items()}
    if was != right:
        lk = links(season, was)
        if as_served(lk) != D["links"] or [CF.score(p[8], lk.get(p[i], 0.0), table) for p in D["players"]] != D["adjconf"]:
            raise SystemExit(f"{season}: the sums do not give back the served numbers; nothing written")
    lk = links(season, right)
    for t in T["teams"]:
        t["conf"] = right[t["id"]]
    n = 0
    for p in D["players"]:
        c = right.get(p[2], p[i])
        n += c != p[i]
        p[i] = c
    new = [CF.score(p[8], lk.get(p[i], 0.0), table) for p in D["players"]]
    moved = sum(a != b for a, b in zip(new, D["adjconf"]))
    D["links"], D["adjconf"] = as_served(lk), new
    A = AS.teams(D, True)
    out = changed([(tp, T), (sp, D), (os.path.join(CBB, "allsavant", f"{season}.json.gz"), A)])
    print(f"{season}: {sum(was[t] != right[t] for t in was)} teams and {n} players in another league, {moved} confidence scores moved, {len(out)} files")
    return out, A


if __name__ == "__main__":
    with open(CF.TABLE) as fh:
        tbl = json.load(fh)
    todo, teams = [], {}
    for s in NO_BOX:
        files, teams[s] = run(s, tbl)
        todo += files
    todo += honours(teams)
    if sys.argv[1:] == ["check"]:
        sys.exit(bool(todo))
    for p, raw in todo:
        with open(p + ".tmp", "wb") as fh:
            fh.write(raw)
        os.replace(p + ".tmp", p)
