"""season.py — every game of one league-season: normalize, rebuild, the game gates and the season gates.

    python3 pipeline/intl/season.py euroleague 2025-26 [more labels]   -> OUT/<league>/<label>/
    python3 pipeline/intl/season.py all                                 every published league-season

Game gates (a game that fails keeps its box stats and leaves on/off, lineups and RAPM):
    seeds_ok (five seeded every period, both teams), five on the floor at >= 98% of actions for
    both teams, stint minutes within 1 minute of the box for >= 90% of the game's players.
Season gates (spec step 4), each reported with its share:
    box from play-by-play = official box on >= 99% of player-games
    team minutes 200 + 25 per OT
    five on the floor in >= 95% of team-games
    stint minutes within 1 minute of box minutes for >= 95% of player-games
    made shots in the shot file = box FGM on >= 99% of games
    (three-point actions beyond the fitted line >= 99%: zones.py, after the fit)
    possessions within 5% of the box formula over the season's games: build.py stops if not, since every
    per-possession stat stands on them (a game more than 10% off already takes the formula's, rebuild.py)
A season that fails keeps its box stats and drops on/off, lineups and RAPM ("court" family off).
A season whose coordinates fail (zones.py) also drops shot maps ("shots" family off).

Output (private, never public): OUT/<league>/<label>/{rows,team,stints,shots,poss}.json.gz and
gates.json. OUT defaults to ~/Basketball-Savant/out/intl.
"""
import gzip
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from intl import config as C  # noqa: E402
from intl import leagues as L  # noqa: E402
from intl import rebuild as R  # noqa: E402
from intl.sources import aba  # noqa: E402
from intl.sources import euroleague as el  # noqa: E402

OUT = os.environ.get("INTL_OUT") or os.path.expanduser("~/Basketball-Savant/out/intl")
GATES = {"box": 0.99, "five": 0.95, "minutes": 0.95, "shotfile": 0.99, "team_minutes": 0.99, "poss": 0.05}
GAME_FIVE = 0.98
GAME_MINUTES = 0.90

ADAPTERS = {"euroleague": el, "aba": aba}


def source_games(league, lbl):
    """[(comp, code, gc, games-list row)] played games of a league-season, every source season."""
    l = L.LEAGUES[league]
    ad = ADAPTERS[l["adapter"]]
    out = []
    for code in ad.season_codes(l["competition"], L.year_of(lbl)):
        for row in ad.games(l["competition"], code):
            if row.get("played"):
                out.append((l["competition"], code, row["gameCode"], row))
    return out


def game_clean(gt):
    if not gt.get("has_pbp"):
        return False
    five_ok = all(v >= GAME_FIVE for v in (gt.get("five") or {}).values())
    mins_ok = gt.get("minutes_players", 0) and gt["minutes_within"] / gt["minutes_players"] >= GAME_MINUTES
    if gt.get("poss_from_box"):
        return False
    return bool(gt.get("seeds_ok") and five_ok and mins_ok and not gt.get("box_minutes_defect"))


def run(league, lbl, save=True):
    l = L.LEAGUES[league]
    ad = ADAPTERS[l["adapter"]]
    want_pbp = L.tier(league, lbl, "pbp") == "full"
    rows, team, stints, shots, poss, gates = [], [], [], [], [], []
    missing_box = []
    meta = {}
    unknown = {}
    remaps = {}
    for comp, code, gc, row in source_games(league, lbl):
        g = ad.normalize(comp, code, gc, row, league, lbl)
        if g is None:
            missing_box.append(f"{code}_{gc}")
            continue
        for a, b in (g.get("id_remaps") or {}).items():
            remaps[f"{a}->{b}"] = remaps.get(f"{a}->{b}", 0) + 1
        for k, v in g["unknown_kinds"].items():
            unknown[k] = unknown.get(k, 0) + v
        meta[g["gid"]] = {"date": g["date"], "home": g["home"], "away": g["away"], "teams": g["teams"],
                          "meta": g["meta"], "source_season": code}
        if want_pbp and g["plays"]:
            r = R.rebuild_game(g)
        else:
            r = R.box_only(g)
            tmin = {t: sum(p["min"] for p in g["players"] if p["team"] == t) for t in (g["home"], g["away"])}
            r["gate"]["team_minutes_ok"] = all(abs(m - (200.0 + 25.0 * max(0, _ot(g)))) <= 1.0 for m in tmin.values())
            r["gate"]["box_minutes_defect"] = R.box_minutes_defect(tmin)
        gt = r["gate"]
        gt["clean"] = game_clean(gt)
        gt["date"] = g["date"]
        for s in r["stints"]:
            s["clean_game"] = gt["clean"]
        rows += r["rows"]
        team += r["team"]
        stints += r["stints"]
        shots += r["shots"]
        poss += [dict(x, gid=g["gid"]) for x in r["poss"]]
        gates.append(gt)
    summary = season_gates(gates, want_pbp)
    if summary["pass_court"] and lbl in C.COURT_HELD.get(league, ()):
        summary["pass_court"], summary["court_held"] = False, True
    summary.update({"league": league, "season": lbl, "games": len(gates), "missing_box": missing_box,
                    "unknown_kinds": unknown, "id_remaps": remaps, "built": time.strftime("%Y-%m-%d %H:%M")})
    if save:
        d = os.path.join(OUT, league, lbl)
        os.makedirs(d, exist_ok=True)
        for name, obj in (("rows", rows), ("team", team), ("stints", stints), ("shots", shots), ("poss", poss),
                          ("games", meta), ("game_gates", gates)):
            with gzip.open(os.path.join(d, f"{name}.json.gz"), "wt", encoding="utf-8") as f:
                json.dump(obj, f, separators=(",", ":"))
        with open(os.path.join(d, "gates.json"), "w") as f:
            json.dump(summary, f, indent=1)
    return summary


def _ot(g):
    return max(0, max([p["period"] for p in g["plays"]] or [4]) - 4) if g["plays"] else _ot_from_box(g)


def _ot_from_box(g):
    tmin = sum(p["min"] for p in g["players"] if p["team"] == g["home"])
    return max(0, round((tmin - 200.0) / 25.0))


def season_gates(gates, want_pbp):
    n = len(gates)
    s = {"tier": "full" if want_pbp else "box"}
    # the team-minutes gate measures the rebuild's periods against the box, so it is taken over games
    # whose own box adds up; the ones that don't are the source's defects, listed and kept out of court data
    defects = [g["gid"] for g in gates if g.get("box_minutes_defect")]
    tg_ = [g for g in gates if not g.get("box_minutes_defect")]
    tm = sum(1 for g in tg_ if g.get("team_minutes_ok"))
    s["team_minutes"] = {"ok": tm, "of": len(tg_), "share": round(tm / len(tg_), 4) if tg_ else None,
                         "box_defects": defects}
    if not want_pbp:
        s["pass_court"] = False
        s["pass_box"] = bool(tg_) and tm / len(tg_) >= GATES["team_minutes"]
        return s
    pg = [g for g in gates if g.get("has_pbp")]
    s["pbp_games"] = {"have": len(pg), "of": n, "share": round(len(pg) / n, 4) if n else None}
    bp = sum(g["box_players"] for g in pg)
    bm = sum(g["box_match"] for g in pg)
    diffs = {}
    for g in pg:
        for k, v in (g.get("box_diffs") or {}).items():
            diffs[k] = diffs.get(k, 0) + v
    s["box"] = {"match": bm, "of": bp, "share": round(bm / bp, 4) if bp else None, "diffs_by_stat": diffs}
    tg = [v for g in pg for v in (g.get("five") or {}).values()]
    t5 = sum(1 for v in tg if v >= GAME_FIVE)
    s["five"] = {"ok": t5, "of": len(tg), "share": round(t5 / len(tg), 4) if tg else None}
    mp = sum(g["minutes_players"] for g in pg)
    mw = sum(g["minutes_within"] for g in pg)
    s["minutes"] = {"within": mw, "of": mp, "share": round(mw / mp, 4) if mp else None}
    sf = sum(1 for g in pg if abs(g["shotfile_fgm"] - g["box_fgm"]) < 0.5)
    s["shotfile"] = {"ok": sf, "of": len(pg), "share": round(sf / len(pg), 4) if pg else None}
    s["poss_from_box"] = [g["gid"] for g in pg if g.get("poss_from_box")]
    nc = sum(g.get("clocked", 0) for g in pg)
    s["whole_minutes"] = round(sum(g.get("whole_minutes", 0) for g in pg) / nc, 4) if nc else None
    own = [g for g in pg if not g.get("poss_from_box")]      # the games whose possessions are the play-by-play's
    pr = [g["poss_ratio"] for g in own if g.get("poss_ratio")]
    pr.sort()
    s["poss_ratio"] = {"median": pr[len(pr) // 2] if pr else None,
                       "within_2pct_season": None}
    tot_p = sum(sum(g["poss"].values()) for g in own)
    tot_e = sum(sum(g["poss_est"].values()) for g in own)
    s["poss_ratio"]["season"] = round(tot_p / tot_e, 4) if tot_e else None
    s["poss_ratio"]["within_2pct_season"] = bool(tot_e and abs(tot_p / tot_e - 1) <= 0.02)
    s["pass_poss"] = not (len(own) >= 20 and abs(tot_p / tot_e - 1) > GATES["poss"])
    a = sum(g["assists"] for g in pg)
    al = sum(g["assists_linked"] + g.get("assists_ft", 0) for g in pg)
    s["assist_link"] = {"linked": al, "of": a, "share": round(al / a, 4) if a else None}
    cl = sum(1 for g in pg if g.get("clean"))
    s["clean_games"] = {"clean": cl, "of": n}
    s["pass_box"] = bool(s["box"]["share"] is not None and s["box"]["share"] >= GATES["box"]
                         and s["team_minutes"]["share"] >= GATES["team_minutes"])
    s["pass_court"] = bool(s["pass_box"] and s["five"]["share"] is not None and s["five"]["share"] >= GATES["five"]
                           and s["minutes"]["share"] >= GATES["minutes"]
                           and s["pbp_games"]["share"] >= 0.98)
    s["pass_shotfile"] = bool(s["shotfile"]["share"] is not None and s["shotfile"]["share"] >= GATES["shotfile"])
    return s


if __name__ == "__main__":
    args = sys.argv[1:]
    if args and args[0] == "all":
        jobs = [(l["key"], lbl) for l in L.published() for lbl in L.season_labels(l["key"])]
    else:
        jobs = [(args[0], x) for x in args[1:]]
    for lg, lbl in jobs:
        t = time.time()
        s = run(lg, lbl)
        print(lg, lbl, json.dumps({k: s.get(k) for k in ("games", "tier", "box", "five", "minutes", "shotfile",
                                                            "poss_ratio", "poss_from_box", "whole_minutes", "assist_link", "clean_games", "team_minutes",
                                                            "pass_box", "pass_court", "pass_shotfile", "unknown_kinds")}),
              f"{time.time() - t:.0f}s", flush=True)
