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
dropped id. The kept id is the one the finished seasons hold most of him under.

B227 (Dec 2026): it also happens inside one team's season, and nothing looked. Jae Slack, North Carolina Central
2025-26, was two players, 24 games and 4; in some boxes ESPN lists one man twice, under both ids, with the same
line, and the team's totals counted him twice. same_names() finds one name on one team under two ids, and
season.py refuses a season that holds one same_player.json does not settle: a pair, two men (apart), or not
known (unproven: named in a warning, and left as two).
"""
import json
import os
import re
import sys
import unicodedata
from collections import defaultdict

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


STAT = ("min", "pts", "fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "oreb", "dreb", "ast", "tov", "stl", "blk", "pf")


def one_line(players):
    """One box line a man, in place. Two ids joined into one can leave him two lines in a box: a line beside a
    "did not play" is the line; the same line twice is one line; two different ones are his two parts, added."""
    at, out = {}, []
    for p in players:
        k = (p.get("team"), p.get("eid"))
        q = at.get(k)
        if q is None:
            at[k] = p
            out.append(p)
            continue
        if p.get("dnp"):
            continue
        if q.get("dnp"):
            out[next(i for i, x in enumerate(out) if x is q)] = at[k] = p
            continue
        if any((p.get(s) or 0) != (q.get(s) or 0) for s in STAT):
            print(f"::warning::same_player: {p.get('name')} ({p.get('eid')}) has two different lines in one box: added", file=sys.stderr)
            for s in STAT + ("reb",):
                if s in p or s in q:
                    q[s] = (q.get(s) or 0) + (p.get(s) or 0)
        q["starter"] = bool(q.get("starter") or p.get("starter"))
    players[:] = out


def apply(players, plays):
    """Every box line's and play participant's id as the kept one, in place. Returns how many it changed."""
    n = 0
    for p in players:
        k = canon(p.get("eid"))
        if k != p.get("eid"):
            p["eid"] = k
            n += 1
    if n:
        one_line(players)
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


SUFFIX = re.compile(r"\s+(jr|sr|ii|iii|iv|v)\.?$")


def name_key(name):
    """(the name without accents, punctuation or suffix, the suffix)."""
    sys.path.insert(0, os.path.join(HERE, ".."))
    import accents
    s = unicodedata.normalize("NFC", accents.strip(name or "")).lower().replace(",", " ").strip()
    m = SUFFIX.search(s)
    return re.sub(r"[^a-z0-9]", "", SUFFIX.sub("", s)), m.group(1) if m else ""


def settled(key, path=PATH):
    """The id pairs same_player.json lists under `key` ("apart" or "unproven")."""
    rows = json.load(open(path)).get(key) or []
    for r in rows:
        if len(set(r.get("ids") or [])) != 2 or not (r.get("why") or "").strip():
            raise SystemExit(f"same_player.json: {key}: two ids and a reason each: {r}")
    return {frozenset(r["ids"]) for r in rows}


def same_names(rows, names):
    """One name on one team under two ids, in one season. rows: (gid, team, eid, box line) of every man who played.
    -> (open, watched): the ones nothing settles, and the ones same_player.json lists as unproven.
    Two men, and so not listed: names whose suffixes differ (McGhee III and McGhee IV), and two ids that played in
    the same game with different lines. The same line twice in one game is one man listed twice, or looks it."""
    line, by = {}, defaultdict(set)
    for gid, team, e, v in rows:
        line[(gid, team, str(e))] = tuple(v)
        by[(team, str(e))].add(gid)
    at = defaultdict(lambda: defaultdict(set))
    for team, e in by:
        k, suf = name_key(names.get(e))
        if k:
            at[(team, k)][e].add(suf)
    apart, unproven = settled("apart"), settled("unproven")
    todo, watched = [], []
    for (team, _), men in sorted(at.items()):
        ids = sorted(men)
        for i, a in enumerate(ids):
            for b in ids[i + 1:]:
                sa, sb = next(iter(men[a])), next(iter(men[b]))
                both = by[(team, a)] & by[(team, b)]
                if (sa and sb and sa != sb) or any(line[(g, team, a)] != line[(g, team, b)] for g in both):
                    continue
                if frozenset((a, b)) in apart:
                    continue
                txt = f"{names.get(a)} (team {team}): {a} in {len(by[(team, a)])} games and {b} in {len(by[(team, b)])}"
                (watched if frozenset((a, b)) in unproven else todo).append(txt)
    return todo, watched
