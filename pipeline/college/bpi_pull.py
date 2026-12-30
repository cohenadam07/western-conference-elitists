"""bpi_pull.py — ESPN's pre-game BPI projection per game: the yardstick for our ratings (§6A), and
BPI's season table for the reference column. Cached in <COLLEGE_HOME>/bpi/, and the season in progress
beside ESPN's finals (<cache>/<season>/predictor.json), the folder the cloud keeps between runs, so a game is
asked for once. Never republished per game: the team table shows BPI as a labelled reference column, and the
Predictions tab one typical miss over a whole season (predictions.py rivals). ESPN stops changing a game's
projection on game day; `at` is when it last did, and rivals() leaves out any changed after tip.

    python3 bpi_pull.py 2025-26 2024-25
"""
import concurrent.futures as cf
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cbbd_client as CC  # noqa: E402
import config as C  # noqa: E402
import espn_cbb as E  # noqa: E402

DIR = os.path.join(CC.HOME, "bpi")
FITT = "https://site.web.api.espn.com/apis/fitt/v3/sports/basketball/mens-college-basketball/powerindex?region=us&lang=en&limit=400"


def stat(team, name):
    for s in (team or {}).get("statistics") or []:
        if (s.get("name") or "").lower() == name:      # ESPN has written gameprojection and gameProjection
            return s.get("value")
    return None


def kept(season):
    return os.path.join(E.ROOT, season, "predictor.json")


def wanted(season, finals, have):
    """The finals to ask for. The season in progress: every one not held with its time stamp ({} is an answer: ESPN had
    no projection). A finished season: from December on, as its saved files are."""
    if season == C.CURRENT:
        return [e["id"] for e in finals if have.get(e["id"]) is None or (have[e["id"]] and "at" not in have[e["id"]])]
    return [e["id"] for e in finals if e["id"] not in have and f"{season[:4]}-12-01" <= e["date"] < f"{int(season[:4]) + 1}-04-15"]


def game_rows(season):
    p = os.path.join(DIR, f"games-{season}.json")
    old = next((q for q in (kept(season), p) if os.path.exists(q)), None)
    have = json.load(open(old)) if old else {}
    seen = json.load(open(os.path.join(E.ROOT, season, "days.json")))
    todo = wanted(season, E.finals(seen), have)

    def one(gid):
        try:
            d = E.get(f"{E.CORE}/events/{gid}/competitions/{gid}/predictor", tries=2)
        except Exception:  # noqa
            return gid, None
        if not d:
            return gid, {}
        return gid, {"home_mov": stat(d.get("homeTeam"), "teampredmov"), "away_mov": stat(d.get("awayTeam"), "teampredmov"),
                     "home_wp": stat(d.get("homeTeam"), "gameprojection"), "away_wp": stat(d.get("awayTeam"), "gameprojection"), "at": d.get("lastModified")}

    with cf.ThreadPoolExecutor(E.WORKERS) as ex:
        for g, r in ex.map(one, todo):
            if r is not None:
                have[g] = r
    os.makedirs(DIR, exist_ok=True)
    for q in (p, kept(season)):
        json.dump(have, open(q, "w"))
    print(season, "predictor rows", sum(bool(r) for r in have.values()), "asked", len(todo))


def table(season):
    y = E.season_year(season)
    d = E.get(FITT + f"&season={y}")
    out = {}
    cat = next((c for c in d.get("categories", []) if c.get("name") == "bpi"), {})
    names = cat.get("names") or []
    for t in d.get("teams", []):
        cats = {c.get("name"): c for c in t.get("categories", [])}
        vals = (cats.get("bpi") or {}).get("values") or []
        v = dict(zip(names, vals))
        out[t["team"]["id"]] = {"bpi": v.get("bpi"), "rank": v.get("bpirank"), "off": v.get("bpioffense"), "def": v.get("bpidefense")}
    os.makedirs(DIR, exist_ok=True)
    json.dump(out, open(os.path.join(DIR, f"table-{season}.json"), "w"))
    print(season, "bpi table", len(out), list(out.items())[:1])


if __name__ == "__main__":
    for s in sys.argv[1:]:
        table(s)
        game_rows(s)
