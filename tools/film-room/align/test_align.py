"""Checks for the video line-up. python3 tools/film-room/align/test_align.py

The first group feeds made-up readings to the matcher. The last draws a short film with a score bug and runs the whole path on it.
"""
import os
import subprocess
import sys
import tempfile

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fit as F                                                                                  # noqa: E402
import read as R                                                                                 # noqa: E402

BOX = {"box": [0, 0, 1, 1]}


def game(n=24, seed=1):
    """A log of n baskets, 40 seconds of game clock apart, and film readings for it: 100 s of warmup, a 25 s stop after every fourth."""
    rng = np.random.default_rng(seed)
    plays, truth, score, t, clock = [], [], [0, 0], 100., 1200.
    clocks, sides, stops = [], [[], []], []
    for i in range(n):
        side, pts = int(rng.integers(2)), int(rng.choice([2, 2, 3]))
        end = clock - 40
        stops.append((t, clock, t + 40))
        t, clock = t + 40, end
        score[side] += pts
        truth.append(t)
        plays.append({"i": i, "period": 1, "clock": int(clock), "score": list(score), "kind": "fg",
                      "text": f"Man makes {'three point ' if pts == 3 else ''}shot"})
        if i % 4 == 3:
            stops.append((t, clock, t + 25))
            t += 25
    show = lambda x: max([0] + [k for k in range(len(truth)) if truth[k] + 2 <= x], default=0) if truth[0] + 2 <= x else -1
    for a, c, b in stops:
        for x in np.arange(a, b, .25):
            run = b - a == 40
            clocks.append([round(float(x), 2), [int(np.ceil(c - (x - a) if run else c))]])
            if len(clocks) % 2:
                k = show(x)
                for s in (0, 1):
                    sides[s].append([round(float(x), 2), [plays[k]["score"][s] if k >= 0 else 0]])
    pbp = {"periods": {"count": 2, "seconds": 1200, "ot": 300}, "teams": ["A", "B"], "plays": plays}
    lay = BOX | {"ticks": 9, "clock": clocks, "nums": [BOX | {"reads": s} for s in sides], "period": []}
    return {"length": t, "size": [1, 1], "fps": 4, "kind": "overlay", "layouts": [lay]}, pbp, truth


def far(out, truth):
    return [abs(p["video_time"] - truth[p["i"]]) for p in out["plays"] if p["video_time"] is not None]


def test_every_play_lands():
    read, pbp, truth = game()
    out = F.fit(read, pbp)
    assert out["ok"], out["why"]
    assert len(far(out, truth)) == len(truth) and max(far(out, truth)) < 1.6, far(out, truth)
    assert all(p["sure"] for p in out["plays"])


def test_another_game_is_refused():
    read, _, _ = game()
    _, other, _ = game(seed=5)
    assert not F.fit(read, other)["ok"]


def test_nothing_to_read_is_refused():
    _, pbp, _ = game()
    out = F.fit({"length": 9, "size": [1, 1], "fps": 4, "kind": None, "layouts": []}, pbp)
    assert not out["ok"] and not out["plays"]


def test_a_cut_is_missing_not_guessed():
    read, pbp, truth = game()
    a, b = truth[9] - 10, truth[10] + 10                       # throw away the film around plays 9 and 10
    lay = read["layouts"][0]
    shut = lambda rows: [[t - (b - a if t >= b else 0), v] for t, v in rows if t < a or t >= b]
    lay["clock"] = shut(lay["clock"])
    for n in lay["nums"]:
        n["reads"] = shut(n["reads"])
    out = F.fit(read, pbp)
    assert out["ok"]
    by = {p["i"]: p for p in out["plays"]}
    assert by[9]["video_time"] is None and by[10]["video_time"] is None, (by[9], by[10])
    assert abs(by[14]["video_time"] - (truth[14] - (b - a))) < 1.6


def test_a_replay_does_not_move_the_clock():
    read, pbp, truth = game()
    lay = read["layouts"][0]
    t0 = truth[3] + 4                                          # during the stop after play 3, eight seconds of an older clock and score
    old = [v for t, v in lay["clock"] if truth[3] - 14 <= t < truth[3] - 6]
    k = 0
    for row in lay["clock"]:
        if t0 <= row[0] < t0 + 8:
            row[1] = old[k]
            k += 1
    out = F.fit(read, pbp)
    assert out["ok"] and max(far(out, truth)) < 1.6


def test_misread_scores_are_outvoted():
    run = F.runs([[i / 2, [v]] for i, v in enumerate([9] * 20 + [11] * 8 + [111] * 4 + [11] * 9 + [1] * 3 + [11] * 9 + [13] * 20 + [131] * 5 + [13] * 9)])
    assert [r[2] for r in run] == [9, 11, 13], run


def test_a_late_log_is_not_called_sure():
    read, pbp, truth = game()
    miss = {"i": 99, "period": 1, "clock": 900, "score": pbp["plays"][5]["score"], "kind": "reb", "text": "Rebound"}
    pbp["plays"].append(miss)                                  # logged after the whole game: its clock can't be trusted
    assert not next(p for p in F.fit(read, pbp)["plays"] if p["i"] == 99)["sure"]


def late_score(read, truth, late):
    """The same film with the operator posting basket k `late[k]` seconds after it, instead of two."""
    lay = read["layouts"][0]
    for s in (0, 1):
        was = lay["nums"][s]["reads"]
        value = lambda k: next(v for t, v in was if t >= truth[k] + 2.5)
        up = [(truth[k] + late.get(k, 2), value(k)) for k in range(len(truth) - 1)]
        lay["nums"][s] = BOX | {"reads": [[t, max([[0]] + [v for u, v in up if u <= t])] for t, _ in was]}


def test_an_operator_who_is_often_slow():
    """From the first real college game: a third of the scores went up 6 to 9 seconds late, and the clips must not follow them."""
    read, pbp, truth = game()
    late_score(read, truth, {k: 6 + k % 4 for k in range(1, 23, 3)})
    out = F.fit(read, pbp)
    assert out["ok"], out["why"]
    sure = [p for p in out["plays"] if p["sure"]]
    assert len(sure) >= 20 and max(abs(p["video_time"] - truth[p["i"]]) for p in sure) < 2, far(out, truth)


def test_a_score_far_too_late_is_not_called_sure():
    """Same game: Gibbons's layup was logged 10 seconds before it went in, which only the score, 14 seconds late, gave away."""
    read, pbp, truth = game()
    late_score(read, truth, {k: 6 + k % 4 for k in range(1, 23, 3)} | {9: 22})
    out = F.fit(read, pbp)
    assert out["ok"] and not out["plays"][9]["sure"], out["plays"][9]


def test_a_rebound_after_free_throws_comes_after_them():
    """Same game: the clock stood still from the whistle on, so the rebound of the last free throw was put 25 seconds early."""
    read, pbp, truth = game()
    k = 7                                                      # the clock stops for 25 s after this basket
    x = pbp["plays"][k]
    pbp["plays"][k + 1:k + 1] = [x | {"kind": "ft", "text": "Man at the line: 0 of 2"}, x | {"kind": "reb", "text": "Other rebound def"}]
    for i, p in enumerate(pbp["plays"]):
        pbp["plays"][i] = p | {"i": i}
    ft, reb = F.fit(read, pbp)["plays"][k + 1:k + 3]
    assert truth[k] < ft["video_time"] < ft["until"] < reb["video_time"] <= truth[k] + 26, (truth[k], ft, reb)
    assert not reb["sure"]


def test_a_foul_logged_one_second_off_the_scoreboard():
    """From two real games: the clock stops at 9:21 for 20 seconds, the log says 9:20. The foul is at the whistle, not the restart."""
    read, pbp, truth = game()
    for k in (3, 11, 19):
        pbp["plays"].append({"i": 100 + k, "period": 1, "clock": pbp["plays"][k]["clock"] - 1, "score": pbp["plays"][k]["score"],
                             "kind": "foul", "text": "Man foul"})
    out = {p["i"]: p for p in F.fit(read, pbp)["plays"]}
    for k in (3, 11, 19):
        assert abs(out[100 + k]["video_time"] - truth[k]) < 3, (k, out[100 + k], truth[k])


def test_a_log_that_runs_late_does_not_make_the_clips_late():
    """From a real men's game: the scorer often logged a basket 2 to 5 seconds after it went in, and the screen showed it first."""
    for seed in range(1, 6):
        read, pbp, truth = game(seed=seed)
        rng = np.random.default_rng(seed)
        for p in pbp["plays"]:
            p["clock"] -= int(rng.integers(1, 6)) if p["i"] % 4 != 3 else 0
        out = F.fit(read, pbp)
        assert out["ok"] and max(far(out, truth)) <= 2, (seed, out["why"], sorted(far(out, truth))[-4:])


def test_a_miss_stays_ahead_of_its_putback():
    """From the same game: a miss logged at 0:23 was shown after the putback logged at 0:20, because only the putback could be corrected."""
    read, pbp, truth = game()
    for p in pbp["plays"]:
        p["clock"] -= 5 if p["i"] % 4 != 3 else 0
    for k in (5, 9, 13):
        b = pbp["plays"][k]
        b["i"] = 1000 + 10 * k
        pbp["plays"].append(b | {"i": 1000 + 10 * k - 1, "clock": b["clock"] + 2, "score": pbp["plays"][k - 1]["score"], "text": "Man misses layup"})
    for p in pbp["plays"][:24]:
        p["i"] = 1000 + 10 * pbp["plays"].index(p)
    out = {p["i"]: p for p in F.fit(read, pbp)["plays"]}
    for k in (5, 9, 13):
        assert -4 <= out[1000 + 10 * k - 1]["video_time"] - truth[k] <= 0, (k, out[1000 + 10 * k - 1], truth[k])


def test_a_clock_often_out_of_view():
    """The clock above one basket shows only while the camera is on that end. Plays in between are placed from both sides, and a play
    is sure only where that leaves no room."""
    for seed in range(1, 6):
        read, pbp, truth = game(seed=seed)
        for k in range(3, 24, 4):                              # the log has a foul at each stop
            pbp["plays"].append({"i": 100 + k, "period": 1, "clock": pbp["plays"][k]["clock"], "score": pbp["plays"][k]["score"],
                                 "kind": "foul", "text": "Man foul"})
        read["kind"] = "score and wall clock"
        lay = read["layouts"][0]
        rng = np.random.default_rng(seed)
        shut = [(t, t + rng.uniform(25, 70)) for t in np.arange(110, 1100, 85)]
        lay["clock"] = [x for x in lay["clock"] if not any(a < x[0] < b for a, b in shut)]
        out = F.fit(read, pbp)
        when = dict(enumerate(truth)) | {100 + k: truth[k] for k in range(3, 24, 4)}
        assert out["ok"], out["why"]
        sure = [abs(p["video_time"] - when[p["i"]]) for p in out["plays"] if p["sure"]]
        assert len(sure) >= 18 and max(sure) <= 3, (seed, len(sure), max(sure))


def test_no_log_still_finds_baskets():
    read, _, truth = game()
    out = F.tag(read)
    got = [p["video_time"] for p in out["plays"] if p["kind"] == "score"]
    assert out["ok"] and len(got) == len(truth) and max(abs(a - b) for a, b in zip(got, truth)) < 1.6


def test_clock_text():
    assert R.values("Q:521", True) == [52] and R.values("4:06") == [246] and R.values("45.3", True)[0] == 45.3
    assert 372 in R.values("6.1~6:12", True) and R.values("DUKE 45", False) == []
    assert R.period("1ST HALF") == 1 and R.period("2OT") == 5 and R.period("HOST") is None


def test_score_digits_are_found_by_how_they_change():
    """From a real men's game: small red digits the text finder never saw. What stays put, changes in steps and climbs is a score."""
    rng = np.random.default_rng(3)
    floor, looked = cv2.resize(rng.integers(60, 220, (45, 160, 3), np.uint8), (2560, 720), interpolation=cv2.INTER_CUBIC), []
    for i in range(40):
        for k in (0, 1):
            im = np.roll(floor, int(rng.integers(2560)), 1)[:, :1280].copy()
            cv2.rectangle(im, (560, 590), (760, 680), (110, 60, 20), -1)
            cv2.putText(im, "2/18/2015", (600, 672), 0, .7, (240, 240, 240), 2)
            for x, v in ((600, i), (690, 10 + i // 2)):
                cv2.rectangle(im, (x - 4, 604), (x + 44, 644), (25, 25, 25), -1)
                cv2.putText(im, f"{v:2d}", (x, 638), 0, 1., (40, 30, 235), 2)
            looked.append((i * 20., k, [], cv2.imencode(".jpg", im)[1]))
    got = sorted(R.stepping(looked, (1280, 720)))
    assert len(got) == 2 and abs(got[0][2] - 643) < 14 and abs(got[1][2] - 733) < 14, got


def test_lit_bars_are_read_exactly():
    """A text reader takes a lit 7 for a 1, and 11 for a box. Which of the seven bars are on leaves no doubt."""
    spans = ((2, 0, 14, 3), (0, 2, 3, 15), (13, 2, 16, 15), (2, 14, 14, 17), (0, 16, 3, 29), (13, 16, 16, 29), (2, 28, 14, 31))
    lit = {}
    for k, v in R.BARS.items():
        lit.setdefault(v, k)

    def draw(n):
        im = np.full((35, 40, 3), (30, 34, 30), np.uint8)
        for k, d in enumerate(f"{n:2d}"):
            for on, (a, b, c, e) in zip(lit.get(d, "0" * 7), spans):
                if on == "1":
                    cv2.rectangle(im, (a + 2 + 19 * k, b + 2), (c + 1 + 19 * k, e + 1), (90, 40, 250), -1)
        return cv2.GaussianBlur(im, (3, 3), 0)
    assert R.says([draw(n) for n in range(100)]) == [str(n) for n in range(100)]
    half = draw(77)
    half[:18] = half[:18] // 2 + 60                            # one bar in doubt, as in the middle of a change: no reading, not a guess
    assert R.bars(half[2:-2, 2:-2]) in (None, "77")


def test_the_whole_game_settles_a_one_that_may_be_a_seven():
    """The clock above the basket, as read off a real film: the 7 of 7:36 taken for a 1 all the way through, the first 1 of 13:25 lost,
    and a stretch that is no clock at all."""
    def stretch(at, start, n, show):
        ts = [at + k / 2 for k in range(n)]
        w = [R.like(show(start - k // 2)) for k in range(n)]
        return ts, R.countdown(list(zip(ts, w)))
    mmss = lambda v: f"{v // 60}{v % 60:02d}"
    runs = [stretch(100, 14 * 60 + 42, 60, mmss), stretch(178, 13 * 60 + 25, 16, lambda v: mmss(v)[1:]), stretch(300, 11 * 60 + 5, 30, mmss),
            stretch(400, 5 * 60 + 5, 8, lambda v: "111"), stretch(500, 8 * 60, 20, mmss),
            stretch(560, 7 * 60 + 36, 28, lambda v: "1" + mmss(v)[1:]), stretch(620, 6 * 60 + 28, 40, mmss)]
    got = {ts[0]: path[0] for ts, path in R.settle(runs)}
    assert got[178] == 13 * 60 + 25 and got[560] == 7 * 60 + 36 and got[100] == 14 * 60 + 42 and got[620] == 6 * 60 + 28, got
    assert R.like("PERIOD") is None


def test_whole_path_on_a_drawn_film():
    """Two minutes from the middle of a game, with a score bug, a shot clock and a scrolling ticker, from pixels to clips."""
    with tempfile.TemporaryDirectory() as d:
        path, fps, rng = os.path.join(d, "a.mp4"), 10, np.random.default_rng(3)
        makes = [(18, 0, 2), (33, 1, 3), (47, 0, 2), (62, 1, 2), (80, 0, 3), (95, 1, 2), (110, 0, 2)]
        p = subprocess.Popen(["ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "640x360", "-r", str(fps), "-i", "-",
                              "-c:v", "libx264", "-crf", "26", "-pix_fmt", "yuv420p", path], stdin=subprocess.PIPE)
        put = lambda im, s, x, y, c=(255, 255, 255): cv2.putText(im, s, (x, y), cv2.FONT_HERSHEY_SIMPLEX, .6, c, 2, cv2.LINE_AA)
        floor = cv2.resize(rng.integers(90, 170, (18, 32, 3), np.uint8), (640, 360), interpolation=cv2.INTER_LINEAR)
        for n in range(120 * fps):
            t = n / fps
            im, left = np.roll(floor, n % 640, 1).copy(), int(np.ceil(700 - t))
            sc = [31 - 4 * k + sum(q for m, s, q in makes if s == k and m + 2 <= t) for k in (0, 1)]
            cv2.rectangle(im, (90, 300), (560, 332), (60, 30, 20), -1)
            put(im, "HOU", 100, 323), put(im, str(sc[0]), 165, 323), put(im, "DEN", 230, 323), put(im, str(sc[1]), 290, 323)
            put(im, f"{left // 60}:{left % 60:02d}", 390, 323), put(im, str(30 - int(t) % 30), 510, 323, (80, 80, 255))
            put(im, "UTA 55 LAL 61 7:12", 640 - (n * 4) % 900, 354)
            p.stdin.write(im.tobytes())
        p.stdin.close()
        p.wait()
        score, plays = [31, 27], [{"i": 99, "period": 1, "clock": 705, "score": [31, 27], "kind": "fg", "text": "makes shot"}]
        for i, (m, s, q) in enumerate(makes):
            score[s] += q
            plays.append({"i": i, "period": 1, "clock": 700 - m, "score": list(score), "kind": "fg",
                          "text": f"makes {'three point ' if q == 3 else ''}shot"})
        out = F.fit(R.read(path), {"periods": {"count": 4, "seconds": 720, "ot": 300}, "teams": ["HOU", "DEN"], "plays": plays})
        assert out["ok"], out["why"]
        off = [abs(p["video_time"] - makes[p["i"]][0]) for p in out["plays"] if p["i"] < 99 and p["video_time"] is not None]
        assert len(off) == len(makes) and max(off) < 1.6, off


if __name__ == "__main__":
    bad = 0
    for name, f in [(k, v) for k, v in list(globals().items()) if k.startswith("test_")]:
        try:
            f()
            print("ok  ", name)
        except AssertionError as e:
            bad += 1
            print("FAIL", name, str(e)[:300])
    sys.exit(bool(bad))
