"""fibalivestats.py — DORMANT adapter for Genius Sports' FIBA LiveStats per-game files. §9.

The seam test only: three sample games (1881975 Greek league 2021, 2063457 BAL 2022, 2227827 ENBL
2023), cached privately in INTL_RAW/fibalivestats/<id>.json, never in git. Nothing publishes: the
registry entry `fibalivestats-sample` stays `publish: False`. Never FIBA national-team events or FIBA
club competitions; Adam's written OK per league list before any league ships, and a licence talk
with FIBA's data platform and Genius before WCE ever charges for it.

What this source needed that the EuroLeague engine didn't (the plan for the next leagues):
  1. No person id at all. Players are numbered per game (`pno`), so identity is name-only: each
     player gets a provisional wce_intl_id "fl" + sha1(competition, team code, normalized name)[:10]
     (identity.wid's namespace keeps it from ever colliding with "el…"). Joining the same man across
     games and to the EuroLeague spine needs names plus team context (links.py rules 1-3 can't run:
     no birthdate, no height).
  2. No schedule index: game ids must come from somewhere else (a league's own site or a list).
  3. Shot coordinates are percentages of the court (x along its 28 m length, y across its 15 m), not
     centimetres from the basket; both halves are used. Converted here: the basket sits 1.575 m in
     from each baseline (x = 5.625 or 94.375), y = 50.
  4. Typed sub-types (layup, dunk, step-back, pull-up…) and qualifiers (2ndchance, fromturnover,
     fastbreak, pointsinthepaint) on every shot, made or missed: richer than the EuroLeague's flags.
  5. Free throws carry "1of2": the trip's last shot is explicit.
  6. Team rebounds and team turnovers are separate team totals (tot_sReboundsTeam*, tot_sTurnoversTeam).
  7. Its clock is "MM:SS" per period like the engine's, but substitutions are their own typed events.
"""
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from intl import net  # noqa: E402

SAMPLES = [1881975, 2063457, 2227827]
URL = "https://fibalivestats.dcd.shared.geniussports.com/data/{id}/data.json"
DIR = os.path.join(net.ROOT, "fibalivestats")

KIND = {"2pt": "fg2", "3pt": "fg3", "freethrow": "ft", "assist": "ast", "steal": "stl", "block": "blk",
        "turnover": "tov", "foulon": "fdrawn"}


def raw(mid):
    """The cached sample. Only the three SAMPLES may be fetched."""
    if int(mid) not in SAMPLES:
        raise ValueError("dormant adapter: only the three seam-test samples")
    p = os.path.join(DIR, f"{mid}.json")
    if not os.path.exists(p):
        body = net.fetch(URL.format(id=mid))
        os.makedirs(DIR, exist_ok=True)
        with open(p, "wb") as f:
            f.write(body)
    with open(p) as f:
        return json.load(f)


def _mmss(s):
    try:
        m, sec = (s or "").split(":")[:2]
        return int(m) * 60 + float(sec)
    except ValueError:
        return None


def person_id(comp, team_code, name):
    from intl.links import tokens
    key = f"{comp}|{team_code}|{' '.join(sorted(tokens(name)))}"
    return "fl" + hashlib.sha1(key.encode()).hexdigest()[:10]


def to_cm(x, y):
    """Court percentages -> (cm across, cm toward half court) from the nearer basket's centre."""
    if x is None or y is None:
        return None, None
    if x >= 50:
        return (y - 50.0) * 15.0, (94.375 - x) * 28.0
    return (50.0 - y) * 15.0, (x - 5.625) * 28.0


def normalize(mid, comp="fibalivestats-sample", season="2021-22"):
    d = raw(mid)
    tm = d["tm"]
    codes = {tno: (tm[tno].get("code") or f"T{tno}").strip() for tno in tm}
    home, away = codes["1"], codes["2"]
    teams = {codes[t]: {"id": codes[t], "abbr": codes[t], "name": tm[t].get("name"), "short": tm[t].get("shortName"),
                        "side": "home" if t == "1" else "away", "score": int(tm[t].get("score") or 0)} for t in tm}
    pid_of, players = {}, []
    for tno, t in tm.items():
        for pno, p in (t.get("pl") or {}).items():
            name = f"{p.get('familyName', '')}, {p.get('firstName', '')}".upper()
            eid = person_id(comp, codes[tno], name)
            pid_of[(int(tno), int(pno))] = eid
            secs = _mmss(p.get("sMinutes")) or 0.0
            players.append({
                "eid": eid, "name": name, "team": codes[tno], "starter": bool(p.get("starter")), "dnp": secs <= 0,
                "jersey": p.get("shirtNumber"), "min": secs / 60.0, "pts": float(p.get("sPoints") or 0),
                "fgm": float(p.get("sFieldGoalsMade") or 0), "fga": float(p.get("sFieldGoalsAttempted") or 0),
                "fg3m": float(p.get("sThreePointersMade") or 0), "fg3a": float(p.get("sThreePointersAttempted") or 0),
                "ftm": float(p.get("sFreeThrowsMade") or 0), "fta": float(p.get("sFreeThrowsAttempted") or 0),
                "oreb": float(p.get("sReboundsOffensive") or 0), "dreb": float(p.get("sReboundsDefensive") or 0),
                "reb": float(p.get("sReboundsTotal") or 0), "ast": float(p.get("sAssists") or 0),
                "tov": float(p.get("sTurnovers") or 0), "stl": float(p.get("sSteals") or 0), "blk": float(p.get("sBlocks") or 0),
                "blka": float(p.get("sBlocksReceived") or 0), "pf": float(p.get("sFoulsPersonal") or 0),
                "fd": float(p.get("sFoulsOn") or 0), "pm": float(p.get("sPlusMinusPoints") or 0), "pir": float(p.get("eff_1") or 0)})
    shots = {}
    for t in tm.values():
        for s in t.get("shot") or []:
            shots[int(s["actionNumber"])] = s
    plays = []
    for e in sorted(d.get("pbp") or [], key=lambda e: e["actionNumber"]):
        at, st = e.get("actionType"), e.get("subType") or ""
        tno, pno = int(e.get("tno") or 0), int(e.get("pno") or 0)
        team = codes.get(str(tno)) if tno else None
        eid = pid_of.get((tno, pno)) if pno else None
        made = None
        if at in ("2pt", "3pt", "freethrow"):
            kind, made = KIND[at], bool(e.get("success"))
        elif at == "rebound":
            kind = "oreb" if st == "offensive" else "dreb"
        elif at == "foul":
            kind = "foul_t" if (st in ("technical", "benchTechnical", "coachTechnical") and not pno) else "foul"
        elif at == "substitution":
            kind = "in" if st == "in" else "out"
        elif at == "period":
            kind = "period_start" if st == "start" else "period_end"
        elif at == "timeout":
            kind = "timeout"
        elif at == "jumpball":
            kind = "jump"
        elif at == "game":
            kind = "game_end" if st == "end" else "other"
        else:
            kind = KIND.get(at, "other")
        sh = shots.get(int(e["actionNumber"]))
        cx, cy = to_cm(sh["x"], sh["y"]) if sh else (None, None)
        q = set(e.get("qualifier") or [])
        plays.append({"i": len(plays), "n": int(e["actionNumber"]), "period": int(e.get("period") or 0),
                      "clock": _mmss(e.get("gt")), "minute": None, "team": team, "eid": eid, "kind": kind, "made": made,
                      "raw": f"{at}/{st}", "text": "", "score_home": e.get("s1"), "score_away": e.get("s2"),
                      "x": cx, "y": cy, "zone": None, "fb": "fastbreak" in q if sh else None,
                      "sc": "2ndchance" in q if sh else None, "pot": "fromturnover" in q if sh else None,
                      "in_shotfile": sh is not None, "subtype": st})
    team_box = {codes[t]: {"oreb": float(tm[t].get("tot_sReboundsTeamOffensive") or 0),
                           "dreb": float(tm[t].get("tot_sReboundsTeamDefensive") or 0),
                           "tov": float(tm[t].get("tot_sTurnoversTeam") or 0)} for t in tm}
    return {"gid": f"FL_{mid}", "league": comp, "season": season, "source_season": "sample", "comp": "FL",
            "gamecode": mid, "date": None, "home": home, "away": away, "teams": teams,
            "meta": {"neutral": False, "phase": None, "phase_name": None, "round": None, "group": "", "venue": None,
                     "attendance": d.get("attendance")},
            "team_box": team_box, "players": players, "plays": plays, "shot_rows": len(shots),
            "unknown_kinds": {}, "source": "fibalivestats"}


def seam_test():
    """Run §6's checks on the three samples. -> report dict. Publishes nothing."""
    from intl import rebuild as R
    from intl import zones as Z
    rep = {}
    for mid in SAMPLES:
        g = normalize(mid)
        r = R.rebuild_game(g)
        gt = r["gate"]
        sh = [s for s in r["shots"] if s["x"] is not None]
        three_ok = sum(1 for s in sh if s["three"] and Z.beyond(s["x"], s["y"], "2022-23"))
        two_in = sum(1 for s in sh if not s["three"] and not Z.beyond(s["x"], s["y"], "2022-23"))
        ids = {p["eid"] for p in g["players"]}
        rep[mid] = {"box_match": f"{gt['box_match']}/{gt['box_players']}", "box_diffs": gt["box_diffs"],
                    "team_minutes_ok": gt["team_minutes_ok"], "five": gt["five"], "seeds_ok": gt["seeds_ok"],
                    "minutes_within": f"{gt['minutes_within']}/{gt['minutes_players']}",
                    "shotfile_fgm": f"{gt['shotfile_fgm']}/{int(gt['box_fgm'])}",
                    "poss_ratio": gt["poss_ratio"], "assists_linked": f"{gt['assists_linked'] + gt.get('assists_ft', 0)}/{gt['assists']}",
                    "threes_beyond_line": f"{three_ok}/{sum(1 for s in sh if s['three'])}",
                    "twos_inside_line": f"{two_in}/{sum(1 for s in sh if not s['three'])}",
                    "ids_namespaced": all(i.startswith("fl") for i in ids), "players": len(ids)}
    return rep


if __name__ == "__main__":
    print(json.dumps(seam_test(), indent=1))
