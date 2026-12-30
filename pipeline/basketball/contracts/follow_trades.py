"""follow_trades.py: a traded player's contract follows him without Basketball-Reference (B624, Dec 30 2026).

The contracts are read from Basketball-Reference's team pages, which only Adam's Mac can open and which can list a traded
player on his old team for days. trades.py already moves such a row when GM Savant's ledger has the trade, but the ledger
takes its trades from Basketball-Reference too. So when Anthony Davis was traded (reported Dec 29 2026) every other page
moved and the contracts could not: the refresh stopped itself, and with the Mac offline nothing else could.

Two uses of one rule (evidence()):
  - in the Mac's refresh, build_contracts.py adds these trades to the ledger's, so the B104 rule has them on day one;
  - in the cloud, after every GM Savant refresh, this file moves the contracts already on file. It changes the team a
    contract is counted on and nothing else: no salary, option or guarantee, and no contract is added or taken off.

A contract moves from A to B only when all three hold. Anything less is listed as waiting and left where it is:
  1. ESPN's rosters list him on B and not on A;
  2. ESPN's transactions have a dated trade line this season that sends him from A to B, and no signing or waiver of his
     after it (this gives the date, and tells a trade from a waiver followed by a signing, where the contract stays behind
     as dead money);
  3. Sleeper, a second company's rosters, lists him on B too.

    python3 follow_trades.py [--dry]      -> data/contracts_current.json, data/team_payroll_2026_27.json, public/contracts
    exit 0: nothing to move, or moved and checked; 1: a check failed (nothing is written); 2: a trade is waiting
"""
import copy
import datetime as dt
import json
import os
import re
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..'))
import namematch  # noqa: E402

DATA = os.path.join(HERE, 'data')
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
SEASON = '2026-27'
TX = 'https://site.api.espn.com/apis/site/v2/sports/basketball/nba/transactions?season={}&limit=1000'
SLEEPER = 'https://api.sleeper.app/v1/players/nba'
ESPN2NBA = {'GS': 'GSW', 'NO': 'NOP', 'NY': 'NYK', 'SA': 'SAS', 'UTAH': 'UTA', 'WSH': 'WAS', 'UTH': 'UTA', 'PHO': 'PHX'}
# how a line can name a team: ESPN writes "Phoenix Suns", "Brooklyn", "the L.A. Clippers"
NAMES = {'ATL': 'atlanta|hawks', 'BOS': 'boston|celtics', 'BKN': 'brooklyn|nets', 'CHA': 'charlotte|hornets', 'CHI': 'chicago|bulls',
         'CLE': 'cleveland|cavaliers', 'DAL': 'dallas|mavericks', 'DEN': 'denver|nuggets', 'DET': 'detroit|pistons', 'GSW': 'golden state|warriors',
         'HOU': 'houston|rockets', 'IND': 'indiana|pacers', 'LAC': 'clippers', 'LAL': 'lakers', 'MEM': 'memphis|grizzlies', 'MIA': 'miami|heat',
         'MIL': 'milwaukee|bucks', 'MIN': 'minnesota|timberwolves', 'NOP': 'new orleans|pelicans', 'NYK': 'new york|knicks',
         'OKC': 'oklahoma city|thunder', 'ORL': 'orlando|magic', 'PHI': 'philadelphia|76ers|sixers', 'PHX': 'phoenix|suns',
         'POR': 'portland|trail blazers|blazers', 'SAC': 'sacramento|kings', 'SAS': 'san antonio|spurs', 'TOR': 'toronto|raptors',
         'UTA': 'utah|jazz', 'WAS': 'washington|wizards'}
TRADE = re.compile(r'\b(acquired|traded)\b', re.I)
NOT_A_TRADE = re.compile(r'\b(off waivers|waived|claimed)\b', re.I)
# the words that turn a line's direction: "Acquired A from Boston in exchange for B", "Traded A to Miami for B", "and sent C to Dallas"
TURN = re.compile(r'\b(acquired|traded|sent|in exchange for|in exchange|for)\b', re.I)
SUFFIX = {'jr', 'sr', 'ii', 'iii', 'iv'}


def code(c):
    return ESPN2NBA.get(c, c)


def teams_in(text):
    t = text.lower()
    return {k for k, v in NAMES.items() if re.search(rf'\b(?:{v})\b', t)}


def one_letter_off(a, b):
    """Two words that differ by one letter added, dropped or changed."""
    if abs(len(a) - len(b)) > 1 or a == b:
        return False
    a, b = sorted((a, b), key=len)
    k = next((i for i in range(len(a)) if a[i] != b[i]), len(a))
    return a[k:] == b[k + 1:] or (len(a) == len(b) and a[k + 1:] == b[k + 1:])


def names_him(text, name):
    """Whole words only: "Jalen Green" is not in "Jalen Greene". Accents, dots, hyphens and a Jr. do not matter. One wrong letter
    in the first name is let through (ESPN wrote "Kriss Dunn" and "Garry Harris" in 2026, and half a trade would leave two
    payrolls wrong): both companies' rosters still have to have the man himself on the new team."""
    want = namematch.norm(name)
    toks = [w for w in re.split(r'[\s\-,;]+', text) if w]
    toks = [n for n in (''.join(namematch.words(w)) for w in toks) if n and n not in SUFFIX]
    first = ''.join(namematch.words(name.split()[0])) if name.split() else ''
    rest = want[len(first):] if want.startswith(first) else ''
    for i in range(len(toks)):
        for k in range(1, 6):
            if want and ''.join(toks[i:i + k]) == want:
                return True
            if rest and len(first) > 3 and one_letter_off(toks[i], first) and ''.join(toks[i + 1:i + k]) == rest:
                return True
    return False


def sentences(text):
    """A line can hold a trade and a waiver ("Acquired G A B from Denver. Waived F C D.")."""
    return [p for p in re.split(r'(?<=[a-z\d)])\.\s+(?=[A-Z])', text or '') if p.strip()]


def went(sentence, name, team):
    """Which way he went in a trade line filed by `team`: 'in' (to that team), 'out' (from it), or None when it does not say.
    Without this an old trade from A to B would also vouch for a move from B back to A."""
    parts = TURN.split(sentence)
    way = None
    for word, text in zip(parts[1::2], parts[2::2]):
        w = word.lower()
        if w == 'acquired':
            way = verb = 'in'
        elif w in ('traded', 'sent'):
            way = verb = 'out'
        elif way:                                       # "for": the other side of the deal
            way = 'out' if verb == 'in' else 'in'
        if names_him(text, name):
            return way
    return None


def says(sentence, name, frm, to, team):
    """This sentence, filed by `team`, has him traded from frm to to."""
    if not TRADE.search(sentence) or NOT_A_TRADE.search(sentence) or not names_him(sentence, name):
        return False
    way, there = went(sentence, name, team), teams_in(sentence)
    return (way == 'in' and team == to and frm in there) or (way == 'out' and team == frm and to in there)


def trade_line(name, frm, to, tx, since):
    """The newest dated ESPN line since `since` that has him traded from frm to to, or None. tx: [{date, team, text, url}]."""
    got = [e for e in tx if e['date'] >= since
           and any(says(s, name, frm, to, e['team']) for s in sentences(e['text']))]
    return max(got, key=lambda e: e['date']) if got else None


def current_team(contract):
    """The team this contract is counted on this season; None for dead money, or with no season on file."""
    s = next((s for s in contract['seasons'] if s['season'] == SEASON), None)
    return s['team'] if s and not s['dead_money'] else None


def new_deal(name, tx, since):
    """His newest ESPN line since `since` is a signing, waiver or claim, not a trade: the contract does not follow him, and
    what his old team owes waits for the next read of Basketball-Reference."""
    got = [(e['date'], bool(TRADE.search(s)) and not NOT_A_TRADE.search(s)) for e in tx if e['date'] >= since for s in sentences(e['text']) if names_him(s, name)]
    return bool(got) and not max(got)[1]


def evidence(name, frm, espn_teams, tx, second, since):
    """-> (trade, why). trade {'from','to','date','source'} when all three facts agree, else None and what is missing.
    (None, None): ESPN has him where the contract is, or on no roster, so there is nothing to ask.
    second: a function, called only when the first two facts hold (Sleeper asks for few reads): name -> teams, or None
    when it could not be read."""
    if not espn_teams or frm in espn_teams:
        return None, None
    if len(espn_teams) > 1:
        return None, f"ESPN lists him on {' and '.join(sorted(espn_teams))}"
    to = next(iter(espn_teams))
    e = trade_line(name, frm, to, tx, since)
    if not e:
        return None, f'ESPN has him on {to}, but its transactions show no trade from {frm} yet'
    if new_deal(name, tx, since):
        return None, f'traded to {to} {e["date"]} on ESPN, but signed or waived since, so this may be another contract'
    t2 = second(name)
    if t2 is None:
        return None, f'traded to {to} {e["date"]} on ESPN; Sleeper could not be read'
    if to not in t2 or frm in t2:
        return None, f"traded to {to} {e['date']} on ESPN; Sleeper has him on {' and '.join(sorted(t2)) or 'no team'}"
    return {'from': frm, 'to': to, 'date': e['date'], 'source': e['url']}, None


def plan(contracts, espn, tx, second, since):
    """-> (moves, waiting). espn: {espn id: {'name', 'team'}}. Only this season's live contracts are asked about."""
    by_name = defaultdict(set)
    for a in espn.values():
        by_name[namematch.norm(a['name'])].add(a['team'])
    moves, waiting = [], []
    for n, c in enumerate(contracts):
        frm = current_team(c)
        if not frm:
            continue
        a = espn.get(str(c.get('espn_id') or ''))
        teams = {a['team']} if a else by_name.get(namematch.norm(c['player']), set())
        t, why = evidence(c['player'], frm, teams, tx, second, since)
        row = {'n': n, 'player': c['player'], 'br_id': c.get('br_id'), 'nba_id': c.get('nba_id'), 'from': frm}
        if t:
            moves.append({**row, **t})
        elif why:
            waiting.append({**row, 'why': why, 'kind': 'new deal' if new_deal(c['player'], tx, since) else 'trade'})
    # a man with a second contract already counted on the new team is not moved: that would be B104's double count
    held = [m for m in moves if any(i != m['n'] and current_team(c) == m['to'] and
                                    ((m['br_id'] and c.get('br_id') == m['br_id']) or (m['nba_id'] and c.get('nba_id') == m['nba_id']))
                                    for i, c in enumerate(contracts))]
    waiting += [{**{k: m[k] for k in ('n', 'player', 'br_id', 'nba_id', 'from')}, 'why': f"{m['to']} already has a contract of his on file", 'kind': 'trade'} for m in held]
    return [m for m in moves if m not in held], waiting


def apply(cur, moves):
    """The contracts with the moves made: a new object, the one given is untouched."""
    cur = copy.deepcopy(cur)
    for m in moves:
        c = cur['contracts'][m['n']]
        c['team'] = m['to']
        for s in c['seasons']:
            if s['season'] >= SEASON and s['team'] == m['from'] and not s['dead_money']:
                s['team'] = m['to']
        c['events'] = (c.get('events') or []) + [{'kind': 'traded', **{k: m[k] for k in ('date', 'from', 'to', 'source')}}]
        if m['br_id']:
            cur.setdefault('last_trades', {})[m['br_id']] = {k: m[k] for k in ('from', 'to', 'date')}
        cur.setdefault('trade_moves', []).append(f"{m['player']}: counted on {m['to']}: traded from {m['from']} {m['date']} (ESPN's rosters and transactions, "
                                                 "and Sleeper's rosters, agree); Basketball-Reference not read since")
    return cur


def payrolls(contracts):
    """Each team's cap hits this season, added up here and not by build_contracts.team_payroll: the second calculation."""
    t = Counter()
    for c in contracts:
        for s in c['seasons']:
            if s['season'] == SEASON and not s['two_way']:
                t[s['team']] += s['cap_hit'] or 0
    return t


def faults(old, new, moves):
    """What is wrong with the moved contracts, [] when right: every figure as it was, only the named men on new teams, and
    each payroll changed by exactly what came in less what went out."""
    out = []
    if len(old['contracts']) != len(new['contracts']):
        return ['a contract was added or lost']
    named = {m['n']: m for m in moves}
    strip = lambda c: {**{k: v for k, v in c.items() if k not in ('team', 'events')},  # noqa: E731
                       'seasons': [{k: v for k, v in s.items() if k != 'team'} for s in c['seasons']]}
    want = payrolls(old['contracts'])
    for n, (a, b) in enumerate(zip(old['contracts'], new['contracts'])):
        if strip(a) != strip(b):
            out.append(f"{a['player']}: more than his team changed")
        m = named.get(n)
        if not m and a != b:
            out.append(f"{a['player']}: changed, and he was not traded")
        if m:
            if current_team(b) != m['to'] or b['team'] != m['to']:
                out.append(f"{a['player']}: not on {m['to']}")
            pay = sum(s['cap_hit'] or 0 for s in a['seasons'] if s['season'] == SEASON and not s['two_way'] and not s['dead_money'])
            want[m['from']] -= pay
            want[m['to']] += pay
    got = payrolls(new['contracts'])
    out += [f'{t}: payroll {got[t]:,}, should be {want[t]:,}' for t in sorted(set(got) | set(want)) if got[t] != want[t]]
    return out


# ------------------------------------------------------------------ sources
def _get(url):
    import urllib.request
    with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (compatible; transactions-check/1.0)'}), timeout=60) as r:
        return json.load(r)


def read_tx(since, today, get=_get):
    """ESPN's transactions from `since` to today. ESPN files them by calendar year, so a season is on two pages."""
    out = []
    for y in range(int(since[:4]), int(today[:4]) + 1):
        d = get(TX.format(y))
        if d.get('pageCount', 1) > 1:
            raise ValueError(f'ESPN transactions {y}: more than one page')
        out += [{'date': t['date'][:10], 'team': code((t.get('team') or {}).get('abbreviation', '')), 'text': t.get('description') or '', 'url': TX.format(y)}
                for t in d.get('transactions') or []]
    return out


def sleeper_reader(get=_get):
    """name -> the teams Sleeper has a man of that name on. Read once, and only when somebody needs it."""
    seen = {}

    def ask(name):
        if 'by' not in seen:
            try:
                by = defaultdict(set)
                for p in get(SLEEPER).values():
                    if p.get('team'):
                        by[namematch.norm(p.get('full_name') or f"{p.get('first_name', '')} {p.get('last_name', '')}")].add(code(p['team']))
                seen['by'] = by if len(by) > 300 else None         # a short answer is a broken one, not an empty league
            except Exception as e:  # noqa: BLE001 - said in the detail line, and nothing moves
                print(f'follow_trades: Sleeper could not be read ({e})')
                seen['by'] = None
        return None if seen['by'] is None else seen['by'].get(namematch.norm(name), set())
    return ask


def read_espn():
    import espn_source
    r = {str(k): {'name': v['name'], 'team': code(v['team'])} for k, v in espn_source.rosters().items()}
    n = Counter(v['team'] for v in r.values())
    if len(n) != 30 or min(n.values()) < 8:
        raise ValueError(f'ESPN rosters look incomplete: {len(n)} teams, fewest {min(n.values(), default=0)} players')
    return r


def since_date():
    return f'{SEASON[:4]}-07-01'


def reported(names, espn_teams_of, tx=None, second=None):
    """For the Mac's refresh (build_contracts.py): {br_id: trade} for the rows Basketball-Reference still lists on a team
    ESPN has moved the man off. names: [(br_id, name, team)]."""
    out, waiting = {}, []
    todo = [x for x in names if espn_teams_of(x[1]) and x[2] not in espn_teams_of(x[1])]
    if not todo:
        return out, waiting
    today = dt.date.today().isoformat()
    tx = read_tx(since_date(), today) if tx is None else tx
    second = second or sleeper_reader()
    for br, name, team in todo:
        t, why = evidence(name, team, espn_teams_of(name), tx, second, since_date())
        if t:
            out[br] = t
        elif why:
            waiting.append(f'{name} ({team}): {why}')
    return out, waiting


# ------------------------------------------------------------------ the cloud run
def figures(folder):
    """What each published player file says he is paid: everything a trade must not change."""
    out = {}
    for f in os.listdir(folder):
        if f.endswith('.json'):
            d = json.load(open(os.path.join(folder, f)))
            out[f] = json.dumps([[y.get(k) for k in ('season', 'salary', 'option', 'guarantee', 'dead_money', 'two_way')] for part in ('years', 'history') for y in d.get(part) or []])
    return out


def played(folder):
    """The seasons each published player file says he played. They come from GM Savant's season totals, and build_tab.py goes on
    without one that is missing: in the cloud that would quietly shorten the pages (looked for after B634)."""
    return {f: {tuple(x) for x in json.load(open(os.path.join(folder, f))).get('played') or []} for f in os.listdir(folder) if f.endswith('.json')}


def publish(cur, new, moves):
    """Writes the contracts and rebuilds the tab from them, or puts every file back and stops. Only the men on the teams that
    traded get a new page: everyone else's stays byte for byte, whatever else a rebuild today would have said."""
    import shutil
    import subprocess
    import tempfile
    import build_contracts as B
    twice = B.trades.counted_twice(new['contracts'], SEASON, new.get('last_trades'))
    if twice:
        raise SystemExit('counted on two teams (B104): ' + '; '.join(twice))
    tab, pages = os.path.join(ROOT, 'public', 'contracts'), os.path.join(ROOT, 'public', 'contracts', 'p')
    mine = [os.path.join(DATA, f) for f in ('contracts_current.json', 'team_payroll_2026_27.json')]
    with tempfile.TemporaryDirectory() as tmp:
        old = shutil.copytree(tab, os.path.join(tmp, 'contracts'))
        keep = {f: open(f, 'rb').read() for f in mine}
        before, was = figures(pages), played(pages)
        try:
            B.AS_OF = cur['as_of']                    # the salaries are as old as they were: only the teams are new
            json.dump(new, open(mine[0], 'w'), indent=1)
            B.team_totals(new['contracts'], json.load(open(os.path.join(DATA, 'incomplete.json')))['teams'])
            r = subprocess.run([sys.executable, 'build_tab.py'], cwd=HERE, capture_output=True, text=True)
            if r.returncode:
                raise SystemExit('the tab did not build: ' + (r.stdout + r.stderr)[-300:].strip())
            after = figures(pages)
            wrong = [f for f in sorted(set(before) | set(after)) if before.get(f) != after.get(f)]
            if wrong:
                raise SystemExit(f'{len(wrong)} player pages changed a figure, first {wrong[0]}')
            now = played(pages)
            short = [f for f in sorted(was) if was[f] - now.get(f, set())]
            if short:
                raise SystemExit(f"{len(short)} player pages lost a season they had, first {short[0]}: GM Savant's season totals are not all here")
            touched = {m[k] for m in moves for k in ('from', 'to')}
            for f in after:
                if not teams_of(os.path.join(pages, f)) & touched:
                    shutil.copy(os.path.join(old, 'p', f), os.path.join(pages, f))
            shutil.rmtree(os.path.join(tab, 's'))     # salaries by player: no team in them
            shutil.copytree(os.path.join(old, 's'), os.path.join(tab, 's'))
        except BaseException:
            for f, b in keep.items():
                open(f, 'wb').write(b)
            shutil.rmtree(tab)
            shutil.copytree(old, tab)
            raise


def teams_of(page):
    d = json.load(open(page))
    return {(d.get('current') or {}).get('team')} | {y.get('team') for y in d.get('years') or []}


def say(line, code_):
    print(line)
    f = os.environ.get('FOLLOW_DETAIL')
    if f:
        open(f, 'w').write(line)
    return code_


def main():
    path = os.path.join(DATA, 'contracts_current.json')
    cur = json.load(open(path))
    today = dt.date.today().isoformat()
    try:
        moves, waiting = plan(cur['contracts'], read_espn(), read_tx(since_date(), today), sleeper_reader(), since_date())
    except Exception as e:  # noqa: BLE001 - no source, no move: the contracts stay as they are and the light says why
        return say(f'contracts not checked for trades: {e}', 1)
    deals = [w['player'] for w in waiting if w['kind'] == 'new deal']
    waiting = [w for w in waiting if w['kind'] == 'trade']
    wait = '; '.join(f"{w['player']} ({w['from']}): {w['why']}" for w in waiting[:6])
    if deals:
        print(f"signed or waived since the salaries were read, for the Mac's next refresh: {', '.join(deals)}")
    if not moves:
        return say('no trade left to make' if not waiting else f'{len(waiting)} waiting: {wait}', 2 if waiting else 0)
    new = apply(cur, moves)
    bad = faults(cur, new, moves)
    if bad:
        return say('STOPPED, nothing written: ' + '; '.join(bad[:6]), 1)
    done = ', '.join(f"{m['player']} {m['from']} to {m['to']}" for m in moves)
    if '--dry' in sys.argv:
        return say(f'dry run: would move {done}' + (f' | waiting: {wait}' if wait else ''), 0)
    try:
        publish(cur, new, moves)
    except (Exception, SystemExit) as e:  # noqa: BLE001 - publish() has put every file back
        return say(f'STOPPED, nothing kept: {e}', 1)
    return say(f'moved {done}' + (f' | waiting: {wait}' if wait else ''), 2 if waiting else 0)


if __name__ == '__main__':
    sys.exit(main())
