"""
base.py: the player table Media Savant prices takes with, rebuilt from files in this repo and the public Data Room.

GM Savant keeps the same table (pipeline/basketball/gm/out/model_seasons.json) in its encrypted state. This builds it again with GM Savant's own
code (gm/model_data.py), so the two products value a player the same way, from three inputs anyone can read: NBA Savant's season files, the Data
Room's player-game tables (game counts, 1996-97 on) and the picks GM Savant publishes (public/gms/data/gm_decisions). `test_price.py published` compares
the forecasts made from it with forecasts GM Savant has published.

    python3 base.py            # -> $MEDIA_WORK/out/model_seasons.json (default ~/gmw)
"""
import collections, functools, glob, gzip, json, os, re, sys, unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
GM = os.path.join(REPO, 'pipeline', 'basketball', 'gm')
WORK = os.environ.get('MEDIA_WORK') or os.path.expanduser('~/gmw')
OUT = os.path.join(WORK, 'out')
PG = os.path.join(WORK, 'dataroom')
sys.path.insert(0, GM)
sys.path.insert(0, os.path.join(REPO, 'pipeline', 'basketball'))


def norm(s):
    s = ''.join(c for c in unicodedata.normalize('NFD', (s or '').lower()) if unicodedata.category(c) != 'Mn')
    return ' '.join(s.replace('.', '').replace("'", '').replace('-', ' ').split())


def season(y):
    return f'{y - 1}-{y % 100:02d}'


def games():
    """{season: {team: [game dates]}}. Before 1996-97 there are no game tables: every full season then was 82 games."""
    G = {}
    hist = json.load(open(os.path.join(REPO, 'public', 'savant-data.json')))['data']
    for s, x in hist.items():
        if int(s[:4]) < 1996:
            G[s] = {t: ['x'] * 82 for t in {p['team'] for p in x['players']} if t not in ('TOT', '2TM', '3TM', '4TM')}
    for f in sorted(os.listdir(PG)):
        d = json.load(gzip.open(os.path.join(PG, f)))
        c = {k: i for i, k in enumerate(d['columns'])}
        by = collections.defaultdict(set)
        for r in d['rows']:
            by[r[c['team']]].add(r[c['date']])
        G[f.split('games-')[1][:7]] = {t: sorted(v) for t, v in by.items()}
    return G


ALIAS = {'ron artest': 'metta world peace', 'akeem olajuwon': 'hakeem olajuwon', 'chris jackson': 'mahmoud abdul rauf', 'brian williams': 'bison dele', 'penny hardaway': 'anfernee hardaway',
         'nene hilario': 'nene', 'enes kanter': 'enes freedom', 'jimmy jackson': 'jim jackson', 'jeff taylor': 'jeffery taylor', 'will avery': 'william avery', 'mike sweetney': 'michael sweetney',
         'ron holland': 'ronald holland'}


TWINS = {(1988, 3): 293, (1989, 13): 78197, (2006, 22): 200766, (2018, 43): None, (1986, 24): 717}                # two men of one name, or a pick who came ten years later


def keys(name):
    """Ways his name may be spelled: as printed, initials closed up, without Jr. or III, and a changed name."""
    k = re.sub(r'\b(\w) (?=\w\b)', r'\1', norm(name))
    bare = re.sub(r' (jr|sr|ii|iii|iv)$', '', k)
    return [x for x in dict.fromkeys((k, bare, ALIAS.get(bare), bare + ' jr', bare + ' ii', bare + ' iii', bare + ' sr', bare + ' iv', ALIAS.get(bare, '') + ' ii')) if x]


@functools.lru_cache(None)
def drafts():
    """{year: {'picks': [(round, overall, team, id, name)]}} from GM Savant's published picks, each tied to his NBA Savant id by name and the years
    he started. (gm/out/wiki_drafts.json, as committed, has no 2003 or 2012 class.)"""
    first, names = {}, collections.defaultdict(set)
    for f in ('savant-data.json', 'savant-current.json'):
        for s, x in json.load(open(os.path.join(REPO, 'public', f)))['data'].items():
            for p in x['players']:
                names[re.sub(r'\b(\w) (?=\w\b)', r'\1', norm(p['name']))].add(p['id'])
                first[p['id']] = min(first.get(p['id'], 9999), int(s[:4]))
    out = collections.defaultdict(dict)
    for f in sorted(glob.glob(os.path.join(REPO, 'public', 'gms', 'data', 'gm_decisions', '*.json.gz'))):
        d = json.load(gzip.open(f))
        for r in d['rows']:
            x = dict(zip(d['columns'], r))
            m = re.match(r'Drafted (.+) at No\. (\d+)', x['label'] or '') if x['type'] == 'draft' else None
            if m:
                out[int(x['agreed'][:4])][int(m[2])] = (m[1], x['team'])
    res = {}
    for y, d in sorted(out.items()):
        rows = []
        for ov, (name, team) in sorted(d.items()):
            ids = next((i for i in ([i for i in names.get(k, ()) if -1 <= first[i] - y <= 6] for k in keys(name)) if i), [])
            if (y, ov) in TWINS:
                ids = [i for i in [TWINS[y, ov]] if i]
            rows.append((1 if ov <= (23 if y < 1989 else 27 if y < 1995 else 29 if y < 2005 else 30) else 2, ov, team, ids[0] if len(ids) == 1 else f'none:{name}', name))   # none: never played (or two men)
        res[y] = {'date': f'{y}-06-25', 'picks': rows}
    return res


def build():
    os.makedirs(OUT, exist_ok=True)
    import model_data as M
    G = games()
    json.dump(G, open(os.path.join(OUT, 'games.json'), 'w'))
    M.OUT, M.BASIS = OUT, os.path.join(OUT, 'model_data_basis.json')
    M.drafts = drafts
    M.canonical_id = lambda pid, name: pid                 # drafts() above already tied each pick to his id
    rows, _ = M.build()
    json.dump(rows, open(os.path.join(OUT, 'model_seasons.json'), 'w'))
    return rows


if __name__ == '__main__':
    rows = build()
    print(len(rows), 'player-seasons', min(r['season'] for r in rows), 'to', max(r['season'] for r in rows), '| with a draft slot', sum(1 for r in rows if r['draft_pick']))
