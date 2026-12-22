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
A shorter window is compared once MIN players carry it. The season must carry at least as many players as
every shorter window, and each shot split as many as the fullest: measured over 47 archived seasons, both hold
everywhere except 2026-27, where the misses are this bug's (selfcr, the def split, and the mirror's speed and
distance table, 491 players to the Mac's 499).

B211 (Dec 2026): the NBA lists some shots with no touch time or defender distance (2.1% and 2.7% of 2026-27's), so
a man whose only shot of the season is one of them has no such split, and that is not a loss. It turned every
refresh red for one player with one attempt. A man under FEW attempts may lack a split; one at FEW or over may not,
and a split must hold SHARE of the fullest's attempts (the lowest of 14 seasons is 97.3%), which also catches a band
lost for everyone while its players still have the others.
"""
from collections import Counter, defaultdict

MIN = 25
SPLITS = ("drib", "touch", "clock", "def")   # ext_engine's shot splits (ext_config "ss")
FEW = 5         # at 2.7% unlisted, five attempts in a row with none listed is one in 70 million
SHARE = 0.95


def _gaps(counts):
    out = []
    for key, c in sorted(counts.items()):
        n = c.get("season", 0)
        short = {w: m for w, m in c.items() if w != "season" and m >= MIN and m > n}
        if short:
            out.append(f"{key}: {'no' if not n else f'{n} players with'} season values while "
                       + ", ".join(f"{w} has {m} players" for w, m in sorted(short.items())))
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
    c, shots, big = Counter(), Counter(), Counter()
    for pan in (doc.get("players") or {}).values():
        ss = (pan or {}).get("ss") or {}
        if not ss:
            continue
        n = {part: sum(cell[2] or 0 for cell in bands.values()) for part, bands in ss.items() if part in SPLITS}
        most = max(n.values(), default=0)
        for part in SPLITS:
            if part in ss:
                c[part] += 1
                shots[part] += n[part]
            elif not 0 < most < FEW:            # attempts not written down count as too many to excuse
                big[part] += 1
    full, most = max((c[s] for s in SPLITS), default=0), max((shots[s] for s in SPLITS), default=0)
    if full < MIN:
        return []
    out = []
    for s in SPLITS:
        if not c[s] or big[s]:
            out.append(f"shot splits: {s} has {c[s] or 'no'} players while another split has {full}")
        elif shots[s] < SHARE * most:
            out.append(f"shot splits: {s} has {shots[s]} attempts while another split has {most}")
    return out


DEAD = 0.8      # share of a stat's season values that are exactly 0 before the column is taken for an empty one
DEAD_MIN = 100  # players over the stat's own sample floor
RARE = ("tech", "chg75")    # a real zero for most men: technical fouls (up to 76%), charges drawn (68%)


def dead(savant_doc, ext_doc, season):
    """B213: a source's empty column read as zeros. Fouls drawn before 2005-06 and offensive fouls drawn before then
    (1999-00 apart) read 0.0 for everyone, with percentiles. Counted over players past the stat's own sample floor:
    over 31 archived seasons those two are 81% to 100% zeros and no other stat but RARE's is over half."""
    import ext_config as XC
    vals = defaultdict(list)
    for p in savant_doc["data"][season]["players"] if savant_doc else []:
        for key, wins in (p.get("m") or {}).items():
            c = wins.get("season") if isinstance(wins, dict) else None
            if isinstance(c, dict) and c.get("v") is not None:
                vals[key].append((c["v"], c.get("n")))
    for wins in ((ext_doc or {}).get("players") or {}).values():
        for key, c in zip(ext_doc["keys"], (wins or {}).get("season") or []):
            if c and c[0] is not None:
                vals[key].append((c[0], c[1]))
    out = []
    for key, v in sorted(vals.items()):
        floor = (XC.BY_KEY.get(key) or {}).get("thr") or 0
        big = [x for x, n in v if (n or 0) >= floor]
        zero = sum(x == 0 for x in big)
        if key not in RARE and len(big) >= DEAD_MIN and zero >= DEAD * len(big):
            out.append(f"{key}: {zero} of {len(big)} season values are exactly 0: an empty column, not a stat")
    return out


def check(savant_doc, ext_doc, panels_doc, season):
    out = savant(savant_doc, season) if savant_doc else []
    out += dead(savant_doc, ext_doc, season)
    out += ext(ext_doc) if ext_doc else []
    out += panels(panels_doc) if panels_doc else []
    return out
