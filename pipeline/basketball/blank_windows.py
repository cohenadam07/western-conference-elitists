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

B588 (Dec 2026): while Adam's Mac is off, dribbles, touch time and shot clock stop at its last upload and closest
defender goes on (split_days.py). The four then cover different games, so the older three are held to the box scores
through their own last day instead of to closest defender: FEW and SHARE are the same, and a man the box scores give
FEW shots by that day is missed even if he is in no split at all.
"""
from collections import Counter, defaultdict

import split_days as SD

MIN = 25
SPLITS = ("drib", "touch", "clock", "def")   # ext_engine's shot splits (ext_config "ss")
FEW = 5         # at 2.7% unlisted, five attempts in a row with none listed is one in 70 million
SHARE = 0.95
OVER = 1.002    # B588: a split with more shots than the box scores through its day is on another day (79,482 against
                # 79,014 through the day before; 79,890 through its own)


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


def panels(doc, box=None):
    """box: split_days.box_for, every man's box-score shots through the last day of the older splits, or None when
    the four splits cover the same games."""
    if box is not None:
        return _panels_behind(doc, box)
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


def _panels_behind(doc, box):
    """B588: the older splits against the box scores through their day; closest defender, which is newer, against
    both. Every man is looked at, one with no split at all too."""
    players = doc.get("players") or {}
    men, shots, lost, taken = Counter(), Counter(), defaultdict(list), sum(box.values())
    for pid in sorted(set(players) | set(box)):
        ss = (players.get(pid) or {}).get("ss") or {}
        n = {part: SD.total(ss[part]) for part in SPLITS if part in ss}
        for part in SPLITS:
            if part in ss:
                men[part] += 1
                shots[part] += n[part]
                continue
            old = [n[p] for p in SD.OLDER if p in n]
            seen = [box.get(pid, 0)] + (old if part in SD.OLDER else list(n.values()))
            # attempts not written down (a split that is there and empty) count as too many to excuse
            if max(seen) >= FEW or 0 in seen[1:]:
                lost[part].append(pid)
    out = []
    for part in SPLITS:
        if not men[part] or lost[part]:
            out.append(f"shot splits: {part} has {men[part] or 'no'} players and lacks {len(lost[part])} with {FEW}+ shots "
                       f"in the box scores by its last day or in another split (player ids {', '.join(lost[part][:5])})")
        elif shots[part] < SHARE * taken:
            out.append(f"shot splits: {part} has {shots[part]} attempts where the box scores have {taken} by its last day")
        elif part in SD.OLDER and shots[part] > OVER * taken:
            out.append(f"shot splits: {part} has {shots[part]} attempts, more than the {taken} in the box scores by the "
                       "day it is said to stop: that day is wrong")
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


def check(savant_doc, ext_doc, panels_doc, season, shots_doc=None):
    out = savant(savant_doc, season) if savant_doc else []
    out += dead(savant_doc, ext_doc, season)
    out += ext(ext_doc) if ext_doc else []
    out += panels(panels_doc, SD.box_for(savant_doc, season, shots_doc)) if panels_doc else []
    return out
