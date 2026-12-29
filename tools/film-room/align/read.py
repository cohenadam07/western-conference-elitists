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


def tidy(text):
    """In a place that holds a clock, letters that look like digits are digits."""
    return text.translate(str.maketrans({"O": "0", "Q": "0", "D": "0", "o": "0", "l": "1", "I": "1", "|": "1", "：": ":", "。": "."}))


def values(text, loose=False):
    """Every clock value the text could be, in seconds. Loose: also accept digits that lost their colon or gained a 1 at the edge."""
    if loose:
        parts = [re.sub(r"([:.]\d\d)1$", r"\1", re.sub(r"^1(\d\d[:.])", r"\1", p.strip())) for p in tidy(text).split("~")]
        if len(parts) > 1:
            return list(dict.fromkeys(v for p in parts for v in values(p, True)))
        text = parts[0]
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
    if im.shape[1] > 6 * im.shape[0]:                          # a long thin picture would be taken for one line of text
        im = cv2.copyMakeBorder(im, 0, im.shape[1] // 6 + 1 - im.shape[0], 0, 0, cv2.BORDER_CONSTANT)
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
        self.box, self.seen, self.all, self.cy, self.h = list(box), [], {}, (box[1] + box[3]) / 2, box[3] - box[1]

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
        self.all.setdefault(len(str(v)), []).append(b)

    def tight(self):
        """The usual box of each length of text, joined. One badly cut box can't stretch it into the logo next door."""
        usual = [np.median(np.array(b), axis=0) for b in self.all.values() if len(b) >= 3] or [self.box]
        return [min(b[0] for b in usual), min(b[1] for b in usual), max(b[2] for b in usual), max(b[3] for b in usual)]


def put(spots, box, t, v, slack=0.):
    s = next((s for s in spots if s.fits(box, slack)), None)
    if not s:
        spots.append(s := Spot(box))
    s.add(box, t, v)


def look(video, size, length, pairs=130, gap=3, between=False):
    """Full reads of frames in pairs `gap` seconds apart, spread over the film."""
    starts = np.linspace(2, max(3, length - gap - 2), min(pairs, max(4, int(length / 8))))
    if between:                                                # the moments half way between those of a first look
        starts = (starts[1:] + starts[:-1]) / 2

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
            if abs((b[1] + b[3]) / 2 - clock.cy) > 5 * clock.h or b[0] > x1 + 30 * clock.h or b[2] < x0 - 30 * clock.h:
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


def number(text):
    """Every score the text could be."""
    return list(dict.fromkeys(int(d[0]) for p in tidy(text).split("~") if len(d := re.findall(r"\d{1,3}", p)) == 1))


def rec(crops):
    """Read many small pictures. The reader wants a little height, so small ones are doubled."""
    crops = [cv2.resize(c, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC) if c.shape[0] < 32 else c for c in crops]
    crops = [cv2.copyMakeBorder(c, *[c.shape[0] // 5] * 2, *[c.shape[0] // 2] * 2, cv2.BORDER_REPLICATE) for c in crops]
    return [t for t, _ in ocr().text_recognizer(crops)[0]]


def sharp(c):
    """The colour in which the digits stand out most, as grey."""
    return cv2.cvtColor(max(cv2.split(c), key=lambda x: float(x.std())), cv2.COLOR_GRAY2BGR)


def blown(c):
    """Three times the size and softened, so the gaps between a lit digit's bars close."""
    return cv2.GaussianBlur(cv2.resize(sharp(c), None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC), (5, 5), 0)


BARS = {"1110111": "0", "0010010": "1", "1011101": "2", "1011011": "3", "0111010": "4", "1101011": "5", "1101111": "6", "0101111": "6",
        "1010010": "7", "1110010": "7", "1111111": "8", "1111011": "9", "1111010": "9"}


def bars(c):
    """A number made of lit bars, seven to a digit, as on a gym scoreboard. The picture must be cut to the digits. None if any bar is in
    doubt: a text reader takes a lit 7 for a 1 and 11 for a box, but which bars are on leaves no room for that."""
    if c.shape[0] < 10 or c.shape[1] < 5:
        return None
    g = max(cv2.split(c), key=lambda x: float(x.std())).astype(np.float32)
    lo, hi = np.percentile(g, 10), np.percentile(g, 97)
    if hi - lo < 70:
        return None
    g, out = np.clip((g - lo) / (hi - lo), 0, 1), ""
    h, w = g.shape
    n = min(3, max(1, round(w / h / .47)))
    for k in range(n):
        d = g[:, round(k * w / n):round((k + 1) * w / n)]
        m = d.shape[1]
        across = [np.median(d[int(a * h):int(np.ceil(b * h)), int(.3 * m):int(np.ceil(.7 * m))], 1).max() for a, b in ((0, .2), (.4, .6), (.8, 1))]
        down = [np.quantile(d[int(a * h):int(np.ceil(b * h)), u], .3, 0).max() for a, b in ((.2, .4), (.6, .8)) for u in (slice(0, -(-m * 9 // 20)), slice(m * 3 // 5, m))]
        lit = "".join("01"[bool(x > .5)] for x in (across[0], *down[:2], across[1], *down[2:], across[2]))
        if lit == "0000000" and not out:
            continue
        if lit not in BARS:
            return None
        out += BARS[lit]
    return out or None


def says(crops):
    """What one place says in each picture: by its lit bars if that is how its digits are made, else as text, read twice."""
    some = crops[::max(1, len(crops) // 200)]
    ever = np.percentile([sharp(c)[2:-2, 2:-2, 0] for c in some], 95, axis=0)       # every bar that is ever lit
    cuts = set()
    for share in (.5, .6, .7, .8):                             # cut to those bars, without the frame around them
        ys, xs = (np.flatnonzero(ever.max(k) > ever.min() + share * (ever.max() - ever.min())) + 2 for k in (1, 0))
        if len(ys) and len(xs):
            cuts.add((slice(ys[0], ys[-1] + 1), slice(xs[0], xs[-1] + 1)))
    good = []
    for cut in cuts:
        v = [int(x) for c in some if (x := bars(c[cut]))]
        good.append((sum(p <= q for p, q in zip(v, v[1:])), len(v), cut))
    good = [cut for climbs, n, cut in good if n > .6 * len(some) and climbs >= .97 * max(g[0] for g in good)]
    if good:                                                   # every cut that reads well has a vote
        votes = [Counter(x for cut in good if (x := bars(c[cut]))) for c in crops]
        return [v.most_common(1)[0][0] if v else "" for v in votes]
    return [a + "~" + b for a, b in zip(rec([sharp(c) for c in crops]), rec([blown(c) for c in crops]))]


def dense(video, size, places):
    """Read every place all the way through. A picture that has not changed keeps its last reading."""
    x0, y0 = min(p[1][0] for p in places), min(p[1][1] for p in places)
    x1, y1 = max(p[1][2] for p in places), max(p[1][3] for p in places)
    x1, y1 = x0 + (x1 - x0 + 1) // 2 * 2, y0 + (y1 - y0 + 1) // 2 * 2
    x0, y0 = x0 - max(0, x1 - size[0]), y0 - max(0, y1 - size[1])
    x1, y1 = min(x1, size[0]), min(y1, size[1])
    last, out, queue, kept = [None] * len(places), [[] for _ in places], [], [[] for _ in places]

    def flush():
        if not queue:
            return
        text = rec([q[1] for q in queue])
        #                                                        cut close, and again cut wide unless that gave a plain m:ss clock
        more = [k for k, q in enumerate(queue) if places[q[0][0]][0] != "clock" or not re.fullmatch(r"\d{1,2}:\d\d", tidy(text[k]))]
        for k, wide in zip(more, rec([queue[k][2] for k in more]) if more else []):
            text[k] += "~" + wide
        for q, s in zip(queue, text):
            out[q[0][0]][q[0][1]][1] = s
        queue.clear()
    for n, (t, im) in enumerate(frames(video, FPS, size, (x0, y0, x1, y1))):
        for i, (kind, b) in enumerate(places):
            if kind != "clock" and n % 2:
                continue
            c = im[b[1] - y0:b[3] - y0, b[0] - x0:b[2] - x0]
            g = c.astype(np.int16)
            if last[i] is not None and (d := np.abs(g - last[i][0])).mean() < 2.5 and d.max() < 70:
                out[i].append([t, None, last[i][1]])
                continue
            last[i] = g, len(out[i])
            out[i].append([t, "", None])
            if kind == "step":
                kept[i].append((len(out[i]) - 1, c.copy()))
                continue
            e = max(2, c.shape[0] // 6)
            queue.append(((i, len(out[i]) - 1), c[:, e:-e].copy(), c.copy()))
        if len(queue) > 240:
            flush()
    flush()
    for i, crops in enumerate(kept):
        for (k, _), s in zip(crops, says([c for _, c in crops]) if crops else []):
            out[i][k][1] = s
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
                "nums": [{"box": f["box"], "reads": [[t, [int(s)]] for t, s in got[i] if re.fullmatch(r"\d{1,3}", s)]}
                         for i, f in enumerate(self.fields) if f["kind"] == "num"]}


def stepping(looked, size):
    """Places in a graphic that hold still for seconds at a time and yet change over the game: score digits, whatever their font or
    colour. The picture behind them moves with the camera and the rest of the graphic never changes. Kept if what they say climbs."""
    at, lo, hi, moved = {}, None, None, 0
    for t, k, _, j in looked:
        at.setdefault(t, {})[k] = j
    pairs = [a for _, a in sorted(at.items()) if len(a) == 2]
    if len(pairs) < 20:
        return []
    keep = []
    for a in pairs:
        x, y = (cv2.imdecode(a[k], cv2.IMREAD_COLOR) for k in (0, 1))
        keep.append(x)
        x, y = cv2.GaussianBlur(x, (3, 3), 0), cv2.GaussianBlur(y, (3, 3), 0)
        moved = moved + (cv2.absdiff(x, y).max(2) > 40).astype(np.uint16)
        lo, hi = (x, x) if lo is None else (cv2.min(lo, x), cv2.max(hi, x))
    on = ((moved < .12 * len(pairs)) & (cv2.subtract(hi, lo).max(2) > 90)).astype(np.uint8)
    n, _, stats, _ = cv2.connectedComponentsWithStats(cv2.morphologyEx(on, cv2.MORPH_CLOSE, np.ones((5, 7), np.uint8)))
    out = []
    for x, y, w, h, area in stats[1:].tolist():
        if not (.012 * size[1] < h < .12 * size[1] and .3 * h < w < 3.2 * h and area > .35 * w * h):
            continue
        b = [max(0, x - 2), max(0, y - 2), min(size[0], x + w + 2), min(size[1], y + h + 2)]
        v = [d[0] for s in says([im[b[1]:b[3], b[0]:b[2]] for im in keep]) if (d := number(s))]
        if len(v) >= .4 * len(keep) and len(set(v)) >= 5 and sum(q >= p for p, q in zip(v, v[1:])) > .8 * (len(v) - 1):
            out.append((len(v), b))
    return [b for _, b in sorted(out, reverse=True)[:4]]


def steady(looked):
    """No clock in the graphic, only the score: number places that never move and only climb."""
    spots, n = [], len(looked)
    for t, k, ws, _ in looked:
        for b, s in ws:
            for m in re.finditer(r"(?<![\d:/.-])\d{1,3}(?![\d:/.-])", tidy(s) if len(s) < 4 else s):
                put(spots, part(b, s, *m.span()), (t, k), int(m[0]), .3)
    keep = []
    for c in spots:
        v = [x for _, x in sorted(c.seen)]
        if len(v) >= .3 * n and len(set(v)) >= 6 and sum(b >= a for a, b in zip(v, v[1:])) > .85 * (len(v) - 1):
            keep.append(c)
    return sorted(keep, key=lambda c: -len(c.seen))[:4]


ALIKE = {frozenset(x) for x in ("89", "80", "86", "56", "39", "17", "38", "69", "09")}


def like(text, step=1):
    """How well a few read digits fit every second a clock can show, from 0:00 to 20:00. Lit digits are often half read ("952" or "1852"
    for 19:52), so digits are compared one by one from the right, and digits that look alike cost little."""
    d = re.sub(r"\D", "", tidy(text))[:5]
    if len(d) < 2 or len(re.findall("[A-Za-z]", tidy(text))) > 1:            # PERIOD on a scoreboard is not 1:00
        return None
    if d not in like.done:
        out = np.zeros(1201, np.float32)
        for v in range(1201):
            for e in [f"{v // 60}{v % 60:02d}"] + ([f"{v}?"] if v < 60 else []):
                w = sum(1. if x == y else 0. if y == "?" else -.3 if frozenset((x, y)) in ALIKE else -1. for x, y in zip(d[::-1], e[::-1]))
                out[v] = max(out[v] if e[-1] == "?" else -9, w - .4 * abs(len(d) - len(e)))
        like.done[d] = out
    return like.done[d]


like.done = {}


def countdown(seen):
    """The steady countdown that best explains the digits read while the clock stayed in view: each step it stands still or drops.
    Gives any other countdown that fits about as well too (8:37 for 18:37), each with how well it fits, best first."""
    cost, back = None, []
    for _, w in seen:
        w = w if w is not None else 0.
        if cost is None:
            cost = np.zeros(1201, np.float32) + w
            continue
        ways = np.stack([cost] + [np.append(cost[k:], [-99.] * k) - (.1 * k if k == 1 else 1.5 * k) for k in (1, 2)])
        back.append(ways.argmax(0))
        cost = ways.max(0) + w
    paths, left = [], cost.copy()
    while len(paths) < 3 and left.max() > max(cost.max() - 3, .4 * len(seen)):
        v = int(left.argmax())
        left[max(0, v - 4):v + 5] = -99
        path = [v]
        for b in back[::-1]:
            v += int(b[v])
            path.append(v)
        paths.append(path[::-1])
    if not paths:
        return []
    # The minutes stay the same while the clock is in view, so a 7 taken for a 1 is taken for a 1 every time: that is one mistake, not
    # thirty. The same seconds under any minute that looks alike are possible too.
    known = [(k, w) for k, (_, w) in enumerate(seen) if w is not None]
    fits = lambda path: sum(float(w[path[k]]) for k, w in known) / len(known)
    top = fits(paths[0])
    near = [[v + 60 * m for v in paths[0]] for m in range(-19, 20) if m and 0 <= paths[0][-1] + 60 * m and paths[0][0] + 60 * m <= 1200]
    near = [q for q in near if fits(q) > top - 1.4 and all(abs(q[0] - p[0]) > 4 for p in paths)]
    return sorted(((fits(q), q) for q in paths + near), reverse=True)


def settle(runs, back=40):
    """Which of its possible readings each stretch really showed: over a game the clock only runs down, no faster than the film, except
    where a period starts or the film is cut. A stretch that fits nothing around it (a sign, a player's number) is left out."""
    best = []                                                  # for each stretch and each of its readings: the score so far, and what came before
    for i, (ts, ways) in enumerate(runs):
        row = []
        for fit, path in ways:
            gain, at = ways[0][0] * min(len(ts), 20) - 3 * (ways[0][0] - fit), (0., None)
            for j in range(max(0, i - back), i):
                gap = ts[0] - runs[j][0][-1]
                for c, (total, _) in enumerate(best[j]):
                    drop = runs[j][1][c][1][-1] - path[0]
                    at = max(at, (total - (0 if -1 <= drop <= gap + 3 else 12), (j, c)), key=lambda z: z[0])
            row.append((at[0] + gain, at[1]))
        best.append(row)
    here, out = max(((total, (i, c)) for i, row in enumerate(best) for c, (total, _) in enumerate(row)), default=(0, None))[1], []
    while here:
        out.append((runs[here[0]][0], runs[here[0]][1][here[1]][1]))
        here = best[here[0]][here[1]][1]
    return out[::-1]


class Rove:
    """A clock that is part of the picture, as on the shot clock above each basket. It moves with the camera and is often out of view.
    It is found by its digits, followed by what is around it, and read as one countdown for as long as it stays in view."""
    RATE = 2

    def __init__(self, looked):
        found = [((t, k), b, s, v[0]) for t, k, ws, _ in looked for b, s in ws if 3 <= len(s) <= 8 and (v := values(s, True))]
        at = {}
        for (t, k), _, s, v in found:
            at.setdefault(t, {}).setdefault(k, []).append((v, s))
        pairs = [a for a in at.values() if len(a) == 2]
        fixed = Counter(s for a in pairs for s in {x[1] for x in a[0]} & {x[1] for x in a[1]})
        self.fixed = {re.sub(r"\D", "", tidy(s)) for s, n in fixed.items() if n >= 5}   # a year on a banner looks like a clock too, but never changes
        tick = [b for (t, k), b, s, v in found if re.sub(r"\D", "", tidy(s)) not in self.fixed and len(at[t]) == 2 and any(1.8 <= (v - u) * (1 - 2 * k) % 60 <= 4.2 for u, _ in at[t][1 - k])]
        self.ticks = len(tick) // 2
        self.ok = self.ticks >= 3                               # few, but nothing is followed for long unless it proves to run
        if self.ok:
            b = np.array(tick)
            self.h = float(np.median(b[:, 3] - b[:, 1]))
            self.rows = max(0, int(np.percentile(b[:, 1], 3) - 3 * self.h)), int(np.percentile(b[:, 3], 97) + 3 * self.h)

    def spot(self, im):
        """The text most like a clock in this picture: its box and the seconds it shows. Not the shot clock under it, which has two
        digits, nor part of something that is always there: 2011 on a banner is easily read as 0:11."""
        got = []
        for b, s in words(im):
            h, w, d = b[3] - b[1], b[2] - b[0], re.sub(r"\D", "", tidy(s))
            if .5 < h / self.h < 2 and 1.3 * h < w < 3.6 * h and 3 <= len(d) <= 4 and len(s) <= 6 and (v := values(s, True)) \
                    and not any(d in f for f in self.fixed):
                got.append((len(d), -abs(h / self.h - 1), b, v[0]))
        return max(got)[2:] if got else None

    def read(self, video, size, length):
        y0, y1 = self.rows[0], min(size[1], self.rows[1])
        y1, known, now, runs_, seek = y0 + (y1 - y0) // 2 * 2, [], None, [], 0

        def patch(im, b):
            h = b[3] - b[1]
            x, y = max(0, int(b[0] - h)), max(0, int(b[1] - .8 * h))
            p = im[y:int(b[3] + 1.6 * h), x:int(b[2] + h)].copy()
            return {"p": p, "small": cv2.resize(p, None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA), "off": (b[0] - x, b[1] - y, b[2] - x, b[3] - y), "xy": (x, y)}

        def follow(im, k):
            (x, y), (h, w) = k["xy"], k["p"].shape[:2]
            r = int(5 * self.h)
            a, c = max(0, x - r), max(0, y - r)
            area = im[c:y + h + r, a:x + w + r]
            if area.shape[0] < h or area.shape[1] < w:
                return 0., (0, 0)
            _, v, _, (dx, dy) = cv2.minMaxLoc(cv2.matchTemplate(area, k["p"], cv2.TM_CCOEFF_NORMED))
            return v, (a + dx, c + dy)
        for n, (t, im) in enumerate(frames(video, self.RATE, size, (0, y0, size[0], y1))):
            was = now
            if now:
                v, xy = follow(im, now)
                now = now | {"xy": xy} if v > .6 else None
                if now and n - now["n"] >= (8 if now["ran"] else 3) * self.RATE:     # look again now and then, so that small slips can't add up
                    x, y = xy
                    a, c = max(0, x - 40), max(0, y - 40)
                    b, v = self.spot(im[c:y + now["p"].shape[0] + 40, a:x + now["p"].shape[1] + 40]) or (None, None)
                    ran = b is not None and 0 < now["v"] - v <= 1.3 * (t - now["t"]) + 1.5
                    if b:
                        now = now | patch(im, (b[0] + a, b[1] + c, b[2] + a, b[3] + c)) | {"v": v, "t": t, "blind": 0}
                    now = now | {"n": n, "ran": now["ran"] or ran, "blind": now["blind"] + (not b)}
                    if ran:                                    # it runs, so it is the clock: know it again when the camera comes back
                        known = (known + [now])[-8:]
                    elif now["blind"] > 2:
                        now = None
            if not now and known:
                small = cv2.resize(im, None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA)       # a quick look at half size first
                v, xy, k = max(((*cv2.minMaxLoc(cv2.matchTemplate(small, k["small"], cv2.TM_CCOEFF_NORMED))[1::2], k) for k in known
                                if k["small"].shape[0] <= small.shape[0]), key=lambda z: z[0], default=(0., (0, 0), None))
                if v > .6:
                    v, xy = follow(im, k | {"xy": (2 * xy[0], 2 * xy[1])})
                    now = k | {"xy": xy, "n": n, "t": -99} if v > .7 else None
            if not now and n >= seek:
                seek = n + (6 if known else 3) * self.RATE     # slow, and once the clock is known it is found again by its looks
                if b := self.spot(im):
                    now = patch(im, b[0]) | {"n": n, "v": b[1], "t": t, "ran": False, "blind": 0}
            if not now:
                continue
            if not was:
                runs_.append([])
            (x, y), o = now["xy"], now["off"]
            h = o[3] - o[1]
            runs_[-1].append((t, [im[max(0, int(y + o[1] - u * h)):int(y + o[3] + d * h), max(0, int(x + o[0] - a * h)):int(x + o[2] + .3 * h)].copy()
                                  for u, d, a in ((.2, 0., .3), (.12, .12, .5))]))
        crops = []
        for run in runs_:
            for _, (a, b) in run:
                crops += [cv2.resize(cv2.merge([a[:, :, 2]] * 3), None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC),
                          cv2.resize(b, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC), cv2.merge([255 - b[:, :, 2]] * 3)]
        text = [s for k in range(0, len(crops), 240) for s in rec(crops[k:k + 240])]
        self.log, out, k = [], [], 0
        for run in runs_:
            seen = []
            for t, _ in run:
                w = [x for s in text[k:k + 3] if (x := like(s)) is not None]
                seen.append((t, sum(w) / 3 if w else None))
                self.log.append((t, text[k:k + 3]))
                k += 3
            if len(seen) < 4:
                continue
            if ways := countdown(seen):
                out.append(([t for t, _ in seen], ways))
        return [[round(t, 3), [v]] for ts, path in settle(out) for t, v in zip(ts, path)]


def read(video, log=lambda *a: None):
    w, h, length = probe(video)
    size = (min(w, WIDE) // 2 * 2, round(h * min(w, WIDE) / w) // 2 * 2)
    looked = list(look(video, size, length))
    found = locate(looked)
    log(f"{len(looked)} frames looked at, {len(found)} clock place(s)")
    layouts = []
    for c in found:
        nums, per = around(c, looked)
        places = [("clock", pad(c.tight(), size, .35, .12))] + [("num", pad(n.tight(), size, .25, .12)) for n in nums]
        if per:
            places.append(("period", pad(per.tight(), size, .3, .12)))
        got = dense(video, size, places)
        log("clock at", places[0][1], "numbers at", [p[1] for p in places[1:]])
        lay = {"box": places[0][1], "ticks": c.ticks, "clock": [[t, v] for t, s in got[0] if (v := values(s, True))], "nums": [], "period": []}
        for (kind, b), g in list(zip(places, got))[1:]:
            if kind == "num":
                lay["nums"].append({"box": b, "reads": [[t, v] for t, s in g if (v := number(s))]})
            else:
                lay["period"] = [[t, p] for t, s in g if (p := period(s))]
        layouts.append(lay)
    kind = "overlay" if layouts else None
    if not layouts and (board := Board(looked)).fields:
        log("gym scoreboard with", [(f["kind"], f["box"]) for f in board.fields])
        kind, layouts = "board", [board.read(video, size, length)]
    if not layouts and (places := [("num", pad(n.tight(), size, .25, .12)) for n in steady(looked)] if len(steady(looked)) > 1 else
                        [("step", b) for b in stepping(looked, size)]):
        lay = {"box": places[0][1], "ticks": 0, "clock": [], "period": [],
               "nums": [{"box": p[1], "reads": [[t, v] for t, s in g if (v := number(s))]} for p, g in zip(places, dense(video, size, places))]}
        kind, layouts, wall = "score", [lay], Rove(looked)
        if wall.ticks < 8:                                     # it is in view only now and then: look in between as well
            wall = Rove(looked + list(look(video, size, length, between=True)))
        log("score only at", [p[1] for p in places], "clock in the picture" if wall.ok else "no clock in the picture", wall.ticks)
        if wall.ok:
            kind, lay["ticks"], lay["clock"] = "score and wall clock", wall.ticks, wall.read(video, size, length)
    return {"length": length, "size": size, "fps": FPS, "kind": kind, "layouts": layouts}


if __name__ == "__main__":
    json.dump(read(sys.argv[1], lambda *a: print(*a, file=sys.stderr)), sys.stdout)
