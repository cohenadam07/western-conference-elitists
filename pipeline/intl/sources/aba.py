"""aba.py: the ABA League (Adriatic) adapter. Registered, not published.

The league has no data service we may use. It has public pages, one per game, and its robots.txt (read
Dec 29 2026) opens those pages to automated readers at one request every two seconds. It closes the files
behind the shooting chart (/live-match/rezultati-1718/), so THERE ARE NO SHOT LOCATIONS HERE: a season never
gets shot zones, shot charts or shot making from this source unless the league says yes. `allowed()` refuses
every closed path, and `check_robots()` reads the live rules before a pull and stops if ours were closed.

  /calendar/{sez}/1/               every game of a season: number, date, score, round
  /match/{game}/{sez}/1/Overview   one game: box score, starters, substitutions, play-by-play
  /team/{team}/{sez}/1/roster      one club's players: position, height, birthdate, nationality
  /player/{player}/{sez}/1/x/      one man, only when a box score has him and no roster does

`sez` is the start year less 2000 (25 = 2025-26). Box scores run from 2001-02, play-by-play from 2017-18.
A game number restarts every season. Player and team ids are the league's own and hold across seasons.

The pages are web pages, so every read is checked against what was asked for: the page names its own game,
season and league, and a page for anything else is refused. The play-by-play is printed newest first.

Raw files (private, never in git): INTL_RAW/ABA/<sez>/calendar.html.gz and g/<game>.html.gz.
"""
import datetime as dt
import gzip
import html
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
import urllib.robotparser
import zoneinfo

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from intl import net as http  # noqa: E402

BASE = "https://www.aba-liga.com"
LEA = 1
HOME_TZ = zoneinfo.ZoneInfo("Europe/Ljubljana")     # the calendar's clock, summer and winter
UA = "Mozilla/5.0 (compatible; stats-reader/1.0)"    # generic on purpose: no name, site or email goes to the league
DELAY = 2.5                    # seconds between requests; the site asks for 2
CLOSED = ("/cms_pfe/", "/lockerroom/", "/webmail/", "/newsletter/", "/live-match/", "/stats/", "/delivery",
          "/_genius", "/cache/")
OPEN = re.compile(r"^/(calendar/\d+/1/|match/\d+/\d+/1/Overview|team/\d+/\d+/1/roster|player/\d+/\d+/1/x/)$")
_lk = threading.Lock()
_last = [0.0]


# ---------- the polite door ----------

def allowed(path):
    """Only the four kinds of page this adapter reads, and never a path the league has closed."""
    return bool(OPEN.match(path)) and not path.startswith(CLOSED)


def fetch(path, tries=4):
    """The page's text, one request at a time and DELAY apart. None for a 404."""
    if not allowed(path):
        raise ValueError(f"not a page this adapter may read: {path}")
    last = None
    for i in range(tries):
        with _lk:
            time.sleep(max(0.0, _last[0] + DELAY - time.monotonic()))
            try:
                req = urllib.request.Request(BASE + path, headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
                with urllib.request.urlopen(req, timeout=60, context=http._CTX) as r:
                    body = r.read()
                    if r.headers.get("Content-Encoding") == "gzip":
                        body = gzip.decompress(body)
                    return body.decode("utf-8", "replace")
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    return None
                if e.code in (401, 403):         # a refusal is an answer: stop, never try another way in
                    raise RuntimeError(f"the league's site refused {path} ({e.code})") from e
                last = e
                wait = e.headers.get("Retry-After") if e.code in (429, 503) else None
                pause = float(wait) if wait and wait.isdigit() else 30.0 * (i + 1)
            except OSError as e:
                last, pause = e, 10.0 * (i + 1)
            finally:
                _last[0] = time.monotonic()
        time.sleep(pause)
    raise RuntimeError(f"gave up on {path}: {last}")


def robots_ok(text, agent="stats-reader"):
    """True when these robots.txt rules leave our pages open at our pace."""
    rp = urllib.robotparser.RobotFileParser()
    rp.parse(text.splitlines())
    delay = rp.crawl_delay(agent)
    pages = ("/calendar/25/1/", "/match/1/25/1/Overview", "/team/1/25/1/roster", "/player/1/25/1/x/")
    return (all(rp.can_fetch(agent, BASE + p) for p in pages)
            and (delay is None or float(delay) <= DELAY))


def check_robots():
    """Read the live rules before a pull. A changed rule stops the pull; it is never worked around."""
    req = urllib.request.Request(BASE + "/robots.txt", headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30, context=http._CTX) as r:
        text = r.read().decode("utf-8", "replace")
    _last[0] = time.monotonic()
    if not robots_ok(text):
        raise RuntimeError("the ABA League's robots.txt no longer opens these pages at this pace: stop and ask")


def _cached(rel, path, good, refresh=False):
    full = os.path.join(http.ROOT, rel)
    if not refresh and os.path.exists(full):
        with gzip.open(full, "rt", encoding="utf-8") as f:
            return f.read()
    text = fetch(path)
    if text is None:
        return None
    if not good(text):
        raise RuntimeError(f"{path} answered with a page for something else")
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with gzip.open(full + ".tmp", "wt", encoding="utf-8") as f:
        f.write(text)
    os.replace(full + ".tmp", full)
    return text


def _read(rel):
    full = os.path.join(http.ROOT, rel)
    if not os.path.exists(full):
        return None
    with gzip.open(full, "rt", encoding="utf-8") as f:
        return f.read()


# ---------- small readers ----------

def _txt(x):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", x or ""))).strip()


def _cells(row):
    return re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, re.S)


def _rows(block):
    return re.findall(r"<tr[^>]*>(.*?)</tr>", block, re.S)


def _hidden(page, key):
    m = re.search(r'<input type="hidden" value="([^"]*)" id="match_data_' + key + '"', page)
    return html.unescape(m.group(1)).strip() if m else None


def is_game(page, sez, gc):
    return (_hidden(page, "id"), _hidden(page, "sez"), _hidden(page, "lea")) == (str(gc), str(int(sez)), str(LEA))


def _num(s):
    s = (s or "").strip()
    return float(s) if re.fullmatch(r"-?\d+(\.\d+)?", s) else 0.0


def _secs(s):
    m = re.fullmatch(r"\s*(\d+):(\d\d)\s*", s or "")
    return int(m.group(1)) * 60 + int(m.group(2)) if m else None


# ---------- discovery ----------

def season_codes(comp, year, refresh=False):
    return [str(year - 2000)] if year >= 2001 else []


def games(comp, code, refresh=False):
    page = _cached(f"ABA/{code}/calendar.html.gz", f"/calendar/{code}/{LEA}/",
                   lambda t: f"/{code}/{LEA}/" in t, refresh)
    return parse_calendar(page or "", code)


PHASES = (("Round", "RS"), ("Preliminary Playoffs", "PO"), ("Quarter-final", "QF"), ("Quarterfinal", "QF"),
          ("Semi-final", "SF"), ("Semifinal", "SF"), ("Final", "F"), ("Play-in", "PI"), ("Play-out", "PT"),
          ("Top8", "TS"), ("Top 8", "TS"), ("Top 16", "TS"), ("Top16", "TS"), ("Relegation", "PT"), ("Promotion", "PT"))


def _phase(head):
    """The stage a calendar heading names. The spelling moves ("Semifinal" to 2022-23, "Semi-finals" since), and a
    playoff game read as the regular season would go unseen, so a heading not in the list stops the reader."""
    for k, v in PHASES:
        if (head or "").lower().startswith(k.lower()):
            return v
    raise ValueError(f"aba: the calendar has a stage this reader doesn't know: {head!r}")


def parse_calendar(page, code):
    """One row per game. A game counts as played only with a real score."""
    out, seen, head = [], set(), ""
    link = re.compile(r"/match/(\d+)/" + re.escape(str(int(code))) + f"/{LEA}/")
    for m in re.finditer(r'aria-controls="#collapse_\d+">(.*?)<i |<tr[^>]*>(.*?)</tr>', page, re.S):
        if m.group(1) is not None:
            head = _txt(m.group(1))
            continue
        hit = link.search(m.group(2))
        if not hit or hit.group(1) in seen:
            continue
        seen.add(hit.group(1))
        cells = [_txt(c) for c in _cells(m.group(2))]
        score = next((s for s in (re.fullmatch(r"(\d+) ?: ?(\d+)", c) for c in cells) if s), None)
        date = next((d for d in (re.search(r"(\d\d)\.(\d\d)\.(\d{4})", c) for c in cells) if d), None)
        pts = (int(score.group(1)), int(score.group(2))) if score else (0, 0)
        at = next((t for t in (re.search(r"\b(\d\d):(\d\d) CES?T", c) for c in cells) if t), None)
        when = dt.datetime(*map(int, reversed(date.groups())), *map(int, at.groups()), tzinfo=HOME_TZ) if date and at else None
        out.append({"gameCode": int(hit.group(1)), "played": pts[0] != pts[1] and min(pts) > 0, "score": pts,
                    "date": "-".join(reversed(date.groups())) if date else "", "round": head,
                    "utcDate": when.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if when else None, "phase": _phase(head)})
    return sorted(out, key=lambda r: r["gameCode"])


def game_path(code, gc):
    return f"ABA/{code}/g/{gc}.html.gz"


def pull_game(comp, code, gc, want_pbp=True, refresh=False):
    if not refresh and http.have(game_path(code, gc)):
        return []
    _cached(game_path(code, gc), f"/match/{gc}/{int(code)}/{LEA}/Overview", lambda t: is_game(t, code, gc), refresh)
    return ["game"]


# ---------- people ----------

def listed(pos):
    """The site's 'Shooting Guard' or 'Power Forward' as the Guard, Forward or Center positions.py reads."""
    return next((k for k in ("Guard", "Forward", "Center") if k in (pos or "")), None)


def _bio(code, name, pos, ht, born, nat):
    d = re.fullmatch(r"\s*(\d\d)\.(\d\d)\.(\d{4})\s*", born or "")
    return {"code": code, "name": name, "pos": listed(pos), "ht": (re.match(r"\d+", ht or "") or [None])[0],
            "bdate": f"{d.group(3)}-{d.group(2)}-{d.group(1)}" if d and d.group(3) > "1900" else None,
            "nat": (nat or "").strip().upper() or None}


def parse_roster(page):
    i = page.find('id="team_roster_table"')
    rows = _rows(page[i:page.find("</table>", i)]) if i >= 0 else []
    if rows and [_txt(x) for x in _cells(rows[0])][2:] != ["Name", "Position", "Height", "Date of Birth", "Nationality"]:
        raise ValueError(f"the roster's columns changed: {[_txt(x) for x in _cells(rows[0])]}")
    out = []
    for r in rows:
        who = re.search(r'/player/(\d+)/', r)
        c = [_txt(x) for x in _cells(r)]
        if who and len(c) == 7:
            b = _bio(who.group(1), *c[2:])
            if b["pos"] or b["ht"] or b["bdate"] or b["nat"]:      # the head coach is listed too, with every column blank
                out.append(b)
    return out


def parse_player(page, code):
    f = {}
    for r in _rows(page):
        c = [_txt(x) for x in _cells(r)]
        if len(c) == 2 and c[0].endswith(":"):
            f.setdefault(c[0].rstrip(":"), c[1])
    h = re.search(r'<h1 class="main_title">(.*?)</h1>', page, re.S)
    return _bio(code, _txt(h.group(1)) if h else None, f.get("Position"), f.get("Height"), f.get("Date of Birth"), f.get("Nationality"))


def teams_of(code):
    """{team id: name} for every club with a cached game."""
    d = os.path.join(http.ROOT, "ABA", str(code), "g")
    out = {}
    for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if f.endswith(".gz"):
            page = _read(f"ABA/{code}/g/{f}")
            for t, k in zip(_sides(page, code), ("home", "guest")):
                out[t] = _hidden(page, k)
    return out


def people(comp, code, refresh=False, fetch_missing=False):
    """[{code, name, pos, ht, bdate, nat, team}]: every club's roster, then the men in a box score whom no roster
    lists. Reads the cache; with fetch_missing it pulls what is not there. Birthdates are private."""
    out = {}
    for t in teams_of(code):
        rel, path = f"ABA/{code}/t/{t}.html.gz", f"/team/{t}/{int(code)}/{LEA}/roster"
        page = (_cached(rel, path, lambda x, t=t: 'id="team_roster_table"' in x and f"/team/{t}/{int(code)}/{LEA}/" in x, refresh)
                if fetch_missing else _read(rel))
        for r in parse_roster(page or ""):
            out.setdefault(r["code"], dict(r, team=t))
    for eid in sorted(_box_ids(code) - set(out), key=int):
        rel, path = f"ABA/{code}/p/{eid}.html.gz", f"/player/{eid}/{int(code)}/{LEA}/x/"
        page = _cached(rel, path, lambda x: 'class="main_title"' in x) if fetch_missing else _read(rel)
        if page:
            out[eid] = dict(parse_player(page, eid), team=None)
    return list(out.values())


def _box_ids(code):
    d = os.path.join(http.ROOT, "ABA", str(code), "g")
    return {r[0] for f in (os.listdir(d) if os.path.isdir(d) else []) if f.endswith(".gz")
            for t in _boxes(_read(f"ABA/{code}/g/{f}")) for r in t}


# ---------- normalize: one game page -> the normalized game (see sources/euroleague.py) ----------

COLS = {"Min": "min", "Pts": "pts", "St": "stl", "To": "tov", "Ass": "ast", "Fv": "blk", "Ag": "blka", "Cm": "pf",
        "Rv": "fd", "+/-": "pm", "Val": "pir", "D": "dreb", "O": "oreb", "T": "reb"}


def _columns(head):
    """Column number of each stat. The made and attempted pairs repeat for twos, threes and free throws."""
    at, pairs = {}, []
    for i, h in enumerate(head):
        if h == "M":
            pairs.append(i)
        elif h in COLS:
            at.setdefault(COLS[h], i)
    if len(pairs) != 3 or len(at) != len(COLS):
        raise ValueError(f"the box score's columns changed: {head}")
    for k, i in zip(("fg2", "fg3", "ft"), pairs):
        if head[i + 1] != "A":
            raise ValueError(f"the box score's columns changed: {head}")
        at[k + "m"], at[k + "a"] = i, i + 1
    return at


def _sides(page, code):
    """The two clubs' ids, home first."""
    ids = []
    for t in re.findall(r"/team/(\d+)/" + str(int(code)) + f"/{LEA}/", page[page.find("fake_table"):]):
        if t not in ids:
            ids.append(t)
    return ids[:2]


_clubs = {}          # {season code: {three letters: club id}}


def _codes(page, code, ids):
    """The clubs' three-letter codes as the league prints them ("PAR - CZV"), which the site uses as team ids: they show
    in lists and links. Two clubs of one season with the same letters stop the build rather than become one team."""
    m = re.search(r'<h1 class="main_title">\s*([A-Z0-9]{2,4}) - ([A-Z0-9]{2,4})\s*</h1>', page)
    out = m.groups() if m else ids
    for c, i in zip(out, ids):
        if _clubs.setdefault(str(code), {}).setdefault(c, i) != i:
            raise ValueError(f"ABA {code}: clubs {_clubs[str(code)][c]} and {i} are both {c}")
    return out


def _boxes(page):
    """The two team tables of the full box score, home first: [[row, ...], [row, ...]]."""
    i = page.find('id="Boxscore"')
    found = []
    for m in re.finditer(r"<table[^>]*>(.*?)</table>", page[i:] if i >= 0 else "", re.S):
        rows = _rows(m.group(1))
        k = next((j for j, r in enumerate(rows[:3]) if {"Min", "Pts", "Val"} <= {_txt(c) for c in _cells(r)}), None)
        if k is None or "/player/" not in m.group(1):
            continue
        head = [_txt(c) for c in _cells(rows[k])]
        at = {n: j + 1 for n, j in _columns(head).items()}     # the first heading spans the number and the name
        out = []
        for r in rows[k + 1:]:
            who = re.search(r"/player/(\d+)/[^']*?'[^>]*>(.*?)</a>", r, re.S)
            if not who:
                continue
            c = [_txt(x) for x in _cells(r)]
            full = len(c) == len(head) + 1
            if not full and len(c) > 4:
                raise ValueError(f"a box score row has {len(c)} cells under {len(head)} headings")
            v = {n: (c[j] if full else "") for n, j in at.items()}
            name = _txt(who.group(2))                          # a star marks a starter
            out.append((who.group(1), name.rstrip("* ").strip(), name.endswith("*"), c[0], c[2] if len(c) > 2 else "", v))
        found.append(out)
        if len(found) == 2:
            break
    return found


KIND = {"assist": ("ast", None), "steal": ("stl", None), "block": ("blk", None), "foul on": ("fdrawn", None),
        "rebound (offensive)": ("oreb", None), "rebound (defensive)": ("dreb", None),
        "substitution (in)": ("in", None), "substitution (out)": ("out", None),
        "jumpball (won)": ("jump", None), "jumpball (lost)": ("jump", None)}
# Lines with no player. The site drops the action's name and prints only its kind, so "(outofbounds)" could be a
# turnover or a video review. Tested on 56 games of 2025-26 (Dec 29 2026) by who had the ball before and after: the
# clock violations lose the ball to the other team in 60 of 66, the rest almost never do. Those are coach's
# challenges, video reviews, held balls and free throws with more to come: nobody's turnover, nobody's rebound.
TEAM_LINE = {"offensive": "oreb", "defensive": "dreb",
             "24sec": "tov", "8sec": "tov", "5sec": "tov", "3sec": "tov", "backcourt": "tov",
             "coachTechnical": "foul_t", "benchTechnical": "foul_t", "coachDisqualifying": "foul_t",
             "coachDisruption": "foul_t", "adminTechnical": "foul_t",
             "offensivedeadball": "other", "defensivedeadball": "other", "outofbounds": "other", "heldball": "other",
             "foul": "other", "2pt": "other", "3pt": "other", "freethrow": "other", "violence": "other",
             "gameorshotclock": "other", "goalorinterference": "other", "lodgedball": "other",
             "outofboundsrebound": "other", "start period": "other", "unclearposs": "other", "other": "other"}


def _action(text):
    """'made 2 points (tip inlayup)' -> (kind, made, subtype)."""
    if text in KIND:
        return KIND[text] + (None,)
    m = re.fullmatch(r"(made|missed) ([23]) points? ?(?:\((.*)\))?", text)
    if m:
        return "fg" + m.group(2), m.group(1) == "made", (m.group(3) or "").strip() or None
    m = re.fullmatch(r"(made|missed) free throw ?(?:\((.*)\))?", text)
    if m:
        return "ft", m.group(1) == "made", (m.group(2) or "").replace(" ", "") or None
    m = re.fullmatch(r"(turnover|foul|rebound) ?(?:\((.*)\))?", text)
    if m and m.group(1) != "rebound":
        return ("tov" if m.group(1) == "turnover" else "foul"), None, m.group(2)
    return "other", None, None


def _plays(page, home, away):
    """The play-by-play in game order, the starters it names, and any line it could not read."""
    lines, starters, unknown = [], set(), {}
    tables = re.findall(r'<table[^>]*class="[^"]*play_by_play[^"]*"[^>]*>(.*?)</table>', page, re.S)
    for block in tables:
        part = []
        for r in _rows(block[block.find("<tbody"):]):
            c = _cells(r)
            if len(c) == 3:
                part.append(c)
        lines.append(list(reversed(part)))      # printed newest first
    plays, period, score, ended = [], 1, (0, 0), False
    for part in lines:
        for left, mid, right in part:
            note = _txt(mid)
            side = left if _txt(left) else right if _txt(right) else ""
            if "in starting lineup" in side:
                who = re.search(r"/player/(\d+)/", side)
                if who:
                    starters.add(who.group(1))
                continue
            clock = re.search(r"\b(\d\d:\d\d)\b", note)
            p = {"i": len(plays), "n": len(plays), "period": period, "clock": _secs(clock.group(1)) if clock else None,
                 "minute": None, "team": None, "eid": None, "kind": "other", "made": None, "raw": note, "text": "",
                 "score_home": None, "score_away": None, "x": None, "y": None, "zone": None, "fb": None, "sc": None,
                 "pot": None, "in_shotfile": False, "subtype": None}
            p["score_home"], p["score_away"] = score
            low = note.lower()
            if not side:
                mark = re.fullmatch(r"(start|end) of (?:(\d+)\. quarter|ot ?(\d+))", low)
                if mark:                        # the printed number: some games have no "start of 1. quarter"
                    period = int(mark.group(2) or 4 + int(mark.group(3)))
                if mark and mark.group(1) == "start":
                    ended = False
                    p.update(period=period, kind="period_start", clock=600.0 if period <= 4 else 300.0)
                elif mark:
                    p.update(period=period, kind="period_end", clock=0.0)
                    ended = True
                elif low == "game finished":
                    p.update(kind="game_end", clock=0.0)
                elif low.startswith("timeout"):
                    p["kind"] = "tv_timeout" if "official" in low else "timeout"
                elif low == "jumpball":
                    p["kind"] = "jump"
                elif low == "game started" or re.fullmatch(r"\d\d:\d\d", low) or not low:
                    continue
                else:
                    unknown[note] = unknown.get(note, 0) + 1
                plays.append(p)
                continue
            p["team"] = home if side is left else away
            if ended and p["clock"] == (600.0 if period < 4 else 300.0):
                p["period"] = period + 1        # a change made in the break is printed before the next "start of"
            who = re.search(r"/player/(\d+)/[^']*?'[^>]*>.*?</a>(.*)", side, re.S)
            if who:
                p["eid"], text = who.group(1), _txt(who.group(2)).lstrip(". ").strip()
                p["kind"], p["made"], p["subtype"] = _action(text)
                if p["kind"] == "in" and p["period"] == 1 and p["clock"] == 600.0 and p["eid"] in starters:
                    continue                    # some 2017-18 games also log the starters coming in at the tip
            else:
                text = _txt(side)
                p["subtype"] = text.strip("() ")
                p["kind"] = TEAM_LINE.get(p["subtype"], "other")
            p["raw"] = p["text"] = text
            if p["made"]:      # added up from the shots: the printed score can slip (2025-26 game 79 loses a point)
                v = 1 if p["kind"] == "ft" else int(p["kind"][2])
                score = (score[0] + v, score[1]) if p["team"] == home else (score[0], score[1] + v)
                p["score_home"], p["score_away"] = score
            if p["kind"] == "other" and (p["eid"] or p["subtype"] not in TEAM_LINE):
                unknown[text] = unknown.get(text, 0) + 1
            plays.append(p)
    for i, p in enumerate(plays):
        p["i"] = p["n"] = i
    return plays, starters, unknown


def round_of(head):
    """"ROUND 13" -> 13, as the other leagues have it; a later stage keeps its words ("Top8 - R3" is not round 3)."""
    m = re.fullmatch(r"\s*ROUND (\d+)\s*", head or "", re.I)
    return int(m.group(1)) if m else head or None


def normalize(comp, code, gc, game_row, league, season_label):
    """The normalized game, or None when the page is missing or has no box score."""
    page = _read(game_path(code, gc))
    if not page or not is_game(page, code, gc):
        return None
    boxes = _boxes(page)
    if len(boxes) != 2 or not boxes[0] or not boxes[1]:
        return None
    home, away = _codes(page, code, _sides(page, code))
    names = {home: _hidden(page, "home"), away: _hidden(page, "guest")}
    plays, starters, unknown = _plays(page, home, away)
    players = []
    for tm, rows in zip((home, away), boxes):
        for eid, name, star, jersey, mins, v in rows:
            secs = _secs(mins) or 0
            s = {k: _num(x) for k, x in v.items() if k != "min"}
            did = any(s[k] for k in ("pts", "fg2a", "fg3a", "fta", "reb", "ast", "stl", "tov", "blk", "blka", "fd"))
            players.append({
                "eid": eid, "name": name, "team": tm, "starter": eid in starters if starters else star, "dnp": secs <= 0,
                "no_minutes": secs <= 0 and did, "jersey": jersey, "min": secs / 60.0, "pts": s["pts"],
                "fgm": s["fg2m"] + s["fg3m"], "fga": s["fg2a"] + s["fg3a"], "fg3m": s["fg3m"], "fg3a": s["fg3a"],
                "ftm": s["ftm"], "fta": s["fta"], "oreb": s["oreb"], "dreb": s["dreb"], "reb": s["reb"], "ast": s["ast"],
                "tov": s["tov"], "stl": s["stl"], "blk": s["blk"], "blka": s["blka"], "pf": s["pf"], "fd": s["fd"],
                "pm": s["pm"], "pir": s["pir"]})
    team_box = {t: {k: float(sum(1 for p in plays if p["team"] == t and not p["eid"] and p["kind"] == k))
                    for k in ("oreb", "dreb", "tov")} for t in (home, away)}
    pts = game_row["score"]
    for t, want in zip((home, away), pts):          # the calendar and the box must agree, or the game is left out
        got = sum(p["pts"] for p in players if p["team"] == t)
        if got != want:
            print(f"ABA {code} game {gc}: {names[t]} has {want} on the calendar and {got:.0f} in the box score; "
                  "the game is left out", file=sys.stderr)
            return None
    ends = (plays[-1]["score_home"], plays[-1]["score_away"]) if plays else pts
    if tuple(ends) != tuple(pts):                   # the plays miss a basket: the official box counts, the plays do not
        print(f"ABA {code} game {gc}: {pts[0]}-{pts[1]} on the calendar and in the box score, {ends[0]}-{ends[1]} in the "
              "play-by-play; the game keeps its box score only", file=sys.stderr)
        plays = []
    teams = {t: {"id": t, "abbr": t, "name": names[t], "short": names[t], "side": side, "score": sc}
             for t, side, sc in ((home, "home", pts[0]), (away, "away", pts[1]))}
    return {"gid": f"ABA{code}_{gc}", "id_remaps": {}, "league": league, "season": season_label, "source_season": code,
            "comp": comp, "gamecode": gc, "date": game_row["date"], "home": home, "away": away, "teams": teams,
            "meta": {"neutral": False, "phase": game_row["phase"], "phase_name": game_row["round"],
                     "round": round_of(game_row["round"]), "group": "", "venue": None, "attendance": None},
            "team_box": team_box, "players": players, "plays": plays, "shot_rows": 0, "unknown_kinds": unknown,
            "source": "aba"}


if __name__ == "__main__":      # python3 pipeline/intl/sources/aba.py [people] 2025 [2024 ...]: pull whole seasons
    check_robots()
    only_people = sys.argv[1] == "people"
    for y in map(int, sys.argv[2:] if only_people else sys.argv[1:]):
        for cd in season_codes("ABA", y):
            todo = [g for g in games("ABA", cd, refresh=True) if g["played"]]
            print(y, len(todo), "played", flush=True)
            for g in todo:
                if not only_people:
                    pull_game("ABA", cd, g["gameCode"])
            rows = people("ABA", cd, fetch_missing=True)
            print(y, len(rows), "people", sum(r["team"] is None for r in rows), "not on a roster", flush=True)
            print(y, "done", flush=True)
