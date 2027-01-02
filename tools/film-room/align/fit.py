"""Put every play of a play-by-play on its second of the video, from what `read.py` read off the screen.

    python3 tools/film-room/align/fit.py readings.json PBP.json > clips.json
    python3 tools/film-room/align/fit.py readings.json > clips.json           # no play-by-play: scores and whistles only

1. Readings are joined into strands: stretches where the clock stands still or runs down no faster than real time. A replay, a cut or a
   misread starts a new one.
2. The live game is the best chain of strands that only moves forward. Each strand scores on how well the period and the score on
   screen agree with the play-by-play there, so replays, halftime countdowns and other clocks fall out.
3. The game must prove itself: baskets have to change the score on screen at the clock times the play-by-play says. If not, it refuses.
4. A made shot is timed by the score changing on screen, anything else by the clock reaching the logged time. Every play gets a likely
   error, and is marked sure or not. A play the film does not show is said to be missing, never guessed.
"""
import json
import re
import sys
from bisect import bisect_left

import numpy as np

GAP = 20          # seconds a strand may go unseen and still be the same strand
TYPED = 2.      # seconds a person needs to put a basket on the screen (1.7 to 2.3 on the second real game)
LAG = 2.5       # seconds a scoreboard usually takes to show a basket (3 on the first real game), until this film shows its own habit
RISK = .15                                                     # how much less certain each second past the last mark is
SURE = 3.        # likely error, in seconds, above which a clip is marked unsure


class Game:
    def __init__(self, pbp):
        q = pbp["periods"]
        self.count, self.long, self.ot = q["count"], q["seconds"], q["ot"]
        self.plays = [dict(p) for p in pbp["plays"]]
        self.last = max([self.count] + [p["period"] for p in self.plays])
        order = sorted(range(len(self.plays)), key=lambda i: (self.plays[i]["period"], -self.plays[i]["clock"], i))
        self.marks = {p: ([], [[], []]) for p in range(1, self.last + 1)}      # period -> (time gone, best score so far of each side)
        best = [0, 0]
        for p in self.marks:
            self.marks[p][0].append(-1)
            for s in (0, 1):
                self.marks[p][1][s].append(best[s])
            for i in (i for i in order if self.plays[i]["period"] == p):
                best = [max(a, b) for a, b in zip(best, self.plays[i]["score"])]
                self.marks[p][0].append(self.length(p) - self.plays[i]["clock"])
                for s in (0, 1):
                    self.marks[p][1][s].append(best[s])

    def length(self, p):
        return self.long if p <= self.count else self.ot

    def span(self, p, clock, side, slack=8):
        """The lowest and highest score a side can have within `slack` seconds of this clock."""
        e, (at, sc) = self.length(p) - clock, self.marks[p]
        return sc[side][max(0, bisect_left(at, e - slack) - 1)], sc[side][min(len(at) - 1, bisect_left(at, e + slack))]


def strands(reads):
    live, done = [], []
    for t, vals in reads:
        done += [s for s in live if t - s["t"][-1] > GAP]
        live = [s for s in live if t - s["t"][-1] <= GAP]
        fit = [(t - s["t"][-1], abs(s["c"][-1] - v), k, v) for k, s in enumerate(live) for v in vals
               if -.11 <= s["c"][-1] - v <= t - s["t"][-1] + 1.1]
        if fit:
            _, _, k, v = min(fit)
            live[k]["t"].append(t)
            live[k]["c"].append(v)
        else:
            live += [{"t": [t], "c": [v]} for v in vals]
    out = [s for s in done + live if len(s["t"]) >= 4]
    for s in out:
        s["t"], s["c"] = np.array(s["t"]), np.array(s["c"], float)
    return sorted(out, key=lambda s: s["t"][0])


def runs(reads, least=3):
    """Score readings as [first seen, last seen, value]. A score climbs in small steps, so the climb that explains the most readings
    wins. That drops misreads, and the stray 1 the edge of a score box can add ("16" read as "161")."""
    raw = []
    for t, v in reads:
        if raw and raw[-1][2] == v and t - raw[-1][1] < 30:
            raw[-1][1] = t
            raw[-1][3] += 1
        else:
            raw.append([t, t, v, 1])
    can = []
    for _, _, vals, _ in raw:
        cut = [int(d) for v in vals if v > 9 for d in (str(v)[1:] if str(v)[0] == "1" else "", str(v)[:-1] if str(v)[-1] == "1" else "") if d]
        can.append([(v, 1.) for v in vals] + [(v, .8) for v in dict.fromkeys(cut) if v not in vals])
    best, back = [], []
    for k, r in enumerate(raw):
        row, frm = [], []
        for v, w in can[k]:
            top, f = -2. * v / 10, None                        # film can start in the middle of a game
            for j in range(max(0, k - 60), k):
                for m, (u, _) in enumerate(can[j]):
                    step = v - u
                    if step < -3:
                        continue
                    x = best[j][m] - (0 if 0 <= step <= 3 else 1.5 * (step - 3) if step > 3 else 25)
                    if x > top:
                        top, f = x, (j, m)
            row.append(top + w * r[3])
            frm.append(f)
        best.append(row)
        back.append(frm)
    if not raw:
        return []
    at = max(((k, m) for k in range(len(raw)) for m in range(len(can[k]))), key=lambda z: best[z[0]][z[1]])
    path, out = [], []
    while at:
        path.append(at)
        at = back[at[0]][at[1]]
    for k, m in path[::-1]:
        v = can[k][m][0]
        if out and out[-1][2] == v:
            out[-1][1] = raw[k][1]
            out[-1][3] += raw[k][3]
        else:
            out.append([raw[k][0], raw[k][1], v, raw[k][3]])
    keep = []
    for r in (r for r in out if r[3] >= least):
        if keep and keep[-1][2] == r[2]:
            keep[-1][1] = r[1]
        else:
            keep.append(r)
    return keep


def value_at(run, t):
    i = bisect_left([r[0] for r in run[:-1]], t + 1e-6) - 1
    return run[i][2] if i >= 0 and t <= run[i][1] + 1 else None


def chain(g, st, label, pair):
    """The best forward-moving chain of (strand, period)."""
    P = g.last
    W = np.full((len(st), P + 1), -np.inf)
    for k, s in enumerate(st):
        pick = np.unique(np.linspace(0, len(s["t"]) - 1, max(4, len(s["t"]) // 8)).astype(int))
        seen = [(s["c"][i], label(s["t"][i]), value_at(pair[0], s["t"][i]) if pair else None,
                 value_at(pair[1], s["t"][i]) if pair else None) for i in pick]
        each = len(s["t"]) / len(pick)
        for p in range(1, P + 1):
            if s["c"][0] > g.length(p) + 1:
                continue
            w = 0.
            for c, lab, a, b in seen:
                w += .5
                if lab:
                    w += .5 if lab == min(p, g.count + 1) or lab == p or (lab == 5 and p > g.count) else -1.5
                for side, v in ((0, a), (1, b)):
                    if v is not None:
                        lo, hi = g.span(p, c, side)
                        w += .6 if lo <= v <= hi else -1.2
            W[k, p] = w * each
    best, back = np.full(W.shape, -np.inf), {}
    for k, s in enumerate(st):
        for p in range(1, P + 1):
            if W[k, p] == -np.inf:
                continue
            top, frm = 0., None
            for j in range(k):
                dt = s["t"][0] - st[j]["t"][-1]
                if dt < -1:
                    continue
                for q in range(1, p + 1):
                    if best[j, q] == -np.inf:
                        continue
                    c1, c0 = st[j]["c"][-1], s["c"][0]
                    gone = c1 - c0 if p == q else c1 + g.length(p) - c0 + sum(g.length(x) for x in range(q + 1, p))
                    if gone < -.6:
                        if gone < -90:
                            continue
                        cost = 60 - 10 * gone
                    else:
                        cost = 0 if gone <= dt + 1.2 else 15
                    if best[j, q] - cost > top:
                        top, frm = best[j, q] - cost, (j, q)
            best[k, p], back[k, p] = top + W[k, p], frm
    if not len(st) or best.max() == -np.inf:
        return 0., []
    at, path = tuple(int(x) for x in np.unravel_index(best.argmax(), best.shape)), []
    while at:
        path.append(at)
        at = back[at]
    return float(best.max()), path[::-1]


class Live:
    """The live game clock against video time. Wide: the clock is part of the picture and often out of view, so between two sightings
    it is worked out from both sides."""
    def __init__(self, g, st, path, wide=False):
        self.g, self.at, self.wide = g, {}, wide
        for k, p in path:
            t, c = self.at.setdefault(p, ([], []))
            t.extend(st[k]["t"])
            c.extend(st[k]["c"])
        for p, (t, c) in self.at.items():
            o = np.argsort(t, kind="stable")
            self.at[p] = np.array(t)[o], np.array(c)[o]
        self.posted, self.habit = {}, (0., 0.)
        steals = {(x["period"], x["clock"]) for x in g.plays if x.get("kind") == "stl"}
        self.whistles, self.fouls = {}, {}                     # the times on the clock where the log has it stopped
        for x in g.plays:
            e = x["period"], x["clock"]
            if x.get("kind") in ("foul", "timeout", "ft"):
                self.fouls.setdefault(e[0], set()).add(e[1])
            if x.get("kind") in ("foul", "timeout", "ft") or x.get("text", "").startswith("Team rebound") or x.get("kind") == "tov" and e not in steals:
                self.whistles.setdefault(e[0], set()).add(e[1])

    def clock(self, t):
        """(period, clock) at a video time, if the clock was read within two seconds of it, or can be worked out to within three."""
        best = None
        for p, (ts, cs) in self.at.items():
            i = min(len(ts) - 1, bisect_left(ts, t))
            for j in (i - 1, i):
                if 0 <= j < len(ts) and abs(ts[j] - t) <= 2 and (not best or abs(ts[j] - t) < best[0]):
                    best = abs(ts[j] - t), p, float(cs[j])
            if self.wide and not best and 0 < bisect_left(ts, t) < len(ts):
                i = bisect_left(ts, t)
                hi = min(cs[i - 1], cs[i] + ts[i] - t)
                lo = max(cs[i], cs[i - 1] - (t - ts[i - 1]))
                if ts[i] - ts[i - 1] < 60 and -1.5 < hi - lo <= 6:
                    best = 2, p, float(hi + lo) / 2
        return best and best[1:]

    def on(self, t):
        return self.wide or any((i := bisect_left(ts, t - .3)) < len(ts) and ts[i] <= t + .3 for ts, _ in self.at.values())

    def unbroken(self, t, loose):
        """Did the film run on without a cut around this moment?"""
        a, b = self.clock(t - loose - .6), self.clock(t + loose + .6)
        return bool(a and b and a[0] == b[0] and (-3 if self.wide else -.6) <= a[1] - b[1] <= 2 * loose + (6 if self.wide else 3))

    def still(self, t, long=6):
        """Had the clock already stood still for `long` seconds at this moment? A basket can't go in then: someone is fixing the score."""
        a, b = self.clock(t - long), self.clock(t)
        return bool(a and b and a[0] == b[0] and abs(a[1] - b[1]) < 3)

    def shown(self, p, clock, near=(1,)):
        """The time on the scoreboard at a logged time. A whistle logged at 3:24 may have stopped a clock that showed 3:25: the log and
        the scoreboard round differently. Without this the play would be put at the restart, after the whole stoppage."""
        def stood(v):
            t, c = self.at[p]
            on = np.flatnonzero(np.abs(np.floor(c + 1e-6) - v) < .5)
            if not len(on):
                return False
            k = on[0]                                          # the stop may have begun while the clock was out of view
            unseen = t[k] - t[k - 1] - (c[k - 1] - c[k]) if self.wide and k and c[k - 1] - c[k] < 60 else 0
            return t[on[-1]] - t[k] >= 5 or unseen > 4
        logged = self.fouls.get(p, ())
        if p in self.at and clock in logged and not stood(clock):
            for k in near:
                if clock + k not in logged and stood(clock + k):
                    return clock + k
        return clock

    def stop(self, p, clock):
        """(first, last) moment the clock showed this time."""
        t, c = self.at[p]
        on = np.abs(np.floor(c + 1e-6) - self.shown(p, clock, (1, -1))) < .5
        return (float(t[on][0]), float(t[on][-1])) if on.any() else None

    def find(self, p, clock):
        """(video time, likely error, why) of the moment the clock reached a time. None for a time the film does not show."""
        if p not in self.at:
            return None, None, "period not in the film"
        clock = self.shown(p, clock)
        t, c = self.at[p]
        reach = np.flatnonzero(c < clock + 1 - 1e-6)
        if not len(reach):
            left = c[-1] - clock
            return (float(t[-1] + left), 1 + left / 3, "just after the last clock reading") if left <= 5 else (None, None, "after the film ends")
        i = int(reach[0])
        if i == 0:
            early = clock - c[0]
            if early < 1:
                return float(t[0]), .8, "clock"
            at = float(t[0] - early)
            return (at, 1 + early / 3, "just before the first clock reading") if early <= 5 and at >= 0 else (None, None, "before the clock is first shown")
        dt, gone = t[i] - t[i - 1], c[i - 1] - c[i]
        again = int((np.diff(c[i:]) > 1.5).sum() and (c[i:][np.diff(c[i:], prepend=c[i]) > 1.5] > clock + 1).any())
        if dt <= 1.5 and c[i] >= clock - 1:
            return float(t[i]) + (.4 if clock else 0), .5 + 2. * again, "clock, reset later" if again else "clock"
        lo, hi = t[i - 1] + max(0, c[i - 1] - clock - 1), t[i] - max(0, clock - c[i])
        if gone > dt + 1.5:
            return None, None, "cut out of the film"
        if self.wide and dt - gone > 4:
            return self.hidden(p, clock, (t[i - 1], c[i - 1]), (t[i], c[i]))
        return float((lo + hi) / 2), .5 + float(hi - lo) / 2, "clock hidden, worked out from both sides"


    def hidden(self, p, clock, left, right):
        """The clock stood still for a while out of view. A basket in between shows about when it had come to that basket's time: the
        score went up. Next to a sighting or a basket the clock is taken to have run, if the log has no whistle in between."""
        marks = [(left[1], left[0], left[0]), (right[1], right[0], right[0])]
        for c, at in self.posted.get(p, ()):
            if right[1] - 1 <= c <= left[1] + 1:
                lo, hi = max(at - self.habit[1], left[0] + left[1] - c), min(at - self.habit[0], right[0] - (c - right[1]))
                if lo <= hi:
                    marks.append((c, lo, hi))
        lo, a = max((m[1] + max(0, m[0] - clock), m) for k, m in enumerate(marks) if k == 0 or k > 1 and m[0] >= clock)
        hi, b = min((m[2] - max(0, clock - m[0]), m) for k, m in enumerate(marks) if k == 1 or k > 1 and m[0] <= clock)
        if lo > hi + 1:
            return float(lo + hi) / 2, 6., "clock hidden, worked out from both sides"
        if hi - lo > 4:
            stops = [w for w in self.whistles.get(p, ()) if b[0] - 1 <= w <= a[0] + 1]
            first = a[1] + max(0, a[0] - clock), a[2] + max(0, a[0] - clock), a[0] - clock
            last = b[1] - max(0, clock - b[0]), b[2] - max(0, clock - b[0]), clock - b[0]
            for fits, (u, v, far) in ((stops and clock >= max(stops), first), (stops and clock < min(stops), last)):
                if fits:
                    return float(u + v) / 2, 1. + (v - u) / 2 + RISK * max(0, far), "clock hidden, stopped at a logged whistle"
        return float(lo + hi) / 2, .5 + max(0, float(hi - lo)) / 2, "clock hidden, worked out from both sides"


class NoLog(Game):
    """A game with no play-by-play: the period length comes from the clock, and any score that climbs is allowed."""
    def __init__(self, lay, st):
        tops = [s["c"][0] for s in st if len(s["t"]) >= 40]
        self.long = min((x for x in (480, 600, 720, 1200) if x >= max(tops, default=0) - 1), default=1200)
        self.ot = 240 if self.long == 480 else 300
        self.count = 2 if self.long == 1200 else 4
        self.last, self.plays = max([self.count] + [v for _, v in lay["period"]]), []

    def span(self, p, clock, side, slack=8):
        return 0, 999


def changes(run):
    """Score changes on screen: (time, how loosely it is known, from, to)."""
    return [((a[1] + b[0]) / 2, (b[0] - a[1]) / 2, a[2], b[2]) for a, b in zip(run, run[1:]) if b[2] > a[2]]


def prove(g, live, pair):
    """Do the baskets change the score at the logged clock times? (hits, tries)"""
    logged = [{}, {}]
    was = [0, 0]
    for x in sorted(g.plays, key=lambda x: (x["period"], -x["clock"], x["i"])):
        for s in (0, 1):
            for v in range(was[s] + 1, x["score"][s] + 1):
                logged[s].setdefault(v, (x["period"], x["clock"]))
            was[s] = max(was[s], x["score"][s])
    hit = tries = 0
    for s in (0, 1):
        for t, loose, a, b in changes(pair[s]):
            at = live.clock(t)
            if loose > 2 or not at or b - a > 4 or not live.unbroken(t, loose):
                continue
            tries += 1
            want = logged[s].get(b)
            hit += bool(want and want[0] == at[0] and -4 <= want[1] - at[1] <= 8)
    return hit, tries


def stops_agree(g, live):
    """With no score to read: is the clock stopped at the times of the logged free throws, more than at any time you like?"""
    stopped = {p: {int(v) for v in np.unique(np.floor(c)) if (np.floor(c) == v).sum() >= 14} for p, (t, c) in live.at.items()}
    near = lambda p, c: any(int(c) + d in stopped[p] for d in (-1, 0, 1))
    ft = {(x["period"], x["clock"]) for x in g.plays if x["kind"] in ("ft", "foul", "timeout") and x["period"] in stopped
          and live.at[x["period"]][1].min() <= x["clock"] <= live.at[x["period"]][1].max()}
    seen = [(p, v) for p, (t, c) in live.at.items() for v in np.unique(np.floor(c))]
    base = np.mean([near(p, v) for p, v in seen]) if seen else 1.
    return sum(near(*x) for x in ft), len(ft), float(base)


def solve(read, pbp):
    """(game, live clock, (away score, home score) or None): the best live game over every clock place and pair of score places."""
    g, best = pbp and Game(pbp), None
    for lay in read["layouts"]:
        st = strands(lay["clock"])
        g = Game(pbp) if pbp else NoLog(lay, st)
        pt, pv = [t for t, _ in lay["period"]], [v for _, v in lay["period"]]

        def label(t):
            i = bisect_left(pt, t)
            near = [j for j in (i - 1, i) if 0 <= j < len(pt) and abs(pt[j] - t) < 1.5]
            return pv[near[0]] if near else None
        nums = [r + [n["reads"]] for n in lay["nums"] if (r := runs(n["reads"]))]
        pairs = [None] + [(a, b) for i, a in enumerate(nums) for j, b in enumerate(nums) if i != j]
        if not pbp:                                           # left to right (or top to bottom) as the screen shows them
            pairs = pairs[:1] if len(nums) < 2 else [tuple(sorted(nums, key=lambda n: -sum(r[3] for r in n[:-1]))[:2])]
            pairs = [tuple(n for n in nums if any(n is m for m in pairs[0]))] if pairs[0] else pairs
        for pair in pairs:
            w, path = chain(g, st, label, pair)
            if path and (not best or w > best[0]):
                best = w, path, st, pair, g
    if not best:
        return None
    _, path, st, pair, g = best
    live = Live(g, st, path, "wall" in (read["kind"] or ""))
    if pair:                                                  # read the score again, at live moments only: a replay shows an old one
        pair = [runs([z for z in side[-1] if live.on(z[0])]) for side in pair]
    return g, live, pair


def tag(read):
    """No play-by-play: every score change and every whistle, straight off the scoreboard. It can't name players or see misses."""
    if not (got := solve(read, None)):
        return {"ok": False, "why": "No game clock could be read in this film.", "plays": []}
    g, live, pair = got
    plays, now = [], [0, 0]
    ups = sorted((t, loose, s, a, b) for s in (0, 1) for t, loose, a, b in changes(pair[s])) if pair else []
    for t, loose, s, a, b in ups:
        now[s] = b
        at = live.clock(t)
        late = b - a > 1 and live.still(t) or any(abs(t - u[0]) < 4 and u[2] != s for u in ups)      # the operator catching up
        plays.append({"kind": "score", "side": s, "points": b - a, "score": list(now), "period": at and at[0], "clock": at and at[1],
                      "video_time": round(t - LAG, 2), "err": 15. if late else round(2. + loose, 2),
                      "sure": bool(not late and b - a <= 3 and loose <= 1. and at and live.unbroken(t, loose))})
    for p, (t, c) in live.at.items():
        v = np.floor(c)
        cut = np.flatnonzero((np.diff(v) != 0) | (np.diff(t) > 3)) + 1
        for a, b in zip(np.r_[0, cut], np.r_[cut, len(t)]):
            if t[b - 1] - t[a] >= 4 and v[a] > 0:
                plays.append({"kind": "stop", "period": p, "clock": float(v[a]), "video_time": float(t[a]), "until": float(t[b - 1]),
                              "err": 1., "sure": True})
    return {"ok": True, "why": "", "period_seconds": g.long, "final": now, "plays": sorted(plays, key=lambda x: x["video_time"])}


def fit(read, pbp):
    if not (got := solve(read, pbp)):
        return {"ok": False, "why": "No game clock could be read in this film.", "plays": []}
    g, live, pair = got
    seen = sum(np.minimum(np.diff(t), 1).sum() for t, _ in live.at.values())
    out = {"ok": True, "why": "", "clock_seen": round(seen), "proof": {}}
    hit, tries = prove(g, live, pair) if pair else (0, 0)
    out["proof"]["score"] = [hit, tries]
    if tries >= 6:
        if hit < .7 * tries:
            return out | {"ok": False, "plays": [], "why": f"The score on screen changed {tries} times, and only {hit} match this play-by-play. "
                          "It looks like a different game."}
    else:
        n, of, base = stops_agree(g, live)
        out["proof"]["stops"] = [n, of, round(base, 2)]
        if of < 5 or n < .8 * of or base > .5:
            return out | {"ok": False, "plays": [], "why": "The clock can be read, but not enough else to prove it is this game."}
    out["plays"] = place(g, live, pair)
    return out


def place(g, live, pair):
    order = sorted(g.plays, key=lambda x: (x["period"], -x["clock"], x["i"]))
    was, before = [0, 0], {}
    for x in sorted(g.plays, key=lambda x: x["i"]):
        before[x["i"]] = list(was)
        was = [max(a, b) for a, b in zip(was, x["score"])]
    turn = [[z for z in changes(r) if live.unbroken(*z[:2])] for r in pair] if pair else [[], []]
    got, late = {}, []
    for x in order:
        at, err, why = live.find(x["period"], x["clock"])
        seen = []
        for s in (0, 1) if x["kind"] == "ft" or "makes" in x["text"] else ():
            a, b = before[x["i"]][s], x["score"][s]
            worth = 1 if x["kind"] == "ft" else 3 if "three point" in x["text"] else 2
            seen += [(t, loose) for t, loose, u, v in turn[s] if b > a and a <= u and v <= b and v - u == worth and loose <= 1.5]
        seen = sorted(z for z in seen if (c := live.clock(z[0])) and c[0] == x["period"] and abs(c[1] - x["clock"]) <= 45)
        if x["kind"] == "fg" and at is not None:
            seen.sort(key=lambda z: abs(z[0] - at))
        got[x["i"]] = at, err, why, seen
        if x["kind"] == "fg" and seen and why == "clock":
            late.append(seen[0][0] - at)
    # Nobody can post a basket before it goes in, or log it before. So a score that goes up later than this operator's habit means the
    # operator was slow, and one that goes up sooner means the log is late. Which of the two is usual, this film's own baskets show.
    d = np.sort(late) if len(late) >= 5 else np.array([LAG - 1, LAG, LAG + 1])
    lag = float(np.median(d))
    slow = np.mean(d > np.percentile(d, 25) + 2) > .15         # a volunteer who is often behind: go by the quick ones, and by the log
    if slow:
        lag = float(np.percentile(d, 25))
    slip = float(np.percentile(np.maximum(0, lag - d) if slow else np.abs(d - lag), 80)) if len(late) >= 5 else 2.
    if live.wide and pair and len(late) >= 8:                  # now that the operator's habit is known, use every basket as a mark
        live.habit = tuple(np.percentile(d, [5, 95]))
        for s in (0, 1):
            went = {v: t for t, loose, u, v in changes(pair[s]) if loose <= 1.5}
            for x in g.plays:
                if x["kind"] == "fg" and x["score"][s] > before[x["i"]][s] and x["score"][s] in went:
                    live.posted.setdefault(x["period"], []).append((x["clock"], went[x["score"][s]]))
        got = {i: (*live.find(x["period"], x["clock"]), z[3]) if "hidden" in z[2] else z for x in g.plays for i, z in [(x["i"], got[x["i"]])]}
    slip, wobble = max(slip, .5), float(np.percentile(np.abs(d - lag), 75))
    behind = lag < .5
    if behind:                                                 # nobody types that fast: here the log itself runs late, so its clock can't
        lag = TYPED                                            # say how long a score takes to go up
    q1, q3 = np.percentile(d, [25, 75])
    never = max(8., q3 + 1.5 * (q3 - q1))                      # later than this operator is even when slow: the logged time is as likely wrong
    plays = []
    for k, x in enumerate(sorted(g.plays, key=lambda x: x["i"])):
        at, err, why, seen = got[x["i"]]
        r = {"i": x["i"], "video_time": None, "err": None, "sure": False, "how": why}
        if x["kind"] == "ft":
            r |= line(x, live, seen, lag, at, err, max(1., wobble))
        elif seen:
            t = seen[0][0] - lag
            r |= {"video_time": t, "err": .6 + seen[0][1], "how": "score change"}
            if at is not None and behind and 1.2 < t - at <= 5:    # a late log and a quick operator: neither is the better witness
                r |= {"video_time": (at + t) / 2, "err": .6 + (t - at) / 2, "how": f"between the clock and the score, {t - at:.0f} s apart"}
            elif at is not None and slow and t > at + 1.2:
                r |= {"video_time": at, "err": float(np.hypot(err, slip)) if t - at <= never else 5.,
                      "how": f"clock; the score went up {t - at:.0f} s late"}
            elif at is not None and abs(at - t) > 4:
                r["how"] = f"score change, {abs(at - t):.0f} s {'after' if t > at else 'before'} the logged time"
                if t > at:
                    r |= {"video_time": at, "err": 5.}
        elif at is not None:
            r |= {"video_time": at, "err": float(np.hypot(err, slip))}
            made = x["score"] != before[x["i"]]
            if made and pair and why == "clock":               # the screen should have changed here and did not
                r["err"] = max(r["err"], 3.)
        if r["video_time"] is not None:
            r["sure"] = r["err"] <= SURE
        plays.append(r)
    then = None                                               # the miss before a putback comes before it, however late both were logged
    for r, x in zip(plays[::-1], sorted(g.plays, key=lambda x: -x["i"])):
        if x["kind"] == "fg" and r["how"].startswith(("score change", "between")):
            then = r["video_time"], x
        elif then and x["kind"] in ("fg", "reb", "tov", "stl", "blk") and r["video_time"] is not None:
            gap = x["clock"] - then[1]["clock"]
            if x["period"] == then[1]["period"] and 0 <= gap <= 10 and r["video_time"] > then[0] - gap + 2:
                r |= {"video_time": then[0] - max(gap, .5), "how": "just before the basket it led to"}
    was = None
    for r, x in zip(plays, sorted(g.plays, key=lambda x: x["i"])):   # a play logged out of order has a doubtful clock
        e = x["period"], -x["clock"]
        if was and e < was and "score" not in r["how"]:
            r["sure"], r["how"] = False, r["how"] + "; logged out of order"
        was = max(was, e) if was else e
    log = sorted(g.plays, key=lambda x: x["i"])
    shot = None                                               # what the log has after free throws happens after them: the clock stood still
    for k, (r, x) in enumerate(zip(plays, log)):              # all along, or was put back a second while everyone waited
        if x["kind"] == "ft":
            more = next((q for q, y in zip(plays[k + 1:k + 4], log[k + 1:k + 4]) if y["kind"] == "ft" and y["clock"] == x["clock"] and y["period"] == x["period"]), None)
            if more and None not in (r["video_time"], more["video_time"]) and r["video_time"] > more["video_time"] - 6:
                r |= {"video_time": more["video_time"] - 12, "until": more["video_time"] - 8, "err": 5., "sure": False, "how": "before the next free throw"}
            shot = r, x, more
        elif shot and x["period"] == shot[1]["period"] and x["clock"] <= shot[1]["clock"] and None not in (r["video_time"], shot[0]["video_time"]):
            done = (shot[0].get("until") or shot[0]["video_time"]) + 2
            if r["video_time"] < done:
                last = live.stop(x["period"], x["clock"])
                if last and not shot[2] and x["kind"] in ("fg", "reb", "tov", "stl", "blk"):
                    done = max(done, last[1])
                r |= {"video_time": done, "err": 5., "sure": False, "how": "after the free throws"}
    for k in range(1, len(log)):                              # a miss and its rebound, a turnover and its steal, belong together
        a, b = log[k - 1], log[k]
        pair_of = b["kind"] in ("reb", "blk") and "misses" in a["text"] or b["kind"] == "stl" and a["kind"] == "tov"
        if pair_of and a["period"] == b["period"] and abs(a["clock"] - b["clock"]) > 6:
            for r in plays[k - 1:k + 1]:
                r["sure"], r["how"] = False, r["how"] + "; does not fit the play beside it"
    for r in plays:
        for k in ("video_time", "err", "until"):
            if r.get(k) is not None:
                r[k] = round(r[k], 2)
    return plays


def line(x, live, seen, lag, at, err, wobble):
    """A trip to the free-throw line: from the first shot to the last, while the clock stands still."""
    m = re.search(r"(\d) of (\d)", x["text"])
    made, shots = (int(m[1]), int(m[2])) if m else (0, 1)
    if at is None and not seen:
        return {}
    still = live.stop(x["period"], x["clock"])
    if seen and len(seen) == shots:
        return {"video_time": seen[0][0] - lag, "until": seen[-1][0] - lag, "err": wobble, "how": "score change"}
    if not still or still[1] - still[0] < 5:
        return {"video_time": at, "err": 6.} if at is not None else {"video_time": seen[0][0] - lag, "err": 6., "how": "score change"}
    end = still[1] - 2
    start = max(still[0] + 3, end - 12 * (shots - 1) - 2)
    if seen:
        start = min(start, seen[0][0] - lag)
    return {"video_time": start, "until": end, "err": 5., "how": "clock stopped for free throws"}


if __name__ == "__main__":
    readings = json.load(open(sys.argv[1]))
    json.dump(fit(readings, json.load(open(sys.argv[2]))) if len(sys.argv) > 2 else tag(readings), sys.stdout, indent=0)
