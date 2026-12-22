"""BR team-season salary tables for whole-league comparisons with Bender (independence test).
Writes brteam.json: {season: {team_code: [{'name','salary'}]}}"""
import html as H
import json
import os
import re
import sys

import sys as _s, os as _o
_s.path.insert(0, _o.path.join(_o.path.dirname(_o.path.abspath(__file__)), '..', '..', '..', 'pipeline', 'basketball', 'contracts'))
from diskguard import guard  # noqa: E402
from fetch import get

OUT = os.path.join(os.getcwd(), 'brteam.json')


def season_label(end):
    return f'{end-1}-{str(end)[2:]}'


def main(ends):
    guard('brteam')
    res = json.load(open(OUT)) if os.path.exists(OUT) else {}
    for end in ends:
        lab = season_label(end)
        if lab in res and len(res[lab]) >= 25:
            continue
        c, b = get(f'https://www.basketball-reference.com/leagues/NBA_{end}.html', delay=4)
        if c != 200:
            print('league page', c); return
        codes = sorted(set(re.findall(rf'/teams/([A-Z]{{3}})/{end}\.html', b.decode('utf8', 'replace'))))
        res[lab] = {}
        for code in codes:
            url = f'https://www.basketball-reference.com/teams/{code}/{end}.html'
            c, b = get(url, delay=4)
            if c in (403, 429):
                print('BR answered', c, '- stopping'); json.dump(res, open(OUT, 'w')); return
            if c != 200:
                continue
            t = b.decode('utf8', 'replace').replace('<!--', '').replace('-->', '')
            i = t.find('id="salaries2"')
            rows = []
            if i >= 0:
                seg = t[i:t.find('</table>', i)]
                for row in re.findall(r'<tr[^>]*>(.*?)</tr>', seg, re.S):
                    nm = re.search(r'data-stat="player"[^>]*>(.*?)</t[hd]>', row, re.S)
                    sal = re.search(r'data-stat="salary"[^>]*>(.*?)</t[hd]>', row, re.S)
                    if nm and sal:
                        m = re.search(r'\$([\d,]+)', sal.group(1))
                        if m:
                            rows.append({'name': H.unescape(re.sub('<[^>]+>', '', nm.group(1))).strip(),
                                         'salary': int(m.group(1).replace(',', ''))})
            res[lab][code] = {'url': url, 'rows': rows}
            json.dump(res, open(OUT, 'w'))
        print(lab, len(res[lab]), 'teams,', sum(len(v['rows']) for v in res[lab].values()), 'salaries', flush=True)


if __name__ == '__main__':
    main([int(x) for x in sys.argv[1:]])
