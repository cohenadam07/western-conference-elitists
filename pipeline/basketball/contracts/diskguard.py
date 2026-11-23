"""diskguard.py — call before any heavy step: stop cleanly if free disk space is under the floor.

    from diskguard import guard
    guard('ESPN contract pull')          # exits with a clear message under 15 GB free

The Mac has 8 GB of memory and a small disk; a full disk mid-write corrupts caches and checkpoints.
Floor: 15 GB (Adam, Nov 23 2026). Override with CT_MIN_FREE_GB only for a test."""
import os
import shutil
import sys

FLOOR_GB = float(os.environ.get('CT_MIN_FREE_GB', 15))


def free_gb(path=os.path.expanduser('~')):
    return shutil.disk_usage(path).free / 1e9


def guard(step, path=os.path.expanduser('~')):
    free = free_gb(path)
    if free < FLOOR_GB:
        sys.exit(f'STOPPED before "{step}": {free:.1f} GB free on disk, under the {FLOOR_GB:.0f} GB floor. '
                 f'Free some space and run it again; nothing was written.')
    return free


if __name__ == '__main__':
    print(f'{free_gb():.1f} GB free (floor {FLOOR_GB:.0f} GB)')
    guard(' '.join(sys.argv[1:]) or 'check')
