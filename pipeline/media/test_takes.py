"""
test_takes.py: a second look at every settled take, by other code and other numbers.

    python3 test_takes.py

Who was worth more, who ranked where: Basketball-Reference's VORP, from NBA Savant's file, not GM Savant's value.
Records, champions and playoff games: Coaching Savant's coach pages.
Ours and VORP are two rulers, so a close call can differ: those say so on the page (CLOSE in build.py), and a new one fails.
"""
import collections, glob, gzip, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PUB = os.path.join(ROOT, 'public')


def season(y):
    return f'{y - 1}-{y % 100:02d}'


def players():
    out = collections.defaultdict(dict)
    for s, x in json.load(open(os.path.join(PUB, 'savant-data.json')))['data'].items():
        for p in x['players']:
            v = lambda k: ((p['m'].get(k) or {}).get('season') or {}).get('v')
            out[int(s[:4]) + 1][p['id']] = (p['name'], v('vorp'))
    return out


def teams():
    """(team, season end) -> won, lost, playoff won, playoff lost, title. A season with two coaches is added up."""
    out = {}
    for f in glob.glob(os.path.join(PUB, 'bcs', 'c', '*.json*')):
        for s in json.load(gzip.open(f) if f.endswith('.gz') else open(f)).get('seasons') or []:
            r = out.setdefault((s['team'], int(s['season'][:4]) + 1), [0, 0, 0, 0, False])
            for i, k in enumerate(('w', 'l', 'pw', 'pl')):
                r[i] += s[k] or 0
            r[4] = r[4] or bool(s['title'])
    return out


def main():
    d = json.load(open(os.path.join(PUB, 'media', 'bill-simmons.json')))
    T, PL, TM = d['takes'], players(), teams()
    ids = collections.defaultdict(set)
    for y in PL:
        for i, r in PL[y].items():
            ids[r[0]].add(i)
    bad, far, done = [], [], collections.Counter()

    def total(name, a, b, pid=None):
        who = pid or max(ids[name], key=lambda i: sum(i in PL[y] for y in range(a, b + 1)))
        return sum(PL[y][who][1] or 0 for y in range(a, b + 1) if y in PL and who in PL[y])

    for t in T:
        k, i, right = t['kind'], t['info'], t['result'] == 'right'
        # what the page says about itself
        if (t['heat'] is None) != (t['chance'] is None) or (t['heat'] is not None and abs(t['heat'] - (100 - 100 * t['chance'])) > .51):
            bad.append((t['id'], 'heat is not the other side of the chance'))
        if not t['url'].startswith('http') or not t['words'] or not t['read'] or not '2006' <= t['day'][:4] <= '2026':
            bad.append((t['id'], 'no source, words, reading or day'))
        if t['line'] and (t['line'][0][0] != t['day'] or abs(t['line'][0][1] - t['chance']) > .002 or (t['result'] != 'open' and t['line'][-1][1] != float(right))):
            bad.append((t['id'], 'its line does not run from the day he said it to the result'))
        if t['result'] == 'open':
            continue
        a, b = (i.get('seasons') or [0, 0])[:2]
        if k in ('more', 'best', 'top', 'duo', 'beats'):
            if k == 'more':                                                     # the reading names him first: see the claim
                men = {n: total(n, a, b) for n in i['totals']}
                mine = [n for n, _ in sorted(men.items(), key=lambda kv: -kv[1])]
                ours = [n for n, _ in sorted(i['totals'].items(), key=lambda kv: -kv[1])]
                same = mine[0] == ours[0] if len(men) == 2 else mine[0] == ours[0]
            elif k == 'best':
                me, top = total(t['who'], a, b, t['face']), max(total(n, a, b) for _, n in i['class_top'] if n != t['who'])
                same = (me > top) == (i['got_sum'] >= max(v for v, n in i['class_top'] if n != t['who']))
            elif k == 'top':
                rk = [1 + sum((r[1] or -9) > (PL[y][t['face']][1] or -9) for r in PL[y].values()) if t['face'] in PL[y] else 999 for y in range(a, min(b, 2026) + 1)]
                same = (min(rk) <= i['rank']) == (min(x or 999 for x in i['ranks']) <= i['rank'])
            elif k == 'duo':
                v = collections.Counter()
                for y in range(a, b + 1):
                    for p, r in PL[y].items():
                        v[r[0]] += r[1] or 0
                same = ({n for n, _ in v.most_common(2)} == {'LeBron James', 'Kevin Durant'}) == right
            else:                                                               # wins above a replacement: VORP times 2.7
                x = total(None, a, b, t['face']) * 2.7
                same = (x > i['line']) == (sum(v or 0 for v in i['got']) > i['line'])
            done[k] += 1
            if not same and '-v' in sys.argv:
                print(t['id'], i, [(y, PL[y].get(t['face'])) for y in range(a, b + 1)])
            if not same:
                far.append(t['id'])
        elif k in ('wins', 'seed'):
            for tm, (w, l) in i['record'].items():
                done[k] += 1
                if tuple(TM[(tm, a)][:2]) != (w, l):
                    bad.append((t['id'], f'{tm} {TM[(tm, a)][:2]} against {w}-{l}'))
        elif k in ('title', 'champ3', 'final'):
            champs = {y: next((x for (x, z), r in TM.items() if z == y and r[4]), None) for y in range(a, min(b, 2026) + 1)}
            done[k] += 1
            if k == 'title' and any(champs[int(y)] != x for y, x in i['champions'].items()) or k == 'final' and champs[a] != i['champion']:
                bad.append((t['id'], f'champions {champs}'))
        elif k == 'series':
            for x, (w, l) in i['result'].items():
                p, q = x.split('-')
                rp, rq = TM[(p, a)], TM[(q, a)]
                done[k] += 1
                out, n = (rq, l) if w > l else (rp, w)                          # the side that lost this one ended its playoffs here
                if out[2] % 4 != n or out[3] < 4 or (w, l).count(4) != 1:
                    bad.append((t['id'], f'{x} {w}-{l}, {p} {rp[2:4]}, {q} {rq[2:4]}'))

    if tuple(TM[('PHI', 2014)][:2]) != (19, 63):
        bad.append(('sixers-2014', 'record'))
    # cases worked out by hand from the record books
    H = {t['id']: t for t in T}
    for got, want in ((H['durant-scoring-2009']['info']['got'], [30.1]), (H['randolph-2007']['info']['got'], [17.6]), (H['edwards20-2021']['info']['got'], [24.6]), (H['clippers-2012']['info']['record'], {'LAC': [56, 26]}), (H['thunder-2025']['info']['record'], {'OKC': [64, 18]}),
                      (H['curry-title-2009']['info']['won'], [2015, 2017, 2018]), (H['knicks-six-2026']['info']['result'], {'NYK-ATL': [4, 2]}), (H['oden-april-2007']['result'], 'wrong'), (H['durant-june-2007']['result'], 'right')):
        if got != want:
            bad.append(('by hand', f'{got} is not {want}'))
    s = [t for t in T if t['result'] != 'open']
    p = [t for t in s if t['chance'] is not None]
    r = d['record']
    if (r['takes'], r['settled'], r['right'], r['priced'], r['priced_right']) != (len(T), len(s), sum(t['result'] == 'right' for t in s), len(p), sum(t['result'] == 'right' for t in p)) or abs(r['expected'] - sum(t['chance'] for t in p)) > .06:
        bad.append(('record', 'the totals do not add up'))
    if len({t['id'] for t in T}) != len(T):
        bad.append(('record', 'an id is used twice'))
    print('checked again:', dict(done))
    print('the other ruler disagrees on', far)
    new = sorted(set(far) ^ {t['id'] for t in T if t['close']})
    for x in bad:
        print('BAD', *x)
    for x in new:
        print('NEW DISAGREEMENT', x)
    return 1 if bad or new else 0


if __name__ == '__main__':
    sys.exit(main())
