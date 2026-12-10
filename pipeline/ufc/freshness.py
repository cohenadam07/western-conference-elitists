#!/usr/bin/env python3
"""
UFC Savant's freshness alarm: are the fights on file as new as the cards ESPN says have happened?

Reads two committed files (no network): raw/fights.jsonl.gz (the newest fight on file with its stats: a card
whose fights never came in does not count) and
raw/upcoming.json (written by espn.py on every refresh: espn_last_event, the newest card ESPN dates in the past,
and `confirmed`, when ESPN was last read). Exit 1, with a ::error:: line, when
  - a card ESPN dated more than DAYS days ago is not on file (the fights stopped updating), or
  - ESPN has not been read for STALE_H hours (the refresh stopped running, or its reads keep failing), or
  - ESPN lists no finished card at all in the 45 days it is asked about.
ESPN's dates are UTC and ufcstats' are local, so a late American card can be a day apart: one day of slack.
On a runner the reason also goes to $RUNNER_TEMP/control-room-detail, which the Control Room shows.
The refresh's own light turns amber when ufcstats.com answers with a bot check, and an amber run still counts
as a run, so only this alarm says how far behind the fights are.

  python3 pipeline/ufc/freshness.py
"""
import gzip, json, os, sys
from datetime import date, datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
DAYS = 4          # a Saturday card is on file by the Monday refresh; Wednesday's catches corrections
STALE_H = 8 * 24  # the refresh runs Monday and Wednesday: five days is the longest gap between two


def newest_on_file(path):
    best = None
    for line in gzip.open(path, 'rt'):
        f = json.loads(line)
        d = f.get('date')
        if d and f.get('stats') and (best is None or d > best):
            best = d
    return best


def judge(on_file, upcoming, now):
    """(ok, message). on_file: newest event date on file (YYYY-MM-DD); upcoming: raw/upcoming.json's content."""
    conf = upcoming.get('confirmed')
    if not conf:
        return False, 'ESPN has never been read: raw/upcoming.json has no confirmed time'
    age_h = (now - datetime.fromisoformat(conf.replace('Z', '+00:00'))).total_seconds() / 3600
    if age_h > STALE_H:
        return False, f'ESPN last read {age_h / 24:.0f} days ago ({conf}): the refresh has stopped, or every read failed'
    last = upcoming.get('espn_last_event') or {}
    happened = last.get('date')
    if not happened:
        return False, 'ESPN listed no finished UFC card in the last 45 days: its feed or our reading of it has changed'
    if on_file and (date.fromisoformat(happened) - date.fromisoformat(on_file)).days > 1:
        behind = (now.date() - date.fromisoformat(happened)).days
        if behind > DAYS:
            return False, (f'{last.get("name")} ({happened}) is not on file: the newest fights are from {on_file}. '
                           f'ufcstats.com may be blocking us; see the refresh light')
    return True, f'fights on file through {on_file}; newest card ESPN dates in the past: {happened or "none"}'


def main():
    on_file = newest_on_file(os.path.join(HERE, 'raw', 'fights.jsonl.gz'))
    up = json.load(open(os.path.join(HERE, 'raw', 'upcoming.json')))
    ok, msg = judge(on_file, up, datetime.now(timezone.utc))
    print(msg if ok else f'::error::{msg}')
    if not ok and os.environ.get('RUNNER_TEMP'):
        with open(os.path.join(os.environ['RUNNER_TEMP'], 'control-room-detail'), 'w') as fh:
            fh.write(msg[:300])
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
