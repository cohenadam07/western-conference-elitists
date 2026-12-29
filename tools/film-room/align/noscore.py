"""Line up a play-by-play with game film that has no readable scoreboard.

    python3 tools/film-room/align/noscore.py VIDEO PBP.json [--hint 1:12:34=05:10] > out.json

Two clues come out of the film. Where the camera looks (or, if it never moves, where the moving bodies are) says which end the
ball is at. The sound says when a whistle or horn blew. The play-by-play says which team had the ball at every moment of the
game clock, and where the clock stopped. While the clock runs, film time and game time move together, second for second; at a
stoppage the film runs on for an unknown while, or was cut. `fit` weighs every such path through the film at once, so each play
comes back with a time and with how far off that time could be.

It refuses when the film fits this game no better than it fits the same game scrambled. A person's readings (hints) pin the
path: with them it still answers near the hints when the film's own clues are useless, and says so.

Tested only on invented film so far (test_noscore.py). `signals` (film to clues) and `fit` (clues to times) work alone, so
either can be tested without the other. Needs numpy, scipy, OpenCV and ffmpeg.
"""
import argparse
import json
import re
import subprocess
import sys
from collections import Counter, defaultdict

import numpy as np
from scipy.ndimage import median_filter
from scipy.stats import norm

# How long the clock stays stopped, by kind: (share, average seconds) of the usual wait, the same for a long-tailed one, and how
# often a whistle starts it. What is left of the shares is the chance the film skips it. Averages come from five real college
# games' logged times, widened for film without TV timeouts and film cut at timeouts.
STOPS = {"timeout": (.45, 65, .43, 160, .5), "review": (.6, 100, .35, 100, .3), "ft": (.84, 52, .13, 110, .6),
         "foul": (.84, 27, .13, 70, .65), "jump": (.8, 25, .15, 60, .6), "sub": (.6, 28, .35, 80, .4),
         "tov": (.87, 19, .08, 60, .6), "dead": (.8, 20, .15, 60, .6), "late": (0, 9, .9, 9, 0), "none": (.8, 16, .18, 50, .5),
         "half": (.5, 900, .4, 400, 0), "quarter": (.6, 130, .3, 120, 0)}
CHANCE = {"timeout": .97, "review": .9, "ft": .96, "foul": .96, "jump": .85, "sub": .95, "tov": .9, "dead": .85, "late": .6}
SPREAD = {-2: .03, -1: .09, 0: .76, 1: .09, 2: .03}      # a stop's logged clock against the true one, seconds
LIVE, IDLE = .5, .1  # a second of camera evidence, discounted since seconds repeat each other: clock on, clock off
STILL = .3           # the same for how much is moving, which counts only once the film has shown what it is worth
ASTRAY = (.004, .05)  # each second: the camera (or the log) stops telling us where the ball is, and tells us again
STRAY = .5           # a whistle with no stop to explain it, against one that starts a stop
FPS = 5              # film frames looked at each second
EDGE = 1e-5          # film that starts after the tip, or ends before the final horn
NEAR = 5             # sure = at least SURE chance of being within this many seconds; the second bar is for a weaker fit or log
SURE = (.98, .988)
MARGIN = 10          # how far the real game must beat the best scrambled one to answer at all, in log odds
STRONG = 25          # and to count as a good fit


# ---------------------------------------------------------------- the play-by-play

def sort_kind(p):
    k, t = str(p.get("kind", "")).lower(), str(p.get("text", "")).lower()
    for name, pat in (("review", r"challenge|review"), ("timeout", r"time ?out"), ("ft", r"^ft$|free ?throw"),
                      ("sub", r"^sub|subbing"), ("foul", r"foul"), ("jump", r"jump ?ball"), ("tov", r"^tov|^to$|turnover"),
                      ("stl", r"^stl|steal"), ("blk", r"^blk|block"), ("reb", r"^reb|rebound"),
                      ("fg", r"^fg|shot|jumper|layup|dunk|pointer|tip")):
        if re.search(pat, k) or (name != "fg" and k not in ("fg", "reb", "tov", "stl", "blk", "ft") and re.search(pat, t)):
            return name
    return "fg" if re.search(r"\b(makes?|made|miss(es|ed)?)\b", t) else k


def teams_of(pbp, kinds):
    """0 away, 1 home or None for each play: as given, else from the score, a team's name, or a player seen elsewhere."""
    names = [str(n[0] if isinstance(n, (list, tuple)) else n).lower() for n in pbp.get("teams", ["", ""])]
    plays, out, before, votes = pbp["plays"], [], [0, 0], defaultdict(Counter)

    def who(p):                                               # the capitalised words a play's text starts with
        name = []
        for w in re.sub(r"(?i)^(technical )?foul on ", "", p.get("text", "")).split():
            if not w[0].isupper() or re.match(r"(?i)defensive|offensive|steal|block|rebound|turnover|foul|team|deadball", w):
                break
            name.append(w.strip(".").lower())
        return " ".join(name)
    for p, k in zip(plays, kinds):
        t, up = p.get("team"), [a - b for a, b in zip(p["score"], before)] if p.get("score") else [0, 0]
        before = p.get("score") or before
        if t not in (0, 1):
            t = int(up[1] > 0) if k in ("fg", "ft") and (up[0] > 0) != (up[1] > 0) else None
        if t is None:
            hit = [i for i, n in enumerate(names) if n and re.search(rf"\b{re.escape(n)}\b", p.get("text", "").lower())]
            t = hit[0] if len(hit) == 1 else None
        if t is not None and who(p):
            votes[who(p)][t] += 1
        out.append(t)
    return [votes[who(p)].most_common(1)[0][0] if t is None and votes.get(who(p)) else t for t, p in zip(out, plays)]


def script(pbp):
    """The game as the film should show it, a list of periods: `ball[k]` = chance the ball is at the end the AWAY team attacks
    in the period's k-th second; `stop[k]` = (kind, chance, where the ball waits) for a stop once k seconds are gone."""
    per, plays, text = pbp["periods"], pbp["plays"], [str(p.get("text", "")).lower() for p in pbp["plays"]]
    n, kinds = per.get("count", 2), [sort_kind(p) for p in plays]
    team, last = teams_of(pbp, kinds), max([per.get("count", 2)] + [p["period"] for p in plays])
    missing = len({"foul", "timeout", "sub"} - set(kinds))     # the less a log says about stops, the more there are to find
    out = []
    for h in range(1, last + 1):
        L = int(per["seconds"] if h <= n else per.get("ot", 300))
        idx = [i for i, p in enumerate(plays) if p["period"] == h and 0 <= p["clock"] <= L]
        spots, shot, groups = [], None, defaultdict(list)
        for i in idx:
            k, t, at = kinds[i], team[i], L - plays[i]["clock"]
            groups[int(round(at))].append(i)
            lost = any(kinds[j] == "tov" and plays[j]["clock"] == plays[i]["clock"] for j in idx if abs(i - j) < 4)
            if t is None or k not in ("fg", "ft", "tov", "reb", "stl", "foul") or (
                    k == "foul" and (lost or not spots or at - spots[-1][0] < 6)):
                continue
            made = k in ("fg", "ft") and not re.search(r"miss|: 0 of", text[i])
            end = t if k in ("fg", "ft", "tov") else 1 - t
            if k == "reb":
                end = shot if shot is not None else (t if "off" in text[i] else 1 - t)
            shot = t if k in ("fg", "ft") else shot
            spots.append((at, end, "made" if made else "tov" if k == "tov" else "live", {"tov": .82, "foul": .78}.get(k, .95)))
        ball = np.full(L, .5)
        for (a, e0, how, _), (b, e1, _, sure) in zip([(0, None, "live", 0)] + spots, spots):
            t = np.arange(int(a), int(np.ceil(b))) + .5
            t = t[(t >= 0) & (t < L)]
            mean, sd = {"made": (6.5, 2.5), "live": (3.5, 1.8), "tov": (4.5, 3)}[how]
            gone = norm.cdf(t, a + min(mean, .55 * (b - a)), np.hypot(min(sd, .3 * (b - a)), 1.3)) if e0 != e1 else 1 + 0 * t
            there = sure * gone + (1 - sure) * (1 - gone)
            ball[t.astype(int)] = there if e1 == 0 else 1 - there
        loose = (.007, .013, .02, .02)[missing]
        stop = [("none", loose, .5 + .7 * (ball[max(0, min(k, L) - 1)] - .5)) for k in range(L + 1)]
        late = 60 if n == 2 else 120
        for at, g in groups.items():
            ks, tx = {kinds[i] for i in g}, " ".join(text[i] for i in g)
            kind = next((k for k in ("timeout", "review", "ft", "foul", "jump", "sub") if k in ks), None)
            if kind is None and "tov" in ks and "stl" not in ks:
                kind = "tov"
            if kind is None and re.search(r"dead ?ball|team rebound|out of bounds", tx):
                kind = "dead"
            if kind is None and "fg" in ks and "miss" not in tx and L - at < late and (h >= n or n == 4):
                kind = "late"
            line = [team[i] for i in g if kinds[i] == "ft" and team[i] is not None]
            for d, w in SPREAD.items() if kind else ():
                if 0 < at + d < L and w * CHANCE[kind] > stop[at + d][1]:
                    spot = stop[at + d][2] if kind not in ("timeout", "review", "sub") else .5
                    stop[at + d] = (kind, w * CHANCE[kind], (.1, .9)[line[-1] == 0] if line and kind == "ft" else spot)
        out.append({"L": L, "ball": ball, "stop": stop, "loose": loose, "swap": h > n / 2,
                    "gap": "half" if h == n // 2 else "quarter"})
    return out, kinds


# ---------------------------------------------------------------- film to clues

def ends(x, win=300, step=30):
    """Raw left-right position (one a second, nan = unknown) -> -1 at the left end, 1 at the right. The ends are found from
    the film itself, a few minutes at a time, so slow drift in the raw position washes out."""
    x = np.asarray(x, float)
    if np.isfinite(x).sum() < 30:
        return np.full(len(x), np.nan)
    whole = np.subtract(*np.nanpercentile(x, [92, 8]))
    if whole <= 0:
        return np.full(len(x), np.nan)
    at, mid, half = [], [], []
    for c in range(0, len(x) + step, step):
        w = x[max(0, c - win // 2):c + win // 2]
        if np.isfinite(w).sum() > win / 5:
            a, b = np.nanpercentile(w, [10, 90])
            at.append(c), mid.append((a + b) / 2), half.append(max((b - a) / 2, .35 * whole))
    if not at:
        return np.full(len(x), np.nan)
    t = np.arange(len(x))
    return np.clip((x - np.interp(t, at, mid)) / np.interp(t, at, half), -1.5, 1.5)


def camera(video):
    """Watch the film five times a second. Returns, for every second, where the action is (left to right, any unit), how much is
    moving, and whether the camera follows the ball or never moves."""
    import cv2
    cv2.setNumThreads(2)
    W, H = 320, 180
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-threads", "2", "-i", video, "-an", "-vf", f"fps={FPS},scale={W}:{H}:"
                          "flags=area", "-pix_fmt", "gray", "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
    orb, match = cv2.ORB_create(300), cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
    centre, marks, last = np.array([W / 2, H / 2, 1]), [], None        # marks: known views as (position, points, descriptors)
    x, known, rows, busy, n = 0., True, [], np.zeros(W - 16), 0

    def slide(a, b):
        """How far the camera's centre moved from view a to view b, from matching points, and the warp between them."""
        if len(a) < 10:
            return None, None
        M, ok = cv2.estimateAffinePartial2D(a, b, method=cv2.RANSAC, ransacReprojThreshold=2)
        if M is None or ok.sum() < max(10, .3 * len(a)) or not .6 < np.hypot(M[0, 0], M[1, 0]) < 1.6:
            return None, None
        return (cv2.invertAffineTransform(M) @ centre)[0] - W / 2, M
    while len(raw := p.stdout.read(W * H)) == W * H:
        im, speed, heat = np.frombuffer(raw, np.uint8).reshape(H, W), 0., None
        if last is not None:
            a, step = cv2.goodFeaturesToTrack(last, 150, .01, 7), None
            if a is not None:
                b, ok, _ = cv2.calcOpticalFlowPyrLK(last, im, a, None, winSize=(21, 21), maxLevel=3)
                step, M = slide(a[ok[:, 0] == 1], b[ok[:, 0] == 1])
            if step is None:
                known = False                                  # a cut, or a blur: find the place again from the known views
            else:
                x, speed = x + step, abs(step)
                heat = (cv2.absdiff(cv2.warpAffine(last, M, (W, H), borderMode=cv2.BORDER_REPLICATE), im)[:, 8:-8] > 20).sum(0)
        if n % FPS == 0:                                       # once a second, take out drift: compare with views seen before
            pts, des = orb.detectAndCompute(im, None)
            if des is not None and len(pts) > 25:
                xy, best = np.float32([q.pt for q in pts]), None
                for m in sorted(marks, key=lambda m: abs(m[0] - x))[:3 if known else 40]:
                    hit = match.match(m[2], des)
                    d, _ = slide(m[1][[h.queryIdx for h in hit]], xy[[h.trainIdx for h in hit]])
                    if d is not None and (best is None or abs(d) < abs(best[1])):
                        best = m[0] + d, d
                if best:
                    x, known = best[0], True
                if known and len(marks) < 60 and (not best or abs(best[1]) > W / 4):
                    marks.append((x, xy, des))
        rows.append((x if known else np.nan, speed, np.nan if heat is None else heat.mean() / H, heat))
        if heat is not None:
            busy += heat
        last, n = im, n + 1
    p.wait()
    if n < 60 * FPS:
        raise ValueError("The film could not be read, or is under a minute long.")
    each = lambda v: np.array([np.nanmedian(v[i:i + FPS]) if np.isfinite(v[i:i + FPS]).any() else np.nan
                               for i in range(0, n - FPS + 1, FPS)])
    pan = each(np.array([r[0] for r in rows]))
    move = np.log(each(np.array([r[2] for r in rows])) + 1e-3) + .5 * np.log1p(each(np.array([r[1] for r in rows])))
    follows = np.isfinite(pan).any() and np.subtract(*np.nanpercentile(pan, [95, 5])) > .15 * W
    if follows:
        return pan, move, True
    usual, cols = busy / n, np.arange(W - 16.)                 # a still camera: the middle of whatever moves more than usual
    heat = [np.maximum(r[3] - usual, 0) if r[3] is not None else np.zeros(W - 16) for r in rows]
    heat = [np.sum(heat[i:i + FPS], 0) for i in range(0, n - FPS + 1, FPS)]
    return np.array([(h * cols).sum() / h.sum() if h.sum() > 20 else np.nan for h in heat]), move, False


def sounds(video):
    """Seconds at which a whistle blew (a short pure tone, 2 to 4.7 kHz) and a horn sounded (a long loud chord)."""
    rate, size, hop = 16000, 1024, 256
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", video, "-vn", "-ac", "1", "-ar", str(rate), "-f", "s16le", "-"],
                         stdout=subprocess.PIPE)
    lo, hi, win = 128, 301, np.hanning(size).astype("f4")
    tail, W, tone, loud = np.zeros(size - hop, "f4"), [], [], []
    while len(raw := p.stdout.read(rate * 2 * 64)) > 2 * size:
        x = np.r_[tail, np.frombuffer(raw[:len(raw) // 2 * 2], "<i2").astype("f4")]
        k = (len(x) - size) // hop + 1
        S = np.lib.stride_tricks.sliding_window_view(x, size)[::hop][:k] * win
        S = 10 * np.log10(np.abs(np.fft.rfft(S, axis=1)) ** 2 + 1)
        tail = x[k * hop:]
        band = S[:, lo:hi]
        top = band.argmax(1)
        peak, half = band[np.arange(k), top], lambda d: S[np.arange(k), (top + lo) // 2 + d]     # half: an octave down
        under = np.max([half(d) for d in (-1, 0, 1)], 0) - np.median([half(d) for d in (-9, -7, -5, 5, 7, 9)], 0)
        W.append(np.c_[top + lo, peak, peak - np.percentile(band, 60, axis=1), under])
        low = S[:k // 16 * 16, 8:160].reshape(-1, 16, 152).mean(1)      # quarter-second blocks, 125 Hz to 2.5 kHz
        tone.append(low - median_filter(low, (1, 15)) > 9)
        loud.append(low.max(1))
    p.wait()
    if not W:
        return [], []
    W, tone, loud = np.concatenate(W), np.concatenate(tone), np.concatenate(loud)
    calm = lambda v, n: np.interp(np.arange(len(v)), np.arange(0, len(v), n),
                                  [np.median(v[max(0, i - n):i + n]) for i in range(0, len(v), n)])
    on = (W[:, 2] > 14) & (W[:, 1] > calm(W[:, 1], 1900) + 8) & (W[:, 3] < 10)
    whistles, horns, sec = [], [], hop / rate
    for a, b in runs(on, 3):
        f = W[a:b, 0][on[a:b]]
        if .18 <= (b - a) * sec <= 2.5 and np.ptp(np.percentile(f, [10, 90])) <= 14 and on[a:b].mean() > .6:
            if not whistles or a * sec - whistles[-1] > 1.5:
                whistles.append(a * sec)
    held = np.zeros(len(tone), bool)
    held[2:] = (tone[2:] & tone[1:-1] & tone[:-2]).sum(1) >= 5
    held &= loud > calm(loud, 120) + 6
    for a, b in runs(held, 1):
        if b - a >= 2 and (not horns or (a - 2) * .256 - horns[-1] > 5):
            horns.append((a - 2) * .256)
    return [w for w in whistles if not any(-.3 < w - h < 3 for h in horns)], horns


def runs(on, gap):
    """Stretches where `on` holds, forgiving breaks up to `gap` long: [(start, end)]."""
    out = []
    for i in np.flatnonzero(on):
        if out and i - out[-1][1] <= gap:
            out[-1][1] = i + 1
        else:
            out.append([i, i + 1])
    return out


def signals(video):
    """Film to clues, in the shape `fit` takes."""
    pan, move, follows = camera(video)
    whistle, horn = sounds(video)
    return {"side": ends(pan), "move": move, "whistle": whistle, "horn": horn, "follows": follows}


# ---------------------------------------------------------------- clues to times

class Model:
    """Weighs every path from game clock to film time at once, one film second at a time (a hidden Markov model).

    A path is always at one place on the game clock, with the ends one way round or the other (2 rows), and either live, live
    with the camera astray, or in one of five stages of waiting: four in turn for a usual stop, one for a long one."""

    def __init__(self, sig, use=True):
        side = np.asarray(sig["side"], float)
        self.V, self.use = len(side), use
        move = np.asarray(sig.get("move", np.full(self.V, np.nan)), float)
        self.m = np.full(self.V, 8)
        if np.isfinite(move).sum() > 60:
            eighths = np.nanquantile(move, np.arange(1, 8) / 8)
            self.m = np.where(np.isfinite(move), np.searchsorted(eighths, np.nan_to_num(move)), 8)
        self.busy = np.ones((2, 9))                           # [clock on or off][how much moves] against the usual
        self.s = np.rint(32 * np.clip(1 / (1 + np.exp(-3 * np.nan_to_num(side))), .08, .92)).astype(int)    # 16 = no idea
        self.blow, self.horn = self.near(sig.get("whistle", []), .01, 1.2), self.near(sig.get("horn", []), .003, 1.5)
        self.stray = np.ones(self.V)
        for t in sig.get("whistle", []) if use else ():
            self.stray[min(self.V - 1, int(t))] = STRAY

    def near(self, times, least, sd):
        """How much likelier than usual a whistle (or horn) is around each second, given how often this film has one."""
        if not self.use:
            return np.ones(self.V + 1)
        x, k = np.arange(self.V + 1.), np.zeros(self.V + 1)
        for t in times:
            a, b = max(0, int(t - 6)), min(self.V + 1, int(t + 7))
            k[a:b] = np.maximum(k[a:b], norm.pdf(x[a:b], t, sd))
        return k / max(least, len(times) / max(1, self.V))

    def lay(self, per):
        """The game as flat arrays, one entry per place on the clock, all periods end to end."""
        at, q, w, S, how = [], [], [], [], []
        for h, p in enumerate(per):
            at.append(len(q))
            for k in range(p["L"] + 1):
                kind, chance, wait = p["stop"][k]
                last = k == p["L"]
                q.append(.5 if last else p["ball"][k]), w.append(.5 if last else wait)
                S.append(0 if k == 0 else 1 if last else chance + p["loose"] * (kind != "none"))
                how.append(STOPS[p["gap"] if last else kind])
        see = lambda q, u: np.exp(u * self.use * np.log(2 * np.stack([[x * s + (1 - x) * (1 - s) for x in (q, 1 - q)]
                                                                     for s in np.arange(33) / 32])))
        a, ma, b, mb, blown = np.array(how, float).T
        ends = np.array([i + p["L"] for i, p in zip(at, per)])
        turn = [.98 if p["swap"] != n["swap"] else .03 for p, n in zip(per, per[1:])]
        return (at, ends, np.array(turn), np.array(S), a, 1 - np.minimum(1, 4 / ma), b, 1 - 1 / mb, 1 - a - b, blown,
                see(np.array(q), LIVE), see(np.array(w), IDLE))

    def run(self, per, pins=(), want=()):
        """Total weight of all paths (log). With `want` = [(period, k)], also when the clock gets to each of those places and
        when it leaves (weights per film second; they add up to the chance that moment is on the film at all)."""
        at, ends, turn, S, wa, ra, wb, rb, cut, blown, live, idle = self.lay(per)
        V, J, t = self.V, len(S), np.arange(self.V + 1.)
        soft = lambda x: np.exp(-.5 * (np.maximum(0, x) / 2) ** 2)      # a reading: got there by then, and not gone before
        pin = [(at[h] + k, soft(t - v - 1.5), soft(v - 2.5 - t)) for h, k, v in pins]
        on, idling = self.stray * self.busy[0][self.m] ** STILL, self.busy[1][self.m] ** STILL
        first, final = min([p[0] for p in pin], default=J), max([p[0] for p in pin], default=0)
        want = np.array([at[h] + k for h, k in want], int)
        inner = ends[:-1]

        def heard(v):
            x = 1 - blown + blown * self.blow[v]
            x[ends] = .4 + .6 * self.horn[v]
            return x

        def cross(x):                                         # out of a break: next period, ends swapped or not
            return x * (1 - turn) + x[::-1] * turn
        go, dark, wait, scale, total = np.zeros((2, J)), np.zeros((2, J)), np.zeros((5, 2, J)), 0., []
        go[:, :first] = EDGE
        go[:, ends] = 0
        go[:, 0] = .5 / (V + 1)
        came, left, logs = np.zeros((V + 1, 2, 2, len(want))), np.zeros((V + 1, 2, 2, len(want))), np.zeros(V + 1)
        (lose, find), kept, self.seen = ASTRAY, [], []
        for j, a, b in pin:
            go[:, j] *= b[0]
        for v in range(V + 1):
            if v:
                come, off = np.zeros((2, J)), np.zeros((2, J))
                seen, blind = go * live[self.s[v - 1]] * on[v - 1], dark * on[v - 1]
                off[:, 1:] = (seen * lose + blind * (1 - find))[:, :-1]
                come[:, 1:] = (seen * (1 - lose) + blind * find)[:, :-1]
                wait[:4] *= idle[self.s[v - 1]]
                wait *= idling[v - 1]
                out = wait[3] * (1 - ra) + wait[4] * (1 - rb)
                wait[1:4] = wait[1:4] * ra + wait[:3] * (1 - ra)
                wait[0] *= ra
                wait[4] *= rb
                for j, a, _ in pin:
                    come[:, j] *= a[v]
                    off[:, j] *= a[v]
                stop = (come + off) * S * heard(v)
                total.append(np.log(max(stop[:, -1].sum(), 1e-300)) + scale)
                stop[:, -1] = 0
                wait[0] += stop * wa
                wait[4] += stop * wb
                out += stop * cut
                go, dark = come * (1 - S) + out, off * (1 - S)
                go[:, inner + 1] += cross(out[:, inner])
                go[:, ends] = 0
                go[:, 0] += np.exp(min(500, -scale)) * .5 / (V + 1)
                for j, _, b in pin:
                    go[:, j] *= b[v]
                    dark[:, j] *= b[v]
                came[v] = come[:, want], off[:, want]
            left[v] = go[:, want], dark[:, want]
            m = go.sum() + dark.sum() + wait.sum()
            if m > 0:
                go /= m
                dark /= m
                wait /= m
                left[v] /= m
                came[v] /= m
                scale += np.log(m)
            logs[v] = scale
            if v % 5 == 0 and len(want):
                kept.append((go.astype("f4"), dark.astype("f4")))
        last = go[:, final:].sum() + dark[:, final:].sum() + wait[:, :, final:].sum()
        total.append(np.log(max(EDGE * last, 1e-300)) + scale)
        total = np.logaddexp.reduce(total)
        if total < -600:
            return None
        if not len(want):
            return total
        # the same sweep from the end of the film, then the two halves multiplied
        back = lambda x: EDGE * (np.arange(J) >= final) * np.ones_like(x)
        go, dark, wait, scale = back(go), back(go), back(wait), 0.
        for v in range(V, -1, -1):
            left[v] *= np.stack([go[:, want], dark[:, want]]) * np.exp(logs[v] + scale - total)
            for j, _, b in pin:
                go[:, j] *= b[v]
                dark[:, j] *= b[v]
            if v % 5 == 0:
                g, d = kept.pop()
                self.seen.append((v, np.exp(logs[v] + scale - total) * ((g * go).sum() + (d * dark).sum())))
            if not v:
                break
            go[:, ends] = 0
            res = go.copy()
            res[:, inner] = cross(go[:, inner + 1])
            rest = S * heard(v) * (cut * res + wa * wait[0] + wb * wait[4])
            come, off = go * (1 - S) + rest, dark * (1 - S) + rest
            come[:, -1] = off[:, -1] = np.exp(min(500, -scale)) * (.4 + .6 * self.horn[v])
            came[v] *= np.stack([come[:, want], off[:, want]]) * np.exp(logs[v] + scale - total)
            for j, a, _ in pin:
                come[:, j] *= a[v]
                off[:, j] *= a[v]
            new = np.empty_like(wait)
            new[:3] = wait[:3] * ra + wait[1:4] * (1 - ra)
            new[3] = wait[3] * ra + res * (1 - ra)
            new[4] = wait[4] * rb + res * (1 - rb)
            new[:4] *= idle[self.s[v - 1]]
            new *= idling[v - 1]
            go, dark = np.zeros((2, J)), np.zeros((2, J))
            go[:, :-1] = (come * (1 - lose) + off * lose)[:, 1:] * (live[self.s[v - 1]] * on[v - 1])[:, :-1]
            dark[:, :-1] = (come * find + off * (1 - find))[:, 1:] * on[v - 1]
            m = go.max() + new.max() + dark.max()
            go, dark, wait, scale = go / m, dark / m, new / m, scale + np.log(m)
        return total, came.sum((1, 2)), left.sum((1, 2))

    def learn(self, first, last):
        """How much moves in this film while the clock runs and while it doesn't, going by the answer just given: `first` and
        `last` weigh each second as the tip and as the final horn."""
        middle = lambda w: np.interp(.5, np.cumsum(w) / max(w.sum(), 1e-9), np.arange(len(w)))
        rows = [x for x in self.seen if middle(first) <= x[0] < min(middle(last), self.V)]
        if len(rows) < 60:
            return
        v, live = np.array(rows).T
        level = self.m[v.astype(int)]
        for i, w in enumerate((live, 1 - live)):
            got, have = np.bincount(level, w, 9) / max(w.sum(), 1e-9) * len(v), np.bincount(level, minlength=9)
            self.busy[i, :8] = np.clip(((got + 15) / (have + 15))[:8], .2, 4)


def scrambled(per):
    """The same game with its order spoiled: played backwards, halves traded, both, and its minutes shuffled."""
    n, main = 60, [i for i, p in enumerate(per) if p["L"] == per[0]["L"]]
    other = [per[main[-1 - main.index(i)]] if i in main else p for i, p in enumerate(per)]
    back = lambda p: {**p, "ball": p["ball"][::-1], "stop": p["stop"][:1] + p["stop"][-2:0:-1] + p["stop"][-1:]}
    trade = [{**p, "ball": o["ball"], "stop": o["stop"]} for p, o in zip(per, other)]
    yield [back(p) for p in per]
    yield trade
    yield [back(p) for p in trade]
    for seed in range(3):
        r, out = np.random.default_rng(seed), []
        for p in per:
            k, whole = np.arange(p["L"]), p["L"] // n * n
            k[:whole] = r.permutation(k[:whole].reshape(-1, n)).ravel()
            out.append({**p, "ball": p["ball"][k], "stop": p["stop"][:1] + [p["stop"][i or 1] for i in k[1:]] + p["stop"][-1:]})
        yield out


def fit(pbp, sig, hints=(), check=True):
    """Clues to times. `sig` = {"side": one number a second, -1 one end to 1 the other, nan unknown; "whistle": [seconds];
    "horn": [seconds]}. Returns what `align` returns."""
    per, kinds = script(pbp)
    plays, notes = pbp["plays"], []
    no = lambda why: {"ok": False, "why": why, "plays": [], "notes": notes}
    if len(sig["side"]) < 60 or not plays:
        return no("There is under a minute of film, or no plays.")
    pins = sorted((int(h) - 1, int(round(per[int(h) - 1]["L"] - c)), float(v)) for h, c, v in hints
                  if 1 <= h <= len(per) and 0 <= c <= per[int(h) - 1]["L"])
    if len(pins) < len(hints) or any(not 0 <= v <= len(sig["side"]) for *_, v in pins):
        return no("A reading is outside the game or outside the film.")
    for a, b in zip(pins, pins[1:]):
        if b[2] - a[2] < (b[1] - a[1] if a[0] == b[0] else 0) - 6:
            return no("Two readings contradict each other: less film passes between them than game clock.")
    m = Model(sig)
    real, fake = m.run(per), [z for z in map(m.run, scrambled(per)) if z is not None] if check else [-1e9]
    lead = -99. if real is None else float(real - max(fake, default=-1e9))
    if lead < MARGIN and not pins:
        return no(f"The film's camera and sound fit this game no better than the same game scrambled (lead {lead:.1f}, needs "
                  f"{MARGIN}). Read the game clock at a moment or two in each half and try again.")
    if lead < MARGIN:
        notes.append("The camera and sound " + ("don't" if lead < 0 else "barely") + " match this game, so the times lean on the "
                     "readings and none is marked sure.")
        m = Model(sig, use=lead >= 0)
    where = [(p["period"] - 1, int(np.clip(round(L - p["clock"]), 0, L))) for p in plays for L in [per[p["period"] - 1]["L"]]]
    spots = sorted(set(where))
    got = m.run(per, pins, spots)
    if got is None:
        return no("No path through the film fits the readings.")
    if m.use:                                                 # learn how much this film moves with the clock on and off
        m.learn(got[2][:, 0], got[1][:, -1])
        got = m.run(per, pins, spots) or got
    weak = lead < STRONG or not {"foul", "timeout", "sub"} <= set(kinds)
    out = place(plays, kinds, where, spots, *got[1:], SURE[weak] if lead >= MARGIN else 9)
    return {"ok": True, "why": "", "plays": out, "notes": notes, "lead": round(lead, 1)}


def place(plays, kinds, where, spots, came, left, bar):
    """A time, an error (nine times in ten the truth is within it) and a sure flag for each play."""
    out, same, x = [], defaultdict(list), np.arange(len(came) * 1.)
    for i, w in enumerate(where):
        same[w].append(i)
    for i, (p, w) in enumerate(zip(plays, where)):
        g = same[w]
        before, after = [kinds[j] for j in g if j < i], [kinds[j] for j in g if j > i]
        shots = [n for n in map(int, re.findall(r"\d of (\d)", p.get("text", "")))][:1] if kinds[i] == "ft" else []
        come, go = came[:, spots.index(w)], left[:, spots.index(w)]
        come = come if w[1] else go
        if kinds[i] == "ft" and "timeout" not in after:       # free throws end a stop; anything logged after them follows it
            d, blur, off = go, 6., 5 + 20 * (after.count("ft") + (shots[0] - 1 if shots and "ft" not in before + after else 0))
        elif kinds[i] == "ft":
            d, blur, off = come, 9., -(30 + 21 * before.count("ft"))
        elif kinds[i] == "sub" or "timeout" in before:
            d, blur, off = go, 12., 12
        elif "ft" in before:
            d, blur, off = go, 5., 2
        else:
            d, blur, off = come, 1.3, 0
        on = d.sum()
        if on < .5:
            out.append({"i": p.get("i", i), "video_time": None, "err": None, "sure": False})
            continue
        c = np.cumsum(d) / on
        t = float(np.interp(.5, c, x))
        e, near_first = np.abs(x - t), np.argsort(np.abs(x - t), kind="stable")
        e = e[near_first][np.searchsorted(np.cumsum((d / on)[near_first]), .9)]
        err = float(np.hypot(e, 1.65 * blur))
        near = float((d / on * (norm.cdf(NEAR, x - t, blur) - norm.cdf(-NEAR, x - t, blur))).sum() * min(on, 1))
        out.append({"i": p.get("i", i), "video_time": round(max(0., t - off), 1), "err": round(err, 1), "sure": near >= bar})
    return out


def align(video, pbp, hints=()):
    """Film and play-by-play to a film time for every play. `hints` = [(period, seconds left on the clock, film second)], as
    many as a person cares to read. Returns {"ok", "why", "plays": [{"i", "video_time", "err", "sure"}], "notes", "lead"}: `err`
    in seconds; `video_time` None = not on this film; `lead` = how far the game beat its scrambled selves (MARGIN)."""
    try:
        sig = signals(video)
    except ValueError as e:
        return {"ok": False, "why": str(e), "plays": [], "notes": []}
    out, dark = fit(pbp, sig, hints), float(np.isnan(sig["side"]).mean())
    out["notes"][:0] = [
        "The camera follows the ball." if sig["follows"] else "The camera never moves: went by where the bodies move.",
        f"Heard {len(sig['whistle'])} whistles and {len(sig['horn'])} horns in {len(sig['side']) / 60:.0f} minutes."]
    if dark > .1:
        out["notes"].append(f"Could not tell where the camera was looking for {dark:.0%} of the film.")
    return out


def seconds(text):
    """'12:34', '1:02:03' or '75.5' as seconds."""
    return sum(float(x) * 60 ** i for i, x in enumerate(reversed(text.split(":"))))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Line up a play-by-play with film that has no readable scoreboard.")
    ap.add_argument("video")
    ap.add_argument("pbp")
    ap.add_argument("--hint", action="append", default=[], metavar="PERIOD:CLOCK=FILM", help="a reading, such as 1:12:34=05:10")
    arg = ap.parse_args()
    read = [(int(a.split(":", 1)[0]), seconds(a.split(":", 1)[1]), seconds(b)) for a, b in (h.split("=") for h in arg.hint)]
    json.dump(align(arg.video, json.load(open(arg.pbp)), read), sys.stdout)
