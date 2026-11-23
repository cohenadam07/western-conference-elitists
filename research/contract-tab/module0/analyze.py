"""Cross-source agreement on the 40 players. Reads results.json (+ Bender/ShamSports from cache)."""
import json
from collections import Counter, defaultdict

import bender
import test40

R = json.load(open('results.json'))
ALIAS = {'poeltja01': ['jakob poeltl'], 'joneshe01': ['herb jones'], 'hollaro01': ['ron holland'],
         'olajuha01': ['hakeem olajuwon', 'akeem olajuwon'], 'onealsh01': ['shaquille oneal', 'shaq oneal']}
B = {bender.season(f): bender.parse(f, test40.norm) for f in bender.FILES}
test40.sham_all()      # offline from cache
S = test40.SHAM


def names(brid):
    return [test40.norm(R[brid]['name'])] + ALIAS.get(brid, [])


def bender_of(brid, season):
    for n in names(brid):
        if n in B.get(season, {}):
            return B[season][n]
    return []


def sham_of(brid):
    for n in names(brid):
        if n in S:
            return S[n]
    return []


def main():
    first = defaultdict(dict)
    agree = Counter()
    why = Counter()
    examples = defaultdict(list)
    fields = Counter()
    for brid, r in R.items():
        e, b = r['espn'], r['br']
        if e:
            first[brid]['espn'] = min(e)
        if b.get('salaries'):
            first[brid]['br'] = min(b['salaries'])
        bs = [s for s in B if bender_of(brid, s)]
        if bs:
            first[brid]['bender'] = min(bs)
        for s, rec in e.items():
            for f in rec['fields']:
                fields[f] += 1
        seasons = set(e) | set(b.get('salaries', {})) | set(bs)
        sh = sham_of(brid)
        for s in sorted(seasons):
            vals = {}
            if s in e and e[s]['salary']:
                vals['espn'] = e[s]['salary']
            brs = b.get('salaries', {}).get(s, [])
            if brs:
                vals['br'] = sum(x['salary'] or 0 for x in brs)
                vals['br_rows'] = len(brs)
            if s in b.get('contract', {}):
                vals['br_contract'] = b['contract'][s]['salary']
            bn = bender_of(brid, s)
            if bn:
                vals['bender'] = sum(x['salary'] for x in bn)
                if any(x['paid'] for x in bn):
                    vals['bender_paid'] = sum(x['paid'] or x['salary'] for x in bn)
            for row in sh:
                if s in row['years']:
                    vals['sham'] = vals.get('sham', 0) + row['years'][s]['salary']
            src = [k for k in ('espn', 'br', 'br_contract', 'bender', 'sham') if k in vals]
            if len(src) < 2:
                agree[('single', len(src))] += 1
                continue
            nums = {k: vals[k] for k in src}
            if len(set(nums.values())) == 1:
                agree['all agree'] += 1
                continue
            agree['disagree'] += 1
            # classify
            v = list(nums.values())
            rel = (max(v) - min(v)) / max(v)
            if vals.get('bender_paid') and vals['bender_paid'] in nums.values():
                tag = 'lockout: contract vs paid'
            elif vals.get('br_rows', 1) > 1:
                tag = 'traded: per-team split vs full season'
            elif rel < 0.001:
                tag = 'rounding (<0.1%)'
            elif rel < 0.06:
                tag = 'small (<6%): likely cap hit vs cash / incentives / proration'
            else:
                tag = 'large'
            why[tag] += 1
            examples[tag].append(f"{r['name']} {s} {nums}")
    print('pairs:', dict(agree))
    print('why:', dict(why))
    for k, v in examples.items():
        print('--', k, len(v))
        for x in v[:7]:
            print('   ', x)
    print('first season by source:')
    for brid, f in first.items():
        print('  ', R[brid]['name'].ljust(24), f)
    print('espn fields:', sorted(fields))
    json.dump({'B': {s: {n: v for n, v in d.items()} for s, d in B.items()}}, open('bender_parsed.json', 'w'))


if __name__ == '__main__':
    main()
