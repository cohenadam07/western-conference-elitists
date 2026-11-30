"""Follow-up 1: how many pre-2000 salaries could the rule layer alone verify, by season?
Salaries: Patricia Bender's season files (= BR before 2000, per the independence test).
Rules, read from the CBA text (atlhawksfanatic transcriptions; scans of the originals in the same repo):
  1995 CBA s.2.6 minimum: 1995-96 $225,000, 1996-97 $247,500; from 1997-98 prior x max(1.10, BRI growth),
      so 1997-98 needs the audited BRI figure (not in the text).
  1999 CBA Exhibit C minimum by years of service, 1998-99 on.
  Rookie scale: 1995 CBA Exhibit B (1995-97 drafts), 1999 CBA Exhibit B (1998-99 drafts); a first-round
      pick may sign at 80%-120% of scale, so the rule bounds the salary and fixes it only at an exact %.
Years of service here = prior NBA seasons with a box score line (BR totals): an APPROXIMATION of the
CBA's definition, flagged."""
import gzip
import json
from collections import Counter, defaultdict

import bender
import test40

FACTS = '/Users/adamcohen/western-conference-elitists/.claude/worktrees/gm-savant/pipeline/basketball/gm/out/facts'
ASSETS = '/Users/adamcohen/western-conference-elitists/.claude/worktrees/gm-savant/pipeline/basketball/gm/out/ledger_assets.json'
SC = json.load(open('rookie_scales.json'))
MIN95 = {'1995-96': 225000, '1996-97': 247500}
MIN99 = {  # 1999 CBA Exhibit C, years of service 0..10+
    '1998-99': [287500, 350000, 425000, 450000, 475000, 537500, 600000, 662500, 725000, 850000, 1000000],
    '1999-00': [301875, 385000, 460000, 485000, 510000, 572500, 635000, 697500, 760000, 885000, 1000000]}


def main():
    seasons_of = defaultdict(set)      # norm name -> season end years with a box line
    for y in range(1980, 2001):
        for brid, tm, mins, name in json.load(gzip.open(f'{FACTS}/totals_{y}.json.gz')):
            seasons_of[test40.norm(name)].add(y)
    first_round = {}                   # norm name -> (draft year, overall)
    for a in json.load(open(ASSETS)).values():
        if a.get('kind') == 'pick' and a.get('round') == 1 and a.get('became_name') and 1995 <= a['year'] <= 1999:
            first_round[test40.norm(a['became_name'])] = (a['year'], a['overall'])
    print(f'{"season":8} {"salaries":>8} {"min exact":>9} {"rookie exact%":>13} {"rookie in band":>14} {"rule-verifiable":>15}  note')
    for code in ['89', '91', '92', '93', '94', '95', '96', '97', '98', '99', '00']:
        s = bender.season(code)
        end = int(s[:4]) + 1
        B = bender.parse(code, test40.norm)
        c = Counter()
        for n, rows in B.items():
            for r in rows:
                c['salaries'] += 1
                sal = r['salary']
                yos = len([y for y in seasons_of.get(n, ()) if y < end])
                hit = False
                if s in MIN95 and sal == MIN95[s]:
                    c['min'] += 1; hit = True
                if s in MIN99 and sal == MIN99[s][min(yos, 10)]:
                    c['min'] += 1; hit = True
                if n in first_round:
                    d, pick = first_round[n]
                    k = end - 1 - d                       # 0, 1, 2 = years 1-3
                    cba = '1999' if d >= 1998 else '1995'
                    tab = SC[cba].get(f'{d}-{str(d+1)[2:]}', {})
                    if 0 <= k <= 2 and str(pick) in tab or (0 <= k <= 2 and pick in tab):
                        base = (tab.get(str(pick)) or tab.get(pick))[k]
                        if any(abs(sal - round(base * p)) <= 1 for p in (0.8, 1.0, 1.2)):
                            c['rexact'] += 1; hit = True
                        elif 0.8 * base - 1 <= sal <= 1.2 * base + 1:
                            c['rband'] += 1
                if hit:
                    c['verifiable'] += 1
        note = {'1997-98': 'minimum needs the audited BRI figure', '1998-99': 'lockout: contract figure, pay prorated'}.get(s, '')
        if end < 1996:
            note = 'no CBA text found for this season'
        print(f'{s:8} {c["salaries"]:8} {c["min"]:9} {c["rexact"]:13} {c["rband"]:14} {c["verifiable"]:9} ({c["verifiable"]/max(c["salaries"],1):.0%})  {note}')


if __name__ == '__main__':
    main()
