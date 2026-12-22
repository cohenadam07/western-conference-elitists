"""schedule.py — when the contracts refresh is due (schedule.json): every night at 10:40 PM Eastern, and every three hours
in the dated busy windows.

    python3 schedule.py           what it would do now, and the next runs

A scheduled time is run once: a wake with a success since the latest scheduled time is not due. A wake within the grace of
that time runs. A later wake (the Mac slept, or the run failed) runs if the next scheduled time is at least late_hours away
and otherwise waits for it, saying so (refresh.sh tells the Control Room, so the light is not late for a wait it chose).
"""
import datetime as dt
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = json.load(open(os.path.join(HERE, 'schedule.json')))
RUN, WAIT, NOT_DUE = 'run', 'wait', 'not due'


def _at(day, hhmm):
    return dt.datetime.combine(day, dt.time(*map(int, hhmm.split(':'))))


def window(day, cfg=CONFIG):
    """The busy window a day is in, or None."""
    iso = day.isoformat()
    return next((w for w in cfg['windows'] if w['start'] and w['start'] <= iso <= w['end']), None)


def slots(day, cfg=CONFIG):
    """The scheduled runs of one day."""
    return sorted(_at(day, t) for t in [cfg['nightly']] + (cfg['extra_times'] if window(day, cfg) else []))


def around(now, cfg=CONFIG):
    """(the latest scheduled time at or before now, the next one after it)."""
    s = [x for k in (-1, 0, 1) for x in slots(now.date() + dt.timedelta(days=k), cfg)]
    return max(x for x in s if x <= now), min(x for x in s if x > now)


def decide(now, last, cfg=CONFIG):
    """-> (RUN | WAIT | NOT_DUE, why). `last`: the last success (ISO, Eastern) or None."""
    if not last:
        return RUN, 'first run'
    prev, nxt = around(now, cfg)
    last = dt.datetime.fromisoformat(last)
    if last >= prev:
        return NOT_DUE, f"ran {last:%b %-d %H:%M}, after the {prev:%H:%M} run; next {nxt:%b %-d %H:%M}"
    w = window(prev.date(), cfg)
    if now - prev <= dt.timedelta(minutes=cfg['grace_minutes']):
        return RUN, f'{w["name"]}, {prev:%H:%M}' if w and prev != _at(prev.date(), cfg['nightly']) else f'nightly, {prev:%b %-d}'
    gap = (nxt - now).total_seconds() / 3600
    if gap >= cfg['late_hours']:
        return RUN, f"late: missed {prev:%b %-d %H:%M}, next is {gap:.1f} hours away"
    return WAIT, f"missed {prev:%b %-d %H:%M}; waiting for {nxt:%b %-d %H:%M}, {gap:.1f} hours away"


def unset(today, cfg=CONFIG):
    """Windows whose dates are still to be announced, once it is time to ask."""
    return [w['name'] for w in cfg['windows'] if not w['start'] and today.isoformat() >= w.get('ask_from', '9999')]


if __name__ == '__main__':
    now = dt.datetime.now()
    p = os.path.join(HERE, 'out', 'refresh_last.json')
    print(*decide(now, json.load(open(p)).get('success_at') if os.path.exists(p) else None), sep=': ')
    s = sorted(x for k in range(3) for x in slots(now.date() + dt.timedelta(days=k)) if x > now)
    print('next:', ', '.join(f'{x:%a %b %-d %H:%M}' for x in s[:4]))
