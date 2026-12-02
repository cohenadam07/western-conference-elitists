"""net.py — the one polite door to every International Savant source.

Ground rules (INTERNATIONAL-SAVANT.md):
  * at most 4 requests in flight and about 5 a second, across all threads (a token bucket);
  * an honest User-Agent naming wcehoops.com International Savant and a contact address;
  * retry with backoff on errors; 404 is an answer, not an error;
  * every response cached gzipped under INTL_RAW (default ~/Basketball-Savant/intl-raw), which is
    private: never git, never a public release asset.

`stats()` reports what was spent, so the pull log can show the rate stayed inside the rules.
"""
import concurrent.futures as cf
import gzip
import json
import os
import ssl
import threading
import time
import urllib.error
import urllib.request

UA = "wcehoops.com International Savant (+https://wcehoops.com/international-savant; wceanalytics@gmail.com)"
MAX_IN_FLIGHT = 2
PER_SECOND = 0.8       # the spec's ceiling is 4 in flight / 5 a second, but Cloudflare in front of both
                       # hosts answers 429 far below that. Measured Dec 2 2026: ~40 requests at ~4/s
                       # drew retry-after 249; then 1.4/s and 0.98/s each drew another 429 within
                       # minutes (the window looks long: a budget over ~10-15 minutes, not a per-second
                       # cap). 0.8/s held. Slow down 30% after any 429, floor 0.5/s; never speed up.
FLOOR_PER_SECOND = 0.5
CEIL_PER_SECOND = 0.8    # no creeping back up: each probe upward cost a five-minute pause
_ok_run = [0]
ROOT = os.environ.get("INTL_RAW") or os.path.expanduser("~/Basketball-Savant/intl-raw")
LOCK = os.path.expanduser("~/Basketball-Savant/logs/.publish.lock")

try:  # python.org's Python ships without system roots (the Data Room trap); certifi has them
    import certifi
    _CTX = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    _CTX = ssl.create_default_context()

_sem = threading.BoundedSemaphore(MAX_IN_FLIGHT)
_lk = threading.Lock()
_next_slot = [0.0]
_rate = [PER_SECOND]
_pause_until = [0.0]
_stats = {"rate_limited": 0, "requests": 0, "errors": 0, "retries": 0, "bytes": 0, "t0": None, "t1": None,
          "max_in_flight": 0, "in_flight": 0}


def _slot():
    """Token bucket: one request every 1/rate seconds, process-wide; nobody goes while paused."""
    with _lk:
        now = time.monotonic()
        t = max(now, _next_slot[0], _pause_until[0])
        _next_slot[0] = t + 1.0 / _rate[0]
    if t > now:
        time.sleep(t - now)


def fetch(url, tries=6, timeout=40):
    """Bytes, or None for a 404/empty answer. Raises after `tries` failures."""
    last = None
    i = 0
    while i < tries:          # a 429 pauses everyone and does not use up a try
        _slot()
        with _sem:
            with _lk:
                _stats["in_flight"] += 1
                _stats["max_in_flight"] = max(_stats["max_in_flight"], _stats["in_flight"])
                _stats["requests"] += 1
                _stats["t0"] = _stats["t0"] or time.time()
            try:
                req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json",
                                                           "Accept-Encoding": "gzip"})
                with urllib.request.urlopen(req, timeout=timeout, context=_CTX) as r:
                    body = r.read()
                    if r.headers.get("Content-Encoding") == "gzip":
                        body = gzip.decompress(body)
                with _lk:
                    _stats["bytes"] += len(body)
                    _stats["t1"] = time.time()
                    _ok_run[0] += 1
                    if _ok_run[0] >= 300 and _rate[0] < CEIL_PER_SECOND:
                        _rate[0] = min(CEIL_PER_SECOND, _rate[0] * 1.1)
                        _ok_run[0] = 0
                return body
            except urllib.error.HTTPError as e:
                last = e
                if e.code in (404, 204):
                    return None
                if e.code == 429:
                    try:
                        wait = float(e.headers.get("Retry-After") or 120)
                    except ValueError:
                        wait = 120.0
                    with _lk:
                        _stats["rate_limited"] += 1
                        _pause_until[0] = max(_pause_until[0], time.monotonic() + wait + 5)
                        _rate[0] = max(FLOOR_PER_SECOND, _rate[0] * 0.7)
                        _ok_run[0] = 0
                    print(f"429: pausing everyone {wait:.0f}s; rate now {_rate[0]:.2f}/s", flush=True)
                    continue
            except Exception as e:  # timeouts, resets
                last = e
            finally:
                with _lk:
                    _stats["in_flight"] -= 1
        with _lk:
            _stats["errors"] += 1
            _stats["retries"] += 1
        time.sleep(min(60, 2 ** i + 0.5))
        i += 1
    raise RuntimeError(f"gave up on {url}: {last}")


def cached(path, url, refresh=False):
    """Parsed JSON for `url`, cached at ROOT/path (.json.gz). An empty answer is cached as null."""
    full = os.path.join(ROOT, path)
    if not refresh and os.path.exists(full):
        with gzip.open(full, "rt", encoding="utf-8") as f:
            return json.load(f)
    body = fetch(url)
    # v2 now and then answers XML despite Accept: application/json (EuroLeague 2026-27 games 82 and 99 on
    # the Mac, 103 on a GitHub runner, each JSON again minutes later): ask again, patiently
    for wait in (5, 15, 30, 60, 90):
        if not body or body.lstrip()[:1] != b"<":
            break
        time.sleep(wait)
        body = fetch(url)
    data = None
    if body and body.strip():
        try:
            data = json.loads(body.decode("utf-8", "replace"), strict=False)
        except json.JSONDecodeError:
            # a challenge page or an error page is not an answer: never cache it as one
            raise RuntimeError(f"not JSON from {url}: {body[:120]!r}")
    os.makedirs(os.path.dirname(full), exist_ok=True)
    tmp = full + ".tmp"
    with gzip.open(tmp, "wt", encoding="utf-8") as f:
        json.dump(data, f, separators=(",", ":"))
    os.replace(tmp, full)
    return data


def have(path):
    return os.path.exists(os.path.join(ROOT, path))


def read(path):
    full = os.path.join(ROOT, path)
    if not os.path.exists(full):
        return None
    with gzip.open(full, "rt", encoding="utf-8") as f:
        return json.load(f)


def parallel(fn, items):
    """Run fn over items with MAX_IN_FLIGHT workers (the semaphore and bucket still govern)."""
    with cf.ThreadPoolExecutor(MAX_IN_FLIGHT) as ex:
        return list(ex.map(fn, items))


def stats():
    s = dict(_stats)
    s["rate_now"] = round(_rate[0], 2)
    span = (s["t1"] or 0) - (s["t0"] or 0)
    s["seconds"] = round(span, 1)
    s["per_second"] = round(s["requests"] / span, 2) if span > 0 else None
    return s


def publish_lock_held():
    return os.path.exists(LOCK)
