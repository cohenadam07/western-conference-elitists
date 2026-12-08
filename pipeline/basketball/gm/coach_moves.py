"""
coach_moves.py — every change of NBA head coach from 1996-97, with the hire and the departure dated from a source
(bug squash wave 4, Dec 2026: B27, B34, B35).

    python3 coach_moves.py        # -> out/coach_moves.json and a summary; exit 1 when the check fails

What a change is. The Coaching Savant's game-level tenures (public/bcs/data/coaches.json) name the head coach of
record of every team-game from 1996-97. A spell is one man's unbroken run of games at a team; a change is where the
next spell at the team is another man's. An acting coach (coaching/registry.py HC_FIXES, `acting_for`: a fill-in
while the head coach is out, Kenny Atkinson for Steve Kerr on Feb 12, 2024) is never a spell: the head coach of record
keeps those games, and a fill-in is not a hire (B27, option C; REVIEW: decided by Claude (chat) on Adam's behalf,
Dec 8 2026). A named interim after a firing or a resignation is a head coach of record: his run is a spell and his
appointment a hire.

Hires (B35). A spell's hire is the first hire or appointment of him by that team that a source dates, from 30 days
before his predecessor's last game to the day after his own first game. Failing that it is his first game, flagged
"date estimated". Until Dec 2026 every hire was dated on the first game (Mike Brown's Knicks hire on Oct 22, 2025,
not in July), which could hand a summer hire to the wrong GM, and the Coaching Savant's stints merged an acting stint
into the next real one (Jacque Vaughn's Brooklyn hire read Feb 28, 2022, three games he coached for Steve Nash).

Departures (B34). A spell's end is a departure a source dates, from the day before his last game to the day after his
successor's first (to today for the last spell at a team: the coaching registry runs some weeks behind). Kinds: fired,
mutual (a parting announced as mutual), reassigned, released, resigned, retired, suspended, leave, transition (a move
to another job at the club). With no source: an interim's run ends when his successor is hired ("interim ended"), and
anyone else's is "not sourced", dated the day after his last game. Only fired, mutual and reassigned are GM
decisions ("coach firing"); an unsourced departure is not graded, because the registry's games cannot tell a firing
from a resignation, an illness (Gregg Popovich, Nov 2024) or a leave (Chauncey Billups, Oct 2025).
Until Dec 2026 firings came from the coach pages alone, through a pattern that missed any line with words after the
team name ("(Parties mutually agreed to part ways.)"), and those pages list almost nothing after 2021: 14 firings
since 2019-20, none in 2021-22 and none after February 2024.

Sources, in this order when two date one move: Basketball-Reference's coach pages (their transactions, carried in
coaches.json), its season transaction pages (ledger.paragraphs(): the pages cached in out/br_tx.json on the Mac, the
facts parsed from them in the cloud; they run past the coach pages' Oct 27 cache), and ESPN's transactions
(out/espn_tx.json; a line names the coach, so it is matched by surname at the team in the window). Nothing here fetches.

The check: every change of head coach in the registry has exactly one hire and exactly one departure.
"""
import collections
import datetime as dt
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'out')
REPO = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
COACHES = os.path.join(REPO, 'public', 'bcs', 'data', 'coaches.json')
BR = 'https://www.basketball-reference.com'

FEEDS = ('br_coach', 'br_season', 'espn')          # priority when two sources date one move
HIRE_KINDS = ('hired', 'interim')
DEPART_KINDS = ('fired', 'mutual', 'reassigned', 'released', 'resigned', 'retired', 'suspended', 'leave', 'transition')
FIRING_KINDS = ('fired', 'mutual', 'reassigned')   # a GM decision: graded as a "coach firing"
HIRE_BEFORE = 30                                   # a hire can be dated this many days before the predecessor's last game
OPENING_OFFSEASON = 200                            # days before an opening-season spell's first game a predecessor's exit counts
SUFFIX = {'jr', 'sr', 'ii', 'iii', 'iv'}
NOT_NBA = re.compile(r'g league|nbagl|d-league|development league|affiliate|summer league|wolves \(|capital city|santa cruz|wnba', re.I)


OWNER_NOTE = "the same announcement let the head of basketball operations go: an owner's decision, credited to no GM"


def owner_line(move):
    """Did the announcement of this move also let the team's head of basketball operations go (Denver, Apr 8 2025:
    "Fired head coach Michael Malone and general manager Calvin Booth. Named David Adelman interim head coach.")? Then
    the move is the owner's, not the outgoing GM's, though he was still in charge that day (REVIEW: decided by Claude on
    Adam's behalf, Dec 8 2026; the alternative credits the GM in charge, as any other move)."""
    line = (move or {}).get('line') or (move or {}).get('text') or ''
    return bool(re.search(r'\b(fired|dismissed|relieved|released)\b[^.;]*\b(general manager|president of basketball operations|head of basketball operations)\b',
                          line, re.I))


def shift(d, days):
    return (dt.date.fromisoformat(d) + dt.timedelta(days=days)).isoformat()


def norm(s):
    import unicodedata
    s = unicodedata.normalize('NFD', s or '')
    s = ''.join(c for c in s if unicodedata.category(c) != 'Mn').lower()
    return re.sub(r'\s+', ' ', re.sub(r'[^a-z ]', ' ', s.replace('-', ' '))).strip()


def surname(name):
    t = [x for x in norm(name).split() if x not in SUFFIX]
    return t[-1] if t else ''


def names_in(name, text):
    """Does a feed's line name this coach? His surname as a word (ESPN writes "Greg Popovich", "JJ Redick")."""
    s = surname(name)
    return bool(s) and re.search(r'\b' + re.escape(s) + r'\b', norm(text)) is not None


# ------------------------------------------------------------------ the sources, as dated events
def br_coach_events(coaches, team_of_name):
    """Basketball-Reference's coach-page transactions: "Fired as Head Coach by the Brooklyn Nets." and the like."""
    ev = []
    pats = [(r'^(Hired|Appointed) (?:as )?(Interim )?Head Coach by (?:the )?(.+?)\.(.*)$', None),
            (r'^Fired as Head Coach by (?:the )?(.+?)\.(.*)$', 'fired'),
            (r'^Reassigned from Head Coach role by (?:the )?(.+?)\.(.*)$', 'reassigned'),
            (r'^Released from contract as Head Coach by (?:the )?(.+?)\.(.*)$', 'released'),
            (r'^Released by (?:the )?(.+?)\.(.*)$', 'released'),
            (r'^Resigns as Head Coach (?:of|for) (?:the )?(.+?)\.(.*)$', 'resigned'),
            (r'^Retired as (?:Player/)?Head Coach (?:of|for) (?:the )?(.+?)\.(.*)$', 'retired')]
    for slug, c in coaches.items():
        for d, t in c.get('transactions') or []:
            if not d:
                continue
            for p, kind in pats:
                m = re.match(p, t)
                if not m:
                    continue
                if kind is None:
                    name, rest = m.group(3), m.group(4)
                    k = 'interim' if m.group(2) or 'interim' in rest.lower() else 'hired'
                else:
                    name, rest = m.group(1), m.group(2)
                    k = 'mutual' if kind == 'fired' and re.search(r'mutual|part ways', rest, re.I) else kind
                team = team_of_name(name, d)
                if team:
                    ev.append({'feed': 'br_coach', 'date': d, 'team': team, 'kind': k, 'coach': slug, 'text': t,
                               'source': f'{BR}/coaches/{slug}.html'})
                break
    return ev


def br_season_events(rows, team_of_name):
    """Basketball-Reference's season transaction pages (ledger.paragraphs(): the page, or in the cloud its parsed
    facts): "The Washington Wizards fired Brian Keefe as Head Coach.", "Rick Carlisle resigns as Head Coach for Dallas
    Mavericks." The coach is the page's link where the markup is here, else his name in the line; a month-only date
    ("July ?, 1986") is no date for a move."""
    ev = []
    for r in rows:
        t = r.get('text') or ''
        if 'Head Coach' not in t or r.get('approx') or not r.get('date'):
            continue
        m = re.match(r'^The (.+?) (fired|hired|appointed|reassigned|released|named|promoted) (.*?) ?as (?:the )?(Interim )?Head Coach\.?(.*)$', t)
        m2 = re.match(r'^(.+?) (resigns|retires|retired) as Head Coach (?:for|of) (?:the )?(.+?)\.(.*)$', t)
        if m:
            team_name, verb, who, rest = m.group(1), m.group(2), m.group(3), (m.group(4) or '') + m.group(5)
            if verb == 'fired':
                kind = 'mutual' if re.search(r'mutual|part ways', rest, re.I) else 'fired'
            elif verb in ('reassigned', 'released'):
                kind = verb
            else:
                kind = 'interim' if 'interim' in rest.lower() else 'hired'
        elif m2:
            who, team_name, kind = m2.group(1), m2.group(3), 'resigned' if m2.group(2) == 'resigns' else 'retired'
        else:
            continue
        lk = re.search(r'href="/coaches/([a-z0-9]+)\.html"', r.get('html') or '')
        team = team_of_name(team_name, r['date'])
        if team and (lk or who.strip()):
            ev.append({'feed': 'br_season', 'date': r['date'], 'team': team, 'kind': kind, 'coach': lk.group(1) if lk else None,
                       'who': who, 'text': t, 'source': r.get('source')})
    return ev


def espn_kind(c):
    """One clause of an ESPN transaction line -> the kind of coaching move it is, or None."""
    low = c.lower()
    if 'coach' not in low or NOT_NBA.search(c) or 'associate head coach' in low:
        return None
    if 'assistant' in low and 'head coach' not in low:
        return None
    if re.search(r'\bfined\b|\bretained\b|will be retained|remove[sd]? the interim|contract extension|\bextension\b|\bextended\b', low) \
            and not re.search(r'\b(fired|dismissed|relieved)\b', low):
        return None
    if re.search(r'mutual|part(ed)? ways', low):
        return 'mutual'
    if re.search(r'\b(fired|dismissed|relieved|terminated|released)\b', low):
        return 'fired'
    if re.search(r'resign|step(ped|s)? down', low):
        return 'resigned'
    if re.search(r'\bretire', low):
        return 'retired'
    if re.search(r'\bsuspend', low):
        return 'suspended'
    if re.search(r'leave of absence|\bon leave\b|\bleave\b', low):
        return 'leave'
    if re.search(r'transition', low):
        return 'transition'
    if re.search(r'\b(named|hired|hiring|promoted|appointed)\b', low):
        return 'interim' if 'interim' in low else 'hired'
    return None


def espn_events(rows, fr):
    """ESPN's transactions: "Fired head coach Michael Malone and general manager Calvin Booth. Named David Adelman
    interim head coach." One event per clause; the coach is matched by surname when a move is looked up."""
    ev = []
    for r in rows:
        if 'coach' not in (r.get('text') or '').lower():
            continue
        team = fr(r['team'], r['date'])
        if not team:
            continue
        for c in re.split(r';\s*|(?<=[a-z]{2})\.\s+(?=[A-Z])', r['text']):
            k = espn_kind(c)
            if k:
                ev.append({'feed': 'espn', 'date': r['date'], 'team': team, 'kind': k, 'coach': None, 'text': c.strip(), 'line': r['text'],
                           'source': r.get('source')})
    return ev


# ------------------------------------------------------------------ spells and moves
def spells(tenures, fr):
    """The registry's tenures (one row per coach-team-season) -> each man's unbroken runs at a team, in order. Acting
    stints (acting_for) are skipped: those games are the head coach of record's."""
    by = collections.defaultdict(list)
    for t in tenures:
        if t.get('acting_for') or not t.get('first'):
            continue
        by[fr(t['team'], t['first']) or t['team']].append(t)
    out = []
    for team, ts in sorted(by.items()):
        ts.sort(key=lambda t: (t['first'], t.get('order') or 0))
        run = []
        for t in ts:
            if run and run[-1]['coach'] == t['coach']:
                s = run[-1]
                s['last'] = max(s['last'], t['last'])
                if t['season'] not in s['seasons']:
                    s['seasons'].append(t['season'])
                s['g'] += t.get('g') or 0
            else:
                run.append({'team': team, 'reg_team': t['team'], 'coach': t['coach'], 'first': t['first'], 'last': t['last'],
                            'seasons': [t['season']], 'g': t.get('g') or 0})
        for i, s in enumerate(run):
            s['prev'] = run[i - 1]['coach'] if i else None
            s['prev_last'] = run[i - 1]['last'] if i else None
            s['next'] = run[i + 1]['coach'] if i + 1 < len(run) else None
            s['next_first'] = run[i + 1]['first'] if i + 1 < len(run) else None
        out += run
    return out


def _pick(cands):
    return min(cands, key=lambda e: (FEEDS.index(e['feed']), e['date'])) if cands else None


def _is(e, slug, name):
    return e['coach'] == slug if e['coach'] else names_in(name, e.get('who') or e['text'])


def moves(sp, events, name_of, today):
    """Each spell with its hire and its departure. -> list of {'team', 'coach', 'name', 'first', 'last', 'seasons',
    'prev', 'next', 'hire': {...} or None, 'departure': {...} or None}."""
    by_team = collections.defaultdict(list)
    for e in events:
        by_team[e['team']].append(e)
    earlier = collections.defaultdict(list)            # (team, coach) -> his earlier spells' last games there
    opening = min((s['seasons'][0] for s in sp), default=None)    # the games' first season (1996-97)
    out = []
    for s in sorted(sp, key=lambda s: (s['team'], s['first'])):
        nm = name_of(s['coach'])
        ev = [e for e in by_team[s['team']] if _is(e, s['coach'], nm)]
        lo = shift(s['prev_last'], -HIRE_BEFORE) if s['prev_last'] else '0000-00-00'
        for x in earlier[(s['team'], s['coach'])]:
            lo = max(lo, shift(x, 1))
        gone = [e['date'] for e in ev if e['kind'] in DEPART_KINDS and e['date'] < s['first']]
        if gone and not s['prev_last']:
            lo = max(lo, max(gone))                    # the team's first spell in the data: after his last departure from it
        h = _pick([e for e in ev if e['kind'] in HIRE_KINDS and lo <= e['date'] <= shift(s['first'], 1)])
        hire = None
        if h:
            hire = {'date': h['date'], 'kind': h['kind'], 'estimated': False, 'feed': h['feed'], 'text': h['text'], 'line': h.get('line'), 'source': h['source']}
        elif s['prev'] or s['seasons'][0] != opening or any(
                e['kind'] in DEPART_KINDS and shift(s['first'], -OPENING_OFFSEASON) <= e['date'] < s['first']
                for e in by_team[s['team']] if not _is(e, s['coach'], nm)):
            hire = {'date': s['first'], 'kind': 'hired', 'estimated': True, 'feed': None, 'text': None, 'source': None}
        # (a spell the games open with and no source dates: an incumbent, hired before 1996-97, so no hire here, unless
        # a source has the team losing another coach that offseason: Johnny Davis, Philadelphia 1996, after John Lucas was
        # fired on May 13. An expansion club's first coach has no predecessor either, but he is a hire: Bernie
        # Bickerstaff, Charlotte 2004)
        hi = shift(s['next_first'], 1) if s['next_first'] else today
        d = _pick([e for e in ev if e['kind'] in DEPART_KINDS and shift(s['last'], -1) <= e['date'] <= hi])
        dep = None
        if d:
            dep = {'date': d['date'], 'kind': d['kind'], 'estimated': False, 'feed': d['feed'], 'text': d['text'], 'line': d.get('line'), 'source': d['source']}
        elif s['next']:
            dep = {'date': shift(s['last'], 1), 'kind': 'interim ended' if hire and hire['kind'] == 'interim' else 'not sourced',
                   'estimated': True, 'feed': None, 'text': None, 'source': None}
        earlier[(s['team'], s['coach'])].append(s['last'])
        out.append({'team': s['team'], 'reg_team': s['reg_team'], 'coach': s['coach'], 'name': nm, 'first': s['first'], 'last': s['last'],
                    'seasons': s['seasons'], 'g': s['g'], 'prev': s['prev'], 'next': s['next'], 'next_first': s['next_first'], 'hire': hire, 'departure': dep})
    # an interim's run ends when his successor is hired: date it so
    hires = {(m['team'], m['first']): m['hire'] for m in out}
    for m in out:
        dp = m['departure']
        if dp and dp['kind'] == 'interim ended' and m['next_first']:
            h = hires.get((m['team'], m['next_first']))
            if h and not h['estimated'] and m['last'] <= h['date']:
                dp['date'] = h['date']
    return out


def check(mv):
    """Every change of head coach in the registry has exactly one hire and exactly one departure. -> problems."""
    bad = []
    nxt = {(m['team'], m['first']): m for m in mv}
    for m in mv:
        if m['next'] and not m['departure']:
            bad.append(f"{m['team']} {m['name']}: left on {m['last']} with no departure")
        if m['hire'] and m['hire']['date'] > shift(m['first'], 1):
            bad.append(f"{m['team']} {m['name']}: hired on {m['hire']['date']}, after his first game ({m['first']})")
        if m['departure'] and m['next_first'] and m['departure']['date'] > shift(m['next_first'], 1):
            bad.append(f"{m['team']} {m['name']}: left on {m['departure']['date']}, after his successor's first game ({m['next_first']})")
        if m['prev'] and not m['hire']:
            bad.append(f"{m['team']} {m['name']}: took over on {m['first']} with no hire")
        if m['next']:
            n = nxt.get((m['team'], m['next_first']))
            if not n or n['coach'] != m['next']:
                bad.append(f"{m['team']} {m['name']}: successor {m['next']} on {m['next_first']} is not a spell")
    seen = collections.Counter((m['team'], m['coach'], m['hire']['date']) for m in mv if m['hire'])
    bad += [f'{t} {c}: hired twice on {d}' for (t, c, d), n in seen.items() if n > 1]
    seen = collections.Counter((m['team'], m['coach'], m['departure']['date']) for m in mv if m['departure'])
    bad += [f'{t} {c}: left twice on {d}' for (t, c, d), n in seen.items() if n > 1]
    return bad


def unmatched_firings(mv, events):
    """Firings a coach page dates that no spell's departure took: before the games begin (1979-80 to 1995-96), or a
    move the registry has not seen yet. Kept as decisions, as before Dec 2026."""
    used = {(m['team'], m['coach'], m['departure']['date']) for m in mv if m['departure'] and not m['departure']['estimated']}
    took = {(m['team'], m['coach']) for m in mv}
    out = []
    for e in events:
        if e['feed'] != 'br_coach' or e['kind'] not in FIRING_KINDS:
            continue
        if (e['team'], e['coach'], e['date']) in used:
            continue
        if (e['team'], e['coach']) in took and e['date'] >= '1996-07-01':
            # a spell of his at the team in the data whose departure a better-placed source dated: the same move
            near = [m for m in mv if m['team'] == e['team'] and m['coach'] == e['coach'] and m['departure']
                    and abs((dt.date.fromisoformat(m['departure']['date']) - dt.date.fromisoformat(e['date'])).days) <= 7]
            if near:
                continue
        out.append(e)
    return out


def load(fr=None, team_of_name=None, today=None):
    """-> (moves, events, coaches) from the files on disk."""
    if fr is None or team_of_name is None:
        from tenures import franchise, team_by_name
        fr, team_of_name = fr or franchise, team_of_name or team_by_name
    if today is None:
        today = os.environ.get('GM_ASOF') or dt.date.today().isoformat()
    from ledger import paragraphs
    C = json.load(open(COACHES))
    coaches = C['coaches']
    ev = br_coach_events(coaches, team_of_name) + br_season_events(paragraphs(), team_of_name)
    p = os.path.join(OUT, 'espn_tx.json')
    if os.path.exists(p):
        ev += espn_events(json.load(open(p)), fr)
    ev = [e for e in ev if e['date'] <= today]
    sp = spells(C['tenures'], fr)
    mv = moves(sp, ev, lambda s: (coaches.get(s) or {}).get('name') or s, today)
    return mv, ev, coaches


def summary(mv, ev, since='2019-07-01'):
    L = []
    hires = [m for m in mv if m['hire']]
    deps = [m for m in mv if m['departure']]
    L.append(f"spells {len(mv)}; changes of head coach {sum(1 for m in mv if m['next'])}")
    L.append(f"hires {len(hires)}: dated from a source {sum(1 for m in hires if not m['hire']['estimated'])}, date estimated (first game) "
             f"{sum(1 for m in hires if m['hire']['estimated'])}; by feed {dict(collections.Counter(m['hire']['feed'] for m in hires))}")
    L.append(f"departures {len(deps)} by kind {dict(collections.Counter(m['departure']['kind'] for m in deps))}")
    L.append(f"since {since}: hires {sum(1 for m in hires if m['hire']['date'] >= since)} "
             f"(estimated {sum(1 for m in hires if m['hire']['date'] >= since and m['hire']['estimated'])}), departures "
             f"{dict(collections.Counter(m['departure']['kind'] for m in deps if m['departure']['date'] >= since))}")
    return L


if __name__ == '__main__':
    mv, ev, _ = load()
    for line in summary(mv, ev):
        print(line)
    bad = check(mv)
    print(f'check: every change of head coach has one hire and one departure: {len(bad)} problems')
    for b in bad[:20]:
        print('   ', b)
    json.dump(mv, open(os.path.join(OUT, 'coach_moves.json'), 'w'), indent=0)
    sys.exit(1 if bad else 0)
