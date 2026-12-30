"""
ext_files.py — where the October 2026 additions live on the site, and how they are written.

The archive (public/savant-data.json) is near GitHub's 100 MB limit, so the ~140 new card stats
and the panels ship beside it in public/savant-ext/, fetched only for what a reader opens:

  savant-ext/s/<season>.json       every player's values for the new stats, that season
                                   {"schema", "season", "generated", "through", "keys",
                                    "windows", "players": {pid: {window: [[value, sample]|null,
                                    ...one per key]}}}. Finished seasons carry the full season
                                   only; the season in progress all four windows.
  savant-ext/panels/<season>.json  every player's panels that season (shot menu, shot splits,
                                   touches, defensive play types, passing network, clutch,
                                   splits, on/off four factors, turnover mix, Handle Score, Dunk
                                   Score, position estimate, and the offense play types' extra
                                   columns): {"schema", "season", "players": {pid: {panel: ...}}}
  savant-ext/shots-through.json    while the Mac's upload is behind: every man's box-score shots
                                   through its last day, which the shot splits are held to (split_days.py)
  savant-ext/p/<pid>.json          one player's finished seasons, for his career chart and
                                   career highs: {"schema", "id", "keys", "seasons": {season:
                                   [[value, league pct, position pct]|null, ...]}}
  savant-ext/index.json            the finished seasons built, when, from which seed (build_ext.py)
  savant-ext/live.json             the season in progress: through when, built when (cloud_publish.py)

Percentiles in p/ are the page's: midrank among that season's qualified players with a value,
flipped for lower-is-better stats, rounded and held to 1..99; position pools use the page's
position corrections. The page and the connector rank the season files themselves.
"""
import bisect
import datetime as dt
import json
import math
import os
import re

import ext_config as XC

SCHEMA = 1
KEYS = XC.KEYS
PANELS = list(XC.EXT_PANELS) + ["ptx"]
NIS = "nis"          # a flag, not a panel: in none of the NBA's Synergy tables that season (synergy_ids.not_in_synergy)
PANELS = list(PANELS) + [NIS]
LOWER = {m["key"]: bool(m["lower"]) for m in XC.EXT_METRICS}
POS_FIX_ID = {}     # = POS_FIX_ID in basketball-savant.html


def _clean(v):
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
        return None
    return v


def split(players):
    """Take the new stats and panels off the season's player dicts (in place) and return them:
    ({pid: {window: {key: {"v","n"}}}}, {pid: {panel: data}}). What stays behind is exactly
    what savant-current.json carried before the additions."""
    vals, panels = {}, {}
    keyset = set(KEYS)
    for p in players:
        m = p.get("m") or {}
        mine = {k: m.pop(k) for k in [k for k in m if k in keyset]}
        if mine:
            vals[p["id"]] = mine
        pan = {k: p.pop(k) for k in PANELS if k in p}
        if pan:
            panels[p["id"]] = pan
    return vals, panels


def _row(cells):
    """{key: {"v","n"[, "note"]}} for one window -> [[v, n] | [v, n, note] | None, ...] aligned to
    KEYS, or None if empty. A note travels as a third element, even with no value (mhunt:
    "floor" = under Synergy's 10-possession floor, valued at its bound; "not_tracked" = no value)."""
    out, any_ = [], False
    for k in KEYS:
        c = cells.get(k)
        v = _clean(c.get("v")) if c else None
        note = c.get("note") if c else None
        if v is None and not note:
            out.append(None)
            continue
        any_ = True
        out.append([v, c.get("n")] + ([note] if note else []))
    return out if any_ else None


def season_doc(season, vals, windows, generated=None, through=None, why=None):
    players = {}
    for pid, by_key in vals.items():
        wins = {}
        for w in windows:
            r = _row({k: v[w] for k, v in by_key.items() if w in v})
            if r:
                wins[w] = r
        if wins:
            players[str(pid)] = wins
    doc = {"schema": SCHEMA, "season": season, "generated": generated or now(), "through": through,
           "keys": KEYS, "windows": list(windows), "players": players}
    if why:
        doc["why"] = dict(why)      # a writer's own reason for a stat withheld this season (hunt.py's gate)
    return doc


def panels_doc(season, panels, generated=None):
    return {"schema": SCHEMA, "season": season, "generated": generated or now(),
            "players": {str(pid): pan for pid, pan in panels.items() if pan}}


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def dumps(obj):
    s = json.dumps(obj, separators=(",", ":"), allow_nan=True)
    s = re.sub(r"-?Infinity", "null", re.sub(r"\bNaN\b", "null", s))
    json.loads(s)
    return s


def withheld(doc):
    """{key: reason} for the stats nobody has a value for in this season's file, among the seasons
    the stat exists (season >= its first). Season-window values only; a live season (one with a
    "through" date) gets the "yet" wording. Combine measurements are left out: a blank there means
    nobody in that season was measured (hand size starts with the 2010 combine), not a withheld stat."""
    season, keys = doc["season"], doc["keys"]
    have = set()
    for w in doc["players"].values():
        row = w.get("season")
        if row:
            have.update(i for i, c in enumerate(row) if c and c[0] is not None)
    live = bool(doc.get("through"))
    why = doc.get("why") or {}
    out = {}
    for i, k in enumerate(keys):
        m = XC.BY_KEY.get(k)
        if m and m["fam"] != "combine" and season >= m["first"] and i not in have:
            out[k] = why.get(k) or XC.withheld_reason(k, season, live)
    return out


def allowed_drops(season, env=os.environ):
    """The stats a history run may drop on purpose for this season: EXT_GUARD_ALLOW, "season:key,..." (the same list
    ext_guard.py accepts). keep_published() leaves these out, so a stat pulled from the seed can actually go."""
    out = set()
    for x in (env.get("EXT_GUARD_ALLOW") or "").split(","):
        s_, _, k = x.strip().partition(":")
        if k and s_ == season:
            out.add(k)
    return out


def keep_published(doc, old, drop=(), roster=None):
    """Keep what the published season file has for every stat this build could not make at all (no player has a
    value or a note for it), and that stat's own withheld reason. In place; -> the keys kept.

    Matchup difficulty (mtchc and its parts) and isolation targeting (mhunt and its parts) are made only on the Mac,
    by inject_mtchc.py and inject_mhunt.py from the engine's matchup cache, which the cloud cannot reach. The history
    run of Dec 9 2026 (basketball-savant-ext.yml, seasons=all) rebuilt every finished season without them and
    blanked both for 2017-18 to 2025-26, and the site said the NBA had published no values (B84). A stat this build
    does make is never touched: its new values stand, even where they differ from the old.

    Not kept (Dec 2026 review): a key in `drop` (allowed_drops: a deliberate removal), a player not on the season's
    roster as this build has it (`roster`, every player id; he is not brought back), and the reason of a season that was still being played when it was written (its
    "still thin this season" note is not a finished season's reason)."""
    if not old or not old.get("players") or old.get("season") != doc["season"]:
        return []
    drop = set(drop)
    roster = set(doc["players"]) if roster is None else {str(p) for p in roster}
    old_live = old.get("through") is not None
    keys, okeys = doc["keys"], old["keys"]
    made = set()
    for w in doc["players"].values():
        for win in doc["windows"]:
            row = w.get(win)
            if row:
                made.update(i for i, c in enumerate(row) if c is not None)
    oidx = {k: i for i, k in enumerate(okeys)}
    kept = []
    for i, k in enumerate(keys):
        j = oidx.get(k)
        if i in made or j is None or k in drop or not XC.tracked(k, doc["season"]):    # B213: no such stat that season
            continue
        cells = {pid: {win: w[win][j] for win in doc["windows"] if w.get(win) and len(w[win]) > j and w[win][j] is not None}
                 for pid, w in old["players"].items() if pid in roster}
        cells = {pid: c for pid, c in cells.items() if c}
        why = None if old_live else (old.get("why") or {}).get(k)
        if not cells and not why:
            continue
        for pid, by_win in cells.items():
            w = doc["players"].setdefault(pid, {})
            for win, c in by_win.items():
                w.setdefault(win, [None] * len(keys))[i] = c
        if why:
            doc.setdefault("why", {})[k] = why
        kept.append(k)
    return kept


def keep_published_panels(doc, old, drop=(), roster=None):
    """The same for a season's panels file: a panel field the build made for no one (the "nis" flag, which only
    inject_synergy_ids.py stamps: the Dec 9 2026 history run dropped it for 34 players) keeps the published file's.
    Only fields the page still has (PANELS), only for players on the season's roster (`roster`; a player whose only
    panel field is nis has no entry in the build's panels), never one in `drop`.
    In place; -> the fields kept."""
    if not old or not old.get("players") or old.get("season") != doc.get("season"):
        return []
    made = {k for pan in doc["players"].values() for k in pan}
    roster = set(doc["players"]) if roster is None else {str(p) for p in roster}
    kept = set()
    for pid, pan in old["players"].items():
        if pid not in roster:
            continue
        for k, v in pan.items():
            if k not in made and k in PANELS and k not in drop:
                doc["players"].setdefault(pid, {})[k] = v
                kept.add(k)
    return sorted(kept)


def _is_season_doc(obj):
    return isinstance(obj, dict) and "season" in obj and "keys" in obj and "players" in obj and "windows" in obj


def write(path, obj):
    if _is_season_doc(obj):
        obj["withheld"] = withheld(obj)        # every writer, so no path can forget it
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        f.write(dumps(obj))
    os.replace(tmp, path)


def season_path(public, season):
    return os.path.join(public, "savant-ext", "s", f"{season}.json")


def panels_path(public, season):
    return os.path.join(public, "savant-ext", "panels", f"{season}.json")


def player_path(public, pid):
    return os.path.join(public, "savant-ext", "p", f"{pid}.json")


def withheld_path(public):
    return os.path.join(public, "savant-ext", "withheld.json")


def write_withheld(public, live=None):
    """savant-ext/withheld.json: every finished season's withheld map, for the connector's career
    answers (its per-player files carry values, not reasons). The live season's map is in its own
    season file. "keys" lists every key withheld anywhere."""
    sdir = os.path.join(public, "savant-ext", "s")
    seasons = {}
    for fn in sorted(os.listdir(sdir)):
        if fn.endswith(".json") and fn[:-5] != live:
            wh = json.load(open(os.path.join(sdir, fn))).get("withheld") or {}
            if wh:
                seasons[fn[:-5]] = wh
    keys = sorted({k for wh in seasons.values() for k in wh})
    write(withheld_path(public), {"schema": SCHEMA, "generated": now(), "keys": keys, "seasons": seasons})
    return len(seasons)


def index_path(public):
    return os.path.join(public, "savant-ext", "index.json")


# ------------------------------------------------------------------ percentiles (the page's)
def _pct(v, pool, lower):
    """`pool` sorted ascending."""
    n = len(pool)
    if v is None or n < 2:
        return None
    less = bisect.bisect_left(pool, v)
    eq = bisect.bisect_right(pool, v) - less
    p = 100.0 * (less + 0.5 * eq) / n
    if lower:
        p = 100 - p
    return max(1, min(99, int(math.floor(p + 0.5))))   # JS Math.round


def ranked(season_players, doc):
    """{pid: [[v, league pct, position pct(, note)] | None ...]} for the full season of one season doc.
    `season_players` are the archive's rows for that season (id, pos, qualified). A cell with a
    note (hunt.py) keeps it as a fourth element; one with a note and no value stays out of the
    pools and is written as [None, None, None, note]."""
    meta = {p["id"]: (POS_FIX_ID.get(p["id"], p.get("pos")), bool(p.get("qualified"))) for p in season_players}
    rows = {int(pid): w.get("season") for pid, w in doc["players"].items() if w.get("season")}
    out = {pid: [None] * len(KEYS) for pid in rows}
    for i, k in enumerate(KEYS):
        league, by_pos = [], {}
        for pid, r in rows.items():
            pos, q = meta.get(pid, (None, False))
            if not q or r[i] is None or r[i][0] is None:
                continue
            league.append(r[i][0])
            by_pos.setdefault(pos, []).append(r[i][0])
        league.sort()
        for pool in by_pos.values():
            pool.sort()
        for pid, r in rows.items():
            if r[i] is None:
                continue
            v = r[i][0]
            note = r[i][2] if len(r[i]) > 2 else None
            if v is None:
                out[pid][i] = [None, None, None, note] if note else None
                continue
            pos = meta.get(pid, (None, False))[0]
            out[pid][i] = [v, _pct(v, league, LOWER[k]), _pct(v, by_pos.get(pos, []), LOWER[k])] + ([note] if note else [])
    return out
