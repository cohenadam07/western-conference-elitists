"""Makes fake game films, with known answers, to test the tool that lines up play-by-play with video.

It takes one real game's timeline (public/film-room/401920685.json), plays it out second by second (clock runs, whistles
stop it, free throws are shot with the clock stopped, the score changes at the makes) and films it: a drawn court with
moving players and crowd, plus a scoreboard that differs per test. Because we wrote the film we know the truth exactly.

  python3 tools/film-room/align/testvideo.py [names...] [--out /tmp/film-test]

Films: bug_clean, bug_cuts, school_stream, gym_board, full_game, quarters, no_board, wrong_game (see SCENARIOS below).
Each one writes three files; the mp4 appears last, once it is finished:
  <name>.pbp.json    what the matcher may see: {periods, teams, plays}. It is always the whole game's log, even when the
                     film shows only part of it. The log is noisy the way a scorer is: about 15% of clocks are 1-3 s off,
                     three are 10+ s off, a few neighbours are swapped.
  <name>.truth.json  the answers, never for the matcher.
      truth        per logged play i: video_time (null = not on film: outside it, cut, or covered by a replay or ad),
                   true_clock (what the board really held; a board reading 12:33 holds 12:33.0 to 12:33.99, so a logged
                   second can only ever pin a play to about half a second), shown (readable live clock within 2 s).
                   Free throws are logged once per trip: video_time is the first attempt, "until" the last.
      clock_truth  once a second, what the live board on screen really says: [video_time, period, clock, [away, home]].
                   Nulls when hidden, off camera, or a replay. Period 0 = a clock that is not game time (warmups, halftime).
                   Overtime is the period after the last one.
"""
import argparse, bisect, fcntl, json, math, os, subprocess, sys, time
import cv2, numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../..'))
SRC = os.path.join(ROOT, 'public/film-room/401920685.json')
cv2.setNumThreads(1)
NTSC, LB = 30000 / 1001, 'LiberationSans-Bold.ttf'
_files = None


def F(name, size, _c={}):
    global _files
    if _files is None:
        _files = {os.path.basename(p.strip().rstrip(':')): p.strip().rstrip(':')
                  for p in subprocess.run(['fc-list', ':', 'file'], capture_output=True, text=True).stdout.splitlines()}
    if (name, size) not in _c:
        _c[name, size] = ImageFont.truetype(_files[name], size)
    return _c[name, size]


# ---------------------------------------------------------------- the game
def source():
    d = json.load(open(SRC))
    prev, out = [0, 0], []
    for h in (1, 2):
        L = [l for l in d['line'] if l[0] == h]
        per = {'L': 1200, 't0': L[0][2], 't1': L[-1][2], 'plays': []}
        for p in (q for q in d['plays'] if q['h'] == h):
            dl = [p['sc'][0] - prev[0], p['sc'][1] - prev[1]]
            side = 0 if dl[0] else 1 if dl[1] else None
            per['plays'].append({'c': p['c'], 't': p['t'], 'k': p['k'], 'd': p['d'], 'side': side, 'pts': sum(dl),
                                 'fta': p.get('fta', 0), 'v': p.get('v', 0)})
            prev = p['sc']
        out.append(per)
    return d, out


def rescore(pers):
    sc = [0, 0]
    for per in pers:
        for p in per['plays']:
            if p['pts']: sc[p['side']] += p['pts']
            p['sc'] = list(sc)
    return sc


def spoil(p):
    p['pts'], p['side'] = 0, None
    p['d'] = p['d'].replace('makes', 'misses').split(' (')[0]


def to_quarters(pers):
    out = []
    for per in pers:
        a = [dict(p, c=p['c'] - 600) for p in per['plays'] if p['c'] >= 600]
        b = [dict(p) for p in per['plays'] if p['c'] < 600]
        mid = a[-1]['t'] + a[-1]['c']
        out += [{'L': 600, 't0': per['t0'], 't1': mid, 'plays': a}, {'L': 600, 't0': mid, 't1': per['t1'], 'plays': b}]
    sc = rescore(out)
    lead, gap = (0 if sc[0] > sc[1] else 1), abs(sc[0] - sc[1])
    for p in reversed(out[2]['plays'] + out[3]['plays']):
        if p['k'] == 'fg' and p['pts'] and p['side'] == lead and p['pts'] <= gap and gap - p['pts'] != 1:
            gap -= p['pts']; spoil(p)
    assert gap == 0
    ot = [dict(p, c=p['c'] - 600) for p in pers[0]['plays'] if 600 <= p['c'] < 900]
    out.append({'L': 300, 't0': ot[0]['t'] - (300 - ot[0]['c']), 't1': ot[-1]['t'] + ot[-1]['c'], 'plays': ot})
    sc = rescore(out)
    if sc[0] == sc[1]: spoil([p for p in ot if p['k'] == 'fg' and p['pts']][-1])
    return out


def other_game(pers, rng):
    """The same two teams on another night: halves and sides swapped, plays dropped, every clock moved."""
    out = []
    for per in pers[::-1]:
        P = []
        for p in per['plays']:
            if rng.random() < .12: continue
            q = dict(p, c=int(np.clip(p['c'] + rng.integers(-14, 15), 2, 1196)), t=p['t'] - per['t0'])
            if q['pts']: q['side'] = 1 - q['side']
            if q['k'] == 'fg' and q['pts'] and rng.random() < .2: spoil(q)
            P.append(q)
        P.sort(key=lambda q: -q['c'])
        out.append({'L': 1200, 't0': 0, 't1': per['t1'] - per['t0'], 'plays': P})
    return out


class Game:
    """Real seconds since tip <-> game clock, plus the real moment of every play. cap = longest stoppage to keep."""
    def __init__(s, pers, seed, cap=None, breaks=None, pregame=None, resets=0, delay=(.6, 2.2), slip=False):
        s.pers, s.rng = pers, np.random.default_rng(seed)
        rescore(pers)
        s.pieces, s.stops, s.breaks, s.plays, s.makes, s.poss = [], [], [], [], [], []
        g, L0 = s.rng, pers[0]['L']
        if pregame:  # warmup clock: `pregame` seconds left when film starts, hits 0:00 75 s before tip
            s.pieces += [[-75 - pregame, -75, 0, pregame, 0], [-75, -55, 0, 0, 0], [-55, 0, 1, L0, L0]]
        else:
            s.pieces.append([-3600, 0, 1, L0, L0])
        r, resets_left = 0., 0
        for n, per in enumerate(pers, 1):
            x, t, last, resets_left = float(per['L']), per['t0'], None, resets
            groups = {}
            for p in per['plays']: groups.setdefault(p['c'], []).append(p)
            groups = sorted(groups.items(), reverse=True)
            if not groups or groups[-1][0] > 0: groups.append((0, []))
            for c, G in groups:
                x1 = min(c + g.uniform(.04, .96), per['L'], x - .02) if c else 0.
                x1 = max(x1, float(c))
                gap, tt = x - x1, G[0]['t'] if G else per['t1']
                extra = tt - t - gap
                stop = 0 if extra < 4 else min(extra, cap or 1e9)
                ft = any(p['k'] == 'ft' for p in G)
                if stop and not ft:  # a whistle somewhere between the two plays
                    dead = last == 'tov' and g.random() < .8 or last == 'make' and x < 60 and n == len(pers)
                    xs = x if dead else x - gap * g.uniform(.25, .9)
                    if resets_left and x < .42 * per['L'] and gap > 9 and stop > 15 and not dead:  # officials put time back on the clock
                        lost = min(g.uniform(2.2, 4.5), xs - x1 - .5)
                        if lost > 1.5:
                            r = s._run(n, r, x, xs - lost); resets_left -= 1
                            s.pieces.append([r, r + stop * .6, n, xs - lost, xs - lost])
                            s.pieces.append([r + stop * .6, r + stop, n, xs, xs])
                            s.stops.append((r, r + stop)); r += stop; x = xs; stop = 0
                    if stop:
                        r = s._run(n, r, x, xs); x = xs
                        s.pieces.append([r, r + stop, n, x, x]); s.stops.append((r, r + stop)); r += stop
                r = s._run(n, r, x, x1); x = x1
                a = r
                for p in G:
                    if p['k'] != 'ft':
                        s.plays.append(dict(p, r=r, x=x, n=n))
                        if p['pts']: s.makes.append((r, p['side'], p['pts']))
                        s.poss.append((n, x)); continue
                    wait = max(stop, g.uniform(9, 13)); stop = 0
                    s.stops.append((r, r + wait - 3)); r += wait
                    hit = set(g.choice(p['fta'], p['pts'], replace=False).tolist()) if p['pts'] else set()
                    q = dict(p, r=r, x=x, n=n)
                    for j in range(p['fta']):
                        if j: r += g.uniform(9, 14)
                        if j in hit: s.makes.append((r, p['side'], 1))
                    q['until'] = r; s.plays.append(q); s.poss.append((n, x))
                    r += g.uniform(3, 6) if p['fta'] - 1 in hit else .8
                if r > a: s.pieces.append([a, r, n, x, x])
                if G:
                    t = G[-1]['t']
                    last = 'tov' if G[-1]['k'] == 'tov' else 'make' if G[-1]['pts'] else None
            if n < len(pers):
                b = (breaks or [867])[n - 1 if breaks else 0]
                nx = pers[n]['L']
                if isinstance(b, tuple):  # halftime counted down on the board
                    e = r + 25 + b[0]
                    s.pieces += [[r, r + 25, n, 0, 0], [r + 25, e, 0, b[0], 0], [e, e + 8, 0, 0, 0], [e + 8, e + 45, n + 1, nx, nx]]
                    s.breaks.append((r, e + 45)); r = e + 45
                else:
                    s.pieces += [[r, r + b * .5, n, 0, 0], [r + b * .5, r + b, n + 1, nx, nx]]
                    s.breaks.append((r, r + b)); r += b
        s.end = r
        s.pieces.append([r, r + 3600, len(pers), 0, 0])
        s.R = [p[0] for p in s.pieces]
        run, s.T = 0, []
        for a, b, _, c0, c1 in s.pieces:  # players move with the clock and mostly stand when it stops
            s.T.append(run); run += (b - a) * (1 if c0 != c1 else .13)
        # what the score on the board says, later than the basket by the operator's delay
        s.sc_t, s.sc_v, sc, ev, prev = [-9e9], [[0, 0]], [0, 0], [], -9e9
        threes = [m for m in s.makes if m[2] == 3]
        for m in s.makes:
            q = max(prev + .1, m[0] + g.uniform(*delay)); prev = q
            if slip and m is threes[2]: ev += [(q, m[1], 2), (q + 8, m[1], 1)]  # typed 2 for a 3, then fixed it
            else: ev.append((q, m[1], m[2]))
        for q, side, pts in sorted(ev):
            sc = list(sc); sc[side] += pts; s.sc_t.append(q); s.sc_v.append(sc)

    def _run(s, n, r, x, x1):
        if x - x1 > 1e-9: s.pieces.append([r, r + x - x1, n, x, x1])
        return r + max(0, x - x1)

    def at(s, r):
        i = max(0, bisect.bisect_right(s.R, r) - 1)
        a, b, n, c0, c1 = s.pieces[i]
        f = min(1, max(0, (r - a) / (b - a))) if b > a else 0
        return n, c0 + (c1 - c0) * f, s.T[i] + (r - a) * (1 if c0 != c1 else .13), c0 == c1

    def score(s, r): return s.sc_v[bisect.bisect_right(s.sc_t, r) - 1]

    def real(s, n, clock):
        for a, b, m, c0, c1 in s.pieces:
            if m == n and c0 >= clock >= c1 and c0 != c1: return a + c0 - clock

    def shot(s, n, clock):
        base = [x for m, x in s.poss if m == n and x >= clock]
        v = 30 - ((base[-1] if base else s.pers[n - 1]['L']) - clock) % 29.9
        return '' if v > clock else str(math.ceil(v))


def log(game, seed):
    """The play-by-play a scorer would hand over: right most of the time. Returns rows and the play behind each."""
    g = np.random.default_rng(seed)
    P = game.plays
    order = list(range(len(P)))
    for _ in range(5):
        j = int(g.integers(3, len(P) - 3))
        if P[order[j]]['n'] == P[order[j + 1]]['n']: order[j], order[j + 1] = order[j + 1], order[j]
    big = set(g.choice(len(P), 3, replace=False).tolist())
    rows = []
    for i, j in enumerate(order):
        p, c = P[j], P[j]['c']
        if j in big: c += int(g.choice([-1, 1]) * g.integers(10, 26))
        elif g.random() < .15: c += int(g.choice([-1, -1, -1, 1]) * g.integers(1, 4))
        c = int(min(max(c, 0), game.pers[p['n'] - 1]['L']))
        rows.append({'i': i, 'period': p['n'], 'clock': c, 'score': p['sc'], 'kind': p['k'], 'text': p['d']})
    return rows, [P[j] for j in order]


# ---------------------------------------------------------------- the picture
class Scene:
    """A court seen from the side, wider than the screen, with a camera that follows the play."""
    def __init__(s, W, H, seed, gym=False, school=False):
        g = np.random.default_rng(seed)
        s.W, s.H, s.gym, k = W, H, gym, H / 720
        gym = gym or school
        s.k, s.PW, s.PH = k, int(W * (1.75 if gym else 1.6)), H + int(40 * k)
        PW, PH = s.PW, s.PH
        im = np.full((PH, PW, 3), (52, 44, 40), 'u1')
        s.top = top = int(.44 * PH)
        if gym:
            im[:] = (150, 160, 165)
            for y in range(0, top, int(16 * k)):
                cv2.line(im, (0, y), (PW, y), (138, 148, 153), 1)
                for x in range((y // max(1, int(16 * k)) % 2) * int(20 * k), PW, int(40 * k)):
                    cv2.line(im, (x, y), (x, y + int(16 * k)), (140, 150, 155), 1)
            if school: im = (im * .62).astype('u1')
            im[top - int(80 * k):top] = (120, 60, 40)
        s.crowd, bare = [], im[:top].copy()
        for v in range(3):
            c = im[:top].copy()
            gg = np.random.default_rng(seed + 5)
            for y in range(int((.55 if gym else 0) * top), top - int(26 * k), int(15 * k)):
                for x in range(0, PW, int(13 * k)):
                    if gg.random() < (.75 if gym else .08):
                        gg.random(4); continue
                    col = [(200, 200, 200), (90, 50, 20), (60, 180, 230), (40, 40, 60), (110, 60, 40)][int(gg.random() * 5)]
                    dx, dy = gg.random() * 5 * k, gg.random() * 4 * k
                    if gg.random() < .35: dy += g.uniform(-3, 3) * k
                    q = (int(x + dx), int(y + dy))
                    cv2.ellipse(c, (q[0], q[1] + int(8 * k)), (int(6 * k), int(7 * k)), 0, 0, 360, col, -1)
                    cv2.circle(c, q, max(1, int(4 * k)), (120 + int(60 * dx / 5 / k), 150, 190), -1)
            s.crowd.append(cv2.GaussianBlur(c, (3, 3), 0))
        x = 0
        while x < PW:
            w = int(g.integers(18, 60) * k) + 1
            im[top:, x:x + w] = np.clip(np.array((112, 165, 208)) * g.uniform(.9, 1.06), 0, 255); x += w
        cx, y0, y1 = PW // 2, top + int(28 * k), int(.93 * PH)
        cy, wh, lw = (y0 + y1) // 2, (240, 240, 240), max(1, int(3 * k))
        ex = int(.06 * PW)
        cv2.rectangle(im, (0, y1), (PW, PH), (90, 45, 20), -1)
        for a, sg in ((ex, 1), (PW - ex, -1)):
            cv2.rectangle(im, (a, cy - int(52 * k)), (a + sg * int(.15 * PW), cy + int(52 * k)), (120, 70, 25), -1)
            cv2.rectangle(im, (a, cy - int(52 * k)), (a + sg * int(.15 * PW), cy + int(52 * k)), wh, lw)
            cv2.ellipse(im, (a + sg * int(.04 * PW), cy), (int(.2 * PW), int(.44 * (y1 - y0))), 0, 0, 360, wh, lw)
            cv2.rectangle(im, (a - int(6 * k), top - int(110 * k)), (a + int(6 * k), top - int(50 * k)), (230, 230, 230), -1)
            cv2.line(im, (a, top - int(50 * k)), (a - sg * int(30 * k), cy), (60, 60, 60), int(7 * k) + 1)
        cv2.rectangle(im, (ex, y0), (PW - ex, y1), wh, lw)
        cv2.line(im, (cx, y0), (cx, y1), wh, lw)
        cv2.ellipse(im, (cx, cy), (int(95 * k), int(46 * k)), 0, 0, 360, wh, lw)
        p = Image.fromarray(im); d = ImageDraw.Draw(p)
        if not gym:
            d.rectangle((0, top - int(26 * k), PW, top), fill=(110, 40, 10))
            for x in range(20, PW, int(560 * k)):
                d.text((x, top - int(24 * k)), 'GREAT LAKES BANK   1-800-555-0142   SINCE 1924', font=F('FreeSansBold.ttf', int(18 * k)),
                       fill=(240, 240, 240))
        for x in (int(.25 * PW), int(.66 * PW)):
            d.text((x, y1 + int(8 * k)), 'HOME OF CHAMPIONS 1989' if gym else 'HALL OF FAME SERIES 2026',
                   font=F(LB, int(26 * k)), fill=(230, 230, 230))
        s.pano, s.y0, s.y1 = np.array(p), y0, y1
        front = (s.pano[:top] != bare).any(-1)  # hoops and signs stand in front of the crowd
        for c in s.crowd: c[front] = s.pano[:top][front]
        s.noise = [g.normal(0, 3.2 if gym else 2.2, (H + 16, W + 64)).astype('i2') for _ in range(4)]
        s.ph = g.uniform(0, 6.28, (13, 6)); s.fr = g.uniform(.25, .9, (13, 4)); s.num = g.integers(0, 45, 13)
        s.p0 = g.uniform(0, 6.28)
        s.board = Board(k) if s.gym else None

    def ball(s, T): return math.tanh(2.2 * math.sin(2 * math.pi * T / 37 + s.p0 + .7 * math.sin(T / 53)))

    def frame(s, T, r, zoom=1., focus=0, seed=0, state=None):
        """T = how far the players have moved, r = real seconds (crowd, camera shake). Returns an I420 frame."""
        W, H, k, PW, PH = s.W, s.H, s.k, s.PW, s.PH
        s.pano[:s.top] = s.crowd[int(r * 2.2) % 3]
        if state: s.board.paste(s.pano, state, r)
        w, h = int(W / zoom), int(H / zoom)
        cam = PW / 2 + s.ball(T - .7) * .30 * PW
        P = []
        for j in range(13):
            f, p = s.fr[j], s.ph[j]
            x = PW / 2 + s.ball(T - .4 * (j % 5)) * .3 * PW + PW * (.11 * math.sin(f[0] * T + p[0]) + .05 * math.sin(f[1] * T * 1.7 + p[1]))
            y = (s.y0 + s.y1) / 2 + (s.y1 - s.y0) * (.33 * math.sin(f[2] * T + p[2]) + .1 * math.sin(f[3] * T * 1.9 + p[3]))
            P.append((y, x, j))
        if zoom > 1:
            y, x, _ = P[focus]
            cam, cy = x, y - 70 * k
        else:
            cy = PH / 2
        if s.gym:
            cam += 5 * k * math.sin(r * 2.1) + 3 * k * math.sin(r * 5.3); cy += 4 * k * math.sin(r * 1.7) + 2 * k * math.sin(r * 4.4)
        ox, oy = int(min(max(cam - w / 2, 0), PW - w)), int(min(max(cy - h / 2, 0), PH - h))
        im = s.pano[oy:oy + h, ox:ox + w]
        im = cv2.resize(im, (W, H), interpolation=cv2.INTER_LINEAR) if zoom != 1 else im.copy()
        for y, x, j in sorted(P):
            z = zoom * k * (.8 + .5 * (y - s.y0) / (s.y1 - s.y0))
            X, Y = int((x - ox) * zoom), int((y - oy) * zoom)
            if not -90 * z < X < W + 90 * z: continue
            col = (40, 40, 40) if j > 9 else (240, 240, 240) if j < 5 else (76, 39, 0)
            st, skin = int(10 * z * math.sin(T * 7 + j)), (110, 140, 185)
            cv2.ellipse(im, (X, Y), (int(22 * z), int(6 * z)), 0, 0, 360, (80, 120, 155), -1)
            for a in (-1, 1):
                cv2.line(im, (X + int(a * 6 * z), Y - int(48 * z)), (X + int(a * 7 * z) + a * st, Y), skin, int(9 * z) + 1)
            cv2.rectangle(im, (X - int(15 * z), Y - int(66 * z)), (X + int(15 * z), Y - int(40 * z)), col, -1)
            cv2.rectangle(im, (X - int(14 * z), Y - int(102 * z)), (X + int(14 * z), Y - int(60 * z)), col, -1)
            cv2.line(im, (X - int(13 * z), Y - int(98 * z)), (X - int(26 * z), Y - int(70 * z) + st), skin, int(7 * z) + 1)
            cv2.line(im, (X + int(13 * z), Y - int(98 * z)), (X + int(26 * z), Y - int(80 * z) - st), skin, int(7 * z) + 1)
            cv2.circle(im, (X, Y - int(115 * z)), int(10 * z) + 1, (90, 120, 170), -1)
            if j <= 9:
                cv2.putText(im, str(s.num[j]), (X - int(11 * z), Y - int(74 * z)), cv2.FONT_HERSHEY_SIMPLEX, .58 * z,
                            (76, 39, 0) if j < 5 else (60, 200, 250), max(1, int(2 * z)), cv2.LINE_AA)
        bx, by = PW / 2 + s.ball(T) * .32 * PW, s.y0 + 60 * k - abs(60 * k * math.sin(T * 3))
        cv2.circle(im, (int((bx - ox) * zoom), int((by - oy) * zoom)), int(7 * k * zoom), (40, 110, 220), -1)
        s.view = (ox, oy, zoom)
        out = cv2.cvtColor(im, cv2.COLOR_BGR2YUV_I420)
        i = int(r * 30)
        n = s.noise[i % 4][i * 7 % 16:, i * 13 % 64:][:H, :W]
        out[:H] = cv2.add(out[:H], n, dtype=cv2.CV_8U)
        return out

    def seen(s):
        """Is the wall board's clock, and all of it, inside the picture?"""
        ox, oy, _ = s.view
        def inside(b): return ox + 1 < b[0] and oy + 1 < b[1] and b[2] < ox + s.W - 1 and b[3] < oy + s.H - 1
        return inside(s.board.clockbox), inside(s.board.box)


SEG = {'0': 'abcdef', '1': 'bc', '2': 'abged', '3': 'abgcd', '4': 'fgbc', '5': 'afgcd', '6': 'afgedc', '7': 'abc', '8': 'abcdefg',
       '9': 'abcdfg', ' ': ''}


class Board:
    """A physical LED scoreboard on the far wall: seven-segment digits, about 18 px tall at 720p."""
    def __init__(s, k):
        s.S, s.w, s.h = 4, int(264 * k), int(118 * k)
        s.x, s.y, s.k = int(545 * k), int(34 * k), k
        S, w, h = s.S * k, s.w * s.S, s.h * s.S
        p = Image.new('RGB', (w, h), (22, 20, 20)); d = ImageDraw.Draw(p)
        d.rectangle((0, 0, w - 1, h - 1), outline=(120, 120, 120), width=int(2.5 * S))
        f = F(LB, int(10 * S))
        for x, y, t in ((46, 14, 'HOME'), (218, 14, 'GUEST'), (132, 58, 'PERIOD'), (46, 66, 'FOULS'), (218, 66, 'FOULS')):
            d.text((x * S, y * S), t, font=f, fill=(225, 225, 225), anchor='mm')
        s.panel = np.array(p)[:, :, ::-1].astype('f4')
        s.panel += s.digits([(x, y, H, '8' * n, 0, True) for x, y, H, n in
                             ((20, 24, 18, 3), (192, 24, 18, 3), (94, 14, 21, 4), (125, 67, 18, 1), (34, 76, 18, 2), (206, 76, 18, 2))]) * .13
        a = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
        b = np.float32([[0, 0], [w, .05 * h], [.995 * w, .95 * h], [.004 * w, h]])
        s.M = cv2.getPerspectiveTransform(a, b)
        s.box = (s.x, s.y, s.x + s.w, s.y + s.h)
        s.clockbox = (s.x + 92 * k, s.y + 12 * k, s.x + 176 * k, s.y + 40 * k)
        s.key, s.memo, s.g = None, {}, np.random.default_rng(9)
        s.pan = s.flat(s.panel, (140, 150, 155))

    def flat(s, a, edge=(0, 0, 0)):  # hung slightly off square, then seen at its real size
        a = cv2.warpPerspective(a, s.M, (a.shape[1], a.shape[0]), borderValue=edge)
        return cv2.resize(a, (s.w, s.h), interpolation=cv2.INTER_AREA)

    def digits(s, items):
        S, out = s.S * s.k, np.zeros((s.h * s.S, s.w * s.S, 3), 'f4')
        for x, y, H, txt, colon, amber in items:
            m = np.zeros(out.shape[:2], 'u1')
            w = H * .56
            for ch in txt:
                X, t = x, H * .075
                R, mid, bot = X + w, y + H / 2, y + H
                pts = {'a': (X + t, y, R - t, y), 'b': (R, y + t, R, mid - t), 'c': (R, mid + t, R, bot - t), 'd': (X + t, bot, R - t, bot),
                       'e': (X, mid + t, X, bot - t), 'f': (X, y + t, X, mid - t), 'g': (X + t, mid, R - t, mid)}
                for q in SEG[ch]:
                    a, b, c, e = pts[q]
                    lean = lambda u, v: (int((u + H * .05 * (1 - (v - y) / H * 2)) * S), int(v * S))
                    cv2.line(m, lean(a, b), lean(c, e), 255, max(2, int(2.6 * S)), cv2.LINE_AA)
                x += w + H * .33
            if colon:
                for (cx, cy) in colon: cv2.circle(m, (int(cx * S), int(cy * S)), int(1.6 * S), 255, -1, cv2.LINE_AA)
            col = np.float32((40, 170, 255) if amber else (45, 40, 255))
            y0, y1, x0, x1 = [int(v * S) for v in (max(0, y - 9), y + H + 9, max(0, x - w * len(txt) * 1.6 - 9), x + 9)]
            q = m[y0:y1, x0:x1].astype('f4') / 255
            gl = cv2.GaussianBlur(q, (0, 0), 3.2 * S)
            out[y0:y1, x0:x1] += q[..., None] * col + q[..., None] ** 2 * 40 + gl[..., None] * col * .75
        return out

    def paste(s, pano, st, r):
        n, txt, score, fouls = st
        if st != s.key:
            H = 21
            if '.' in txt:  # 45.3 under a minute: digits sit in the first three places, point after the second
                dg = txt.replace('.', '').rjust(3)
                clock = (94, 14, H, dg, [(94 + 2 * H * .89 - 3.6, 14 + H)], True)
            else:
                dg = txt.replace(':', '').rjust(4)
                clock = (94, 14, H, dg, [(94 + 2 * H * .89 - 3.6, 14 + H * .3), (94 + 2 * H * .89 - 3.6, 14 + H * .7)], True)
            items = [(20, 24, 18, str(score[1]).rjust(3), 0, False), (192, 24, 18, str(score[0]).rjust(3), 0, False), clock,
                     (125, 67, 18, str(n), 0, True)] + [(x, 76, 18, str(v).rjust(2), 0, False) for x, v in ((34, fouls[1]), (206, fouls[0]))]
            if len(s.memo) > 60: s.memo = {}
            for it in items:
                if str(it) not in s.memo: s.memo[str(it)] = s.flat(s.digits([it]))
            s.key, s.lit = st, sum(s.memo[str(it)] for it in items)
        gain = np.full((s.h, 1, 1), s.g.uniform(.86, 1.05), 'f4')
        b = int((r * 97) % (s.h * 1.6)); gain[b:b + int(s.h * .16)] *= .6  # the camera catches the LEDs mid-refresh
        lit = s.lit * gain
        if s.g.random() < .05:
            x = int(s.g.integers(0, s.w - 20)); lit[:, x:x + int(14 * s.k)] *= .3
        pano[s.y:s.y + s.h, s.x:s.x + s.w] = np.clip(s.pan + lit, 0, 255).astype('u1')


def card(W, H, kind, seed, teams, score):
    """Full-screen things that are not the game: ads, stat pages, the studio. Full of numbers on purpose."""
    g, k = np.random.default_rng(seed), H / 720
    base = g.integers(20, 150, 3)
    p = Image.fromarray(np.linspace(base, np.minimum(base + 60, 255), H).astype('u1')[:, None].repeat(W, 1)); d = ImageDraw.Draw(p)
    t = lambda x, y, s, z, c=(245, 245, 245): d.text((x * W, y * H), s, font=F(LB, int(z * k)), fill=c, anchor='mm')
    if kind == 'stats':
        d.rectangle((.12 * W, .1 * H, .88 * W, .9 * H), fill=(18, 24, 48))
        t(.5, .17, 'TEAM STATS', 40); t(.27, .27, teams[0][1], 34); t(.73, .27, teams[1][1], 34)
        for j, nm in enumerate(('FIELD GOALS', '3-POINTERS', 'REBOUNDS', 'TURNOVERS', 'TIME WITH LEAD')):
            a, b = g.integers(4, 20, 2), g.integers(20, 34, 2)
            v = [f'{a[i]}-{b[i]}' if j < 2 else f'{a[i]}:{b[i]}' if j == 4 else str(a[i]) for i in (0, 1)]
            t(.5, .38 + j * .105, nm, 26); t(.27, .38 + j * .105, v[0], 36); t(.73, .38 + j * .105, v[1], 36)
    elif kind == 'studio':
        d.rectangle((.2 * W, .3 * H, .8 * W, .72 * H), fill=(235, 235, 240))
        t(.5, .2, 'HALFTIME REPORT', 48)
        for j in (0, 1): t(.38, .42 + j * .18, teams[j][1], 52, c=(20, 30, 60)); t(.66, .42 + j * .18, str(score[j]), 60, c=(20, 30, 60))
    elif g.random() < .35:  # a promo for another game, with its own score bug
        t(.5, .3, 'TONIGHT 7:00 ET', 64); t(.5, .45, 'RIVALRY WEEK', 44)
        d.rectangle((.28 * W, .8 * H, .72 * W, .87 * H), fill=(15, 15, 25)); t(.5, .835, 'KU 71   DUKE 68   4:12  2nd', 30)
    else:
        t(.5, .3, ['SAVE 20% NOW', 'ZERO DOWN', '2 FOR 1 PIZZA', 'NEW 2027 TRUCKS'][int(g.integers(4))], 78)
        t(.5, .5, f'${g.integers(9, 99)}.{g.integers(10, 99)}', 120); t(.5, .72, f'CALL 1-800-555-01{g.integers(10, 99)}', 40)
        t(.5, .82, 'OPEN 8:30 TO 9:00 DAILY', 26)
    return cv2.cvtColor(np.array(p)[:, :, ::-1], cv2.COLOR_BGR2YUV_I420)


# ---------------------------------------------------------------- score bugs: state -> (picture with alpha, x, y)
def new(w, h, bg=(0, 0, 0, 0)):
    p = Image.new('RGBA', (w, h), bg)
    return p, ImageDraw.Draw(p)


def bug_a(W, H, st, T):  # one bar, bottom centre: UCONN 45 | MICH 41 | 1st 12:33 | 18
    w, h = 620, 44
    p, d = new(w, h, (18, 20, 28, 255))
    B, M = F('Inter-Bold.otf', 24), F('Inter-SemiBold.otf', 21)
    for j, x in ((0, 0), (1, 190)):
        d.rectangle((x, 0, x + 186, h), fill=((28, 58, 120, 255), (178, 132, 10, 255))[j])
        d.text((x + 14, h // 2), T[j][1], font=B, fill='white', anchor='lm')
        d.rectangle((x + 124, 0, x + 186, h), fill=(8, 10, 16, 255))
        d.text((x + 155, h // 2), str(st['score'][j]), font=F('Inter-ExtraBold.otf', 27), fill='white', anchor='mm')
        for q in range(3): d.rectangle((x + 14 + q * 14, h - 5, x + 24 + q * 14, h - 3), fill=(230, 230, 230, 255))
    d.text((412, h // 2), {1: '1st', 2: '2nd'}[st['n']], font=M, fill=(200, 205, 215), anchor='mm')
    d.text((492, h // 2), st['clock'], font=B, fill='white', anchor='mm')
    d.rectangle((560, 0, w, h), fill=(60, 14, 14, 255))
    d.text((590, h // 2), st['shot'], font=B, fill=(255, 214, 60), anchor='mm')
    return p, (W - w) // 2 & ~1, H - 84


def bug_b(W, H, st, T):  # stacked rows, bottom left, above the ticker
    w, h = 236, 116
    p, d = new(w, h, (240, 240, 244, 255))
    B = F(LB, 28)
    for j, y in ((0, 0), (1, 42)):
        d.rectangle((0, y, w, y + 39), fill=((14, 34, 82, 255), (0, 39, 76, 255))[j])
        d.text((10, y + 21), '35'[j], font=F('LiberationSans-Regular.ttf', 15), fill=(200, 210, 230), anchor='lm')
        d.text((26, y + 20), T[j][1], font=B, fill=('white', (255, 203, 5))[j], anchor='lm')
        d.text((w - 12, y + 20), str(st['score'][j]), font=F(LB, 32), fill='white', anchor='rm')
    d.text((10, 100), {1: '1ST HALF', 2: '2ND HALF'}[st['n']], font=F(LB, 18), fill=(30, 30, 40), anchor='lm')
    d.text((w - 12, 100), st['clock'], font=F(LB, 24), fill=(170, 10, 20), anchor='rm')
    return p, 48, H - 116 - 58


def bug_c(W, H, st, T):  # thin white on pale see-through, top left
    w, h = 268, 26
    p, d = new(w, h, (225, 232, 240, 82))
    f = F('Inter-Light.otf', 15)
    for x, s in ((8, T[0][1]), (70, str(st['score'][0])), (102, T[1][1]), (149, str(st['score'][1])),
                 (180, {0: '', 1: '1ST', 2: '2ND'}[st['n']]), (214, st['clock'])):
        d.text((x, h // 2), s, font=f, fill=(255, 255, 255, 235), anchor='lm')
    return p, 18, 14


def bug_d(W, H, st, T):  # light bar, clock first, ranks and fouls, no half label
    w, h = 444, 32
    p, d = new(w, h, (238, 238, 236, 255))
    B = F('Carlito-Bold.ttf', 23)
    d.text((46, h // 2), st['clock'], font=B, fill=(20, 20, 20), anchor='mm')
    for j, x in ((0, 92), (1, 270)):
        d.rectangle((x, 0, x + 172, h), fill=((12, 35, 64, 255), (0, 39, 76, 255))[j])
        d.text((x + 8, h // 2 + 1), '35'[j], font=F('Carlito-Regular.ttf', 13), fill=(210, 215, 230), anchor='lm')
        d.text((x + 20, h // 2), T[j][1], font=B, fill=('white', (255, 203, 5))[j], anchor='lm')
        if len(st['clock']) < 5 and st['clock'] < '7':
            d.text((x + 101, h // 2 + 1), 'BONUS', font=F('Carlito-Bold.ttf', 11), fill=(255, 220, 90), anchor='lm')
        d.text((x + 164, h // 2), str(st['score'][j]), font=F('Carlito-Bold.ttf', 26), fill='white', anchor='rm')
    return p, (W - w) // 2 & ~1, H - 58


def bug_e(W, H, st, T):  # scores either side of the clock, period above it
    w, h = 392, 42
    p, d = new(w, h, (30, 30, 34, 255))
    B = F(LB, 20)
    d.rectangle((0, 0, 142, h), fill=(16, 44, 96, 255)); d.rectangle((w - 142, 0, w, h), fill=(150, 108, 0, 255))
    d.text((10, h // 2), T[0][1], font=B, fill='white', anchor='lm'); d.text((w - 10, h // 2), T[1][1], font=B, fill='white', anchor='rm')
    d.text((118, h // 2), str(st['score'][0]), font=F(LB, 24), fill='white', anchor='mm')
    d.text((w - 118, h // 2), str(st['score'][1]), font=F(LB, 24), fill='white', anchor='mm')
    d.text((w // 2, 11), 'OT' if st['n'] > 4 else f"Q{st['n']}", font=F(LB, 13), fill=(255, 210, 80), anchor='mm')
    d.text((w // 2 - 8, 29), st['clock'], font=B, fill='white', anchor='mm')
    d.text((w // 2 + 40, 29), st['shot'], font=F(LB, 13), fill=(255, 120, 90), anchor='mm')
    return p, (W - w) // 2 & ~1, H - 66


def bug_f(W, H, st, T):  # dark bar, top right, H1
    w, h = 352, 28
    p, d = new(w, h, (10, 12, 18, 235))
    B = F('DejaVuSans-Bold.ttf', 15)
    for x, s, c in ((10, T[0][1], 'white'), (76, str(st['score'][0]), 'white'), (118, T[1][1], (255, 203, 5)),
                    (172, str(st['score'][1]), 'white'), (222, f"H{st['n']}", (170, 180, 200)), (262, st['clock'], 'white')):
        d.text((x, h // 2), s, font=B, fill=c, anchor='lm')
    return p, W - w - 22, 18


def tag(W, H):
    p, d = new(120, 34, (200, 20, 30, 255))
    d.text((60, 17), 'REPLAY', font=F(LB, 22), fill='white', anchor='mm')
    return p, W - 160, 40


def ticker(W, H, r):
    p, d = new(W, 28, (12, 14, 20, 255))
    d.rectangle((0, 0, 118, 28), fill=(170, 20, 30, 255)); d.text((59, 14), 'SCORES', font=F(LB, 17), fill='white', anchor='mm')
    i, x = int(r // 6) % 4, 140
    clk = lambda a: (lambda c: f'{c // 60}:{c % 60:02d}')(int(a - r * .6) % 1200)
    for s in ((f'DUKE 45  UNC 41   {clk(753)} 2nd', 'KU 62  BAY 58   FINAL'),
              (f'PUR 28  IU 31   {clk(310)} 1st', f'UK 12  TENN 9   {clk(980)} 1st'),
              ('GONZ vs SMC   10:00 PM ET', f'HOU 55  TTU 55   {clk(130)} 2nd'),
              ('ARIZ 88  UCLA 79   FINAL/OT', f'ILL 33  WIS 30   {clk(420)} 2nd'))[i]:
        d.text((x, 14), s, font=F(LB, 17), fill=(235, 235, 235), anchor='lm'); x += 440
    return p, 0, H - 28


class Patch:
    """A drawn overlay turned into video planes, so it can be laid on a frame fast."""
    def __init__(s, drawn):
        p, s.x, s.y = drawn
        a = np.array(p); h, w = a.shape[:2]; s.h, s.w = h, w
        q = cv2.cvtColor(cv2.cvtColor(a, cv2.COLOR_RGBA2BGR), cv2.COLOR_BGR2YUV_I420).reshape(-1)
        s.pl = [q[:h * w].reshape(h, w), q[h * w:h * w * 5 // 4].reshape(h // 2, w // 2), q[h * w * 5 // 4:].reshape(h // 2, w // 2)]
        s.a = None if a[..., 3].min() == 255 else [a[..., 3].astype('u2'), a[::2, ::2, 3].astype('u2'), a[::2, ::2, 3].astype('u2')]

    def put(s, planes, H, drop=0):
        y, h = (s.y + drop) & ~1, s.h
        h = min(h, H - y)
        if h <= 0: return
        for i, (pl, q) in enumerate(zip(planes, s.pl)):
            v = 1 if i else 0
            t = pl[y >> v:(y + h) >> v, s.x >> v:(s.x + s.w) >> v]; q = q[:t.shape[0]]
            t[:] = q if s.a is None else (t * (255 - s.a[i][:t.shape[0]]) + q * s.a[i][:t.shape[0]]) // 255


# ---------------------------------------------------------------- filming
def show(c, tenths, pad):
    c += 1e-6
    if tenths and 0.05 < c < 60: return f'{int(c * 10) / 10:.1f}', int(c * 10) / 10
    m, q = divmod(int(c), 60)
    return f'{m:02d}:{q:02d}' if pad else f'{m}:{q:02d}', int(c)


def spans(windows, cuts):
    out = []
    for a, b in windows:
        for c, e in sorted(cuts):
            if c >= b or e <= a: continue
            if c > a: out.append([a, c])
            a = max(a, e)
        if b > a: out.append([a, b])
    return out


def inside(L, r):
    for q in L:
        if q[0] <= r < q[1]: return q


def film(name, out, sc, teams):
    W, H, fps, game = sc['W'], sc['H'], sc['fps'], sc['game']
    segs, f0 = [], 0
    for a, b in spans(sc['windows'], sc.get('cuts', [])):
        n = round((b - a) * fps)
        if n > 0: segs.append((f0, n, a)); f0 += n
    N, covers, hides = f0, sorted(sc.get('covers', [])), sorted(sc.get('hides', []))
    scene = Scene(W, H, sc['seed'], sc.get('gym', False), sc.get('school', False))
    step, bug, tenths, pad, lag = sc.get('step', 3), sc.get('bug'), sc.get('tenths'), sc.get('pad'), sc.get('lag')
    tmp = os.path.join(out, f'.{name}.part.mp4')
    ff = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'yuv420p', '-s', f'{W}x{H}', '-r',
                           '30000/1001' if fps == NTSC else str(fps), '-i', '-', '-c:v', 'libx264', '-preset', 'ultrafast', '-threads', '2',
                           '-b:v', sc['rate'], '-maxrate', sc['rate'], '-bufsize', sc['rate'], '-g', '240', '-movflags', '+faststart', tmp],
                          stdin=subprocess.PIPE)
    fcntl.fcntl(ff.stdin, 1031, 1 << 20)  # a bigger pipe, so drawing and encoding overlap
    vis, says, cards, patches = np.zeros(N, bool), {}, {}, {}
    ticks = {round(s * fps): s for s in range(int(N / fps) + 1) if round(s * fps) < N}

    def patch(key, fn, *a):
        if key not in patches:
            if len(patches) > 400: patches.clear()
            patches[key] = Patch(fn(W, H, *a))
        return patches[key]

    def board(r):  # what a scoreboard fed at this moment shows
        q = r - (lag(r) if lag else 0)
        n, c, _, stopped = game.at(q)
        return n, c, game.score(r), stopped

    buf = np.empty(W * H * 3 // 2, 'u1')
    planes = [buf[:W * H].reshape(H, W), buf[W * H:W * H * 5 // 4].reshape(H // 2, W // 2), buf[W * H * 5 // 4:].reshape(H // 2, W // 2)]
    base = None
    for f0, n, r0 in segs:
        last = None
        for j in range(n):
            f, r = f0 + j, r0 + j / fps
            cov = inside(covers, r)
            kind = cov[2] if cov else None
            shotr, zoom, focus = r, 1., 0
            if kind and kind.startswith('replay'):
                shotr, zoom, focus = cov[0] - cov[3] + (r - cov[0]) * .5, 1.7, int(cov[0]) % 5
            nn, cc, T, stopped = game.at(shotr)
            if stopped and not kind and sc.get('close') and int(r / 5) % 3 == 1: zoom, focus = 2.1, int(r / 5) % 10
            key = (kind, zoom, focus)
            if j % step == 0 or key != last:
                last = key
                if kind in ('ad', 'stats', 'studio'):
                    q = (kind, int(cov[0] + (r - cov[0]) // (7 if kind == 'ad' else 99)))
                    if q not in cards: cards.clear(); cards[q] = card(W, H, kind, q[1], teams, game.score(r))
                    base = cards[q]
                else:
                    st = None
                    if sc.get('gym'):
                        bn, bc, bs, _ = board(r)
                        ct, cv = show(bc, tenths, pad)
                        fl = sum(1 for m, _ in game.poss if m == bn and _ >= bc)
                        st, gymv = (bn, ct, tuple(bs), (min(fl // 7, 12), min(fl // 6, 12))), cv
                    base = scene.frame(T, r, zoom, focus, state=st)
            buf[:] = base.reshape(-1)
            live = not kind and not sc.get('blank')
            seen = [None, None, None]
            if sc.get('ticker') and kind != 'ad': patch(('t', int(r)), ticker, int(r)).put(planes, H)
            if bug and (live or kind == 'replay_bug'):
                bn, bc, bs, _ = board(shotr)
                ct, cv = show(bc, tenths, pad)
                sh = game.shot(bn, bc) if bn and sc.get('shot') else ''
                h, drop = inside(hides, r), 0
                if h and live: drop = int(130 * (1 - max(0, 1 - (r - h[0]) / .4, 1 - (h[1] - r) / .4)))
                if drop < 130:
                    st = {'n': bn, 'clock': ct, 'score': bs, 'shot': sh}
                    patch((bn, ct, tuple(bs), sh), bug, st, teams).put(planes, H, drop)
                if live and not h: vis[f] = True; seen = [bn, cv, bs]
            elif sc.get('gym'):
                a, b = scene.seen()
                vis[f] = a; seen = [st[0] if b else None, gymv if a else None, list(st[2]) if b else None]
            if kind and kind.startswith('replay') and int(cov[0]) % 2:
                patch('rep', tag).put(planes, H)
            if f in ticks: says[ticks[f]] = seen
            ff.stdin.write(buf)
    ff.stdin.close()
    if ff.wait(): sys.exit(f'{name}: ffmpeg failed')
    rows, behind = log(sc.get('logged', game), sc['seed'] + 100)
    truth = []
    for row, p in zip(rows, behind):
        vt = None
        for f0, n, r0 in segs:
            if r0 <= p['r'] < r0 + n / fps and not inside(covers, p['r']): vt = f0 / fps + p['r'] - r0
        if 'logged' in sc: vt = None
        t = {'i': row['i'], 'video_time': None if vt is None else round(vt, 3), 'true_clock': round(p['x'], 2),
             'shown': vt is not None and bool(vis[max(0, int((vt - 2) * fps)):int((vt + 2) * fps)].any())}
        if 'until' in p and vt is not None: t['until'] = round(vt + p['until'] - p['r'], 3)
        truth.append(t)
    per = sc.get('logged', game).pers
    periods = {'count': sc.get('count', 2), 'seconds': per[0]['L'], 'ot': 300}
    data = {'video': os.path.join(out, name + '.mp4'), 'fps': round(fps, 5), 'duration': round(N / fps, 3), 'periods': periods,
            'pbp': rows, 'truth': truth, 'expect': sc.get('expect', 'ok'),
            'clock_truth': [[s, says[s][0], says[s][1], says[s][2]] for s in sorted(says)]}
    for suffix, d in (('truth', data), ('pbp', {'periods': periods, 'teams': [t[:2] for t in teams], 'plays': rows})):
        json.dump(d, open(os.path.join(out, f'{name}.{suffix}.json'), 'w'), separators=(',', ':'))
    os.rename(tmp, os.path.join(out, name + '.mp4'))
    return N / fps


# ---------------------------------------------------------------- the eight films
def tv(game, windows, seed, trim=30, keep=(10, 7), ads=.3, replays=.6, hides=0, jumps=0):
    """How a TV recording gets chopped and covered: breaks cut or full of ads, replays, stat pages, the bug sliding away."""
    g = np.random.default_rng(seed)
    cuts, covers, hid = [], [], []
    for a, b in game.stops:
        if b - a > trim:
            if g.random() < ads and b - a > keep[0] + keep[1] + 24:
                e = a + keep[0] + g.uniform(16, 28)
                covers.append((a + keep[0], e, 'ad', 0)); cuts.append((e, b - keep[1]))
            else: cuts.append((a + keep[0] * g.uniform(.6, 1.2), b - keep[1] * g.uniform(.6, 1.2)))
            if g.random() < .5: covers.append((a + 1.5, a + 5.2, 'replay_bug', g.uniform(8, 22)))
        elif b - a > 9 and g.random() < replays:
            k = ['replay', 'replay_bug', 'stats'][int(g.integers(3))]
            covers.append((a + 1.5, min(b - 1, a + 1.5 + g.uniform(5, 8)), k, g.uniform(6, 20)))
    for p in game.plays:  # quick replays of a basket, over live play
        if p['k'] == 'fg' and p['pts'] and g.random() < replays * .22:
            a = p['r'] + g.uniform(2, 3.5)
            if not any(x[0] - 2 < a + 4 and a < x[1] + 2 for x in covers):
                covers.append((a, a + 4, ['replay', 'replay_bug'][int(g.integers(2))], g.uniform(6, 9)))
    for a, b in windows:
        for _ in range(hides): x = g.uniform(a, b); hid.append((x, x + g.uniform(5, 16)))
        for _ in range(jumps): x = g.uniform(a + 30, b - 90); cuts.append((x, x + g.uniform(12, 40)))
    hid = [h for h in hid if not any(c[0] - 1 < h[1] and h[0] < c[1] + 1 for c in covers + cuts)]
    return {'cuts': cuts, 'covers': covers, 'hides': hid}


def netlag(seed):
    g = np.random.default_rng(seed)
    v = np.where(g.random(1000) < .3, g.uniform(.9, 1.3, 1000), g.uniform(.05, .3, 1000))
    def lag(r):
        i = int((r + 2000) // 22); d = (r + 2000) % 22
        return min(v[i], v[i - 1] + d) if v[i] > v[i - 1] else v[i]
    return lag


def scenario(name):
    d, pers = source()
    seed = 11 + list(SCENARIOS).index(name)
    big, small = {'W': 1280, 'H': 720, 'seed': seed}, {'W': 854, 'H': 480, 'seed': seed}
    if name == 'bug_clean':
        g = Game(pers, seed)
        s = dict(big, fps=30, game=g, windows=[(-40, 1800)], bug=bug_a, shot=True, close=True, rate='900k')
    elif name == 'bug_cuts':
        g = Game(pers, seed, resets=1)
        w = [(g.real(1, 600), g.breaks[0][0] + 12), (g.real(2, 480), g.end + 15)]
        s = dict(big, fps=NTSC, game=g, windows=w, bug=bug_b, tenths=True, close=True, ticker=True, rate='900k',
                 **tv(g, w, seed, trim=26, keep=(8, 5), hides=11, jumps=2))
    elif name == 'school_stream':
        g = Game(pers, seed, cap=20, breaks=[(900,)], pregame=390, delay=(1.5, 6), slip=True)
        s = dict(small, fps=30, game=g, windows=[(-465, g.real(2, 840))], bug=bug_c, school=True, pad=True, lag=netlag(seed), rate='330k')
    elif name == 'gym_board':
        g = Game(pers, seed, cap=30, delay=(1, 4))
        s = dict(big, fps=30, game=g, windows=[(g.real(1, 480), g.breaks[0][0] + 20), (g.breaks[0][1] - 25, g.real(2, 780))], gym=True,
                 tenths=True, step=2, rate='1800k')
    elif name == 'full_game':
        g = Game(pers, seed, resets=1)
        a, b = g.breaks[0]
        w = [(-20, g.end + 12)]
        s = dict(small, fps=NTSC, game=g, windows=w, bug=bug_d, shot=True, close=True, rate='450k',
                 **tv(g, w, seed, trim=24, keep=(8, 6), hides=30))
        s['cuts'].append((a + 120, b - 25)); s['covers'].append((a + 20, a + 120, 'studio', 0))
    elif name == 'quarters':
        g = Game(to_quarters(pers), seed, cap=18, breaks=[60, 100, 60, 45])
        w = [(-10, g.breaks[0][1] + 8), (g.real(2, 270), g.real(3, 330)), (g.real(4, 240), g.end + 10)]
        s = dict(small, fps=30, game=g, windows=w, bug=bug_e, shot=True, tenths=True, close=True, count=4, rate='450k')
    elif name == 'no_board':
        g = Game(pers, seed, cap=30)
        s = dict(small, fps=30, game=g, windows=[(300, 780)], blank=True, close=True, expect='refuse', rate='500k')
    elif name == 'wrong_game':
        g = Game(other_game(pers, np.random.default_rng(seed)), seed, cap=60)
        s = dict(small, fps=30, game=g, logged=Game(pers, seed), windows=[(-20, 1480)], bug=bug_f, close=True, expect='refuse', rate='500k')
    return s, d['teams']


SCENARIOS = {
    'bug_clean': 'TV bar bottom centre with half, clock and shot clock; uncut from tip',
    'bug_cuts': 'stacked bug bottom left, scores ticker, cuts, ads, replays that show an old clock, tenths of a second',
    'school_stream': 'small faint bug top left, warmup and halftime countdowns, clock sometimes 1 s late, slow scorekeeper',
    'gym_board': 'no overlay, only an LED board on the wall that the panning camera keeps losing',
    'full_game': 'both halves and halftime, no half label anywhere, breaks partly cut',
    'quarters': 'four 10 minute quarters and an overtime',
    'no_board': 'court only, nothing to read: should refuse',
    'wrong_game': 'a good clock and score, but from another game between the same teams: should refuse',
}

if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('names', nargs='*', metavar='name', help=', '.join(SCENARIOS))
    ap.add_argument('--out', default='/tmp/film-test')
    o = ap.parse_args()
    bad = [n for n in o.names if n not in SCENARIOS]
    if bad: sys.exit(f'no such film: {bad[0]}. Pick from {", ".join(SCENARIOS)}')
    os.makedirs(o.out, exist_ok=True)
    for name in o.names or SCENARIOS:
        t = time.time()
        s, teams = scenario(name)
        dur = film(name, o.out, s, teams)
        print(f'{name}: {dur / 60:.1f} min of film, {os.path.getsize(os.path.join(o.out, name + ".mp4")) / 1e6:.0f} MB, '
              f'made in {time.time() - t:.0f} s', flush=True)
