"""class_outlook.py — how draft classes have played, and what is known of the next one (Adam, Dec 23, 2026). In no grade and no pick value.

Two parts, written to public/gms/class-outlook.json.gz by build_page.py and shown above the future picks:

1. Every class since 2014 on what its players have given in their first five seasons, against the average of those classes, two ways,
   averaged: the player value every grade uses, and VORP (NBA Savant, from Basketball-Reference). A class still inside its five seasons
   is estimated from how the classes since 2000 looked at the same point. A class appears once its rookie season is over.
   Beside it, how it looked before its draft (Adam: "for the past drafts look at WCE Draft Savant and WCE big boards"):
   - its top ten picks on what they did in college, for their age. Ages are Draft Savant's. The play is CBB Savant's box impact, because
     Draft Savant's BPM changes source after 2020 and cannot be set side by side (B480), pulled toward the average where the minutes are
     few (classes.weight). Each year of age over 19.5 counts as 0.5 less: what first-rounders of 2010 to 2021 went on to give says 0.45 on
     player value and 0.53 on VORP (80% ranges 0.33 to 0.56 and 0.42 to 0.66). A class is ranked only if seven of the ten played college
     ball, so 2023 (five) and 2024 (six) are not. A weak guide to a whole class, and the card says so.
   - what the WCE board gave its best men, for the drafts that have one (wce_boards.json, from src/data/content.js).
2. The next draft's prospects (class_next.json, by hand): places on public boards, our read of their play, the chance of the lottery.
   It carries its own date and is dropped after `drop_after`, so an old list is never shown as today's; after `hide_after` nothing is said of that draft.

No strength is given for the next class: of ten readings in December (college play, boards, high school ranks, freshmen, overseas), the
closest to how 12 classes went on to play is one that luck matches four times in ten. Scripts: the project's gm-redesign/class-strength/outlook.

    python3 class_outlook.py       # prints both measures side by side
"""
import collections, json, os, re, unicodedata
import numpy as np

import classes

HERE = os.path.dirname(os.path.abspath(__file__))
PUBLIC = os.path.abspath(os.path.join(HERE, '..', '..', '..', 'public'))
NEXT = os.path.join(HERE, 'class_next.json')
BOARDS = os.path.join(HERE, 'wce_boards.json')
OLDEST, FIRST, SEASONS, TOP = 2000, 2014, 5, 10
AGE_COST, AGE_BASE, RATED = 0.5, 19.5, 7


def key(name):
    s = unicodedata.normalize('NFKD', name).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z]', '', re.sub(r'\b(jr|sr|ii|iii|iv)\b\.?', '', s))


def drafted(G):
    """{draft: [(pick, name, asset)]}"""
    out = collections.defaultdict(list)
    for a in G.DRAFT_DAY:
        y, p = G.A[a]['drafted'][:2]
        if y >= OLDEST:
            out[y].append((p, G.A[a].get('name') or '', a))
    return {y: sorted(v) for y, v in out.items()}


def five(G, y, asset, day):
    """His first five seasons as known on a day: those over, plus the projection as of it."""
    done, last = G.SN.origin(day), y + 1 + SEASONS
    vid = G.vid_of(asset)
    past = sum(G.VAL.get((vid, s)) or 0.0 for s in range(y + 1, min(last, done + 1)))
    return past + sum(v for s, v in G.pv(asset, day)[0].items() if max(done, y) < s < last)


def total(v):
    return sum(max(0.0, x) for x in v)


def estimate(now, then, final):
    """A class from the same point of older ones: a straight line through what they had then and what they ended with."""
    ys = [y for y in then if y in final]
    return float(np.polyval(np.polyfit([then[y] for y in ys], [final[y] for y in ys], 1), now))


def by_value(G, P, done):
    old = [y for y in P if y + SEASONS <= done]
    final = {y: total(five(G, y, a, G.TODAY) for _, _, a in P[y]) for y in old}
    out, k0 = dict(final), int(G.TODAY[:4])
    for y in range(max(old) + 1, done):
        day = lambda c: f'{c + k0 - y}{G.TODAY[4:]}'
        then = {c: total(five(G, c, a, day(c)) for _, _, a in P[c]) for c in old}
        out[y] = estimate(total(five(G, y, a, G.TODAY) for _, _, a in P[y]), then, final)
    return out


def vorp_seasons():
    """{(name, season end): VORP}"""
    out = {}
    for f in ('savant-data.json', 'savant-current.json'):
        for s, d in json.load(open(os.path.join(PUBLIC, f)))['data'].items():
            for p in d['players']:
                m = (p['m'].get('vorp') or {}).get('season') or {}
                if int(s[:4]) >= OLDEST and m.get('v') is not None:
                    out[key(p['name']), int(s[:4]) + 1] = m['v']
    return out


def by_vorp(P, done, V):
    sums = lambda y, n: {name: sum(V.get((key(name), s), 0.0) for s in range(y + 1, y + 1 + n)) for _, name, _ in P[y]}
    old = [y for y in P if y + SEASONS <= done]
    final = {y: total(sums(y, SEASONS).values()) for y in old}
    out = dict(final)
    for y in range(max(old) + 1, done):
        n = done - y
        out[y] = estimate(total(sums(y, n).values()), {c: total(sums(c, n).values()) for c in old}, final)
    return out, sums


def before():
    """{draft: {'rated': how many of its top ten picks played college ball, 'rank', 'of'}}: rank by their mean, only where RATED did."""
    P = classes.players()
    usual = float(np.mean([x['box'] for x in P if x.get('box') is not None]))
    r = collections.defaultdict(list)
    for x in P:
        if x['y'] >= FIRST and x['pick'] <= TOP and x.get('box') is not None and x.get('age') is not None:
            w = classes.weight(x)
            r[x['y']].append(w * x['box'] + (1 - w) * usual - AGE_COST * (x['age'] - AGE_BASE))
    mean = {y: float(np.mean(v)) for y, v in r.items() if len(v) >= RATED}
    return {y: {'rated': len(v), **({'rank': 1 + sum(m > mean[y] for m in mean.values()), 'of': len(mean)} if y in mean else {})} for y, v in r.items()}


def boards():
    """{draft: [[grade, [names]]]}: the men the WCE board graded A- or better."""
    out = {}
    for y, rows in json.load(open(BOARDS))['boards'].items():
        g = {}
        for x in rows:
            if x['grade'][0] == 'A':
                g.setdefault(x['grade'], []).append(x['name'])
        out[int(y)] = list(g.items())
    return out


def upcoming(today):
    n = json.load(open(NEXT))
    if today > n['hide_after']:
        return None
    if today > n['drop_after']:
        n = {k: v for k, v in n.items() if k in ('year', 'hide_after', 'line')}
    return {k: v for k, v in n.items() if k != 'note'}


def measures(G):
    done = G.SN.origin(G.TODAY)
    P = {y: v for y, v in drafted(G).items() if y < done}
    a = by_value(G, P, done)
    b, sums = by_vorp(P, done, vorp_seasons())
    ys = [y for y in sorted(P) if y >= FIRST]
    share = lambda m: {y: m[y] / np.mean([m[c] for c in ys]) for y in ys}
    return share(a), share(b), sums, done


def build(G):
    a, b, sums, done = measures(G)
    pre = before()
    wce = boards()
    seen = lambda y: {'before': pre.get(y), **({'wce': wce[y]} if y in wce else {})}
    rows = []
    for y in a:
        best = sorted(sums(y, min(SEASONS, done - y + 1)).items(), key=lambda t: -t[1])[:3]
        rows.append({'year': y, 'play': round(100 * ((a[y] + b[y]) / 2 - 1)), 'value': round(100 * (a[y] - 1)), 'vorp': round(100 * (b[y] - 1)),
                     'final': y + SEASONS <= done, 'best': [n for n, _ in best], **seen(y)})
    rows.sort(key=lambda r: (-r['play'], r['year']))
    waiting = [{'year': y, **seen(y)} for y in sorted(pre) if y not in a]
    return {'through': G.TODAY, 'first': FIRST, 'classes': rows, 'waiting': waiting,
            'agree': round(float(np.corrcoef([a[y] for y in a], [b[y] for y in a])[0, 1]), 2), 'next': upcoming(G.TODAY)}


if __name__ == '__main__':
    import grade
    d = build(grade)
    for r in d['classes']:
        print(r['year'], f"{r['play']:+4d}%  value {r['value']:+4d}%  VORP {r['vorp']:+4d}%", '' if r['final'] else 'so far', '| before the draft', r['before'], '|', ', '.join(r['best']))
    print('WCE boards', boards())
    print('waiting', d['waiting'], '| two measures r', d['agree'], '| next', (d['next'] or {}).get('year'), len((d['next'] or {}).get('players', [])))
