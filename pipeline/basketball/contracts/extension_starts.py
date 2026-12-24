"""extension_starts.py: the first season of each extension signed since July 2021, as Hoops Rumors' trackers have it (B499).

Salaries alone cannot show where a maximum extension begins, because the raise into it looks like any other: Stephen Curry's of
August 2024 covers 2026-27 only and had been read as starting in 2025-26. The two newest trackers are read again every night
(reported_terms.py, which wins where both have him); the older ones no longer change, so they are read once into
data/extension_starts.json: the player, the season he signed in, the first season and the length. Facts and links only.

    python3 extension_starts.py      # reads the six pages, writes the file"""
import json
import os
import re
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import reported_terms as R  # noqa: E402

FILE = os.path.join(HERE, 'data', 'extension_starts.json')
PAGES = {'2021-22': 'https://www.hoopsrumors.com/2021/08/2021-22-nba-contract-extension-tracker.html',
         '2022-23': 'https://www.hoopsrumors.com/2022/07/2022-23-nba-contract-extension-tracker.html',
         '2023-24': 'https://www.hoopsrumors.com/2023/07/2023-24-nba-contract-extension-tracker.html',
         '2024-25': 'https://www.hoopsrumors.com/2024/07/2024-25-nba-contract-extension-tracker.html',
         '2025-26': 'https://www.hoopsrumors.com/2025/07/2025-26-nba-contract-extension-tracker.html',
         '2026-27': 'https://www.hoopsrumors.com/2026/07/2026-27-nba-contract-extension-tracker.html'}
NO_LINK = {'Robert Williams': 'williro04', 'Jaylin Williams': 'willija07'}         # listed without a link; ids from contracts_current.json


def parse(page):
    """A tracker -> [(br_id, name, first season, years)]; it stops at an extension with no first season or no id."""
    out = []
    for li in re.findall(r'<li\b[^>]*>(.*?)</li>', page, re.S):
        said = re.sub(r'\s+([).:,;])', r'\1', re.sub(r'\(\s+', '(', R._text(li)))
        m = re.search(r'\): (One|Two|Three|Four|Five|Six) years?, (.*)', said)
        if not m:
            continue
        st = re.search(r'tarts in (\d{4})/(\d{2})', m.group(2))
        if not st:
            raise ValueError(f'an extension with no first season: {said[:120]}')
        br, name = R._man(li) or (None, re.split(r' \(', said)[0].strip())
        out.append((br or NO_LINK[name], name, f'{st.group(1)}-{st.group(2)}', R.WORDS[m.group(1)]))
    if len(out) < R.FEWEST:
        raise ValueError(f'only {len(out)} extensions read')
    return out


def load(current=None):
    """{br_id: {the season he signed in: the extension's first season}}: the file, then the night's own reading over it
    (current: contracts_current.json's reported_terms)."""
    out = {}
    for e in json.load(open(FILE))['extensions'] + ((current or {}).get('extensions') or []):
        out.setdefault(e['br_id'], {})[e['signed_in']] = e['start']
    return out


def main():
    rows = []
    for season, url in PAGES.items():
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        for br, name, start, years in parse(urllib.request.urlopen(req, timeout=30).read().decode('utf-8', 'replace')):
            if start < season:
                raise ValueError(f'{name}: an extension of {season} that starts in {start}')
            rows.append({'br_id': br, 'player': name, 'signed_in': season, 'start': start, 'years': years})
    json.dump({'note': 'The first season and length of each extension signed since July 2021 (extension_starts.py, B499). Facts and links only.',
               'sources': PAGES, 'extensions': rows}, open(FILE, 'w'), indent=1, ensure_ascii=False)
    print(len(rows), 'extensions')


if __name__ == '__main__':
    main()
