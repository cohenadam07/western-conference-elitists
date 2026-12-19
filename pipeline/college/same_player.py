"""
same_player.py — one man under two ESPN athlete ids (Dec 2026, B60).

ESPN sometimes gives a transfer a new athlete id. CBB Savant's spine is that id (identity.py), so the man
became two players: two search results, two half careers, no age carried from his earlier season, and his
earlier season out of his comps and his career line. Seen Dec 2026: Jack Riley (Marquette 2023-24 under one
id, Western Illinois 2026-27 under another) and Fawaz "Tacko" Ifaola (Colorado 2025-26, Florida Atlantic
2026-27).

same_player.json lists each pair with the two independent facts that make them one man. normalize.py reads
the dropped id as the kept one in every box line and play; identity.fetch_bio asks ESPN for the dropped id's
record where the kept id has none that season; season.py refuses to write a season that still holds a
dropped id. The kept id is the one the finished seasons hold, so only the seasons built from ESPN's games
change.
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(HERE, "same_player.json")


def pairs(path=PATH):
    if not os.path.exists(path):
        return []
    out = json.load(open(path))["pairs"]
    for p in out:
        if not (p.get("keep") and p.get("drop") and p["keep"] != p["drop"]):
            raise SystemExit(f"same_player.json: a pair needs two different ids: {p}")
        if len([e for e in p.get("evidence") or [] if e.strip()]) < 2:
            raise SystemExit(f"same_player.json: {p.get('name')}: two independent facts, or no pair")
    keeps = {p["keep"] for p in out}
    if keeps & {p["drop"] for p in out}:
        raise SystemExit("same_player.json: an id is both kept and dropped")
    return out


MAP = {p["drop"]: p["keep"] for p in pairs()}
ALSO = {}
for _d, _k in MAP.items():
    ALSO.setdefault(_k, []).append(_d)


def canon(eid):
    """The id a man's rows are kept under."""
    return MAP.get(str(eid), eid) if eid is not None else eid


def also(eid):
    """The dropped ids ESPN also knows the kept id's man by."""
    return ALSO.get(str(eid), [])


def apply(players, plays):
    """Every box line's and play participant's id as the kept one, in place. Returns how many it changed."""
    n = 0
    for p in players:
        k = canon(p.get("eid"))
        if k != p.get("eid"):
            p["eid"] = k
            n += 1
    for pl in plays:
        ath = pl.get("ath") or []
        new = [canon(a) for a in ath]
        if new != ath:
            pl["ath"] = new
            n += 1
    return n


def left(eids):
    """The dropped ids among eids (the season gate: none may remain)."""
    return sorted({str(e) for e in eids} & set(MAP))
