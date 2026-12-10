"""page_refresh.py — read a set of saved Basketball-Reference pages again, all or nothing (B30, B67, B83).

The executive pages (gm/br_execs.py) and the coach pages (coaching/br_coaches.py) are saved once and never read
again: a page that is on disk is returned from disk, so a mid-season firing or hire never arrives (Washington's and
Sacramento's December coaching changes; executives 21 days behind the games on Dec 9 2026). A refresh fetches every
page into a fresh folder beside the cache, checks every one, and only then moves them over the saved copies. The copies
they replace are kept in <cache>.before (the back-out; the previous refresh's are replaced). Any failure leaves the cache
exactly as it was:

  - a page that does not come back (an error, a 403 or 429, the Basketball-Reference hold),
  - a page that is short, says it was rate limited, or does not parse the way the saved one did,
  - an index that has lost anyone the saved index had.

Exit codes for the callers: 0 refreshed, 1 a check failed, 3 Basketball-Reference refused or is held (as the Contract
tab's refresh: its scheduler holds the job rather than retry).
"""
import os
import re
import shutil
import time

HERE = os.path.dirname(os.path.abspath(__file__))
OK, FAILED, REFUSED = 0, 1, 3
STOP_AFTER = 5          # problems before a refresh stops asking: any one means nothing is replaced
LIMITED = re.compile(r'rate.?limit|too many requests', re.I)


def fresh_dir(cache):
    """An empty folder beside the cache (the same disk, so moving a page in is a rename)."""
    d = os.path.realpath(cache).rstrip('/') + '.fresh'
    if os.path.isdir(d):
        shutil.rmtree(d)            # a failed refresh's pages: kept until the next attempt, for a look
    os.makedirs(d)
    return d


def page_problem(body, min_bytes):
    """Why a fetched page cannot replace the saved one, or None."""
    if body is None:
        return 'not fetched'
    if isinstance(body, bytes):
        body = body.decode('utf-8', 'replace')
    if len(body.encode('utf-8')) < min_bytes:
        return f'only {len(body)} bytes'
    if LIMITED.search(body[:5000]):
        return 'a rate-limit page'
    if '</html>' not in body[-2000:].lower():
        return 'cut short (no </html>)'
    return None


def lost(old_ids, new_ids):
    """Ids the saved index had that the fresh one does not (people do not leave Basketball-Reference's index)."""
    return sorted(set(old_ids) - set(new_ids))


def swap_in(cache, fresh, names):
    """Move each fresh file over its saved copy, after copying the saved copies to <cache>.before."""
    cache = os.path.realpath(cache)
    keep = cache.rstrip('/') + '.before'
    if os.path.isdir(keep):
        shutil.rmtree(keep)
    os.makedirs(keep)
    for n in names:
        if os.path.exists(os.path.join(cache, n)):
            shutil.copy2(os.path.join(cache, n), os.path.join(keep, n))
    for n in names:
        os.replace(os.path.join(fresh, n), os.path.join(cache, n))
    if not os.listdir(fresh):
        os.rmdir(fresh)
    return keep


def season_end_year(today=None):
    """The season in progress (or the next, from July), as its end year: 2027 for 2026-27."""
    t = time.localtime() if today is None else today
    return t.tm_year + (1 if t.tm_mon >= 7 else 0)


def report(label, problems, fetched, held=False):
    if problems:
        print(f'{label} refresh: {len(problems)} problem(s), nothing replaced' + (' (Basketball-Reference refused or is held)' if held else ''))
        for p in problems[:15]:
            print('  ' + p)
        return REFUSED if held else FAILED
    print(f'{label} refresh: {fetched} pages read again and swapped in')
    return OK
