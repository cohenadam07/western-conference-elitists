"""deploy_batch.py — puts the data bots' commits on the live site a few times a day
(.github/workflows/deploy-batch.yml).

Vercel skips the bots' commits (scripts/vercel-ignore.sh): each deployment is about 280 MB and
they made about 20 a day, which took Deployment Storage to 22 GB of the Hobby plan's 10 GB.
This job ships what they've committed with one empty "deploy:" commit, which Vercel builds.

It deploys when data is waiting and
  - the live site's last build is at least GAP_H hours old, outside QUIET hours (ET), or
  - an injury update is waiting during an NFL game window (ET), when lineups are set, and the
    last build is at least INJURY_GAP_MIN minutes old, or
  - someone asked by hand (workflow_dispatch).
An injury update from a run this watcher started itself (below) carries WATCHER in its message and doesn't open the
game-window lane, so those extra runs add no builds: it goes out with the next deploy, whatever that is.
Otherwise it looks again 5 minutes later: each run watches for close to six hours (see main).
Replayed over Oct 29 – Nov 2, 2026, this took the site from 18.4 deploys a day to
7.7 (code changes included); data waited about 2 hours on the median, and the night's late
games went out together at 6am.

"Waiting" is read from git alone: walking main back from the tip, the bots' commits are waiting
until the first commit Vercel builds (anyone else's, or a deploy commit). Code changes still
deploy the moment they land, and take every waiting data commit with them. A merged pull request
that touches nothing on the site isn't built (site_change.sh), so the walk goes on past it: it
neither ships what waits behind it nor starts the 4 hours again.

After each look it also starts any job GitHub's schedule has skipped (job_starter.py; today NFL injuries). Trouble there
is printed and never stops or fails a deploy.

Checks in with the Control Room (job deploy-batch) after each deploy and on a failure, and
sets the step output deployed=yes|no. DRY_RUN=1 decides and prints without committing;
WATCH_MINUTES=N keeps looking every 5 minutes for N minutes.
"""
import datetime as dt
import os
import subprocess
import sys
import time
from collections import Counter
from zoneinfo import ZoneInfo

# Keep in step with BOTS in scripts/vercel-ignore.sh.
BOTS = {"bot@wcehoops.com", "actions@users.noreply.github.com"}
GAP_H = 4
INJURY_GAP_MIN = 30   # game-day injury news waits at most this long; each one is a full build
QUIET = (1, 6)   # no batch deploys from 1am to 6am ET: nobody is reading, and the 5:41am rebuild lands just before
ET = ZoneInfo("America/New_York")
INJURY = "Football Savant: injury status"
WATCHER = "[watcher]"   # football-injuries.yml ends its message with this when job_starter.py started the run
SITE_CHANGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "site_change.sh")
DEPLOYER = ("wce-deploy-bot", "deploy@wcehoops.com")

# Short names for the summary line, by the start of the bots' commit messages.
KINDS = [
    ("Basketball Savant: refresh", "Basketball Savant"),
    ("Basketball Savant: heartbeat", "Basketball Savant"),
    ("Basketball Savant: history", "Basketball Savant history"),
    ("Basketball Savant: weekly", "weekly snapshot"),
    ("Football Savant: injury", "injuries"),
    ("Football Savant: refresh", "Football Savant"),
    ("Football Savant: full archive", "Football Savant archive"),
    ("College Football Savant: refresh", "College Football Savant"),
    ("UFC Savant", "UFC Savant"),
    ("NBA GM Savant: refresh", "NBA GM Savant"),
    ("NBA GM Savant: model refit", "NBA GM Savant refit"),
    ("news:", "news"),
]


def git(*args):
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout


def fetch_main(tries=4):
    """git fetch, retried: GitHub sometimes drops a fetch (exit 128), which used to stop the watcher."""
    for n in range(1, tries + 1):
        try:
            return git("fetch", "-q", "--depth=120", "origin", "main")
        except subprocess.CalledProcessError as e:
            if n == tries:
                raise
            print(f"git fetch failed (try {n} of {tries}): {(e.stderr or '').strip()[:200]}; retrying", flush=True)
            time.sleep(15 * n)


def off_site(sha):
    """True for a merge Vercel skips because nothing in it is part of the site (the rule both of us ask: site_change.sh)."""
    return subprocess.run(["bash", SITE_CHANGE, sha], capture_output=True).returncode == 10


def waiting(ref="origin/main", depth=120):
    """The bots' commits since the last commit Vercel built, newest first, and that commit."""
    out = git("log", "--first-parent", f"-n{depth}", "--format=%H%x1f%ae%x1f%ct%x1f%s%x1e", ref)
    pending = []
    for rec in out.split("\x1e"):
        rec = rec.strip()
        if not rec:
            continue
        sha, email, ct, subject = rec.split("\x1f", 3)
        c = {"sha": sha, "email": email.lower(), "t": int(ct), "subject": subject}
        if c["email"] in BOTS and "[deploy]" not in subject:
            pending.append(c)
        elif "[deploy]" not in subject and off_site(sha):
            continue
        else:
            return pending, c
    return pending, None   # no build in the last `depth` commits: treat it as long ago


def nfl_window(now):
    """Kickoff windows, ET: Sunday 9am–8:30pm, Monday and Thursday 5–8:30pm, and Saturdays
    in December and January (late-season games)."""
    hm = now.hour + now.minute / 60
    wd = now.weekday()   # Monday 0
    if wd == 6:
        return 9 <= hm < 20.5
    if wd in (0, 3):
        return 17 <= hm < 20.5
    if wd == 5 and now.month in (12, 1):
        return 12 <= hm < 20.5
    return False


def injury_lane(pending, github_ran=None):
    """Does waiting injury news open the game-window lane? Yes when GitHub's own schedule (or a person) ran the job that
    found it. A run this watcher started doesn't, unless GitHub's own run has come since (`github_ran`, when it
    started): that run would have found the news itself, and now finds nothing left to commit."""
    news = [c for c in pending if c["subject"].startswith(INJURY)]
    if any(WATCHER not in c["subject"] for c in news):
        return True
    return bool(news) and github_ran is not None and github_ran >= min(c["t"] for c in news)


def github_ran(pending):
    """When GitHub last ran the injuries job itself; asked only when the answer matters. None if it can't be told."""
    if injury_lane(pending) or not injury_lane(pending, float("inf")) or not nfl_window(dt.datetime.now(ET)):
        return None
    try:
        import job_starter
        return job_starter.last_github_run(job_starter.INJURIES)
    except Exception as e:
        print(f"::warning::couldn't ask GitHub about its last injuries run: {str(e)[:200]}", flush=True)
        return None


def start_overdue_jobs(dry):
    """Start what GitHub's schedule skipped (job_starter.py). Never fails or stops the watcher."""
    try:
        import job_starter
        job_starter.look(dry=dry)
    except Exception as e:
        print(f"::warning::couldn't look for overdue jobs: {str(e)[:200]}", flush=True)


def kind(subject):
    for prefix, name in KINDS:
        if subject.startswith(prefix):
            return name
    return "data"


def summary(pending):
    n = Counter(kind(c["subject"]) for c in pending)
    parts = [f"{k} ×{v}" if v > 1 else k for k, v in n.most_common()]
    noun = "update" if len(pending) == 1 else "updates"
    return f"{len(pending)} data {noun} ({', '.join(parts)})"


def decide(pending, last, now_ts, force=False, github_ran=None):
    """(deploy?, reason)."""
    if not pending:
        return False, "nothing waiting"
    if force:
        return True, "asked by hand"
    since = (now_ts - last["t"]) / 3600 if last else float("inf")
    now = dt.datetime.fromtimestamp(now_ts, ET)
    if injury_lane(pending, github_ran) and nfl_window(now):
        if since * 60 >= INJURY_GAP_MIN:
            return True, "injury news during an NFL game window"
        return False, (f"holding injury news {INJURY_GAP_MIN - since * 60:.0f} more min "
                       f"(last build {since * 60:.0f} min ago; game-day deploys at most every {INJURY_GAP_MIN} min)")
    if QUIET[0] <= now.hour < QUIET[1]:
        return False, f"holding {len(pending)} through the night (batches resume at {QUIET[1]}am ET)"
    if since >= GAP_H:
        return True, f"last build {since:.1f}h ago" if last else "no recent build found"
    due = dt.datetime.fromtimestamp(last["t"] + GAP_H * 3600, ET)
    return False, f"holding {len(pending)} (last build {since * 60:.0f} min ago; next batch from {due:%-I:%M %p} ET)"


def output(key, value):
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a") as f:
            f.write(f"{key}={value}\n")


def check_in(state, detail):
    """Tell the Control Room (job deploy-batch). Never fails the run."""
    if os.environ.get("GITHUB_ACTIONS") != "true":
        return
    subprocess.run(["bash", ".github/scripts/control-room.sh", "deploy-batch", state, detail[:290]],
                   capture_output=True, text=True, timeout=120)


def one_pass(dry, force):
    """Look once and deploy if due. Returns 'deployed', 'waiting' or 'failed'."""
    for attempt in range(1, 4):
        if not dry:
            fetch_main()
        pending, last = waiting()
        go, reason = decide(pending, last, time.time(), force, None if force else github_ran(pending))
        print(f"{dt.datetime.now(ET):%-I:%M %p} {'deploy' if go else 'wait'}: {reason}", flush=True)
        for c in pending[:20]:
            print(f"  waiting since {dt.datetime.fromtimestamp(c['t'], ET):%a %-I:%M %p}  {c['subject']}")
        if not go or dry:
            return "waiting"
        line = summary(pending)
        body = "\n".join(f"- {c['subject']}" for c in reversed(pending[:40]))
        if len(pending) > 40:
            body += f"\n- … and {len(pending) - 40} more"
        git("reset", "-q", "--hard", "origin/main")
        git("-c", f"user.name={DEPLOYER[0]}", "-c", f"user.email={DEPLOYER[1]}",
            "commit", "-q", "--allow-empty", "-m", f"deploy: {line}",
            "-m", f"Ships the data waiting since the last build ({reason}).\n\n{body}")
        r = subprocess.run(["git", "push", "-q", "origin", "HEAD:main"], capture_output=True, text=True)
        if r.returncode == 0:
            print(f"pushed: deploy: {line}", flush=True)
            check_in("success", f"Deployed {line}; {reason}")
            output("deployed", "yes")
            return "deployed"
        print(f"push rejected (attempt {attempt}): {r.stderr.strip()[:200]}; looking again")
    print("::error::couldn't push the deploy commit after 3 tries")
    check_in("failure", "Couldn't push the deploy commit after 3 tries")
    return "failed"


def main():
    """One look, or with WATCH_MINUTES a watcher: look every 5 minutes until the time is up.

    GitHub runs scheduled workflows late or not at all when it's busy (on Nov 2, 2026 nothing
    scheduled in this repo ran for more than five hours), so the job doesn't rely on its
    schedule: each run watches for close to six hours and the workflow starts a successor at
    the end, the way the Basketball Savant slate watcher does. A force (a run by hand) applies
    to the first look only.
    """
    dry = os.environ.get("DRY_RUN") == "1"
    force = os.environ.get("FORCE") == "true"
    start = time.time()
    end = start + 60 * int(os.environ.get("WATCH_MINUTES") or 0)
    output("deployed", "no")
    while True:
        if one_pass(dry, force) == "failed":
            return 1
        start_overdue_jobs(dry)   # after the deploy, never before it
        force = False
        if time.time() + 300 > end:
            if end - start >= 3600:
                # The workflow starts a successor only after a full watch, so a run that ends
                # early (a crash, a bad setting) can't set off a tight loop of runs.
                open("watched-full.txt", "w").close()
            return 0
        time.sleep(300)


if __name__ == "__main__":
    sys.exit(main())
