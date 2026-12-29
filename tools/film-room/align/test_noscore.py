"""Checks for noscore.py on one real game's play-by-play and invented film.

    python3 tools/film-room/align/test_noscore.py            # the checks, about four minutes
    python3 tools/film-room/align/test_noscore.py --table    # accuracy by film quality and number of readings, longer

The play-by-play and the real time of every play are ESPN's (public/film-room/401920685.json). The film is invented here, so
these checks prove the arithmetic and the full path from file to answer, not that real gyms look or sound like this.
"""
import json
import os
import re
import subprocess
import sys
import tempfile

import numpy as np

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import noscore  # noqa: E402

GAME = os.path.join(HERE, "..", "..", "..", "public", "film-room", "401920685.json")
# How good the film is, from kind to cruel. Nobody has measured these on real team film: they are guesses.
#   miss: share of whistles not heard     false: other whistles a minute          clock: share of plays logged 1-3 s off
#   lost: share of time spent elsewhere   lag: seconds behind the ball            shake, drift: camera error, in half courts
#   cut: share of long stops cut out      roam: share it wanders in            still: how much less moves in a stop
LEVELS = {
    "clean": dict(miss=.1, false=.1, clock=.2, lost=.02, lag=.5, shake=.10, drift=.1, cut=0, roam=.2, still=1.5),
    "typical": dict(miss=.35, false=.7, clock=.5, lost=.08, lag=1, shake=.22, drift=.4, cut=.4, roam=.5, still=.8),
    "hard": dict(miss=.5, false=2, clock=.8, lost=.2, lag=1.8, shake=.35, drift=.8, cut=.6, roam=.8, still=.4),
    "awful": dict(miss=.8, false=5, clock=1, lost=.45, lag=2.5, shake=.6, drift=1.5, cut=.8, roam=1, still=0)}
# The rest of the same game's log, which the page's file leaves out (ESPN's): period:clock, what, away or home, real seconds since
# the tip. f foul, t timeout, c challenge, s substitution, p a later free throw of a trip, d a dead-ball or team rebound, o a team
# turnover, j a jump ball.
REST = """1:1200j0 1:1198j2 1:1073fa145 1:1059fh175 1:1027fa242 1:992dh315 1:992s326 1:975fh359 1:973fh383 1:932th454 1:932t459
1:932s627 1:838da764 1:838oa764 1:838s771 1:816fa851 1:816fa886 1:816fh902 1:816s952 1:792dh1010 1:792fa1013 1:786s1036
1:782s1054 1:758fa1095 1:758s1113 1:737fa1157 1:737s1177 1:644t1284 1:644s1541 1:581fa1598 1:581s1614 1:543s1669
1:543s1675 1:543s1680 1:533fa1714 1:533ph1748 1:514fh1777 1:510dh1821 1:510t1873 1:510ch1887 1:500fa2128 1:500ph2169
1:480dh2195 1:480s2203 1:467fa2231 1:467s2261 1:467ph2271 1:389fa2394 1:389s2420 1:375fh2457 1:308da2562 1:308s2577
1:294fa2630 1:294dh2677 1:294ph2700 1:294fa2716 1:294dh2727 1:294ph2744 1:294dh2756 1:280fh2768 1:280s2793 1:280pa2841
1:225fh2902 1:225t2916 1:225s3101 1:149s3266 1:149s3285 1:132fh3304 1:132pa3352 1:95fh3407 1:95s3455 1:95pa3475 1:1dh3598
2:1200s4470 2:1071fh4799 2:1055dh4853 2:1055fa4855 2:1055s4868 2:1013fa4923 2:1013s4940 2:993fh4973 2:993s4989 2:959fa5040
2:959t5057 2:959ph5252 2:944fa5285 2:904fa5349 2:904ph5388 2:903fh5396 2:903s5410 2:884fh5439 2:884da5478 2:884s5482
2:884pa5496 2:884s5514 2:884s5532 2:867fa5550 2:867dh5554 2:859fh5574 2:834dh5641 2:834s5656 2:781da5734 2:781oa5734
2:762fa5768 2:762s5810 2:762ph5832 2:762s5838 2:739fh5871 2:739s5909 2:739pa5927 2:706dh5967 2:706t5972 2:706ch6078
2:706s6222 2:652fh6290 2:652s6306 2:652pa6355 2:624fh6390 2:624s6404 2:624pa6451 2:549ta6538 2:549t6541 2:549s6723
2:541fh6741 2:470fh6848 2:470fh6950 2:470t6980 2:470pa7100 2:470s7113 2:470pa7126 2:470s7132 2:470pa7142 2:459fa7167
2:459ph7231 2:420da7279 2:399dh7323 2:374s7373 2:374s7395 2:326th7468 2:285fh7636 2:285da7669 2:285s7675 2:285pa7690
2:248fh7741 2:248pa7786 2:196fh7856 2:196t7868 2:196pa8093 2:137fa8191 2:137ph8235 2:136fh8252 2:136s8274 2:136da8302
2:136pa8318 2:114fh8358 2:114pa8392 2:114s8398 2:102th8420 2:102s8507 2:58ta8570 2:52da8662 2:52oa8662 2:52s8672
2:35da8722 2:35s8734 2:35s8766 2:18th8810 2:18s8908 2:14fh8931 2:14s8977 2:14pa8983"""
LIVE = ("fg", "reb", "tov", "stl", "blk")


def game():
    """The real game in the shape `align` takes, and the real second of every play (never handed to `align`)."""
    g = json.load(open(GAME))
    rows = [({"period": p["h"], "clock": p["c"], "score": p["sc"], "kind": p["k"], "text": p["d"],
              "team": g["men"][p["p"]][1]}, p["t"]) for p in g["plays"]]
    names = {"f": ("foul", "foul"), "t": ("timeout", "timeout"), "c": ("challenge", "challenge"), "s": ("sub", "substitution"),
             "p": ("ft", "free throw"), "d": ("reb", "team rebound"), "o": ("tov", "team turnover"), "j": ("jump", "jump ball")}
    for h, c, k, side, t in re.findall(r"(\d):(\d+)([a-z])([ah]?)(\d+)", REST):
        rows.append(({"period": int(h), "clock": int(c), "kind": names[k][0], "text": names[k][1],
                      "team": "ah".index(side) if side else None}, int(t)))
    rows.sort(key=lambda r: (r[0]["period"], -r[0]["clock"], r[1]))
    plays = [{"i": i, **p} for i, (p, _) in enumerate(rows)]
    return {"periods": {"count": 2, "seconds": 1200, "ot": 300}, "teams": [t[0] for t in g["teams"]], "plays": plays}, \
        np.maximum.accumulate([t for _, t in rows]).astype(float)


def simulate(pbp, real, level, seed):
    """Invent a film of a real game: (clues, the noisy play-by-play a scorer might log, each play's true film second)."""
    z, r = LEVELS[level] if isinstance(level, str) else level, np.random.default_rng(seed)
    P, T = pbp["plays"], np.asarray(real, float)
    n, first = len(P), r.choice([-1, 1])
    lead = r.uniform(20, 500)
    hz, size = 5, int((T[-1] + lead + r.uniform(5, 200)) * 5)
    want = np.full(size, np.nan)                              # where the ball is
    stops, spot, horns, shot = [], None, [], 0
    steals = {(p["period"], p["clock"]) for p in P if p["kind"] == "stl"}
    dead = lambda p: p["kind"] in ("foul", "timeout", "ft", "sub", "jump") or (
        p["kind"] == "tov" and (p["period"], p["clock"]) not in steals)
    for i, p in enumerate(P):
        now = T[i] + lead
        if i and P[i - 1]["period"] == p["period"]:
            idle = (now - T[i - 1] - lead) - (P[i - 1]["clock"] - p["clock"])
            if idle > 4:
                a = T[i - 1] + lead
                a += 0 if dead(P[i - 1]) else r.uniform(0, max(0, now - a - idle))
                if stops and a - stops[-1][1] < 1:
                    stops[-1][1] = a + idle
                else:
                    stops.append([a, a + idle])
        elif i:
            horns.append(T[i - 1] + lead + r.normal(0, .5))
            stops.append([T[i - 1] + lead, now - max(0, pbp["periods"]["seconds"] - p["clock"])])
        t = p.get("team")
        when = p["period"], p["clock"]
        lost = any(q["kind"] == "tov" and (q["period"], q["clock"]) == when for q in P[max(0, i - 3):i + 4])
        if t is None or p["kind"] not in ("fg", "ft", "tov", "reb", "stl", "foul") or (
                p["kind"] == "foul" and (lost or not spot or now - spot[0] < r.uniform(4, 9))):
            continue
        way = first * (1 if t == 0 else -1) * (1 if p["period"] == 1 else -1)
        end = way if p["kind"] in ("fg", "ft", "tov") else shot if p["kind"] == "reb" else -way
        shot = way if p["kind"] in ("fg", "ft") else shot
        if p["kind"] == "foul" and r.random() < .15:
            end = way * r.uniform(-1, 1)                      # fouled on the way up, or away from the ball
        if p["kind"] == "tov" and r.random() < .15:
            end = way * r.uniform(-1, 0)                      # lost it before reaching the front court
        if spot:
            a, b = spot[0], now
            resume = max([s[1] for s in stops if a - 1 <= s[0] <= b] + [a])
            wait = r.uniform(2.5, 6) if spot[2] == "made" else r.uniform(0, 2.5)
            run = r.uniform(2.5, 6)
            go = min(resume + wait, b - r.uniform(1, 5)) if resume + wait + run > b else resume + wait
            at = np.arange(int(a * hz), int(b * hz) + 1)
            want[at] = spot[1] + (end - spot[1]) * np.clip((at / hz - go) / min(run, max(1, b - go)), 0, 1)
        spot = (now, end, "made" if p["kind"] in ("fg", "ft") and "miss" not in p["text"] else "")
    know = np.flatnonzero(np.isfinite(want))
    want = np.interp(np.arange(size), know, want[know]) * r.uniform(.75, 1)
    t = np.arange(size) / hz
    for a, b in stops:                                        # free throws keep the camera there; in a timeout it may roam
        if b - a > 75:
            m, step = (t > a + 10) & (t < b - 5), np.arange(a, b + 20, 20)
            want[m] = np.interp(t[m], step, r.uniform(-1, 1, len(step))) if r.random() < z["roam"] else r.uniform(-.5, .5)
    left = z["lost"] * T[-1]
    while left > 0:
        a, d = r.uniform(lead, t[-1]), r.uniform(8, 45)
        want[(t > a) & (t < a + d)] = r.uniform(-1, 1)
        left -= d
    cam, wob, y, w = np.empty(size), np.empty(size), want[0], 0.
    for i, kick in enumerate(r.normal(0, z["shake"] * np.sqrt(1 - .97 ** 2), size)):
        y += (want[i] - y) / (max(z["lag"], .2) * hz)
        w = .97 * w + kick
        cam[i], wob[i] = y, w
    slow = np.arange(0, t[-1] + 900, 900)
    cam = cam + wob + z["drift"] * np.interp(t, slow, r.normal(0, 1, len(slow)))
    whistle = [a + r.normal(-.2, .5) for a, b in stops if b - a > 6 and r.random() > z["miss"]]
    whistle += list(r.uniform(0, t[-1], r.poisson(z["false"] * t[-1] / 60)))
    horns = [h for h in horns + [T[-1] + lead] if r.random() < .75]
    horns += [b - 15 for a, b in stops if b - a > 60 and r.random() < .5]
    horns += list(r.uniform(0, t[-1], r.poisson(z["false"] * t[-1] / 600)))
    alive, buzz, w = np.ones(size), np.empty(size), 0.        # less moves while the clock is off, when `still` says so
    for a, b in stops:
        alive[(t > a) & (t < b)] = 0
    for i, kick in enumerate(r.normal(0, np.sqrt(1 - .95 ** 2), size)):
        w = .95 * w + kick
        buzz[i] = w + z["still"] * alive[i]
    keep = np.ones(size, bool)
    for a, b in stops:
        if b - a > 50 and r.random() < z["cut"]:
            keep[int((a + r.uniform(2, 12)) * hz):int((b - r.uniform(2, 15)) * hz)] = False
    film = np.r_[0, np.cumsum(keep)] / hz
    to = lambda s: np.interp(np.asarray(s) * hz, np.arange(size + 1), film)
    on = lambda s: [float(to(x)) for x in sorted(s) if 0 <= x < t[-1] and keep[int(x * hz)]]
    cam = cam[keep]
    second = lambda x: np.median(x[:len(x) // hz * hz].reshape(-1, hz), 1)
    side, move = noscore.ends(second(cam)), second(buzz[keep])
    noisy, low = [], {}
    for p in P:
        c = p["clock"]
        if r.random() < z["clock"] and p["kind"] not in ("sub", "timeout", "end"):
            c += int(r.choice([-3, -2, -1, -1, 1, 1, 2, 3]))
        c = max(0, min(c, low.get(p["period"], 9999), pbp["periods"]["seconds"] if p["period"] <= 2 else 300))
        low[p["period"]] = c
        noisy.append({**p, "clock": c})
    sig = {"side": side, "move": move, "whistle": on(whistle), "horn": on(horns), "camera": cam, "alive": alive[keep]}
    return sig, {**pbp, "plays": noisy}, to(T + lead)


def render(path, sig, seed=0, still=False):
    """Draw and voice a film from invented clues: a court wider than the picture, ten players, a panning (or still) camera, and
    a gym with a crowd, squeaking shoes, a talking announcer, whistles and horns."""
    import cv2
    r, W, H, hz, wide = np.random.default_rng(seed), 320, 180, 5, 760
    cam, alive = np.clip(sig["camera"], -1.4, 1.4), sig["alive"]
    room = cv2.GaussianBlur(r.integers(0, 255, (H, wide), np.uint8), (0, 0), 1.6)                # the crowd
    room = cv2.normalize(room, None, 30, 190, cv2.NORM_MINMAX)
    room[80:] = 165 + 12 * (np.arange(wide) // 9 % 2)[None, :]                                    # a wood floor, then its lines
    for a, b in (((40, 85), (720, 175)), ((40, 105), (150, 150)), ((610, 105), (720, 150))):
        cv2.rectangle(room, a, b, 250, 2)
    cv2.circle(room, (380, 128), 22, 60, 2)
    cv2.putText(room, "HOME TEAM", (300, 70), cv2.FONT_HERSHEY_SIMPLEX, .8, 255, 2)
    for i in range(12):
        cv2.putText(room, "ADS " + chr(65 + i) * 3, (10 + 62 * i, 84), cv2.FONT_HERSHEY_SIMPLEX, .4, int(r.integers(0, 90)), 1)
    n, rate = len(cam), 16000
    sound = path + ".s16"
    with open(sound, "wb") as out:
        x = np.zeros((n // hz + 5) * rate, "f4")
        t = np.arange(len(x)) / rate
        for a in range(0, len(x), rate * 60):                 # crowd noise that swells
            m = len(x[a:a + rate * 60])
            hush = np.fft.irfft(np.fft.rfft(r.normal(0, 1, m)) / np.sqrt(1 + (np.fft.rfftfreq(m, 1 / rate) / 700) ** 2), m)
            x[a:a + m] = 1500 * hush * np.interp(np.arange(m) / rate, np.arange(0, 64, 4), r.uniform(.5, 2, 16))

        def add(at, long, tone):
            a, m = int(at * rate), int(long * rate)
            m = min(m, len(x) - a)
            if m > 200:
                x[a:a + m] += tone(t[:m]) * np.minimum(1, np.minimum(np.arange(m), np.arange(m)[::-1]) / 160)
        for s in r.uniform(0, n / hz, n // hz // 3):          # shoes
            add(s, r.uniform(.03, .09), lambda u, f=r.uniform(1500, 4500): 2500 * np.sin(2 * np.pi * (f * u + 2000 * u * u)))
        hum = lambda u, f: np.sin(2 * np.pi * f * u)
        for s in r.uniform(0, n / hz, n // hz // 20):         # a voice
            for k in range(6):
                add(s + k * .3, .22, lambda u, f=r.uniform(110, 220): sum(1500 / j ** .7 * hum(u, f * j) for j in range(1, 16)))
        for s in sig["whistle"]:
            f, loud = r.uniform(2900, 3700), r.uniform(1500, 4500)
            add(s, r.uniform(.25, .7), lambda u: loud * (1 + .5 * hum(u, 35)) * (hum(u, f) + .7 * hum(u, f + 90)))
        for s in sig["horn"]:
            add(s, r.uniform(1.2, 2.5), lambda u: 3500 * sum(hum(u, 295 * j) / j ** .3 for j in range(1, 10)))
        out.write(np.clip(x[:n // hz * rate], -32000, 32000).astype("<i2").tobytes())
    p = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{W}x{H}", "-r", str(hz),
                          "-i", "-", "-f", "s16le", "-ar", str(rate), "-ac", "1", "-i", sound, "-threads", "2",
                          "-c:v", "libx264", "-preset", "ultrafast", "-crf", "30", "-pix_fmt", "yuv420p", "-c:a", "aac",
                          "-shortest", path], stdin=subprocess.PIPE)
    men, pace = r.normal(0, 1, (10, 2)), r.normal(0, 1, (10, 2))
    for i in range(n):
        pace = .9 * pace + r.normal(0, .25 if alive[i] else .06, (10, 2))
        men = .97 * men + .3 * pace
        at = wide / 2 + cam[i] * (wide - W) / 2 * .9
        view = room if still else room[:, int(np.clip(at - W / 2, 0, wide - W)):][:, :W]
        view, left = view.copy(), 0 if still else int(np.clip(at - W / 2, 0, wide - W))
        for j, (a, b) in enumerate(men):
            c = int(at + 55 * a) - left, int(128 + 16 * b)
            cv2.ellipse(view, c, (4, 11), 0, 0, 360, 20 if j < 5 else 245, -1)
        if still:
            view = cv2.resize(view, (W, H), interpolation=cv2.INTER_AREA)
        p.stdin.write(np.clip(view + r.normal(0, 3, (H, W)), 0, 255).astype(np.uint8).tobytes())
    p.stdin.close()
    assert p.wait() == 0
    os.remove(sound)


def shorten(pbp, real, keep):
    """The first `keep` seconds of each half, as a game of its own."""
    L = pbp["periods"]["seconds"]
    use = [i for i, p in enumerate(pbp["plays"]) if p["clock"] >= L - keep]
    plays = [{**pbp["plays"][i], "clock": pbp["plays"][i]["clock"] - L + keep} for i in use]
    t = np.asarray(real, float)[use]
    second = np.array([p["period"] == 2 for p in plays])
    t[second] -= t[second][0] - t[~second][-1] - 240
    return {**pbp, "periods": {"count": 2, "seconds": keep, "ot": 300}, "plays": plays}, t


def score(plays, out, truth):
    """Errors in seconds for shots, rebounds, turnovers, steals and blocks: (error, stated error, sure) for each."""
    return np.array([(abs((q["video_time"] if q["video_time"] is not None else 1e4) - s), q["err"] or 0, q["sure"])
                     for p, q, s in zip(plays, out["plays"], truth) if p["kind"] in LIVE])


def readings(plays, truth, each, r):
    """What a person might read: `each` plays a half, evenly spread, a second out either way."""
    out = []
    for h in (1, 2):
        c = [i for i, p in enumerate(plays) if p["period"] == h and p["kind"] == "fg"]
        for i in [c[int(len(c) * (k + .5) / each)] for k in range(each)]:
            out.append((h, plays[i]["clock"], truth[i] + r.uniform(-1, 1)))
    return out


def table(seeds=(1, 2, 3, 4)):
    pbp, real = game()
    print("shots, rebounds, turnovers, steals and blocks of one real game on invented film")
    for level in LEVELS:
        for each in (0, 1, 2):
            rows, no = [], 0
            for s in seeds:
                sig, noisy, truth = simulate(pbp, real, level, s)
                o = noscore.fit(noisy, sig, readings(noisy["plays"], truth, each, np.random.default_rng(s)))
                no += not o["ok"]
                rows += [score(noisy["plays"], o, truth)] if o["ok"] else []
            if rows:
                e, b, sure = np.concatenate(rows).T
                w, share = e[sure > 0], lambda x: x.mean() if len(x) else 0
                print(f"{level:8} readings a half {each}: refused {no} of {len(seeds)}; median {np.median(e):.1f} s, within 2/5/10 "
                      f"{share(e <= 2):.0%}/{share(e <= 5):.0%}/{share(e <= 10):.0%}, unsure {share(sure == 0):.0%}, sure but "
                      f"over 5 s off {share(w > 5):.1%}, over 10 s {share(w > 10):.1%}", flush=True)
            else:
                print(f"{level:8} readings a half {each}: refused all {no}", flush=True)


def test_reading():
    """The play-by-play is understood: where the ball is, what stops the clock, and whose play it is when nobody says."""
    say = lambda c, kind, text, team=None, score=(0, 0): dict(period=1, clock=c, kind=kind, text=text, team=team, score=score)
    pbp = {"periods": {"count": 2, "seconds": 100, "ot": 30}, "teams": ["Reds", "Blues"], "plays": [
        say(80, "fg", "Ann Lee misses jumper", 0), say(77, "reb", "Bea Fox Defensive Rebound", 1),
        say(60, "fg", "Bea Fox makes layup", None, (0, 2)), say(40, "tov", "Ann Lee turnover"),
        say(20, "foul", "Foul on Ann Lee")]}
    per, kinds = noscore.script(pbp)
    assert noscore.teams_of(pbp, kinds) == [0, 1, 1, 0, 0] and len(per) == 2 and per[1]["swap"] and not per[0]["swap"]
    ball, stop = per[0]["ball"], per[0]["stop"]
    assert ball[15] > .9 and ball[35] < .1 and ball[55] > .7 and ball[78] < .3, "away at one end, home at the other"
    assert stop[60][0] == "tov" and stop[80][0] == "foul" and stop[40][0] == "none"
    bare = [{k: v for k, v in p.items() if k != "team"} for p in game()[0]["plays"]]
    full = game()[0]
    got = noscore.teams_of({**full, "plays": bare}, [noscore.sort_kind(p) for p in bare])
    ask = [(a, p["team"]) for a, p in zip(got, full["plays"]) if p["kind"] in LIVE + ("ft",) and p["text"][0].isupper()]
    assert all(a in (None, b) for a, b in ask) and np.mean([a is not None for a, _ in ask]) > .9


def test_exact():
    """A made-up minute-long game with one stop, worked out by hand: tip at 30, a 20 s stop after 60 s of clock."""
    ends_at = [(0, 12), (1, 27), (0, 45), (1, 60), (0, 78), (1, 95), (0, 112)]      # (team, clock second) of each shot
    plays = [{"period": 1, "clock": 120 - s, "kind": "fg", "text": "misses jumper", "team": t} for t, s in ends_at]
    plays.insert(4, {"period": 1, "clock": 60, "kind": "foul", "text": "foul", "team": 0})
    pbp = {"periods": {"count": 1, "seconds": 120, "ot": 60}, "teams": ["A", "B"], "plays": plays}
    film = lambda s: 30 + s + (20 if s > 60 else 0)
    side = np.interp(np.arange(190), *zip(*[(film(s) + d, 1 - 2 * t) for t, s in ends_at for d in (-6, 2)]))
    o = noscore.fit(pbp, {"side": side, "whistle": [90.], "horn": [170.]}, check=False)
    e = [abs(q["video_time"] - film(120 - p["clock"])) for p, q in zip(plays, o["plays"])]
    assert max(e) <= 3, e


def test_typical():
    """A whole real game on typical invented film, three times: mostly right, honest about its error, rarely wrong when sure."""
    pbp, real = game()
    rows = []
    for s in (1, 2, 3):
        sig, noisy, truth = simulate(pbp, real, "typical", s)
        o = noscore.fit(noisy, sig)
        assert o["ok"], o["why"]
        rows.append(score(noisy["plays"], o, truth))
    e, b, sure = np.concatenate(rows).T
    print(f"  within 5 s {(e <= 5).mean():.0%}, inside its stated error {(e <= b).mean():.0%}, sure {sure.mean():.0%}, "
          f"sure but over 5 s off {(e[sure > 0] > 5).mean():.1%}")
    assert (e <= 5).mean() > .6 and (e <= b).mean() > .8 and sure.mean() > .15 and (e[sure > 0] > 5).mean() < .02


def test_refuses():
    """Another game's film, a camera that wanders at random, and readings that can't both be true: no answer, and a reason."""
    pbp, real = game()
    sig, noisy, _ = simulate(pbp, real, "typical", 5)
    back = [{**p, "clock": 1200 - p["clock"], "period": 3 - p["period"]} for p in reversed(noisy["plays"])]
    assert not noscore.fit({**noisy, "plays": back}, sig)["ok"], "a game played backwards"
    r = np.random.default_rng(0)
    roam = noscore.ends(np.interp(np.arange(6000), np.arange(0, 6000, 12), r.uniform(-1, 1, 500)))
    o = noscore.fit(noisy, {"side": roam, "whistle": list(r.uniform(0, 6000, 90)), "horn": []})
    assert not o["ok"] and "scrambled" in o["why"], o["why"]
    o = noscore.fit(noisy, sig, [(1, 900, 700.), (1, 600, 800.)])
    assert not o["ok"] and "contradict" in o["why"], o["why"]


def test_readings():
    """Readings pin the path. With useless film they still place the plays beside them, say so, and are unsure of the rest."""
    pbp, real = shorten(*game(), 480)
    sig, noisy, truth = simulate(pbp, real, "typical", 6)
    i = next(i for i, p in enumerate(noisy["plays"]) if p["period"] == 2 and p["kind"] == "fg")
    p = noisy["plays"][i]
    o = noscore.fit(noisy, sig, [(p["period"], p["clock"], float(truth[i]))])
    assert o["ok"] and abs(o["plays"][i]["video_time"] - truth[i]) < 3
    flat = {"side": np.full(len(sig["side"]), np.nan), "whistle": [], "horn": []}
    assert not noscore.fit(noisy, flat)["ok"]
    o = noscore.fit(noisy, flat, [(p["period"], p["clock"], float(truth[i]))])
    assert o["ok"] and abs(o["plays"][i]["video_time"] - truth[i]) < 4 and np.mean([q["sure"] for q in o["plays"]]) < .2


def test_late_start():
    """Film that starts four minutes into the first half: plays before it have no time instead of a made-up one."""
    pbp, real = game()
    sig, noisy, truth = simulate(pbp, real, "clean", 2)
    cut = int(truth[next(i for i, p in enumerate(noisy["plays"]) if p["clock"] < 960)])
    part = {"side": sig["side"][cut:], "move": sig["move"][cut:]}
    part.update({k: [t - cut for t in sig[k] if t > cut] for k in ("whistle", "horn")})
    o = noscore.fit(noisy, part)
    assert o["ok"], o["why"]
    early = [q for q, t in zip(o["plays"], truth) if t < cut - 40]
    assert not any(q["sure"] for q in early) and np.mean([q["video_time"] is None for q in early]) > .8


def test_film():
    """File to answer: a drawn, voiced film of eight minutes a half, through the camera and sound readers and command line."""
    pbp, real = shorten(*game(), 480)
    sig, noisy, truth = simulate(pbp, real, "typical", 1)
    with tempfile.TemporaryDirectory() as d:
        film, log = os.path.join(d, "film.mp4"), os.path.join(d, "pbp.json")
        render(film, sig, 1)
        json.dump(noisy, open(log, "w"))
        i = [i for i, p in enumerate(noisy["plays"]) if p["period"] == 2 and p["kind"] == "fg"][5]
        c, v = divmod(noisy["plays"][i]["clock"], 60), divmod(int(truth[i]), 60)
        run = subprocess.run([sys.executable, noscore.__file__, film, log, "--hint", f"2:{c[0]}:{c[1]:02}={v[0]}:{v[1]:02}"],
                             capture_output=True, text=True, check=True)
        o = json.loads(run.stdout)
        got = noscore.signals(film)
    n = min(len(got["side"]), len(sig["side"]))
    assert got["follows"] and np.corrcoef(got["side"][:n], sig["side"][:n])[0, 1] > .95
    near = lambda a, b, tol: np.mean([min(abs(x - y) for y in b) < tol for x in a])
    assert near(sig["whistle"], got["whistle"], 1) > .8 and near(sig["horn"], got["horn"], 1.5) > .8
    e, b, sure = score(noisy["plays"], o, truth).T
    print(f"  {o['notes']} within 5 s {(e <= 5).mean():.0%}, sure {sure.mean():.0%}, sure but over 5 s off "
          f"{(e[sure > 0] > 5).mean():.1%}")
    assert o["ok"] and (e <= 5).mean() > .55 and (e[sure > 0] > 10).mean() < .02


if __name__ == "__main__":
    if "--table" in sys.argv:
        table()
    else:
        for name, check in [(k, v) for k, v in list(globals().items()) if k.startswith("test_")]:
            check()
            print("ok", name, flush=True)
