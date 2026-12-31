"""
track_windows.py: a player's Last 10 / 25 / 75 in the NBA's tracking tables (B212, Dec 2026).

The NBA's LastNGames means the TEAM's last N games. Every other number in a window on the site is the player's own
last N games (espn_tables._player_window), and until Dec 2026 the tracking counts were divided by the possessions of
those. A man who had missed games read far too low: Jaylen Brown, two games in Boston's last ten, 60 touches over the
639 possessions of his own last ten, 7.0 touches per 75 where he had 58. 143 of 294 qualified players were off, and
rates that need no possessions (rim defense, pull-ups) covered the wrong games too.

espn_shim answers the windowed requests through here. For each player, in this order:

  season   he has played N games or fewer, so the window is his season: the season row. (window == season, always)
  nba      a row of the NBA's (this window's or a longer one's) whose GP is exactly N. It covers his last GP games
           (Dec 21 2026: 209 of 210 such rows match a run of N of his games to the minute), so it is his window, a
           game or two behind when he has played since the Mac's upload.
  games    his last N games added up from the day-by-day tables (tracking_games.py), for the stats they hold and only
           while their check against NBA.com's totals passes. They run up to a few days behind.
  blank    none of those: no value in that window. The page hides the stat there; the season stands.

Every row of a table the engine divides by possessions also carries, in WCE_POSS, the possessions of exactly the games
it covers (and WCE_PTS, his points in them), so numerator and denominator are the same games: the Mac's copy is hours
older than ESPN's scores, and the season rows had the same small mismatch.

Which games a season row covers (B258, Dec 22 2026). A count per 75 is over every game he played, but in three tables GP
and MIN leave games out: Rebounding lists only games in which he got a rebound, the hustle table only games with a
hustle count, LeagueDashPtDefend only games in which he defended a shot. LJ Cryer had 17 games and a Rebounding GP of 6,
so the chances of six games spread over the season were divided by the possessions of his first six games: 25.0
per 75, 4.3 over the possessions he played. So for those tables GP and MIN are read from the table in the same upload
that counts every game (COUNTED_IN), which is also how every finished season's rate is worked out.
What stays unknown: NBA.com gives no rebound chances for a game without a rebound (646 of 649 such games through Nov 21
2026), so a man with many of those reads a little low, in every season. For the median qualified man they hold 2% of his
minutes.

The finished seasons don't come through here: their windows were built on the Mac from the NBA's own LastNGames box
score, so counts and possessions agree there (and "Last 10" there means his team's last ten).
"""
import datetime as dt
import gzip
import json
import os
from collections import defaultdict

import pandas as pd

POSS, PTS = "WCE_POSS", "WCE_PTS"
WINDOWS = (10, 25, 75)
STALE_DAYS = 7          # tracking_games holds back at most a week of days NBA.com is still correcting
MIN_TOL = (3.0, 0.03)   # minutes: a row and a run of games are the same when their minutes agree within this

# measure -> {NBA column: where one game's value comes from}: a bundle column, a sum of two, or the box score ("box:").
# "_x" columns are not the NBA's: they carry a rate's numerator or denominator so that rates add up properly.
COUNTS = {
    "Possessions": {"TOUCHES": "touches", "FRONT_CT_TOUCHES": "fc_touches", "TIME_OF_POSS": "poss_min",
                    "ELBOW_TOUCHES": "elbow_touches", "POST_TOUCHES": "post_touches", "PAINT_TOUCHES": "paint_touches",
                    "POINTS": "box:pts", "_sec": "touch_sec", "_drib": "dribbles"},
    "Drives": {"DRIVES": "drives", "DRIVE_FGM": "drive_fgm", "DRIVE_FGA": "drive_fga", "DRIVE_FTM": "drive_ftm",
               "DRIVE_FTA": "drive_fta", "DRIVE_PTS": "drive_pts", "DRIVE_PASSES": "drive_passes",
               "DRIVE_AST": "drive_ast", "DRIVE_TOV": "drive_tov", "DRIVE_PF": "drive_pf"},
    "Passing": {"PASSES_MADE": "passes", "PASSES_RECEIVED": "passes_recv", "POTENTIAL_AST": "pot_ast",
                "AST_PTS_CREATED": "ast_pts", "SECONDARY_AST": "sec_ast", "FT_AST": "ft_ast", "AST": "box:ast"},
    "PullUpShot": {"PULL_UP_FGM": "pu_fgm", "PULL_UP_FGA": "pu_fga", "PULL_UP_FG3M": "pu_fg3m",
                   "PULL_UP_FG3A": "pu_fg3a", "PULL_UP_PTS": "pu_pts"},
    "CatchShoot": {"CATCH_SHOOT_FGM": "cs_fgm", "CATCH_SHOOT_FGA": "cs_fga", "CATCH_SHOOT_FG3M": "cs_fg3m",
                   "CATCH_SHOOT_FG3A": "cs_fg3a", "CATCH_SHOOT_PTS": "cs_pts"},
    "ElbowTouch": {"ELBOW_TOUCHES": "elbow_touches", "ELBOW_TOUCH_PTS": "elbow_pts"},
    "PostTouch": {"POST_TOUCHES": "post_touches", "POST_TOUCH_PTS": "post_pts", "POST_TOUCH_FGM": "post_fgm",
                  "POST_TOUCH_FGA": "post_fga"},
    "SpeedDistance": {"DIST_FEET": "feet", "DIST_MILES_OFF": "miles_off", "DIST_MILES_DEF": "miles_def",
                      "_hoff": ("miles_off", "speed_off"), "_hdef": ("miles_def", "speed_def")},
    "Rebounding": {"REB": "box:reb", "REB_CHANCES": "reb_ch", "OREB_CONTEST": "oreb_contest",
                   "DREB_CONTEST": "dreb_contest", "REB_CHANCE_DEFER": "reb_ch_defer"},
    "Defense": {"DEF_RIM_FGM": "rim_dfgm", "DEF_RIM_FGA": "rim_dfga"},
}
# table -> the one that counts every game he played, for the tables whose own GP leaves games out (B258). Measured on the
# Mac's upload of Dec 21 2026 against his real games: Rebounding is short for 322 of 487 players, hustle for 213 of 495,
# LeagueDashPtDefend for 230 of 494; every other season table counts them all. Possessions goes with Rebounding (the
# camera tables miss a game the cameras missed); Misc counts box-score games, which hustle and defended shots cover.
COUNTED_IN = {("track", "Rebounding"): "Possessions", ("hustle",): "Misc", ("defend",): "Misc"}
# the same helper columns read off an NBA row
FROM_ROW = {"_sec": lambda r: _x(r, "AVG_SEC_PER_TOUCH") * _x(r, "TOUCHES"),
            "_drib": lambda r: _x(r, "AVG_DRIB_PER_TOUCH") * _x(r, "TOUCHES"),
            "_hoff": lambda r: _div(_x(r, "DIST_MILES_OFF"), _x(r, "AVG_SPEED_OFF")) or 0.0,
            "_hdef": lambda r: _div(_x(r, "DIST_MILES_DEF"), _x(r, "AVG_SPEED_DEF")) or 0.0}
RATES = {
    "Possessions": {"AVG_SEC_PER_TOUCH": lambda c: _div(c["_sec"], c["TOUCHES"]),
                    "AVG_DRIB_PER_TOUCH": lambda c: _div(c["_drib"], c["TOUCHES"]),
                    "PTS_PER_TOUCH": lambda c: _div(c["POINTS"], c["TOUCHES"])},
    "Passing": {"AST_ADJ": lambda c: c["AST"] + c["SECONDARY_AST"] + c["FT_AST"],
                "AST_TO_PASS_PCT": lambda c: _div(c["AST"], c["PASSES_MADE"]),
                "AST_TO_PASS_PCT_ADJ": lambda c: _div(c["AST"] + c["SECONDARY_AST"] + c["FT_AST"], c["PASSES_MADE"])},
    "PullUpShot": {"PULL_UP_EFG_PCT": lambda c: _div(c["PULL_UP_FGM"] + 0.5 * c["PULL_UP_FG3M"], c["PULL_UP_FGA"]),
                   "PULL_UP_FG_PCT": lambda c: _div(c["PULL_UP_FGM"], c["PULL_UP_FGA"]),
                   "PULL_UP_FG3_PCT": lambda c: _div(c["PULL_UP_FG3M"], c["PULL_UP_FG3A"])},
    "CatchShoot": {"CATCH_SHOOT_EFG_PCT": lambda c: _div(c["CATCH_SHOOT_FGM"] + 0.5 * c["CATCH_SHOOT_FG3M"], c["CATCH_SHOOT_FGA"]),
                   "CATCH_SHOOT_FG_PCT": lambda c: _div(c["CATCH_SHOOT_FGM"], c["CATCH_SHOOT_FGA"]),
                   "CATCH_SHOOT_FG3_PCT": lambda c: _div(c["CATCH_SHOOT_FG3M"], c["CATCH_SHOOT_FG3A"])},
    "SpeedDistance": {"DIST_MILES": lambda c: c["DIST_FEET"] / 5280.0,
                      "AVG_SPEED_OFF": lambda c: _div(c["DIST_MILES_OFF"], c["_hoff"]),
                      "AVG_SPEED_DEF": lambda c: _div(c["DIST_MILES_DEF"], c["_hdef"])},
    "Rebounding": {"REB_CONTEST": lambda c: c["OREB_CONTEST"] + c["DREB_CONTEST"],
                   "REB_CONTEST_PCT": lambda c: _div(c["OREB_CONTEST"] + c["DREB_CONTEST"], c["REB"]),
                   "REB_CHANCE_PCT": lambda c: _div(c["REB"], c["REB_CHANCES"]),
                   "REB_CHANCE_PCT_ADJ": lambda c: _div(c["REB"], c["REB_CHANCES"] - c["REB_CHANCE_DEFER"])},
}


def _div(a, b):
    return a / b if b else None


def _x(r, col):
    try:
        v = float(r[col])
    except (KeyError, TypeError, ValueError):
        return 0.0
    return v if v == v else 0.0


def last_n(params):
    """N of a windowed request, else None."""
    v = params.get("last_n_games") or params.get("last_n_games_nullable")
    return int(v) if v not in (None, "", 0, "0") else None


def whole_season(params):
    return {k: v for k, v in params.items() if k not in ("last_n_games", "last_n_games_nullable")}


def family(name, params):
    """What the table is, for this module: ("track", measure), ("misc",), ("shots",), ("defend",), ("hustle",), or None."""
    if name == "LeagueDashPtStats" and params.get("player_or_team", "Player") == "Player":
        return ("track", params.get("pt_measure_type"))
    if name == "LeagueDashPlayerStats" and params.get("measure_type_detailed_defense") == "Misc":
        return ("misc",)
    if name == "LeagueHustleStatsPlayer":
        return ("hustle",)
    if name == "LeagueDashPlayerPtShot":
        return ("shots",)
    if name == "LeagueDashPtDefend":
        return ("defend",)
    return None


def load_bundle(tracking_dir, season, through=None):
    """({player id: [one dict per game, oldest first]}, note) from the Mac's day-by-day tables, or ({}, why not)."""
    p = os.path.join(tracking_dir or "", "games", f"{season}.json.gz")
    if not tracking_dir or not os.path.exists(p):
        return {}, "no day-by-day tables in the Mac's upload"
    with gzip.open(p, "rt") as g:
        doc = json.load(g)
    chk = doc.get("check") or {}
    # B640: when the hustle table alone is off, every camera table matched. Nothing here reads a hustle column (COUNTS).
    camera = not chk.get("why") and (chk.get("compared") or 0) > 0 and chk.get("through") == doc.get("through") and chk.get("tables_off") == ["hustle"]
    if doc.get("season") != season or not (chk.get("ok") or camera):
        return {}, "the day-by-day tables did not pass their check against NBA.com's totals"
    if through and (dt.date.fromisoformat(through[:10]) - dt.date.fromisoformat(doc["through"])).days > STALE_DAYS:
        return {}, f"the day-by-day tables stop at {doc['through']}, more than {STALE_DAYS} days before the season tables"
    out, cols = defaultdict(list), doc["columns"]
    for r in doc["rows"]:
        rec = dict(zip(cols, r))
        out[int(rec["player_id"])].append(rec)
    for v in out.values():
        v.sort(key=lambda r: r["date"])
    return dict(out), f"day-by-day tables through {doc['through']}"


def box_games(tables):
    """{player id: [{"date", "min", "pts", "ast", "reb", "poss"}, oldest first]} from ESPN, poss as the engine counts it."""
    poss = {}
    for x in tables.parsed:
        gid = str(x["g"]["gid"])
        for a, (po, _) in x["pcred"].items():
            pid = tables.idmap.get(str(a))
            if pid is not None:
                poss[(pid, gid)] = poss.get((pid, gid), 0.0) + po
    pg = tables.player_games()
    out = defaultdict(list)
    if len(pg):
        for r in pg.sort_values(["GAME_DATE", "GAME_ID"]).itertuples(index=False):
            out[int(r.PLAYER_ID)].append(dict(date=str(r.GAME_DATE)[:10], min=float(r.MIN or 0), pts=r.PTS, ast=r.AST,
                                              reb=r.REB, poss=poss.get((r.PLAYER_ID, str(r.GAME_ID)), 0.0)))
    return dict(out)


class Windows:
    """`answer(name, params)`: the season table as the shim would answer it (a DataFrame, or raises / None);
    `mac(name, params)`: the Mac's own copy of any table, or None."""

    def __init__(self, games, bundle, answer, mac, note="", mirror=None):
        self.games, self.bundle, self.answer, self.mac, self.note = games, bundle, answer, mac, note
        self.mirror = mirror        # the public mirror's copy of a season table, for season rows that came from it
        self.bands = {}
        self.used = {}              # (table, N) -> {source: players}
        self.off = []               # rows whose games are not the player's window (problems())
        self.whole = {}             # {player: (games, minutes)} of the season as the Misc table counts it (`count`)
        self.uncounted = []         # tables whose own GP is short, with nothing beside them that counts every game

    # ---------------- which games a row covers
    def covered(self, pid, gp, mins=None):
        """The run of `gp` games in a row that a windowed row covers: the one whose minutes match, the latest on a
        tie (the Mac's copy can stop a game before ESPN's). None when none does."""
        g = self.games.get(pid) or []
        if gp <= 0 or gp > len(g):
            return None
        if mins is None:
            return g[-gp:]
        best = None
        for end in range(len(g), gp - 1, -1):
            run = g[end - gp:end]
            d = abs(sum(x["min"] for x in run) - mins)
            if best is None or d < best[0] - 0.05:
                best = (d, run)
        return best[1] if best[0] <= max(MIN_TOL[0], MIN_TOL[1] * mins) else None

    def count(self, pid, gp):
        """The games a season row of `gp` really covers. B641: NBA.com can count a game he did not play (DeAndre Jordan, Nov 29
        2026: 11 games in the shot, hustle and Misc tables, 10 in the others and in the box scores, the same 137 minutes), so a
        man's whole season looked longer than his last 10. Only when the Misc table's minutes are his box scores'."""
        g, (games, mins) = self.games.get(pid) or [], self.whole.get(pid, (0, 0.0))
        extra = 0 < len(g) < games and abs(sum(x["min"] for x in g) - mins) <= 1
        return min(gp, len(g)) if extra else gp

    def stamp(self, rec, run):
        rec[POSS] = sum(x["poss"] for x in run) if run else None
        rec[PTS] = sum(x["pts"] for x in run) if run else None
        return rec

    def played(self, fam, params, src="mac", n=None):
        """{player: (games, minutes)} from the table that counts every game he played (COUNTED_IN), out of the same
        upload as the table asked about: `src` is "mac" or "mirror", `n` one of the NBA's windows. {} when it is not there."""
        base = dict(season=params["season"], season_type_all_star=params.get("season_type_all_star", "Regular Season"))
        track = dict(base, pt_measure_type="Possessions", per_mode_simple="Totals", player_or_team="Player")
        misc = dict(base, measure_type_detailed_defense="Misc", per_mode_detailed="Totals")
        # the mirror has no Misc table; its Possessions count is within a game of it
        name, q = (("LeagueDashPtStats", track) if COUNTED_IN[fam] == "Possessions" or src == "mirror"
                   else ("LeagueDashPlayerStats", misc))
        if n:
            q["last_n_games"] = n
        try:
            df = (self.mirror if src == "mirror" else self.mac)(name, q)
        except Exception:  # noqa: not reachable or not in the upload
            df = None
        out = {}
        for r in df.to_dict("records") if df is not None and "GP" in df.columns else ():
            g, m = out.get(int(r["PLAYER_ID"]), (0, 0.0))
            out[int(r["PLAYER_ID"])] = (g + int(_x(r, "GP")), m + _x(r, "MIN"))
        return out

    def season(self, name, params, df, src="mac"):
        """The season table with one row a player (NBA.com can list a traded player once per team) and the
        possessions of the games each row covers. `src`: whose copy it is, "mac" or "mirror"."""
        fam = family(name, params)
        gpc = next((c for c in ("GP", "G") if c in df.columns), None)
        if fam in COUNTED_IN and gpc and len(df):
            played = self.played(fam, params, src)
            if not played:
                self.uncounted.append(" ".join(fam))
            df = self.every_game(fam, df, gpc, played)
        if fam is None or fam[0] not in ("track", "misc", "hustle") or gpc is None or not len(df):
            return df
        recs, seen = [], {}
        for r in df.to_dict("records"):
            pid = int(r["PLAYER_ID"])
            if pid in seen and fam[0] == "track" and fam[1] in COUNTS:
                r = recs[seen[pid]] = self._add(fam[1], [recs[seen[pid]], r])
            else:
                seen[pid] = len(recs)
                recs.append(r)
        for r in recs:
            self.stamp(r, self.season_run(int(r["PLAYER_ID"]), int(_x(r, gpc)), _x(r, "MIN")))
        return pd.DataFrame(recs)

    @staticmethod
    def every_game(fam, df, gpc, played):
        """`df` with the games he played for GP, and their minutes for MIN, where its own count is the shorter one
        (COUNTED_IN). A man the other table does not have gets no GP: his games are not known, and his whole season's
        possessions, which the engine then divides by, are nearer than the first few games'."""
        idc = "CLOSE_DEF_PERSON_ID" if fam[0] == "defend" else "PLAYER_ID"
        recs = df.to_dict("records")
        for r in recs:
            g, m = played.get(int(r[idc]), (None, None))
            if g is None:
                r[gpc] = None
            elif g >= _x(r, gpc):
                r[gpc] = g
                if "MIN" in r:
                    r["MIN"] = m
        return pd.DataFrame(recs, columns=list(df.columns))

    def season_run(self, pid, gp, mins):
        """The games a season row covers: his first `gp`. One short, the game NBA.com's table does not have yet can be
        an earlier one (Dec 2026: Jericho Sims, 15 of 16), so it is the one that leaves the row's own minutes."""
        g = self.games.get(pid) or []
        if gp != len(g) - 1 or not mins:
            return g[:gp]
        tot = sum(x["min"] for x in g)
        i = min(reversed(range(len(g))), key=lambda i: round(abs(tot - g[i]["min"] - mins), 1))
        return g[:i] + g[i + 1:]

    def _add(self, measure, rows):
        """NBA rows for the same player (one a team) as one row."""
        c = {k: sum(FROM_ROW[k](r) if k in FROM_ROW else _x(r, k) for r in rows) for k in COUNTS[measure]}
        out = dict(rows[-1], GP=int(sum(_x(r, "GP") for r in rows)), MIN=sum(_x(r, "MIN") for r in rows))
        return self._fill(measure, out, c)

    @staticmethod
    def _fill(measure, out, c):
        out.update({k: v for k, v in c.items() if not k.startswith("_")})
        out.update({k: f(c) for k, f in RATES.get(measure, {}).items()})
        return out

    # ---------------- his last N games from the day-by-day tables
    def from_games(self, pid, n, measure):
        spec = COUNTS.get(measure)
        days = (self.bundle.get(pid) or [])[-n:]
        if spec is None or len(days) < n:
            return None
        by_date = {g["date"]: g for g in self.games.get(pid) or []}
        run = [by_date.get(d["date"]) for d in days]
        if any(g is None for g in run):
            return None
        c = {}
        for col, src in spec.items():
            vals = [(_div(d[src[0]], d[src[1]]) if d[src[1]] else 0.0 if d[src[0]] is not None else None)
                    if isinstance(src, tuple) else g[src[4:]] if src.startswith("box:") else d[src]
                    for d, g in zip(days, run)]
            if any(v is None for v in vals):
                return None                         # a day NBA.com's table left him out of: not known, not zero
            c[col] = sum(vals)
        out = self._fill(measure, dict(PLAYER_ID=pid, PLAYER_NAME=days[-1]["player"], TEAM_ABBREVIATION=days[-1]["team"],
                                       GP=n, MIN=sum(g["min"] for g in run)), c)
        return self.stamp(out, run)

    # ---------------- a windowed table
    def _table(self, get, name, params):
        try:
            df = get(name, params)
        except Exception:  # noqa: not reachable or not in the upload
            return None
        idc = "CLOSE_DEF_PERSON_ID" if name == "LeagueDashPtDefend" else "PLAYER_ID"
        if df is None or not len(df) or idc not in df.columns or "GP" not in df.columns:
            return None
        out = {}
        for r in df.to_dict("records"):
            out.setdefault(int(r[idc]), r)
        return out

    def _sources(self, name, params, n):
        """(his season rows, [the NBA's rows for this window, then for the others]), {} for a table there is none of"""
        fam = family(name, params)
        key = "last_n_games" if name in ("LeagueDashPtStats", "LeagueDashPlayerStats") else "last_n_games_nullable"
        base = whole_season(params)
        nba = {k: self._table(self.mac, name, {**base, key: k}) or {} for k in (n, *[w for w in WINDOWS if w != n])}
        if fam in COUNTED_IN:
            for k, t in nba.items():
                self._window_games(t, k, self.played(fam, params, n=k) if fam[0] == "defend" else {})
        return self._table(self.answer, name, base) or {}, list(nba.values())

    @staticmethod
    def _window_games(table, k, played):
        """B258: the games a row of the NBA's last-k table really covers, where its own GP leaves games out. Its own GP
        stands when it is k: nobody has more than k of his team's last k. Else the Misc table's, for defended shots.
        Never the Possessions table's for Rebounding: NBA.com's camera windows can be a day apart (Dec 21 2026: Drives
        through the 20th, Possessions through the 19th), and nothing in the row would show it. Else not known."""
        for pid, r in table.items():
            g = played.get(pid, (None, None))[0]
            if _x(r, "GP") != k:
                r["GP"] = g if g is not None and g >= _x(r, "GP") else None

    def window(self, name, params):
        """The table for a windowed request, or None when there is nothing to build it from."""
        fam, n = family(name, params), last_n(params)
        if not self.whole:
            self.whole = self.played(("hustle",), params)
        s, nba = self._sources(name, params, n)
        if not s and not any(nba):
            return None
        idc = "CLOSE_DEF_PERSON_ID" if fam[0] == "defend" else "PLAYER_ID"
        band = None
        if fam[0] == "shots":
            if n not in self.bands:
                self.bands[n] = self._bands(params, n)
            band = self.bands[n]
        rows, used = [], defaultdict(int)
        for pid in sorted(set(s).union(*nba)):
            src, r = self._pick(fam, pid, n, s, nba, band)
            used[src] += 1
            if r is None:
                if fam[0] == "track":                # a row with no numbers: "not known" is not "none of it"
                    rows.append({idc: pid})
                continue
            rows.append(r)
            want = min(n, self.count(pid, int(_x(s[pid], "GP"))) or n) if pid in s else n
            if self.count(pid, int(_x(r, "GP"))) != want:
                self.off.append(f"{name} last {n}, player {pid}: a row of {int(_x(r, 'GP'))} games for a window of {want}")
        self.used[(" ".join(str(x) for x in fam if x), n)] = dict(used)
        cols = [c for c in next(iter(next(t for t in (s, *nba) if t).values())) if c != idc]
        return pd.DataFrame(rows, columns=[idc, *cols, *([] if POSS in cols or fam[0] not in ("track", "misc") else [POSS, PTS])])

    def _pick(self, fam, pid, n, s, nba, band):
        if band is not None:                         # the four defender bands are read together: one choice for all
            src = band.get(pid)
            if src is None:
                return "blank", None
            return ("season", s.get(pid)) if src == -1 else ("nba", nba[src].get(pid))
        if pid in s and 0 < self.count(pid, _x(s[pid], "GP")) <= n:
            return "season", dict(s[pid])
        for t in nba:
            r = t.get(pid)
            if r is None or _x(r, "GP") != n:
                continue
            if fam[0] == "defend":
                return "nba", dict(r)
            run = self.covered(pid, n, _x(r, "MIN"))
            if run:
                return "nba", self.stamp(dict(r), run)
        if fam[0] == "track":
            r = self.from_games(pid, n, fam[1])
            if r is not None:
                return "games", r
        return "blank", None

    def _bands(self, params, n):
        """{player: -1 (his season rows) or the index of the NBA's window whose rows cover his last n games in every
        band he has a row in}. A choice per band could mix games: 0-2 ft from one set, 2-4 ft from another."""
        import ext_fetch as F
        got = [self._sources("LeagueDashPlayerPtShot", {**params, "close_def_dist_range_nullable": b}, n)
               for b in F.DEF_BANDS.values()]
        # a set of games can be used only when all four of its bands came: an absent table is not "no attempts"
        sets = [(-1, [s for s, _ in got])] + [(i, [nba[i] for _, nba in got]) for i in range(len(WINDOWS))]
        out = {}
        for i, four in sets:
            if not all(four):
                continue
            for pid in set().union(*four):
                gps = [_x(t[pid], "GP") for t in four if pid in t]
                if self.count(pid, max(gps)) <= n if i == -1 else all(g == n for g in gps):
                    out.setdefault(pid, i)
        return out

    # ---------------- what the run says about it
    def summary(self):
        if not self.used:
            return ""
        out = []
        for n in WINDOWS:
            tot = defaultdict(int)
            for (t, k), used in self.used.items():
                if k == n:
                    for src, c in used.items():
                        tot[src] += c
            if tot:
                out.append(f"last {n}: " + ", ".join(f"{tot[x]} {x}" for x in ("season", "nba", "games", "blank") if tot[x]))
        return f"tracking windows, player-tables by source ({self.note}): " + "; ".join(out)


# stats per 75 whose season count comes from an NBA tracking or hustle table (see `same_games`)
SAME_GAMES = ("creb75", "rebch75", "rebdef75", "rimc75", "pass75", "drv", "potast", "defl", "cont75", "lbr75", "scrast75")
SHORT = 0.10            # how far under the league's usual share of the touches' possessions a man may be
MAX_SHORT = 0.02        # and how many of the regulars may be (B258: 81 of 361 on Dec 22 2026)


def same_games(cells_by_man):
    """B258: the possessions behind a season rate per 75 are those of the games he played, the ones behind touches per
    75. Read against the league's median share, so a table that is a few days behind for everybody is not a fault: a
    table that leaves out some men's games is. `cells_by_man`: [(name, {stat: {window: (value, possessions)}})]."""
    out = []
    for k in SAME_GAMES:
        x = []
        for name, cells in cells_by_man:
            a, t = (cells.get(k) or {}).get("season"), (cells.get("tch75") or {}).get("season")
            if a and t and a[1] and (t[1] or 0) >= 300:
                x.append((a[1] / t[1], name))
        if len(x) < MIN_N:
            continue
        mid = sorted(x)[len(x) // 2][0]
        off = sorted(v for v in x if v[0] < mid - SHORT)
        if len(off) > MAX_SHORT * len(x):
            out.append(f"{k}: {len(off)} of {len(x)} players' season rate is over too few possessions for the games they "
                       f"played, e.g. {', '.join(f'{n} {100 * v:.0f}%' for v, n in off[:3])} of those behind his touches")
    return out


# ------------------------------------------------------------------ the gate over the files a run wrote
MIN_N = 25              # players a comparison needs before it speaks
RATIO = (0.7, 1.43)     # a regular's last-10 touches per 75 over his season's (Dec 2026: 48 of 270 outside, 0 of 275 fixed)
POSS_RATIO = (0.8, 1.25)


def check(savant_doc, ext_doc, season):
    """The published files, read back. 1: a man with N games or fewer has his season in the window, for every windowed
    stat. 2: touches, passes and rebound chances per 75 in the last ten stand near the season's for nearly everyone
    (drives and potential assists swing too much to say). 3: the possessions behind them are those of his box score's
    last ten, give or take the days the Mac's copy is behind. 4: same_games, for the season's own rates."""
    out, ps = [], savant_doc["data"][season]["players"]
    keys = (ext_doc or {}).get("keys") or []
    ext = (ext_doc or {}).get("players") or {}
    men = []
    bad, rate, shifted = defaultdict(lambda: defaultdict(list)), defaultdict(lambda: [0, 0]), defaultdict(lambda: [0, 0])
    for p in ps:
        m = p.get("m") or {}
        gp = ((m.get("gmsc") or {}).get("season") or {}).get("n")
        if not gp:
            continue
        cells = {k: {w: (c.get("v"), c.get("n")) for w, c in v.items() if isinstance(c, dict)}
                 for k, v in m.items() if isinstance(v, dict)}
        for w, row in (ext.get(str(p["id"])) or {}).items():
            for k, c in zip(keys, row or []):
                if c:
                    cells.setdefault(k, {})[w] = (c[0], c[1])
        men.append((p["name"], cells))
        for n in WINDOWS:
            for k, c in cells.items():
                if gp <= n and len(c) > 1 and c.get(f"l{n}") != c.get("season"):
                    bad[n][k].append(p["name"])
        box = (cells.get("pts") or {}).get("l10")
        for k in ("tch75", "pass75", "rebch75"):
            a, s = (cells.get(k) or {}).get("l10"), (cells.get(k) or {}).get("season")
            if gp <= 10 or not a or not s or not s[0] or not box or (s[1] or 0) < 600 or (box[1] or 0) < 300:
                continue
            for tally, x, (lo, hi) in ((rate, a[0] / s[0], RATIO), (shifted, (a[1] or 0) / box[1], POSS_RATIO)):
                tally[k][0] += 1
                tally[k][1] += not lo <= x <= hi
    for n, ks in sorted(bad.items()):
        top = max(ks, key=lambda k: len(ks[k]))
        out.append(f"last {n}: {len(ks)} stat(s) differ from the season for players with {n} games or fewer, most in {top} "
                   f"({len(ks[top])} players, e.g. {', '.join(ks[top][:3])})")
    for k, (n, off) in rate.items():
        if n >= MIN_N and off > 0.05 * n:
            out.append(f"{k}: {off} of {n} regulars' last-10 rate is far from their season's: the window's games and possessions may not match")
    for k, (n, off) in shifted.items():
        if n >= MIN_N and off > 0.05 * n:
            out.append(f"{k}: {off} of {n} regulars' last-10 possessions are not those of their last ten games")
    return out + same_games(men)
