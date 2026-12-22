"""
br_execs.py — Basketball-Reference's executives: who ran each team, season by season, with the
games of that season he was in charge for (the page's G column). The backbone of the tenure
spine; titles and dates come from elsewhere (tenures.py).

    python3 br_execs.py fetch      # the index and every page whose range reaches 1979-80 (~4 s each); a saved page is
                                   # never read again (fetch.get), so this only adds pages
    python3 br_execs.py refresh    # read the index and every page again, all or nothing (page_refresh.py), then parse
    python3 br_execs.py refresh --active   # the same for people in charge this season or last (~45 pages, 3 minutes)
    python3 br_execs.py parse      # -> out/br_execs.json
"""
import html as H, json, os, re, sys
import fetch
from fetch import get

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import page_refresh as PR  # noqa: E402

BR = 'https://www.basketball-reference.com'
OUT = os.path.join(os.path.dirname(__file__), 'out')


def index():
    c, b = get(BR + '/executives/')
    return parse_index(b.decode())


def parse_index(t):
    rows = []
    for r in re.findall(r'<tr[^>]*>(.*?)</tr>', t, re.S):
        m = re.search(r'<a href="(/executives/[a-z0-9]+x\.html)">([^<]+)</a>', r)
        if not m:
            continue
        txt = ' '.join(H.unescape(re.sub(r'<[^>]+>', ' ', r)).split())
        last = max([int(y) for y in re.findall(r'(\d{4})', txt)] + [0])
        ends = [int(a[:2] + e) if len(e) == 2 else int(e) for a, e in re.findall(r'(\d{4})-(\d{2,4})', txt)]
        rows.append({'url': BR + m.group(1), 'id': m.group(1).split('/')[-1][:-5], 'name': H.unescape(m.group(2)),
                     'last': max([last] + ends), 'teams_text': txt})
    return rows


def page(url):
    c, b = get(url)
    if c != 200:
        return None
    return parse_page(b.decode())


def parse_page(t):
    body = t[t.find('<tbody'):t.find('</tbody>')]
    seasons = []
    for r in re.findall(r'<tr[^>]*>(.*?)</tr>', body, re.S):
        cells = {k: H.unescape(re.sub(r'<[^>]+>', '', v)).strip() for k, v in re.findall(r'data-stat="([a-z_]+)"[^>]*>(.*?)</t[dh]>', r, re.S)}
        if not cells.get('season') or not cells.get('team_id'):
            continue
        seasons.append({'season': cells['season'], 'team': cells['team_id'], 'lg': cells.get('lg_id'),
                        'g': int(cells.get('g') or 0), 'w': int(cells.get('wins') or 0), 'l': int(cells.get('losses') or 0)})
    i = t.find('id="meta"')
    meta = ' '.join(H.unescape(re.sub(r'<[^>]+>', ' ', t[i:i + 2500])).split())
    born = re.search(r'Born: ([A-Z][a-z]+ \d{1,2}, \d{4})', meta)
    return {'seasons': seasons, 'born': born.group(1) if born else None}


def refresh(active=False, min_bytes=5000):
    """Read the index and the executive pages again into a fresh folder; swap them in only if every one came back and
    reads as well as the saved one (page_refresh.py). active: only people in charge this season or last, and anyone new."""
    if fetch.br_hold():
        print(f'Basketball-Reference is held ({fetch.br_hold()}): nothing fetched')
        return PR.REFUSED
    real = fetch.CACHE
    at = lambda url: os.path.join(real, os.path.basename(fetch.path_of(url)))     # the saved copy, whatever CACHE is now
    saved = lambda url: open(at(url), 'rb').read().decode() if os.path.exists(at(url)) else None
    old_t = saved(BR + '/executives/')
    old_idx = parse_index(old_t) if old_t else []
    now = PR.season_end_year()
    fresh = PR.fresh_dir(real)
    problems, names, held = [], [], False
    fetch.CACHE = fresh
    try:
        c, b = get(BR + '/executives/')
        why = PR.page_problem(b if c == 200 else None, min_bytes)
        if why:
            problems.append(f'the index: {why} (HTTP {c})')
            held = c in (403, 429, -2)
        else:
            new_idx = parse_index(b.decode())
            gone = PR.lost([r['id'] for r in old_idx], [r['id'] for r in new_idx])
            if gone:                              # a broken index: nothing to compare the pages with, so none is asked for
                problems.append(f"the index lost {len(gone)} executive(s): {', '.join(gone[:8])}")
            names.append(os.path.basename(fetch.path_of(BR + '/executives/')))
            known = {r['id'] for r in old_idx}
            want = [] if gone else [r for r in new_idx if r['last'] >= 1980 and (not active or r['last'] >= now - 1 or r['id'] not in known)]
            for r in want:
                if held or len(problems) >= PR.STOP_AFTER:
                    problems.append('stopped early: nothing will be replaced, so no more pages are asked for')
                    break
                c, b = get(r['url'])
                if c == 404 and saved(r['url']) is None:
                    continue                      # linked from the index, not on the site: the fetch prints "missing" too
                why = PR.page_problem(b if c == 200 else None, min_bytes)
                if why:
                    problems.append(f"{r['id']}: {why} (HTTP {c})")
                    held = held or c in (403, 429, -2)
                    continue
                before = saved_page(real, r['url'])
                after = parse_page(b.decode())
                if before and len(after['seasons']) < len(before['seasons']):
                    problems.append(f"{r['id']}: {len(after['seasons'])} team-seasons, the saved page had {len(before['seasons'])}")
                    continue
                names.append(os.path.basename(fetch.path_of(r['url'])))
    finally:
        fetch.CACHE = real
    rc = PR.report('executive pages', problems, len(names), held)
    if rc != PR.OK:
        return rc
    PR.swap_in(real, fresh, [n for b in names for n in (b, b + '.url')])
    return PR.OK


def saved_page(cache, url):
    """The saved page parsed, without asking the network."""
    p = os.path.join(cache, os.path.basename(fetch.path_of(url)))
    return parse_page(open(p, 'rb').read().decode()) if os.path.exists(p) else None


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'parse'
    if cmd == 'refresh':
        try:
            with PR.br_lock('br_execs refresh'):        # never beside the GM pull or the Contract tab's refresh
                rc = refresh(active='--active' in sys.argv)
        except PR.Locked as e:
            print(f'another Basketball-Reference job is running ({e}): nothing fetched')
            sys.exit(PR.REFUSED)
        if rc != PR.OK:
            sys.exit(rc)
        cmd = 'parse'
    idx = [r for r in index() if r['last'] >= 1980]
    out = []
    for i, r in enumerate(idx):
        p = page(r['url'])
        if p is None:
            print('missing', r['url']); continue
        out.append(dict(r, **p))
        if cmd == 'fetch' and i % 25 == 0:
            print(i, len(idx), flush=True)
    os.makedirs(OUT, exist_ok=True)
    json.dump(out, open(os.path.join(OUT, 'br_execs.json'), 'w'), indent=0)
    print('execs', len(out), 'team-seasons', sum(len(x['seasons']) for x in out))
