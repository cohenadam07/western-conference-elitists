"""cba_tables.py — the scale tables printed in each CBA, read from the agreement's own text (Module 1).

Reads the PDFs cached by Module 0 (pdftotext -layout, ~/Basketball-Savant/contracts_work/cba/cbaYYYY.txt)
and writes the tables as numbers with the document and PDF page each came from. Nothing typed by hand:
every table is parsed from the page and checked for shape (29 or 30 picks; years of service 0..10+).

    python3 cba_tables.py      -> out/cba_tables.json
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from diskguard import guard  # noqa: E402

TXT = os.path.expanduser('~/Basketball-Savant/contracts_work/cba')
OUT = os.path.join(HERE, 'out', 'cba_tables.json')

DOCS = {   # the agreement, where it is published, and how the PDF's pages are read
    '1995': 'https://atlhawksfanatic.github.io/research/CBA/1995-NBA-NBPA-Collective-Bargaining-Agreement.pdf',
    '1999': 'https://atlhawksfanatic.github.io/research/CBA/1999-NBA-NBPA-Collective-Bargaining-Agreement.pdf',
    '2005': 'https://atlhawksfanatic.github.io/research/CBA/2005-NBA-NBPA-Collective-Bargaining-Agreement.pdf',
    '2011': 'https://cosmic-s3.imgix.net/3d8ade10-8e11-11e9-875d-3d44e94ae33f-2011-NBA-NBPA-Collective-Bargaining-Agreement.pdf',
    '2017': 'https://cosmic-s3.imgix.net/3c7a0a50-8e11-11e9-875d-3d44e94ae33f-2017-NBA-NBPA-Collective-Bargaining-Agreement.pdf',
    '2023': 'https://imgix.cosmicjs.com/25da5eb0-15eb-11ee-b5b3-fbd321202bdf-Final-2023-NBA-Collective-Bargaining-Agreement-6-28-23.pdf',
}
PUBLISHER = {'1995': 'scan of the signed agreement (atlhawksfanatic research archive)',
             '1999': 'scan of the signed agreement (atlhawksfanatic research archive)',
             '2005': 'scan of the signed agreement (atlhawksfanatic research archive)',
             '2011': 'NBPA (nbpa.com/cba)', '2017': 'NBPA (nbpa.com/cba)', '2023': 'NBPA (nbpa.com/cba)'}


def pages(cba):
    return open(os.path.join(TXT, f'cba{cba}.txt'), encoding='utf8', errors='replace').read().split('\f')


def num(s):
    return float(s.replace(',', ''))


TRANSCRIPTION = {'1995': 'https://atlhawksfanatic.github.io/NBA-CBA-1995/rookie-scales.html',
                 '1999': 'https://atlhawksfanatic.github.io/NBA-CBA-1999/rookie-scales.html'}


def rookie_transcribed(cba):
    """The 1995 and 1999 scans' OCR drops rows (1995: 1996-97 pick 2; 1999: a 1999-00 row), so these
    tables come from the section-by-section transcription and every row the scan does carry must agree."""
    import html as H
    sys.path.insert(0, os.path.join(HERE, '..', '..', '..', 'research', 'contract-tab', 'module0'))
    os.environ.setdefault('GM_CACHE', os.path.expanduser('~/Basketball-Savant/cache_contracts'))
    from fetch import get
    c, b = get(TRANSCRIPTION[cba], offline=True)
    assert c == 200, 'transcription not cached'
    x = re.sub(r'\s+', ' ', H.unescape(re.sub('<[^>]+>', ' ', re.sub(r'<script.*?</script>|<nav.*?</nav>', '', b.decode(), flags=re.S))))
    parts = re.split(r'B\.\d+ (\d{4})-(\d{2,4}) NBA Rookie Scale', x)
    scan = {}
    head = re.compile(r'(\d{4})-(\d{2,4})\s+NBA\s+Rookie\s+Scale', re.I)
    pg = pages(cba)
    for n, p in enumerate(pg, 1):
        heads = list(head.finditer(p))
        for i, h in enumerate(heads):
            seg = p[h.start(): heads[i + 1].start() if i + 1 < len(heads) else len(p)]
            # no continuation onto the next page here: an unreadable heading there would hand us another
            # season's rows (1995 p239); rows on a following page simply go unchecked (counted below)
            for r in re.findall(r'(?m)^\s*(\d{1,2})\s+([\d,]+\.\d)(?=\s)\s+([\d,]+\.\d)(?=\s)\s+([\d,]+\.\d)(?=\s|$)', seg):
                scan.setdefault(f'{h.group(1)}-{h.group(2)[-2:]}', {}).setdefault(int(r[0]), ([round(num(v) * 1000) for v in r[1:]], n))
    out = {}
    for k in range(1, len(parts) - 2, 3):
        season = f'{parts[k]}-{parts[k + 1][-2:]}'
        rows = re.findall(r'(?<![\d.,%])(\d{1,2}) ([\d,]+\.\d) ([\d,]+\.\d) ([\d,]+\.\d)(?![\d])(?: ([\d.]+)% ([\d.]+)%)?', parts[k + 2])
        tab = {}
        for r in rows:
            tab.setdefault(int(r[0]), [round(num(v) * 1000) for v in r[1:4]] + [float(r[4]) if r[4] else None, float(r[5]) if r[5] else None])
        assert sorted(tab) == list(range(1, 30)), (cba, season, sorted(tab)[:5], len(tab))
        checked = 0
        for pick, (vals, pg) in scan.get(season, {}).items():
            assert tab[pick][:3] == vals, f'{cba} {season} pick {pick}: transcription {tab[pick][:3]} vs scan {vals} (p{pg})'
            checked += 1
        pg = min((v[1] for v in scan.get(season, {}).values()), default=None)
        out[season] = {'picks': tab, 'cba': cba, 'pdf_page': pg, 'url': DOCS[cba],
                       'transcription': TRANSCRIPTION[cba], 'rows_checked_against_scan': checked}
    return out


def rookie_tables(cba):
    """Every 'YYYY-YY NBA Rookie Scale' table in the agreement: {season: {pick: [y1, y2, y3, opt4%, qo%]}}.
    Amounts printed in $000s with one decimal (or in dollars in 2023's baseline) are returned in dollars."""
    if cba in TRANSCRIPTION:
        return rookie_transcribed(cba)
    out = {}
    head_re = re.compile(r'(?:(\d{4})-(\d{2,4})\s+(?:NBA\s+)?(BASELINE\s+)?ROOKIE\s+(?:SALARY\s+)?SCALE|(BASELINE)\s+ROOKIE\s+SALARY\s+SCALE)', re.I)
    row_re = re.compile(r'(?m)^\s*(\d{1,2})\s+([\d,]+(?:\.\d)?)\s+([\d,]+(?:\.\d)?)\s+([\d,]+(?:\.\d)?)(?:\s+([\d.]+)%)?(?:\s+([\d.]+)%)?')
    pg = pages(cba)
    for n, p in enumerate(pg, 1):
        if re.search(r'(?i)illustrative', p):
            continue                                   # 2017 Exhibit B-3: "Scales are illustrative" — not the rule
        heads = list(head_re.finditer(p))
        for i, h in enumerate(heads):                  # a page can carry two seasons (1999 CBA p201)
            seg = p[h.start(): heads[i + 1].start() if i + 1 < len(heads) else len(p)]
            short = len(row_re.findall(seg)) < 29
            if short and i + 1 == len(heads) and n < len(pg) and not head_re.search(pg[n]):
                seg += '\n' + pg[n]                   # the table runs onto the next page (1999 CBA p201-202)
            rows = row_re.findall(seg)
            if len(rows) < 25:
                continue
            key = f'{cba} baseline' if h.group(4) else f'{h.group(1)}-{h.group(2)[-2:]}' + (' baseline' if h.group(3) else '')
            thousands = '.' in rows[0][1]
            tab = {}
            for r in rows:
                pick = int(r[0])
                if not 1 <= pick <= 30 or pick in tab:
                    continue
                vals = [round(num(v) * (1000 if thousands else 1)) for v in r[1:4]]
                tab[pick] = vals + [float(r[4]) if r[4] else None, float(r[5]) if r[5] else None]
            picks = sorted(tab)
            assert picks == list(range(1, len(picks) + 1)) and len(picks) in (29, 30), (cba, n, key, picks[:3], len(picks))
            out[key] = {'picks': tab, 'cba': cba, 'pdf_page': n, 'url': DOCS[cba]}
    return out


def minimum_tables(cba):
    """Minimum Annual Salary Scale tables: {season: {yos: amount}} (year-1 column for the 2017/2023 multi-year layout)."""
    out = {}
    for n, p in enumerate(pages(cba), 1):
        if not re.search(r'MINIMUM ANNUAL SALARY SCALE', p, re.I):
            continue
        rows = re.findall(r'(?m)^\s*(\d{1,2}\+?)\s+((?:[\d,]{5,}\s*)+)$', p)
        if len(rows) < 10:
            continue
        cols = re.findall(r'(\d{4})-(\d{2,4})', p)
        seasons = [f'{a}-{b[-2:]}' for a, b in cols]
        multi_year = bool(re.search(r'Year 1\s+Year 2', p))       # 2017/2023: one season, columns are contract years
        if multi_year:
            label = f'{cba} baseline' if re.search(r'(?i)BASELINE', p) else (seasons[0] if seasons else f'{cba} baseline')
            tab = {r[0].rstrip('+'): round(num(r[1].split()[0])) for r in rows}
            years = {r[0].rstrip('+'): [round(num(v)) for v in r[1].split()] for r in rows}   # contract Year 1..5
            out[label] = {'yos': tab, 'contract_years': years, 'cba': cba, 'pdf_page': n, 'url': DOCS[cba]}
            continue
        for k, s in enumerate(seasons):
            tab = {}
            for r in rows:
                vals = r[1].split()
                if k < len(vals):
                    tab[r[0].rstrip('+')] = round(num(vals[k]))
            if len(tab) >= 10:
                out[s] = {'yos': tab, 'cba': cba, 'pdf_page': n, 'url': DOCS[cba]}
    for s, v in out.items():
        assert sorted(v['yos'], key=int) == [str(i) for i in range(11)], (cba, s, sorted(v['yos']))
    return out


def in_force(season):
    """The agreement governing a season (each CBA's own term: effective dates in its Article XXXIX)."""
    y = int(season[:4])
    return '2023' if y >= 2023 else '2017' if y >= 2017 else '2011' if y >= 2011 else '2005' if y >= 2005 \
        else '1999' if y >= 1998 else '1995' if y >= 1995 else None


def main():
    guard('cba_tables.py')
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    res = {'docs': DOCS, 'publisher': PUBLISHER, 'rookie': {}, 'minimum': {}, 'not_in_force': []}
    for cba in DOCS:
        for kind, tabs in (('rookie', rookie_tables(cba)), ('minimum', minimum_tables(cba))):
            for k, v in tabs.items():
                season = k.split()[0] if not k.endswith('baseline') else k
                if k.endswith('baseline') or in_force(season) == cba:
                    res[kind][k] = v
                else:   # e.g. the 2011 CBA prints scales through 2020-21; from 2017-18 the 2017 CBA governs
                    res['not_in_force'].append(f'{kind} {k} printed in the {cba} CBA, superseded by the {in_force(season)} CBA')
        print(cba, 'parsed')
    json.dump(res, open(OUT, 'w'), indent=1)
    print('seasons with a printed rookie scale:', sorted(res['rookie']))
    print('seasons with a printed minimum scale:', sorted(res['minimum']))


if __name__ == '__main__':
    main()
