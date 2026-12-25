"""One man, one id (B384, B385).

ESPN's athlete id is the spine of CFB Savant (identity.py). Two things break it:

  pairs   one man under two ids. A transfer often gets a new one, and in some seasons ESPN used two at once, now and
          then in the same box score. He became two players: two search results, two half careers.
  splits  two men under one id. A later player was filed under the id of an earlier one with his name, so one card held
          both careers: a linebacker of 2017-20 and a running back of 2023-26.

same_player.json lists both, with the evidence. A pair needs two independent facts besides the name. Two men of one name
from one town are under "apart"; a pair nobody could prove is under "unproven", and stays two.
Every reader of an ESPN id goes through this file: plays, rosters, box scores, recruits, NFL ids. identity.main() stops on a
pair or an eight-season career the list does not settle.
"""
import json
from pathlib import Path
import numpy as np
import pandas as pd

LIST = Path(__file__).with_name("same_player.json")
PLAY_IDS = ("passer", "rusher", "receiver", "sack1", "sack2", "int_by", "pbu_by", "ff_by", "fumbler", "kicker", "punter", "ko_kicker",
            "ko_ret", "punt_ret", "tk1", "tk2", "ast1", "ast2", "pdef1", "skby1", "skby2", "ffby1", "pen1", "pen2", "ret1")
# what a roster row says of the man himself. On a split id ESPN shows one man's for both, and does not say whose.
BIO = ("jersey", "weight", "height", "headshot_href", "birth_place_city", "birth_place_state", "birth_place_country", "date_of_birth",
       "age", "cfbd_recruit_ids", "cfbd_home_city", "cfbd_home_state", "experience_years", "experience_abbreviation",
       "experience_display_value")
LONG = 8                        # seasons from first to last: past this one id is probably two men


def load(path=LIST):
    x = json.load(open(path))
    keep, drop = {p["keep"] for p in x["pairs"]}, [p["drop"] for p in x["pairs"]]
    if len(drop) != len(set(drop)) or keep & set(drop):
        raise SystemExit("same_player.json: an id is dropped twice, or both kept and dropped")
    for p in x["pairs"]:
        if len([e for e in p["evidence"] if e.strip()]) < 2:
            raise SystemExit(f"same_player.json: {p['name']}: two facts besides the name, or no pair")
    for s in x["splits"]:
        if s["from"] > s["to"] or not s["evidence"]:
            raise SystemExit(f"same_player.json: {s['name']}: a split needs seasons and evidence")
    return x


DOC = load()
MAP = {p["drop"]: p["keep"] for p in DOC["pairs"]}


def canon(ids, season=None):
    """ESPN ids (a column) as the id each man is kept under. season: the season the rows are from."""
    s = pd.to_numeric(ids, errors="coerce")
    out = s.replace(MAP).astype(float)
    if season is not None:
        for x in DOC["splits"]:
            if x["from"] <= season <= x["to"]:
                out = out.mask(s == x["id"], np.nan if x["new"] is None else float(x["new"]))
    return out


def plays(d, season):
    """The id columns of a play table, in place."""
    for c in PLAY_IDS:
        if c in d.columns:
            d[c] = canon(d[c], season)
    return d


def box(b, season):
    """Player box rows. A man the box lists twice, under both ids with the same line, is one line."""
    old = pd.to_numeric(b.athlete_id, errors="coerce")
    b = b.assign(athlete_id=canon(b.athlete_id, season))
    b = b[b.athlete_id.notna() | old.isna()]
    if {"game_id", "category"} <= set(b.columns):
        line = [c for c in b.columns if not c.startswith(("athlete", "team")) and c not in ("jersey", "headshot_href", "season")]
        two = b.athlete_id.isin(set(MAP.values()))
        b = b[~(two & b[two].duplicated(["athlete_id"] + line).reindex(b.index, fill_value=False))]
    return b


def roster(r, season):
    """Roster rows: one a man and team. The man moved off a shared id keeps his name and position; the rest of the row may
    be the other man's, so it is blank."""
    old = pd.to_numeric(r.athlete_id, errors="coerce")
    new = canon(r.athlete_id, season)
    r = r.assign(athlete_id=new)
    moved = old.notna() & (new != old) & ~old.isin(list(MAP))
    for c in BIO:
        if c in r.columns:
            r[c] = r[c].where(~moved, None)
    r = r[new.notna() | old.isna()]
    r = r.assign(_m=(new != old).reindex(r.index).astype(int)).sort_values("_m", kind="stable")
    return r[~(r.athlete_id.notna() & r.duplicated(["team_id", "athlete_id"]) & r.athlete_id.isin(set(MAP.values()) | {x["new"] for x in DOC["splits"]}))] \
        .sort_index().drop(columns="_m")


def unsettled(ps, key):
    """ps: one row per player-season (identity.spine). -> (pairs of ids one man may be behind, ids two men may be behind,
    ids that should be gone), less what the list settles."""
    done = {frozenset((p["keep"], p["drop"])) for p in DOC["pairs"]} | {frozenset(p["ids"]) for k in ("apart", "unproven") for p in DOC[k]} \
        | {frozenset((s["id"], s["new"])) for s in DOC["splits"]}
    x = ps[ps.fbs & (ps.stat_games > 0)]
    y = x[x.birth_place_city.notna() & (x.birth_place_city.astype(str).str.strip() != "")].assign(k=lambda d: d.name.map(key))
    y = y[y.k != ""].drop_duplicates(["pid", "k", "birth_place_city", "birth_place_state"])
    two = []
    for (k, c, s), g in y.groupby(["k", "birth_place_city", "birth_place_state"], dropna=False):
        ids = sorted(set(int(p) for p in g.pid))
        two += [(g.name.iloc[0], f"{c}, {s}", a, b) for i, a in enumerate(ids) for b in ids[i + 1:] if frozenset((a, b)) not in done]
    real = x[x.pid > 0].groupby("pid").season.agg(["min", "max"])
    long = real[(real["max"] - real["min"] + 1 >= LONG) & ~real.index.isin([r["id"] for r in DOC["one_man"]])]
    left = sorted(set(int(p) for p in ps.pid) & set(MAP))
    return two, [(int(i), int(r["min"]), int(r["max"])) for i, r in long.iterrows()], left


def gate(ps, key):
    two, long, left = unsettled(ps, key)
    out = [f"{n} of {c}: {a} and {b}, one man or two?" for n, c, a, b in two]
    out += [f"id {i} has stats from {a} to {b}: one man?" for i, a, b in long] + [f"id {i} should be read as {MAP[i]}" for i in left]
    if out:
        raise SystemExit("players: settle these in pipeline/cfb/same_player.json, each with its evidence:\n  " + "\n  ".join(out))
