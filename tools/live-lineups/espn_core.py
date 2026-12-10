"""ESPN's core data API (sports.core.api.espn.com) for the Live Lineups Mac tools, read plainly under our own name.

Adam's rule (Dec 2026): plain requests at a polite pace. If an address refuses the honest name, stop and write it down.
No other names. So every request here carries the User-Agent below and nothing else; a refusal (401, 403, 429, or a
200 that is not JSON, i.e. a challenge page) raises Refused, and the tool stops and says so. Nothing retries under
another name, and no browser name is ever sent.

Measured Dec 10 2026 from the Mac with this User-Agent: sports.core.api.espn.com answers 200 with JSON;
site.api.espn.com (the summary the tools used to read with a desktop-Chrome string) answers 403 "Access Denied".

The core API is hypermedia: an event links its competition, and the competition links status, competitors, scores,
rosters, per-player statistics and the plays. What one game costs, in requests:
  plays(gid)              2   the event, then plays?limit=1000, which holds a whole game (436-583 plays measured)
  final_box(gid, team)    ~40 the event, status, 2 scores, 2 teams, 2 rosters, then one statistics read per player who
                              played on either side and one athlete read (his full name) per player who played for
                              `team`: 36-42 measured on five games, about 40 seconds at the pace below
site.api's summary was one request for all of it.

curl, not urllib: python.org's certificates fail on this Mac (the reason the tools always shelled out to curl).
"""
import json, subprocess, time

BASE = 'https://sports.core.api.espn.com/v2/sports/basketball/leagues/mens-college-basketball'
UA = 'WCE-Live-Lineups/1.0 (+https://wcehoops.com)'   # who we are; never a browser's
PAUSE = 1.0                                           # seconds between requests
_last = [0.0]
SENT = []                                             # every URL requested this run, in order


class Refused(RuntimeError):
    """ESPN answered the honest name with a refusal or a challenge. Stop; never answer it, never retry as someone else."""


def get_json(url, tries=3):
    url = url.replace('http://', 'https://', 1)
    last = None
    for i in range(tries):
        wait = PAUSE - (time.time() - _last[0])
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.time(); SENT.append(url)
        r = subprocess.run(['curl', '-sS', '--max-time', '30', '-A', UA, '-H', 'Accept: application/json',
                            '-w', '\n%{http_code} %{content_type}', url], capture_output=True, text=True)
        if r.returncode != 0:                         # network trouble, not a refusal: same name, after a pause
            last = f'curl exit {r.returncode}: {r.stderr.strip()[:200]}'
            time.sleep(2 * (i + 1)); continue
        body, _, tail = r.stdout.rpartition('\n')
        code, _, kind = tail.partition(' ')
        if code in ('401', '403', '429') or (code == '200' and 'json' not in kind):
            raise Refused(f'{url.split("?")[0]} answered HTTP {code} {kind.split(";")[0] or "(no content type)"} to '
                          f'User-Agent "{UA}". Stopped; nothing is retried under another name.')
        if code == '200':
            return json.loads(body)
        last = f'HTTP {code}'
        if code.startswith('4'):                      # 404 and the like: no point asking again
            break
        time.sleep(2 * (i + 1))
    raise RuntimeError(f'{url.split("?")[0]}: {last}')


def ref(o):
    """A $ref link without its ?lang=en&region=us tail, so sub-paths can be appended."""
    return o['$ref'].split('?')[0].replace('http://', 'https://', 1)


def competition(gid):
    """The event's competition: id, date, competitors [{id, homeAway, winner, $refs}], and $refs for the rest."""
    ev = get_json(f'{BASE}/events/{gid}')
    return ev['competitions'][0]


def plays(gid, comp=None):
    """Every play, in ESPN's order, shaped like site.api's summary plays where the tools read them:
    type.text, period.number, clock.displayValue, text, team ($ref here, not an id), homeScore/awayScore."""
    url = ref(comp or competition(gid)) + '/plays?limit=1000'
    d = get_json(url); items = list(d.get('items', []))
    for page in range(2, (d.get('pageCount') or 1) + 1):
        items += get_json(f'{url}&page={page}').get('items', [])
    return items


def status(comp):
    """{clock, displayClock, period, type: {id, name, state, completed, description, detail, shortDetail}}."""
    return get_json(ref(comp['status']))


def competitors(comp):
    """[{id, homeAway, score (int), abbreviation}] in ESPN's order (home first)."""
    out = []
    for c in comp['competitors']:
        score = get_json(ref(c['score']))
        team = get_json(ref(c['team']))
        out.append({'id': c['id'], 'homeAway': c.get('homeAway'), 'score': int(round(score['value'])),
                    'abbreviation': team.get('abbreviation')})
    return out


def box(comp, team_id, names=True):
    """One side's box score, minutes and points for every player who played: {athleteId: (name, MIN, PTS)}.
    MIN is ESPN's whole-number box minutes, as site.api's box showed them. name is ESPN's full display name when
    names=True (one more request per player), otherwise the roster's short form ('D. Reid')."""
    c = next(x for x in comp['competitors'] if x['id'] == str(team_id))
    out = {}
    for e in get_json(ref(c['roster'])).get('entries', []):
        if e.get('didNotPlay'):
            continue
        cats = {k['name']: {s['name']: s for s in k.get('stats', [])} for k in get_json(ref(e['statistics']))['splits']['categories']}
        mins = cats.get('general', {}).get('minutes', {}).get('value') or 0
        pts = cats.get('offensive', {}).get('points', {}).get('value') or 0
        name = get_json(ref(e['athlete']))['displayName'] if names else e.get('displayName')
        out[str(e['playerId'])] = (name, int(round(mins)), int(round(pts)))
    return out


def final_box(gid, team_id):
    """What final_check.py reads: status, both competitors, and both sides' box (full names for team_id's side)."""
    comp = competition(gid)
    return {'status': status(comp), 'competitors': competitors(comp),
            'box': {c['id']: box(comp, c['id'], names=c['id'] == str(team_id)) for c in comp['competitors']}}
