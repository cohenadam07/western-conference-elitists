"""
cloud_refresh.py — the NBA Savant in-season refresh, run in the cloud (GitHub Actions).

    python3 cloud_refresh.py [season] [--through YYYY-MM-DD] [--out DIR] [--public DIR]

Same outputs as the Mac's publish_current.sh, from data a cloud server can reach:
  * the season in progress from ESPN (espn_source -> espn_tables -> espn_shim), so the
    unchanged engine (refresh_current, projections, teams_engine) runs as it does on the Mac;
  * things that don't change in season from seed/ (the Mac's cache for exactly those tables);
  * value bars from basketball-reference.com and injuries from Sleeper, as before.

The NBA's tracking, Synergy and hustle tables can't be reached from the cloud. The Mac uploads
them when it's awake (export_tracking.py / publish_tracking.sh, branch tracking-data) and
--tracking points here at its latest upload; the engine reads them as if it had fetched them,
so drives, potential assists, self-created, rim protection, deflections, gravity, matchups and
play types come out exactly as on the Mac, as of that upload ("tracking" in the season file).
Without an upload those stats are left null.

ESPN identifies players by its own ids. seed/espn_ids.json maps them to NBA person ids; new
players are matched by name and team against the NBA's player index in the seed and the last
published season file, and the map is saved back so a match is made once.
"""
import argparse
import datetime as dt
import gzip
import io
import json
import os
import re
import sys
import unicodedata

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import savant_config as C  # noqa: E402
import savant_engine as E  # noqa: E402
import espn_source as S  # noqa: E402
import espn_tables as T  # noqa: E402
import espn_shim as SH  # noqa: E402

from zoneinfo import ZoneInfo  # noqa: E402

ET = ZoneInfo("America/New_York")
SEED = os.path.join(HERE, "seed")
IDS = os.path.join(SEED, "espn_ids.json")


# ----------------------------------------------------------------------------- names
def norm(name):
    s = unicodedata.normalize("NFKD", str(name or "")).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[.,'`’\-]", " ", s)
    s = re.sub(r"\b(jr|sr|ii|iii|iv|v)\b", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def read_seed(name, **match):
    """A seed table by endpoint name and parameter match (first hit)."""
    idx = json.load(open(os.path.join(SEED, "index.json")))
    for r in idx:
        if r["name"] == name and all(r["params"].get(k) == v for k, v in match.items()):
            return read_seed_key(r["key"])
    return None


def read_seed_key(key):
    return SH.read_seed_key(SEED, key)


# ----------------------------------------------------------------------------- the player universe
RECENT_YEARS = 3          # an index row counts as a candidate if he played this season or in the last three
MAC_INDEX = "player_index.json.gz"   # the NBA's PlayerIndex for the season, in the Mac's tracking upload


def _index_candidates(idx, year):
    """The rows of a PlayerIndex (historical form) a new ESPN player can be matched against: everyone
    who has played this season, and everyone whose last season was one of the last RECENT_YEARS.

    Until Dec 2026 only the "Season" rows counted: the players who had already played this season
    when the seed was recorded (376 of 5,198). A veteran who signed late or sat the first weeks (Cam
    Thomas, Gabe Vincent, Mason Plumlee) was a "Career" row and never matched; the nba_api package's
    static list, the next fallback, marks all of them inactive in the cloud's version (1.12.0), so they
    were dropped from the box scores, shots and cards (B11). The recent rows of the seed are 881 with
    no two names alike."""
    if idx is None or not len(idx):
        return idx
    keep = pd.Series(False, index=idx.index)
    if "STATS_TIMEFRAME" in idx.columns:
        keep |= idx.STATS_TIMEFRAME == "Season"
    if "TO_YEAR" in idx.columns:
        keep |= pd.to_numeric(idx.TO_YEAR, errors="coerce").fillna(0) >= year - RECENT_YEARS
    return idx[keep]


def mac_index(tracking, season):
    """The NBA's PlayerIndex for the season as the Mac fetched it (export_tracking.py), or None.
    Newer than the seed: it has the players the NBA has added since (two-way and ten-day signings)."""
    if not tracking:
        return None
    p = os.path.join(tracking, MAC_INDEX)
    try:
        man = json.load(open(os.path.join(tracking, "manifest.json")))
        if man.get("season") != season or not os.path.exists(p):
            return None
        return pd.read_json(io.StringIO(gzip.open(p, "rt").read()), orient="split")
    except Exception:  # noqa
        return None


def known_players(season, public_dir, tracking=None):
    """NBA id -> {name, team, ...}: the Mac's latest PlayerIndex, the seed's, the published files and
    the nba_api package's static list, in that order (an earlier source's team wins)."""
    known = {}
    year = int(season[:4])
    for src, idx in (("mac", mac_index(tracking, season)),
                     ("index", read_seed("PlayerIndex", season=season, historical_nullable="1"))):
        idx = _index_candidates(idx, year)
        if idx is None:
            continue
        for r in idx.itertuples(index=False):
            # `current`: on this season's index (has played, or his last season is this one). A name
            # matched only to a recent row (RECENT_YEARS) is used but not saved (build_idmap)
            cur = getattr(r, "STATS_TIMEFRAME", None) == "Season" or int(pd.to_numeric(getattr(r, "TO_YEAR", 0), errors="coerce") or 0) >= year
            known.setdefault(int(r.PERSON_ID), dict(name=f"{r.PLAYER_FIRST_NAME} {r.PLAYER_LAST_NAME}".strip(),
                                                    team=r.TEAM_ABBREVIATION, src=src, current=bool(cur)))
    for fn in ("savant-current.json",):
        p = os.path.join(public_dir, fn)
        if os.path.exists(p):
            d = json.load(open(p))
            for s in d.get("data", {}).values():
                for pl in s.get("players", []):
                    if int(pl["id"]) > 0:
                        known.setdefault(int(pl["id"]), dict(name=pl["name"], team=pl.get("team"), src=fn))
    try:
        from nba_api.stats.static import players as SP
        for pl in SP.get_players():
            if pl.get("is_active"):
                known.setdefault(int(pl["id"]), dict(name=pl["full_name"], team=None, src="static"))
    except Exception:  # noqa
        pass
    return known


def standin_id(eid):
    """The id a player keeps while no NBA id is known for him: minus his ESPN id. NBA ids are
    positive, so the two can't meet; nothing saves it, and a later run with his NBA id replaces it."""
    return -int(eid)


def is_standin(pid):
    try:
        return int(pid) < 0
    except (TypeError, ValueError):
        return False


def build_idmap(games, rosters, known, log=print):
    """ESPN athlete id -> NBA person id. Saved matches first, then name (+ team) matches. A player
    who has played and still has no NBA id is kept under a stand-in id (standin_id): his points stay
    in the box score and the team's totals, he gets no card (the engine's players are the
    PlayerIndex's, and he is not added to it), and the run is flagged (Adam, Dec 8 2026)."""
    saved = json.load(open(IDS)) if os.path.exists(IDS) else {}
    by_name = {}
    for pid, k in known.items():
        by_name.setdefault(norm(k["name"]), []).append((pid, k.get("team"), k.get("src"), k.get("current", True)))
    espn = {}
    for g in games:
        for b in g["players"]:
            espn[b["eid"]] = (b["name"], b["team"])
    for eid, r in rosters.items():
        espn.setdefault(eid, (r["name"], r["team"]))
    idmap, unmatched, new, unsaved = {}, [], [], set()
    for eid, (name, team) in espn.items():
        if eid in saved:
            idmap[eid] = int(saved[eid])
            continue
        cands = by_name.get(norm(name), [])
        if len(cands) > 1:
            same = [c for c in cands if c[1] == team]
            cands = same if len(same) == 1 else cands
        if len(cands) == 1:
            idmap[eid] = int(cands[0][0])
            if not cands[0][3]:
                # matched only to a player not on this season's index (last played in the last
                # RECENT_YEARS): right for a veteran back from a gap (Cam Thomas), wrong for a rookie
                # who shares a retired player's name while the index is stale. Used, not saved, so
                # the next run with a fresher index matches again (reviewer, Dec 8 2026)
                unsaved.add(eid)
            new.append(f"{name} ({team}) -> {cands[0][0]} [{cands[0][2]}{'' if cands[0][1] in (team, None) else ', last listed ' + str(cands[0][1])}"
                       f"{'' if cands[0][3] else ', not on this season index: not saved'}]")
        else:
            unmatched.append((eid, name, team, len(cands)))
    if new:
        log(f"  {len(new)} new ESPN id match(es), saved to seed/espn_ids.json: " + "; ".join(new[:20]))
    # persist what was matched (never overwrite a saved match; never save a stand-in)
    merged = dict(saved)
    merged.update({k: v for k, v in idmap.items() if k not in saved and k not in unsaved})
    os.makedirs(SEED, exist_ok=True)
    json.dump(dict(sorted(merged.items())), open(IDS, "w"), indent=0)
    played = {b["eid"] for g in games for b in g["players"] if not b["dnp"]}
    miss_played = [u for u in unmatched if u[0] in played]
    for eid, _, _, _ in miss_played:
        idmap[eid] = standin_id(eid)
    if miss_played:
        log(f"  ESPN ids with no NBA id ({len(miss_played)} who have played), kept under a stand-in id with no card: "
            + ", ".join(f"{n} ({t}, ESPN {e})" for e, n, t, _ in miss_played[:12]))
    return idmap, unmatched, miss_played


def last_cards(public_dir):
    """{NBA id: what his newest published card says about the man himself}: first season, birthdate, college, height,
    weight. From the archive; from the season in progress only for a man the archive doesn't have. ESPN's rosters list
    only the men on one today, and count seasons their own way (first_season)."""
    out = {}
    for fn in ("savant-data.json", "savant-current.json"):
        p = os.path.join(public_dir, fn)
        if not os.path.exists(p):
            continue
        with open(p) as fh:
            d = json.load(fh).get("data", {})
        archive = set(out)
        for s in sorted(d):
            for pl in d[s].get("players", []):
                if not isinstance(pl["id"], int) or pl["id"] <= 0 or pl["id"] in archive:
                    continue
                size = lambda k: (((pl.get("m") or {}).get(k) or {}).get("season") or {}).get("v")  # noqa: E731
                out[pl["id"]] = dict(from_year=int(s[:4]) - pl["exp"] + 1 if pl.get("exp") else None, season=s,
                                     exp=pl.get("exp"), birthdate=pl.get("birthdate"), college=pl.get("college"),
                                     height=size("height"), weight=size("strength"), archive=fn == "savant-data.json")
    return out


def first_season(season, exp, card=None):
    """The year his first NBA season began, for the card's "Year N" (B259). His finished seasons' cards say it, on the NBA's
    count. ESPN's `experience.years` is for a man with none: 0 for a rookie, then the number of the season he is in (a
    second-year man is 2), so `season - years` made every other man a year too old in the league: Kon Knueppel's second
    season read "Year 3", and 84 cards of 2026-27 were one too high."""
    if card and card.get("from_year") and (card["archive"] or exp is None):
        return card["from_year"]
    return None if exp is None else int(season[:4]) - max(0, int(exp) - 1)


def player_index(season, games, rosters, idmap, known, cards=None):
    """The NBA's PlayerIndex (historical form) for the season, kept current from ESPN:
      * STATS_TIMEFRAME is "Season" for everyone who has played this season (the engine's
        player list), "Career" for everyone else;
      * ROSTER_STATUS is 1 for everyone on a roster now (the projections' player list);
      * TEAM_ABBREVIATION / TEAM_ID is the roster he is on now, else the team of his latest
        game (a waived player, or a two-way man ESPN's roster pages leave out). Roster first,
        so a player traded today reads as his new team before he has played for it.
    Rows come from the seed (the NBA's own index: names, positions, draft slot); players
    signed since the seed are added from ESPN's rosters."""
    idx = read_seed("PlayerIndex", season=season, historical_nullable="1")
    cols = ["PERSON_ID", "PLAYER_LAST_NAME", "PLAYER_FIRST_NAME", "TEAM_ID", "TEAM_ABBREVIATION",
            "POSITION", "FROM_YEAR", "TO_YEAR", "DRAFT_NUMBER", "ROSTER_STATUS", "STATS_TIMEFRAME"]
    idx = idx.copy() if idx is not None else pd.DataFrame(columns=cols)
    team_ids = nba_team_ids()
    latest, played = {}, set()
    for g in sorted(games, key=lambda g: g["date"]):
        for b in g["players"]:
            if not b["dnp"] and b["eid"] in idmap:
                latest[idmap[b["eid"]]] = b["team"]
                played.add(idmap[b["eid"]])
    rostered = {}
    for eid, r in rosters.items():
        if eid in idmap:
            rostered[idmap[eid]] = r["team"]
    espn_pos = {"PG": "G", "SG": "G", "G": "G", "SF": "F", "PF": "F", "F": "F", "C": "C",
                "G-F": "G-F", "F-G": "F-G", "F-C": "F-C", "C-F": "C-F"}
    have = set(int(p) for p in idx.PERSON_ID) if len(idx) else set()
    new = []
    for eid, r in rosters.items():
        pid = idmap.get(eid)
        if pid is None or pid in have or is_standin(pid):     # a stand-in gets no row: no card
            continue
        first, _, last = (r["name"] or "").partition(" ")
        new.append(dict(PERSON_ID=pid, PLAYER_FIRST_NAME=first, PLAYER_LAST_NAME=last,
                        POSITION=espn_pos.get(r.get("pos") or "", "F"),
                        FROM_YEAR=first_season(season, r.get("exp") or 0, (cards or {}).get(pid)), TO_YEAR=int(season[:4]),
                        DRAFT_NUMBER=None))
        have.add(pid)
    if new:
        idx = pd.concat([idx, pd.DataFrame(new)], ignore_index=True)
    pid = idx.PERSON_ID.astype(int)
    team = pid.map(lambda p: rostered.get(p) or latest.get(p))
    idx.loc[team.notna(), "TEAM_ABBREVIATION"] = team[team.notna()]
    idx.loc[team.notna(), "TEAM_ID"] = team[team.notna()].map(team_ids)
    idx["STATS_TIMEFRAME"] = pid.map(lambda p: "Season" if p in played else "Career")
    # Rostered: on an ESPN roster, or rostered in the NBA's index and unknown to ESPN (ESPN's
    # roster pages leave out some two-way players). A player ESPN knows who is on no roster
    # has been waived.
    seed_rostered = set(pid[idx.get("ROSTER_STATUS", pd.Series(dtype=float)).fillna(0).astype(float) == 1]) \
        if "ROSTER_STATUS" in idx.columns else set()
    known_to_espn = set(idmap.values())
    on_roster = set(rostered) | {p for p in seed_rostered if p not in known_to_espn}
    idx["ROSTER_STATUS"] = pid.map(lambda p: 1 if p in on_roster else None)
    return idx, new


def bio_table(season, rosters, idmap, cards=None):
    bio = read_seed("LeagueDashPlayerBioStats", season=season)
    bio = bio.copy() if bio is not None else pd.DataFrame(columns=["PLAYER_ID", "PLAYER_HEIGHT_INCHES", "PLAYER_WEIGHT", "AGE"])
    have = set(int(p) for p in bio.PLAYER_ID) if len(bio) else set()
    ref = dt.date(int(season[:4]) + 1, 2, 1)
    rows = []
    for eid, r in rosters.items():
        pid = idmap.get(eid)
        if pid is None or pid in have or is_standin(pid):
            continue
        age = 0
        if r.get("dob"):
            y, m, d = (int(x) for x in r["dob"][:10].split("-"))
            age = int((ref - dt.date(y, m, d)).days / 365.25)
        rows.append(dict(PLAYER_ID=pid, PLAYER_HEIGHT_INCHES=r.get("height") or 0,
                         PLAYER_WEIGHT=r.get("weight") or 0, AGE=age))
        have.add(pid)
    # B260: a man waived since he last played is on no roster. His last card has his height, weight and birthdate.
    for pid in sorted(set(idmap.values()) - have):
        c = (cards or {}).get(pid)
        if c and (c["height"] or c["weight"] or c["birthdate"]):
            rows.append(dict(PLAYER_ID=pid, PLAYER_HEIGHT_INCHES=c["height"] or 0, PLAYER_WEIGHT=c["weight"] or 0,
                             AGE=int(E._age_from_birthdate(c["birthdate"], ref)) if c["birthdate"] else 0))
    if rows:
        bio = pd.concat([bio, pd.DataFrame(rows)], ignore_index=True)
    return bio


def nba_team_ids():
    from nba_api.stats.static import teams as ST
    return {t["abbreviation"]: t["id"] for t in ST.get_teams()}


def schedule_table(season, log=print):
    """ScheduleLeagueV2's frame 0 (the columns projections and teams_engine read) from ESPN's
    team schedules: every regular-season game, played or not."""
    teams = S._get(f"{S.BASE}/teams")["sports"][0]["leagues"][0]["teams"]
    year = int(season[:4]) + 1
    rows = {}
    for t in teams:
        tid = t["team"]["id"]
        d = S._get(f"{S.BASE}/teams/{tid}/schedule?season={year}&seasontype=2")
        for e in d.get("events", []):
            comp = e["competitions"][0]
            sides = {c["homeAway"]: S.nba_abbr(c["team"]["abbreviation"]) for c in comp["competitors"]}
            when = dt.datetime.fromisoformat(e["date"].replace("Z", "+00:00")).astimezone(ET)
            rows[e["id"]] = dict(gameId="002" + str(e["id"])[-7:].zfill(7), espnId=e["id"],
                                 gameDateEst=when.strftime("%Y-%m-%dT00:00:00Z"),
                                 gameDate=when.strftime("%m/%d/%Y 00:00:00"),
                                 homeTeam_teamTricode=sides.get("home"), awayTeam_teamTricode=sides.get("away"))
    df = pd.DataFrame(list(rows.values())).sort_values("gameDateEst").reset_index(drop=True)
    log(f"  ESPN schedule: {len(df)} games")
    return df


# ----------------------------------------------------------------------------- CommonPlayerInfo for new players
def install_player_info(shim, rosters, idmap, season, cards=None):
    """CommonPlayerInfo for a player the seed doesn't have (signed since): from ESPN's roster, and from his last card
    for his first season (first_season) and whatever ESPN doesn't say (B260: a waived man is on no ESPN roster)."""
    rev = {v: k for k, v in idmap.items()}
    orig = shim.seed

    def seed(name, params, frames):
        try:
            return orig(name, params, frames)
        except SH.NotInCloud:
            if name != "CommonPlayerInfo":
                raise
            pid = int(params["player_id"])
            r = rosters.get(rev.get(pid), {})
            card = (cards or {}).get(pid) or {}
            dob = r.get("dob") or card.get("birthdate")
            df = pd.DataFrame([dict(PERSON_ID=pid, BIRTHDATE=dob[:10] + "T00:00:00" if dob else None,
                                    SCHOOL=r.get("college") or card.get("college"),
                                    FROM_YEAR=first_season(season, r.get("exp"), card))])
            return {fr: df for fr in frames}
    shim.seed = seed


# ----------------------------------------------------------------------------- the gates
BOX_ALLOW = os.path.join(SEED, "box_gate_allow.json")


def box_allow():
    """{ESPN gid: why}: games a person has looked at and accepted although their box score and ESPN's
    final disagree (ESPN's own box wrong, say). Each one still alarms on every run, so the light stays
    red until it is removed; it only lets the rest of the season publish (review, Dec 8 2026)."""
    try:
        return {str(k): str(v) for k, v in json.load(open(BOX_ALLOW)).items()}
    except FileNotFoundError:
        return {}


def box_gate(games, tables):
    """Every team-game: the players' points in the box score the site is built from (tables.player_games,
    stand-ins included) against ESPN's own final score (normalize's "final"). -> the mismatches.

    Before Dec 2026 a player with no NBA id was dropped from the box, and 18 team-games of 2026-27
    came up 91 points short of their finals with nothing to say so (B11: UTA at POR, Dec 3, 92 of 109).
    A game with no final score from ESPN counts as a mismatch: it can't be checked."""
    pg = tables.player_games()
    have = {}
    if len(pg):
        for (gid_, team), pts in pg.groupby(["GAME_ID", "TEAM_ABBREVIATION"])["PTS"].sum().items():
            have[(str(gid_), team)] = float(pts)
    bad = []
    for g in games:
        fin = g.get("final") or {}
        for team in (g["home"], g["away"]):
            box = have.get((str(g["gid"]), team), 0.0)
            if team not in fin or abs(box - fin[team]) > 0.5:
                bad.append(dict(gid=str(g["gid"]), date=g["date"], team=team, box=int(box), final=fin.get(team)))
    return bad


def alarm(msg):
    """Something the run published but Adam must hear about: an ::error:: in the log, and a line in
    $SAVANT_ALARMS, which turns the job (and its Control Room light) red after the publish
    (basketball-savant-cloud.yml, step "Alarms")."""
    print(f"::error::{msg}")
    path = os.environ.get("SAVANT_ALARMS")
    if path:
        with open(path, "a") as fh:
            fh.write(msg + "\n")


# ----------------------------------------------------------------------------- main
def prepare(season, cache_dir, public_dir, through=None, games=None, log=print, tracking=None, rosters=None):
    if games is None:
        games = S.fetch_season(season, cache_dir, through=through, log=log)
    if through:
        games = [g for g in games if g["date"] <= through.isoformat()]
    if rosters is None:
        log("  ESPN rosters ...")
        rosters = S.rosters()
    known = known_players(season, public_dir, tracking=tracking)
    idmap, unmatched, standins = build_idmap(games, rosters, known, log=log)
    names = {pid: k["name"] for pid, k in known.items()}
    tables = T.SeasonTables(season, games, {k: v for k, v in idmap.items()}, nba_team_ids(), names=names, log=log)
    cards = last_cards(public_dir)
    tables.player_index, new = player_index(season, games, rosters, idmap, known, cards)
    if new:
        log(f"  {len(new)} player(s) added since the seed: " + ", ".join(
            f"{n['PLAYER_FIRST_NAME']} {n['PLAYER_LAST_NAME']}" for n in new[:10]))
    tables.bio = bio_table(season, rosters, idmap, cards)
    tables.ages = {int(r.PLAYER_ID): r.AGE for r in tables.bio.itertuples(index=False)}
    tables.standins = standins
    tables.cards = cards
    return games, tables, rosters, idmap


def shots_through(doc, season, tables, out_dir, alarm):
    """B588: while the Mac's upload is behind, every man's box-score shots through its last day, for blank_gate to hold
    the shot splits that stop there to. Without the file the gate goes back to holding the splits to each other, which
    raises its own alarm for anyone who first shot after that day."""
    try:
        import ext_files as XFL
        import split_days as SD
        day = SD.behind(doc)
        if day:
            pg = tables.player_games()
            XFL.write(SD.path(out_dir), SD.shots_through(season, day, zip(pg.PLAYER_ID, pg.GAME_DATE, pg.FGA)))
            print(f"  shot splits: dribbles, touch time and shot clock stop at the Mac's last upload ({day}); held to the box scores through it")
    except Exception as e:  # noqa
        alarm(f"shot splits: no box-score shots to hold them to ({repr(e)[:160]})")


def blank_gate(doc, season, out_dir, alarm):
    """B45: a stat with last-N values and (almost) no season values was lost on the way; the season window holds
    every game the others do. Reads the files this run just wrote under out_dir. Published either way: the alarm
    says which, and a failure of the check itself is an alarm too, never a failed refresh."""
    try:
        import blank_windows as BW
        import ext_files as XFL
        import split_days as SD
        rd = lambda p: json.load(open(p)) if os.path.exists(p) else None  # noqa: E731
        for msg in BW.check(doc, rd(XFL.season_path(out_dir, season)), rd(XFL.panels_path(out_dir, season)), season,
                            rd(SD.path(out_dir))):
            alarm(f"blank season window: {msg}")
    except Exception as e:  # noqa
        alarm(f"blank season window: the check failed ({repr(e)[:160]})")


def defender_gate(doc, season, out_dir, alarm):
    """B140: the closest-defender split and Self-creation are two code paths over the same NBA bands, and both
    divide by the shots that have a defender distance. Reads the files this run just wrote under out_dir.
    Published either way; a failure of the check itself is an alarm too, never a failed refresh."""
    try:
        import defender_check as DC
        import ext_files as XFL
        p = XFL.panels_path(out_dir, season)
        if not os.path.exists(p):
            alarm(f"closest-defender check: this run wrote no shot-splits panels ({p})")
            return
        for msg in DC.check(doc, json.load(open(p)), season):
            alarm(msg)
    except Exception as e:  # noqa
        alarm(f"closest-defender check failed ({repr(e)[:160]})")


def windows_gate(doc, season, out_dir, alarm, win=None):
    """track_windows.py (B212): a player's last 10, 25 and 75 are his own last games in every tracking stat, counts and
    possessions alike. `win`: the shim's track_windows.Windows, whose rows are checked too. Published either way; a
    failure of the check itself is an alarm too, never a failed refresh."""
    try:
        import track_windows as TW
        if win is not None:
            if win.summary():
                print(f"  {win.summary()}")
            if win.used and not win.bundle:
                print(f"::warning::tracking windows: {win.note}; a player whose last games aren't an NBA row has no value there")
            for t in sorted(set(getattr(win, "uncounted", ()))):
                alarm(f"tracking windows: the {t} table leaves games out of its games played, and the table that counts "
                      "them all is not in the upload; his whole season's possessions were used (B258)")
            if win.off:
                alarm(f"tracking windows: {len(win.off)} row(s) that don't cover the player's window, e.g. {'; '.join(win.off[:3])}")
        import ext_files as XFL
        p = XFL.season_path(out_dir, season)
        for msg in TW.check(doc, json.load(open(p)) if os.path.exists(p) else None, season):
            alarm(f"tracking windows: {msg}")
    except Exception as e:  # noqa
        alarm(f"tracking windows: the check failed ({repr(e)[:160]})")


def cards_gate(doc, season, cards, alarm):
    """B259, B260: a card's "Year N" is his last season's plus the years between, and nobody is age 0 or without the
    age his earlier cards give. Published either way; a failure of the check itself is an alarm too."""
    try:
        year, off, ages = int(season[:4]), [], []
        for p in doc["data"][season]["players"]:
            c = cards.get(p["id"])
            if c and c["archive"] and c["exp"] and c["season"] < season and p.get("exp") != c["exp"] + year - int(c["season"][:4]):
                off.append(f"{p['name']} Year {p.get('exp')}, Year {c['exp']} in {c['season']}")
            if p.get("age") == 0 or (p.get("age") is None and c and c["birthdate"]):
                ages.append(f"{p['name']} {p.get('age')}")
        if off:
            alarm(f"years in the league: {len(off)} card(s) of {season} don't follow from his last season, e.g. {'; '.join(off[:4])}")
        if ages:
            alarm(f"age: {len(ages)} card(s) of {season} with none or 0, e.g. {', '.join(ages[:4])}")
    except Exception as e:  # noqa
        alarm(f"years and ages: the check failed ({repr(e)[:160]})")


FANTASY_POSITIONS = ("Guard", "Wing", "Forward", "Center")     # the Fantasy tab's filter (public/savant-fantasy.js)


def fantasy_gate(alarm, proj, doc, season):
    """B261: every position the Fantasy tab filters by has players, and a man's position there is the one on his card."""
    try:
        men = proj["players"]
        have = {p["pos"] for p in men.values()}
        gone = [g for g in FANTASY_POSITIONS if g not in have]
        if men and (gone or have - set(FANTASY_POSITIONS)):
            alarm(f"fantasy positions: nobody is a {' or '.join(gone) or '-'}; labels in the file: {', '.join(sorted(have))}")
        card = {str(p["id"]): p["pos"] for p in ((doc or {}).get("data", {}).get(season) or {}).get("players", [])}
        off = [p["name"] for i, p in men.items() if card.get(str(i), p["pos"]) != p["pos"]]
        if off:
            alarm(f"fantasy positions: {len(off)} player(s) with another position than their card, e.g. {', '.join(off[:4])}")
        if proj.get("no_salaries"):
            alarm(f"fantasy availability: no salaries for {', '.join(proj['no_salaries'])}, so a season a paid man missed "
                  "is left out of his availability instead of counting as 0 of 82 (B372)")
    except Exception as e:  # noqa
        alarm(f"fantasy positions: the check failed ({repr(e)[:160]})")


def shares_gate(alarm, season, players=None, out_dir=None, teams=None):
    """playtype_shares.py (B214, B217): a team's play-type shares add to about 100, nobody's to more, and a share is
    never 0 beside real possessions. `players`: the season's list, with the panels under `out_dir`; `teams`: the
    path of the team file. Published either way."""
    try:
        import ext_files as XFL
        import playtype_shares as PS
        panels = XFL.panels_path(out_dir, season) if out_dir else None
        msgs = PS.check_players([(p["name"], p.get("pt")) for p in players or []], "offense")
        if panels and os.path.exists(panels):
            who = {str(p["id"]): p["name"] for p in players or []}
            msgs += PS.check_players([(who.get(i, i), (v or {}).get("dpt"))
                                      for i, v in json.load(open(panels))["players"].items()], "defense")
        if teams:
            msgs += PS.check_teams(json.load(open(teams))["data"][season]["teams"])
        if msgs:
            alarm(f"play-type shares: {len(msgs)} problem(s): " + "; ".join(msgs[:6]))
    except Exception as e:  # noqa
        alarm(f"play-type shares: the check failed ({repr(e)[:160]})")


def starts_gate(alarm, season, players, out_dir, teams):
    """starts_check.py: ten starts a game, against the games in the team table, for WCE Lab's Role filter. Starts that
    don't add up are an alarm; a source that is only behind is amber. Published either way: the site hides the filter
    on the same test, and a failure of the check itself is an alarm too."""
    try:
        import ball_screens
        import ext_files as XFL
        import starts_check as SC
        games = sum(t["gp"] for t in json.load(open(teams))["data"][season]["teams"]) / 2
        bad, late = SC.check(json.load(open(XFL.season_path(out_dir, season))), players, games)
        if bad:
            alarm(f"starts: {bad}")
        elif late:
            ball_screens.warn(f"starts: {late}")
        else:
            print(f"  starts check: they add up to the {games:g} games played")
    except Exception as e:  # noqa
        alarm(f"starts: the check failed ({repr(e)[:160]})")


def floor_gate(tables, alarm):
    """B154: a man ESPN's box gives 2 minutes or more, whom the plays name, with under 30 seconds in the stints
    (espn_tables.floor_gaps): the stints dropped him, and his play-by-play stats, on/off and lineups are short.
    Published either way; a failure of the check itself is an alarm too."""
    try:
        gaps = [x for pg in tables.parsed for x in T.floor_gaps(pg)]
        if gaps:
            alarm(f"{len(gaps)} player-game(s) where ESPN's box has 2+ minutes and the plays name the man, but the "
                  "stints put him on the floor under 30 seconds: " + "; ".join(
                      f"{n} ({t}, ESPN game {gid}, {d}): {m:g} min in the box, {sec} s in the stints" for gid, d, n, t, m, sec, _ in gaps[:10]))
        else:
            print(f"  floor check: every man with 2+ box minutes whom the plays name is on the floor ({len(tables.parsed)} games)")
    except Exception as e:  # noqa
        alarm(f"floor check failed ({repr(e)[:160]})")


def sat_gate(tables, alarm):
    """B159: a man ESPN's box has not playing whom the stints put on the floor, though no play but a substitution
    names him (espn_tables.sat_gaps): a substitution named the wrong man, and his team's fives are wrong from there.
    Published either way; a failure of the check itself is an alarm too."""
    try:
        gaps = [x for pg in tables.parsed for x in T.sat_gaps(pg)]
        if gaps:
            alarm(f"{len(gaps)} player-game(s) where ESPN's box has a man not playing and the stints put him on the "
                  "floor: " + "; ".join(f"{n} ({t}, ESPN game {gid}, {d}): {sec} s in the stints" for gid, d, n, t, sec in gaps[:10]))
        else:
            print(f"  did-not-play check: no man the box has not playing is on the floor ({len(tables.parsed)} games)")
    except Exception as e:  # noqa
        alarm(f"did-not-play check failed ({repr(e)[:160]})")


def halves_gate(tables, alarm):
    """B155: a substitution ESPN logged with one name blank that the plays could not settle, in a team whose stint
    minutes then miss the box by more than a minute (espn_tables.unsettled_halves): that team's fives may be
    wrong from there. Published either way; a failure of the check itself is an alarm too."""
    try:
        bad = [x for pg in tables.parsed for x in T.unsettled_halves(pg)]
        if bad:
            alarm(f"{len(bad)} substitution(s) with a blank name the plays could not settle, and the team's minutes "
                  "miss the box: " + "; ".join(
                      f"{t}, ESPN game {gid} ({d}), period {per} at {clk:g} s: "
                      + ", ".join(f"{n} {s} stint min of {m:g}" for n, m, s in off[:3]) for gid, d, t, per, clk, off in bad[:10]))
        else:
            print(f"  blank-name substitutions: every one settled, or the minutes match the box ({len(tables.parsed)} games)")
    except Exception as e:  # noqa
        alarm(f"blank-name substitution check failed ({repr(e)[:160]})")


def minutes_gate(tables, alarm):
    """B156: a man whose stint minutes miss ESPN's box by more than 3 minutes (espn_tables.minutes_gaps): the fives
    are wrong somewhere in his game, and his play-by-play stats, on/off and lineups with them. Published either
    way; a failure of the check itself is an alarm too."""
    try:
        fixed = [pg for pg in tables.parsed if pg.get("repairs")]
        if fixed:       # B158: changes the plays allow, made where ESPN's box minutes agree
            print(f"  substitutions read again where ESPN's box agrees (B158): {sum(len(pg['repairs']) for pg in fixed)}"
                  f" in {len(fixed)} game(s)")
        gaps = [x for pg in tables.parsed for x in T.minutes_gaps(pg)]
        if gaps:
            alarm(f"{len(gaps)} player-game(s) whose stint minutes miss ESPN's box by more than 3 minutes: " + "; ".join(
                f"{n} ({t}, ESPN game {gid}, {d}): {m:g} min in the box, {s:g} in the stints" for gid, d, n, t, m, s in gaps[:10]))
        else:
            print(f"  minutes check: every man's stint minutes are within 3 of ESPN's box ({len(tables.parsed)} games)")
    except Exception as e:  # noqa
        alarm(f"minutes check failed ({repr(e)[:160]})")


def rebounds_gate(shim, alarm):
    """B539, B540: five men on the floor share all of their team's rebounds, so the minutes-weighted mean of "Share of
    team rebounds" is 20% (19.9 in every season of the NBA's own tables, 17.2 while team rebounds were in the total);
    and a team's ORB% is on the same basis as its men's: every rebound, the team's own included. Published either
    way; a failure of the check itself is an alarm too."""
    try:
        u = shim.player_usage(None)
        mean = 100 * float((u.PCT_REB * u.MIN).sum() / u.MIN.sum()) if len(u) and u.MIN.sum() else None
        if mean is None or not 19.5 <= mean <= 20.5:
            alarm(f"share of team rebounds: the minutes-weighted mean is {mean if mean is None else round(mean, 2)}%, and five men must share 100 (19.5 to 20.5)")
        ff = shim.b_LeagueDashTeamStats({"measure_type_detailed_defense": "Four Factors"}, [0])[0].set_index("TEAM_ABBREVIATION")
        tally = {}
        for pg in shim.t.parsed:
            h, a = pg["g"]["home"], pg["g"]["away"]
            for st in pg["stints"]:
                for t, o in ((h, a), (a, h)):
                    x = tally.setdefault(t, [0.0, 0.0])
                    x[0] += st.t[t]["oreb"]
                    x[1] += st.t[o]["dreb"]
        off = [f"{t} {100 * ff.OREB_PCT[t]:.1f} against {100 * o / (o + d):.1f}" for t, (o, d) in sorted(tally.items())
               if o + d and abs(ff.OREB_PCT[t] - o / (o + d)) > 0.005]
        if off:
            alarm(f"team ORB% is off the floor's own count for {len(off)} team(s): " + "; ".join(off[:6]))
        if mean is not None and 19.5 <= mean <= 20.5 and not off:
            print(f"  rebound check: men's shares average {mean:.2f}% (20 is whole), and {len(tally)} teams' ORB% match the plays")
    except Exception as e:  # noqa
        alarm(f"rebound check failed ({repr(e)[:160]})")


def report_short(log, alarm):
    """B45: a mirror answer with fewer numbers than the Mac's copy was set aside (espn_shim); the data is right
    tonight, but the fallback for a night the Mac is off is broken, so it is an alarm."""
    short = sorted({x for x in log if x.startswith("mirror short")})
    if short:
        alarm("the public mirror answered with fewer columns than the Mac's copy, so the Mac's was used: "
              + "; ".join(x.split(" ", 2)[2] for x in short))
    # fewer players over the same games: the Mac's copy answered in full, so a note, not an alarm
    gone = sorted({x for x in log if x.startswith("mirror missing")})
    if gone:
        print("::warning::the public mirror lacked players the Mac's copy has, so the Mac's was used: "
              + "; ".join(x.split(" ", 2)[2] for x in gone))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("season", nargs="?", default=C.SEASON)
    ap.add_argument("--through")
    ap.add_argument("--cache", default=os.path.join(HERE, ".espn-cache"))
    ap.add_argument("--public", default=os.path.join(HERE, "..", "..", "public"))
    ap.add_argument("--skip", default="", help="comma list: projections,teams")
    ap.add_argument("--tracking", default=None, help="the Mac's tracking-table upload (branch tracking-data)")
    a = ap.parse_args()
    season = a.season
    through = dt.date.fromisoformat(a.through) if a.through else None
    print(f"=== cloud refresh {season} ({dt.datetime.now(dt.timezone.utc):%Y-%m-%d %H:%M} UTC) ===")
    tracking = None
    if a.tracking and os.path.exists(os.path.join(a.tracking, "manifest.json")):
        man = json.load(open(os.path.join(a.tracking, "manifest.json")))
        if man.get("season") == season:
            tracking = a.tracking
            print(f"  tracking tables from the Mac: through {man.get('through')} (uploaded {man.get('generated')})")
        else:
            print(f"  the Mac's tracking upload is for {man.get('season')}, not {season}: not used")
    else:
        man = {}
        print("  no tracking upload from the Mac yet")
    games, tables, rosters, idmap = prepare(season, os.path.join(a.cache, season), a.public, through, tracking=tracking)
    if not games:
        print("  no regular-season games yet")
    bad = box_gate(games, tables)
    allow = box_allow()
    for b in [b for b in bad if b["gid"] in allow]:
        alarm(f"box score {b['team']} in ESPN game {b['gid']} ({b['date']}): players' points {b['box']}, final score "
              f"{b['final']}; published anyway, accepted in seed/box_gate_allow.json: {allow[b['gid']]}")
    bad = [b for b in bad if b["gid"] not in allow]
    if bad:
        for b in bad[:20]:
            print(f"::error::box score {b['team']} in ESPN game {b['gid']} ({b['date']}): players' points {b['box']}, final score {b['final']}")
        print(f"::error::{len(bad)} team-game(s) whose box score does not add up to ESPN's final score; nothing published")
        return 5
    print(f"  box-score gate: every team-game's player points equal ESPN's final score ({2 * len(games)} team-games)")
    floor_gate(tables, alarm)
    sat_gate(tables, alarm)
    halves_gate(tables, alarm)
    minutes_gate(tables, alarm)
    if tables.standins:
        alarm(f"{len(tables.standins)} player(s) with no NBA id kept under a stand-in id, no card: "
              + ", ".join(f"{n} ({t}, ESPN {e})" for e, n, t, _ in tables.standins))
    try:
        tables.schedule = schedule_table(season)
    except Exception as e:  # noqa
        print(f"  schedule: failed ({repr(e)[:80]})")
    # The public mirror of NBA tracking (gabriel1200/site_Data) answers the NBA-only tables it
    # covers when the Mac's copy is missing or older (Adam, Oct 26 2026: Mac first, mirror second).
    mir = None
    if os.environ.get("SAVANT_NO_MIRROR") != "1":
        try:
            import mirror as MI
            mir = MI.Mirror(season)
            print(f"  public mirror: last updated {mir.updated or 'unknown'}")
        except Exception as e:  # noqa
            print(f"  public mirror: unavailable ({repr(e)[:80]})")
    shim = SH.install(season, tables, SEED, tracking_dir=tracking, mirror=mir,
                      mac_through=(man or {}).get("through") if tracking else None)
    install_player_info(shim, rosters, idmap, season, tables.cards)
    # October 2026 additions: the cloud builds every family; the play-by-play one counts
    # straight from the ESPN games already parsed for the tables above.
    import ext_engine as XE
    import ext_fetch as XF
    import ext_pbp as XP
    XE.LANE = "cloud"
    XF.DEFBOX_GAME_IDS = lambda s: (man or {}).get("defbox_games", []) if tracking else []

    def _pbp(s):
        out = {}
        for x in tables.parsed:
            for eid, cnt in XP.game_counts(x["g"], x).items():
                nid = tables.idmap.get(str(eid))
                if nid is None:
                    continue
                t = out.setdefault(nid, {})
                for k, v in cnt.items():
                    t[k] = t.get(k, 0.0) + v
        return out
    XE.PBP_SOURCE = _pbp
    # RAPM: fit on the same parsed games, checked by a second calculation; a failed check keeps the last published
    # numbers and raises the alarm (rapm_live.py)
    import rapm_live
    XE.RAPM_SOURCE = rapm_live.Live(tables, alarm, stale=E.STALE_USED)

    # How good the shots each man's assists made were (playmaking.py): ESPN's passer on every basket, and the Mac's
    # openness totals, or the site's own last ones when the upload has none.
    import playmaking as PM
    import ball_screens as BSW

    def _box_ast():
        out = {}
        for x in tables.parsed:
            for r in x["g"]["players"]:
                nid = tables.idmap.get(str(r["eid"]))
                if nid is not None and r.get("ast"):
                    out[nid] = out.get(nid, 0) + int(r["ast"])
        return out
    XE.PLAYMAKING_SOURCE = PM.Live(shim.shot_rows, _box_ast, lambda: tables.names, tracking, alarm, warn=BSW.warn,
                                    site=os.path.join(a.public, "savant-ext", "playmaking"))

    import refresh_current as R
    rc = R.main(season)
    if rc == 0 and os.path.exists(R.OUT):
        # Say where the numbers came from (the Mac's runs wrote "nba_api+br").
        d = json.load(open(R.OUT))
        d["source"] = "espn+br"
        # Tracking, Synergy, hustle and matchup stats come from the Mac's last upload: say
        # which games they cover, so a stale panel can be told apart from a fresh one.
        if tracking:
            d["tracking"] = {"through": man.get("through"), "uploaded": man.get("generated")}
        import safe_io
        safe_io.write_text(R.OUT, R.strict_json(d))
        shots_through(d, season, tables, "out", alarm)
        blank_gate(d, season, "out", alarm)
        defender_gate(d, season, "out", alarm)
        windows_gate(d, season, "out", alarm, shim._win)
        rebounds_gate(shim, alarm)
        shares_gate(alarm, season, d["data"][season]["players"], "out")
        cards_gate(d, season, tables.cards, alarm)
    if SH.LOG:
        un = sorted({x for x in SH.LOG if x.startswith("unavailable")})
        if un:
            print(f"  not reachable from the cloud, no Mac copy (left null): {', '.join(u.split(' ', 1)[1] for u in un)}")
        mac = sorted({x for x in SH.LOG if x.startswith("from the Mac")})
        if mac:
            print(f"  from the Mac's upload: {', '.join(u.split(' ', 3)[3] for u in mac)}")
        report_short(SH.LOG, alarm)
        mi = sorted({x for x in SH.LOG if x.startswith("from the mirror")})
        if mi:
            print(f"  from the public mirror: {', '.join(u.split(' ', 3)[3] for u in mi)}")
        ns = [x for x in SH.LOG if x.startswith("no seed")]
        if ns:
            print(f"  {len(ns)} request(s) not in the seed, e.g. {ns[0][:140]}")
    if tables.unmapped:
        print(f"::warning::{len(tables.unmapped)} ESPN player id(s) without an NBA id or a stand-in were left out: {', '.join(sorted(tables.unmapped)[:12])}")
    skip = set(filter(None, a.skip.split(",")))
    if rc not in (0, 3):
        return rc
    # The connector's Data Room (pipeline/dataroom/nba.py): this season's player-games and shots,
    # through the same shim, so they are the rows the page just counted. DATAROOM_HOSTED is set by
    # cloud_run.sh; pipeline/dataroom/publish.sh uploads what changed. A failure here never fails
    # the refresh (research/data-room/BUILD.md: a Data Room failure can't block a Savant page).
    if os.environ.get("DATAROOM_HOSTED") and "dataroom" not in skip:
        try:
            sys.path.insert(0, os.path.join(HERE, "..", "dataroom"))
            import nba as DR
            for r in DR.build_current(season, out_hosted=os.environ["DATAROOM_HOSTED"], tracking=tracking):
                print(f"  data room: {os.path.basename(os.path.dirname(r['path']))} {season}: {r['rows']} rows through {r['through']}")
                if r.get("held"):                # amber: a source is wrong, and nothing that failed a check went out (B640)
                    import ball_screens
                    ball_screens.warn(r["held"])
        except Exception as e:  # noqa
            print(f"::warning::the Data Room's NBA tables failed: {repr(e)[:160]}")
    os.environ.setdefault("SAVANT_PUBLIC", os.path.abspath(a.public))
    if "projections" not in skip:
        try:
            import projections as P
            E.FRESH_SEASON = season
            P.build(season)
            fantasy_gate(alarm, json.load(open(P.OUT)), json.load(open(R.OUT)) if rc == 0 and os.path.exists(R.OUT) else None, season)
        except Exception as e:  # noqa
            print(f"  projections failed: {repr(e)[:120]}")
    if "teams" not in skip:
        try:
            import teams_engine as TE
            E.FRESH_SEASON = season
            os.makedirs(os.path.join("out", "site"), exist_ok=True)
            TE.build_current(os.path.join("out", "site"), season)
        except Exception as e:  # noqa
            alarm(f"teams or lineups failed; a table that failed keeps its last published copy: {repr(e)[:200]}")
        else:
            shares_gate(alarm, season, teams=os.path.join("out", "site", "savant-teams-current.json"))
            if rc == 0 and os.path.exists(R.OUT):
                starts_gate(alarm, season, json.load(open(R.OUT))["data"][season]["players"], "out",
                            os.path.join("out", "site", "savant-teams-current.json"))
    return rc


if __name__ == "__main__":
    sys.exit(main())
