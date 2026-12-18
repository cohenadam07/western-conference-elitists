#!/usr/bin/env python3
"""
UFC Savant's fights from ESPN, for finished cards ufcstats.com won't give us. Since Dec 1 2026 it answers our
named requests with a bot check, which we never answer (scrape.py stops at it).

sports.core.api.espn.com carries the same official FightMetric totals. On the 20 fights both sources carried
(Nov 14 and 21, 2026), every counting stat matched in all 40 fighter-fights. The result, round, time, weight
class, title flag and scheduled rounds matched in all 20, and the method in 19: ESPN calls Holland vs Medic a
"Draw" where ufcstats has "Decision - Majority", so a draw that went the distance is stored as "Decision - Draw"
(the judges' split is not tracked). Height, reach, stance, date of birth and record
matched for all 40 fighters.

Rules:
  - Every fight comes whole from one source. A fight from ESPN, and its event, carry src='espn'; ufcstats' carry
    no tag. When ufcstats later has the card, its version replaces ESPN's whole (replaced_by_ufcstats, which
    scrape.py calls).
  - What ESPN does not carry is stored as None and shown as "not tracked", never as zero or a guess:
      - per-round lines (rounds), until rounds.py fills them in and says from where (rsrc);
      - judges' scores (detail on a decision) and bonuses (bonus);
      - where a finish landed from (detail reads "Punch to Head", not "... At Distance");
      - a debutant's no-contests (rec[3]).
  - A fighter on file who fights on an ESPN card takes ESPN's W-L-D record (his no-contests stay ufcstats'), tagged
    rec_src='espn', so his page's record counts the fight his log shows. On the 40 fighters compared, ESPN's record
    and ufcstats' agreed in all 40.
  - Who a fighter is:
      - the ufcstats fighter whose ESPN id headshots.json already holds, if the name or the date of birth agrees
        (ESPN spells some names differently: "Matthieu Letho Duclos" is ufcstats' "Matthieu Duclos");
      - else, among the fighters on file with that name, leaving out any headshots.json ties to another ESPN
        athlete and any whose date of birth differs: the one with the same date of birth, or the only one left;
      - none left: the one fighter on file with the same date of birth and a name part in common ("Mehemmedeli
        Osmanli" is "Mahammadali Osmanli", born 2004-08-05);
      - none: a debutant (or a namesake), added as espn:<athlete id>.

    A name on file that none of these settles is never guessed: that card is not added this run, and the run
    says why. A fighter with no fight on file and a name nobody on file has is added as espn:<athlete id>, with
    ESPN's height, weight, reach, stance, date of birth and record.
  - A card is added only if it has finished (ESPN's status says so), is not on file, and every one of its bouts
    reads completely. Otherwise it is asked again next run: no card is half-added.

  python3 pipeline/ufc/espn_fights.py        dry: lists the finished cards that are not on file, and what they hold
"""
import json, os, re, sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from espn import SourceBlocked, get_json, happened, norm, schedule  # noqa: E402

SIG = {'head': 'Head', 'body': 'Body', 'leg': 'Leg'}
POS = {'dist': 'Distance', 'clinch': 'Clinch', 'ground': 'Ground'}
FINISH = ('KO/TKO', 'TKO - Doctor\'s Stoppage', 'Submission')


class Unsettled(RuntimeError):
    """This card can't be added whole this run (a fighter we can't place, a bout that didn't read)."""


def totals(st):
    """ESPN's competitor statistics -> the store's per-fighter totals (the same names ufcstats' carry)."""
    v = {x['name']: x.get('value') for c in st['splits']['categories'] for x in c['stats']}
    g = lambda k: int(round(v[k])) if v.get(k) is not None else None   # noqa: E731
    out = {'kd': g('knockDowns'), 'ss': g('sigStrikesLanded'), 'ssa': g('sigStrikesAttempted'),
           'ts': g('totalStrikesLanded'), 'tsa': g('totalStrikesAttempted'), 'td': g('takedownsLanded'),
           'tda': g('takedownsAttempted'), 'sub': g('submissions'), 'rev': g('reversals'), 'ctrl': g('timeInControl')}
    if any(out[k] is None for k in ('ss', 'ssa', 'td', 'tda')):
        raise Unsettled('a fighter\'s statistics came back without the strike or takedown totals')
    for k, t in SIG.items():
        out[k] = sum(g(f'sig{p}{t}StrikesLanded') or 0 for p in POS.values())
        out[k + 'a'] = sum(g(f'sig{p}{t}StrikesAttempted') or 0 for p in POS.values())
    for k, p in POS.items():
        out[k] = sum(g(f'sig{p}{t}StrikesLanded') or 0 for t in SIG.values())
        out[k + 'a'] = sum(g(f'sig{p}{t}StrikesAttempted') or 0 for t in SIG.values())
    # The nine target-by-position cells must add up to the totals: a missing breakdown is not a zero.
    if out['head'] + out['body'] + out['leg'] != out['ss'] or out['heada'] + out['bodya'] + out['lega'] != out['ssa']:
        raise Unsettled('a fighter\'s strike breakdown does not add up to his significant strikes')
    return out


class Bridge:
    """ESPN athlete -> UFC Savant fighter id, by the rules in the docstring."""

    def __init__(self, fighters, heads, refs=()):
        self.fighters, self.heads, self.extra = fighters, heads or {}, {}   # extra: debutants added this run
        self.refs = {r.lower(): r for r in refs if r}       # a referee as ufcstats spells him ("Eric McMahon", not "Mcmahon")
        self.by_name = {}
        for pid, x in fighters.items():
            self.by_name.setdefault(norm(x.get('name') or ''), []).append(pid)
        seen = {}
        for pid, aid in (heads or {}).items():
            if aid:
                seen.setdefault(str(aid), []).append(pid)
        self.by_espn = {aid: p[0] for aid, p in seen.items() if len(p) == 1}

    def tied_elsewhere(self, p, aid):
        """headshots.json ties fighter p to another ESPN athlete, and that id is his alone. An id two fighters share
        (both Bruno Silvas: 3895544) proves nothing about either."""
        h = str(self.heads.get(p) or '')
        return bool(h) and h != aid and self.by_espn.get(h) == p

    def place(self, a):
        """(fighter id, a new fighter record or None). Raises Unsettled when the name can't be settled."""
        aid, nm = str(a.get('id')), a.get('fullName') or a.get('displayName') or ''
        n, dob = norm(nm), (a.get('dateOfBirth') or '')[:10]
        pid = self.by_espn.get(aid)
        if pid and pid in self.fighters and (norm(self.fighters[pid].get('name') or '') == n
                                              or (dob and self.fighters[pid].get('dob') == dob)):
            return pid, None
        mine = f'espn:{aid}'
        if mine in self.fighters or mine in self.extra:
            return mine, None
        cands = [p for p in self.by_name.get(n, []) if not p.startswith('espn:')
                 and not self.tied_elsewhere(p, aid)                            # another ESPN athlete's: not him
                 and not (dob and self.fighters[p].get('dob') and self.fighters[p]['dob'] != dob)]
        exact = [p for p in cands if dob and self.fighters[p].get('dob') == dob]
        if len(exact) == 1:
            return exact[0], None
        namesakes = [p for p in self.by_name.get(n, []) if not p.startswith('espn:')]
        if len(cands) == 1 and len(namesakes) > 1 and not (dob and self.fighters[cands[0]].get('dob')):
            # A shared name, and the one left standing has no birth date to prove it: hold, don't guess.
            raise Unsettled(f'{nm}: {len(namesakes)} fighters on file by that name, and the one left has no date of birth')
        if len(cands) == 1:
            return cands[0], None
        if cands:
            raise Unsettled(f'{nm}: {len(cands)} fighters on file by that name, and the date of birth settles none')
        parts = {w for w in n.split() if len(w) >= 4}
        twins = [p for p, x in self.fighters.items() if dob and x.get('dob') == dob and not p.startswith('espn:')
                 and parts & {w for w in norm(x.get('name') or '').split() if len(w) >= 4}
                 and not self.tied_elsewhere(p, aid)]
        if len(twins) == 1:
            return twins[0], None
        if twins:
            raise Unsettled(f'{nm}: {len(twins)} fighters on file born {dob} with a name part in common')
        return mine, 'new'


def wld(a, fetch):
    """ESPN's overall W-L-D for an athlete, or None."""
    ref = (a.get('records') or {}).get('$ref')
    if not ref:
        return None
    items = fetch(ref).get('items') or []
    tot = next((i for i in items if (i.get('name') or i.get('type') or '').lower() in ('overall', 'total')), None)
    if not tot or not re.fullmatch(r'\d+-\d+-\d+', tot.get('summary') or ''):
        return None
    return [int(x) for x in tot['summary'].split('-')]


def fighter_record(a, fetch):
    """A debutant's bio from ESPN (the fields ufcstats' fighter pages give)."""
    r = wld(a, fetch)
    rec = r + [None] if r else None               # no-contests: not tracked by ESPN
    st = (a.get('stance') or {}).get('text') if isinstance(a.get('stance'), dict) else a.get('stance')
    st = None if (st or '').strip('- ') == '' else st                      # ESPN's "--": not tracked
    num = lambda k: int(round(a[k])) if a.get(k) else None   # noqa: E731
    return dict(id=f'espn:{a["id"]}', name=a.get('fullName') or a.get('displayName'), nick=a.get('nickname') or '',
                rec=rec, ht=num('height'), wt=num('weight'), reach=num('reach'), stance=st or None,
                dob=(a.get('dateOfBirth') or '')[:10] or None, career=None, fights=[], src='espn', rec_src='espn')


def referee(c, fetch):
    ref = (c.get('officials') or {}).get('$ref')
    if not ref:
        return None
    try:
        items = fetch(ref).get('items') or []
    except SourceBlocked:
        raise
    except Exception:  # noqa: BLE001 — the referee is not worth a card
        return None
    for o in items:
        pos = o.get('position') or {}
        if 'referee' in json.dumps(pos).lower():
            return o.get('fullName') or o.get('displayName') or ' '.join(x for x in (o.get('firstName'), o.get('lastName')) if x) or None
    return None


def status(c, fetch):
    """A competition's status: in the core API always a $ref."""
    st = c.get('status') or {}
    return fetch(st['$ref']) if '$ref' in st else st


def fight(e, c, fetch, bridge, new, recs, st=None):
    """One finished bout of event e, whole, in the store's shape. new collects debutants' records; recs, the W-L-D
    ESPN gives for fighters already on file."""
    st = st if st is not None else status(c, fetch)
    if (st.get('type') or {}).get('state') != 'post':
        raise Unsettled(f'{e.get("name")}: a bout is not final ({(st.get("type") or {}).get("name")})')
    res = st.get('result') or {}
    method = res.get('displayName') or res.get('name')
    if not method:
        raise Unsettled(f'{e.get("name")}: a bout has no result')
    side = []
    for comp in sorted(c.get('competitors', []), key=lambda x: x.get('order') or 9):
        a = fetch(comp['athlete']['$ref'])
        pid, made = bridge.place(a)
        if made == 'new':
            new[pid] = fighter_record(a, fetch)
        elif pid in bridge.fighters:
            recs[pid] = wld(a, fetch)
        bio = bridge.fighters.get(pid) or bridge.extra.get(pid) or new[pid]
        x = dict(id=pid, name=bio['name'], res=None, nick=bio.get('nick') or '',
                 rounds=None)                                    # per-round lines: ESPN has none (rounds.py fills them)
        x.update(totals(fetch(comp['statistics']['$ref'])))
        side.append((x, comp.get('winner')))
    if len(side) != 2:
        raise Unsettled(f'{e.get("name")}: a bout without two fighters')
    rnd, secs = int(st.get('period') or 0) or None, int(st.get('clock') or 0)
    reg = (c.get('format') or {}).get('regulation') or {}
    periods, clock = int(reg.get('periods') or 0), int(reg.get('clock') or 0)
    if method.lower().startswith('draw') or 'draw' in (res.get('name') or '').lower():
        for x, _ in side:
            x['res'] = 'D'
        if periods and rnd == periods and secs == clock:
            method = 'Decision - Draw'                           # went the distance; the judges' split: not tracked
    elif 'no contest' in method.lower():
        for x, _ in side:
            x['res'] = 'NC'
    elif [w for _, w in side].count(True) == 1:
        for x, w in side:
            x['res'] = 'W' if w else 'L'
    else:
        raise Unsettled(f'{e.get("name")}: a bout whose winner ESPN does not mark')
    types = [t.get('text') or '' for t in (c.get('types') or [])]
    belt = next((t for t in types if 'title' in t.lower()), None)
    fmt = f'{periods} Rnd ({"-".join([str(clock // 60)] * periods)})' if periods and clock else None
    desc, target = res.get('description'), (res.get('target') or {}).get('description')
    detail = None                                                # judges' scores: not tracked by ESPN
    if method in FINISH and desc:
        detail = desc if method == 'Submission' or not target else f'{desc} to {target}'
    ref = referee(c, fetch)
    ref = bridge.refs.get(ref.lower(), ref) if ref else None
    return dict(
        id=f'espn:{c["id"]}', event=f'espn:{e["id"]}', f=[x for x, _ in side],
        wc=belt or (c.get('type') or {}).get('text') or '', title=bool(belt),
        bonus=None,                                              # not tracked by ESPN
        method=method, round=rnd, time=secs,
        fmt=fmt, ref=ref, detail=detail, stats=True, date=e['date'][:10], src='espn')


def card(e, fetch, bridge):
    """(event record, {fight id: fight}, {fighter id: new fighter}, {fighter id: ESPN's W-L-D}) for a finished card,
    whole, or Unsettled."""
    new, fights, recs = {}, {}, {}
    seen = set()
    for c in sorted(e.get('competitions', []), key=lambda c: c.get('matchNumber') or 99):
        pair = frozenset((x.get('athlete') or {}).get('$ref') for x in c.get('competitors', []))
        if pair in seen:
            continue
        try:
            st = status(c, fetch)
            if re.search(r'CANCEL|POSTPONE', ((st.get('type') or {}).get('name') or '')):
                continue                                         # called off: not a fight, and not his pair's slot
            seen.add(pair)                                       # (a rebooked bout lower on the card still counts)
            f = fight(e, c, fetch, bridge, new, recs, st)
        except SourceBlocked:
            raise
        except Unsettled:
            raise
        except Exception as ex:  # noqa: BLE001 — anything unread holds the whole card back, for the next run
            raise Unsettled(f'{e.get("name")}: a bout could not be read ({ex})')
        fights[f['id']] = f
    if not fights:
        raise Unsettled(f'{e.get("name")}: no bouts')
    v = next(((c.get('venue') or {}).get('address') or {} for c in e.get('competitions', []) if c.get('venue')), {})
    location = ', '.join(x for x in (v.get('city'), v.get('state') or v.get('country')) if x)
    ev = dict(id=f'espn:{e["id"]}', name=e.get('name', ''), date=e['date'][:10], location=location,
              fights=list(fights), src='espn')
    for f in fights.values():
        for x in f['f']:
            if x['id'] in new:
                new[x['id']]['fights'].append(f['id'])
            elif x['id'] in bridge.extra:
                bridge.extra[x['id']]['fights'].append(f['id'])
    return ev, fights, new, recs


def pairs_on_file(fights, date, days=1):
    """The fighter-name pairs of every fight on file within `days` of date (YYYY-MM-DD)."""
    d0 = datetime.strptime(date, '%Y-%m-%d')
    lo, hi = (d0 - timedelta(days=days)).strftime('%Y-%m-%d'), (d0 + timedelta(days=days)).strftime('%Y-%m-%d')
    return {frozenset(norm(x['name']) for x in f['f']) for f in fights.values() if lo <= (f.get('date') or '') <= hi}


def athlete_id(x):
    """An ESPN competitor's athlete id, from the entry or its $ref (no fetch)."""
    m = re.search(r'/athletes/(\d+)', (x.get('athlete') or {}).get('$ref') or '')
    return str(x.get('id') or (m.group(1) if m else ''))


def on_file(e, fights, fetch, bridge):
    """Is this ESPN card already in the store (from either source), within a day of its date? Its event id; else
    any bout whose two fighters headshots.json ties to fighters on file who met within a day (no fetch); else its
    main event, by the fighters the bridge places or by name."""
    if any(f.get('event') == f'espn:{e["id"]}' for f in fights.values()):
        return True
    d0 = datetime.strptime(e['date'][:10], '%Y-%m-%d')
    lo, hi = (d0 - timedelta(days=1)).strftime('%Y-%m-%d'), (d0 + timedelta(days=1)).strftime('%Y-%m-%d')
    near = [f for f in fights.values() if lo <= (f.get('date') or '') <= hi]
    by_id = {frozenset(x['id'] for x in f['f']) for f in near}
    comps = e.get('competitions') or []
    for c in comps:
        pair = frozenset(bridge.by_espn.get(athlete_id(x)) for x in c.get('competitors', []))
        if len(pair) == 2 and None not in pair and pair in by_id:
            return True
    main = min(comps or [{}], key=lambda c: c.get('matchNumber') or 99)
    docs = [fetch(x['athlete']['$ref']) for x in main.get('competitors', []) if (x.get('athlete') or {}).get('$ref')]
    if frozenset(norm(a.get('fullName') or '') for a in docs) in {frozenset(norm(x['name']) for x in f['f']) for f in near}:
        return True
    try:
        placed = frozenset(bridge.place(a)[0] for a in docs)
    except Unsettled:
        return False
    return len(placed) == 2 and placed in by_id


def missing_cards(events, fights, fighters, heads, now=None, fetch=get_json, back=45):
    """Finished cards ESPN lists from the last `back` days that are not on file, read whole.
    Returns (added: [(event, fights, new fighters)], held: [reason]). Adds nothing itself."""
    now = now or datetime.now(timezone.utc)
    bridge = Bridge(fighters, heads, refs={f.get('ref') for f in fights.values()})
    seen = dict(fights)                    # what is on file, and each card added this run (one card, two ESPN ids)
    added, held = [], []
    for e in schedule(now, fetch, back=back, ahead=0):
        if not happened(e, now):
            continue
        try:
            if on_file(e, seen, fetch, bridge):
                continue
            got = card(e, fetch, bridge)
        except SourceBlocked:
            raise
        except Unsettled as ex:
            held.append(str(ex))
            continue
        except Exception as ex:  # noqa: BLE001 — one card that won't read holds that card, not the others
            held.append(f'{e.get("name")}: could not be read ({ex})')
            continue
        added.append(got)
        seen.update(got[1])
        bridge.extra.update(got[2])
    return added, held


def apply(store, added):
    """Put the cards from missing_cards into the store dicts (events, fights, fighters)."""
    events, fights, fighters = store
    for ev, fs, new, recs in added:
        events[ev['id']] = ev
        fights.update(fs)
        for pid, rec in new.items():
            fighters[pid] = rec
        for pid, r in recs.items():
            if r and pid in fighters:
                old = fighters[pid].get('rec') or [None] * 4
                fighters[pid]['rec'] = r + [old[3] if len(old) > 3 else None]
                fighters[pid]['rec_src'] = 'espn'
    return sum(len(fs) for _, fs, _, _ in added)


def replaced_by_ufcstats(store):
    """ufcstats now carries a card ESPN supplied: drop ESPN's version whole (its event and every fight), and any
    ESPN-only fighter left with no fight. Returns the number of ESPN fights dropped."""
    events, fights, fighters = store
    drop = []
    for eid, ev in list(events.items()):
        if ev.get('src') != 'espn':
            continue
        mine = [fights[f] for f in ev.get('fights', []) if f in fights]
        theirs = pairs_on_file({k: v for k, v in fights.items() if v.get('src') != 'espn'}, ev['date'])
        if mine and any(frozenset(norm(x['name']) for x in f['f']) in theirs for f in mine):
            drop.append(eid)
    n = 0
    for eid in drop:
        for f in events[eid].get('fights', []):
            n += fights.pop(f, None) is not None
        del events[eid]
    used = {x['id'] for f in fights.values() for x in f['f']}
    for pid in [p for p, x in fighters.items() if x.get('src') == 'espn' and p not in used]:
        del fighters[pid]
    return n



def main():
    from scrape import load
    heads_p = os.path.join(HERE, 'raw', 'headshots.json')
    heads = json.load(open(heads_p)) if os.path.exists(heads_p) else {}
    added, held = missing_cards(load('events'), load('fights'), load('fighters'), heads)
    for ev, fs, new, _ in added:
        print(f'{ev["date"]} {ev["name"]}: {len(fs)} fights, {len(new)} new fighters')
    for h in held:
        print(f'held: {h}')
    if not added and not held:
        print('every finished card ESPN lists is on file')


if __name__ == '__main__':
    main()
