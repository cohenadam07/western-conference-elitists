"""pull_job.py — run one Module 3 pull under launchd so it survives a crash or a restart (Adam, Nov 24 2026).

    launchd/com.wce.contracts.espn.plist  ->  python3 -u pull_job.py espn
    launchd/com.wce.contracts.br.plist    ->  python3 -u pull_job.py br

- Resumes from the step's checkpoint (out/history_<step>.json, saved after every player or page).
- Keeps the Mac awake on mains power while it runs (caffeinate -s, tied to this process).
- Low disk (under 8 GB for these pulls, CT_MIN_FREE_GB in the plist): pauses and rechecks every 30 minutes instead of
  exiting; notifies once if paused over 2 hours.
- Finished -> writes out/<STEP>_DONE. Blocked (403/429), or for ESPN a server/network error still failing after
  retries at 1, 5 and 15 minutes -> writes the stop marker (out/BR_STOPPED, out/ESPN_STOPPED). Either way it notifies, writes a line to contracts_work/status.txt,
  moves its plist out of ~/Library/LaunchAgents and unloads itself, so it never runs again, even after a restart.
- A crash exits non-zero and launchd starts it again (KeepAlive on unsuccessful exit). Five crashes within two hours
  -> it notifies and unloads itself instead of looping.
- SIGTERM (launchctl bootout, shutdown): the player or page in hand is finished and saved, then it exits 0.
"""
import datetime
import os
import signal
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import diskguard  # noqa: E402
import fetch_history as FH  # noqa: E402

WORK = os.path.expanduser('~/Basketball-Savant/contracts_work')
STATUS = os.path.join(WORK, 'status.txt')
AGENTS = os.path.expanduser('~/Library/LaunchAgents')
RETIRED = os.path.join(WORK, 'launchd_retired')
LABEL = {'espn': 'com.wce.contracts.espn', 'br': 'com.wce.contracts.br'}
NAME = {'espn': 'ESPN pull', 'br': 'Basketball-Reference pull'}
OUT = os.path.join(HERE, 'out')
DONE = {'espn': os.path.join(OUT, 'ESPN_DONE'), 'br': os.path.join(OUT, 'BR_DONE')}
STOPPED = {'espn': os.path.join(OUT, 'ESPN_STOPPED'), 'br': FH.BR_STOPPED}
MAX_PASSES = 3          # a pass that leaves items (network errors) is followed by another while it makes progress


def stamp():
    return datetime.datetime.now().isoformat(timespec='seconds')


def status(step, msg):
    line = f'{stamp()}  {step:4}  {msg}'
    os.makedirs(WORK, exist_ok=True)
    with open(STATUS, 'a') as f:
        f.write(line + '\n')
    print(line, flush=True)


def notify(step, msg):
    t = f'Contract tab: {NAME[step]}'
    subprocess.run(['/usr/bin/osascript', '-e', f'display notification {applescript(msg)} with title {applescript(t)}'],
                   check=False, timeout=30)


def applescript(s):
    return '"' + s.replace('\\', '\\\\').replace('"', '\\"') + '"'


def retire(step):
    """Move the plist out of LaunchAgents (so a reboot doesn't load it) and unload the job. Last thing we do."""
    plist = os.path.join(AGENTS, LABEL[step] + '.plist')
    if os.path.exists(plist):
        os.makedirs(RETIRED, exist_ok=True)
        os.replace(plist, os.path.join(RETIRED, LABEL[step] + '.plist'))
    if os.environ.get('XPC_SERVICE_NAME') == LABEL[step]:          # only when launchd started us
        subprocess.Popen(['/bin/launchctl', 'bootout', f'gui/{os.getuid()}/{LABEL[step]}'],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    sys.exit(0)


def crashes(step, add=False):
    p = os.path.join(WORK, f'{step}_crashes.txt')
    ts = [float(x) for x in open(p).read().split()] if os.path.exists(p) else []
    ts = [t for t in ts if time.time() - t < 7200]
    if add:
        ts.append(time.time())
    with open(p, 'w') as f:
        f.write('\n'.join(str(t) for t in ts))
    return len(ts)


def main(step):
    subprocess.Popen(['/usr/bin/caffeinate', '-s', '-w', str(os.getpid())])   # no sleep on mains power while we run

    for mark, what in ((STOPPED[step], 'stopped on a block'), (DONE[step], 'finished')):
        if os.path.exists(mark):
            status(step, f'already {what} ({open(mark).read().strip()}); not running, unloading the job')
            retire(step)
    if crashes(step) >= 5:
        msg = 'crashed 5 times within 2 hours; unloading the job (see the log). Relaunch by hand after a fix.'
        status(step, msg)
        notify(step, msg)
        retire(step)

    def on_term(sig, frame):
        if FH.STOP['busy']:
            FH.STOP['requested'] = True          # the loop saves the item in hand and returns
        else:
            status(step, 'stopped on request (nothing in hand)')
            sys.exit(0)
    signal.signal(signal.SIGTERM, on_term)

    FH.DISK = lambda name: diskguard.wait_for_space(
        name, on_pause=lambda m: status(step, m), on_resume=lambda m: status(step, m),
        on_long_pause=lambda m: (status(step, m), notify(step, m)))

    if step == 'br':
        status(step, f'started (pid {os.getpid()}); waits until {FH.BR_NOT_BEFORE}, then 2016-17..2025-26 at '
                     f'{FH.BR_DELAY} s a page')
    else:
        d = FH.load('espn')
        status(step, f'started (pid {os.getpid()}); resuming after {len(d.get("ids", {}))} players already resolved')

    run = {'espn': FH.espn_step, 'br': FH.br_step}[step]
    left_before = None
    for n in range(MAX_PASSES):
        outcome, msg, left = run()
        if outcome == 'stopped':
            status(step, f'stopped on request after saving the item in hand ({left} left)')
            sys.exit(0)
        if outcome == 'blocked':
            if not os.path.exists(STOPPED[step]):
                open(STOPPED[step], 'w').write(msg + '\n')
            m = f'stopped: {msg}. Not retrying; the job is unloaded.'
            status(step, m)
            notify(step, m)
            retire(step)
        status(step, f'pass {n + 1}: {msg}; {left} left')
        if not left or (left_before is not None and left >= left_before):
            break
        left_before = left
    open(DONE[step], 'w').write(f'{stamp()} {left} unresolved\n')
    m = f'finished: {left} item(s) unresolved after {n + 1} pass(es). The job is unloaded.'
    status(step, m)
    notify(step, m)
    retire(step)


if __name__ == '__main__':
    step = sys.argv[1]
    try:
        main(step)
    except SystemExit:
        raise
    except BaseException as e:                    # a crash: launchd starts us again
        crashes(step, add=True)
        status(step, f'crashed: {type(e).__name__}: {e} (launchd restarts it)')
        raise
