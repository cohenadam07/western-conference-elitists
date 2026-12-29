"""Read the game clock, period and scores off a game video file.

    python3 tools/film-room/align/read.py VIDEO > readings.json

Only for video we may process: a team's own film, given with permission, or openly licensed film. Never a YouTube video.

It looks at frames spread over the film for text shaped like a clock, keeps the places where that text counts down in real time,
then reads those places four times a second. Other clocks on screen (a ticker, a shot clock) fail the countdown test. Nothing here
decides what is live or which game it is: `fit.py` does that, against the play-by-play.
"""
import json
import re
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np
from rapidocr_onnxruntime import RapidOCR

FPS = 4
CLOCK = re.compile(r"(?<!\d)(\d{1,2})[:;.,](\d{2})(?!\d)")
TENTH = re.compile(r"(?<!\d)(\d{1,2})[.:,](\d)(?!\d)")
PERIOD = re.compile(r"(?<![A-Z0-9])(1ST|2ND|3RD|4TH|[QHP][1-4]|[1-4]Q|[1-4]?OT)", re.I)
WIDE = 1280
_ocr = None


def ocr():
    global _ocr
    _ocr = _ocr or RapidOCR()
    return _ocr


def probe(video):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height:format=duration",
                        "-of", "json", video], capture_output=True, text=True, check=True)
    d = json.loads(r.stdout)
    s = d["streams"][0]
    return s["width"], s["height"], float(d["format"]["duration"])


def frames(video, fps, size, crop=None, start=None, count=None):
    """Yield (time, picture) at a steady rate, by the film's own time stamps, so a changing frame rate can't cause drift."""
    w, h = size
    vf = f"fps={fps},scale={w}:{h}"
    if crop:
        x0, y0, x1, y1 = crop
        vf += f",crop={x1 - x0}:{y1 - y0}:{x0}:{y0}"
        w, h = x1 - x0, y1 - y0
    cmd = ["ffmpeg", "-v", "error", "-threads", "3"] + (["-ss", f"{start:.3f}"] if start is not None else []) + ["-i", video, "-vf", vf]
    cmd += (["-frames:v", str(count)] if count else []) + ["-f", "rawvideo", "-pix_fmt", "bgr24", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, bufsize=w * h * 3)
    n = 0
    while len(b := p.stdout.read(w * h * 3)) == w * h * 3:
        yield (start or 0) + n / fps, np.frombuffer(b, np.uint8).reshape(h, w, 3)
        n += 1
    p.stdout.close()
    p.wait()


def values(text, loose=False):
    """Every clock value the text could be, in seconds. Loose: also accept digits that lost their colon or point."""
    out = [int(m) * 60 + int(s) for m, s in CLOCK.findall(text) if int(m) <= 20 and int(s) < 60]
    out += [int(a) + int(b) / 10 for a, b in TENTH.findall(text) if int(a) < 60]
    if loose and not out:
        for d in re.findall(r"(?<!\d)\d{2,4}(?!\d)", text):
            if len(d) > 2 and int(d[:-2]) <= 20 and int(d[-2:]) < 60:
                out.append(int(d[:-2]) * 60 + int(d[-2:]))
            if len(d) == 3:
                out.append(int(d) / 10)
    return out


def period(text):
    m = PERIOD.search(text.replace(" ", ""))
    if not m:
        return None
    s = m[1].upper()
    return 5 if "OT" in s else int(re.search(r"\d", s)[0])


def words(im):
    res, _ = ocr()(im, use_cls=False)
    return [((float(b[0][0]), float(b[0][1]), float(b[2][0]), float(b[2][1])), s) for b, s, c in res or [] if float(c) > .45]


def part(box, text, a, b):
    """The part of a text box that holds characters a to b."""
    x0, y0, x1, y1 = box
    w = (x1 - x0) / max(1, len(text))
    return x0 + a * w, y0, x0 + b * w, y1


class Spot:
    """A place on the screen where the same kind of text keeps turning up."""
    def __init__(self, box):
        self.box, self.seen, self.cy, self.h = list(box), [], (box[1] + box[3]) / 2, box[3] - box[1]

    def fits(self, b, slack):
        h, cy = b[3] - b[1], (b[1] + b[3]) / 2
        gap = max(b[0] - self.box[2], self.box[0] - b[2])
        return abs(cy - self.cy) < .5 * self.h and .6 < h / self.h < 1.6 and gap < slack * self.h and \
            abs((b[0] + b[2]) - (self.box[0] + self.box[2])) / 2 < 1.6 * self.h

    def add(self, b, t, v):
        n = len(self.seen)
        self.cy, self.h = (self.cy * n + (b[1] + b[3]) / 2) / (n + 1), (self.h * n + b[3] - b[1]) / (n + 1)
        self.box = [min(self.box[0], b[0]), min(self.box[1], b[1]), max(self.box[2], b[2]), max(self.box[3], b[3])]
        self.seen.append((t, v))


def put(spots, box, t, v, slack=0.):
    s = next((s for s in spots if s.fits(box, slack)), None)
    if not s:
        spots.append(s := Spot(box))
    s.add(box, t, v)


def look(video, size, length, pairs=130, gap=3):
    """Full reads of frames in pairs `gap` seconds apart, spread over the film."""
    starts = np.linspace(2, max(3, length - gap - 2), min(pairs, max(4, int(length / 8))))

    def grab(t):
        return float(t), [im for _, im in frames(video, 1 / gap, size, start=float(t), count=2)]
    with ThreadPoolExecutor(2) as ex:
        for t, ims in ex.map(grab, starts):
            for k, im in enumerate(ims):
                yield t, k, words(im), cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, 95])[1]


def locate(looked, gap=3):
    """The places that hold a game clock, each with the number and period places around it."""
    clocks = []
    for t, k, ws, _ in looked:
        for b, s in ws:
            for m in list(CLOCK.finditer(s)) + list(TENTH.finditer(s)):
                if v := values(m[0]):
                    put(clocks, part(b, s, *m.span()), (t, k), v[0])
    out = []
    for c in clocks:
        at = {}
        for (t, k), v in c.seen:
            at.setdefault(t, {})[k] = v
        d = [a[0] - a[1] for a in at.values() if len(a) == 2]
        c.ticks, c.bad = sum(gap - 1.2 <= x <= gap + 1.2 for x in d), sum(x < -.2 or x > gap + 1.2 for x in d)
        if c.ticks >= 3 and c.ticks > 2 * c.bad:
            out.append(c)
    return sorted(out, key=lambda c: -c.ticks)[:3]


def around(clock, looked):
    """Number places near a clock whose value only goes up (scores do; ranks, shot clocks and jersey numbers don't), and the period."""
    nums, per, on = [], [], {t for t, _ in clock.seen}
    x0, y0, x1, y1 = clock.box
    for t, k, ws, _ in looked:
        if (t, k) not in on:
            continue
        for b, s in ws:
            if abs((b[1] + b[3]) / 2 - clock.cy) > 6 * clock.h or b[0] > x1 + 30 * clock.h or b[2] < x0 - 30 * clock.h:
                continue
            for m in PERIOD.finditer(s):
                put(per, part(b, s, *m.span()), t, period(m[0]))
            rest = PERIOD.sub(lambda m: "~" * len(m[0]), TENTH.sub(lambda m: "~" * len(m[0]), CLOCK.sub(lambda m: "~" * len(m[0]), s)))
            for m in re.finditer(r"(?<!\d)\d{1,3}(?!\d)", rest):
                put(nums, part(b, s, *m.span()), t, int(m[0]), .3)
    keep = []
    for n in nums:
        v = [x for _, x in sorted(n.seen)]
        up = sum(b >= a for a, b in zip(v, v[1:])) / max(1, len(v) - 1)
        if len(v) >= .2 * len(on) and len(set(v)) >= 3 and up > .85:
            keep.append((len(v), n))
    keep.sort(key=lambda x: -x[0])
    per = [p for p in per if len(p.seen) >= .2 * len(on)]
    return [n for _, n in keep[:6]], max(per, key=lambda p: len(p.seen), default=None)


def pad(box, size, px, py):
    h = box[3] - box[1]
    return [max(0, int(box[0] - px * h)), max(0, int(box[1] - py * h)), min(size[0], int(box[2] + px * h + 1)), min(size[1], int(box[3] + py * h + 1))]


def rec(crops):
    """Read many small pictures. The reader wants a little height, so small ones are doubled."""
    crops = [cv2.resize(c, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC) if c.shape[0] < 32 else c for c in crops]
    return [t for t, _ in ocr().text_recognizer(crops)[0]]


def dense(video, size, places):
    """Read every place all the way through. A picture that has not changed keeps its last reading."""
    x0, y0 = min(p[1][0] for p in places), min(p[1][1] for p in places)
    x1, y1 = max(p[1][2] for p in places), max(p[1][3] for p in places)
    x1, y1 = x0 + (x1 - x0 + 1) // 2 * 2, y0 + (y1 - y0 + 1) // 2 * 2
    x0, y0 = x0 - max(0, x1 - size[0]), y0 - max(0, y1 - size[1])
    x1, y1 = min(x1, size[0]), min(y1, size[1])
    last, out, queue = [None] * len(places), [[] for _ in places], []

    def flush():
        for (i, slot), text in zip([q[0] for q in queue], rec([q[1] for q in queue]) if queue else []):
            out[i][slot][1] = text
        queue.clear()
    for n, (t, im) in enumerate(frames(video, FPS, size, (x0, y0, x1, y1))):
        for i, (kind, b) in enumerate(places):
            if kind != "clock" and n % 2:
                continue
            c = im[b[1] - y0:b[3] - y0, b[0] - x0:b[2] - x0]
            g = c.astype(np.int16)
            if last[i] is not None and np.abs(g - last[i][0]).mean() < 1.5 and np.abs(g - last[i][0]).max() < 48:
                out[i].append([t, None, last[i][1]])
                continue
            last[i] = g, len(out[i])
            out[i].append([t, "", None])
            queue.append(((i, len(out[i]) - 1), c.copy()))
        if len(queue) > 240:
            flush()
    flush()
    return [[[round(t, 3), o[k][1] if k is not None else s] for t, s, k in o] for o in out]


LABEL = re.compile(r"^(HOME|GUESTS?|VISITORS?|AWAY|PERIOD|QUARTER|HALF|FOULS|BONUS|POSS|T\.?O\.?L)$")


class Board:
    """A real scoreboard on the gym wall: found by its painted labels, followed as the camera moves, read by its lit digits."""
    def __init__(self, looked):
        self.fields = []
        labels = [([(b, s) for b, s in ws if LABEL.match(s.upper().replace(" ", ""))], t, k, jpg) for t, k, ws, jpg in looked]
        most = max((len({s for _, s in x[0]}) for x in labels), default=0)
        full = [x for x in labels if len({s for _, s in x[0]}) == most]
        if most < 2 or len(full) < 4:
            return
        ws, _, _, jpg = full[len(full) // 2]
        im = cv2.imdecode(jpg, 1)
        b = np.array([w[0] for w in ws])
        h, wide = b[:, 3].max() - b[:, 1].min(), b[:, 2].max() - b[:, 0].min()
        tall = float(np.median(b[:, 3] - b[:, 1]))
        x0, y0 = max(0, int(b[:, 0].min() - .08 * wide)), max(0, int(b[:, 1].min() - .5 * tall))
        x1, y1 = min(im.shape[1], int(b[:, 2].max() + .08 * wide)), min(im.shape[0], int(b[:, 3].max() + max(.6 * h, 2.5 * tall)))
        self.model = im[y0:y1, x0:x1]
        ys = [w[0][1] for x in labels if len(x[0]) >= 2 for w in x[0]]
        self.rows = max(0, int(min(ys) - 2 * h)), min(im.shape[0], int(max(ys) + 2.5 * h))
        self.small = cv2.resize(cv2.cvtColor(self.model, cv2.COLOR_BGR2GRAY), None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA)
        self.gray = cv2.cvtColor(self.model, cv2.COLOR_BGR2GRAY)
        seen = [((t, k), a) for _, t, k, j in labels if (a := self.take(cv2.imdecode(j, 1)[self.rows[0]:self.rows[1]])) is not None]
        if len(seen) >= 8:
            self.digits(seen)

    def take(self, im):
        """The board cut out of a frame and lined up with the model, or None if it is not in view."""
        g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
        s = cv2.resize(g, None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA)
        if s.shape[0] <= self.small.shape[0] or s.shape[1] <= self.small.shape[1]:
            return None
        _, v, _, (x, y) = cv2.minMaxLoc(cv2.matchTemplate(s, self.small, cv2.TM_CCOEFF_NORMED))
        if v < .55:
            return None
        h, w = self.gray.shape
        x, y = max(0, min(2 * x - 3, g.shape[1] - w - 6)), max(0, min(2 * y - 3, g.shape[0] - h - 6))
        _, v, _, (dx, dy) = cv2.minMaxLoc(cv2.matchTemplate(g[y:y + h + 6, x:x + w + 6], self.gray, cv2.TM_CCOEFF_NORMED))
        return im[y + dy:y + dy + h, x + dx:x + dx + w].max(2) if v > .55 else None

    def lit(self, a, f):
        x0, y0, x1, y1 = f["box"]
        on = (a[y0:y1, x0:x1] > f["cut"]).astype(np.uint8) * 255
        up = 64 / (y1 - y0)
        return cv2.cvtColor(cv2.copyMakeBorder(cv2.resize(on, None, fx=up, fy=up), 12, 12, 24, 24, cv2.BORDER_CONSTANT), cv2.COLOR_GRAY2BGR)

    def digits(self, seen):
        """Digits are the bright places that change. Keep the group that counts down and the groups that only go up."""
        A = np.stack([a for _, a in seen])
        hi, lo = np.percentile(A, 97, axis=0), np.percentile(A, 10, axis=0)
        moving = ((hi - lo > 70) & (hi > .6 * hi.max())).astype(np.uint8)
        H = A.shape[1]
        moving = cv2.morphologyEx(moving, cv2.MORPH_CLOSE, np.ones((max(3, H // 12), max(3, H // 7)), np.uint8))
        n, _, st, _ = cv2.connectedComponentsWithStats(moving)
        for x, y, w, h, area in st[1:]:
            if not .08 * H < h < .6 * H or w < .4 * h:
                continue
            box = [max(0, x - 3), max(0, y - 3), min(A.shape[2], x + w + 3), min(H, y + h + 3)]
            part = A[:, box[1]:box[3], box[0]:box[2]]
            f = {"box": [int(v) for v in box], "cut": float(.75 * np.percentile(part, 99.5))}
            text = rec([self.lit(a, f) for _, a in seen])
            at = {}
            for ((t, k), _), s in zip(seen, text):
                at.setdefault(t, {})[k] = s
            pairs = [(values(a[0], True), values(a[1], True)) for a in at.values() if len(a) == 2]
            f["ticks"] = sum(any(1.8 <= u - v <= 4.2 for u in a for v in b) for a, b in pairs)
            num = [int(s) for s in text if re.fullmatch(r"\d{1,3}", s)]
            up = sum(b >= a for a, b in zip(num, num[1:])) / max(1, len(num) - 1)
            f["kind"] = "clock" if f["ticks"] >= max(3, .15 * len(pairs)) else "num" if len(num) > .5 * len(text) and up > .8 else None
            if f["kind"]:
                self.fields.append(f)
        if not any(f["kind"] == "clock" for f in self.fields):
            self.fields = []

    def read(self, video, size, length):
        got, last, queue = [[] for _ in self.fields], [None] * len(self.fields), []
        ims, src = [], frames(video, FPS, size, (0, self.rows[0], size[0], self.rows[0] + (self.rows[1] - self.rows[0]) // 2 * 2))
        for t, im in src:
            a = self.take(im)
            if a is None:
                continue
            for i, f in enumerate(self.fields):
                p = self.lit(a, f)
                if last[i] is not None and (last[i][0] != p).mean() < .012:
                    queue.append((i, t, last[i][1]))
                    continue
                last[i] = p, len(ims)
                queue.append((i, t, len(ims)))
                ims.append(p)
        text = [s for k in range(0, len(ims), 240) for s in rec(ims[k:k + 240])]
        for i, t, k in queue:
            got[i].append((round(t, 3), text[k]))
        clock = max((i for i, f in enumerate(self.fields) if f["kind"] == "clock"), key=lambda i: self.fields[i]["ticks"])
        return {"box": self.fields[clock]["box"], "ticks": self.fields[clock]["ticks"], "period": [],
                "clock": [[t, v] for t, s in got[clock] if (v := values(s, True))],
                "nums": [{"box": f["box"], "reads": [[t, int(s)] for t, s in got[i] if re.fullmatch(r"\d{1,3}", s)]}
                         for i, f in enumerate(self.fields) if f["kind"] == "num"]}


def read(video, log=lambda *a: None):
    w, h, length = probe(video)
    size = (min(w, WIDE) // 2 * 2, round(h * min(w, WIDE) / w) // 2 * 2)
    looked = list(look(video, size, length))
    found = locate(looked)
    log(f"{len(looked)} frames looked at, {len(found)} clock place(s)")
    layouts = []
    for c in found:
        nums, per = around(c, looked)
        places = [("clock", pad(c.box, size, .35, .12))] + [("num", pad(n.box, size, .12, .12)) for n in nums]
        if per:
            places.append(("period", pad(per.box, size, .3, .12)))
        got = dense(video, size, places)
        log("clock at", places[0][1], "numbers at", [p[1] for p in places[1:]])
        lay = {"box": places[0][1], "ticks": c.ticks, "clock": [[t, v] for t, s in got[0] if (v := values(s, True))], "nums": [], "period": []}
        for (kind, b), g in list(zip(places, got))[1:]:
            if kind == "num":
                lay["nums"].append({"box": b, "reads": [[t, int(d[0])] for t, s in g if len(d := re.findall(r"\d{1,3}", s.replace("O", "0"))) == 1]})
            else:
                lay["period"] = [[t, p] for t, s in g if (p := period(s))]
        layouts.append(lay)
    kind = "overlay" if layouts else None
    if not layouts and (board := Board(looked)).fields:
        log("gym scoreboard with", [(f["kind"], f["box"]) for f in board.fields])
        kind, layouts = "board", [board.read(video, size, length)]
    return {"length": length, "size": size, "fps": FPS, "kind": kind, "layouts": layouts}


if __name__ == "__main__":
    json.dump(read(sys.argv[1], lambda *a: print(*a, file=sys.stderr)), sys.stdout)
