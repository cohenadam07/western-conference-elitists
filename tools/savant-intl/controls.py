"""Browser walk of International Savant's in-page controls (run by tools/savant-intl/check.mjs).

On every view (player, players, team, teams, leaders, country, front) it changes every dropdown and toggle
once, then checks that the view, the player / team / country and every other setting survived, that only
the picked key (and the keys that legitimately depend on it) changed, and that Back and Forward return to
the URL and view before and after. Written Dec 2 2026 after a bug where every control sent you to the front
page: the handlers rebuilt the URL from KEEP (league, season, pool, per, adj, gt) and dropped the rest.

    python3 tools/savant-intl/controls.py [public dir]     exit 0 = pass; prints one line per change

Serves public/ itself the way Vercel does (x.json answered from x.json.gz); no network. Needs Playwright
for Python with Chrome (`pip install playwright`); exits 3 when it is missing, so the caller can say so.
"""
import gzip
import http.server
import json
import os
import sys
import threading
from urllib.parse import parse_qsl, urlsplit

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    print("playwright for python is not installed")
    sys.exit(3)

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "../../public"))
DEF = {"pool": "pos", "per": "75", "adj": "1", "gt": "0"}       # 05a-core.js DEF: defaults stay out of the URL
IDENT = ("view", "p", "team", "country")


class H(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=ROOT, **k)

    def log_message(self, *a):
        pass

    def do_GET(self):
        path = self.path.split("?", 1)[0].split("#", 1)[0]
        if path in ("/international-savant", "/intl-savant"):
            return self._file(os.path.join(ROOT, "international-savant.html"), "text/html; charset=utf-8")
        if path.endswith(".json"):
            gz = os.path.join(ROOT, path.lstrip("/") + ".gz")
            if os.path.isfile(gz):
                return self._file(gz, "application/json; charset=utf-8", gz=True)
        return super().do_GET()

    def _file(self, p, ctype, gz=False):
        b = open(p, "rb").read()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        if gz:
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)


class Server(http.server.ThreadingHTTPServer):
    request_queue_size = 128        # the default 5 resets connections when a view asks for 16 files on a busy machine


def jload(rel):
    return json.load(gzip.open(os.path.join(ROOT, "intl", rel + ".json.gz")))


def pick_views():
    """Real ids from the built files: a player who has played more than one competition in the current
    season's competition, his team, a country; every view at the current season of that competition."""
    idx = jload("index")
    lg = next(l for l in idx["leagues"] if l["seasons"] and not l.get("minors"))
    season = lg["seasons"][0]["season"]
    comps = {}
    for f in os.listdir(os.path.join(ROOT, "intl", "careers")):
        for pid, c in jload("careers/" + f[:-8]).items():
            comps[pid] = {x["league"] for x in c.get("seasons", [])}
    d = jload(f"{lg['key']}/{season}/players")
    cand = sorted((p for p in d["players"] if p.get("q")), key=lambda p: (-len(comps.get(p["id"], ())), -(p["min"] or 0)))
    p = cand[0]
    ctry = p.get("iso") or p.get("nat")
    base = f"league={lg['key']}&season={season}"
    return [
        ("player", f"?{base}&p={p['id']}"),
        ("players", f"?{base}&view=players"),
        ("team", f"?{base}&team={p['team']}"),
        ("teams", f"?{base}&view=teams"),
        ("leaders", f"?{base}&view=leaders"),
        ("country", f"?{base}&country={ctry}"),
        ("front", ""),
    ]


def state(url):
    return dict(parse_qsl(urlsplit(url).query))


def eff(st, k):
    return st.get(k, DEF.get(k))


def view_of(st):
    return "player" if st.get("p") else "team" if st.get("team") else "country" if st.get("country") else st.get("view", "front")


def settle(pg):
    pg.wait_for_load_state("networkidle")
    pg.wait_for_function("() => { const v = document.querySelector('#view'); return v && !v.textContent.includes('Loading…') }")


def controls(pg):
    """[(kind, key, index, new value)] for every enabled control in the view, one change each."""
    return pg.evaluate("""() => {
      const out = [], seen = {};
      document.querySelectorAll('#view select[data-set]').forEach((s, i) => {
        const o = [...s.options].find(o => !o.disabled && o.value !== s.value);
        if (o) out.push(['select', s.dataset.set, i, o.value]);
      });
      document.querySelectorAll('#view button[data-set]').forEach((b) => {
        const k = b.dataset.set;
        if (seen[k] || b.disabled || b.getAttribute('aria-pressed') === 'true') return;
        seen[k] = 1; out.push(['button', k, null, b.dataset.v]);
      });
      const so = document.querySelector('#view button[data-sort]');
      if (so) out.push(['sort', 'sort', null, so.dataset.sort]);
      return out;
    }""")


# keys a change may legitimately move besides its own (05e-boot.js)
def allowed(key, before):
    if key == "league":
        return {"season"} | ({"team", "ww", "view"} if before.get("team") else set())
    if key == "season":
        return {"ww"} if before.get("team") else set()
    if key in ("pleague",):
        return {"league", "season"}
    if key == "pseason":
        return {"season"}
    return set()


def main():
    srv = Server(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}/international-savant"
    fails, changes = [], 0
    with sync_playwright() as pw:
        b = pw.chromium.launch(channel="chrome")
        pg = b.new_page(viewport={"width": 1440, "height": 900})
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
        for name, q in pick_views():
            pg.goto(base + q)
            settle(pg)
            todo = controls(pg)
            if not todo:
                # the front has no controls: navigation and history still have to work
                pg.click(".tnav a[data-go='teams']")
                settle(pg)
                after = pg.url
                pg.go_back(); settle(pg)
                ok = pg.url.rstrip("?") == (base + q).rstrip("?") and pg.locator("#weeks").count() == 1
                pg.go_forward(); settle(pg)
                ok = ok and pg.url == after and view_of(state(pg.url)) == "teams"
                print(f"{'ok ' if ok else 'FAIL'} {name}: no controls; nav to teams, back, forward")
                if not ok:
                    fails.append(f"{name}: back/forward from the front")
                continue
            done = set()
            for kind, key, i, val in todo:
                if key in done:
                    continue
                done.add(key)
                pg.goto(base + q)               # every control from the view's own starting URL
                settle(pg)
                cur = controls(pg)
                hit = next((c for c in cur if c[0] == kind and c[1] == key), None)
                if hit is None:
                    print(f"skip {name}: {key} not offered after earlier changes")
                    continue
                _, _, i, val = hit
                before_url = pg.url
                before = state(before_url)
                if kind == "select":
                    pg.locator("#view select[data-set]").nth(i).select_option(val)
                elif kind == "button":
                    pg.locator(f"#view button[data-set='{key}'][data-v='{val}']").first.click()
                else:
                    pg.locator(f"#view button[data-sort='{val}']").first.click()
                settle(pg)
                changes += 1
                after_url = pg.url
                after = state(after_url)
                bad = []
                own = {"pleague": "league", "pseason": "season"}.get(key, key)
                if kind != "sort" and eff(after, own) != val:
                    bad.append(f"{own} is {eff(after, own)!r}, picked {val!r}")
                if kind == "sort" and after.get("sort") == before.get("sort"):
                    bad.append("sort did not change")
                free = allowed(key, before) | {own}
                for k in set(before) | set(after):
                    if k in free:
                        continue
                    if eff(before, k) != eff(after, k):
                        bad.append(f"{k} {eff(before, k)!r} -> {eff(after, k)!r}")
                want = "teams" if (key == "league" and before.get("team")) else view_of(before)
                if view_of(after) != want:
                    bad.append(f"view {view_of(before)} -> {view_of(after)}")
                if want != "front" and pg.locator("#weeks").count():
                    bad.append("the front page rendered")
                # history
                pg.go_back(); settle(pg)
                if pg.url != before_url:
                    bad.append(f"back went to {pg.url}")
                pg.go_forward(); settle(pg)
                if pg.url != after_url:
                    bad.append(f"forward went to {pg.url}")
                if errs:
                    bad.append("page error: " + errs.pop())
                print(f"{'ok ' if not bad else 'FAIL'} {name}: {key} -> {val}" + (f"  ({'; '.join(bad)})" if bad else ""))
                if bad:
                    fails.append(f"{name} {key}: {'; '.join(bad)}")
        b.close()
    srv.shutdown()
    print(f"{changes} control changes over 7 views; {len(fails)} failed")
    for f in fails:
        print("  " + f)
    sys.exit(1 if fails or not changes else 0)


if __name__ == "__main__":
    main()
