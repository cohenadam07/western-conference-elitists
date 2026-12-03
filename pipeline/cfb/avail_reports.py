"""Conference availability reports (CFB 1.4.0): Big Ten, Big 12, ACC. Never the SEC (avail_live.sec_reports).

    python -m pipeline.cfb.avail_reports robots     # each host's robots.txt: may our reader fetch the pages, and when
    python -m pipeline.cfb.avail_reports probe      # the landing pages, kept; prints the report links they carry

Every fetch goes through avail_live.polite_get (Adam's rules, Dec 2 2026: 01:00-06:45 UTC only, 5 s between hits to
a host, 30 s for the CFP, HTML only, never /documents/, never secsports.com) and every page fetched is archived.
"""
import re
import sys
import json
import urllib.parse
import urllib.robotparser
from .avail_live import polite_get, REPORTS_RAW
from .paths import REPO

UA = "availability-report-reader"
AGENTS = [UA, "*", "ClaudeBot", "Claude-User", "anthropic-ai"]

LANDING = {
    "big12": "https://big12sports.com/sports/2025/8/21/availability-reporting.aspx",
    "acc": "https://theacc.com/sports/2025/8/28/availability-reporting.aspx",
    "bigten": "https://bigten.org/",
    "cfp": "https://collegefootballplayoff.com/",
}


def _cfg():
    return json.loads((REPO / "pipeline" / "cfb" / "avail_config.json").read_text())


def robots():
    out = {}
    for conf, url in LANDING.items():
        u = urllib.parse.urlparse(url)
        r = f"{u.scheme}://{u.netloc}/robots.txt"
        try:
            txt = polite_get(r, kind="cfp" if conf == "cfp" else "default", robots=True)
        except Exception as e:                       # noqa: BLE001 - report it and go on
            out[conf] = {"robots": r, "error": f"{type(e).__name__}: {e}"}
            print(conf, "robots:", out[conf]["error"])
            continue
        rp = urllib.robotparser.RobotFileParser()
        rp.parse(txt.splitlines())
        out[conf] = {"robots": r,
                     "may_fetch_landing": {a: rp.can_fetch(a, url) for a in AGENTS},
                     "crawl_delay": {a: rp.crawl_delay(a) for a in AGENTS},
                     "visit_time": re.findall(r"(?im)^\s*visit-time\s*:\s*(.+)$", txt),
                     "request_rate": re.findall(r"(?im)^\s*request-rate\s*:\s*(.+)$", txt),
                     "lines": len(txt.splitlines())}
        print(conf, json.dumps(out[conf]))
    return out


def links(html, base):
    for href, text in re.findall(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', html, flags=re.S | re.I):
        t = re.sub(r"<[^>]+>|\s+", " ", text).strip()
        h = urllib.parse.urljoin(base, href)
        if re.search(r"availab|injur|report", h + " " + t, re.I):
            yield h, t


def probe(confs=("big12", "acc", "bigten")):
    found = {}
    for conf in confs:
        try:
            html = polite_get(LANDING[conf])
        except Exception as e:                       # noqa: BLE001
            print(conf, "landing:", type(e).__name__, e)
            continue
        found[conf] = sorted(set(links(html, LANDING[conf])))
        print(f"{conf}: {len(html)} bytes, {len(found[conf])} report-like links")
        for h, t in found[conf][:60]:
            print("   ", t[:70], "|", h)
    return found


if __name__ == "__main__":
    {"robots": robots, "probe": probe}[sys.argv[1]]()
