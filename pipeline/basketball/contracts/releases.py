"""releases.py — read each season's thresholds from the NBA's own release (Module 1).

Every figure in cba_thresholds.json that is not computed from a CBA formula comes from one of these
pages, read here and stored with its link. Cached (fetch.py, ~/Basketball-Savant/cache_contracts),
polite spacing, never refetched. Old nba.com releases are read from the Wayback Machine's capture of
the original nba.com page (nba.com does not block us; the originals are simply gone).

    python3 releases.py            # -> out/releases.json  (facts + links only)
"""
import html
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', '..', 'research', 'contract-tab', 'module0'))
os.environ.setdefault('GM_CACHE', os.path.expanduser('~/Basketball-Savant/cache_contracts'))
from fetch import get  # noqa: E402
from diskguard import guard  # noqa: E402

OUT = os.path.join(HERE, 'out', 'releases.json')

# season -> (url, kind). kind: 'release' = an NBA release; 'release_states_prior' = an NBA release that states the
# figures were unchanged from the prior season; 'ap_on_nba_com' = an AP story hosted on nba.com (not a release).
SOURCES = {
    '2000-01': ('https://web.archive.org/web/20000918103229/http://www.nba.com:80/news/salary_cap_000731.html', 'release'),
    '2001-02': ('https://web.archive.org/web/20011106022559/http://www.nba.com:80/news/salary_cap_010718.html', 'release'),
    '2002-03': ('https://web.archive.org/web/20020718162800/http://www.nba.com:80/news/tax_cap_020716.html', 'release'),
    '2003-04': ('https://web.archive.org/web/20030808171620/http://www.nba.com:80/news/cap_030715.html', 'release'),
    '2004-05': ('https://web.archive.org/web/20040717011014/http://www.nba.com:80/news/cap_040713.html', 'release'),
    '2007-08': ('https://web.archive.org/web/20070713232728/http://www.nba.com:80/news/salarycap_070710.html', 'release'),
    '2008-09': ('https://web.archive.org/web/20080712162317/http://www.nba.com:80/news/salarycapset_080709.html', 'release'),
    '2009-10': ('https://web.archive.org/web/20090709040240/http://www.nba.com:80/2009/news/07/07/salarycap.ap/index.html', 'ap_on_nba_com'),
    '2010-11': ('https://pr.nba.com/nba-salary-cap-for-2010-11-season-set-at-58-044-million', 'release'),
    '2011-12': ('https://pr.nba.com/nba-salary-cap-2012-13-season', 'release_states_prior'),
    '2012-13': ('https://pr.nba.com/nba-salary-cap-2012-13-season', 'release'),
    '2013-14': ('https://pr.nba.com/?post_type=post&p=2588', 'release'),
    '2014-15': ('https://pr.nba.com/?post_type=post&p=1550', 'release'),
    '2015-16': ('https://pr.nba.com/?post_type=post&p=20', 'release'),
    '2016-17': ('https://pr.nba.com/?post_type=post&p=6318', 'release'),
    '2017-18': ('https://pr.nba.com/?post_type=post&p=7851', 'release'),
    '2018-19': ('https://pr.nba.com/?post_type=post&p=9596', 'release'),
    '2019-20': ('https://pr.nba.com/?post_type=post&p=10947', 'release'),
    '2020-21': ('https://pr.nba.com/nba-nbpa-2020-21-season/', 'release'),
    '2021-22': ('https://pr.nba.com/?post_type=post&p=13893', 'release'),
    '2022-23': ('https://pr.nba.com/?post_type=post&p=15338', 'release'),
    '2023-24': ('https://pr.nba.com/?post_type=post&p=16747', 'release'),
    '2024-25': ('https://pr.nba.com/?post_type=post&p=18022', 'release'),
    '2025-26': ('https://pr.nba.com/?post_type=post&p=18915', 'release'),
    '2026-27': ('https://pr.nba.com/2026-27-salary-cap/', 'release'),
}

FIELDS = {   # field -> label patterns, nearest dollar figure after the label (within ~120 chars)
    'salary_cap': [r'Salary Cap(?: for the [\d-]+ season)?(?: has been| will be| is)? set at', r'[Ss]alary [Cc]ap (?:for|of|at|will be|is)'],
    'tax_level': [r'Tax Level', r'tax level', r'luxury tax (?:level|line|threshold)', r'[Tt]ax [Tt]hreshold'],
    'minimum_team_salary': [r'Minimum Team Salary', r'minimum (?:team )?payroll'],
    'apron': [r'(?<!First )(?<!Second )Apron(?: Level)?', r'(?<!first )(?<!second )apron'],
    'first_apron': [r'First Apron Level', r'first apron'],
    'second_apron': [r'Second Apron Level', r'second apron'],
    'mle_non_taxpayer': [r'Non-Taxpayer Mid-Level', r'non-taxpayer mid-level'],
    'mle_taxpayer': [r'Taxpayer Mid-Level(?! for)', r'(?<!non-)taxpayer mid-level'],
    'mle_room': [r'Mid-Level for a team with room', r'room mid-level', r'Room Mid-Level', r'Mid-Level Salary Exception for Room'],
    'mle': [r'Mid-Level (?:Salary )?Exception (?:for the|will be|is|of)', r'mid-level exception (?:will be|is|of)'],
    'bae': [r'Bi-?[Aa]nnual (?:Exception|exception)'],
}
MONEY = re.compile(r'\$\s?([\d,]+(?:\.\d+)?)\s*(million|M\b)?')


def text_of(b):
    t = b.decode('utf8', 'replace')
    t = re.sub(r'<script.*?</script>|<style.*?</style>', ' ', t, flags=re.S)
    t = html.unescape(re.sub(r'<[^>]+>', ' ', t))
    i = t.find('Related Posts')                    # pr.nba.com: links to other seasons' releases follow
    return re.sub(r'\s+', ' ', t[:i] if i > 0 else t)


def dollars(m):
    v = float(m.group(1).replace(',', ''))
    return int(round(v * 1e6)) if m.group(2) or v < 1000 else int(v)


def parse(text):
    found = {}
    for f, pats in FIELDS.items():
        for p in pats:
            for m in re.finditer(p, text):
                tail = text[m.end():m.end() + 140]
                mm = MONEY.search(tail)
                if mm and not re.search(r'\b(?:Salary Cap|Tax Level|Apron)\b', tail[:mm.start()]):
                    found.setdefault(f, (dollars(mm), text[max(0, m.start() - 60):m.end() + mm.end()].strip()))
                    break
            if f in found:
                break
    return found


def main():
    guard('releases.py')
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    out = {}
    for season, (url, kind) in SOURCES.items():
        c, b = get(url, delay=6)
        if c != 200:
            out[season] = {'url': url, 'kind': kind, 'status': c}
            print(season, 'HTTP', c)
            continue
        f = parse(text_of(b))
        out[season] = {'url': url, 'kind': kind, 'fields': {k: v[0] for k, v in f.items()},
                       'quotes': {k: v[1][:160] for k, v in f.items()}}
        print(season, kind, {k: v[0] for k, v in f.items()})
    json.dump(out, open(OUT, 'w'), indent=1)


if __name__ == '__main__':
    main()
