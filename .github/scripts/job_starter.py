"""job_starter.py — starts a scheduled job that GitHub didn't (used by deploy_batch.py, the one job that is always up).

GitHub drops most runs of a frequent schedule. "Football Savant injuries" is set for every 2 hours, hourly on Sundays;
from Oct 22 to Dec 22 2026 it really ran every 4.5 hours at the median, and not once between 11:29pm ET on Saturday
Dec 12 and 10:47pm on Sunday Dec 13, so no Sunday inactive or in-game injury reached the site that day (B257).

look() asks GitHub for each job's recent runs and starts one (`gh workflow run`) when all of these hold:
  - none is queued or running;
  - a time on the job's own schedule passed at least GRACE_MIN ago with no run since, so nothing starts in the hours
    the schedule leaves empty, and GitHub gets the first chance;
  - its last run, whoever started it and however it ended, is at least `every` minutes old (`sunday` on Sundays, ET),
    so a job that fails every time runs no more often than one that works;
  - after MAX_FAILS failures in a row, that run is at least BACKOFF_H hours old;
  - fewer than `a_day` runs were started this way (or by hand) in the last 24 hours.
If GitHub can't be asked, or shows no runs at all, it starts nothing.

The feeds stay inside their limits: a run reads ESPN once and Sleeper at most once a day (pipeline/football/injuries.py
keeps Sleeper's answer for 20 hours), and there are never more runs than the schedule asks for.
"""
import datetime as dt
import json
import os
import subprocess
import time
from zoneinfo import ZoneInfo

REPO = os.environ.get("GITHUB_REPOSITORY") or "cohenadam07/western-conference-elitists"
ET = ZoneInfo("America/New_York")
GRACE_MIN = 10
MAX_FAILS = 3
BACKOFF_H = 6
HOLD_MIN = 15      # after asking for a run, leave the job alone this long: a new run can take a moment to be listed
GH_TIMEOUT = 30    # seconds; a slow GitHub answer never holds up a deploy for long

# The crons are the workflow's own (UTC; tools/ops/job_starter_test.py holds them equal). `inputs` go with the start.
INJURIES = "football-injuries.yml"
JOBS = {
    INJURIES: {"crons": ["17 0-4/2,12-22/2 * * *", "47 17-23 * * 3-5", "47 15-23 * * 0", "47 0-4 * * 1"],
               "every": 120, "sunday": 60, "a_day": 20, "inputs": {"started_by": "watcher"}},
    # Off until Adam decides B189. To let the watcher start Site watch too, uncomment this line:
    # "site-watch.yml": {"crons": ["7,37 * * * *"], "every": 30, "sunday": 30, "a_day": 48, "inputs": {}},
}

_asked = {}   # workflow -> when this watcher last asked for a run


def _field(spec, lo, hi):
    out = set()
    for part in spec.split(","):
        rng, _, step = part.partition("/")
        if rng == "*":
            a, b = lo, hi
        elif "-" in rng:
            a, b = map(int, rng.split("-"))
        else:
            a, b = int(rng), hi if step else int(rng)
        out.update(range(a, b + 1, int(step or 1)))
    return out


def last_slot(crons, before):
    """The latest time any of `crons` (UTC) fires at or before `before` (a timestamp), looking back 8 days; or None."""
    best = None
    end = dt.datetime.fromtimestamp(before, dt.timezone.utc)
    for cron in crons:
        m, h, dom, mon, dow = cron.split()
        mins, hours, doms, mons = _field(m, 0, 59), _field(h, 0, 23), _field(dom, 1, 31), _field(mon, 1, 12)
        dows = {d % 7 for d in _field(dow, 0, 7)} if dow != "*" else set(range(7))
        hour = end.replace(minute=0, second=0, microsecond=0)
        for _ in range(8 * 24):
            on_dom, on_dow = hour.day in doms, hour.isoweekday() % 7 in dows
            day = (on_dom or on_dow) if dom != "*" and dow != "*" else (on_dom and on_dow)
            if hour.hour in hours and hour.month in mons and day:
                fit = [t for t in (hour.timestamp() + 60 * x for x in mins) if t <= before]
                if fit:
                    best = max(fit + ([best] if best else []))
                    break
            hour -= dt.timedelta(hours=1)
    return best


def due(job, runs, now):
    """(start it?, why). `runs`, newest first: {created (a timestamp), status, conclusion, event}."""
    if not runs:
        return False, "GitHub lists no runs"
    if any(r["status"] != "completed" for r in runs):
        return False, "already queued or running"
    last = runs[0]["created"]
    age = (now - last) / 60
    slot = last_slot(job["crons"], now - 60 * GRACE_MIN)
    if slot is None or slot <= last:
        return False, "has run since its last scheduled time"
    every = job["sunday"] if dt.datetime.fromtimestamp(now, ET).weekday() == 6 else job["every"]
    if age < every:
        return False, f"ran {age:.0f} min ago (every {every})"
    fails = next((i for i, r in enumerate(runs) if r["conclusion"] == "success"), len(runs))
    if fails >= MAX_FAILS and age < 60 * BACKOFF_H:
        return False, f"its last {fails} runs failed; trying again {BACKOFF_H} hours after the last one"
    started = sum(r["event"] == "workflow_dispatch" and r["created"] > now - 86400 for r in runs)
    if started >= job["a_day"]:
        return False, f"already started {started} times in 24 hours"
    return True, f"last ran {age / 60:.1f} h ago and missed its {dt.datetime.fromtimestamp(slot, ET):%-I:%M %p} ET run"


def gh(*args):
    r = subprocess.run(["gh", *args], capture_output=True, text=True, timeout=GH_TIMEOUT)
    if r.returncode:
        raise RuntimeError((r.stderr or r.stdout).strip()[:200] or f"gh exited {r.returncode}")
    return r.stdout


def recent_runs(workflow):
    """The workflow's last 60 runs, newest first (two days or more of either job)."""
    rows = json.loads(gh("run", "list", "--repo", REPO, "--workflow", workflow, "--limit", "60",
                         "--json", "createdAt,status,conclusion,event"))
    runs = [{"created": dt.datetime.fromisoformat(r["createdAt"].replace("Z", "+00:00")).timestamp(),
             "status": r["status"], "conclusion": r["conclusion"], "event": r["event"]} for r in rows]
    return sorted(runs, key=lambda r: -r["created"])


def last_github_run(workflow):
    """When GitHub's own schedule last started a run that has since succeeded (a timestamp), or None."""
    return next((r["created"] for r in recent_runs(workflow)
                 if r["event"] == "schedule" and r["conclusion"] == "success"), None)


def look(dry=False, now=None, jobs=None):
    """Start every overdue job. Returns the workflows started. One job's trouble never stops the next."""
    now = now or time.time()
    started = []
    for wf, job in (JOBS if jobs is None else jobs).items():
        if now - _asked.get(wf, 0) < 60 * HOLD_MIN:
            continue
        try:
            go, why = due(job, recent_runs(wf), now)
            if not go:
                continue
            print(f"  {'would start' if dry else 'starting'} {wf}: {why}", flush=True)
            if dry:
                continue
            _asked[wf] = now
            gh("workflow", "run", wf, "--repo", REPO, "--ref", "main",
               *(x for k, v in job["inputs"].items() for x in ("-f", f"{k}={v}")))
            started.append(wf)
        except Exception as e:
            print(f"::warning::couldn't check or start {wf}: {str(e)[:200]}", flush=True)
    return started
