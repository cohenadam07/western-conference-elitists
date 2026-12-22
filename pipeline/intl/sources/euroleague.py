"""euroleague.py — the EuroLeague data engine adapter (EuroLeague, EuroCup, Next Gen, SuperCup).

Two hosts, no key, API only (never euroleaguebasketball.net pages, which sit behind a bot check):
  api-live.euroleague.net  v2: competitions, seasons, games, per-game box ("stats"), people
                           v3: season stat tables (age, imageUrl)
  live.euroleague.net/api  PlayByPlay (IN/OUT, AS, ST, BLK, fouls, timeouts) and Points (shot x/y,
                           zone, fast break, second chance, points off turnovers), from 2007-08

Fields confirmed on real responses Dec 2 2026 (pipeline/intl/README.md lists them):
  * PBP PLAYER_ID is "P" + the v2 person code, space-padded ("P014102   " <-> "014102").
    Early codes are letters ("PCBX" <-> "CBX").
  * v2 stats carry timePlayed in SECONDS, startFive, plusMinus, and per-team "team" rebounds.
  * E2005/E2006 PlayByPlay answer 200 with an empty body (cached as null).

Raw files: INTL_RAW/<comp>/<season code>/{games,people,trad}.json.gz and g/<gamecode>.<kind>.json.gz.
This module only fetches and files; normalize() turns one game's files into the normalized game.
"""
import csv
import functools
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from intl import net as http  # noqa: E402

V2 = "https://api-live.euroleague.net/v2"
V3 = "https://api-live.euroleague.net/v3"
LIVE = "https://live.euroleague.net/api"


# ---------- discovery ----------

def seasons(comp, refresh=True):
    """[{code, name, alias, year, startDate}] for a competition, newest first."""
    d = http.cached(f"{comp}/seasons.json.gz", f"{V2}/competitions/{comp}/seasons", refresh=refresh)
    return (d or {}).get("data") or []


def season_codes(comp, year, refresh=False):
    """Source season codes making up WCE season `year` (E/U/SC: one; J: every tournament)."""
    out = [s["code"] for s in seasons(comp, refresh=refresh) if s.get("year") == year]
    return sorted(out)


def games(comp, code, refresh=False):
    d = http.cached(f"{comp}/{code}/games.json.gz", f"{V2}/competitions/{comp}/seasons/{code}/games",
                    refresh=refresh)
    return (d or {}).get("data") or []


def people(comp, code, refresh=False):
    d = http.cached(f"{comp}/{code}/people.json.gz",
                    f"{V2}/competitions/{comp}/seasons/{code}/people?personType=J", refresh=refresh)
    return (d or {}).get("data") or []


def trad(comp, code, refresh=False):
    d = http.cached(f"{comp}/{code}/trad.json.gz",
                    f"{V3}/competitions/{comp}/statistics/players/traditional?SeasonMode=Single&SeasonCode={code}",
                    refresh=refresh)
    return (d or {}).get("players") or []


# ---------- per game ----------

def game_path(comp, code, gc, kind):
    return f"{comp}/{code}/g/{gc}.{kind}.json.gz"


def box(comp, code, gc, refresh=False):
    return http.cached(game_path(comp, code, gc, "stats"),
                       f"{V2}/competitions/{comp}/seasons/{code}/games/{gc}/stats", refresh=refresh)


def pbp(comp, code, gc, refresh=False):
    return http.cached(game_path(comp, code, gc, "pbp"),
                       f"{LIVE}/PlayByPlay?gamecode={gc}&seasoncode={code}", refresh=refresh)


def points(comp, code, gc, refresh=False):
    return http.cached(game_path(comp, code, gc, "pts"),
                       f"{LIVE}/Points?gamecode={gc}&seasoncode={code}", refresh=refresh)


def pull_game(comp, code, gc, want_pbp, refresh=False):
    """Fetch what is missing for one game. Returns the kinds fetched."""
    got = []
    for kind, fn, want in (("stats", box, True), ("pbp", pbp, want_pbp), ("pts", points, want_pbp)):
        if not want:
            continue
        if refresh or not http.have(game_path(comp, code, gc, kind)):
            fn(comp, code, gc, refresh=refresh)
            got.append(kind)
    return got


def pid(raw):
    """PBP/Points player id -> v2 person code ('P014102   ' -> '014102')."""
    if not raw:
        return None
    s = str(raw).strip()
    if not s:
        return None
    return s[1:] if s.startswith("P") else s


# ---------- normalize: one game's raw files -> the normalized game ----------
#
# The normalized game keeps CBB's top-level shape (gid, date, season, home, away, teams, meta,
# players, plays, source) so the two products read alike. Plays carry a typed `kind` from one small
# vocabulary (normalize.KINDS) instead of ESPN's type ids: every adapter maps its feed onto it, and
# rebuild.py reads only `kind`.

KIND = {
    "2FGM": ("fg2", True), "2FGA": ("fg2", False), "3FGM": ("fg3", True), "3FGA": ("fg3", False),
    # 2010-11 to 2016-17 log a blocked attempt as its own type (2FGAB/3FGAB, between the FV and the AG);
    # left unmapped they cost 1,300 FGA a EuroLeague season and failed the box gate (77.9% in 2016-17)
    "2FGAB": ("fg2", False), "3FGAB": ("fg3", False),
    "DUNK": ("fg2", True), "LAYUPMD": ("fg2", True), "LAYUPATT": ("fg2", False),
    "FTM": ("ft", True), "FTA": ("ft", False),
    "O": ("oreb", None), "D": ("dreb", None), "AS": ("ast", None), "TO": ("tov", None),
    "ST": ("stl", None), "FV": ("blk", None), "AG": ("blkd", None),
    "CM": ("foul", None), "CMU": ("foul", None), "CMT": ("foul", None), "CMD": ("foul", None),
    "CMTI": ("foul", None), "OF": ("foul", None), "C": ("foul_t", None), "B": ("foul_t", None),
    # every player technical and unsportsmanlike variant counts as a personal foul on the official
    # box (measured on 2026-27: each one accounts for exactly one box foul); bench/coach ones (B, C) don't
    "CMT1": ("foul", None), "CMT2": ("foul", None), "CMU_FL": ("foul", None), "CMU_DI": ("foul", None),
    "RV": ("fdrawn", None),
    "IN": ("in", None), "OUT": ("out", None),
    "TOUT": ("timeout", None), "TOUT_TV": ("tv_timeout", None),
    "BP": ("period_start", None), "EP": ("period_end", None), "EG": ("game_end", None),
    "JB": ("jump", None), "CCH": ("challenge", None),
    "TPOFF": ("jump", None),   # tip-off, one per team at the opening Begin Period, 2017-18 to 2021-22
}
QUARTERS = ("FirstQuarter", "SecondQuarter", "ThirdQuarter", "ForthQuarter", "ExtraTime")


def _clock(s):
    s = (s or "").strip()
    if ":" not in s:
        return None
    m, sec = s.split(":")[:2]
    try:
        return int(m) * 60 + float(sec)
    except ValueError:
        return None


def fix_clocks(plays):
    """The clock of a quarter whose minutes the feed got wrong, from its MINUTE field. In EuroCup and Next Gen
    2007-08 to 2014-15 only the seconds of MARKERTIME are right after the first quarter (a second quarter runs
    11:00, 10:07, 10:55). MINUTE, the minute of the game, agrees with the clock on every play of a sound season:
    10:45 in minute 13 is 7:45 left, and a whole minute opens its minute (9:00 is minute 2). A quarter is sound
    unless some clock in it reads more time than a quarter has."""
    wrong = {p["period"] for p in plays if p["clock"] is not None and p["clock"] > (600 if p["period"] <= 4 else 300)}
    n = 0
    for p in plays:
        per, mins = p["period"], 10 if p["period"] <= 4 else 5
        at = p["minute"] - (10 * (per - 1) if per <= 4 else 40 + 5 * (per - 5))       # 1 is the period's first minute
        if per not in wrong or p["clock"] is None or not 1 <= at <= mins:
            continue
        p["clock"] = (mins - at) * 60 + (p["clock"] % 60 or 60)
        n += 1
    return n


def fix_team_codes(plays, teams, players):
    """A club the play-by-play calls by a code its own box does not have (Unicaja's juniors, 2008-09: JMA in the box,
    JAM in the play-by-play, so seven games had no possessions). Only when one club of the two has no play at all,
    there is exactly one code left over, and most of the men under it are in that club's box: some Next Gen games
    carry another game's play-by-play altogether."""
    seen = {p["team"] for p in plays if p["team"]}
    gone, extra = [t for t in teams if t not in seen], seen - set(teams)
    if len(gone) != 1 or len(extra) != 1:
        return None
    was = extra.pop()
    men, box = {p["eid"] for p in plays if p["team"] == was and p["eid"]}, {r["eid"] for r in players if r["team"] == gone[0]}
    if not men or len(men & box) < 0.8 * len(men):
        return None
    for p in plays:
        if p["team"] == was:
            p["team"] = gone[0]
    return f"{was}->{gone[0]}"


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def _flag(v):
    if v is None or v == "":
        return None
    return str(v).strip() == "1"


def _box_ot(players, teams):
    """Overtimes by the box: team minutes are 200 + 25 per overtime. Each team gives an answer; the one
    nearer a whole number of overtimes wins, so one team's minutes glitch (173.3 or 224.7) can't decide."""
    best = None
    for t in teams:
        m = sum(p["min"] for p in players if p["team"] == t)
        k = max(0, round((m - 200.0) / 25.0))
        r = abs(m - 200.0 - 25.0 * k)
        if best is None or r < best[1]:
            best = (k, r)
    return best[0] if best else 0


@functools.lru_cache(maxsize=1)
def code_reuse():
    """{(league, season): {code: (split code, name)}} from manual/code_reuse.csv."""
    out = {}
    p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "manual", "code_reuse.csv")
    if os.path.exists(p):
        for r in csv.DictReader(open(p, newline="")):
            out.setdefault((r["league"], r["season"]), {})[r["code"]] = (r["split_code"], r["name"])
    return out


SAME_PLAYER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "manual", "same_player.csv")


@functools.lru_cache(maxsize=1)
def same_player():
    """{retired code: the code he is filed under} from manual/same_player.csv: one man the engine gave two person
    codes. The list holds the feed's own codes and names only, never a birthdate. The kept code is the one his
    newest games carry, so the season in progress keeps its ids."""
    if not os.path.exists(SAME_PLAYER):
        return {}
    rows = [r for r in csv.DictReader(open(SAME_PLAYER, newline="")) if r["verdict"] == "same"]
    out = {r["code"]: r["kept_code"] for r in rows}
    chained = sorted(set(out) & set(out.values()))
    if chained or len(out) != len(rows):
        raise ValueError(f"same_player.csv: a code is listed twice, or both retired and kept: {chained}")
    return out


def _merge_codes(players, plays, gid):
    """File each man under his kept code. Two codes for one man can never share a box score."""
    same = same_player()
    ids = [same.get(p["eid"], p["eid"]) for p in players]
    twice = sorted({i for i, p in zip(ids, players) if ids.count(i) > 1 and p["eid"] in same})
    if twice:
        raise ValueError(f"{gid}: same_player.csv merges two men who both dressed for this game, under {twice}")
    for p, i in zip(players, ids):
        p["eid"] = i
    for p in plays:
        p["eid"] = same.get(p["eid"], p["eid"])


def normalize(comp, code, gc, game_row, league, season_label):
    """The normalized game, or None when the box is missing. `game_row` is the games-list row."""
    b = http.read(game_path(comp, code, gc, "stats"))          # never fetches: pull.py does that
    if not b or not (b.get("local") or {}).get("players"):
        return None
    p = http.read(game_path(comp, code, gc, "pbp"))
    s = http.read(game_path(comp, code, gc, "pts"))
    loc, road = game_row["local"], game_row["road"]
    home, away = loc["club"]["code"], road["club"]["code"]
    teams = {}
    for side, t in (("home", loc), ("away", road)):
        c = t["club"]
        teams[c["code"]] = {"id": c["code"], "abbr": c.get("tvCode") or c["code"], "name": c.get("name"),
                            "short": c.get("abbreviatedName") or c.get("editorialName") or c.get("name"),
                            "side": side, "score": int(_f(t.get("score")))}
    players = []
    team_reb = {}
    for side, tc in (("local", home), ("road", away)):
        blk = b.get(side) or {}
        tr = blk.get("team") or {}
        team_reb[tc] = {"oreb": _f(tr.get("offensiveRebounds")), "dreb": _f(tr.get("defensiveRebounds")),
                        "tov": _f(tr.get("turnovers"))}
        for row in blk.get("players") or []:
            per = (row.get("player") or {}).get("person") or {}
            st = row.get("stats") or {}
            secs = _f(st.get("timePlayed"))
            # a line with no minutes is a man who sat, unless the box itself has him doing something. A lone foul
            # is not enough: a bench technical is booked to the player.
            played = any(_f(st.get(k)) for k in ("points", "fieldGoalsAttempted2", "fieldGoalsAttempted3", "freeThrowsAttempted",
                                                 "totalRebounds", "assistances", "steals", "turnovers", "blocksFavour",
                                                 "blocksAgainst", "foulsReceived"))
            players.append({
                "eid": str(per.get("code")).strip(), "name": per.get("name"), "team": tc,
                "starter": bool(st.get("startFive")), "dnp": secs <= 0,
                "no_minutes": secs <= 0 and played,
                "jersey": (row.get("player") or {}).get("dorsal") or st.get("dorsal"),
                "min": secs / 60.0, "pts": _f(st.get("points")),
                "fgm": _f(st.get("fieldGoalsMade2")) + _f(st.get("fieldGoalsMade3")),
                "fga": _f(st.get("fieldGoalsAttempted2")) + _f(st.get("fieldGoalsAttempted3")),
                "fg3m": _f(st.get("fieldGoalsMade3")), "fg3a": _f(st.get("fieldGoalsAttempted3")),
                "ftm": _f(st.get("freeThrowsMade")), "fta": _f(st.get("freeThrowsAttempted")),
                "oreb": _f(st.get("offensiveRebounds")), "dreb": _f(st.get("defensiveRebounds")),
                "reb": _f(st.get("totalRebounds")), "ast": _f(st.get("assistances")),
                "tov": _f(st.get("turnovers")), "stl": _f(st.get("steals")),
                "blk": _f(st.get("blocksFavour")), "blka": _f(st.get("blocksAgainst")),
                "pf": _f(st.get("foulsCommited")), "fd": _f(st.get("foulsReceived")),
                "pm": _f(st.get("plusMinus")), "pir": _f(st.get("valuation"))})
    shots = {}
    for r in (s or {}).get("Rows") or []:
        shots[int(r.get("NUM_ANOT") or -1)] = r
    plays = []
    unknown = {}
    if p:
        codeA = (p.get("CodeTeamA") or "").strip()
        a_is_home = codeA == home or codeA != away
        ot_bp = ot_ep = 0
        between = False
        has_bp = True
        box_ot = _box_ot(players, (home, away))
        for qi, q in enumerate(QUARTERS):
            evs = p.get(q) or []
            if q == "ExtraTime":     # overtimes share one list; each Begin Period opens the next
                evs = sorted(evs, key=lambda e: int(e.get("NUMBEROFPLAY") or 0))
                has_bp = any((e.get("PLAYTYPE") or "").strip() == "BP" for e in evs)
                if evs and box_ot == 0:
                    # the box says no overtime: a stray fourth-quarter event filed late (a 0:00 miss,
                    # an End Period, a sub; 2017-18 to 2025-26). Seen as one false overtime before.
                    q = "ForthQuarter"
                    qi = 3
            for e in evs:
                pt = (e.get("PLAYTYPE") or "").strip()
                kind, made = KIND.get(pt, ("other", None))
                if kind == "other":
                    unknown[pt] = unknown.get(pt, 0) + 1
                minute = int(e.get("MINUTE") or 0)
                if q == "ExtraTime" and not has_bp:
                    # feeds before 2016-17 log no Begin Period: each End Period closes one overtime
                    period = 5 + min(ot_ep, max(0, box_ot - 1))
                    if pt == "EP":
                        ot_ep += 1
                elif q == "ExtraTime":
                    if pt == "BP":
                        ot_bp += 1
                        between = False
                    period = 4 + max(1, ot_bp) + (1 if between and pt in ("IN", "OUT", "TOUT", "TOUT_TV") else 0)
                    if pt == "EP":
                        between = True   # anything before the next Begin Period opens the next overtime
                else:
                    period = qi + 1
                n = int(e.get("NUMBEROFPLAY") or 0)
                sh = shots.get(n)
                tm = (e.get("CODETEAM") or "").strip() or None
                plays.append({
                    "i": len(plays), "n": n, "period": period, "clock": _clock(e.get("MARKERTIME")),
                    "minute": minute, "team": tm, "eid": pid(e.get("PLAYER_ID")), "kind": kind, "made": made,
                    "raw": pt, "text": e.get("PLAYINFO") or "",
                    "score_home": e.get("POINTS_A") if a_is_home else e.get("POINTS_B"),
                    "score_away": e.get("POINTS_B") if a_is_home else e.get("POINTS_A"),
                    "x": _f(sh.get("COORD_X")) if sh else None, "y": _f(sh.get("COORD_Y")) if sh else None,
                    "zone": (sh.get("ZONE") or "").strip() or None if sh else None,
                    "fb": _flag(sh.get("FASTBREAK")) if sh else None,
                    "sc": _flag(sh.get("SECOND_CHANCE")) if sh else None,
                    "pot": _flag(sh.get("POINTS_OFF_TURNOVER")) if sh else None,
                    "in_shotfile": sh is not None})
    clocks, team_code = fix_clocks(plays), fix_team_codes(plays, (home, away), players)
    # The engine sometimes keeps two person codes for one man: the box under one, the play-by-play
    # under the other (EuroCup 2026-27 game 79: Gary Browne, box 009911, play-by-play 015182). A
    # play-by-play id missing from the box is mapped to the box row with the same team, jersey and
    # name, only when exactly one row matches; every remap is recorded.
    box_ids = {pl["eid"] for pl in players}
    by_key = {}
    for pl in players:
        by_key.setdefault((pl["team"], str(pl["jersey"] or "").strip(), (pl["name"] or "").strip().upper()), []).append(pl["eid"])
    pbp_name = {}
    if p:
        for q in QUARTERS:
            for e in p.get(q) or []:
                i = pid(e.get("PLAYER_ID"))
                if i and i not in box_ids:
                    pbp_name[i] = ((e.get("CODETEAM") or "").strip(), str(e.get("DORSAL") or "").strip(), (e.get("PLAYER") or "").strip().upper())
    remap = {}
    for i, key in pbp_name.items():
        hit = by_key.get(key) or []
        if len(hit) == 1:
            remap[i] = hit[0]
    if remap:
        for pl in plays:
            if pl["eid"] in remap:
                pl["eid"] = remap[pl["eid"]]
    # A person code the engine later gave to someone else (manual/code_reuse.csv, found Dec 2 from the
    # game-time names in the play-by-play and from ages no U18 player can have): that season's rows are
    # split onto their own id, under the name the game itself recorded.
    for i, (nid, nm) in (code_reuse().get((league, season_label)) or {}).items():
        for pl in players:
            if pl["eid"] == i:
                pl["eid"], pl["name"] = nid, nm
        for pl in plays:
            if pl["eid"] == i:
                pl["eid"] = nid
    _merge_codes(players, plays, f"{code}_{gc}")
    ph = game_row.get("phaseType") or {}
    return {"gid": f"{code}_{gc}", "id_remaps": remap, "league": league, "season": season_label, "source_season": code,
            "comp": comp, "gamecode": gc, "date": (game_row.get("utcDate") or game_row.get("date") or "")[:10],
            "home": home, "away": away, "teams": teams,
            "meta": {"neutral": bool(game_row.get("isNeutralVenue")), "phase": ph.get("code"),
                     "phase_name": ph.get("name"), "round": game_row.get("round"),
                     "group": ((game_row.get("group") or {}).get("rawName") or "").strip(),
                     "venue": (game_row.get("venue") or {}).get("code"), "attendance": game_row.get("audience")},
            "team_box": team_reb, "players": players, "plays": plays, "clocks_from_minute": clocks, "team_code": team_code,
            "shot_rows": len(shots), "unknown_kinds": unknown, "source": "euroleague"}
