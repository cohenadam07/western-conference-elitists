"""
blank_windows.py: a stat whose season window is empty while a shorter window has values (B45).

The season window holds every game the last 10, 25 and 75 do, so a stat with last-10 values and no
season values was lost on the way, never measured that way. It happened all of 2026-27 to
Self-creation: the public mirror's closest-defender bands came without FGA, the engine's selfcr
raised a KeyError on the season window only (the mirror answers season totals, the Mac's copy the
rest), and the run printed "null metrics this run: ['selfcr']" and published. The same missing
column emptied the closest-defender shot split for every player, beside three full ones.

Run after the refresh writes its files (cloud_refresh.py raises an alarm for each line):
    savant(doc, season)   savant-current.json: players' m[key][window]
    ext(doc)              savant-ext/s/<season>.json: keys, players {id: {window: [cell, ...]}}
    panels(doc)           savant-ext/panels/<season>.json: the shot splits' four parts
A stat counts as present in a window once MIN players carry it, so a lone row is not a pattern.
"""
from collections import Counter, defaultdict

MIN = 25
SPLITS = ("drib", "touch", "clock", "def")   # ext_engine's shot splits (ext_config "ss")


def _gaps(counts):
    out = []
    for key, c in sorted(counts.items()):
        if c.get("season"):
            continue
        short = {w: n for w, n in c.items() if w != "season" and n >= MIN}
        if short:
            out.append(f"{key}: no season values while " + ", ".join(f"{w} has {n} players" for w, n in sorted(short.items())))
    return out


def savant(doc, season):
    counts = defaultdict(Counter)
    for p in doc["data"][season]["players"]:
        for key, wins in (p.get("m") or {}).items():
            if not isinstance(wins, dict):
                continue
            for win, cell in wins.items():
                if isinstance(cell, dict) and cell.get("v") is not None:
                    counts[key][win] += 1
    return _gaps(counts)


def ext(doc):
    keys = doc.get("keys") or []
    counts = defaultdict(Counter)
    for wins in (doc.get("players") or {}).values():
        for win, cells in (wins or {}).items():
            for key, cell in zip(keys, cells or []):
                if cell is not None and (not isinstance(cell, list) or (cell and cell[0] is not None)):
                    counts[key][win] += 1
    return _gaps(counts)


def panels(doc):
    c = Counter()
    for pan in (doc.get("players") or {}).values():
        for part in (pan or {}).get("ss") or {}:
            c[part] += 1
    full = max((c[s] for s in SPLITS), default=0)
    if full < MIN:
        return []
    return [f"shot splits: {s} is empty for every player while another split has {full}" for s in SPLITS if not c[s]]


def check(savant_doc, ext_doc, panels_doc, season):
    out = savant(savant_doc, season) if savant_doc else []
    out += ext(ext_doc) if ext_doc else []
    out += panels(panels_doc) if panels_doc else []
    return out
