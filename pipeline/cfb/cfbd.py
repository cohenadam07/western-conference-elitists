"""Step 4. CollegeFootballData (CFBD) client for the research run: counted, capped, cached.

    python -m pipeline.cfb.cfbd check          # ONE call; prints the calls left this month
    python -m pipeline.cfb.cfbd pull           # the research pulls (see PLAN)
    python -m pipeline.cfb.cfbd ledger         # what this run has spent

Rules (PROMPT-1 ground rule 5):
  * the key is CBB Savant's (same account, same 1,000-call month);
    it is read from CFBD_API_KEY or ~/.config/wce/cbbd.key and is never printed,
    logged or written anywhere;
  * this run may make at most RUN_CAP = 60 calls, every one is written to the
    ledger BEFORE it is made, and the run stops if CFBD's own meter
    (X-CallLimit-Remaining) drops below FLOOR = 300;
  * every response is cached, so a rerun costs nothing;
  * CFBD rows are inputs only. They live outside the repo and are never served.
"""
import os
import ssl
import sys
import json
import time
import urllib.parse
import urllib.request
import urllib.error
from datetime import datetime, timezone
from .paths import RAW, HOME

BASE = "https://api.collegefootballdata.com"
RUN_CAP = 30           # prompt 1 spent 3; the build adds about 25 (Adam, Nov 10 2026)
FLOOR = 405            # CBB Savant's own guard refuses at 400 left: this run never takes it there
LEDGER = HOME / "cfbd-ledger.json"
CACHE = RAW / "cfbd"
CACHE.mkdir(parents=True, exist_ok=True)


try:                                   # python.org builds on the Mac ship without a CA bundle
    import certifi
    _CTX = ssl.create_default_context(cafile=certifi.where())
except ImportError:                    # the cloud runner has system certificates
    _CTX = ssl.create_default_context()


class BudgetExhausted(RuntimeError):
    pass


def _key():
    k = os.environ.get("CFBD_API_KEY")
    if not k:
        p = os.path.expanduser("~/.config/wce/cbbd.key")
        with open(p) as f:
            k = f.read().strip()
    return k


def _ledger():
    if LEDGER.exists():
        return json.loads(LEDGER.read_text())
    return {"calls": 0, "log": [], "meter_left": None}


def _save(led):
    tmp = LEDGER.with_suffix(".tmp")
    tmp.write_text(json.dumps(led, indent=1))
    os.replace(tmp, LEDGER)


def _cache_path(path, params):
    q = "_".join(f"{k}-{v}" for k, v in sorted(params.items()))
    return CACHE / (path.strip("/").replace("/", "_") + ("__" + q if q else "") + ".json")


# Standing jobs, counted in the same ledger but apart from the research run's RUN_CAP: at most one call a day each.
# portal-daily: the bowl portal rule's list (pipeline/cfb/portal_daily.py), Dec 1 to the title game (Adam, Dec 2 2026).
JOBS = {"portal-daily": 60}          # the most calls a job may make in one season


def get(path, fresh=False, job=None, **params):
    """GET one CFBD path. Cached responses cost nothing. Returns parsed JSON.

    fresh=True skips the cache (the response still replaces it). job names a standing job in JOBS: its calls are
    logged here like any other, but count against that job's own season cap and one-a-day limit, not RUN_CAP."""
    params = {k: v for k, v in params.items() if v is not None}
    cp = _cache_path(path, params)
    if cp.exists() and not fresh:
        return json.loads(cp.read_text())
    led = _ledger()
    now = datetime.now(timezone.utc)
    if job is None and led["calls"] >= RUN_CAP:
        raise BudgetExhausted(f"run cap of {RUN_CAP} CFBD calls reached")
    if job is not None:
        jl = led.setdefault("jobs", {}).setdefault(job, {"calls": 0})
        if jl["calls"] >= JOBS[job]:
            raise BudgetExhausted(f"{job} has made its {JOBS[job]} calls")
        if any(len(r) > 2 and r[2] == job and r[0][:10] == now.date().isoformat() for r in led["log"]):
            raise BudgetExhausted(f"{job} has already made today's call")
    new_month = bool(led["log"]) and led["log"][-1][0][:7] != now.strftime("%Y-%m")   # CFBD's meter resets monthly
    if led.get("meter_left") is not None and led["meter_left"] < FLOOR and not new_month:
        raise BudgetExhausted(f"CFBD meter at {led['meter_left']}, below the floor of {FLOOR}")
    q = urllib.parse.urlencode(params)
    url = f"{BASE}{path}" + (f"?{q}" if q else "")
    if job is None:
        led["calls"] += 1
        led["log"].append([now.isoformat(timespec="seconds"), path + (f"?{q}" if q else "")])
    else:
        jl["calls"] += 1
        led["log"].append([now.isoformat(timespec="seconds"), path + (f"?{q}" if q else ""), job])
    _save(led)                                   # counted before it is made
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {_key()}", "Accept": "application/json",
                                               "User-Agent": "wcehoops.com CFB Savant research"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=120, context=_CTX) as r:
            left = r.headers.get("X-CallLimit-Remaining")
            body = r.read().decode("utf8", "replace")
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"CFBD {path}: HTTP {e.code}") from None      # never echo the request (it holds the key)
    except OSError as e:                     # TLS or network: the call is still counted, to stay on the safe side
        raise RuntimeError(f"CFBD {path}: {type(e).__name__}") from None
    led = _ledger()
    if left and left.isdigit():
        led["meter_left"] = int(left)
    led["log"][-1] += [round(time.time() - t0, 2), led.get("meter_left")]   # [when, path, (job,) seconds, meter]
    _save(led)
    data = json.loads(body, strict=False)
    cp.write_text(json.dumps(data))
    return data


def check():
    d = get("/teams/fbs", year=2024)
    led = _ledger()
    print("key works; teams returned:", len(d), "| calls left on CFBD's meter:", led["meter_left"],
          "| this run has used", led["calls"], "of", RUN_CAP)
    print("fields:", sorted(d[0].keys()))


def pull():
    """Only what the backtest needs and the release files do not already hold.

    Measured on the first run (Nov 10 2026): the shared meter stood at 462, and College
    NBA Savant's own guard refuses once it reads 400 or less. Every call made here
    comes straight out of the live basketball product's headroom for the month, so the
    ~51 calls the prompt allowed for were cut to the two that could not be avoided:
      * /teams/fbs 2024    - the key check; also verifies the release files' conference table
      * /talent 2024       - verifies what the release file `cfb_team_talent` actually holds
    Everything else the prompt listed is already in the keyless release files: conferences
    by season (cfb_team_info), team talent (cfb_team_talent), returning production
    (cfb_returning_production, plus our own from rosters) and the weekly CFP committee
    rankings (cfb_poll_analytics). See cfbd_verify.py for the comparisons.
    """
    plan = [("/talent", dict(year=2024))]
    for path, params in plan:
        d = get(path, **params)
        led = _ledger()
        print(path, params, "rows", len(d), "| meter", led["meter_left"], "| run calls", led["calls"], flush=True)
        if led["meter_left"] is not None and led["meter_left"] < FLOOR:
            print("STOP: meter below floor")
            break


BUILD_PLAN = ([("/coaches", dict(minYear=2014, maxYear=2026))]
              + [("/recruiting/players", dict(year=y, classification="HighSchool")) for y in range(2026, 2009, -1)]
              + [("/player/portal", dict(year=y)) for y in range(2026, 2020, -1)])


def build(limit=None):
    """The build's pulls (BUILD step 4): head coaches, recruits by class year, the transfer portal.

    25 calls: 1 for every head coach since 2014, 17 recruiting classes (2010 to 2026, which covers a
    fifth-year senior on a 2014 roster), 6 portal years (2021 on, when CFBD's
    table starts). Conference membership by season and the rest are in the keyless release files.
    Newest first, so a stop for budget leaves the oldest classes for the Dec 1 script.
    """
    done = 0
    for path, params in BUILD_PLAN:
        fresh = not _cache_path(path, params).exists()
        if fresh and limit is not None and done >= limit:
            continue
        try:
            d = get(path, **params)
        except BudgetExhausted as e:
            print("STOP:", e)
            break
        done += fresh
        led = _ledger()
        print(path, params, "rows", len(d), "| meter", led["meter_left"], "| calls so far", led["calls"], flush=True)
    waiting = [(p, q) for p, q in BUILD_PLAN if not _cache_path(p, q).exists()]
    print("waiting for the next month:", waiting if waiting else "nothing")
    return waiting


def ledger():
    led = _ledger()
    print("calls this run:", led["calls"], "| CFBD meter left:", led["meter_left"],
          "| standing jobs:", {k: v["calls"] for k, v in led.get("jobs", {}).items()})
    for row in led["log"]:
        print(" ", row)


if __name__ == "__main__":
    if sys.argv[1] == "build":
        build(int(sys.argv[2]) if len(sys.argv) > 2 else None)
    else:
        {"check": check, "pull": pull, "ledger": ledger}[sys.argv[1]]()
