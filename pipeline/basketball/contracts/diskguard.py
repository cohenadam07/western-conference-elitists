"""diskguard.py — call before any heavy step: stop cleanly if free disk space is under the floor.

    from diskguard import guard
    guard('ESPN contract pull')          # exits with a clear message under 15 GB free

The Mac has 8 GB of memory and a small disk; a full disk mid-write corrupts caches and checkpoints.
Floor: 15 GB (Adam, Nov 23 2026) for builds and every other heavy step. CT_MIN_FREE_GB overrides it: the two launchd
pulls (launchd/com.wce.contracts.*.plist) set 8, since they write under 1 GB in total (Adam, Nov 24 2026)."""
import os
import shutil
import sys

FLOOR_GB = float(os.environ.get('CT_MIN_FREE_GB', 15))


HERE = os.path.dirname(os.path.abspath(__file__))


def write_paths():
    """The folders the contract steps write to: this checkout (public/contracts, the step outputs) and the cache
    (GM_CACHE). Until Dec 18 2026 the guard read the home folder's disk, the Mac's internal one, so once the cache and
    the bot's checkout moved to the WCE SSD it stopped every run on a disk nothing was written to (Dec 16-18: 3-6 GB
    free there, 1.6 TB on the SSD)."""
    paths = [os.path.realpath(HERE)]
    if os.environ.get('GM_CACHE'):
        paths.append(os.path.realpath(os.environ['GM_CACHE']))
    return paths


def free_gb(path=None):
    """Free space in GB on the given path's disk; with none, the least free of every disk the steps write to."""
    paths = [path] if path else write_paths()
    return min(shutil.disk_usage(_existing(p)).free for p in paths) / 1e9


def _existing(p):
    while not os.path.exists(p) and os.path.dirname(p) != p:
        p = os.path.dirname(p)
    return p


def guard(step, path=None):
    free = free_gb(path)
    if free < FLOOR_GB:
        sys.exit(f'STOPPED before "{step}": {free:.1f} GB free on disk, under the {FLOOR_GB:.0f} GB floor. '
                 f'Free some space and run it again; nothing was written.')
    return free


def wait_for_space(step, recheck_s=1800, alert_after_s=7200, on_pause=None, on_long_pause=None, on_resume=None,
                   path=None):
    """Like guard(), but for a long background pull: under the floor it pauses, rechecks every 30 minutes and carries
    on once there is room (Adam, Nov 24 2026). on_long_pause fires once if the pause passes two hours."""
    import time
    free = free_gb(path)
    if free >= FLOOR_GB:
        return free
    began, alerted = time.time(), False
    if on_pause:
        on_pause(f'paused before "{step}": {free:.1f} GB free, under the {FLOOR_GB:.0f} GB floor; rechecking every '
                 f'{recheck_s // 60} minutes')
    while free < FLOOR_GB:
        time.sleep(recheck_s)
        free = free_gb(path)
        if free < FLOOR_GB and not alerted and time.time() - began >= alert_after_s and on_long_pause:
            alerted = True
            on_long_pause(f'paused for disk over {alert_after_s // 3600} hours: {free:.1f} GB free, '
                          f'under the {FLOOR_GB:.0f} GB floor')
    if on_resume:
        on_resume(f'resumed: {free:.1f} GB free after {(time.time() - began) / 60:.0f} minutes paused')
    return free


if __name__ == '__main__':
    print(f'{free_gb():.1f} GB free (floor {FLOOR_GB:.0f} GB)')
    guard(' '.join(sys.argv[1:]) or 'check')
