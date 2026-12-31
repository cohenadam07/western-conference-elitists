"""
photos.py — freely licensed photos for GM Savant, from Wikidata and Wikimedia Commons.

For each GM on the page: one Wikidata name search, then the candidates' claims. A candidate is the GM only when
  - its English label or an alias equals his name (accents and case aside),
  - it is a basketball person (sport basketball, a Basketball-Reference id, or a basketball occupation), and
  - his first front-office spell starts when he is 22 to 85 years old (when Wikidata has a birth date).
Exactly one candidate must pass; two or more is "ambiguous" and gets no photo. Nothing is guessed.

The photo is the item's image (P18) on Wikimedia Commons, taken only under a free license (CC BY, CC BY-SA, CC0 or
public domain; never NC or ND), with its author and license written as the credit line build_page.py requires.
Files go to public/gm-photos/<gm file>.jpg, or .png or .webp (a 240-px-wide Commons thumbnail) and public/gm-photos/credits.json.
A photo already there (one Adam added by hand) is never replaced.

    python3 photos.py            # look up, download, write the review sheet
    python3 photos.py --dry      # look up only: the report and review sheet, no files in public/
    python3 photos.py --offline  # from the cache only (fetch.py), no network
    python3 photos.py --search   # after a run: Commons and Openverse (Flickr CC) images naming each GM still
                                 # without a photo, to pick by eye
                                 # (out/gm_photos_candidates.html); picks go in photo_picks.json

Outputs out/gm_photos_report.json (every GM: matched, no item, ambiguous, no image, license refused) and
out/gm_photos_review.html, a contact sheet to check every face against every name before anything ships.
Then rebuild the page (build_page.py) so index.json carries the photos.
"""
import gzip
import html
import json
import os
import re
import sys
import unicodedata
import urllib.parse

from fetch import get

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
OUT = os.path.join(HERE, 'out')
PHOTOS = os.path.join(ROOT, 'public', 'gm-photos')
INDEX = os.path.join(ROOT, 'public', 'gms', 'index.json.gz')
WD = 'https://www.wikidata.org/w/api.php'
COMMONS = 'https://commons.wikimedia.org/w/api.php'
# Wikimedia asks automated clients to name a way to reach the owner (meta.wikimedia.org/wiki/User-Agent_policy) and
# throttles anonymous ones: a run with no contact got a 429 after four GMs (Dec 18, 2026). Set GM_PHOTOS_CONTACT.
UA = {'User-Agent': f"GM-Savant-photos/1.1 ({os.environ.get('GM_PHOTOS_CONTACT', 'no contact set')}; one request every 3 s)"}
WIDTH = 240

BASKETBALL = 'Q5372'
BASKETBALL_JOBS = {'Q3665646',   # basketball player
                   'Q5137571',   # basketball coach
                   'Q26481809'}  # sports executive: Daryl Morey's only occupation; any sport, so see weak()
BBREF_IDS = ('P2685',)          # Basketball-Reference NBA player id
FREE = re.compile(r'^(cc[ -]by(-sa)?( \d(\.\d)?)?( [a-z-]+)?|cc0( 1\.0)?|public domain|pd(-\S+)?)$', re.I)


def norm(s):
    s = unicodedata.normalize('NFKD', s or '')
    s = ''.join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r'\b([a-z])\.\s*(?=[a-z]\.)', r'\1', s.lower())   # 'R. C.' and 'R.C.' both become 'rc'
    return ' '.join(re.sub(r'[^a-z ]', '', s.replace('-', ' ')).split())


def claim_ids(item, prop):
    out = []
    for c in item.get('claims', {}).get(prop, []):
        v = c.get('mainsnak', {}).get('datavalue', {}).get('value')
        out.append(v.get('id') if isinstance(v, dict) and 'id' in v else v)
    return [v for v in out if v]


def br_ids(item):
    """Basketball-Reference ids on the item, without Wikidata's folder prefix ('b/birdla01' -> 'birdla01')."""
    return [str(v).split('/')[-1] for v in claim_ids(item, 'P2685')]


def birth_year(item):
    for c in item.get('claims', {}).get('P569', []):
        t = c.get('mainsnak', {}).get('datavalue', {}).get('value', {}).get('time', '')
        m = re.match(r'^\+(\d{4})-', t)
        if m:
            return int(m.group(1))
    return None


def names_of(item):
    """English and 'mul' (default for all languages) labels and aliases: Larry Bird's, Popovich's, Rivers' and Kerr's
    items carry their name only under mul."""
    out = set()
    for lang in ('en', 'mul'):
        out.add(item.get('labels', {}).get(lang, {}).get('value'))
        out.update(a.get('value') for a in item.get('aliases', {}).get(lang, []))
    return {norm(n) for n in out if n}


def is_basketball(item):
    return (BASKETBALL in claim_ids(item, 'P641') or any(claim_ids(item, p) for p in BBREF_IDS)
            or bool(BASKETBALL_JOBS & set(claim_ids(item, 'P106'))))


def br_player(gm_id, coach_id=None):
    """GM ids follow Basketball-Reference: 'birdla01x' is the executive page of player birdla01, and a coach id like
    'wilkele01c' names the player too. '...99x' usually means he never played, but not always (Doc Rivers is
    riverdo99x), so '' here means "no player id known", not "never played". None: the ids say nothing (espn:...)."""
    for i, end in ((gm_id, 'x'), (coach_id, 'c')):
        m = re.match(rf'^([a-z.\'-]+?)(\d\d){end}$', i or '')
        if m and m.group(2) != '99':
            return m.group(1) + m.group(2)
    return '' if re.search(r'99x$', gm_id or '') else None


def weak(item, gm_id=None, coach_id=None):
    """Why a match needs a closer look by eye, or None. 'sports executive' alone fits an NFL or MLB namesake too; an NBA
    player matched to a '99x' GM by name may be a namesake (Steve Patterson) or right (Doc Rivers)."""
    if br_player(gm_id, coach_id) == '' and br_ids(item):
        return 'an NBA player matched by name to a GM id that says he never played'
    if not (BASKETBALL in claim_ids(item, 'P641') or any(claim_ids(item, p) for p in BBREF_IDS)
                or (BASKETBALL_JOBS - {'Q26481809'}) & set(claim_ids(item, 'P106'))):
        return 'only "sports executive" ties him to basketball'
    return None


def passes(item, name, first_year, gm_id=None, coach_id=None):
    """The reason this item is not the GM, or None when it passes every test."""
    br = br_player(gm_id, coach_id)
    if br and br in br_ids(item):
        return None                       # the item names his own Basketball-Reference player page: proof enough
    if br and br_ids(item):
        return 'a different NBA player'
    if norm(name) not in names_of(item):
        return 'name'
    if not is_basketball(item):
        return 'not basketball'
    b = birth_year(item)
    if b and first_year and not 22 <= first_year - b <= 85:
        return f'age {first_year - b} at his first spell'
    return None


def pick(items, name, first_year, gm_id=None, coach_id=None):
    """(item, None) for exactly one passing candidate, else (None, reason).

    Wikidata often holds the same man twice (a bulk-imported stub beside the real entry). When every passing candidate
    has the same known birth year and exactly one of them has an image, that one is taken; anything else with two or
    more passing candidates is "ambiguous" and gets no photo."""
    why = {it['id']: passes(it, name, first_year, gm_id, coach_id) for it in items}
    br = br_player(gm_id, coach_id)
    exact = [it for it in items if br and br in br_ids(it)]
    if len(exact) == 1:
        return exact[0], None
    ok = [it for it in items if why[it['id']] is None]
    if len(ok) == 1:
        return ok[0], None
    if len(ok) > 1:
        years = {birth_year(it) for it in ok}
        pictured = [it for it in ok if claim_ids(it, 'P18')]
        if len(years) == 1 and None not in years and len(pictured) == 1:
            return pictured[0], None
        return None, 'ambiguous: ' + ', '.join(it['id'] for it in ok)
    return None, 'no item' + (' (' + '; '.join(f'{q} {r}' for q, r in why.items()) + ')' if why else '')


def free_license(short):
    return bool(short) and bool(FREE.match(short.strip())) and not re.search(r'\b(nc|nd)\b', short, re.I)


def clean(s):
    s = re.sub(r'<[^>]+>', '', s or '')
    return re.sub(r'\s+', ' ', html.unescape(s)).strip()


def author(raw):
    """Commons' Artist field, readable: tags gone, a doubled phrase once ('Unknown authorUnknown author'), cut at a
    word with an ellipsis past 60 characters."""
    s = clean(re.sub(r'<(br|/p|/div|/li)[^>]*>', '; ', raw or '', flags=re.I))
    s = re.sub(r'^(.+?)\s*\1$', r'\1', s)
    s = re.sub(r'[\[\]{}]', '', s).strip(' ;,.')
    if len(s) > 60:
        s = s[:60].rsplit(' ', 1)[0].rstrip(' ;,.(') + '…'
    return s


def credit(meta):
    """'Author / Wikimedia Commons, CC BY-SA 4.0', or None when the author or license is missing or not free."""
    lic = clean(meta.get('LicenseShortName', {}).get('value'))
    who = author(meta.get('Artist', {}).get('value'))
    if not free_license(lic) or not who:
        return None
    return f'{who} / Wikimedia Commons, {lic}'


class Stop(Exception):
    pass


class Fail(Exception):
    pass


def jget(url, offline):
    """The parsed answer, or raises Fail with the HTTP code (a failed lookup is not "no item")."""
    # Openverse's anonymous limit is low (a 429 after 11 GMs at 3 s, Dec 18 2026): one request every 40 s there
    code, body = get(url, delay=40.0 if 'openverse.org' in url else 3.0, headers=UA, offline=offline)
    if code in (403, 429):
        raise Stop(f'{url.split("/")[2]} answered {code}: stopped, as the ground rules say')
    if code != 200:
        raise Fail(f'lookup failed ({code})')
    try:
        return json.loads(body)
    except ValueError:
        raise Fail('lookup failed (not JSON)')


def lookup(name, first_year, offline, gm_id=None, coach_id=None):
    q = urllib.parse.urlencode({'action': 'wbsearchentities', 'search': name, 'language': 'en', 'type': 'item',
                                'limit': 7, 'format': 'json'})
    s = jget(f'{WD}?{q}', offline)
    ids = [r['id'] for r in s.get('search', [])]
    br = br_player(gm_id, coach_id)
    if br:                                # also the item that carries his Basketball-Reference id, whatever its label
        q = urllib.parse.urlencode({'action': 'query', 'list': 'search', 'srsearch': f'haswbstatement:P2685={br[0]}/{br}',
                                    'srlimit': 3, 'format': 'json'})
        ids += [r['title'] for r in jget(f'{WD}?{q}', offline).get('query', {}).get('search', []) if r['title'] not in ids]
    if not ids:
        return None, 'no item'
    q = urllib.parse.urlencode({'action': 'wbgetentities', 'ids': '|'.join(ids), 'props': 'labels|aliases|claims',
                                'languages': 'en|mul', 'format': 'json'})
    e = jget(f'{WD}?{q}', offline)
    return pick([e['entities'][i] for i in ids if i in e.get('entities', {})], name, first_year, gm_id, coach_id)


def image(item, offline):
    files = claim_ids(item, 'P18')
    if not files:
        return None, 'no image'
    return file_info(files[0], offline)


def file_info(name, offline):
    """One Commons file: its thumbnail, page and credit, or (None, why) when its license is not free."""
    name = name[5:] if name.startswith('File:') else name
    q = urllib.parse.urlencode({'action': 'query', 'titles': 'File:' + name, 'prop': 'imageinfo',
                                'iiprop': 'url|extmetadata', 'iiurlwidth': WIDTH, 'format': 'json'})
    r = jget(f'{COMMONS}?{q}', offline)
    for page in r.get('query', {}).get('pages', {}).values():
        info = (page.get('imageinfo') or [{}])[0]
        meta = info.get('extmetadata', {})
        c = credit(meta)
        if not c:
            return None, 'license refused: ' + clean(meta.get('LicenseShortName', {}).get('value'))
        return {'commons_file': name, 'thumb': info.get('thumburl'), 'page': info.get('descriptionurl'), 'credit': c,
                'description': clean(meta.get('ImageDescription', {}).get('value'))[:200]}, None
    return None, 'no image'


# Photos a person picked by eye from the candidates page: {"<gm id>": "<Commons file name>"}. A pick wins over the
# Wikidata lookup; its license is still checked and its credit still written.
PICKS = os.path.join(HERE, 'photo_picks.json')


def picks():
    try:
        return json.load(open(PICKS))
    except (OSError, ValueError):
        return {}


def search(name, offline):
    """Commons files whose title or description has his full name (images only), for a person to choose from."""
    q = urllib.parse.urlencode({'action': 'query', 'list': 'search', 'srnamespace': 6, 'srlimit': 8,
                                'srsearch': f'"{name}" filetype:bitmap', 'format': 'json'})
    hits = jget(f'{COMMONS}?{q}', offline).get('query', {}).get('search', [])
    out = []
    for h in hits:
        info, _ = file_info(h['title'], offline)
        if info and norm(name) in norm(h['title'] + ' ' + info['description']):
            out.append(info)
        if len(out) == 4:
            break
    return out


OPENVERSE = 'https://api.openverse.org/v1/images/'
OV_LICENSES = {'by': 'CC BY', 'by-sa': 'CC BY-SA', 'cc0': 'CC0', 'pdm': 'Public domain'}


def openverse(name, offline):
    """Openverse (WordPress's open-licensed image index, which covers Flickr's CC photos): images whose title or tags
    name him, free licenses only, no account needed. Candidates for a person to choose from, never chosen here."""
    q = urllib.parse.urlencode({'q': f'"{name}"', 'license': ','.join(OV_LICENSES), 'page_size': 8, 'mature': 'false'})
    out = []
    for r in jget(f'{OPENVERSE}?{q}', offline).get('results', []):
        text = ' '.join([r.get('title') or ''] + [t.get('name', '') for t in r.get('tags') or []])
        lic = OV_LICENSES.get(r.get('license'))
        who = author(r.get('creator') or '')
        if not lic or not who or norm(name) not in norm(text):
            continue
        ver = f" {r['license_version']}" if r.get('license_version') and lic.startswith('CC B') else ''
        out.append({'commons_file': r.get('title') or r.get('id'), 'thumb': r.get('thumbnail') or r.get('url'),
                    'url': r.get('url'), 'page': r.get('foreign_landing_url'), 'openverse_id': r.get('id'),
                    'credit': f"{who} / {r.get('source', 'Openverse').title()}, {lic}{ver}",
                    'description': (r.get('title') or '')[:200]})
        if len(out) == 4:
            break
    return out


def candidates(offline):
    """--search: for every GM the lookup left without a photo, up to four Commons files that name him, on
    out/gm_photos_candidates.html. Nothing is chosen automatically: a person writes the right file into
    photo_picks.json, and the next run uses it."""
    report = json.load(open(os.path.join(OUT, 'gm_photos_report.json')))
    path = os.path.join(OUT, 'gm_photos_candidates.json')
    try:                                  # a stop keeps what earlier runs found: rows are merged, not replaced
        done = {r['id']: r for r in json.load(open(path)) if r.get('searched') == ['commons', 'openverse']}
    except (OSError, ValueError):
        done = {}
    todo = [r for r in report if 'name' in r and not r['status'].startswith('matched') and r['id'] not in picks()]
    rows, ov_stopped = [], None
    try:
        for r in todo:
            if r['id'] in done:
                rows.append(done[r['id']])
                continue
            found, searched = search(r['name'], offline), ['commons']
            if not ov_stopped:           # Openverse's daily limit must not cost the Commons results: it stops alone
                try:
                    found += openverse(r['name'], offline)
                    searched.append('openverse')
                except Stop as e:
                    ov_stopped = str(e)
                    print(e, '- Commons only from here', flush=True)
            rows.append({**r, 'candidates': found, 'searched': searched})
            print(f"{len(found)} candidates  {r['name']}", flush=True)
    except Stop as e:
        print(e, flush=True)
        rows += [r for r in todo[len(rows):]]   # not yet searched: listed, no candidates, searched again next run
    for r in rows:
        r.setdefault('candidates', [])
    json.dump(rows, open(path, 'w'), indent=1, ensure_ascii=False)
    blocks = ''.join(
        f'<section><h3>{html.escape(r["name"])} <small>{html.escape(r["id"])} · {html.escape(r["status"])}</small></h3>'
        + ''.join(f'<figure><img src="{html.escape(c["thumb"])}" loading=lazy><figcaption>'
                  f'<a href="{html.escape(c["page"])}">{html.escape(c["commons_file"])}</a><br>'
                  f'<small>{html.escape(c["credit"])}<br>{html.escape(c["description"])}</small></figcaption></figure>'
                  for c in r['candidates']) + '</section>'
        for r in rows if r['candidates'])
    none = ', '.join(html.escape(r['name']) for r in rows if not r['candidates'] and r.get('searched'))
    left = ', '.join(html.escape(r['name']) for r in rows if not r.get('searched'))
    open(os.path.join(OUT, 'gm_photos_candidates.html'), 'w').write(
        '<!doctype html><meta charset=utf-8><title>GM photo candidates</title><style>body{font:14px system-ui;margin:20px}'
        'section{display:flex;flex-wrap:wrap;gap:12px;align-items:flex-start;border-top:1px solid #ddd;padding:8px 0}'
        'h3{width:100%;margin:4px 0}figure{margin:0;width:180px}img{width:180px;height:180px;object-fit:cover;'
        'object-position:50% 15%}small{color:#666}</style><h1>Possible photos: pick the right one, or none</h1>'
        f'{blocks}<h2>Nothing on Commons or Openverse</h2><p>{none}</p>'
        + (f'<h2>Not searched yet (the run stopped)</h2><p>{left}</p>' if left else ''))
    print(len([r for r in rows if r['candidates']]), 'of', len(rows), 'GMs without a photo have Commons candidates')


def main():
    offline, dry = '--offline' in sys.argv, '--dry' in sys.argv
    if '--search' in sys.argv:
        return candidates(offline)
    people = json.load(gzip.open(INDEX))['people']
    os.makedirs(OUT, exist_ok=True)
    try:
        credits = json.load(open(os.path.join(PHOTOS, 'credits.json')))
    except (OSError, ValueError):
        credits = {}
    report = []
    try:
        run(people, report, credits, offline, dry)
    except Stop as e:
        print(e, flush=True)
        report.append({'status': 'stopped: ' + str(e)})
    finally:
        finish(report, credits, dry)


def image_ext(body):
    """The file type by its first bytes, among those build_page.py shows; None for anything else (an error page)."""
    if body[:3] == b'\xff\xd8\xff':
        return 'jpg'
    if body[:8] == b'\x89PNG\r\n\x1a\n':
        return 'png'
    if body[:4] == b'RIFF' and body[8:12] == b'WEBP':
        return 'webp'
    return None


def run(people, report, credits, offline, dry):
    for p in people:
        first = min((s['start'] for s in p['spells'] if s.get('start')), default='')
        row = {'id': p['id'], 'file': p['file'], 'name': p['name']}
        if any(os.path.exists(os.path.join(PHOTOS, f"{p['file']}.{x}")) for x in ('jpg', 'jpeg', 'png', 'webp')):
            report.append({**row, 'status': 'kept (already in gm-photos)'})
            continue
        pick = picks().get(p['id'])
        if pick:
            img, why = file_info(pick, offline)
            row.update(img or {})
            row['status'] = why or 'matched (picked by hand)'
            item = None
        try:
            if pick:
                raise Fail(row['status'])
            item, why = lookup(p['name'], int(first[:4]) if first else None, offline, p['id'], p.get('coach_id'))
            if item:
                row['wikidata'] = item['id']
                img, why = image(item, offline)
                if img:
                    row.update(img)
        except Fail as e:
            why = str(e)
        flag = weak(item, p['id'], p.get('coach_id')) if item and not why else None
        row['status'] = why or (f'matched (check: {flag})' if flag else 'matched')
        if row['status'].startswith('matched') and not dry:
            code, body = get(row['thumb'], delay=3.0, headers=UA, offline=offline)
            if code in (403, 429):         # a block or a rate limit ends the run; the next one skips what is already here
                raise Stop(f'{code} from {row["thumb"].split("/")[2]}')
            ext = image_ext(body) if code == 200 else None
            if ext:
                os.makedirs(PHOTOS, exist_ok=True)
                open(os.path.join(PHOTOS, f"{p['file']}.{ext}"), 'wb').write(body)
                credits[f"{p['file']}.{ext}"] = row['credit']
            else:
                row['status'] = f'download failed ({code}, not a JPEG, PNG or WebP)' if code == 200 else f'download failed ({code})'
        report.append(row)
        print(f"{row['status']:<28} {p['name']}", flush=True)


def finish(report, credits, dry):
    """Written on a full run and on a stop alike, so a 429 keeps what was already found."""
    if not dry and credits:
        json.dump(dict(sorted(credits.items())), open(os.path.join(PHOTOS, 'credits.json'), 'w'), indent=1, ensure_ascii=False)
    json.dump(report, open(os.path.join(OUT, 'gm_photos_report.json'), 'w'), indent=1, ensure_ascii=False)
    review([r for r in report if 'name' in r])
    tally = {}
    for r in report:
        k = re.split(r'[:(]', r['status'])[0].strip()
        tally[k] = tally.get(k, 0) + 1
    print('of', len(report), 'GMs:', ', '.join(f'{v} {k}' for k, v in sorted(tally.items(), key=lambda x: -x[1])))


def review(report):
    """A contact sheet: every matched face next to its name and Wikidata item, for a person to check before it ships."""
    cells = ''.join(
        f'<figure><img src="{html.escape(r["thumb"])}" loading=lazy><figcaption><b>{html.escape(r["name"])}</b><br>'
        + (f'<a href="https://www.wikidata.org/wiki/{r["wikidata"]}">{r["wikidata"]}</a> · ' if r.get('wikidata') else '') +   # a hand pick has none
        f'<a href="{html.escape(r["page"] or "")}">{html.escape(r["commons_file"])}</a><br><small>{html.escape(r["credit"])}</small>{'<br><b style=color:#b00>' + html.escape(r['status']) + '</b>' if r['status'] != 'matched' else ''}</figcaption></figure>'
        for r in report if r.get('thumb'))
    rest = ''.join(f'<li>{html.escape(r["name"])}: {html.escape(r["status"])}</li>' for r in report if not r.get('thumb'))
    open(os.path.join(OUT, 'gm_photos_review.html'), 'w').write(
        '<!doctype html><meta charset=utf-8><title>GM photos review</title><style>body{font:14px system-ui;margin:20px}'
        'main{display:grid;grid-template-columns:repeat(auto-fill,180px);gap:14px}img{width:180px;height:180px;'
        'object-fit:cover;object-position:50% 15%}figure{margin:0}small{color:#666}</style>'
        f'<h1>GM photos to check</h1><main>{cells}</main><h2>No photo</h2><ul>{rest}</ul>')


if __name__ == '__main__':
    main()
