"""
normalize.py — one ESPN college summary -> the normalized game the parser reads.

The same shape as pipeline/basketball/espn_source.normalize, extended for college:
  * teams are keyed by ESPN team id: abbreviations repeat across 362 schools' histories
  * `meta`: neutral site, conference game, season type, tournament note, venue, attendance
  * `line`: the home spread and total from ESPN's pickcenter, when it has one
  * `non_d1`: which team id, if any, is a non-Division I opponent. They have no conferenceId on
    the scoreboard, and they are played as an unnamed five: their box lines and substitutions
    are unreliable and they never enter a pool.
rung 3 and rung 4 build this same dict from CBBD and NCAA.com.
"""
import json
import os
import re
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "basketball"))

import cbbd_client as CC  # noqa: E402
import espn_cbb as E  # noqa: E402
import ncaa_box as NB  # noqa: E402
from namematch import words  # noqa: E402
import same_player as SP  # noqa: E402


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def _split(v):
    try:
        a, b = str(v).split("-")
        return int(a), int(b)
    except Exception:  # noqa
        return 0, 0


def clock_seconds(display):
    s = str(display or "0")
    if ":" in s:
        a = s.split(":")
        try:
            return int(a[0]) * 60 + float(a[1])
        except ValueError:
            return 0.0
    try:
        return float(s)
    except ValueError:
        return 0.0


def line_of(summary):
    """Home spread and total: the first provider that has both, closing numbers if listed."""
    for pc in summary.get("pickcenter") or []:
        sp, ou = pc.get("spread"), pc.get("overUnder")
        if sp is None:
            continue
        home_fav = (pc.get("homeTeamOdds") or {}).get("favorite")
        away_fav = (pc.get("awayTeamOdds") or {}).get("favorite")
        # ESPN's spread is the favorite's number; put it on the home side
        s = -abs(float(sp)) if home_fav else abs(float(sp)) if away_fav else float(sp)
        return {"spread": s, "total": ou, "book": (pc.get("provider") or {}).get("name")}
    return None


_ROST = {}
BOXK = {"points": "pts", "offensiveRebounds": "oreb", "defensiveRebounds": "dreb", "rebounds": "reb", "assists": "ast", "turnovers": "tov", "steals": "stl", "blocks": "blk", "fouls": "pf"}
SPLITK = {"fieldGoalsMade-fieldGoalsAttempted": ("fgm", "fga"), "threePointFieldGoalsMade-threePointFieldGoalsAttempted": ("fg3m", "fg3a"), "freeThrowsMade-freeThrowsAttempted": ("ftm", "fta")}
RX_ACT = re.compile(r"^(.+?)\s+(?:made|missed|makes|misses|Offensive Rebound|Defensive Rebound|Turnover|Steal|Block)\b")


def roster_ids(season):
    """{(team id, normalized name): ESPN id} from CBBD's rosters, which keep players ESPN's box lost."""
    if season not in _ROST:
        m = {}
        p = os.path.join(CC.HOME, "ref", f"roster-{E.season_year(season)}.json")
        if os.path.exists(p):
            for t in json.load(open(p)):
                for x in t["players"]:
                    m[(str(t["teamSourceId"]), "".join(words(x.get("name"))))] = str(x.get("sourceId"))
        _ROST[season] = m
    return _ROST[season]


_SIDE = {}


def roster_side(season):
    """{ESPN player id: the team ids whose CBBD roster has him}."""
    if season not in _SIDE:
        m = {}
        for (t, _n), i in roster_ids(season).items():
            m.setdefault(i, set()).add(t)
        _SIDE[season] = m
    return _SIDE[season]


def one_side(players, plays, season, teams):
    """Take a man listed in both teams' boxes out of the box he does not belong to. -> rows taken out.

    B420 (Dec 22 2026): in some games ESPN's box lists the other team's men under a team as well, line for line. Both
    boxes held both teams in five games of 2016-17 and one of 2019-20 (Coastal Carolina v Southern Utah, 400915928: 151 points
    and 400 minutes a side, final 83-68), and one box did in UNC Asheville's 401719238 (136 points for 72). Those
    boxes read as eight overtimes, twice the shots, and one team's men on the other's page. His team is the one whose
    season roster has him, else the one he shoots for in this game's play-by-play, else, for one man left over, the
    one with which both boxes add up to the final score (J-Mychal Reese, Texas A&M v Houston, 400496893).
    Nothing says, or it says both: both rows stay, and the game's box fails its gate, as before."""
    sides = {}
    for p in players:
        sides.setdefault(p["eid"], set()).add(p["team"])
    twice = {i for i, t in sides.items() if len(t) > 1}
    if not twice:
        return 0
    rost = roster_side(season)
    shoots = {}
    for p in plays:
        if p["shooting"] and p["ath"] and p["team"]:
            shoots.setdefault(p["ath"][0], set()).add(p["team"])
    n = len(players)
    for i in twice:
        for said in (rost.get(i, set()), shoots.get(i, set())):
            mine = sides[i] & said
            if len(mine) == 1:
                players[:] = [p for p in players if p["eid"] != i or p["team"] in mine]
                twice = twice - {i}
                break
    if len(twice) == 1:
        i = next(iter(twice))
        fits = []
        for t in sides[i]:
            rows = [p for p in players if p["eid"] != i or p["team"] == t]
            if all(sum(p["pts"] for p in rows if p["team"] == k and not p["dnp"]) == v["score"] for k, v in teams.items()):
                fits.append(rows)
        if len(fits) == 1:
            players[:] = fits[0]
    return n - len(players)


LINE = ("min", "pts", "fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "oreb", "dreb", "reb", "ast", "tov", "stl", "blk", "pf")


def copied_lines(players, plays, teams):
    """Take out a teammate's line written a second time under another man. -> rows taken out.

    B421 (Dec 22 2026): ESPN's box sometimes gives one man's whole line to a second man too, most often the same man
    under another id (Miles Cartwright of Penn, 400496841: 38 minutes and 12 points twice, 85 points for a final of
    73). A row goes only where all of this holds: every number on it is a teammate's, the play-by-play has the
    teammate and never has him, and with every such row out the box adds up to the final score and to a game's minutes."""
    seen = {i for p in plays for i in p["ath"]}
    out = 0
    for t, v in teams.items():
        rows = [p for p in players if p["team"] == t and not p["dnp"]]
        over = sum(p["pts"] for p in rows) - v["score"]
        if over <= 0 or not seen:
            continue
        real = {tuple(p[k] for k in LINE) for p in rows if p["eid"] in seen}
        copies = [p for p in rows if p["pts"] > 0 and p["eid"] not in seen and tuple(p[k] for k in LINE) in real]
        left = sum(p["min"] for p in rows) - sum(p["min"] for p in copies)
        if sum(p["pts"] for p in copies) != over or left < 197 or abs((left - 200 + 12) % 25 - 12) > 3:
            continue
        gone = {id(p) for p in copies}
        players[:] = [p for p in players if id(p) not in gone]
        out += len(copies)
    return out


def fill_missing(summary, players, plays, teams, season):
    """ESPN has deleted some athlete records: the box row is blank, no id, name or stats, yet the
    team totals still count him and the play-by-play text still names him. In 2021-22 that touched
    15% of D1 games, and whole seasons of a player with it.

    His name comes from the play-by-play's shot lines, the only lines that can't be a team's, and his
    id from CBBD's rosters. One unknown shooter: his line is the team's total minus everyone listed,
    to the point. Several: each gets the line the play-by-play counts for him, and it is accepted only
    if their points add up exactly to what the team total says is missing. No play-by-play, or
    anything that doesn't add up: nothing is filled and the game fails the gate.

    B310 (Dec 22 2026): ESPN also lists a man who played as "did not play", with his id and no stats. RJ Luis Jr.
    (LSU, 401917982) read 1 game, 0 minutes and 0 points: the play-by-play has him 35 times, for 11 points, and LSU's
    box is 11 points and 15 minutes short without him. A man so listed who takes a shot in the play-by-play gets the
    line the play-by-play counts for him, and only where its points are the points the box is missing. Not the team
    total less the others: ESPN's points total had his 11 and its shooting totals did not (22-51 was the others')."""
    filled = 0
    for tb in (summary.get("boxscore") or {}).get("players") or []:
        t = tb["team"]["id"]
        st = (tb.get("statistics") or [{}])[0]
        keys, tot = st.get("keys") or [], st.get("totals") or []
        blanks = [a for a in st.get("athletes") or [] if not (a.get("athlete") or {}).get("id")]
        listed_out = {p["eid"] for p in players if p["team"] == t and p["dnp"]}
        shot = {p["ath"][0] for p in plays if p["team"] == t and p["shooting"] and p["ath"]} & listed_out
        if not (blanks or shot) or len(keys) != len(tot) or t not in teams:
            continue
        rows = [p for p in players if p["team"] == t and not p["dnp"]]
        vals = dict(zip(keys, tot))
        line = {}
        for k, name in BOXK.items():
            line[name] = _num(vals.get(k)) - sum(p[name] for p in rows)
        for k, (m_, a_) in SPLITK.items():
            m, n = _split(vals.get(k))
            line[m_], line[a_] = m - sum(p[m_] for p in rows), n - sum(p[a_] for p in rows)
        if line["pts"] <= 0 or min(line.values()) < 0:
            continue
        known = {"".join(words(p["name"])) for p in rows}
        act = {p["eid"] for p in rows}
        ghosts = {"".join(words(p["name"])): p for p in players if p["team"] == t and p["dnp"]}   # "did not play", yet he shot
        show, ids = {}, {}
        for p in plays:
            if p["team"] == t and p["shooting"] and (not p["ath"] or p["ath"][0] not in act):
                m = RX_ACT.match(p["text"])
                n = "".join(words(m.group(1))) if m else ""
                if n and n not in known:
                    show.setdefault(n, m.group(1))
                    if p["ath"]:
                        ids[n] = p["ath"][0]
        if not show:
            continue
        mins = 40.0 + 5.0 * max(0, (p_period(plays) - 2))
        seat = max(0.0, 5 * mins - sum(p["min"] for p in rows))
        if len(show) == 1 and not shot:
            lines = {next(iter(show)): line}
        else:
            lines = {n: count_line(plays, t, show[n], act) for n in show}
            if sum(x["pts"] for x in lines.values()) != line["pts"]:
                continue
        touches = {n: max(1.0, x["fga"] + 0.475 * x["fta"] + x["reb"] + x["ast"] + x["tov"]) for n, x in lines.items()}
        all_t = sum(touches.values())
        for n, x in lines.items():
            eid = ids.get(n) or (ghosts[n]["eid"] if n in ghosts else None) or roster_ids(season).get((t, n)) or f"x{t}-{n}"
            if n in ghosts:
                players.remove(ghosts[n])
            players.append(dict({"eid": eid, "name": show[n], "team": t, "starter": False, "dnp": False, "pos": None, "jersey": None, "min": min(mins, seat * touches[n] / all_t), "filled": True}, **x))
            filled += 1
    return filled


def count_line(plays, team, name, act=()):
    """One man's line from the play-by-play's text, for a box row ESPN lost."""
    z = {k: 0.0 for k in ("pts", "fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "oreb", "dreb", "reb", "ast", "tov", "stl", "blk", "pf")}
    for p in plays:
        if p["team"] != team:
            continue
        tx = p["text"]
        if f"Assisted by {name}" in tx or f"({name} assists)" in tx:
            z["ast"] += 1
        if not tx.startswith(name) and not tx.startswith(f"Foul on {name}"):
            continue
        tid = p["tid"]
        if p["shooting"] and tid == "540":
            z["fta"] += 1
            if p["scoring"]:
                z["ftm"] += 1
                z["pts"] += 1
        elif p["shooting"]:
            three = p["pts_att"] == 3 or "three point" in tx.lower()
            z["fga"] += 1
            z["fg3a"] += three
            if p["scoring"]:
                z["fgm"] += 1
                z["fg3m"] += three
                z["pts"] += 3 if three else 2
        elif tid == "586":
            z["oreb"] += 1
            z["reb"] += 1
        elif tid == "587":
            z["dreb"] += 1
            z["reb"] += 1
        elif tid == "598":
            z["tov"] += 1
        elif tid == "607":
            z["stl"] += 1
        elif tid == "618":
            z["blk"] += 1
        elif tid == "519":
            z["pf"] += 1
    return z


def p_period(plays):
    return max([p["period"] or 0 for p in plays] or [2])


SHOT_TEXT = re.compile(r"^\s*(.+?) (?:made|missed) .*?\.?(?:\s*Assisted by (.+?)\.?)?\s*$")


def named_shooters(players, plays):
    """B530 (Dec 2026): ESPN leaves a man whose page it has deleted out of a play's participants and still names him in
    the text. The first id left was read as the shooter, so "Forrester made Dunk. Assisted by Collins." was Collins's
    basket, unassisted, and a shot with no assist was nobody's (2022-23 and 2023-24: 75 men with no shots at all).
    Where the text names more men than there are ids, both are looked up by name in that team's box score. A shooter
    who is not exactly one man there stays unknown (None), and the assist is still the passer's. -> plays changed"""
    who = {}
    for p in players:
        if p.get("eid") and p.get("name"):
            who.setdefault((p["team"], SP.name_key(p["name"])[0]), set()).add(p["eid"])
    n = 0
    for p in plays:
        m = SHOT_TEXT.match(p["text"] or "") if p["shooting"] else None
        if not m:
            continue
        names = [x for x in m.groups() if x]
        if len(p["ath"]) >= len(names):
            continue
        got = [who.get((p["team"], SP.name_key(x)[0]), set()) for x in names]
        ids = [next(iter(g)) if len(g) == 1 else None for g in got]
        if len(names) == 2 and ids[1] is None and len(p["ath"]) == 1 and p["ath"][0] != ids[0]:
            ids[1] = p["ath"][0]            # the one id left is the passer's: the shooter's is the one missing
        new = [] if not any(ids) else ids
        if new != p["ath"]:
            p["ath"] = new
            n += 1
    return n


def normalize(summary, gid, ev, season, ncaa=True):
    """ev: the scoreboard row for this game (espn_cbb.event_row). ncaa=False: ESPN's box alone, without the NCAA's lines
    in the two seasons that need them (ncaa_box.py, which reads ESPN's side of each game this way)."""
    second = E.one_id(season, summary)          # a school ESPN has under two ids (B331)
    comp = summary["header"]["competitions"][0]
    teams = {}
    conf = {t["id"]: t.get("conf") for t in ev.get("teams", [])}
    for c in comp["competitors"]:
        t = c["team"]
        teams[t["id"]] = {"id": t["id"], "abbr": t.get("abbreviation"), "name": t.get("displayName") or t.get("location"),
                          "loc": t.get("location"), "side": c.get("homeAway"), "score": int(_num(c.get("score"))),
                          "color": t.get("color"), "alt": t.get("alternateColor"), "conf": conf.get(t["id"])}
        teams[t["id"]].update(second.get(t["id"], {}))
    home = next((k for k, v in teams.items() if v["side"] == "home"), None)
    away = next((k for k, v in teams.items() if v["side"] == "away"), None)
    players = []
    for tb in (summary.get("boxscore") or {}).get("players") or []:
        tid = tb["team"]["id"]
        st = (tb.get("statistics") or [{}])[0]
        keys = st.get("keys") or []
        for a in st.get("athletes") or []:
            ath = a.get("athlete") or {}
            if not ath.get("id"):
                continue
            vals = dict(zip(keys, a.get("stats") or []))
            fgm, fga = _split(vals.get("fieldGoalsMade-fieldGoalsAttempted"))
            f3m, f3a = _split(vals.get("threePointFieldGoalsMade-threePointFieldGoalsAttempted"))
            ftm, fta = _split(vals.get("freeThrowsMade-freeThrowsAttempted"))
            players.append({"eid": ath["id"], "name": ath.get("displayName"), "team": tid, "starter": bool(a.get("starter")),
                            "dnp": bool(a.get("didNotPlay")) or not vals, "pos": (ath.get("position") or {}).get("abbreviation"),
                            "jersey": ath.get("jersey"), "min": _num(vals.get("minutes")), "pts": _num(vals.get("points")),
                            "fgm": fgm, "fga": fga, "fg3m": f3m, "fg3a": f3a, "ftm": ftm, "fta": fta,
                            "oreb": _num(vals.get("offensiveRebounds")), "dreb": _num(vals.get("defensiveRebounds")),
                            "reb": _num(vals.get("rebounds")), "ast": _num(vals.get("assists")), "tov": _num(vals.get("turnovers")),
                            "stl": _num(vals.get("steals")), "blk": _num(vals.get("blocks")), "pf": _num(vals.get("fouls"))})
    plays = []
    for i, p in enumerate(summary.get("plays") or []):
        c = p.get("coordinate") or {}
        x, y = c.get("x"), c.get("y")
        if x is None or y is None or abs(x) > 1000 or abs(y) > 1000:
            x = y = None
        plays.append({"i": i, "seq": int(p.get("sequenceNumber") or 0), "pid": p.get("id"),
                      "type": (p.get("type") or {}).get("text"), "tid": (p.get("type") or {}).get("id"),
                      "text": p.get("text") or "", "period": (p.get("period") or {}).get("number"),
                      "clock": clock_seconds((p.get("clock") or {}).get("displayValue")),
                      "team": (p.get("team") or {}).get("id"), "score_home": p.get("homeScore"), "score_away": p.get("awayScore"),
                      "scoring": bool(p.get("scoringPlay")), "shooting": bool(p.get("shootingPlay")), "value": p.get("scoreValue") or 0,
                      "pts_att": p.get("pointsAttempted") or 0, "x": x, "y": y,
                      "ath": [pp["athlete"]["id"] for pp in p.get("participants") or [] if pp.get("athlete")]})
    one_side(players, plays, season, teams)     # the other team's men listed in a team's box too (B420)
    copied_lines(players, plays, teams)         # one man's line written under a second man (B421)
    filled = fill_missing(summary, players, plays, teams, season)
    named_shooters(players, plays)              # a deleted man's shots, by the name in the text (B530)
    official = NB.fill(season, gid, teams, players) if ncaa else {}     # the NCAA's lines where ESPN's box is blank (2011-12, 2012-13)
    SP.apply(players, plays)   # one man under two ESPN ids is read as one (same_player.json, B60)
    gi = summary.get("gameInfo") or {}
    non_d1 = [k for k, v in teams.items() if not v["conf"]]
    return {"gid": str(gid), "date": ev.get("date"), "season": season, "home": home, "away": away, "teams": teams,
            "meta": {"neutral": bool(comp.get("neutralSite")), "confgame": E.conf_game(comp.get("conferenceCompetition"), list(teams.values()), season),
                     "stype": ev.get("stype"), "note": ev.get("note") or "", "tourn": ev.get("tourn"),
                     "venue": (gi.get("venue") or {}).get("id"), "venue_name": (gi.get("venue") or {}).get("fullName"),
                     "attendance": gi.get("attendance"), "pbp_src": comp.get("playByPlaySource"), "box_src": comp.get("boxscoreSource"),
                     "officials": [o.get("displayName") for o in gi.get("officials") or [] if o.get("displayName")]},
            "line": line_of(summary), "non_d1": non_d1, "players": players, "plays": plays, "source": "espn", "filled": filled, "official": sorted(official)}


def load_game(season, ev):
    return normalize(E.read_raw(season, ev["id"]), ev["id"], ev, season)
