#!/usr/bin/env python3
"""
UFC Savant — the upcoming cards from ESPN's public MMA feed (sports.core.api.espn.com).

Since Dec 1 2026 ufcstats.com answers with a bot check. WCE never answers or gets around a site's bot check
and never presents itself as a browser (Adam, Dec 10 2026), so the cards come from ESPN, fetched plainly, with a
User-Agent that says who we are. If ESPN ever answers with a block or a challenge instead of JSON, this stops,
keeps the last good list marked stale with the reason, and says so: nothing retries under another name.

  python3 espn.py cards       write raw/upcoming.json: the next three cards, main event first

Measured Dec 10 2026 from the Mac, with the User-Agent below: sports.core.api.espn.com answers 200 with JSON;
site.api.espn.com answers 403 "Access Denied" (it serves only browser-like User-Agents), so it is not used.

raw/upcoming.json keeps the shape build.py and the connector read, plus where it came from:
  {generated, source: 'ESPN', stale, reason, confirmed,
   espn_last_event: {id, name, date},          # the newest card ESPN dates in the past (the freshness alarm reads it)
   cards: [{id: 'espn:<event>', name, date, location,
            bouts: [{id: 'espn:<bout>', wc, f: [{id: <ufcstats id or null>, name, espn: <athlete id>}]}]}]}
A fighter's ufcstats id is filled only when exactly one fighter in raw/fighters.jsonl.gz has that name once
accents and punctuation are set aside; otherwise null (the card lists him by name, with no page link).
"""
import argparse, gzip, json, os, re, sys, time, unicodedata
from datetime import datetime, timedelta, timezone

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, 'raw')
CORE = 'https://sports.core.api.espn.com/v2/sports/mma/leagues/ufc'
UA = 'WCE-UFC-Savant/1.0 (+https://wcehoops.com)'     # who we are; never a browser's
CARDS = 3
PAUSE = 0.4                                             # seconds between requests: a few hundred a week at most


class SourceBlocked(RuntimeError):
    """The source answered with a block or a challenge page. Stop; never answer it, never retry as someone else."""


def get_json(url, tries=3):
    url = url.replace('http://', 'https://', 1)
    last = None
    for i in range(tries):
        try:
            r = requests.get(url, headers={'User-Agent': UA, 'Accept': 'application/json'}, timeout=30)
        except requests.RequestException as e:
            last = str(e)
            time.sleep(2 * (i + 1))
            continue
        kind = r.headers.get('content-type', '')
        if r.status_code in (401, 403, 429) or (r.status_code == 200 and 'json' not in kind):
            raise SourceBlocked(f'{url.split("?")[0]}: HTTP {r.status_code} {kind.split(";")[0] or "no content type"}')
        if r.status_code == 200:
            time.sleep(PAUSE)
            return r.json()
        last = f'HTTP {r.status_code}'
        time.sleep(2 * (i + 1))
    raise RuntimeError(f'{url.split("?")[0]}: {last}')


def norm(name):
    """'Jiří Procházka' and 'Jiri Prochazka' alike: no accents, no punctuation, lower case."""
    s = unicodedata.normalize('NFKD', name or '').encode('ascii', 'ignore').decode().lower()
    return ' '.join(re.sub(r'[^a-z ]', '', re.sub(r"[-.']", ' ', s)).split())


def name_index(path=os.path.join(RAW, 'fighters.jsonl.gz')):
    by = {}
    if os.path.exists(path):
        for line in gzip.open(path, 'rt'):
            f = json.loads(line)
            by.setdefault(norm(f.get('name')), []).append(f['id'])
    return by


def when(s):
    return datetime.fromisoformat(s.replace('Z', '+00:00')) if s else None


class EmptyRead(RuntimeError):
    """ESPN answered, but with nothing a good list could be made of: keep the last good one."""


def status_of(e):
    return ((e.get('status') or {}).get('type') or {})


def schedule(now, fetch=get_json, back=45, ahead=120):
    """ESPN's numbered and Fight Night UFC cards from `back` days ago to `ahead` days on, with bouts, by date.
    Left out: other events in ESPN's UFC league (Contender Series, Road to UFC: ufcstats never carries them, so
    the freshness alarm would wait for them for ever), cancelled or postponed cards, and cards with no bouts yet."""
    lo, hi = (now - timedelta(days=back)).strftime('%Y%m%d'), (now + timedelta(days=ahead)).strftime('%Y%m%d')
    listed = fetch(f'{CORE}/events?dates={lo}-{hi}&limit=100&lang=en&region=us')
    items = listed.get('items') or []
    if not items:
        raise EmptyRead(f'ESPN listed no UFC events from {lo} to {hi}')
    events = [fetch(i['$ref']) for i in items]
    keep = [e for e in events if e.get('date') and re.match(r'UFC\b', e.get('name') or '')
            and not re.search(r'CANCEL|POSTPONE', status_of(e).get('name') or '')
            and e.get('competitions')]
    return sorted(keep, key=lambda e: e['date'])


def happened(e, now):
    st = status_of(e)
    if st.get('state') in ('pre', 'in', 'post'):
        return st['state'] == 'post'
    return when(e['date']) < now - timedelta(hours=12)      # no status: by date


def card(e, names, fetch=get_json):
    bouts, location, seen = [], '', set()
    for c in sorted(e.get('competitions', []), key=lambda c: c.get('matchNumber') or 99):
        # A far-off card can list one placeholder pair several times (UFC 337, Dec 10 2026: one pair, four
        # "bouts", no rounds). A pair fights once on a card: later copies are dropped, before any fighter is read.
        pair = frozenset((x.get('athlete') or {}).get('$ref') for x in c.get('competitors', []))
        if None not in pair and len(pair) == 2:
            if pair in seen:
                continue
            seen.add(pair)
        v = (c.get('venue') or {}).get('address') or {}
        location = location or ', '.join(x for x in (v.get('city'), v.get('state') or v.get('country')) if x)
        f = []
        for comp in sorted(c.get('competitors', []), key=lambda x: x.get('order') or 9):
            ref = (comp.get('athlete') or {}).get('$ref')
            try:
                a = fetch(ref) if ref else {}
            except SourceBlocked:
                raise
            except Exception as ex:  # noqa: BLE001 — one fighter's record failing must not stale three cards
                print(f'  {e.get("name")}: a fighter could not be read ({ex}); listed as TBA')
                a = {}
            nm = a.get('fullName') or a.get('displayName') or 'TBA'
            ids = names.get(norm(nm), []) if nm != 'TBA' else []
            f.append({'id': ids[0] if len(ids) == 1 else None, 'name': nm, 'espn': str(a['id']) if a.get('id') else None})
        while len(f) < 2:
            f.append({'id': None, 'name': 'TBA', 'espn': None})
        bouts.append({'id': f'espn:{c["id"]}', 'wc': (c.get('type') or {}).get('text') or '', 'f': f})
    return {'id': f'espn:{e["id"]}', 'name': e.get('name', ''), 'date': e['date'][:10], 'location': location, 'bouts': bouts}


def cards(now=None, fetch=get_json, names=None, n=CARDS):
    """(cards, espn_last_event): the next n cards dated today or later, and the newest card dated in the past."""
    now = now or datetime.now(timezone.utc)
    names = name_index() if names is None else names
    evs = schedule(now, fetch)
    past = [e for e in evs if happened(e, now)]
    nxt = [e for e in evs if not happened(e, now)][:n]
    last = {'id': f'espn:{past[-1]["id"]}', 'name': past[-1].get('name', ''), 'date': past[-1]['date'][:10]} if past else None
    return [card(e, names, fetch) for e in nxt], last


def write_upcoming(path, got=None, error=None, now=None):
    """Write the cards, or on an error keep the last good list, marked stale with the reason."""
    now = now or datetime.now(timezone.utc)
    stamp = now.strftime('%Y-%m-%dT%H:%MZ')
    old = json.load(open(path)) if os.path.exists(path) else {}
    if error is None:
        cs, last = got
        out = {'generated': stamp, 'source': 'ESPN', 'stale': False, 'reason': None, 'confirmed': stamp,
               'espn_last_event': last, 'cards': cs}
    else:
        out = dict(old, generated=old.get('generated') or stamp, stale=True, reason=error,
                   confirmed=old.get('confirmed'), cards=old.get('cards', []))
        out.setdefault('source', old.get('source') or 'ufcstats.com')
    with open(path, 'w') as fh:
        json.dump(out, fh, separators=(',', ':'), ensure_ascii=False)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('what', choices=['cards'])
    ap.add_argument('--out', default=os.path.join(RAW, 'upcoming.json'))
    a = ap.parse_args(argv)
    try:
        got = cards()
        had = [c for c in ((json.load(open(a.out)) if os.path.exists(a.out) else {}).get('cards') or [])
               if (c.get('date') or '') >= datetime.now(timezone.utc).strftime('%Y-%m-%d')]
        if not got[0] and had:
            raise EmptyRead(f'ESPN lists no next card, while the last good list had {len(had)} still to come')
        out = write_upcoming(a.out, got=got)
    except SourceBlocked as e:
        out = write_upcoming(a.out, error=f'source blocked: {e}')
    except Exception as e:  # noqa: BLE001 — any failure keeps the last good list
        out = write_upcoming(a.out, error=f'{type(e).__name__}: {e}')
    n = len(out['cards'])
    if out['stale']:
        print(f'upcoming: kept the last good list ({n} cards), marked stale: {out["reason"]}')
    else:
        print(f'upcoming: {n} cards from ESPN, {sum(len(c["bouts"]) for c in out["cards"])} bouts; '
              f'newest past card {(out["espn_last_event"] or {}).get("date")}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
