"""The visual pass for NBA Coaching Savant: screenshot every section of the page at desktop and
phone width, record console errors and horizontal overflow, and exercise the hovers, the picker and
the tree. Needs the page served locally (node tools/serve-vercel.mjs 4174 public) and Playwright's
Python package with Chromium.

    python3 tools/savant-bcoaching/shoot.py <out_dir> [coach slug] [season] [base url]
"""
import sys, os, json, re, ssl, urllib.request
from playwright.sync_api import sync_playwright

# The coach photos come from cdn.nba.com, which refuses headless Chromium's HTTP/2 (ERR_HTTP2_PROTOCOL_ERROR;
# a real Chrome is fine). The pass fetches them here and hands them to the page, so the screenshots show them.
try:
    import certifi
    CTX = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    CTX = ssl.create_default_context()
UA = {'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36'}
MEM = {}


def relay(route, request):
    u = request.url
    if u not in MEM:
        try:
            r = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=20, context=CTX)
            MEM[u] = (r.status, r.headers.get('Content-Type', 'image/png'), r.read())
        except urllib.error.HTTPError as e:
            MEM[u] = (e.code, 'text/plain', b'')
        except Exception:
            MEM[u] = (599, 'text/plain', b'')
    st, ct, body = MEM[u]
    route.fulfill(status=st, content_type=ct, body=body)

OUT = sys.argv[1]
COACH = sys.argv[2] if len(sys.argv) > 2 else 'spoeler99c'
SEASON = sys.argv[3] if len(sys.argv) > 3 else '2024-25'
BASE = sys.argv[4] if len(sys.argv) > 4 else 'http://localhost:4174/basketball-coaching-savant.html'
os.makedirs(OUT, exist_ok=True)


def run(pw, width, tag):
    b = pw.chromium.launch()
    ctx = b.new_context(viewport={'width': width, 'height': 900}, device_scale_factor=1)
    p = ctx.new_page()
    errs = []
    p.route(re.compile(r'https://(cdn\.nba\.com|www\.basketball-reference\.com)/.*'), relay)
    p.on('pageerror', lambda e: errs.append('pageerror ' + str(e)))
    # a failed resource is reported by its URL (the console line never says which); the local server has no
    # API functions, so the NBA Savant player page's /api/ calls are expected to fail here
    p.on('console', lambda m: errs.append('console ' + m.text) if m.type == 'error' and not m.text.startswith('Failed to load resource') else None)
    p.on('response', lambda r: errs.append(f'{r.status} {r.url}') if r.status >= 400 and '/api/' not in r.url else None)
    report = {'tag': tag, 'width': width}

    def overflow():
        return p.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth')

    def shoot_sections(prefix):
        names = []
        for i, pl in enumerate(p.query_selector_all('.id, .controls, .hero, .five, .panels > .col, #coach > .col, #home .col, #leadview > .col, .treestage')):
            if not pl.is_visible():
                continue
            h = pl.query_selector('h2.col-h, .id-name')
            name = (h.inner_text() if h else f'plate{i}').strip().lower()
            name = ''.join(c if c.isalnum() else '-' for c in name)[:40].strip('-') or f'plate{i}'
            pl.scroll_into_view_if_needed(); p.wait_for_timeout(200)
            box = pl.bounding_box()
            if not box or box['height'] < 10:
                continue
            try:
                pl.screenshot(path=f'{OUT}/{prefix}-{i:02d}-{name}.png')
                names.append((name, round(box['height'])))
            except Exception as e:
                names.append((name, 'FAILED ' + str(e)[:60]))
        return names

    hov = {}

    def hover_check(sel, label, pos=None):
        el = p.query_selector(sel)
        if not el:
            hov[label] = 'no element'; return
        el.evaluate('e => e.scrollIntoView({block: "center"})'); p.wait_for_timeout(250)
        bb = el.bounding_box()
        if not bb:
            hov[label] = 'no box'; return
        x = bb['x'] + (pos['x'] if pos else bb['width'] / 2); y = bb['y'] + (pos['y'] if pos else bb['height'] / 2)
        p.mouse.move(x, y); p.wait_for_timeout(120); p.mouse.move(x + 1, y); p.wait_for_timeout(300)
        tip = p.query_selector('#tip')
        vis = tip.is_visible() if tip else False
        txt = (tip.inner_text() if vis else '')[:140].replace('\n', ' | ')
        hov[label] = txt if vis else 'NO TOOLTIP'
        if vis:
            tb = tip.bounding_box(); eb = el.bounding_box()
            hov[label + '_box'] = {'tip': {k: round(v) for k, v in tb.items()}, 'el': {k: round(v) for k, v in eb.items()}}
            y0 = max(0, min(tb['y'], eb['y']) - 20); x0 = max(0, min(tb['x'], eb['x']) - 20)
            p.screenshot(path=f'{OUT}/{tag}-hover-{label}.png', clip={'x': x0, 'y': y0, 'width': max(50, min(width - x0, 900)), 'height': max(50, min(900 - y0, 360))})
        p.mouse.move(2, 2); p.wait_for_timeout(300)

    # home
    p.goto(BASE, wait_until='load'); p.wait_for_selector('.five .fc', timeout=20000); p.wait_for_timeout(600)
    report['home_overflow'] = overflow()
    report['home_faces'] = p.evaluate("[document.querySelectorAll('.face').length, document.querySelectorAll('.face img').length, [...document.querySelectorAll('.face img')].filter(i => i.complete && i.naturalWidth > 0).length, document.querySelectorAll('.face.crop').length]")
    p.screenshot(path=f'{OUT}/{tag}-home.png', full_page=True)
    report['home_sections'] = shoot_sections(f'{tag}-home')
    hover_check('.brow', 'board-row')
    report['board'] = p.evaluate("[document.querySelectorAll('.fc').length, document.querySelectorAll('.brow').length, document.querySelectorAll('.brow.un').length]")
    p.select_option('#pickstat', 'tempo_ctl'); p.wait_for_timeout(300); p.click('[data-span="now"]'); p.wait_for_timeout(300); p.click('[data-flip="1"]'); p.wait_for_timeout(300)
    report['board_address'] = p.evaluate('location.hash')
    p.goto(f'{BASE}#leaders', wait_until='load'); p.wait_for_selector('#leadgrid .lrow', timeout=20000); p.wait_for_timeout(600)
    report['leaders_overflow'] = overflow(); report['leaders_scroll'] = p.evaluate('scrollY')
    p.screenshot(path=f'{OUT}/{tag}-leaders.png', full_page=True)

    # coach, career view, tab by tab
    def tab(k, ready):
        p.click(f'[data-ctab="{k}"]'); p.wait_for_selector(ready, timeout=20000); p.wait_for_timeout(1200)
        report['tab_overflow'][k] = overflow()
        report['tab_height'][k] = p.evaluate('document.body.scrollHeight')
        p.screenshot(path=f'{OUT}/{tag}-coach-{k}.png', full_page=True)
        report['coach_sections'][k] = shoot_sections(f'{tag}-coach-{k}')

    report.update(tab_overflow={}, tab_height={}, coach_sections={})
    p.goto(f'{BASE}#c={COACH}', wait_until='load'); p.wait_for_selector('.panels .row', timeout=20000)
    tab('overview', '.panels .row')
    hover_check('.headwrap', 'photo')
    report['card_face'] = p.evaluate("document.querySelector('.headwrap .face')?.className")
    hover_check('.panels .row', 'card-row')
    hover_check('#coach svg g.hit[data-pick]', 'career-column')
    p.click('.panels .row .rl'); p.wait_for_timeout(200)
    report['explainer_pinned'] = bool(p.query_selector('.panels .expl'))
    p.click('.panels .row .statbtn'); p.wait_for_timeout(400)
    report['statchart_open'] = bool(p.query_selector('.statchart svg'))
    if p.query_selector('.statchart'): p.screenshot(path=f'{OUT}/{tag}-statchart.png', clip={'x': 0, 'y': max(0, p.query_selector('.statchart').bounding_box()['y'] - 60), 'width': width, 'height': 320})
    tab('system', '.panels .row')
    hover_check('.zones tbody tr', 'shot-zone'); hover_check('.sm3 line.hit', 'system-dot'); hover_check('#fpbody > span', 'fingerprint')
    tab('rotation', '#rotmap')
    hover_check('#rotmap', 'rotation-cell', {'x': 60, 'y': 30})
    hover_check('#gchart g.hit', 'offscript-game')
    hover_check('#quadbody circle.hit', 'unit-dot')
    hover_check('.tile', 'tile')
    tab('game', '.panels .row')
    hover_check('#coach .srl', 'split-bar')
    tab('players', '.panels .row'); tab('tree', '#treeEmbed .leaf'); tab('all', '.panels .row')
    report['every_number'] = len(p.query_selector_all('.panels .row'))
    report['hovers'] = hov
    # compare: add a second coach through the search box
    if page.locator('#idMore').is_visible():       # on a phone the card's extras open on request
        page.click('#idMore')
    p.click('#cmpAdd'); p.fill('#q', 'popovich'); p.wait_for_timeout(400); p.keyboard.press('Enter'); p.wait_for_timeout(1500)
    report['compare_rows'] = len(p.query_selector_all('.row.nochart .cbar'))
    p.screenshot(path=f'{OUT}/{tag}-compare.png', full_page=False)
    cx = p.query_selector('.cmp-x')
    if cx: cx.click(); p.wait_for_timeout(600)
    report['player_links'] = len(p.query_selector_all('a.pl')); report['coach_links'] = len(p.query_selector_all('a.cl'))

    # season view
    p.goto(f'{BASE}#c={COACH}&season={SEASON}', wait_until='load'); p.wait_for_selector('.panels .row', timeout=20000); p.wait_for_timeout(1500)
    report['season_overflow'] = overflow()
    report['season_card_rows'] = len(p.query_selector_all('.panels .row'))
    report['season_title'] = (p.query_selector('#selxBtn').inner_text() if p.query_selector('#selxBtn') else '')
    report['season_face'] = p.evaluate("[document.querySelector('.headwrap .face')?.className, document.querySelector('.headwrap img')?.src || document.querySelector('.headwrap .face')?.style.backgroundImage]")
    p.screenshot(path=f'{OUT}/{tag}-season-full.png', full_page=True)
    report['season_sections'] = shoot_sections(f'{tag}-season')
    p.click('#selxBtn'); p.wait_for_timeout(200); p.click('.selx-opt[data-s="career"]'); p.wait_for_timeout(800)
    report['back_to_career'] = (p.query_selector('#selxBtn').inner_text() if p.query_selector('#selxBtn') else '')

    # tree
    p.goto(f'{BASE}#tree', wait_until='load'); p.wait_for_timeout(2500)
    report['tree_overflow'] = overflow()
    report['tree_nodes'] = len(p.query_selector_all('#treestage .leaf'))
    p.screenshot(path=f'{OUT}/{tag}-tree.png')
    p.fill('#treestage .tfind', 'popovich'); p.wait_for_timeout(600)
    p.screenshot(path=f'{OUT}/{tag}-tree-popovich.png')
    hover_check('#treestage .leaf', 'tree-node')
    p.click('#treestage .zast'); p.wait_for_timeout(2500)
    report['tree_nodes_with_assistants'] = len(p.query_selector_all('#treestage .leaf'))
    report['tree_faces'] = p.evaluate("[document.querySelectorAll('#treestage .leaf image[href]').length, document.querySelectorAll('#treestage .leaf image[data-src]').length]")
    # the matching NBA Savant player page, for the side-by-side
    sav = BASE.replace('basketball-coaching-savant.html', 'basketball-savant.html') + '?p=203999'
    p.goto(sav, wait_until='load'); p.wait_for_timeout(2500)
    p.screenshot(path=f'{OUT}/{tag}-savant-player.png', clip={'x': 0, 'y': 0, 'width': width, 'height': 1600})
    p.goto(f'{BASE}#c={COACH}', wait_until='load'); p.wait_for_timeout(2000)
    p.screenshot(path=f'{OUT}/{tag}-coach-top.png', clip={'x': 0, 'y': 0, 'width': width, 'height': 1600})
    report['errors'] = errs[:20]
    b.close()
    return report


with sync_playwright() as pw:
    reps = [run(pw, 1280, 'desk'), run(pw, 390, 'phone')]
json.dump(reps, open(f'{OUT}/report.json', 'w'), indent=1)
for r in reps:
    print('====', r['tag'], 'overflow home/coach/season/tree:', r['home_overflow'], r['tab_overflow'], r['season_overflow'], r['tree_overflow'], '| leaders', r['leaders_overflow'], r['leaders_scroll'], '| heights', r['tab_height'], '| board', r['board'], r['board_address'])
    print('  errors:', r['errors'] or 'none')
    print('  hovers:', {k: v for k, v in r['hovers'].items() if not k.endswith('_box')})
    print('  explainer pinned:', r['explainer_pinned'], '| statchart:', r.get('statchart_open'), '| every number:', r.get('every_number'), '| compare bars:', r.get('compare_rows'), '| links player/coach:', r['player_links'], r['coach_links'], '| season rows:', r['season_card_rows'], r['season_title'], '| back:', r['back_to_career'])
    print('  tree nodes:', r['tree_nodes'], '-> with assistants', r['tree_nodes_with_assistants'], '| tree faces loaded/pending:', r.get('tree_faces'))
    print('  faces home [all, photos, loaded, crops]:', r.get('home_faces'), '| card:', r.get('card_face'), '| season card:', r.get('season_face'))
    print('  sections:', r['coach_sections'])
