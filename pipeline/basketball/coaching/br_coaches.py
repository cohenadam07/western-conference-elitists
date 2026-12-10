"""
br_coaches.py — every NBA (and BAA/ABA) coach Basketball-Reference lists, with his records,
assistant stints, awards and bio, cached as raw HTML and parsed with the standard library.

    python3 br_coaches.py fetch       # the coaches index + one page per coach (441 pages, ~30 min); a saved coach page
                                      # is never read again, so this only adds pages
    python3 br_coaches.py refresh     # every coach page read again, all or nothing (page_refresh.py), then teams + parse
    python3 br_coaches.py refresh --active   # the same for coaches of this season or last, and anyone new (~5 min)
    python3 br_coaches.py teams       # team-season pages for every season two or more men coached
    python3 br_coaches.py parse       # cache -> out/bcs/br_coaches.json (no network)

Politeness as br_fetch.py: one request every 3.5 seconds, a browser user agent, back-off on
429/5xx. Every page is cached under cache_br/coaches/ and never re-fetched, except the index
and the current season's team pages, which are re-pulled when older than a day.

What a coach page gives (table id "coach-stats", one row per season per team):
  season, age, team_id, lg_id, role ("Assistant Coach" rows carry no record), g, wins,
  losses, win_loss_pct, rank_team (finish), g_playoffs, wins_playoffs, losses_playoffs,
  coach_remarks. Basketball-Reference warns that assistant records "might not be complete".
Plus "coach-awards" (Coach of the Year, Coach of the Month) and the header's bio: born,
college, whether he has a player page (played in the league) and his high school.
"""
import json
import os
import random
import re
import sys
import time
from html.parser import HTMLParser

HERE = os.path.dirname(os.path.abspath(__file__))
BR = "https://www.basketball-reference.com"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120 Safari/537.36")
CACHE = os.environ.get("BCS_BR_CACHE") or os.path.expanduser("~/Basketball-Savant/cache_br/coaches")
OUT = os.environ.get("BCS_OUT") or os.path.expanduser("~/Basketball-Savant/out/bcs")
DELAY = 3.5
RETRIES = 5
_last = [0.0]

try:
    import certifi
    os.environ.setdefault("SSL_CERT_FILE", certifi.where())
except ImportError:
    pass


def _get(url):
    import urllib.request
    import urllib.error
    last = None
    for attempt in range(RETRIES):
        wait = DELAY + random.uniform(0, 0.8) - (time.time() - _last[0])
        if wait > 0:
            time.sleep(wait)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"})
            with urllib.request.urlopen(req, timeout=45) as r:
                _last[0] = time.time()
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            _last[0] = time.time()
            last = f"HTTP {e.code}"
            if e.code == 404:
                return None
            time.sleep(60 if e.code == 429 else DELAY * (attempt + 2))
        except Exception as e:  # noqa
            _last[0] = time.time()
            last = repr(e)[:120]
            time.sleep(DELAY * (attempt + 2))
    raise RuntimeError(f"BR fetch failed {url}: {last}")


class Held(RuntimeError):
    """Basketball-Reference has refused us (gm/fetch.py's hold file): nothing is asked until the hold ends."""


def page(path, name, max_age_days=None):
    """Cached HTML for a Basketball-Reference path."""
    os.makedirs(CACHE, exist_ok=True)
    p = os.path.join(CACHE, name)
    if os.path.exists(p) and (max_age_days is None or (time.time() - os.path.getmtime(p)) < 86400 * max_age_days):
        return open(p, encoding="utf-8").read()
    held = _gm_fetch().br_hold()
    if held:                                      # the hold GM Savant's and the Contract tab's fetches write and read
        raise Held(f"Basketball-Reference is held ({held}): {path} not fetched")
    html = _get(BR + path)
    if html is None:
        return None
    open(p, "w", encoding="utf-8").write(html)
    return html


# ------------------------------------------------------------------ parsing
class _Table(HTMLParser):
    """Rows of one table (by id) as dicts keyed by data-stat, with the first href in each cell."""

    def __init__(self, table_id):
        super().__init__(convert_charrefs=True)
        self.table_id, self.in_table, self.depth = table_id, False, 0
        self.rows, self._row, self._stat, self._buf, self._href, self._cls = [], None, None, [], None, ""

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "table":
            if a.get("id") == self.table_id:
                self.in_table, self.depth = True, 1
            elif self.in_table:
                self.depth += 1
            return
        if not self.in_table:
            return
        if tag == "tr":
            self._cls = a.get("class", "") or ""
            self._row = {"_class": self._cls}
        elif tag in ("td", "th") and self._row is not None:
            self._stat, self._buf, self._href = a.get("data-stat"), [], None
        elif tag == "a" and self._stat is not None and self._href is None:
            self._href = a.get("href")

    def handle_data(self, data):
        if self._stat is not None:
            self._buf.append(data)

    def handle_endtag(self, tag):
        if tag == "table" and self.in_table:
            self.depth -= 1
            if self.depth == 0:
                self.in_table = False
            return
        if not self.in_table:
            return
        if tag in ("td", "th") and self._row is not None and self._stat is not None:
            self._row[self._stat] = "".join(self._buf).strip()
            if self._href:
                self._row[self._stat + "_href"] = self._href
            self._stat = None
        elif tag == "tr" and self._row is not None:
            if len(self._row) > 1:
                self.rows.append(self._row)
            self._row = None


def table(html, table_id):
    p = _Table(table_id)
    p.feed(html.replace("<!--", "").replace("-->", ""))
    return p.rows


def _int(x):
    try:
        return int(str(x).replace(",", ""))
    except (TypeError, ValueError):
        return None


def _f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def parse_index(html):
    out = []
    for r in table(html, "coaches"):
        href = r.get("coach_href")
        if not href or "thead" in r["_class"]:
            continue
        out.append(dict(slug=href.split("/")[-1].replace(".html", ""), name=r["coach"].rstrip("*").strip(), hof="*" in r["coach"],
                        first=_int(r.get("season_min")), last=_int(r.get("season_max")),
                        born=r.get("birth_date") or None, college=r.get("college") or None))
    return out


def season_of(text):
    """'2001-02' -> '2001-02'; '1949-50' stays; summary rows ('2 seasons', 'Career') -> None."""
    return text if re.match(r"^\d{4}-\d{2}$", text or "") else None


MONTHS = {m: i + 1 for i, m in enumerate("January February March April May June July August September October November December".split())}


def _iso(text):
    m = re.match(r"([A-Z][a-z]+) (\d{1,2}), (\d{4})", text or "")
    return f"{int(m.group(3)):04d}-{MONTHS.get(m.group(1), 0):02d}-{int(m.group(2)):02d}" if m and m.group(1) in MONTHS else None


def bio_fields(block):
    """{label: text} for each "<p><strong>Label:</strong> text</p>" of a page's bio block, entities
    decoded. One paragraph is one field, so a field ends where its paragraph does.

    Until Dec 2026 each field was cut out of the block's flattened text up to the next label the regex
    knew, which missed "Relatives" (capitalised), "High Schools" (plural) and the "More coach info"
    button's script: 14 birthplaces ended in "More coach info // see sr.menus.js...", 38 colleges and
    high schools in "Relatives : Son&nbsp;...", and two birthplaces ran into the high schools (B03)."""
    import html as H

    def clean(x):
        return re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", " ", x))).strip()
    out = {}
    for para in re.findall(r"<p\b[^>]*>(.*?)</p>", block, re.S):
        m = re.match(r"\s*<strong>(.*?)</strong>(.*)$", para, re.S)
        if not m:
            continue
        label = clean(m.group(1)).rstrip(":").strip()
        val = clean(m.group(2)).lstrip(":").strip()
        if label and val:
            out.setdefault(label, val)
    return out


def parse_coach(html, slug):
    rows, awards = [], []
    for r in table(html, "coach-stats"):
        s = season_of(r.get("season"))
        if not s or "thead" in r["_class"]:
            continue
        team = r.get("team_id")
        role = r.get("role") or ("Head Coach" if _int(r.get("g")) is not None else "")
        rows.append(dict(season=s, age=_int(r.get("age")), team=team, lg=r.get("lg_id"), role=role,
                         g=_int(r.get("g")), w=_int(r.get("wins")), l=_int(r.get("losses")),
                         finish=r.get("rank_team") or None,
                         pg=_int(r.get("g_playoffs")), pw=_int(r.get("wins_playoffs")), pl=_int(r.get("losses_playoffs")),
                         remarks=r.get("coach_remarks") or None,
                         team_href=r.get("team_id_href")))
    for r in table(html, "coach-awards"):
        s = season_of(r.get("season"))
        if s and r.get("award_id"):
            awards.append([s, r.get("lg_id"), r["award_id"]])
    voting = []
    for r in table(html, "coach-of-the-year-voting"):
        s = season_of(r.get("season"))
        if s:
            voting.append([s, r.get("lg_id"), _int(r.get("rank")), _f(r.get("votes_first")), _f(r.get("points_won")), _f(r.get("points_max")), _f(r.get("award_share"))])
    # the header bio: the <div id="meta"> block, which ends at BR's own "div#meta" marker
    h = re.sub(r"<!--.*?-->", " ", html, flags=re.S)          # comments dropped whole (the bio is not inside one)
    i = h.find('<div id="meta"')
    j = h.find('<div class="adblock', i + 10) if i >= 0 else -1
    block = h[i:j] if i >= 0 and j > i else ""
    block = re.sub(r"<(script|button|style)\b.*?</\1>", " ", block, flags=re.S)   # BR's "More coach info" menu code
    txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", block))
    f = bio_fields(block)
    meta = {}
    mm = re.search(r'data-birth="(\d{4}-\d{2}-\d{2})"', block)
    meta["born"] = mm.group(1) if mm else None
    mm = re.match(r"\w+ \d+, \d{4}\s+in\s+(.+)$", f.get("Born") or "")
    meta["birthplace"] = mm.group(1).strip(" .") if mm else None
    mm = re.search(r'data-death="(\d{4}-\d{2}-\d{2})"', block)
    meta["died"] = mm.group(1) if mm else None
    meta["college"] = f.get("College") or f.get("Colleges") or None
    meta["high_school"] = f.get("High School") or f.get("High Schools") or None
    mm = re.search(r'As Player:.{0,400}?href="(/players/[a-z]/[a-z0-9]+\.html)"', block, re.S)
    if not mm:
        mm = re.search(r'href="(/players/[a-z]/[a-z0-9]+\.html)"[^>]*>\s*Full Record', block)
    meta["player_href"] = mm.group(1) if mm else None
    meta["played"] = "As Player:" in txt
    mm = re.search(r"As Player:\s*(\d+) G, ([\d.]+) PPG", txt)
    meta["player_games"] = _int(mm.group(1)) if mm else None
    meta["hof"] = "Hall of Fame: Inducted as Coach" in txt
    mm = re.search(r'<h1[^>]*>\s*<span>([^<]+)</span>', h) or re.search(r"<h1[^>]*>([^<]+)</h1>", h)
    meta["name"] = mm.group(1).strip().rstrip("*").strip() if mm else None
    # transactions: "November 8, 1979: Appointed Interim Head Coach by the Detroit Pistons."
    trans = []
    hh = html.replace("<!--", "").replace("-->", "")
    t0 = hh.find('id="div_coach-transactions"')
    if t0 >= 0:
        t1 = hh.find("</div>", t0 + 30)
        ttxt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", hh[t0:t1 if t1 > t0 else t0 + 20000]))
        for m2 in re.finditer(r"([A-Z][a-z]+ \d{1,2}, \d{4})\s*:\s*(.+?)(?=(?:[A-Z][a-z]+ \d{1,2}, \d{4}\s*:)|$)", ttxt):
            trans.append([_iso(m2.group(1)), re.sub(r"\s+\.", ".", m2.group(2)).strip()])
    meta["transactions"] = trans
    meta["voting"] = voting
    return dict(slug=slug, rows=rows, awards=awards, **meta)


def parse_team_season(html):
    """The 'Coach:' line of a team season page: [(name, slug, w, l)] in order."""
    h = html.replace("<!--", "").replace("-->", "")
    m = re.search(r"<strong>\s*Coach(?:es)?:\s*</strong>(.*?)</p>", h, re.S)
    if not m:
        return []
    out = []
    for name, slug, rec in re.findall(r'<a href="/coaches/([a-z0-9]+)\.html">([^<]+)</a>\s*\((\d+)-(\d+)\)', m.group(1)) and \
            [(x[1], x[0], (x[2], x[3])) for x in re.findall(r'<a href="/coaches/([a-z0-9]+)\.html">([^<]+)</a>\s*\((\d+)-(\d+)\)', m.group(1))]:
        out.append(dict(name=name, slug=slug, w=int(rec[0]), l=int(rec[1])))
    return out


# ------------------------------------------------------------------ commands
def _get_once(url):
    """One polite request, no retries: (status, text). A 403 or 429 writes the Basketball-Reference hold that GM Savant's
    and the Contract tab's fetches read (gm/fetch.py), and the refresh stops there: a site that refuses us is a site we
    stop asking. (_get's retries are left as they were for the fetch and teams commands.)"""
    import urllib.request
    import urllib.error
    wait = DELAY + random.uniform(0, 0.8) - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"})
        with urllib.request.urlopen(req, timeout=45) as r:
            _last[0] = time.time()
            body = r.read().decode("utf-8", "replace")
            return r.status, body if r.status == 200 else None
    except urllib.error.HTTPError as e:
        _last[0] = time.time()
        if e.code in (403, 429) and "basketball-reference.com" in url:
            _gm_fetch().hold_br(e.code, url)
        return e.code, None
    except Exception:  # noqa: BLE001 - a network error is a result
        _last[0] = time.time()
        return -1, None


def _gm_fetch():
    sys.path.insert(0, os.path.join(HERE, "..", "gm"))
    import fetch
    return fetch


def refresh(active=False, min_bytes=5000, log=print):
    """Read the coaches index and the coach pages again into a fresh folder; swap them in only if every one came back
    and reads as well as the saved one (page_refresh.py: B83, the December 2026 coaching changes never arrived).
    active: only coaches of this season or last, and anyone the saved index did not have."""
    sys.path.insert(0, os.path.join(HERE, ".."))
    import page_refresh as PR
    G = _gm_fetch()
    if G.br_hold():
        log(f"Basketball-Reference is held ({G.br_hold()}): nothing fetched")
        return PR.REFUSED
    saved = lambda n: open(os.path.join(CACHE, n), encoding="utf-8").read() if os.path.exists(os.path.join(CACHE, n)) else None
    old_idx = parse_index(saved("index.html")) if saved("index.html") else []
    now = PR.season_end_year()
    fresh = PR.fresh_dir(CACHE)
    problems, names, held = [], [], False
    c, html = _get_once(BR + "/coaches/")
    why = PR.page_problem(html, min_bytes)
    if why:
        problems.append(f"the index: {why} (HTTP {c})")
        held = c in (403, 429)
    else:
        new_idx = parse_index(html)
        gone = PR.lost([x["slug"] for x in old_idx], [x["slug"] for x in new_idx])
        if gone:                                  # a broken index: nothing to compare the pages with, so none is asked for
            problems.append(f"the index lost {len(gone)} coach(es): {', '.join(gone[:8])}")
        open(os.path.join(fresh, "index.html"), "w", encoding="utf-8").write(html)
        names.append("index.html")
        known = {x["slug"] for x in old_idx}
        want = [] if gone else [x for x in new_idx if not active or (x["last"] or 0) >= now - 1 or x["slug"] not in known]
        for i, x in enumerate(want, 1):
            if held or G.br_hold() is not None or len(problems) >= PR.STOP_AFTER:
                held = held or G.br_hold() is not None
                problems.append("stopped early: nothing will be replaced, so no more pages are asked for")
                break
            n = x["slug"] + ".html"
            c, html = _get_once(f"{BR}/coaches/{n}")
            if c == 404 and saved(n) is None:
                continue                                  # a page the index links that the site does not have, as fetch_all
            why = PR.page_problem(html, min_bytes)
            if why:
                problems.append(f"{x['slug']}: {why} (HTTP {c})")
                held = c in (403, 429)
                continue
            before = parse_coach(saved(n), x["slug"]) if saved(n) else None
            after = parse_coach(html, x["slug"])
            if before and len(after["rows"]) < len(before["rows"]):
                problems.append(f"{x['slug']}: {len(after['rows'])} rows, the saved page had {len(before['rows'])}")
                continue
            open(os.path.join(fresh, n), "w", encoding="utf-8").write(html)
            names.append(n)
            if i % 50 == 0:
                log(f"  {i}/{len(want)} coach pages")
    rc = PR.report("coach pages", problems, len(names), held)
    if rc != PR.OK:
        return rc
    PR.swap_in(CACHE, fresh, names)
    return PR.OK


def fetch_all(log=print):
    idx = parse_index(page("/coaches/", "index.html", max_age_days=1))
    log(f"{len(idx)} coaches in the index")
    for i, c in enumerate(idx, 1):
        if not os.path.exists(os.path.join(CACHE, c["slug"] + ".html")):
            page(f"/coaches/{c['slug']}.html", c["slug"] + ".html")
            if i % 25 == 0:
                log(f"  {i}/{len(idx)} coach pages")
    log("coach pages cached")


def multi_coach_seasons(coaches, first_year=1997):
    """{(team abbr, end year)} where two or more men were head coach, 1996-97 on."""
    by = {}
    for c in coaches:
        for r in c["rows"]:
            if r["role"] != "Head Coach" or r["lg"] != "NBA" or r["g"] is None:
                continue
            y = int(r["season"][:4]) + 1
            if y >= first_year:
                by.setdefault((r["team"], y), set()).add(c["slug"])
    return sorted(k for k, v in by.items() if len(v) > 1)


def fetch_teams(coaches, log=print):
    keys = multi_coach_seasons(coaches)
    log(f"{len(keys)} team-seasons with more than one head coach")
    for team, y in keys:
        page(f"/teams/{team}/{y}.html", f"team_{team}_{y}.html")
    log("team pages cached")


def refresh_teams(coaches, min_bytes=5000, log=print):
    """The season in progress's team pages with more than one head coach (their 'Coach:' line orders the men), read
    again into a fresh folder and swapped in all or nothing, under the same rules as refresh (B83)."""
    sys.path.insert(0, os.path.join(HERE, ".."))
    import page_refresh as PR
    G = _gm_fetch()
    if G.br_hold():
        log(f"Basketball-Reference is held ({G.br_hold()}): no team page fetched")
        return PR.REFUSED
    now = PR.season_end_year()
    keys = [(t, y) for t, y in multi_coach_seasons(coaches) if y >= now]
    fresh = PR.fresh_dir(CACHE)
    problems, names, held = [], [], False
    for team, y in keys:
        if held or G.br_hold() is not None or len(problems) >= PR.STOP_AFTER:
            held = held or G.br_hold() is not None
            problems.append("stopped early: nothing will be replaced, so no more pages are asked for")
            break
        n = f"team_{team}_{y}.html"
        c, html = _get_once(f"{BR}/teams/{team}/{y}.html")
        why = PR.page_problem(html, min_bytes)
        if why:
            problems.append(f"{team} {y}: {why} (HTTP {c})")
            held = c in (403, 429)
            continue
        p = os.path.join(CACHE, n)
        before = parse_team_season(open(p, encoding="utf-8").read()) if os.path.exists(p) else []
        if len(parse_team_season(html)) < len(before):
            problems.append(f"{team} {y}: {len(parse_team_season(html))} coaches on the page, the saved one had {len(before)}")
            continue
        open(os.path.join(fresh, n), "w", encoding="utf-8").write(html)
        names.append(n)
    rc = PR.report(f"team pages of {now - 1}-{str(now)[2:]}", problems, len(names), held)
    if rc != PR.OK:
        return rc
    PR.swap_in(CACHE, fresh, names)
    return PR.OK


def parse_all(log=print):
    idx = parse_index(open(os.path.join(CACHE, "index.html"), encoding="utf-8").read())
    coaches = []
    for c in idx:
        p = os.path.join(CACHE, c["slug"] + ".html")
        if not os.path.exists(p):
            continue
        d = parse_coach(open(p, encoding="utf-8").read(), c["slug"])
        d["index"] = c
        coaches.append(d)
    teams = {}
    for f in os.listdir(CACHE):
        m = re.match(r"team_([A-Z]{3})_(\d{4})\.html$", f)
        if m:
            teams[f"{m.group(1)}-{m.group(2)}"] = parse_team_season(open(os.path.join(CACHE, f), encoding="utf-8").read())
    os.makedirs(OUT, exist_ok=True)
    json.dump(dict(coaches=coaches, team_orders=teams), open(os.path.join(OUT, "br_coaches.json"), "w"))
    log(f"parsed {len(coaches)} coaches, {len(teams)} team-season coach orders -> {OUT}/br_coaches.json")
    return coaches


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "parse"
    if cmd == "refresh":
        sys.path.insert(0, os.path.join(HERE, ".."))
        import page_refresh as PR
        try:
            with PR.br_lock("br_coaches refresh"):    # never beside the GM pull or the Contract tab's refresh
                rc = refresh(active="--active" in sys.argv) or refresh_teams(parse_all())
        except PR.Locked as e:
            print(f"another Basketball-Reference job is running ({e}): nothing fetched")
            sys.exit(PR.REFUSED)
        if rc:
            sys.exit(rc)
        parse_all()
    elif cmd in ("fetch", "teams"):
        try:
            if cmd == "fetch":
                fetch_all()
            fetch_teams(parse_all())
        except Held as e:
            print(e)
            sys.exit(3)                               # page_refresh.REFUSED
        parse_all()
    else:
        parse_all()
