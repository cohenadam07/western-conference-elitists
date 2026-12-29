"""Build the data behind /film-demo.html: whole games, tagged from their own video by `align/`, with nothing typed in by a person.

    python3 tools/film-room/open_game.py ID PAGE.html   # once a game: reads the school's box score page into games/<id>/log.json
    python3 tools/film-room/open_game.py                # builds public/film-room/<id>.json from games/<id>/ for every game

games/<id>/clips.json is what `align/lineup.py VIDEO log.json` gave for the film named below. Every stat a reader can tap is
counted from the play-by-play and must equal the school's official box score, or this stops.
"""
import html
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE / "align"))
import sidearm  # noqa: E402



def film(item):
    """Both films are the station's own uploads, whole and unchanged, under the same licence."""
    return {"src": f"https://archive.org/download/{item}/{item}.mp4", "page": f"https://archive.org/details/{item}",
            "by": "Community Media of South Central PA", "licence": "CC BY-ND 3.0", "terms": "https://creativecommons.org/licenses/by-nd/3.0/"}


SCHOOL = "https://gettysburgsports.com/sports/"
GAMES = [
    {"id": "gettysburg-2017", "date": "Feb 7, 2017", "event": "Women's college basketball, Division III",
     "teams": [["Dickinson", "DCW", "#A6192E"], ["Gettysburg", "GC", "#0F2D52"]],
     "video": film("Dickinson_at_Gettysburg_-_Women_s_College_Basketball"), "read": "the scoreboard on screen",
     "log": SCHOOL + "womens-basketball/stats/2016-17/dickinson/boxscore/11143"},
    {"id": "gettysburg-2015", "date": "Feb 18, 2015", "event": "Men's college basketball, Division III",
     "teams": [["Franklin & Marshall", "F&M", "#1F4FA3"], ["Gettysburg", "GC", "#0F2D52"]],
     "video": film("Franklin_Marshall_at_Gettysburg_College_Basketball_2_18_2015"),
     "read": "the score on screen and the clock above the basket",
     "log": SCHOOL + "mens-basketball/stats/2014-15/franklin-marshall/boxscore/8076"},
]
KEYS = ["pts", "fgm", "fga", "tpm", "tpa", "ftm", "fta", "reb", "ast", "stl", "blk", "tov"]
text = lambda s: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()
key = lambda n: tuple(sorted(re.findall(r"[a-z]+", n.lower())))


def box(page, game):
    """The two full-game box score tables: [number, side, name, minutes, stats]."""
    men = []
    for side, team in enumerate(game["teams"]):
        t = next(t for t in re.findall(r"<table.*?</table>", page, re.S) if (c := re.search(r"<caption[^>]*>(.*?)</caption>", t, re.S))
                 and re.match(re.escape(team[0]) + r" \d+$", text(c[1])) and ">GS<" in re.sub(r"\s", "", t))
        rows = [[text(x) for x in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", r, re.S)] for r in re.findall(r"<tr.*?</tr>", t, re.S)]
        head = rows[0]
        for r in rows[1:]:
            g = dict(zip(head, r))
            if not g["##"].isdigit() or not int(g["MIN"] or 0):
                continue
            last, _, first = re.sub(r"^\d+ ", "", g["Player"]).partition(", ")
            two = lambda k: [int(x) for x in g[k].split("-")]
            men.append([g["##"], side, f"{first} {last}".strip(), int(g["MIN"]),
                        [int(g["PTS"]), *two("FG"), *two("3PT"), *two("FT"), *(int(g[k]) for k in ("REB", "A", "STL", "BLK", "TO"))]])
    return men


def build(game):
    log, clips = (json.loads((HERE / "games" / game["id"] / f).read_text()) for f in ("log.json", "clips.json"))
    men = log["men"]
    at = {key(m[2]): i for i, m in enumerate(men)}
    clip = {c["i"]: c for c in clips["plays"]}
    plays = []
    for x in log["plays"]:
        if x["kind"] not in ("fg", "ft", "reb", "stl", "blk", "tov") or key(x["who"]) not in at:
            continue                                          # fouls, timeouts, and rebounds and turnovers charged to a team
        c, helper = clip[x["i"]], re.search(r" \((.*) assists\)", x["text"])
        who = men[at[key(x["who"])]][2]
        p = {"q": x["period"], "c": x["clock"], "sc": x["score"], "k": x["kind"], "p": at[key(x["who"])],
             "d": who + x["text"][len(x["who"]):].replace(" rebound def", ", defensive rebound").replace(" rebound off", ", offensive rebound")}
        p["d"] = re.sub(r" (turnover|steal|block)$", r", \1", p["d"])
        if x["kind"] == "fg":
            v, m = 3 if "three point" in x["text"] else 2, int("makes" in x["text"])
            p |= {"v": v, "m": m, "pts": v * m, "z": "three" if v == 3 else re.search(r"(?:makes|misses) (\w+)", x["text"])[1]}
        if x["kind"] == "ft":
            p |= {"pts": x["made"], "fta": x["shots"]}
        if helper:
            p["a"] = at[key(helper[1])]
        if c["video_time"] is not None:
            p |= {"t": c["video_time"], "ok": int(c["sure"])} | ({"u": c["until"]} if c.get("until") else {})
        plays.append(p)
    for i, m in enumerate(men):
        mine = [p for p in plays if p["p"] == i]
        fg, ft = [p for p in mine if p["k"] == "fg"], [p for p in mine if p["k"] == "ft"]
        n = lambda k: sum(p["k"] == k for p in mine)
        got = [sum(p.get("pts", 0) for p in mine), sum(p["m"] for p in fg), len(fg), sum(p["m"] for p in fg if p["v"] == 3), sum(p["v"] == 3 for p in fg),
               sum(p["pts"] for p in ft), sum(p["fta"] for p in ft), n("reb"), sum(p.get("a") == i for p in plays), n("stl"), n("blk"), n("tov")]
        if got != m[4]:
            raise SystemExit(f"{m[2]}: the plays give {dict(zip(KEYS, got))}, the box score says {dict(zip(KEYS, m[4]))}")
    final = log["plays"][-1]["score"]
    out = game | {"halves": int(log["periods"]["count"] == 2), "final": final, "men": [m[:4] for m in men], "box": [m[4] for m in men], "boxKeys": KEYS, "tour": stories(plays, men, final, game["teams"], log["periods"]["count"]),
                  "count": [len(plays), sum("t" in p for p in plays), sum(p.get("ok", 0) for p in plays)], "plays": plays}
    if len(clips["plays"]) != len(log["plays"]):
        raise SystemExit("clips.json was made from another play-by-play")
    path = HERE.parents[1] / "public" / "film-room" / f"{game['id']}.json"
    path.write_text(json.dumps(out, separators=(",", ":"), ensure_ascii=False) + "\n")
    print(f"{path.name}: {out['count'][1]} of {out['count'][0]} plays on film, {out['count'][2]} sure, {path.stat().st_size // 1024} KB")
    for s in out["tour"]:
        print(" ", s["title"], "|", s["note"], "|", len(s["plays"]), "clips")


def stories(plays, men, final, teams, periods):
    """Four ways in, written from the counts, so any game gets them with nobody writing a word."""
    every, out, name = range(len(plays)), [], [t[0] for t in teams]
    win = int(final[1] > final[0])
    for side in (win, 1 - win):
        i = max((i for i, m in enumerate(men) if m[1] == side), key=lambda i: men[i][4][0])
        b = men[i][4]
        out.append({"title": f"All {b[0]} of {men[i][2]}'s points", "note": f"{b[1]} of {b[2]} from the field, {b[5]} of {b[6]} at the line. Misses are in here too.",
                    "plays": [k for k in every if plays[k]["p"] == i and plays[k]["k"] in ("fg", "ft")]})
    best, run = [], []
    for k, p in enumerate(plays):
        if not p.get("pts"):
            continue
        run = run + [k] if run and men[plays[run[-1]]["p"]][1] == men[p["p"]][1] else [k]
        if sum(plays[j]["pts"] for j in run) > sum(plays[j]["pts"] for j in best):
            best = run
    side, pts = men[plays[best[0]]["p"]][1], sum(plays[j]["pts"] for j in best)
    a, b = plays[best[0]], plays[best[-1]]
    say = lambda p: f"{p['c'] // 60}:{p['c'] % 60:02d} left in the {['1st', '2nd', '3rd', '4th'][p['q'] - 1]}{' half' if periods == 2 else ''}"
    big = max((i for i, m in enumerate(men) if m[4][0] >= 10 and m[4][7] >= 10), key=lambda i: men[i][4][0] + men[i][4][7], default=None)
    if pts >= 8 or big is None:
        out.append({"title": f"The game's best run: {name[side]}, {pts} to 0", "note": f"From {say(a)} to {say(b)}.", "plays": best})
    else:
        out.append({"title": f"{men[big][2]}'s {men[big][4][0]} points and {men[big][4][7]} rebounds", "note": "Every basket, free throw and rebound.",
                    "plays": [k for k in every if plays[k]["p"] == big and (plays[k].get("pts") or plays[k]["k"] == "reb")]})
    last = max(p["q"] for p in plays)
    end = [k for k, p in enumerate(plays) if p["q"] == last and p["c"] <= 300 and p.get("pts")]
    was = plays[end[0] - 1]["sc"] if end else final
    out.append({"title": "How it was won: every point in the last five minutes", "note": f"{name[0]} {was[0]}, {name[1]} {was[1]} with five minutes left. It ended {final[0]} to {final[1]}.",
                "plays": end})
    for s in out:                                              # a story never claims a play the film does not have
        film = [k for k in s["plays"] if "t" in plays[k]]
        if gone := len(s["plays"]) - len(film):
            s["note"] += f" {gone} {'is' if gone == 1 else 'are'} not on the film."
        s["plays"] = film
    return out


if __name__ == "__main__":
    if len(sys.argv) > 2:
        one, page = next(g for g in GAMES if g["id"] == sys.argv[1]), Path(sys.argv[2]).read_text(encoding="utf8")
        log, _ = sidearm.parse(page)
        (HERE / "games" / one["id"]).mkdir(exist_ok=True)
        (HERE / "games" / one["id"] / "log.json").write_text(json.dumps(log | {"men": box(page, one)}, indent=0) + "\n")
    else:
        for one in GAMES:
            build(one)
