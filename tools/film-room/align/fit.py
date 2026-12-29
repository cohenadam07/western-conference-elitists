"""Put every play of a play-by-play on its second of the video, from what `read.py` read off the screen.

    python3 tools/film-room/align/fit.py readings.json PBP.json > clips.json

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
    """Join equal score readings into [first seen, last seen, value]; a value seen fewer than `least` times is a misread."""
    out = []
    for t, v in reads:
        if out and out[-1][2] == v:
            out[-1][1] = t
            out[-1][3] += 1
        else:
            out.append([t, t, v, 1])
    out, joined = [r for r in out if r[3] >= least], []
    for r in out:
        if joined and joined[-1][2] == r[2]:
            joined[-1][1] = r[1]
        else:
            joined.append(r)
    return joined


def value_at(run, t):
    i = bisect_left([r[0] for r in run], t + 1e-6) - 1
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
    """The live game clock against video time."""
    def __init__(self, g, st, path):
        self.g, self.at = g, {}
        for k, p in path:
            t, c = self.at.setdefault(p, ([], []))
            t.extend(st[k]["t"])
            c.extend(st[k]["c"])
        for p, (t, c) in self.at.items():
            o = np.argsort(t, kind="stable")
            self.at[p] = np.array(t)[o], np.array(c)[o]

    def clock(self, t):
        """(period, clock) at a video time, if the clock was read within two seconds of it."""
        best = None
        for p, (ts, cs) in self.at.items():
            i = min(len(ts) - 1, bisect_left(ts, t))
            for j in (i - 1, i):
                if 0 <= j < len(ts) and abs(ts[j] - t) <= 2 and (not best or abs(ts[j] - t) < best[0]):
                    best = abs(ts[j] - t), p, float(cs[j])
        return best and best[1:]

    def unbroken(self, t, loose):
        """Did the film run on without a cut around this moment?"""
        a, b = self.clock(t - loose - .6), self.clock(t + loose + .6)
        return bool(a and b and a[0] == b[0] and -.6 <= a[1] - b[1] <= 2 * loose + 3)

    def stop(self, p, clock):
        """(first, last) moment the clock showed this time."""
        t, c = self.at[p]
        on = np.abs(np.floor(c + 1e-6) - clock) < .5
        return (float(t[on][0]), float(t[on][-1])) if on.any() else None

    def find(self, p, clock):
        """(video time, likely error, why) of the moment the clock reached a time. None for a time the film does not show."""
        if p not in self.at:
            return None, None, "period not in the film"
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
        return float((lo + hi) / 2), .5 + float(hi - lo) / 2, "clock hidden, worked out from both sides"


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


def fit(read, pbp):
    g, best = Game(pbp), None
    for lay in read["layouts"]:
        st = strands(lay["clock"])
        pt, pv = [t for t, _ in lay["period"]], [v for _, v in lay["period"]]

        def label(t):
            i = bisect_left(pt, t)
            near = [j for j in (i - 1, i) if 0 <= j < len(pt) and abs(pt[j] - t) < 1.5]
            return pv[near[0]] if near else None
        nums = [runs(n["reads"]) for n in lay["nums"]]
        nums = [n for n in nums if n]
        pairs = [None] + [(a, b) for i, a in enumerate(nums) for j, b in enumerate(nums) if i != j]
        for pair in pairs:
            w, path = chain(g, st, label, pair)
            if path and (not best or w > best[0]):
                best = w, path, st, pair
    if not best:
        return {"ok": False, "why": "No game clock could be read in this film.", "plays": []}
    _, path, st, pair = best
    live = Live(g, st, path)
    seen = sum(len(t) for t, _ in live.at.values()) / read["fps"]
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
    lag = float(np.median(late)) if len(late) >= 5 else 1.
    off = np.abs(np.array(late) - lag) if len(late) >= 5 else np.array([2.])
    slip = float(np.percentile(off, 80))                       # how far this scorer's clock times usually are from the screen
    plays = []
    for k, x in enumerate(sorted(g.plays, key=lambda x: x["i"])):
        at, err, why, seen = got[x["i"]]
        r = {"i": x["i"], "video_time": None, "err": None, "sure": False, "how": why}
        if x["kind"] == "ft":
            r |= line(x, live, seen, lag, at, err)
        elif seen:
            t = seen[0][0] - lag
            r |= {"video_time": t, "err": .6 + seen[0][1], "how": "score change"}
            if at is not None and abs(at - t) > 4:             # a score can go up late but never early
                r["how"] = f"score change, {abs(at - t):.0f} s {'after' if t > at else 'before'} the logged time"
                r["err"] = 5. if t > at else r["err"]
        elif at is not None:
            r |= {"video_time": at, "err": float(np.hypot(err, slip))}
            made = x["score"] != before[x["i"]]
            if made and pair and why == "clock":               # the screen should have changed here and did not
                r["err"] = max(r["err"], 3.)
        if r["video_time"] is not None:
            r["sure"] = r["err"] <= SURE
        plays.append(r)
    was = None
    for r, x in zip(plays, sorted(g.plays, key=lambda x: x["i"])):   # a play logged out of order has a doubtful clock
        e = x["period"], -x["clock"]
        if was and e < was and "score" not in r["how"]:
            r["sure"], r["how"] = False, r["how"] + "; logged out of order"
        was = max(was, e) if was else e
    log = sorted(g.plays, key=lambda x: x["i"])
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


def line(x, live, seen, lag, at, err):
    """A trip to the free-throw line: from the first shot to the last, while the clock stands still."""
    m = re.search(r"(\d) of (\d)", x["text"])
    made, shots = (int(m[1]), int(m[2])) if m else (0, 1)
    if at is None and not seen:
        return {}
    still = live.stop(x["period"], x["clock"])
    if seen and len(seen) == shots:
        return {"video_time": seen[0][0] - lag, "until": seen[-1][0] - lag, "err": 1., "how": "score change"}
    if not still or still[1] - still[0] < 5:
        return {"video_time": at, "err": 6.} if at is not None else {"video_time": seen[0][0] - lag, "err": 6., "how": "score change"}
    end = still[1] - 2
    start = max(still[0] + 3, end - 12 * (shots - 1) - 2)
    if seen:
        start = min(start, seen[0][0] - lag)
    return {"video_time": start, "until": end, "err": 5., "how": "clock stopped for free throws"}


if __name__ == "__main__":
    json.dump(fit(json.load(open(sys.argv[1])), json.load(open(sys.argv[2]))), sys.stdout, indent=0)
