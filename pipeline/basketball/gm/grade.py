"""
grade.py — Module 4: every decision, two grades, credited to its decision-makers by weight.

Units: Savant points on the era footing, ten seasons from the decision season, each later season
discounted 5% (a chosen rate: nothing in the data prices waiting yet; the Contract tab will let it be
measured). Pending change: once the Contract tab exists, a player counts only for seasons the team controls him.

At the time   value received minus value given up, from the point-in-time snapshots as of the agreement date
              (model versions that saw nothing later). A decision made during a season counts only the rest of it.
              Dropped (how it turned out only) where the snapshot is early-era: a model that saw later seasons.
How it turned out
              what each asset actually produced for the team (its share of the player's minutes with that team
              each season), and when the team traded it on, the share of what came back for it (pro rata to the
              values at that time), and so on; what is still held today counts at today's projection.

Decision types: trade (each team's side), draft pick, free-agent and other signings (two-way, 10-day, Exhibit
10 named), re-signing and extension, letting a player walk (inferred lapses), waiver and release, coach hire and
firing (Coaching Savant's wins against roster talent, 2002-03 on, at 31.7 points a win, measured from game margins).

    python3 grade.py            # -> out/gm_decisions.json, a summary
    python3 grade.py leakage    # recompute a sample of at-the-time grades with every later season deleted
"""
import bisect, collections, datetime as dt, json, math, os, re, sys, unicodedata
from functools import lru_cache
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'out')
REPO = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
sys.path.insert(0, os.path.join(HERE, '..'))
import snapshots as SN  # noqa: E402
import proj  # noqa: E402
import classes  # noqa: E402
import swaps  # noqa: E402
from br_crosswalk import canonical_id  # noqa: E402
from credit import credit_on  # noqa: E402
from tenures import franchise  # noqa: E402

VERSION = 'grade-1.0'
DISCOUNT = 0.05
HORIZON = 10
POINTS_PER_WIN = 31.7
TODAY = os.environ.get('GM_ASOF') or dt.date.today().isoformat()   # an as-of build (the replay) is as of its day, not the clock's
NOW_SEASON = 2027                    # the season in progress
NON_TEAM = {'POOL', 'RETIRED', 'DRAFT', 'OPENING', None}

A = json.load(open(os.path.join(OUT, 'ledger_assets.json')))
# Hand-filled protections for the biggest pre-2017 pick trades, from press coverage (protections.json, Module 6 follow-up).
# A top-N note is what pv_pick_seasons reads; "unprotected" clears the unknown-protections flag.
for _aid, _p in json.load(open(os.path.join(HERE, 'protections.json'))).items():
    if _p.get('applied') and _aid in A:
        A[_aid].setdefault('notes', []).append('unprotected' if not _p['top_n'] else f"top-{_p['top_n']}-protected")
        A[_aid]['protection_source'] = {'url': _p['source'], 'says': _p['says'], 'checked': _p['checked']}
E = json.load(open(os.path.join(OUT, 'ledger_events.json')))
TR = {t['tx']: t for t in json.load(open(os.path.join(OUT, 'ledger_trades.json')))}
C = json.load(open(os.path.join(OUT, 'gm_credit.json')))
REP = json.load(open(os.path.join(OUT, 'ledger_repairs.json')))
ERA = json.load(open(os.path.join(OUT, 'era_scale.json')))
# (out/snapshots.json, the stored point-in-time projections, is for reading; grades compute their own: 126 MB not loaded)

EV = collections.defaultdict(list)
for i, e in enumerate(E):
    EV[e['asset']].append((e['date'], i, e))
for k in EV:
    EV[k].sort(key=lambda x: (x[0], x[1]))
BYTX = collections.defaultdict(list)
for i, e in enumerate(E):
    if e.get('tx'):
        BYTX[e['tx']].append(e)
REP_TX = {r['tx'] for r in REP}
REP_ASSET = collections.defaultdict(list)
for r in REP:
    REP_ASSET[r['asset']].append((r['uncertain_from'], r['uncertain_to']))


def season_of(d):
    return int(d[:4]) + (1 if d[5:7] >= '07' else 0)


def w(y, y0):
    return 1 / (1 + DISCOUNT) ** (y - y0)


# ---------------------------------------------------------------- realized value by team
def team_shares():
    """{(Basketball-Reference id, season end year): {franchise: share of his minutes}} from the season totals (keyed by
    NBA id below, once nba_id can read every player's seasons)."""
    import pagefacts
    out = collections.defaultdict(dict)
    for y in range(1980, NOW_SEASON + 1):
        rows = pagefacts.totals_rows(y)          # the totals page, or its parsed rows (the cloud)
        if not rows:
            continue
        mp = collections.defaultdict(dict)
        names = {}
        for pid, tm, m, nm in rows:
            if m is not None and not re.match(r'TOT|\dTM', tm):
                f = 'CHO' if tm == 'CHA' and y >= 2005 else franchise(tm)
                if f:
                    mp[pid][f] = mp[pid].get(f, 0) + m
                    names[pid] = nm if nm else ''
        for br, teams in mp.items():
            tot = sum(teams.values()) or 1
            BR_MIN[(br, y)] = (tot, {f: v / tot for f, v in teams.items()})
            BR_NAME.setdefault(br, names.get(br, ''))
            out[(br, y)] = {f: v / tot for f, v in teams.items()}
    return out


BR_MIN, BR_NAME = {}, {}
_SHARE_BR = team_shares()
VAL = {}
ROWS = json.load(open(os.path.join(OUT, 'model_seasons.json')))
ERA_LAST = ERA['reference_total_per_team_season'] / ERA['per_team_season']['2025-26']
for r in ROWS:
    # the season in progress: points so far on the latest complete season's era factor
    VAL[(r['id'], r['y'])] = r['valuer'] if r['y'] < NOW_SEASON else r['value'] * ERA_LAST


# ---------------------------------------------------------------- which NBA id a Basketball-Reference id is
# The crosswalk (br_crosswalk.canonical_id) matches a name alone, and goes wrong two ways (the 1.0.2 audit, Nov 25,
# 2026): a son the ledger spells without his suffix gets his father's id ("Ron Harper" for Ron Harper Jr., harpero02:
# 166, not 1631199), and a name two NBA ids share gets none ("Mike Dunleavy", "Patrick Ewing", "Mike James": 38 players),
# so his NBA Savant seasons from 1996-97 on (kept under his NBA id) reached no grade. Here the candidates are every NBA
# id whose name is his with or without a suffix (Jr., Sr., II, III, IV, V), and his is the one whose NBA Savant seasons
# overlap his own seasons the most (the season totals, by Basketball-Reference id). No overlap, or a tie, keeps the
# crosswalk's answer. NBA Savant keeps a name it could not match under "br:<id>" for the seasons before 1996-97: those
# join the NBA id's (Patrick Ewing 1985-86 to 1995-96 and 1996-97 on are one career).
# Where his name finds no NBA id whose seasons are his (a nickname or another spelling: "Ronald Murray" is NBA.com's
# "Flip Murray", "Isaac Austin" its "Ike Austin"; a rookie the offline list does not have yet), his seasons are matched
# to NBA Savant's rows by season, team and minutes: in each completed season, the one row on one of his teams within
# 10 minutes or 2% of his total (where two rows are that close, the one within a minute), taken by no player his name
# already finds. Every season that matches must name the same NBA id (the last 33 players, Nov 25, 2026).
_SUFFIX = re.compile(r'[\s,]+(jr|sr|ii|iii|iv|v)\.?$')


def _base(name):
    s = ''.join(c for c in unicodedata.normalize('NFD', (name or '').lower()) if unicodedata.category(c) != 'Mn')
    return _SUFFIX.sub('', s.strip()).replace('.', '').strip()


def _family():
    """Name (without accents, dots or a suffix) -> the NBA ids it names: nba_api's offline list, and NBA Savant's own
    rows. B65 (Dec 2026): the offline list is as old as the nba_api release (1.11.4, pinned: its newest id is 1643141), so
    nobody new to the league since then was found by name; all 60 picks of the 2026 draft (Aday Mara is 1643530) fell
    to "br:<id>", had no seasons, and were valued as an undrafted player's average. NBA Savant's rows carry the NBA's
    own id for every player with a game; the season-overlap rule below still decides between ids that share a name."""
    from nba_api.stats.static import players as SP
    fam = collections.defaultdict(set)
    for p in SP.get_players():
        fam[_base(p['full_name'])].add(p['id'])
    for r in ROWS:
        if isinstance(r['id'], int) and r.get('name'):
            fam[_base(r['name'])].add(r['id'])
    return fam


FAMILY = _family()
NBA_YEARS = collections.defaultdict(set)          # NBA id -> the seasons NBA Savant has for him
for r in ROWS:
    if isinstance(r['id'], int):
        NBA_YEARS[r['id']].add(r['y'])
BR_YEARS = collections.defaultdict(set)           # Basketball-Reference id -> his seasons
for (_b, _y) in BR_MIN:
    BR_YEARS[_b].add(_y)


ROWS_AT = collections.defaultdict(list)          # (season, franchise) -> [(minutes, NBA id)] from NBA Savant's rows
for r in ROWS:
    if isinstance(r['id'], int) and r['y'] < NOW_SEASON and r.get('min') is not None:
        f = franchise(r['team'])
        if f:
            ROWS_AT[(r['y'], f)].append((r['min'], r['id']))


@lru_cache(maxsize=None)
def _by_family(br, *names):
    """The NBA id among his name's family (with or without a suffix) whose seasons overlap his the most, or None."""
    fam = set().union(*(FAMILY.get(_base(n), set()) for n in names)) if names else set()
    mine = BR_YEARS.get(br, set())
    if fam and mine:
        ov = {i: len(NBA_YEARS.get(i, set()) & mine) for i in fam}
        best = max(ov.values())
        top = [i for i, v in ov.items() if v == best]
        if best > 0 and len(top) == 1:
            return top[0]
    return None


_CLAIMED = None


def _by_minutes(br):
    """The NBA id whose rows match his completed seasons by team and minutes, or None."""
    global _CLAIMED
    if _CLAIMED is None:              # every id a name already finds (by family, or the crosswalk's exact name)
        _CLAIMED = set()
        for b in BR_YEARS:
            nm = [n for n in (BR_NAME.get(b, ''), A.get(f'player:{b}', {}).get('name') or '') if n]
            c = _by_family(b, *nm)
            if c is None:
                c = next((x for x in (canonical_id(b, n) for n in nm) if not isinstance(x, str)), None)
            if c is not None:
                _CLAIMED.add(c)
    votes = set()
    for y in sorted(BR_YEARS.get(br, ())):
        if y >= NOW_SEASON:
            continue
        tot, sh = BR_MIN[(br, y)]
        near = {(abs(m - tot), i) for f in sh for m, i in ROWS_AT.get((y, f), ()) if abs(m - tot) <= max(10, 0.02 * tot) and i not in _CLAIMED}
        hit = {i for d, i in near}
        if len(hit) > 1:                       # two rows close to his minutes: only an exact one (within a minute) tells
            hit = {i for d, i in near if d <= 1}
            if len(hit) != 1:
                return None
        votes |= hit
    return votes.pop() if len(votes) == 1 else None


@lru_cache(maxsize=None)
def nba_id(br, *names):
    """His NBA id (int), or "br:<id>" where none can be told: by seasons among his name's family; else by the first name
    the crosswalk matches, if that id has seasons of his; else by season, team and minutes; else the crosswalk's id."""
    names = tuple(n for n in names if n)
    c = _by_family(br, *names)
    if c is not None:
        return c
    mine = BR_YEARS.get(br, set())
    named = next((x for x in (canonical_id(br, n) for n in names) if not isinstance(x, str)), None)
    if named is not None and (NBA_YEARS.get(named, set()) & mine or not mine):
        return named
    m = _by_minutes(br) if mine else None
    if m is not None:
        return m
    return named if named is not None else f'br:{br}'


def _nba_id_any(br):
    """By the totals page's spelling, then the ledger's (the totals page and the ledger can spell him differently)."""
    return nba_id(br, BR_NAME.get(br, ''), A.get(f'player:{br}', {}).get('name') or '')


SHARE = {}
for (_b, _y), _sh in _SHARE_BR.items():
    SHARE[(_nba_id_any(_b), _y)] = _sh
# The season in progress: his value comes from NBA Savant and his minutes by team from the season totals, which can be a day
# or more behind. A man who has played since the totals were read had a value and no team, so the team he left in the
# summer was credited it (B472: Tobias Harris's first four games for San Antonio went to Detroit, 1.3 points). His row
# in NBA Savant names his team: all of it is that team's until the totals have him.
for _r in ROWS:
    if _r['y'] == NOW_SEASON and _r.get('team') and not SHARE.get((_r['id'], NOW_SEASON)):
        _f = franchise(_r['team'])
        if _f:
            SHARE[(_r['id'], NOW_SEASON)] = {_f: 1.0}
# a career NBA Savant splits (seasons before 1996-97 under "br:<id>", later ones under the NBA id): one career here, in
# realized value and in the history a projection reads (snapshots.BY: without it, a projection made before 1996-97 of
# a player now known by his NBA id saw no seasons at all, Glen Rice in 1995; and Micheal Ray Richardson, whose name
# found his NBA id while NBA Savant keeps all his seasons under "br:richami01", was always projected with none)
for _b in sorted(BR_YEARS):
    _c = _nba_id_any(_b)
    if isinstance(_c, int):
        for _y in sorted(BR_YEARS[_b]):
            if (f'br:{_b}', _y) in VAL and (_c, _y) not in VAL:
                VAL[(_c, _y)] = VAL[(f'br:{_b}', _y)]
        # moved, not copied: anything that reads every player's history (the undrafted rookies' average) must see one
        # career, not two (before 1.0.2 it saw a second "rookie" starting in 1996-97 for each of these players)
        for _y, _r in sorted(SN.BY.pop(f'br:{_b}', {}).items()):
            if _y not in SN.BY.get(_c, {}):
                SN.BY[_c][_y] = _r


def pid_of(aid):
    return nba_id(aid.split(':', 1)[1], A.get(aid, {}).get('name') or '')


# Namesakes: the crosswalk maps a Basketball-Reference id to an NBA id by name alone, so two players with one name
# (two Lee Johnsons, three John Johnsons) can share an id, and each would be credited the other's seasons. For
# realized value each gets his own id carrying only the seasons his Basketball-Reference id played; a season both
# played goes to the one with more minutes. Projections keep the shared id (at-the-time grades do not move).
VID = {}
_groups = collections.defaultdict(set)
for _aid, _a in A.items():
    if _aid.startswith('player:'):
        _br = _aid.split(':', 1)[1]
        _groups[nba_id(_br, _a.get('name') or '')].add(_br)
for (_br, _y) in BR_MIN:
    _groups[nba_id(_br, BR_NAME.get(_br, ''))].add(_br)
for _c, _brs in _groups.items():
    if len(_brs) < 2 or isinstance(_c, str):
        continue
    _seasons = {y for (b, y) in BR_MIN if b in _brs}
    for _y in _seasons:
        _owner = max((b for b in _brs if (b, _y) in BR_MIN), key=lambda b: (BR_MIN[(b, _y)][0], b))
        if (_c, _y) in VAL:
            VAL[(f'br:{_owner}', _y)] = VAL[(_c, _y)]
        SHARE[(f'br:{_owner}', _y)] = BR_MIN[(_owner, _y)][1]
    for _y in [y for (c, y) in list(VAL) if c == _c]:
        del VAL[(_c, _y)]
    for _k in [k for k in SHARE if k[0] == _c]:
        del SHARE[_k]
    for _b in _brs:
        VID[_b] = f'br:{_b}'
NAMESAKES = {c: sorted(b) for c, b in _groups.items() if len(b) > 1 and not isinstance(c, str)}


def vid_of(aid):
    """The id realized value is kept under (pid_of, except for namesakes; and where the ledger's spelling finds no NBA
    id, the totals page's: "Danuel House" / "Danuel House Jr.")."""
    br = aid.split(':', 1)[1]
    if br in VID:
        return VID[br]
    c = pid_of(aid)
    if isinstance(c, str) and BR_NAME.get(br):
        c2 = nba_id(br, BR_NAME[br])
        return c2 if not isinstance(c2, str) else c
    return c


def pv_player_seasons(pid, as_of, team_hint=None, draft=None):
    """{season: expected value} from the snapshot (or a fresh one) as of the date."""
    snap = SN.project(pid, as_of, draft=draft)
    ys = SN.in_season(as_of)
    out = {}
    if snap.get('origin_season') is not None:
        base = snap['origin_season']
    elif draft:
        base = draft[0]
    else:
        base = season_of(as_of) - 1
    # drafted and not yet played: the snapshot is his slot's curve, in this class (classes.py)
    cf = classes.class_factor(draft[0], draft[1]) if draft and snap.get('origin_season') is None and (draft[1] or 99) <= 30 else 1.0
    for k, v in enumerate(snap.get('expected') or [], 1):
        if v is None:
            continue
        y = base + k
        f = cf
        if ys and y == ys:
            f = cf * (1 - SN.season_share(ys, as_of))          # a season under way: the games still to come
        out[y] = v * f
    return out, snap


DRAFT_DATE = {}
for _e in E:
    if _e['kind'] == 'drafted':
        _y = int(_e['date'][:4])
        DRAFT_DATE[_y] = min(DRAFT_DATE.get(_y, _e['date']), _e['date'])


def pv_pick_seasons(a, as_of):
    owner, prot = SN.pick_inputs(a, as_of, DRAFT_DATE.get(a.get('year')))
    dd = DRAFT_DATE.get(a['year'], f"{a['year']}-06-25")
    if owner and (dt.date.fromisoformat(dd) - dt.date.fromisoformat(as_of)).days > 28:
        lad = SN.terms_as_of(a, as_of)
        if lad:
            s = SN.ladder_value(lad, owner, as_of)
            return s['seasons'], s
    s = SN.pick_value(a['year'], a.get('round') or 1, owner, as_of, prot, a.get('overall'))
    # in the last four weeks before the draft the order is set and the boards are out: the class counts (classes.py)
    f, dd, ov = 1.0, DRAFT_DATE.get(a['year']), a.get('overall')
    if dd and ov and ov <= 30 and 0 <= (dt.date.fromisoformat(dd) - dt.date.fromisoformat(as_of)).days <= 28:
        f = classes.class_factor(a['year'], ov)
    return {a['year'] + k: f * v for k, v in enumerate(s.get('by_season') or [], 1)}, s


@lru_cache(maxsize=200000)
def pv(aid, as_of):
    """Expected value by season of an asset as of a date, and whether that snapshot is early-era."""
    a = A.get(aid, {})
    if aid.startswith('player:'):
        dr = a.get('drafted')
        seasons, snap = pv_player_seasons(pid_of(aid), as_of, draft=(dr[0], dr[1]) if dr else None)   # used only while he has no NBA season (snapshots.project)
        return seasons, bool(snap.get('early_era')), snap.get('model')
    if aid.startswith('pick:') and a.get('year'):
        seasons, s = pv_pick_seasons(a, as_of)
        return seasons, bool(s.get('early_era')), s.get('model')
    if aid.startswith('swap:'):
        return swaps.seasons(a, as_of)
    return {}, False, None


def swap_seasons(aid, slot):
    """A swap right whose draft order is known: the slot taken less the slot given, each through slot(year, overall, day)."""
    a = A[aid]
    return swaps.turned_out(a, slot, DRAFT_DATE.get(a['year'], TODAY))


def pv_total(aid, as_of, y0):
    s, early, model = pv(aid, as_of)
    return sum(v * w(y, y0) for y, v in s.items() if y0 <= y < y0 + HORIZON), early, model


IN_PROGRESS = set()
sys.setrecursionlimit(50000)


DRAFT_DAY = {}
for _a, _x in A.items():
    if _x.get('kind') == 'player' and not _x.get('drafted') and any(x[2]['kind'] == 'drafted' for x in EV.get(_a, [])):
        # drafted, but the ledger's record of him has no slot (eleven players traded on draft night, Kelly Oubre Jr. among them): read it from the draft
        from ledger import drafts as _drafts
        _x['drafted'] = next(([y, ov, t] for y, d in sorted(_drafts().items(), reverse=True) for _, ov, t, br, _n in d['picks'] if br == _a[7:]), None)
    if _x.get('kind') == 'player' and _x.get('drafted'):
        _d = next((e['date'] for d_, i_, e in EV.get(_a, []) if e['kind'] == 'drafted'), None)
        if _d:
            DRAFT_DAY[_a] = _d


@lru_cache(maxsize=20000)
def slot_seasons(Y, ov, draft_day, by_class=False):
    """The slot's expectation by season (the curve the draft grade uses, as of the draft): what a pick is worth once it
    conveys, and what draft rights are worth before the season. Who was chosen there is the drafting team's grade."""
    cm, _ = SN.cmodel(SN.origin(draft_day) or 1985)
    ov = min(max(1, ov), 60)
    # by_class, for a grade at the time: what this draft's class offered there (classes.py). As it turned out, the usual slot
    f = classes.class_factor(Y, ov) if by_class and ov <= 30 else 1.0
    return tuple((Y + 1 + k, f * cm['by_season_after_draft'][k][ov - 1]) for k in range(len(cm['by_season_after_draft'])))


_ALL_GAMES = sorted({d for s_ in json.load(open(os.path.join(OUT, 'games.json'))).values() for ds in s_.values() for d in ds})


def season_opener_after(d):
    i = bisect.bisect_right(_ALL_GAMES, d)
    return _ALL_GAMES[i] if i < len(_ALL_GAMES) else '9999-12-31'


DRAFTS_OF = None


def drafts_of(aid):
    """[(draft day, year, overall)] for every time he was drafted (some were twice: Sabonis, 1985 and 1986)."""
    global DRAFTS_OF
    if DRAFTS_OF is None:
        from ledger import drafts as D_
        DRAFTS_OF = collections.defaultdict(list)
        for y, d in D_().items():
            for rnd, ov, team, br, name in d['picks']:
                if br:
                    DRAFTS_OF[f'player:{br}'].append((d['date'], y, ov))
    return DRAFTS_OF.get(aid, [])


def rights_window(aid, since):
    """(year, overall, draft day) while `aid` is a player's draft rights: from his (latest) draft day until the next
    season's first game (the 2020 draft was in November, so no fixed date works)."""
    past = [x for x in drafts_of(aid) if x[0] <= since]
    if past:
        dd, y, ov = max(past)
        if since < season_opener_after(dd):
            return y, ov, dd
        return None
    dr = A.get(aid, {}).get('drafted')
    dd = DRAFT_DAY.get(aid)
    if dr and dd and dd <= since < season_opener_after(dd):
        return dr[0], dr[1], dd
    return None


# ---- incremental nights (GM_INCREMENTAL=1, gm_update.py): what can't have changed is carried over, not recomputed.
# A value is "live" when it reads anything that moves: an asset still held (its projection, or a later trade), a
# season from the current one on, or draft rights whose next season hasn't started. Everything else is settled: it
# reads only seasons and transactions before the current season, which no night can change unless history itself
# changes (code, models, past values, past transactions), and then the basis below changes and the night is full.
INCR = os.environ.get('GM_INCREMENTAL') == '1'
CUR = season_of(TODAY)                                     # the season in progress (or about to start)
CUTOFF = f'{CUR - 1}-07-01'
_RV, _LIVE, _STACK = {}, {}, []


def mark_live():
    if _STACK:
        _STACK[-1][0] = True


def rv(aid, team, since):
    """Realized value by season (a dict as tuple) that `team` got from asset `aid` from date `since` on.

    An asset that comes back the same day is followed once: inside its own computation it counts as nothing. A value
    computed while such a loop was cut short (cut by a key still being computed further up) is used there but not
    remembered, so every value is the same whatever order the decisions are graded in. (The lru_cache this replaces
    kept the cut-short value for good: the first decision to ask got the full value, later ones the cut one; 18
    trades, all with an asset that came back the same day, were graded on the cut value.)"""
    key = (aid, team, since)
    if key in _RV:
        if _LIVE[key]:
            mark_live()
        return _RV[key]
    if key in IN_PROGRESS:
        for fr in reversed(_STACK):              # every computation inside this key's own is cut short by it
            if fr[2] == key:
                break
            fr[1].add(key)
        return ()
    IN_PROGRESS.add(key)
    _STACK.append([False, set(), key])
    try:
        r = _rv(aid, team, since)
    finally:
        IN_PROGRESS.discard(key)
        live, cut, _ = _STACK.pop()
    cut.discard(key)
    if cut:                                      # cut short by a computation still open above: not remembered
        if _STACK:
            _STACK[-1][1].update(cut)
    else:
        _RV[key], _LIVE[key] = r, live
    if live:
        mark_live()
    return r


def tracked(fn):
    """(fn(), whether it read anything live)."""
    _STACK.append([False, set(), None])
    try:
        v = fn()
    finally:
        live, cut, _ = _STACK.pop()
    if cut and _STACK:
        _STACK[-1][1].update(cut)
    if live:
        mark_live()
    return v, live


STATE = os.path.join(OUT, 'grade_state.json')


def basis():
    """What every settled value depends on: the code and models, past seasons' values and minutes, transactions and
    games before the current season. If any of it changes, nothing is carried over."""
    import hashlib, glob as _g
    h = hashlib.sha1(str(CUR).encode())
    for f in sorted(_g.glob(os.path.join(HERE, '*.py')) + _g.glob(os.path.join(HERE, '*.json')) + _g.glob(os.path.join(OUT, 'models', '*.json'))):
        h.update(os.path.basename(f).encode()); h.update(open(f, 'rb').read())
    h.update(repr(sorted(((k, v) for k, v in VAL.items() if k[1] < CUR), key=repr)).encode())   # ids are ints and strings: ordered by repr
    h.update(repr(sorted(((k, sorted(v.items())) for k, v in SHARE.items() if k[1] < CUR), key=repr)).encode())
    h.update(json.dumps([e for e in E if e['date'] < CUTOFF], sort_keys=True).encode())
    h.update(repr([d for d in _ALL_GAMES if d < CUTOFF]).encode())
    return h.hexdigest()


BASIS = basis() if INCR else None
_st = json.load(open(STATE)) if INCR and os.path.exists(STATE) else {}
PREV = _st.get('settled', {}) if _st.get('basis') == BASIS else {}           # yesterday's settled turned-out grades
# one-time re-grades (at_time_regrade.json): each batch is applied once, in the first production run that has it, to
# every stored grade it covers; out/regrade_applied.json records which batches this state has had
BATCHES = json.load(open(os.path.join(HERE, 'at_time_regrade.json')))['batches']
APPLIED = os.path.join(OUT, 'regrade_applied.json')
PENDING = [b for b in BATCHES if b not in (json.load(open(APPLIED)) if os.path.exists(APPLIED) else {}).get('points', {})] \
    if os.environ.get('GM_FREEZE') == '1' else []


def regrade_due(did):
    """The pending batch that re-grades this stored at-the-time grade, or None."""
    return next((b for b in PENDING if BATCHES[b].get('all') or did in BATCHES[b].get('ids', ())), None)


FROZ = {k: v for k, v in json.load(open(os.path.join(OUT, 'frozen_at_time.json'))).items() if not regrade_due(k)} \
    if INCR and os.environ.get('GM_FREEZE') == '1' and os.path.exists(os.path.join(OUT, 'frozen_at_time.json')) else {}
SETTLED = {}
CARRIED = collections.Counter()


def turned_out(sid, fn):
    """A decision's how-it-turned-out grade: yesterday's if it was settled, else computed (and kept if settled now)."""
    if sid in PREV:
        CARRIED['turned out carried over'] += 1
        SETTLED.setdefault(sid, PREV[sid])
        return PREV[sid]
    v, live = tracked(fn)
    if not live:
        SETTLED.setdefault(sid, v)        # a decision a source lists twice: the first, as the duplicates rule keeps
    CARRIED['turned out computed'] += 1
    return v


def at_time_of(sid, fn):
    """(value, early, model) at the time: a frozen decision's stored grade is never recomputed on an incremental night
    (freeze() applies the stored grade, note and models either way)."""
    if sid in FROZ:
        CARRIED['at the time frozen'] += 1
        return None, False, None
    CARRIED['at the time computed'] += 1
    return fn()


CTL = None          # expected control (control_model.py), set only inside gm5.controlled(): the grades never read it


def _slot(Y, ov, day):
    """slot_seasons; under expected control, each season by the chance the team still controls the man taken there."""
    s = slot_seasons(Y, ov, day)
    return s if CTL is None else tuple((y, v * CTL.slot_weight(Y, ov, y, v, day)) for y, v in s)


def _rv(aid, team, since):
    out = collections.Counter()
    if aid.startswith('player:'):
        rw = rights_window(aid, since)
        k = rights_sold(aid, rw[2]) if rw else None
        if rw and (k is None or since < EV[aid][k][0] or team != EV[aid][k][2]['to']):
            if season_opener_after(rw[2]) == '9999-12-31':
                mark_live()          # rights until a season not yet on the schedule
            return _slot(*rw)
    ev = EV.get(aid, [])
    leave = next((e for d, i, e in ev if d >= since and e['from'] == team and e['to'] != team and e['kind'] not in ('repair', 'opening')), None)
    end_d = leave['date'] if leave else TODAY
    if not leave or min(season_of(end_d), NOW_SEASON) >= CUR:
        mark_live()                  # still held, or held into the current season
    if aid.startswith('player:'):
        pid = vid_of(aid)
        for y in range(season_of(since), min(season_of(end_d), NOW_SEASON) + 1):
            v = VAL.get((pid, y))
            if v is None:
                continue
            sh = SHARE.get((pid, y), {}).get(team, 0.0)
            out[y] += v * sh
        if not leave:
            seasons, _, _ = pv(aid, TODAY)
            wt = CTL.weights(aid, team, TODAY) if CTL else {}
            for y, v in seasons.items():
                if y >= NOW_SEASON:              # the projection covers seasons not yet complete
                    out[y] += v * wt.get(y, 0.0 if CTL else 1.0)
            return tuple(sorted(out.items()))
    elif not leave:
        if aid.startswith(('pick:', 'swap:')) and A.get(aid, {}).get('year') and A[aid]['year'] >= CUR:
            seasons, _, _ = pv(aid, TODAY)
            wt = CTL.pick_weights(aid, TODAY) if CTL else {}
            for y, v in seasons.items():
                out[y] += v * wt.get(y, 0.0 if CTL else 1.0)
        return tuple(sorted(out.items()))
    # it left: what came back for it in the same transaction
    tx = leave.get('tx')
    if aid.startswith('swap:') and leave['to'] == 'RETIRED':
        return swap_seasons(aid, _slot)
    if leave['kind'] == 'swap exercised':          # a pick given or taken by a right: the right carries the difference, so the pick
        a = A.get(aid, {})                          # itself is worth its own slot
        return _slot(a['year'], a['overall'], DRAFT_DATE[a['year']]) if a.get('overall') and a['year'] in DRAFT_DATE else ()
    if leave['kind'] == 'conveyed':
        a = A.get(aid, {})
        if a.get('year') and a.get('overall'):
            return _slot(a['year'], a['overall'], leave['date'])
        p = a.get('became')
        if p:
            for y, v in rv(f'player:{p}', team, leave['date']):
                out[y] += v
        return tuple(sorted(out.items()))
    back = [e['asset'] for e in BYTX.get(tx, []) if e['to'] == team and e['kind'] not in ('repair',)] if tx else []
    if not back:
        return tuple(sorted(out.items()))
    sent = [e['asset'] for e in BYTX.get(tx, []) if e['from'] == team and e['kind'] not in ('repair',)]
    y0 = season_of(leave['date'])
    vals = {s: max(0.0, pv_total(s, leave['date'], y0)[0]) for s in sent}
    tot = sum(vals.values())
    share = vals.get(aid, 0.0) / tot if tot > 0 else 1.0 / max(1, len(sent))
    for b in back:
        for y, v in rv(b, team, leave['date']):
            out[y] += share * v
    return tuple(sorted(out.items()))


# ---------------------------------------------------------------- conserved value (the conservation check, conserve.py)
# Every decision is credited what it brought in minus what it sent out, each valued at the asset's own production
# from that day on: a player's actual seasons wherever he plays them (the rest of that season at the teams that held
# him after the decision, every later season in full) plus his projection while he is still in the league; a pick
# at its slot's expectation once it conveys (what the drafter makes of it beyond that is the draft grade), else the
# pick model; draft rights at the slot until the season begins, or until they are traded in a deal not made with the draft. An asset is never followed into what it was traded
# for (that is the trade's own credit), so nothing is counted twice: for every team-season, the credits of all its
# decisions (with the few moves no one decided: 1979's rosters, each team's own picks, expansion drafts, the ledger's
# repairs) add up to exactly what its players produced.
POS = {}
for _a, _ev in EV.items():
    for _k, (_d, _i, _e) in enumerate(_ev):
        POS[(_a, _e.get('tx'), _e['kind'], _e['from'], _e['to'], _d)] = _k
_R, _RLIVE = {}, {}


def active(pid):
    return VAL.get((pid, NOW_SEASON)) is not None or VAL.get((pid, NOW_SEASON - 1)) is not None


def R(aid, pos):
    """The asset's own value by season from its event at EV[aid][pos] on, as a tuple of (season, value)."""
    if pos is None:
        return ()
    key = (aid, pos)
    if key in _R:
        if _RLIVE[key]:
            mark_live()
        return _R[key]
    live = False
    out = collections.Counter()
    ev = EV.get(aid, [])
    since = ev[pos][0]
    if aid.startswith('player:'):
        rw = rights_window(aid, since)
        # still draft rights: held along the chain from the draft (a team that signs him from the pool after they
        # were given up has signed a free agent)
        intact = rw and not any(x[2]['to'] in NON_TEAM or x[2]['from'] in NON_TEAM for x in ev[:pos + 1]
                                if x[0] >= rw[2] and x[2]['kind'] != 'drafted') and before_sold(aid, rw[2], pos)
        if intact and ev[pos][2]['to'] not in NON_TEAM:
            # draft rights a team holds: the slot, until the season begins (the draft grade then carries the rest)
            live = season_opener_after(rw[2]) == '9999-12-31'
            r = slot_seasons(*rw)
        else:
            # (rights given up before the season are valued at what he went on to produce: the draft grade gave the
            # team his career, and whoever signs him later is credited it again from then)
            pid = vid_of(aid)
            y0 = season_of(since)
            end0 = f'{y0}-07-01'
            held = set()
            for d2, i2, e2 in ev[pos:]:
                if d2 >= end0:
                    break
                if e2['to'] not in NON_TEAM:
                    held.add(e2['to'])
            for y in range(y0, NOW_SEASON + 1):
                v = VAL.get((pid, y))
                if v is None:
                    continue
                sh = sum(SHARE.get((pid, y), {}).get(t, 0.0) for t in held) if y == y0 else 1.0
                if sh:
                    out[y] += v * sh
                    live = live or y >= CUR
            if active(pid) or (pid != pid_of(aid) and active(pid_of(aid)) and (pid, NOW_SEASON - 1) in VAL):
                seasons, _, _ = pv(aid, TODAY)
                for y, v in seasons.items():
                    if y >= NOW_SEASON:          # the projection covers seasons not yet complete; the rest happened
                        out[y] += v
                live = True
            r = tuple(sorted(out.items()))
    elif aid.startswith('pick:') and A.get(aid, {}).get('year'):
        a = A[aid]
        conv = next((e for d2, i2, e in ev if e['kind'] == 'conveyed'), None)
        if conv and a.get('overall'):
            r = slot_seasons(a['year'], a['overall'], conv['date'])
            live = season_of(conv['date']) >= CUR
        elif not conv and a['year'] >= CUR:
            seasons, _, _ = pv(aid, TODAY)
            r = tuple(sorted(seasons.items()))
            live = True
        else:
            r = ()
    elif aid.startswith('swap:'):
        done = ev[-1][2]['to'] == 'RETIRED'
        live = not done or season_of(ev[-1][0]) >= CUR
        r = swap_seasons(aid, slot_seasons) if done else tuple(sorted(pv(aid, TODAY)[0].items()))
    else:
        r = ()
    _R[key], _RLIVE[key] = r, live
    if live:
        mark_live()
    return r


# ---------------------------------------------------------------- what a move brought in: until the player leaves (2.0.0)
# Until 2.0.0 a trade was credited everything a player did for ten years, wherever he went: Toronto's trade for Kawhi
# Leonard got his Clippers seasons, and "left in free agency" then took them back. A move now gets an asset until its
# hold on him ends: he leaves as a free agent, is waived or released, or goes in a sign-and-trade. A trade of him on the
# way passes the hold on, to be ended the same way, and a re-signing keeps it (it is graded too, beside, never added).
# As it turned out that is what happened; at the time it is the chance of it, season by season (control_model.py). A
# pick or draft rights: the slot's seasons by the chance the team still has the man taken there. Every holding is
# credited R(where it starts) less R(where it ends), so the credits still add up to what each team's players produced.
def _cm():
    sys.modules.setdefault('grade', sys.modules[__name__])          # run as a script, this module is __main__
    import control_model
    return control_model


def holder_before(aid, pos):
    ev = EV[aid]
    return ev[pos - 1][2]['to'] if pos else (ev[0][2]['from'] if ev[0][2]['from'] not in NON_TEAM else None)


SIGNED_THEN_TRADED = {(r['id'], r['year'], r['to']) for r in json.load(open(os.path.join(HERE, 'sign_and_trades.json')))['deals']}


@lru_cache(maxsize=None)
def signed_and_traded(aid, pos):
    """Whether this trade of a player was a sign-and-trade: a free agent his old team signed only to send him on, so it
    could not simply have kept him. It takes evidence of the new deal, not a jump in pay between two seasons, which an
    extension or a minimum scale also makes (B440: Kawhi Leonard to Toronto, 2018, read as one). From July 2005:
    sign_and_trades.json, or his old team signing him that week. Before: ESPN's word (2000 on), that signing, or an
    expired contract with his pay up by a quarter to at least 3% of the cap (51 of 76 right where the lists can check it,
    and the misses there are extensions, which this skips where one is on file)."""
    d, _, e = EV[aid][pos]
    if e['kind'] not in ('trade', 'sale') or not aid.startswith('player:'):
        return False
    if (aid, int(d[:4]), e['to']) in SIGNED_THEN_TRADED:       # published ones first: two of February 2008 were made in season
        return True
    if d[5:7] < '07' or SN.in_season(d) or rights_window(aid, d):
        return False
    fa, near = f'{d[:4]}-07-01', lambda x: abs((dt.date.fromisoformat(x) - dt.date.fromisoformat(d)).days) <= 3
    signed = [x[0] for x in EV[aid] if fa <= x[0] and x[2]['kind'] in ('sign', 're-sign') and x[2]['to'] == e['from']]
    if any(near(x) for x in signed):
        return True
    if d >= '2005-07-01' or any(x < d for x in signed):        # signed his new deal weeks before: an ordinary trade
        return False
    if is_sign_and_trade(d, [aid]):
        return True
    import salary_slots as SAL
    y, br = int(d[:4]) + 1, aid[7:]
    was, now = (SAL.pay_share(br, y - 1), SAL.pay_share(br, y)) if SAL.AVAILABLE else (None, None)
    return bool(was and now and now >= 0.03 and now >= 1.25 * was and _cm().contract(aid, e['from'], f'{d[:4]}-06-30')[0] == 1)


@lru_cache(maxsize=None)
def hold_ends(aid, pos):
    """The event that ends the hold beginning at EV[aid][pos], or None while it lasts."""
    ev = EV[aid]
    for k in range(pos + 1, len(ev)):
        e = ev[k][2]
        if e['kind'] in ENDS and holder_before(aid, k) == e['from'] or signed_and_traded(aid, k):
            return k
    return None


ENDS = ('waive', 'release', 'lapsed (inferred)')


@lru_cache(maxsize=None)
def slot_held(Y, ov, day):
    """slot_seasons by the chance, as known on draft day, that the team still has the man taken there."""
    M = _cm().version(day)
    return tuple((y, v * _cm().slot_weight(Y, ov, y, v, day, M)) for y, v in slot_seasons(Y, ov, day))


_H, _HLIVE = {}, {}


def held(aid, pos):
    """What the hold beginning at EV[aid][pos] brought, by season: R there less R where it ended; while it lasts, the
    seasons to come by the chance it still does. At an event that ends one, the next: what his next team got."""
    if pos is None:
        return ()
    key = (aid, pos)
    if key not in _H:
        _H[key], _HLIVE[key] = tracked(lambda: _held(aid, pos))
    if _HLIVE[key]:
        mark_live()
    return _H[key]


def before_sold(aid, draft_day, pos):
    """Whether EV[aid][pos] comes before his rights were traded on in a later deal of its own (rights_sold)."""
    k = rights_sold(aid, draft_day)
    return k is None or pos < k


def in_rights(aid, pos):
    """Draft rights still held along the chain from the draft at this event: valued at the slot (R)."""
    ev = EV[aid]
    rw = rights_window(aid, ev[pos][0]) if aid.startswith('player:') else None
    if rw and ev[pos][2]['to'] not in NON_TEAM and not any(x[2]['to'] in NON_TEAM or x[2]['from'] in NON_TEAM for x in ev[:pos + 1]
                                                          if x[0] >= rw[2] and x[2]['kind'] != 'drafted') and before_sold(aid, rw[2], pos):
        return rw
    return None


def _held(aid, pos):
    rw = in_rights(aid, pos)
    if rw:
        R(aid, pos)                                        # (marks the value live while his first season has not begun)
        return slot_held(*rw)
    if aid.startswith('swap:') and EV[aid][-1][2]['to'] == 'RETIRED':
        R(aid, pos)                                        # (marks the value live, as above)
        return swap_seasons(aid, slot_held)
    if aid.startswith(('pick:', 'swap:')):
        r, a = R(aid, pos), A[aid]
        conv = next((e for _, _, e in EV[aid] if e['kind'] == 'conveyed'), None)
        if r and conv and a.get('overall'):
            return slot_held(a['year'], a['overall'], conv['date'])
        wt = _cm().pick_weights(aid, TODAY, pv, _cm().version(TODAY)) if r else {}
        return tuple((y, v * wt.get(y, 0.0)) for y, v in r)
    end = hold_ends(aid, pos)
    r = R(aid, pos)
    if end is not None:
        return stream_sum([(1, r), (-1, R(aid, end))])
    if not any(y >= NOW_SEASON for y, _ in r):
        return r
    holder = EV[aid][-1][2]['to']
    wt = _cm().on_the_day(aid, holder, TODAY) if holder not in NON_TEAM else _cm().on_the_day(aid, EV[aid][-1][2]['from'], TODAY, True)
    return tuple((y, v if y < NOW_SEASON else v * wt.get(y, 0.0)) for y, v in r)


def career_held(aid, day, career, pos=None):
    """A drafted player's career (by season) until the hold that began with his draft (or at EV[aid][pos]) ended."""
    ev = EV.get(aid, [])
    if pos is None:
        pos = next((k for k, x in enumerate(ev) if x[2]['kind'] == 'drafted' and x[0] == day), None)
    end = hold_ends(aid, pos) if pos is not None else None
    if end is not None:
        return stream_sum([(1, career), (-1, R(aid, end))])
    if not any(y >= NOW_SEASON for y, _ in career) or not ev or ev[-1][2]['to'] in NON_TEAM:
        return career
    wt = _cm().on_the_day(aid, ev[-1][2]['to'], TODAY)
    return tuple((y, v if y < NOW_SEASON else v * wt.get(y, 0.0)) for y, v in career)


def kept_held(aid, pos):
    """What keeping a player brought, from his hold at EV[aid][pos] until it ended. A drafted man's hold began with his draft rights,
    which are worth the slot (the draft grade carries the rest of him), so his is read from his seasons: Stephen Curry's 2021
    extension counted as nothing before Dec 23, 2026 (B493)."""
    rw = in_rights(aid, pos)
    if not rw:
        return held(aid, pos)
    pid, vid, (y, _, dd) = pid_of(aid), vid_of(aid), rw
    car = collections.Counter({y_: VAL[(vid, y_)] for y_ in range(y + 1, NOW_SEASON + 1) if (vid, y_) in VAL})
    if active(vid) or active(pid):
        for y_, v_ in pv(aid, TODAY)[0].items():
            if y_ >= NOW_SEASON:
                car[y_] += v_
        mark_live()
    return career_held(aid, dd, tuple(sorted(car.items())), pos)


def expected(aid, team, day, new_deal=False):
    """What `team`'s hold on an asset was expected to bring, by season, as known on the day -> ({season: value}, whether
    a model saw later seasons, the model). new_deal: a free agent, whose next contract's length is not known."""
    s, early, m = pv(aid, day)
    if not s:
        return {}, early, m
    if aid.startswith(('pick:', 'swap:')):
        wt = _cm().pick_weights(aid, day, pv, _cm().version(day))
    else:
        wt = _cm().on_the_day(aid, team, day, new_deal)
    return {y: v * wt.get(y, 0.0) for y, v in s.items()}, early, m


def expected_total(aid, team, day, y0, new_deal=False, first=0):
    s, early, m = expected(aid, team, day, new_deal)
    return sum(v * w(y, y0) for y, v in s.items() if max(y0, first) <= y < y0 + HORIZON), early, m


def trade_parts(tx, team, day):
    """[(sign, {season: value}, early, model)] at the time, for every asset a team took in (+) or sent out (-)."""
    moves = [e for e in BYTX.get(tx, []) if e['kind'] in ('trade', 'sale')]
    ins, outs = {e['asset'] for e in moves if e['to'] == team}, {e['asset'] for e in moves if e['from'] == team}
    out, asright = [], set()
    for sw, two in swaps.paired(TR.get(tx, {}).get('date'), moves, lambda a: A[a].get('overall')):     # two picks the page lists that were a right to swap
        asright |= set(two)
        if team in sw['teams']:
            s, early, m = swaps.seasons(sw, day)
            wt = swaps.weights(sw, day, season_of(day), HORIZON, _cm()._rookie_step, _cm().version(day))
            out.append((1 if team == sw['teams'][1] else -1, {y: v * wt.get(y, 0.0) for y, v in s.items()}, early, m))
    for e in moves:
        a = e['asset']
        if a in ins and a in outs or team not in (e['to'], e['from']) or a in asright:
            continue
        snt = signed_and_traded(a, pos_of(a, tx, e['kind'], e['from'], e['to'], e['date'])) if a.startswith('player:') else False
        out.append((1 if e['to'] == team else -1,) + expected(a, e['from'], day, snt))
    return out


def at_seasons(d):
    """An asset move's at-the-time points by season, undiscounted, as known on the agreement day (titles_dec)."""
    if d['type'] in ('trade', 'sign-and-trade'):
        return stream_sum([(sg, tuple(s.items())) for sg, s, _, _ in trade_parts(d['tx'], d['team'], d['agreed'])])
    gone = d['type'] in ('waiver', 'release', 'left in free agency')
    first = extension_starts(d['asset'], d['team'], d['agreed'])[0] if d['type'] == 'extension' else 0
    return stream_sum([(-1 if gone else 1, tuple((y, v) for y, v in expected(d['asset'], d['team'], d['agreed'], gone)[0].items() if y >= first))])


def extension_starts(aid, team, day):
    """(the first season an extension covers, by its end year, whether the contract file says so). Until it starts he is under the
    contract he had, so what he gives before then is not what the extension kept (B457: Jakob Poeltl's July 2025 extension starts
    in 2027-28, and two seasons already paid for counted in it). Not on file: the season after the one it was signed in."""
    import salary_slots as SAL
    s = SAL.extension_start(aid, team, day)
    return (s, True) if s else (season_of(day) + 1, False)


def own_from(aid, d, team, games_after=None):
    """What an asset `team` holds at the start of day d went on to produce from then on, by season: the realized
    counterpart of pv(aid, d) (GM Value Added as it turned out values what a GM inherited and left this way). A player:
    his production from d (the rest of that season at `team` by the share of its games still to play, and at the
    teams that held him after, every later season in full) plus his projection for seasons not yet complete; draft
    rights still on the drafting chain: the slot; a pick: its slot's expectation once used, else the pick model."""
    ev = EV.get(aid, [])
    if aid.startswith('player:'):
        rw = rights_window(aid, d)
        k = rights_sold(aid, rw[2]) if rw else None
        if rw and (k is None or d <= ev[k][0]) and not any(x[2]['to'] in NON_TEAM or x[2]['from'] in NON_TEAM for x in ev if rw[2] <= x[0] < d and x[2]['kind'] != 'drafted'):
            return slot_seasons(*rw)
        pid = vid_of(aid)
        y0 = season_of(d)
        end0 = f'{y0}-07-01'
        later = {e['to'] for dd, i, e in ev if d <= dd < end0 and e['to'] not in NON_TEAM and e['to'] != team}
        out = collections.Counter()
        for y in range(y0, NOW_SEASON + 1):
            v = VAL.get((pid, y))
            if v is None:
                continue
            if y == y0:
                sh = SHARE.get((pid, y), {})
                v = v * (sh.get(team, 0.0) * (1.0 if games_after is None else games_after) + sum(sh.get(t, 0.0) for t in later))
            out[y] += v
        if active(pid) or (pid != pid_of(aid) and active(pid_of(aid))):
            seasons, _, _ = pv(aid, TODAY)
            for y, v in seasons.items():
                if y >= NOW_SEASON:
                    out[y] += v
        return tuple(sorted(out.items()))
    if aid.startswith('pick:') and A.get(aid, {}).get('year'):
        a = A[aid]
        conv = next((e for dd, i, e in ev if e['kind'] == 'conveyed'), None)
        if conv and a.get('overall'):
            return slot_seasons(a['year'], a['overall'], conv['date'])
        if not conv and a['year'] >= CUR:
            seasons, _, _ = pv(aid, TODAY)
            return tuple(sorted(seasons.items()))
    return ()


def pos_of(aid, tx, kind, frm, to, d):
    return POS.get((aid, tx, kind, frm, to, d))


def stream_sum(parts):
    """[(sign, stream)] -> one stream."""
    out = collections.Counter()
    for sign, st in parts:
        for y, v in st:
            out[y] += sign * v
    return tuple(sorted((y, v) for y, v in out.items() if v))


def horizon(stream, y0):
    return sum(v * w(y, y0) for y, v in stream if y0 <= y < y0 + HORIZON)


STREAMS = {}          # decision id -> its stream, for conserve.py
KEPT = {}             # decision id -> the season stream behind a grade that is shown, not conserved (value kept by a
                      # re-signing or extension, a coach hire's or firing's wins at 31.7 points), for the titles split


def rv_total(aid, team, since, y0):
    return sum(v * w(y, y0) for y, v in rv(aid, team, since) if y0 <= y < y0 + HORIZON)


def rookie_draft(year, overall):
    """(year, overall) for a pick of the newest draft class, the one whose first season is the season in progress or the
    next, else None: snapshots.project's draft argument, which values him by his slot only while he has no completed NBA
    season (B65). An older pick who has never played keeps the undrafted average, as before (Reply 18: the slot for a
    rookie who truly has no projection)."""
    return (year, overall) if year >= NOW_SEASON - 1 else None


def draft_of(aid):
    """rookie_draft for a player's asset id, or None."""
    dr = A.get(aid, {}).get('drafted')
    return rookie_draft(dr[0], dr[1]) if dr else None


def career_total(pid, y0, proj_id=None, draft=None):
    """Everything a player produced (any team) over the horizon, plus his projection for seasons not yet played.
    draft: (year, overall), his draft slot, which values him only while he has no completed NBA season (B65)."""
    tot = 0.0
    for y in range(y0, min(y0 + HORIZON, NOW_SEASON + 1)):
        tot += VAL.get((pid, y), 0.0) * w(y, y0)
    if y0 + HORIZON > NOW_SEASON:
        seasons, _ = pv_player_seasons(proj_id or pid, TODAY, draft=draft)
        tot += sum(v * w(y, y0) for y, v in seasons.items() if max(y0, NOW_SEASON) <= y < y0 + HORIZON)
    return tot


# ---------------------------------------------------------------- confidence and credit
LEANS = 50                          # points (about a win and a half): below it a small sample moves nothing anyone would notice


def small_sample(aid, date):
    """'small sample: ...' where a player the grade that day leans on had barely played: under proj.ENOUGH possessions over his last three seasons
    and the one under way. None for a man who had not played yet: he is priced at his draft slot, an average by design."""
    pid = pid_of(aid)
    bp, T, ys = SN.BY.get(pid, {}), SN.origin(date), SN.in_season(date)
    if not T:
        return None
    n = sum(r['poss82'] for y, r in bp.items() if T - 3 < y <= T)
    if n < SN.proj.ENOUGH and ys and ys >= 1997 and isinstance(pid, int):
        xs = SN.instream.std(SN.instream.shared(), pid, ys, date)
        n += 1000 * xs[SN.instream.STD_NAMES.index('poss_k')] if xs else 0
    if not 0 < n < SN.proj.ENOUGH or abs(pv_total(aid, date, season_of(date))[0] or 0) < LEANS:
        return None
    return f"small sample: {A.get(aid, {}).get('name') or 'he'} had played {n:,.0f} NBA possessions in three seasons, so the grade that day leans on an average as much as on him"


def low_conf(tx, assets, date):
    why = [x for x in (small_sample(a, date) for a in assets if a.startswith('player:')) if x]
    if tx and tx in REP_TX:
        why.append('a repaired ledger event in this transaction')
    for a in assets:
        if any(lo <= date <= hi for lo, hi in REP_ASSET.get(a, [])):
            why.append(f'{a} was in an uncertain stretch of the ledger')
            break
    return why


def credit(team, date):
    seg = credit_on(C, team, date)
    if not seg:
        return {'people': [], 'note': 'nobody credited (no head of basketball operations named)'}
    if seg.get('vacancy'):
        return {'people': [], 'note': 'vacancy'}
    return {'people': [{'person': p['person'], 'tenure_id': p['tenure_id'], 'weight': p['weight']} for p in seg['people']],
            'split': seg.get('split'), 'date_unknown': seg.get('date_unknown'), 'flag': seg.get('flag')}


# ---------------------------------------------------------------- decisions
def sign_and_trades():
    """(date, player) pairs ESPN describes as signed and then traded (2000 on): the player was a free agent."""
    from ledger import pname
    out = []
    for r in json.load(open(os.path.join(OUT, 'espn_tx.json'))):
        m = re.search(r'[Ss]igned (?:and traded the contract of )?(?:[A-Z]{1,2}(?:-[A-Z])? )?([A-Z][\w\.\'\-]+(?: [A-Z][\w\.\'\-]+){1,3})(?: and traded him| to\b.*sign-and-trade)', r['text']) \
            or re.search(r'(?:[A-Z]{1,2} )([A-Z][\w\.\'\-]+(?: [A-Z][\w\.\'\-]+){1,3})[^.]{0,80}sign-and-trade', r['text'])
        if m:
            out.append((r['date'], pname(m.group(1))))
    return out


SNT = None


def is_sign_and_trade(date, assets):
    global SNT
    from ledger import pname
    if SNT is None:
        SNT = sign_and_trades()
    names = {pname(A.get(a, {}).get('name') or '') for a in assets if a.startswith('player:')}
    d0 = dt.date.fromisoformat(date)
    return any(n in names and abs((dt.date.fromisoformat(d) - d0).days) <= 3 for d, n in SNT)


def sales():
    """Players and picks sold for cash: decisions like any trade, which the transaction table does not list."""
    out = {}
    for tx, es in BYTX.items():
        if tx and tx not in TR and any(e['kind'] == 'sale' for e in es):
            e = next(e for e in es if e['kind'] == 'sale')
            nm = A.get(e['asset'], {}).get('name') or e['asset'].split(':', 1)[1]
            out[tx] = {'tx': tx, 'date': e['date'], 'agreed': e['date'], 'text': f"The {e['from']} sold {nm} to the {e['to']}.", 'source': e.get('source')}
    return out


def trades():
    out = []
    for tx, t in list(TR.items()) + list(sales().items()):
        moves = [e for e in BYTX.get(tx, []) if e['kind'] in ('trade', 'sale')]
        teams = {e['from'] for e in moves} | {e['to'] for e in moves}
        agreed = t.get('agreed') or t['date']
        y0 = season_of(agreed)
        for team in sorted(x for x in teams if x not in NON_TEAM):
            ins = [e['asset'] for e in moves if e['to'] == team]
            outs = [(e['asset'], e['to']) for e in moves if e['from'] == team]
            both = set(ins) & {a for a, _ in outs}          # a source's repeated listing moves an asset there and back: it nets out
            ins = [a for a in ins if a not in both]
            outs = [(a, r) for a, r in outs if a not in both]
            if not ins and not outs:
                continue
            snt = is_sign_and_trade(t['date'], ins + [a for a, _ in outs])
            sid = stable_id({'type': 'sign-and-trade' if snt else 'trade', 'team': team, 'agreed': agreed, 'in': ins, 'out': [a for a, _ in outs]})
            if sid in FROZ and not t.get('picks_open'):
                at_time_of(sid, None)
                parts = []
                early, at = False, None
            else:
                CARRIED['at the time computed'] += 1
                parts = trade_parts(tx, team, agreed)
                early = any(x[2] for x in parts)
                at = None if early else sum(sg * sum(v * w(y, y0) for y, v in s.items() if y0 <= y < y0 + HORIZON) for sg, s, _, _ in parts)
            def brought(added, ins=ins, outs=outs, team=team, tx=tx):
                """What came in less what went out. added: the conserved stream, where a man sent out in a sign-and-trade
                counts nothing (his old hold had ended); the grade counts what his new team got, both sides alike."""
                out_ = {a for a, _ in outs}
                at_ = lambda e: pos_of(e['asset'], tx, e['kind'], e['from'], e['to'], e['date'])
                parts = [(1, held(e['asset'], at_(e))) for e in moves if e['to'] == team and e['asset'] in ins]
                parts += [(-1, held(e['asset'], at_(e))) for e in moves if e['from'] == team and e['asset'] in out_
                          and not (added and at_(e) is not None and signed_and_traded(e['asset'], at_(e)))]
                return stream_sum(parts)
            st = turned_out(sid, lambda: brought(False))
            STREAMS.setdefault(sid, turned_out(sid + '+', lambda: brought(True)))       # a decision listed twice: the first, as the duplicates rule keeps
            KEPT.setdefault(sid, st)
            to = horizon(st, y0)
            lc = low_conf(tx, ins + [a for a, _ in outs], t['date'])
            if t['date'] < '2017-01-01' and any(a.startswith('pick:') and not (A.get(a, {}).get('notes') or a in SN.TERMS) and A.get(a, {}).get('year')
                                                and t['date'] < f"{A[a]['year']}-06-01" for a in ins + [a for a, _ in outs]):   # a future pick, terms not in our sources
                lc.append('a pick traded before 2017 with protections unknown')
            if any(a.startswith('swap:') and 'low confidence' in str(A.get(a, {}).get('basis')) for a in ins + [a for a, _ in outs]):
                lc.append('a swap whose outcome is computed, not stated')
            if snt:
                lc.append('pending the Contract tab: a sign-and-trade (ESPN), so the player was a free agent the team could not simply keep')
            out.append({'type': 'sign-and-trade' if snt else 'trade', 'team': team, 'date': t['date'], 'agreed': agreed, 'tx': tx, 'in': ins, 'out': [a for a, _ in outs],
                        'at_time': None if at is None else round(at, 1), 'turned_out': round(to, 1),
                        'at_time_note': 'not enough earlier data: the snapshot used a model that saw later seasons' if early else None,
                        'models': sorted({x[3] for x in parts if x[3]}), 'low_confidence': lc, 'credit': credit(team, agreed), 'text': t['text'][:300],
                        **({'picks_open': True} if t.get('picks_open') else {})})
    return out


# A deal made with the draft often went through days or weeks later, once the league year turned. The choice, and so the
# grade, belongs to the team it was made for; a man traded on later was still picked by the team that picked him (B550).
DEAL_DAYS = 17                                            # drafted June 20, 2019, official July 7: the longest wait the feeds show for one


def made_with_the_draft(aid, day, frm, draft_day):
    """Whether a trade of draft rights was agreed with the draft: what a source says (facts.RIGHTS_DEALS), else by the days between."""
    import facts
    f = facts.RIGHTS_DEALS.get((aid, day, frm))
    return f[0] if f else (dt.date.fromisoformat(day) - dt.date.fromisoformat(draft_day)).days <= DEAL_DAYS


def rights_chain(aid, draft_day, drafter):
    """(who the pick was made for, whether he was already the drafting team's when it drafted him, the place in EV[aid] of the
    first later trade of his rights or None). The chain follows the rights from the drafting team through deals made with the
    draft. It stops when they go to the pool (a team that signs him from there signed a free agent)."""
    ev, opener = EV.get(aid, []), season_opener_after(draft_day)
    k = next((k for k, (d, _, e) in enumerate(ev) if d == draft_day and e['kind'] == 'drafted'), None)
    if k is None:
        return drafter, False, None
    holder, already, day = ev[k][2]['to'], k > 0 and ev[k - 1][2]['to'] == ev[k][2]['to'], draft_day
    left = [n for n in range(k + 1, len(ev)) if ev[n][0] < opener]
    moved = False                                          # traded on this day already: a repair then only undoes a wrong order
    while True:
        out = [n for n in left if ev[n][0] >= day and ev[n][2]['from'] == holder and not (moved and ev[n][0] == day and ev[n][2]['kind'] == 'repair')]
        # a trade before a repair: two deals of one day can be on file in the wrong order with repairs between them (Brandon Boston Jr. 2021)
        n = next((n for n in out if ev[n][2]['kind'] in ('trade', 'sale') and ev[n][0] == ev[out[0]][0]), out[0] if out else None)
        if n is None or ev[n][2]['to'] in NON_TEAM:
            return holder, already, None
        if not made_with_the_draft(aid, ev[n][0], holder, draft_day):
            return holder, already, n
        left.remove(n)
        day, holder, moved = ev[n][0], ev[n][2]['to'], ev[n][2]['kind'] != 'repair'


def rights_holder(aid, draft_day, drafter):
    """(who the pick was made for, whether he was already the drafting team's when it drafted him)."""
    return rights_chain(aid, draft_day, drafter)[:2]


@lru_cache(maxsize=None)
def rights_sold(aid, draft_day):
    """The place in EV[aid] of the first trade of his rights that was not made with the draft, before his first season; None
    without one. From there on he counts as the player he became, not as his slot: the draft grade is the first team's."""
    return rights_chain(aid, draft_day, None)[2]


SLOT_LABEL = 'graded against the slot; no consensus board exists for this draft, so no grade at the time'


def drafts():
    from ledger import drafts as D_
    import consensus
    DD = D_()
    CG = consensus.Grader(sys.modules[__name__])
    out = []
    for y, d in DD.items():
        if y < 1980:
            continue
        board = CG.grade(y, DD)            # {overall: consensus grade} where two or more boards exist
        field = CG.field(y, d['picks'])    # {overall: the next players he could have taken}
        for rnd, ov, team, br, name in d['picks']:
            if not br or ov > 60:
                continue
            pid = nba_id(br, name)
            vid = VID.get(br) or pid
            cm, early = SN.cmodel(SN.origin(d['date']) or 1985)
            # the slot's expectation as of the draft (point in time), ten seasons, discounted
            slot_exp = sum(v * w(z, y + 1) for z, v in slot_seasons(y, ov, d['date']))
            factor = classes.class_factor(y, ov) if ov <= 30 else 1.0
            got = career_total(vid, y + 1, proj_id=pid, draft=rookie_draft(y, ov))     # B65: a rookie with no NBA season yet is his slot
            note = None
            aid = f'player:{br}'
            chose, already = rights_holder(aid, d['date'], team)
            drafted_by = team
            if chose != team:
                team = chose          # drafted for a trade partner: the choice was theirs, and so is the grade
            if y < 1990 or early:
                note = 'not enough earlier data: no pick curve fit on drafts before this one'
            car = collections.Counter({y_: VAL[(vid, y_)] for y_ in range(y + 1, NOW_SEASON + 1) if (vid, y_) in VAL})
            if y + 1 + HORIZON > NOW_SEASON:
                for y_, v_ in pv_player_seasons(pid, TODAY, draft=rookie_draft(y, ov))[0].items():
                    if y_ >= NOW_SEASON:
                        car[y_] += v_
            # (a player already on the drafting team's books when it drafted him: nothing new arrives, so the draft adds
            # nothing to the conserved total; his value is the move's that first brought him)
            # (what the draft added to the roster: his seasons until he left. The grade keeps his whole career, wherever he
            # played it: it measures who was picked, not how long he was kept)
            did = stable_id({'type': 'draft', 'team': team, 'agreed': d['date'], 'slot': ov})
            car = tuple(sorted(car.items()))
            STREAMS[did] = () if already else stream_sum([(1, career_held(f'player:{br}', d['date'], car)), (-1, slot_held(y, ov, d['date']))])
            KEPT[did] = () if already else stream_sum([(1, car), (-1, slot_seasons(y, ov, d['date']))])
            row = {'type': 'draft', 'team': team, 'date': d['date'], 'agreed': d['date'], 'player': name, 'player_id': pid, 'player_br': br, 'slot': ov, 'round': rnd,
                   'slot_expected': round(slot_exp, 1), 'outcome': round(got, 1), 'turned_out_slot': round(got - slot_exp, 1),
                   'turned_out': round(got - slot_exp, 1), 'at_time': None, 'grade_basis': 'slot', 'grade_label': SLOT_LABEL,
                   'drafted_by': drafted_by if drafted_by != team else None,
                   'at_time_note': note or 'no consensus board for this draft, so no grade at the time',
                   'models': [cm['version']], 'low_confidence': [], 'credit': credit(team, d['date'])}
            cg = board.get(ov)
            f = field.get(ov)
            if f:
                row.update({'field_basis': f['basis'], 'field': [{'br': x, 'player': nm_, 'outcome': round(v_, 1)} for x, nm_, v_ in f['players']],
                            'field_average': round(f['average'], 1), 'turned_out_field': round(got - f['average'], 1)})
            # B36 (Dec 2026): a class is graded as it turned out only once its first season is over. The 2026 class had
            # no NBA ids yet (nba_id finds none of the 60), so every pick fell back to one undrafted projection (45.3):
            # 36 of 60 graded exactly 0 and the rest by the board alone (Peterson -371; Wilson and Flemings identical)
            too_early = not (y + 1 < NOW_SEASON or TODAY >= f'{y + 1}-07-01')
            if cg:
                # at the time, graded against the consensus board: the chosen player's rank against the best still
                # available. As it turned out, against the slot, like every draft (the conserved stream above)
                bpa = cg['best_available']
                row.update({'grade_basis': 'consensus', 'grade_label': f"graded against the slot; at the time, against the consensus board ({len(consensus.BOARDS[str(y)]['sources'])} boards)",
                            'consensus_rank': cg['consensus_rank'], 'best_available_br': bpa, 'best_available': CG.name(bpa, y, DD),
                            'best_available_rank': cg['best_available_rank'], 'boards_split': cg['boards_split'], 'easy_pick': cg['easy'],
                            'at_time': round(cg['at_time'], 1), 'at_time_note': cg['board_note'],
                            'ev_curve': cg['ev_curve']})
                n_board = row['board_size'] = cg.get('board_size')
                for k in ('consensus_rank', 'best_available_rank'):
                    if n_board and row[k] is not None and row[k] > n_board:
                        row[k + '_math'], row[k] = row[k], None          # shown as unranked; the math keeps the rank past the board
                if row.get('consensus_rank_math'):
                    row['low_confidence'].append(f"unranked (board lists {n_board}): graded as rank {row['consensus_rank_math']}")
            pick_value = classes.choice(y, ov) if ov <= 30 else None
            if pick_value is not None:
                # from 2014 the first round is graded on the day by who he was (classes.py): the value of the man chosen, from
                # what was known that night, less the value of the slot in that class. The boards' ranks stay beside it
                x = classes._F['drafts'][str(y)]
                row.update({'at_time': round(pick_value * slot_exp, 1), 'grade_label': 'as it turned out, against what the slot usually produces; at the time, by what was known of him that night against the slot in this class',
                            'at_time_note': f"valued from the boards, college or overseas stats, age, wingspan, vertical, steals and blocks: {x['own_value'][str(ov)]:.0f} points over five seasons, against {x['class_value'][ov - 1]:.0f} for the No. {ov} pick in this class ({x['ordinary'][ov - 1]:.0f} in an ordinary one)"})
            row['class_factor'], row['slot_ordinary'] = factor, round(slot_exp, 1)
            if too_early:
                row.update({'turned_out': None, 'turned_out_slot': None, 'outcome': None, 'turned_out_field': None, 'field_average': None, 'field': None,
                            'turned_out_note': f'too early: graded as it turned out after his first season ({y}-{str(y + 1)[2:]})'})
            out.append(row)
    return out


# beside every re-signing and extension: its value is what the team kept, whatever he costs; the grade against cost has the pay
KEPT_NOTE = 'value kept, whatever he costs: see his grade against cost'
WITH_PICK = 'no grade of its own: his first contract is part of the pick'
WITH_TRADE = 'no grade of its own: his first contract is part of the trade that brought his draft rights'


def first_deal(aid, pos):
    """Why a man's first contract after his draft has no grade of its own, or None for any other move (B481, Adam, Dec 23, 2026: "why are
    we grading draft picks double?"). It is the first signing on file since he was drafted, by the team that held his rights, before he
    had played in the NBA, whether days or years after the draft (Jokic 2015). His rights came with the pick or a trade, which has the grade."""
    ev = EV[aid]
    d, _, e = ev[pos]
    k = max((i for i in range(pos) if ev[i][2]['kind'] == 'drafted'), default=None)
    if e['kind'] != 're-sign' or k is None or ev[pos - 1][2]['to'] != e['to'] or any(x[2]['kind'] in ('sign', 'claim', 're-sign') for x in ev[k + 1:pos]):
        return None
    vid, y0 = vid_of(aid), season_of(d)
    if any(VAL.get((vid, y)) is not None for y in range(int(ev[k][0][:4]) + 1, y0)):          # he played first: an old record that lacks his first deal
        return None
    return WITH_PICK if ev[k][2]['to'] == e['to'] else WITH_TRADE


def roster_moves():
    """Signings, claims, waivers, releases, inferred lapses; re-signings and extensions from the transaction text."""
    out = []
    for aid, ev in EV.items():
        if not aid.startswith('player:'):
            continue
        for pos, (d, i, e) in enumerate(ev):
            k = e['kind']
            if k in ('sign', 'claim', 're-sign'):
                team, sign = e['to'], 1
            elif k in ('waive', 'release', 'lapsed (inferred)'):
                team, sign = e['from'], -1
            else:
                continue
            # who held him just before this move (his first recorded move out of a team: that team, from before 1979-80)
            before = ev[pos - 1][2]['to'] if pos else (e['from'] if e['from'] not in NON_TEAM else None)
            if team in NON_TEAM:
                continue
            y0 = season_of(d)
            typ = {'sign': 'signing', 'claim': 'waiver claim', 're-sign': 're-signing', 'waive': 'waiver', 'release': 'release', 'lapsed (inferred)': 'left in free agency'}[k]
            sid = stable_id({'type': typ, 'team': team, 'agreed': d, 'asset': aid})
            why = first_deal(aid, pos)
            if why:
                out.append({'type': typ, 'contract': e.get('contract'), 'rights': e.get('rights'), 'first_deal': True, 'team': team, 'date': d, 'agreed': d, 'asset': aid,
                            'player': A.get(aid, {}).get('name'), 'additive': False, 'at_time': None, 'turned_out': None, 'at_time_note': why, 'turned_out_note': why,
                            'models': [], 'low_confidence': low_conf(e.get('tx'), [aid], d), 'credit': credit(team, d), 'source': e.get('source')})
                continue
            at, early, model = at_time_of(sid, lambda: expected_total(aid, team, d, y0, sign < 0))
            additive, retained = True, None
            if sign > 0 and before == team:
                # he was already this team's (its draft rights, a player it re-signs, a sign-and-trade's other half):
                # no value moves, so the move is credited nothing; the value is the decision's that brought him in.
                # A re-signing's value kept (what letting him walk would have cost) is shown, not added.
                st = ()
                if k == 're-sign':
                    kept = turned_out(sid, lambda: kept_held(aid, pos))
                    additive, retained = False, horizon(kept, y0)
                    KEPT[sid] = kept
            elif sign > 0:
                st = turned_out(sid, lambda: held(aid, pos))
            else:
                # his hold ended here, so nothing more was credited to take back; the grade shows what his next team got
                st = ()
                kept = turned_out(sid, lambda: stream_sum([(-1, held(aid, pos))])) if before == team else ()
                KEPT.setdefault(sid, kept)
                additive, retained = False, horizon(kept, y0)
            if additive:
                # a decision listed twice: the first copy's stream, the one the duplicates rule keeps and an incremental
                # night carries over (the last copy's, before Nov 25, 2026, so a full rebuild could disagree with it)
                STREAMS.setdefault(sid, st)
            to = retained if retained is not None else horizon(st, y0)
            lc = low_conf(e.get('tx'), [aid], d)
            if k == 'lapsed (inferred)':
                lc.append('the departure is inferred (no transaction; the Contract tab will date it)')
                lc.append('pending the Contract tab: whether the team could have kept him (a free agent may simply leave)')
            if k == 're-sign':
                lc.append(KEPT_NOTE)
            if sign > 0 and before == team and k != 're-sign':
                lc.append('already his team\'s: credited to the move that brought him (his draft, or the trade)')
            out.append({'type': typ, 'contract': e.get('contract'), 'rights': e.get('rights'), 'team': team, 'date': d, 'agreed': d, 'asset': aid, 'player': A.get(aid, {}).get('name'),
                        'additive': additive,
                        'at_time': None if early or at is None else round(sign * at, 1), 'turned_out': round(to, 1),
                        'at_time_note': 'not enough earlier data: the snapshot used a model that saw later seasons' if early else None,
                        'models': [model] if model else [], 'low_confidence': lc, 'credit': credit(team, d), 'source': e.get('source')})
    # re-signings and extensions: no asset moves, so they come from the transaction text
    from ledger import paragraphs, parse
    for p in paragraphs():
        r = parse(p)
        if r['kind'] not in ('resign', 'extend') or not r.get('players') or not r.get('to') or not r['date']:
            continue
        aid = f"player:{r['players'][0]['id']}"
        if r['kind'] == 'resign' and any(e['kind'] == 're-sign' and d == r['date'] for d, i, e in EV.get(aid, [])):
            continue
        y0 = season_of(r['date'])
        typ = 'extension' if r['kind'] == 'extend' else 're-signing'
        sid = stable_id({'type': typ, 'team': r['to'], 'agreed': r['date'], 'asset': aid})
        first, filed = extension_starts(aid, r['to'], r['date']) if typ == 'extension' else (y0, True)
        at, early, model = at_time_of(sid, lambda: expected_total(aid, r['to'], r['date'], y0, first=first))
        ev = EV.get(aid, [])
        p_ = max((k for k, (d_, i_, e_) in enumerate(ev) if d_ <= r['date']), default=None)
        kept = turned_out(sid, lambda: tuple((y, v) for y, v in kept_held(aid, p_) if y >= first)) if p_ is not None else ()
        KEPT[sid] = kept
        to = horizon(kept, y0) if p_ is not None else 0.0   # value kept: shown, not added
        waits = first > NOW_SEASON                          # nothing of it has turned out yet
        out.append({'type': typ, 'team': r['to'], 'date': r['date'], 'agreed': r['date'], 'asset': aid, 'additive': False,
                    'player': r['players'][0]['name'], 'at_time': None if early or at is None else round(at, 1), 'turned_out': None if waits else round(to, 1),
                    'at_time_note': 'not enough earlier data' if early else None, 'models': [model] if model else [],
                    **({'starts': f'{first - 1}-{str(first)[2:]}'} if typ == 'extension' else {}),
                    **({'turned_out_note': f'too early: the extension starts in {first - 1}-{str(first)[2:]}'} if waits else {}),
                    'low_confidence': low_conf(None, [aid], r['date']) + [KEPT_NOTE] + ([] if filed else ['its first season is not on file: counted from the season after he signed']),
                    'credit': credit(r['to'], r['date']), 'source': r['source']})
    return out


_CM = []


def coach_moves_loaded():
    """coach_moves.py's spells, each with its hire and its departure (B34, B35, Dec 2026), read once for both coach
    grades: (moves, events, the module)."""
    if not _CM:
        import coach_moves as CM
        mv, ev, _ = CM.load(today=TODAY)
        bad = CM.check(mv)
        print(f'coach moves: {len(mv)} spells, {sum(1 for m in mv if m["hire"] and m["hire"]["estimated"])} hires dated on the first game '
              f'(no source), {len(bad)} changes of head coach without exactly one hire and one departure', flush=True)
        for b in bad[:10]:
            print('   ', b)
        _CM.extend([mv, ev, CM])
    return _CM


def acting_games(tenures):
    """The acting stints a Coaching Savant build from before Dec 2026 still gives the fill-in (coaches.json tenures with
    `acting_for`: Luke Walton's 43 games of 2015-16 for Steve Kerr) -> ({(acting coach, season, team): [g, w]},
    {(head coach of record, season, team): [g, w]}). A build from Dec 2026 on has none: those games are already the head
    coach's on both pages (B27)."""
    acting, held = collections.defaultdict(lambda: [0, 0]), collections.defaultdict(lambda: [0, 0])
    for t in tenures:
        if t.get('acting_for'):
            for k, into in (((t['coach'], t['season'], t['team']), acting), ((t['acting_for'], t['season'], t['team']), held)):
                into[k][0] += t.get('g') or 0
                into[k][1] += t.get('w') or 0
    return acting, held


def season_values(c, acting, held):
    """One coach page's seasons, 2002-03 on -> {(franchise, season end-year): (wins above talent over his games, his
    games / 82)}. The team is the franchise of its day: Charlotte's coaches of 1996-2002 are on New Orleans' line here, as
    the GM tables keep them (until Dec 2026 they were on the 2004 Charlotte club's).
    Acting stints are the head coach of record's whichever Coaching Savant build is published (B27, option C; review of
    Dec 8 2026): a fill-in's games come off his season and go onto the head coach's, at the head coach's expected wins
    per 82 for that season. Until then the at-the-time grade of a firing counted the fill-in's games as the fired man's
    record (Luke Walton's 39-4 for Kerr in his Lakers firing of 2019), and which pages were live at the first frozen run
    decided it for good."""
    seas = {}
    for s_ in c.get('seasons', []):
        wt = (s_.get('exp') or {}).get('w_talent')          # wins above roster talent, per 82 games
        if wt is None or s_['season'] < '2002-03':
            continue
        g, wins = s_.get('g') or 0, s_.get('w') or 0
        ag, aw = acting.get((c['id'], s_['season'], s_['team']), (0, 0))
        hg, hw = held.get((c['id'], s_['season'], s_['team']), (0, 0))
        if ag or hg:
            g2 = g - ag + hg
            if g2 <= 0 or not g:
                continue                                  # a season of acting games only: not his
            exp82 = 82.0 * wins / g - wt                  # what his roster's talent gave him, per 82
            v = (wins - aw + hw) - exp82 * g2 / 82
        else:
            g2, v = g, wt * g / 82                        # (as before: the same floating-point value)
        t = franchise(s_['team'], f"{s_['season'][:4]}-10-01") or s_['team']
        seas[(t, int(s_['season'][:4]) + 1)] = (v, g2 / 82)          # the season's actual games
    return seas


@lru_cache(maxsize=1)
def coach_pages():
    """{coach id: (page, {(franchise, season end-year): (wins above talent over his games, his games / 82)})} from the
    Coaching Savant's pages (season_values)."""
    import glob
    C = json.load(open(os.path.join(REPO, 'public', 'bcs', 'data', 'coaches.json')))
    acting, held = acting_games(C.get('tenures') or [])
    out = {}
    for f in sorted(glob.glob(os.path.join(REPO, 'public', 'bcs', 'c', '*.json'))):   # sorted: directory order differs by machine and checkout
        c = json.load(open(f))
        out[c['id']] = (c, season_values(c, acting, held))
    return out


def _season(y):
    return f'{y - 1}-{str(y)[2:]}'


# What a coach's hire or firing is worth (B461, Dec 22 2026). Tested on every spell since 2002-03 (tests_coaches.py): a
# coach's past wins above talent say nothing about his next team, and projecting him from them misses by more than projecting
# zero does. So no hire or firing has a grade at the time, and a firing has none at all: until then the replacement's wins
# were in the firing's grade and again in his own hire's.
# How a hire turned out is held close to zero until he has coached there for years (Adam, Dec 22 2026: tight grades, since this
# is the number we trust least). One season swings about 8 wins on luck, health and players improving; what lasts of a coach's
# results differs by about 2 wins a season from one spell to the next (283 spells). So a spell of n seasons keeps
# n / (n + 15) of its wins above talent: a tenth or less after a season and a half, a quarter after five, half after fifteen.
COACH_SEASONS = 15.0
COACH_NOTE = "not graded at the time: a coach's record has not predicted how his next team does"
FIRING_NOTE = 'not graded on its own: the coach who followed is graded as a hire'


def took_over_midseason(m, before):
    """Did the man before him coach this team earlier the same season?"""
    p = before.get((m['team'], m['first']))
    return bool(p) and p['seasons'][-1] == m['seasons'][0]      # the season's own label: the 2020 playoffs ran into September


@lru_cache(maxsize=1)
def takeover_rate():
    """Wins above talent per 82 games, for the rest of the season, of a coach who takes over during one: well below zero,
    because teams that change coaches then are having bad years. A summer hire's first season averages about zero."""
    mv, _, _ = coach_moves_loaded()
    pages = coach_pages()
    before = {(x['team'], x['next_first']): x for x in mv if x['next']}
    x = [pages[m['coach']][1].get((m['team'], season_of(m['first']))) for m in mv if m['coach'] in pages and took_over_midseason(m, before)]
    x = [v for v in x if v and v[1] > 0]
    return sum(v for v, g in x) / sum(g for v, g in x) if x else 0.0


def coaches():
    """Coach hires (B35, Dec 2026): one for each spell in coach_moves.py (a man's unbroken run of games at a team), dated
    on the hire or appointment a source dates, else on his first game and flagged "date estimated", and credited to the
    GM in charge that day. An acting coach's games are the head coach of record's, so a fill-in is no hire (B27). Graded as
    it turned out, from the season of his first game: his wins above his rosters' talent over the spell, the rest of a season
    he took over during it against what such takeovers usually bring (takeover_rate), all held toward zero
    until he has coached there for years (COACH_SEASONS). No grade at the time (COACH_NOTE). Until Dec 2026 a hire was a Coaching Savant stint dated on its first game, acting stints
    included (Kenny Atkinson "hired" by Golden State on Feb 12, 2024; Jacque Vaughn's Brooklyn hire dated Feb 28, 2022,
    three games he coached for Steve Nash, eight months before he took over)."""
    mv, _, CM = coach_moves_loaded()
    pages = coach_pages()
    before = {(x['team'], x['next_first']): x for x in mv if x['next']}     # the spell each one follows
    out = []
    for m in mv:
        h = m['hire']
        if not h or m['coach'] not in pages:
            continue
        hire = h['date']
        if hire < '1979-07-01' or hire > TODAY:
            continue                                  # (an as-of build: Coaching Savant's files run to today)
        c, seas = pages[m['coach']]
        team = m['team']
        y0 = season_of(m['first'])                    # the season of his first game: what an offseason hire is for
        mid = took_over_midseason(m, before)
        seasons_here = {y: v - (takeover_rate() * g if mid and y == y0 else 0) for (t, y), (v, g) in seas.items() if t == team and _season(y) in m['seasons']}
        n = sum(g for (t, y), (v, g) in seas.items() if t == team and _season(y) in m['seasons'])     # his games there / 82
        seasons_here = {y: v * n / (n + COACH_SEASONS) for y, v in seasons_here.items()}
        if y0 < 2003:
            to, note = None, 'coach hires before 2002-03 are shown, not scored'
        else:
            to, note = sum(v * POINTS_PER_WIN * w(y, y0) for y, v in seasons_here.items() if y0 <= y < y0 + HORIZON), COACH_NOTE
            KEPT[stable_id({'type': 'coach hire', 'team': team, 'agreed': hire, 'coach_id': c['id']})] = tuple(sorted(
                (y, v * POINTS_PER_WIN) for y, v in seasons_here.items() if y0 <= y < y0 + HORIZON))
        lc = ['date estimated: no hire or appointment date on file, dated on his first game'] if h['estimated'] else \
            [CM.HAND_NOTE] if h.get('hand') else []
        cr = credit(team, hire)
        pm = before.get((team, m['first']))
        if CM.owner_line(h, team):
            cr = {'people': [], 'note': CM.OWNER_NOTE}
        elif pm and pm['departure'] and pm['departure']['kind'] in CM.FIRING_KINDS and any(p['person'] == pm['name'] for p in cr['people']):
            # the man he replaced ran basketball operations too and was fired from both (Thibodeau, Minnesota, Jan 6 2019):
            # as with that firing, the owner's decision. A predecessor who stayed on in the front office (Pat Riley, Brad
            # Stevens) made the hire and keeps the credit.
            cr = {'people': [], 'note': "the coach he replaced was also the head of basketball operations, fired: an owner's decision, credited to no GM"}
        out.append({'type': 'coach hire', 'team': team, 'date': hire, 'agreed': hire, 'coach': c['name'], 'coach_id': c['id'],
                    'at_time': None, 'turned_out': None if to is None else round(to, 1), 'at_time_note': note, 'took_over_midseason': mid,
                    'models': ['coaching-savant w_talent'], 'low_confidence': lc, 'credit': cr,
                    'source': h['source'] or f"https://wcehoops.com/basketball-coaching-savant.html#{c['id']}"})
    return out


def coach_firings():
    """A firing (B34, Dec 2026): a departure coach_moves.py dates from a source as fired, a mutual parting, a
    reassignment or not retained (a contract not renewed or an option declined, flagged so; Dec 9 2026), plus a firing
    a coach page dates that no spell took (before 1996-97, when the games begin). Listed with
    the man who followed, and not graded (FIRING_NOTE): his hire is. A resignation, a retirement, a leave, an interim's run
    ending and a departure no source dates are not firings."""
    mv, ev, CM = coach_moves_loaded()
    pages = coach_pages()
    at_team = collections.defaultdict(list)
    for m in mv:
        at_team[m['team']].append(m)
    firings = []
    for m in mv:
        dp = m['departure']
        if dp and not dp['estimated'] and dp['kind'] in CM.FIRING_KINDS and m['coach'] in pages:
            nxt = next((x for x in at_team[m['team']] if x['first'] == m['next_first']), None) if m['next'] else None
            firings.append((dp['date'], m['team'], m['coach'], dp, nxt))
    for e in CM.unmatched_firings(mv, ev):
        if e['coach'] in pages:
            nxt = next((x for x in at_team[e['team']] if x['first'] >= e['date'] and x['coach'] != e['coach']), None)
            firings.append((e['date'], e['team'], e['coach'], e, nxt))
    firings.sort(key=lambda x: (x[0], x[1] or '', x[2]))
    out = []
    for d, team, cid, dp, nxt in firings:
        if d < '1979-07-01' or d > TODAY:
            continue                                    # outside the ledger's coverage, or after an as-of build's day
        c, seas = pages[cid]
        y0 = season_of(d)
        cr = credit(team, d) if team else {'people': [], 'note': 'team not matched'}
        if any(p['person'] == c['name'] for p in cr['people']):
            cr = {'people': [], 'note': "the fired coach was also the head of basketball operations: an owner's decision, credited to no GM"}
        elif CM.owner_line(dp, team):
            cr = {'people': [], 'note': CM.OWNER_NOTE}
        lc = (['announced as a mutual parting'] if dp['kind'] == 'mutual' else []) + \
             ([dp.get('why') or 'not retained'] if dp['kind'] == 'not retained' else []) + ([CM.HAND_NOTE] if dp.get('hand') else [])
        rec = {'type': 'coach firing', 'team': team, 'date': d, 'agreed': d, 'coach': c['name'], 'coach_id': cid, 'models': ['coaching-savant w_talent'],
               'low_confidence': lc, 'credit': cr,
               'source': dp.get('source') or f"https://wcehoops.com/basketball-coaching-savant.html#{cid}"}
        repl = pages[nxt['coach']][0]['name'] if nxt and nxt['coach'] in pages else None
        out.append(dict(rec, at_time=None, turned_out=None, turned_out_note=FIRING_NOTE, at_time_note=FIRING_NOTE, **({'replacement': repl} if repl else {})))
    return out


def leakage(sample=300, seed=11):
    """Recompute at-the-time trade grades with every season after each snapshot's origin deleted: they must match exactly."""
    D = json.load(open(os.path.join(OUT, 'gm_decisions.json')))
    rng = np.random.default_rng(seed)
    tr = [d for d in D if d['type'] == 'trade' and d['at_time'] is not None]
    pick = [tr[i] for i in rng.choice(len(tr), min(sample, len(tr)), replace=False)]
    full_by, bad, last = SN.BY, 0, None
    memory = (pv, SN._moves, SN._gives, SN.rosters, SN._outlook_rows, SN.outlook_fit, SN.outlook)      # all of it read the full record
    for T, d in sorted(((SN.origin(d['agreed']) or 0, d) for d in pick), key=lambda x: x[0]):
        if T != last:
            last = T
            cut = {k: {y: r for y, r in v.items() if y <= T} for k, v in full_by.items()}
            SN.BY = {k: v for k, v in cut.items() if v}
            for f in memory:
                f.cache_clear()
        y0 = season_of(d['agreed'])
        val = sum(sg * sum(v * w(y, y0) for y, v in s.items() if y0 <= y < y0 + HORIZON) for sg, s, _, _ in trade_parts(d['tx'], d['team'], d['agreed']))
        if abs(round(val, 1) - d['at_time']) > 1e-9:
            bad += 1
            print('   mismatch', d['tx'], d['team'], d['at_time'], round(val, 1))
    SN.BY = full_by
    for f in memory:
        f.cache_clear()
    print(f'leakage test: {len(pick)} at-the-time trade grades recomputed with every later season deleted; mismatches: {bad}')
    return bad


FROZEN = os.path.join(OUT, 'frozen_at_time.json')
REGRADED = []          # (decision id, stored grade, new grade, batch) re-graded this run


def stable_id(d):
    """A decision's id from what it is, not from row numbers in a source: type, team, agreement date, what moved."""
    typ = {'left in free agency': 'let walk'}.get(d['type'], d['type'])     # renamed Nov 2026: the id keeps the old name
    key = '|'.join([typ, d['team'] or '', d['agreed'], ','.join(sorted(d.get('in') or [])), ','.join(sorted(d.get('out') or [])),
                    str(d.get('asset') or ''), str(d.get('coach_id') or ''), str(d.get('slot') or '')])
    import hashlib
    return hashlib.sha1(key.encode()).hexdigest()[:16]


def moved_ids():
    """decision_ids_moved.json: {old id: the id now holding the same move}."""
    return {k: v['to'] for k, v in json.load(open(os.path.join(HERE, 'decision_ids_moved.json')))['moved'].items()}


def carry_moved(F, wrap=None):
    """A stored at-the-time grade follows its decision to a new id (decision_ids_moved.json). When a move's id changes
    (B35, Dec 2026: a coach hire redated from his first game to the day he was hired), the new id takes the old id's
    stored grade, as if it had been frozen under it; the old entry stays, read by nothing. Until Dec 2026 a new id was
    graded afresh with today's models. -> the ids carried."""
    out = []
    for old, new in moved_ids().items():
        if old in F and new not in F:
            F[new] = wrap(F[old], old) if wrap else F[old]
            out.append(new)
    return out


def freeze(D):
    """At-the-time grades are written once and never change (Module 8). With GM_FREEZE=1 (the production refresh), a
    decision already in out/frozen_at_time.json keeps its stored grade, note and model versions, whatever the models
    say now; a new decision is graded with today's models and stored. Without it (development), nothing is frozen.
    A trade still waiting for its picks (ledger 'picks_open') is not stored.
    Returns how many stored grades the current models would have changed (reported, never applied)."""
    for d in D:
        d['decision_id'] = stable_id(d)
    if os.environ.get('GM_FREEZE') != '1':
        return 0
    F = json.load(open(FROZEN)) if os.path.exists(FROZEN) else {}
    carried = carry_moved(F, lambda v, old: dict(v, carried_from=old))
    if carried:
        print(f'frozen: {len(carried)} stored at-the-time grades carried to the new id of their decision (decision_ids_moved.json)')
    drift = 0
    for d in D:
        if d.get('first_deal'):                # not graded (B481); what was stored for it before stays in the file, read by nothing
            continue
        if d.get('picks_open'):                # a trade whose picks are not known yet: graded afresh each run, kept once they are in (B694)
            F.pop(d['decision_id'], None)
            continue
        f = F.get(d['decision_id'])
        b = regrade_due(d['decision_id']) if f else None
        if b:
            # re-graded once (at_time_regrade.json): the same point-in-time models on corrected inputs; a grade that changes
            # keeps its old value beside the new one
            REGRADED.append((d['decision_id'], f['at_time'], d['at_time'], b))
            if (d['at_time'], d.get('at_time_note')) != (f['at_time'], f['at_time_note']):
                F[d['decision_id']] = {'at_time': d['at_time'], 'at_time_note': d.get('at_time_note'), 'models': d.get('models'), 'on': TODAY,
                                       'regraded': f.get('regraded', []) + [b], 'was': f['at_time'], 'was_note': f['at_time_note'], 'was_on': f['on']}
            f = F[d['decision_id']]
            d['at_time'], d['at_time_note'], d['models'], d['frozen_on'] = f['at_time'], f['at_time_note'], f['models'], f['on']
        elif f:
            if f['at_time'] != d['at_time'] and d['decision_id'] not in FROZ:     # (an incremental night computes none of them)
                drift += 1
            d['at_time'], d['at_time_note'], d['models'], d['frozen_on'] = f['at_time'], f['at_time_note'], f['models'], f['on']
        else:
            F[d['decision_id']] = {'at_time': d['at_time'], 'at_time_note': d.get('at_time_note'), 'models': d.get('models'), 'on': TODAY}
            d['frozen_on'] = TODAY
    tmp = FROZEN + '.tmp'
    json.dump(F, open(tmp, 'w'), separators=(',', ':'))
    os.replace(tmp, FROZEN)
    if PENDING:
        ap = json.load(open(APPLIED)) if os.path.exists(APPLIED) else {}
        ap.setdefault('points', {}).update({b: TODAY for b in PENDING})
        json.dump(ap, open(APPLIED, 'w'), indent=1)
    return drift


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'leakage':
        sys.exit(1 if leakage() else 0)
    # which past trades were sign-and-trades decides where a hold ended, and it is read from the contract file and ESPN's
    # text, which the basis does not cover: if that list changed, nothing is carried over
    SNTS = sorted([a, d] for a, ev in EV.items() if a.startswith('player:') for k, (d, _, e) in enumerate(ev)
                  if e['kind'] == 'trade' and d < CUTOFF and signed_and_traded(a, k)) if INCR else None
    if PREV and SNTS != _st.get('sign_and_trades'):
        print('incremental: the list of past sign-and-trades changed, nothing carried over')
        PREV.clear()
    D = trades()
    print('trades', len(D), flush=True)
    D += drafts()
    print('drafts', flush=True)
    D += roster_moves()
    print('roster moves', flush=True)
    D += coaches()
    D += coach_firings()
    # the same decision listed twice (a source repeating a waiver, a re-signing in both the moves and the text):
    # counted once
    seen, dup = set(), 0
    for d in D:
        sid = stable_id(d)
        dup += sid in seen
        d['_drop'] = sid in seen
        seen.add(sid)
    D = [d for d in D if not d.pop('_drop')]
    print(f'duplicates dropped: {dup}')
    if os.environ.get('GM_ASOF'):
        late = [d for d in D if min(d['agreed'], d['date']) > TODAY]
        print(f'as of {TODAY}: {len(late)} decisions dated later (must be 0)')
        D = [d for d in D if min(d['agreed'], d['date']) <= TODAY]
    drift = freeze(D)
    for d in D:
        # B36: a frozen at-the-time note keeps its grade, but a rank past the board reads as unranked ("rank 45" on a
        # board of 44 was the 2026 class's notes, frozen in June)
        if d['type'] == 'draft' and d.get('board_size') and d.get('at_time_note'):
            d['at_time_note'] = re.sub(r'rank (\d+)', lambda m: m.group(0) if int(m.group(1)) <= d['board_size'] else f"unranked (board lists {d['board_size']})",
                                       d['at_time_note'])
    if drift:
        print(f'frozen: {drift} stored at-the-time grades differ from what the current models say (kept as stored)')
    if REGRADED:
        moved = [r for r in REGRADED if r[1] != r[2]]
        print(f're-graded once (at_time_regrade.json): {len(REGRADED)} stored at-the-time grades, {len(moved)} changed')
        log = os.path.join(OUT, 'at_time_regraded.json')
        old = json.load(open(log)) if os.path.exists(log) else []
        json.dump(old + [{'id': i, 'batch': bt, 'was': a, 'now': b, 'on': TODAY} for i, a, b, bt in moved], open(log, 'w'), indent=0)
    tmp = os.path.join(OUT, 'gm_decisions.json.tmp')
    json.dump(D, open(tmp, 'w'))
    os.replace(tmp, os.path.join(OUT, 'gm_decisions.json'))     # never a half-written file
    ids = {d['decision_id'] for d in D}
    json.dump({k: v for k, v in STREAMS.items() if k in ids}, open(os.path.join(OUT, 'decision_streams.json.tmp'), 'w'))
    os.replace(os.path.join(OUT, 'decision_streams.json.tmp'), os.path.join(OUT, 'decision_streams.json'))
    json.dump({k: [[y, round(v, 3)] for y, v in sorted(st)] for k, st in KEPT.items() if k in ids}, open(os.path.join(OUT, 'decision_kept_streams.json.tmp'), 'w'))
    os.replace(os.path.join(OUT, 'decision_kept_streams.json.tmp'), os.path.join(OUT, 'decision_kept_streams.json'))
    if INCR:
        json.dump({'basis': BASIS, 'cur': CUR, 'sign_and_trades': SNTS, 'settled': SETTLED}, open(STATE + '.tmp', 'w'))
        os.replace(STATE + '.tmp', STATE)
        print('incremental:', dict(CARRIED), '| basis', 'unchanged' if PREV else 'new (nothing carried over)')
    c = collections.Counter(d['type'] for d in D)
    print('decisions', len(D), dict(c))
    print('at the time dropped (not enough earlier data):', sum(1 for d in D if d['at_time'] is None and d['type'] != 'draft'),
          '| low confidence:', sum(1 for d in D if d['low_confidence']), '| nobody credited:', sum(1 for d in D if not d['credit']['people']))
