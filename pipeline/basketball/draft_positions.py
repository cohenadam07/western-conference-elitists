"""
draft_positions.py: the position of a first-rounder who has no college season on file.

A college man's position comes from his season (draft_scrape.role_to_pos). A man with no such season
used to be called a Wing whoever he was: Rudy Gobert, LaMelo Ball and 48 more, 42 of them wrongly (B360). He now takes
the position he is LISTED at, and a man no source lists gets none: the page then leaves him out of
"Same position" and says so. Nothing is guessed from height.

    python3 draft_positions.py --br br_positions.json     # rebuild draft_listed_positions.json
    python3 draft_positions.py --write                    # put the positions in public/data.json

Sources, in order:
  1. Basketball Reference's listed position (PG, SG, SF, PF, C) in his first NBA season, the listing
     nearest his draft: position_engine.py's br_positions.json. PG and SG are Guard, SF is Wing, PF
     and C are Big, the same split the page's other men have (Torvik's "Stretch 4" is a Big).
  2. For a man who never played in the NBA: International Savant's position (public/intl/people.json).
"""
import gzip
import json
import os
import sys

from draft_from_cbb import PUBLIC, fold

HERE = os.path.dirname(os.path.abspath(__file__))
LISTED = os.path.join(HERE, "draft_listed_positions.json")
SLOT = {"PG": "Guard", "SG": "Guard", "SF": "Wing", "PF": "Big", "C": "Big"}


def needs(p):
    """Only the scraped classes: the typed ones (2021 on) name every man's position."""
    return p["draft_year"] <= 2020 and p.get("gp") is None


def listed():
    with open(LISTED) as fh:
        return json.load(fh)["players"]


def apply(players):
    """Set the listed position in place. -> [(player, old, new, source)]"""
    pos, out = listed(), []
    for p in players:
        if not needs(p):
            continue
        e = pos.get(p["id"])
        new = e["pos"] if e else None
        if p["pos"] != new:
            out.append((p, p["pos"], new, f"{e['source']}: {e['listed']}, {e['season']}" if e else "no source lists him"))
            p["pos"] = new
    return out


def build(players, br_path):
    rows, out = json.load(open(br_path)), {}
    with gzip.open(os.path.join(PUBLIC, "intl", "people.json.gz"), "rt") as fh:
        intl = json.load(fh)
    c = {k: n for n, k in enumerate(intl["cols"])}
    for p in filter(needs, players):
        mine = [r for r in rows if fold(r["name"]) == fold(p["name"]) and r["pos"] in SLOT and int(r["season"][:4]) >= p["draft_year"]]
        if len({r["br_id"] for r in mine}) == 1:
            r = min(mine, key=lambda r: (r["season"], -r["mp"]))
            out[p["id"]] = dict(pos=SLOT[r["pos"]], listed=r["pos"], season=r["season"], source="Basketball Reference")
            continue
        abroad = [r for r in intl["people"] if fold(r[c["name"]]) == fold(p["name"])]
        if not mine and len(abroad) == 1:
            r = abroad[0]
            out[p["id"]] = dict(pos=r[c["pos"]], listed=r[c["pos"]], season=r[c["season"]], source="International Savant")
    return out


def main(argv):
    path = os.path.join(PUBLIC, "data.json")
    d = json.load(open(path))
    if "--br" in argv:
        out = build(d["players"], argv[argv.index("--br") + 1])
        with open(LISTED, "w") as fh:
            json.dump({"note": "Built by draft_positions.py. Do not type into it.", "players": out}, fh, indent=1)
            fh.write("\n")
    for p, old, new, src in apply(d["players"]):
        print(f"{p['draft_year']}  {p['name']:24} {old} -> {new}   [{src}]")
    if "--write" in argv:
        with open(path, "w") as fh:
            json.dump(d, fh, separators=(",", ":"))


if __name__ == "__main__":
    main(sys.argv[1:])
