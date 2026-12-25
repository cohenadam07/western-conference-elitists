#!/usr/bin/env python3
"""UFC Savant's sources (Dec 10 2026): cards and, when ufcstats says no, fights from ESPN; a stop at any bot check;
the freshness alarm. Offline.

    python3 pipeline/ufc/test_source.py        (the UFC refresh runs it before it fetches anything)

The rule these hold: WCE never answers or gets around a site's bot check, and never presents itself as a browser.
"""
import ast, glob, gzip, json, os, sys, tempfile, unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import espn       # noqa: E402
import espn_fights  # noqa: E402
import freshness  # noqa: E402
import headshots  # noqa: E402
import rankings   # noqa: E402
import build      # noqa: E402
import rounds     # noqa: E402
import scrape     # noqa: E402

NOW = datetime(2026, 12, 10, 17, 0, tzinfo=timezone.utc)
CORE = espn.CORE


def fake_espn(events, athletes):
    """A fetch that answers from dicts, the way sports.core.api.espn.com shapes its replies."""
    pages = {f'{CORE}/events': {'items': [{'$ref': f'{CORE}/events/{e["id"]}?lang=en'} for e in events]}}
    for e in events:
        pages[f'{CORE}/events/{e["id"]}'] = e
    for aid, a in athletes.items():
        pages[f'https://sports.core.api.espn.com/v2/sports/mma/athletes/{aid}'] = a
    calls = []

    def fetch(url):
        calls.append(url)
        return pages[url.replace('http://', 'https://').split('?')[0]]
    fetch.calls = calls
    return fetch


def bout(cid, n, wc, a, b):
    ref = lambda x: {'$ref': f'http://sports.core.api.espn.com/v2/sports/mma/athletes/{x}?lang=en'}
    return {'id': cid, 'matchNumber': n, 'type': {'text': wc},
            'venue': {'address': {'city': 'Las Vegas', 'state': 'NV'}},
            'competitors': [{'id': a, 'order': 1, 'athlete': ref(a)}, {'id': b, 'order': 2, 'athlete': ref(b)}]}


EVENTS = [
    {'id': '1', 'name': 'UFC Fight Night: Past vs. Card', 'date': '2026-12-05T15:00Z', 'competitions': [bout('11', 1, 'Middleweight', 'a1', 'a2')]},
    {'id': '2', 'name': 'UFC 335: Oliveira vs. Lopes', 'date': '2026-12-12T22:00Z',
     'competitions': [bout('22', 2, 'Heavyweight', 'a3', 'a4'), bout('21', 1, 'Lightweight', 'a5', 'a6')]},
]
ATHLETES = {'a1': {'id': 'a1', 'fullName': 'Israel Adesanya'}, 'a2': {'id': 'a2', 'fullName': 'Roman Kopylov'},
            'a3': {'id': 'a3', 'fullName': 'Alex Pereira'}, 'a4': {'id': 'a4', 'fullName': 'Sergei Pavlovich'},
            'a5': {'id': 'a5', 'fullName': 'Charles Oliveira'}, 'a6': {'id': 'a6', 'fullName': 'Bruno Silva'}}
NAMES = {'alex pereira': ['e5549c82bfb5582d'], 'charles oliveira': ['07225ba28ae309b6'],
         'bruno silva': ['aaaa000000000001', 'aaaa000000000002']}       # two fighters by that name on file


class Cards(unittest.TestCase):
    def test_a_future_card_when_espn_lists_one(self):
        cs, last = espn.cards(now=NOW, fetch=fake_espn(EVENTS, ATHLETES), names=NAMES)
        self.assertGreaterEqual(len(cs), 1)
        self.assertTrue(all(c['date'] >= '2026-12-10' for c in cs))
        self.assertEqual(cs[0]['name'], 'UFC 335: Oliveira vs. Lopes')
        self.assertEqual(cs[0]['location'], 'Las Vegas, NV')
        self.assertEqual(last, {'id': 'espn:1', 'name': 'UFC Fight Night: Past vs. Card', 'date': '2026-12-05'})

    def test_main_event_first_and_names_resolved_only_when_unique(self):
        cs, _ = espn.cards(now=NOW, fetch=fake_espn(EVENTS, ATHLETES), names=NAMES)
        main, co = cs[0]['bouts']
        self.assertEqual(main['wc'], 'Lightweight')
        self.assertEqual([f['name'] for f in main['f']], ['Charles Oliveira', 'Bruno Silva'])
        self.assertEqual(main['f'][0]['id'], '07225ba28ae309b6')
        self.assertIsNone(main['f'][1]['id'])                       # two Bruno Silvas: no guess
        self.assertEqual(co['f'][0]['id'], 'e5549c82bfb5582d')
        self.assertIsNone(co['f'][1]['id'])                         # not on file: listed by name only

    def test_no_future_card_listed_means_none(self):
        cs, last = espn.cards(now=NOW, fetch=fake_espn(EVENTS[:1], ATHLETES), names=NAMES)
        self.assertEqual(cs, [])
        self.assertEqual(last['date'], '2026-12-05')

    def test_a_failed_read_keeps_the_last_good_list_marked_stale(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'upcoming.json')
            good = espn.write_upcoming(p, got=espn.cards(now=NOW, fetch=fake_espn(EVENTS, ATHLETES), names=NAMES), now=NOW)
            self.assertFalse(good['stale'])
            kept = espn.write_upcoming(p, error='source blocked: HTTP 403', now=NOW + timedelta(days=2))
            self.assertTrue(kept['stale'])
            self.assertEqual(kept['cards'], good['cards'])
            self.assertEqual(kept['confirmed'], good['confirmed'])
            self.assertEqual(kept['reason'], 'source blocked: HTTP 403')

    def test_an_empty_listing_is_not_a_good_read(self):
        with self.assertRaises(espn.EmptyRead):
            espn.cards(now=NOW, fetch=fake_espn([], ATHLETES), names=NAMES)

    def test_no_next_card_while_the_last_list_had_some_keeps_it(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'upcoming.json')
            future = (datetime.now(timezone.utc) + timedelta(days=3)).strftime('%Y-%m-%d')
            json.dump({'cards': [{'id': 'espn:2', 'name': 'UFC 335', 'date': future, 'bouts': []}], 'confirmed': '2026-12-08T13:00Z'}, open(p, 'w'))
            with mock.patch.object(espn, 'cards', return_value=([], {'id': 'espn:1', 'name': 'x', 'date': '2026-12-05'})):
                espn.main(['cards', '--out', p])
            out = json.load(open(p))
            self.assertTrue(out['stale'])
            self.assertEqual(len(out['cards']), 1)
            self.assertIn('no next card', out['reason'])

    def test_a_missing_or_unreadable_fighter_is_tba_not_a_stale_list(self):
        ev = dict(EVENTS[1], competitions=[bout('21', 1, 'Lightweight', 'a5', 'gone')])
        del ev['competitions'][0]['competitors'][1]['athlete']                 # ESPN's TBA: no athlete yet
        ev2 = dict(EVENTS[1], id='3', date='2026-12-19T22:00Z', name='UFC Fight Night: X vs. Y',
                   competitions=[bout('31', 1, 'Flyweight', 'a3', 'broken')])
        base = fake_espn([EVENTS[0], ev, ev2], ATHLETES)

        def fetch(url):
            if 'athletes/broken' in url:
                raise RuntimeError('HTTP 500')
            return base(url)
        cs, _ = espn.cards(now=NOW, fetch=fetch, names=NAMES)
        self.assertEqual([f['name'] for f in cs[0]['bouts'][0]['f']], ['Charles Oliveira', 'TBA'])
        self.assertEqual([f['name'] for f in cs[1]['bouts'][0]['f']], ['Alex Pereira', 'TBA'])

    def test_a_block_on_a_fighter_still_stops(self):
        def fetch(url):
            if '/athletes/' in url:
                raise espn.SourceBlocked('HTTP 403')
            return fake_espn(EVENTS, ATHLETES)(url)
        with self.assertRaises(espn.SourceBlocked):
            espn.cards(now=NOW, fetch=fetch, names=NAMES)

    def test_only_ufc_cards_that_will_happen_and_have_bouts(self):
        extra = [dict(EVENTS[1], id='4', name="Dana White's Contender Series 2027: Week 1"),
                 dict(EVENTS[1], id='5', name='UFC Fight Night: Off vs. Card', status={'type': {'name': 'STATUS_CANCELED', 'state': 'post'}}),
                 dict(EVENTS[1], id='6', name='UFC Fight Night: Empty vs. Card', competitions=[])]
        cs, last = espn.cards(now=NOW, fetch=fake_espn(EVENTS + extra, ATHLETES), names=NAMES)
        self.assertEqual([c['id'] for c in cs], ['espn:2'])
        self.assertEqual(last['id'], 'espn:1')

    def test_status_decides_past_and_next(self):
        live = dict(EVENTS[1], id='7', date='2026-12-10T01:00Z', status={'type': {'name': 'STATUS_IN_PROGRESS', 'state': 'in'}})
        cs, last = espn.cards(now=NOW, fetch=fake_espn([EVENTS[0], live], ATHLETES), names=NAMES)
        self.assertEqual(cs[0]['id'], 'espn:7')                               # under way: still the next card
        self.assertEqual(last['id'], 'espn:1')

    def test_a_placeholder_pair_listed_again_is_one_bout(self):
        ev = dict(EVENTS[1], competitions=[bout('21', 1, 'Lightweight', 'a5', 'a6'), bout('22', 2, 'Lightweight', 'a5', 'a6'),
                                           bout('23', 3, 'Lightweight', 'a6', 'a5')])
        cs, _ = espn.cards(now=NOW, fetch=fake_espn([EVENTS[0], ev], ATHLETES), names=NAMES)
        self.assertEqual([b['id'] for b in cs[0]['bouts']], ['espn:21'])

    def test_the_accents_and_punctuation_do_not_matter(self):
        self.assertEqual(espn.norm('Jiří Procházka'), espn.norm('Jiri Prochazka'))
        self.assertEqual(espn.norm("Ma'Ra-Kai"), espn.norm('Ma Ra Kai'))


class Response:
    def __init__(self, status, text, kind='text/html'):
        self.status_code, self.text, self.headers = status, text, {'content-type': kind}

    def json(self):
        return json.loads(self.text)


CHALLENGE = '<html><title>Checking your browser…</title><script>var nonce="9f2c",target=new Array(4+1)</script>'


def no_post(*a, **k):
    raise AssertionError(f'a POST was made: {a}')


A = 'https://sports.core.api.espn.com/v2/sports/mma'
L = f'{A}/leagues/ufc'


def stat_doc(ss, ssa, td=0, tda=0, kd=0, ctrl=0, head=None):
    head = ss if head is None else head
    st = {'knockDowns': kd, 'sigStrikesLanded': ss, 'sigStrikesAttempted': ssa, 'totalStrikesLanded': ss + 5,
          'totalStrikesAttempted': ssa + 5, 'takedownsLanded': td, 'takedownsAttempted': tda, 'submissions': 0,
          'reversals': 0, 'timeInControl': ctrl, 'sigDistanceHeadStrikesLanded': head, 'sigDistanceHeadStrikesAttempted': ssa,
          'sigClinchBodyStrikesLanded': ss - head, 'sigClinchBodyStrikesAttempted': 0}
    return {'splits': {'categories': [{'stats': [{'name': k, 'value': v} for k, v in st.items()]}]}}


def espn_card(eid='9', date='2026-12-05T15:00Z', bouts=None, state='post'):
    """A finished ESPN card: bouts = [(cid, n, a, b, winner a?/'draw', method, desc, target, types, periods)]"""
    pages, comps = {}, []
    for cid, n, a, b, win, method, desc, target, types, periods in bouts:
        base = f'{L}/events/{eid}/competitions/{cid}'
        cs = []
        for order, aid in ((1, a), (2, b)):
            w = None if win == 'draw' else (win == order)
            cs.append({'id': aid, 'order': order, 'winner': w, 'athlete': {'$ref': f'{A}/athletes/{aid}?lang=en'},
                       'statistics': {'$ref': f'{base}/competitors/{aid}/statistics?lang=en'}})
            pages[f'{base}/competitors/{aid}/statistics'] = stat_doc(30 + order, 60)
        pages[f'{base}/status'] = {'type': {'state': state, 'name': 'STATUS_FINAL' if state == 'post' else 'STATUS_SCHEDULED'},
                                   'period': 3 if 'Decision' in method else 2, 'clock': 300 if 'Decision' in method else 74,
                                   'result': {'displayName': method, 'description': desc,
                                              'target': {'description': target} if target else None}}
        pages[f'{base}/officials'] = {'items': [{'firstName': 'Eric', 'lastName': 'Mcmahon', 'position': {'name': 'Referee'}},
                                                {'firstName': 'Sal', 'lastName': "D'Amato", 'position': {'name': 'Judge'}}]}
        comps.append({'id': cid, 'matchNumber': n, 'type': {'text': 'Middleweight'}, 'types': [{'text': t} for t in types],
                      'format': {'regulation': {'periods': periods, 'clock': 300}},
                      'venue': {'address': {'city': 'Riyadh', 'country': 'Saudi Arabia'}},
                      'status': {'$ref': f'{base}/status?lang=en'}, 'officials': {'$ref': f'{base}/officials?lang=en'},
                      'competitors': cs})
    ev = {'id': eid, 'name': 'UFC Fight Night: Adesanya vs Kopylov', 'date': date, 'competitions': comps,
          'status': {'type': {'state': state}}}
    return ev, pages


ATH = {'r1': {'id': 'r1', 'fullName': 'Israel Adesanya', 'dateOfBirth': '1989-07-22T07:00Z', 'records': {'$ref': f'{A}/athletes/r1/records'}},
       'r2': {'id': 'r2', 'fullName': 'Roman Kopylov', 'dateOfBirth': '1991-01-16T07:00Z', 'records': {'$ref': f'{A}/athletes/r2/records'}},
       'r3': {'id': 'r3', 'fullName': 'Matthieu Letho Duclos', 'dateOfBirth': '1995-04-04T07:00Z', 'records': {'$ref': f'{A}/athletes/r3/records'}},
       'r4': {'id': 'r4', 'fullName': 'Mehemmedeli Osmanli', 'dateOfBirth': '2004-08-05T07:00Z', 'records': {'$ref': f'{A}/athletes/r4/records'}},
       'r5': {'id': 'r5', 'fullName': 'Akbar Abdullaev', 'dateOfBirth': '1997-09-21T07:00Z', 'height': 69.0, 'reach': 70.0,
              'weight': 155.0, 'stance': {'text': '--'}, 'nickname': 'Bek', 'records': {'$ref': f'{A}/athletes/r5/records'}},
       'r6': {'id': 'r6', 'fullName': 'Bruno Silva', 'dateOfBirth': '1990-03-16T07:00Z', 'records': {'$ref': f'{A}/athletes/r6/records'}},
       'r7': {'id': 'r7', 'fullName': 'Bruno Silva', 'dateOfBirth': '1999-01-01T07:00Z', 'records': {'$ref': f'{A}/athletes/r7/records'}}}
FIGHTERS = {'adesanya': {'id': 'adesanya', 'name': 'Israel Adesanya', 'dob': '1989-07-22', 'rec': [24, 6, 0, 0]},
            'kopylov': {'id': 'kopylov', 'name': 'Roman Kopylov', 'dob': '1991-01-16', 'rec': [16, 5, 0, 1]},
            'duclos': {'id': 'duclos', 'name': 'Matthieu Duclos', 'dob': '1995-04-04', 'rec': [11, 3, 0, 0]},
            'osmanli': {'id': 'osmanli', 'name': 'Mahammadali Osmanli', 'dob': '2004-08-05', 'rec': [12, 3, 0, 0]},
            'silva89': {'id': 'silva89', 'name': 'Bruno Silva', 'dob': '1989-07-13', 'rec': [23, 11, 0, 2]},
            'silva90': {'id': 'silva90', 'name': 'Bruno Silva', 'dob': '1990-03-16', 'rec': [14, 5, 0, 0]}}
HEADS = {'adesanya': 'r1', 'duclos': 'r3', 'silva89': 'r6', 'silva90': 'r6'}   # the two Silvas share one id: unusable


def espn_fetch(events, extra=None):
    pages = {f'{L}/events': {'items': [{'$ref': f'{L}/events/{e["id"]}?lang=en'} for e in events]}}
    for e in events:
        pages[f'{L}/events/{e["id"]}'] = e
    for aid, a in ATH.items():
        pages[f'{A}/athletes/{aid}'] = a
        pages[f'{A}/athletes/{aid}/records'] = {'items': [{'name': 'overall', 'summary': {'r1': '24-7-0', 'r2': '17-5-0'}.get(aid, '14-1-0')}]}
    pages.update(extra or {})

    def fetch(url):
        return pages[url.replace('http://', 'https://').split('?')[0]]
    return fetch


DEC5 = [('c1', 1, 'r1', 'r2', 2, 'Decision - Unanimous', None, None, [], 5),
        ('c2', 2, 'r3', 'r4', 1, 'KO/TKO', 'Punches', 'Head', [], 3),
        ('c3', 3, 'r5', 'r6', 2, 'Submission', 'Triangle Choke', 'Head', [], 3)]


class FightsFromESPN(unittest.TestCase):
    def card(self, bouts=DEC5, fighters=FIGHTERS, **kw):
        ev, pages = espn_card(bouts=bouts, **kw)
        return espn_fights.card(ev, espn_fetch([ev], pages), espn_fights.Bridge(fighters, HEADS, refs={'Eric McMahon', None}))

    def test_a_card_comes_whole_with_its_source(self):
        ev, fights, new, recs = self.card()
        self.assertEqual(ev['src'], 'espn')
        self.assertEqual(ev['location'], 'Riyadh, Saudi Arabia')
        self.assertEqual(len(fights), 3)
        f = fights['espn:c1']
        self.assertEqual([x['id'] for x in f['f']], ['adesanya', 'kopylov'])
        self.assertEqual([x['res'] for x in f['f']], ['L', 'W'])
        self.assertEqual((f['method'], f['round'], f['time']), ('Decision - Unanimous', 3, 300))
        self.assertEqual(f['fmt'], '5 Rnd (5-5-5-5-5)')                       # a five-round fight is read as five
        self.assertEqual(f['ref'], 'Eric McMahon')                            # as ufcstats spells him
        self.assertEqual((f['src'], f['stats']), ('espn', True))
        self.assertEqual(f['f'][0]['ss'], 31)
        self.assertEqual(f['f'][0]['head'] + f['f'][0]['body'], 31)

    def test_what_espn_lacks_is_not_tracked_never_zero(self):
        _, fights, _, _ = self.card()
        for f in fights.values():
            self.assertIsNone(f['bonus'])
            for x in f['f']:
                self.assertIsNone(x['rounds'])
        self.assertIsNone(fights['espn:c1']['detail'])                      # judges' scores: not tracked
        self.assertEqual(fights['espn:c2']['detail'], 'Punches to Head')       # no position
        self.assertEqual(fights['espn:c3']['detail'], 'Triangle Choke')

    def test_title_and_scheduled_rounds(self):
        bouts = [('c1', 1, 'r1', 'r2', 1, 'KO/TKO', 'Punch', 'Head', ['UFC Interim Middleweight Title'], 5)]
        _, fights, _, _ = self.card(bouts=bouts)
        f = fights['espn:c1']
        self.assertTrue(f['title'])
        self.assertEqual(f['wc'], 'UFC Interim Middleweight Title')           # as ufcstats writes a title bout
        self.assertEqual(f['fmt'], '5 Rnd (5-5-5-5-5)')

    def test_a_draw(self):
        bouts = [('c1', 1, 'r1', 'r2', 'draw', 'Draw', None, None, [], 3)]
        _, fights, _, _ = self.card(bouts=bouts)
        self.assertEqual([x['res'] for x in fights['espn:c1']['f']], ['D', 'D'])

    def test_who_a_fighter_is(self):
        ev, fights, new, recs = self.card()
        ids = {x['name']: x['id'] for f in fights.values() for x in f['f']}
        self.assertEqual(ids['Israel Adesanya'], 'adesanya')                  # headshots' ESPN id, same name
        self.assertEqual(ids['Matthieu Duclos'], 'duclos')                    # headshots' id, same birth date, respelled
        self.assertEqual(ids['Mahammadali Osmanli'], 'osmanli')               # same birth date and a name part
        self.assertEqual(ids['Bruno Silva'], 'silva90')                       # two namesakes: the birth date settles it
        self.assertEqual(ids['Akbar Abdullaev'], 'espn:r5')                   # nobody on file: a debutant
        d = new['espn:r5']
        self.assertEqual((d['rec'], d['ht'], d['reach'], d['stance'], d['dob'], d['src']),
                         ([14, 1, 0, None], 69, 70, None, '1997-09-21', 'espn'))   # no-contests and "--": not tracked
        self.assertEqual(d['fights'], ['espn:c3'])
        self.assertEqual(d['rec_src'], 'espn')                                # the page marks the record "(ESPN)"
        self.assertEqual(recs['adesanya'], [24, 7, 0])

    def test_an_unsettled_name_holds_the_card(self):
        bouts = [('c1', 1, 'r7', 'r2', 1, 'KO/TKO', 'Punch', 'Head', [], 3)]
        fighters = dict(FIGHTERS, silva99={'id': 'silva99', 'name': 'Bruno Silva', 'dob': None})
        with self.assertRaises(espn_fights.Unsettled):
            self.card(bouts=bouts, fighters=fighters)                           # born 1999: one Silva with no birth date

    def test_a_namesake_with_another_birth_date_is_someone_else(self):
        bouts = [('c1', 1, 'r7', 'r2', 1, 'KO/TKO', 'Punch', 'Head', [], 3)]
        _, fights, new, _ = self.card(bouts=bouts)
        self.assertEqual(fights['espn:c1']['f'][0]['id'], 'espn:r7')

    def test_a_bout_not_final_holds_the_whole_card(self):
        with self.assertRaises(espn_fights.Unsettled):
            self.card(state='in')

    def test_missing_cards_skips_what_is_on_file_and_lists_what_it_held(self):
        ev, pages = espn_card(bouts=DEC5)
        old, opages = espn_card(eid='8', date='2026-11-21T15:00Z', bouts=[('c9', 1, 'r1', 'r2', 1, 'KO/TKO', 'Punch', 'Head', [], 3)])
        on_file = {'u1': {'id': 'u1', 'date': '2026-11-21', 'f': [{'id': 'adesanya', 'name': 'Israel Adesanya'},
                                                                  {'id': 'kopylov', 'name': 'Roman Kopylov'}]}}
        added, held = espn_fights.missing_cards({}, on_file, FIGHTERS, HEADS, now=NOW, fetch=espn_fetch([ev, old], {**pages, **opages}))
        self.assertEqual([a[0]['id'] for a in added], ['espn:9'])
        self.assertEqual(held, [])

    def test_apply_and_then_ufcstats_takes_the_card_back_whole(self):
        events, fights, fighters = {}, {}, json.loads(json.dumps(FIGHTERS))
        n = espn_fights.apply((events, fights, fighters), [self.card()])
        self.assertEqual(n, 3)
        self.assertEqual(fighters['adesanya']['rec'], [24, 7, 0, 0])            # ESPN's W-L-D, ufcstats' no-contests
        self.assertEqual(fighters['kopylov']['rec'], [17, 5, 0, 1])
        self.assertEqual(fighters['adesanya']['rec_src'], 'espn')
        self.assertIn('espn:r5', fighters)
        fights['u9'] = {'id': 'u9', 'date': '2026-12-05', 'f': [{'id': 'adesanya', 'name': 'Israel Adesanya'},
                                                                {'id': 'kopylov', 'name': 'Roman Kopylov'}]}
        gone = espn_fights.replaced_by_ufcstats((events, fights, fighters))
        self.assertEqual(gone, 3)                                              # every ESPN fight of that card, not one
        self.assertEqual(list(fights), ['u9'])
        self.assertEqual(events, {})
        self.assertNotIn('espn:r5', fighters)                                  # an ESPN-only fighter with no fight left

    # ---- the review's findings (Dec 10) ----
    def test_the_second_bruno_silva_is_not_duplicated(self):
        ATH['r8'] = {'id': 'r8', 'fullName': 'Bruno Silva', 'dateOfBirth': '1989-07-13T07:00Z', 'records': {'$ref': f'{A}/athletes/r8/records'}}
        try:
            bouts = [('c1', 1, 'r8', 'r2', 1, 'KO/TKO', 'Punch', 'Head', [], 3)]
            _, fights, new, _ = self.card(bouts=bouts)
            self.assertEqual(fights['espn:c1']['f'][0]['id'], 'silva89')        # the shared id r6 proves nothing
            self.assertEqual(new, {})
        finally:
            del ATH['r8']

    def test_a_draw_that_went_the_distance_is_a_decision(self):
        bouts = [('c1', 1, 'r1', 'r2', 'draw', 'Draw', None, None, [], 3)]
        ev, pages = espn_card(bouts=bouts)
        base = f'{L}/events/9/competitions/c1'
        early = espn_fights.card(ev, espn_fetch([ev], pages), espn_fights.Bridge(FIGHTERS, HEADS))[1]['espn:c1']
        self.assertEqual(early['method'], 'Draw')                              # stopped early: a technical draw
        pages[f'{base}/status'].update(period=3, clock=300)
        f = espn_fights.card(ev, espn_fetch([ev], pages), espn_fights.Bridge(FIGHTERS, HEADS))[1]['espn:c1']
        self.assertEqual((f['method'], [x['res'] for x in f['f']]), ('Decision - Draw', ['D', 'D']))

    def test_a_called_off_bout_is_skipped_not_held(self):
        bouts = DEC5 + [('c4', 4, 'r6', 'r2', 1, 'KO/TKO', 'Punch', 'Head', [], 3)]
        ev, pages = espn_card(bouts=bouts)
        pages[f'{L}/events/9/competitions/c4/status'] = {'type': {'state': 'post', 'name': 'STATUS_CANCELED'}}
        _, fights, _, _ = espn_fights.card(ev, espn_fetch([ev], pages), espn_fights.Bridge(FIGHTERS, HEADS))
        self.assertEqual(sorted(fights), ['espn:c1', 'espn:c2', 'espn:c3'])

    def test_a_called_off_copy_above_the_real_bout_does_not_hide_it(self):
        bouts = [DEC5[0], ('c4', 2, 'r3', 'r4', 1, 'KO/TKO', 'Punches', 'Head', [], 3), DEC5[2],
                 ('c5', 5, 'r3', 'r4', 1, 'KO/TKO', 'Punches', 'Head', [], 3)]       # booked twice: c4 called off
        ev, pages = espn_card(bouts=bouts)
        pages[f'{L}/events/9/competitions/c4/status'] = {'type': {'state': 'post', 'name': 'STATUS_CANCELED'}}
        _, fights, _, _ = espn_fights.card(ev, espn_fetch([ev], pages), espn_fights.Bridge(FIGHTERS, HEADS))
        self.assertEqual(sorted(fights), ['espn:c1', 'espn:c3', 'espn:c5'])

    def test_a_breakdown_that_does_not_add_up_holds_the_card(self):
        ev, pages = espn_card(bouts=DEC5)
        doc = pages[f'{L}/events/9/competitions/c2/competitors/r3/statistics']
        doc['splits']['categories'][0]['stats'] = [x for x in doc['splits']['categories'][0]['stats'] if not x['name'].startswith('sigDistance')]
        with self.assertRaises(espn_fights.Unsettled):
            espn_fights.card(ev, espn_fetch([ev], pages), espn_fights.Bridge(FIGHTERS, HEADS))

    def test_a_card_on_file_costs_no_athlete_read(self):
        old, opages = espn_card(eid='8', date='2026-11-21T15:00Z', bouts=[('c9', 1, 'r3', 'r1', 1, 'KO/TKO', 'Punch', 'Head', [], 3)])
        on_file = {'u1': {'id': 'u1', 'date': '2026-11-22', 'f': [{'id': 'duclos', 'name': 'Matthieu Duclos'},
                                                                  {'id': 'adesanya', 'name': 'Israel Adesanya'}]}}
        inner = espn_fetch([old], opages)

        def fetch(url):
            if '/athletes/' in url:
                raise AssertionError('an athlete page was read for a card already on file')
            return inner(url)
        self.assertEqual(espn_fights.missing_cards({}, on_file, FIGHTERS, HEADS, now=NOW, fetch=fetch), ([], []))

    def test_one_card_that_will_not_read_holds_only_itself(self):
        ev, pages = espn_card(bouts=DEC5)
        bad, bpages = espn_card(eid='7', date='2026-11-28T15:00Z', bouts=[('c8', 1, 'r98', 'r99', 1, 'KO/TKO', 'Punch', 'Head', [], 3)])
        added, held = espn_fights.missing_cards({}, {}, FIGHTERS, HEADS, now=NOW, fetch=espn_fetch([ev, bad], {**pages, **bpages}))
        self.assertEqual([a[0]['id'] for a in added], ['espn:9'])
        self.assertEqual(len(held), 1)
        self.assertIn('could not be read', held[0])

    def test_one_card_under_two_espn_ids_is_added_once(self):
        ev, pages = espn_card(bouts=DEC5)
        twin, tpages = espn_card(eid='10', bouts=DEC5)
        added, held = espn_fights.missing_cards({}, {}, FIGHTERS, HEADS, now=NOW, fetch=espn_fetch([ev, twin], {**pages, **tpages}))
        self.assertEqual(len(added), 1)

    def test_an_espn_block_on_the_fights_read_is_recorded(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {'UFC_SOURCE_STATUS': os.path.join(d, 's.json')}), \
             mock.patch.object(scrape, 'load', return_value={}), \
             mock.patch.object(espn_fights, 'missing_cards', side_effect=espn.SourceBlocked('ESPN: HTTP 403')):
            scrape.from_espn()
            st = json.load(open(os.path.join(d, 's.json')))
        self.assertEqual(st['sources'][-1]['source'], 'ESPN (fights)')

    def test_a_blocked_refresh_takes_the_fights_from_espn(self):
        with mock.patch.object(scrape, 'store', side_effect=scrape.SourceBlocked('a bot check')), \
             mock.patch.object(scrape, 'blocked'), mock.patch.object(scrape, 'upcoming'), mock.patch.object(scrape, 'fill_rounds') as fr, \
             mock.patch.object(scrape, 'from_espn') as fe, mock.patch.object(sys, 'argv', ['scrape.py']):
            scrape.main()
        fe.assert_called_once()
        fr.assert_called_once()                                                # and then their rounds

    def test_a_readable_ufcstats_never_asks_espn_for_fights(self):
        with mock.patch.object(scrape, 'store'), mock.patch.object(scrape, 'upcoming'), mock.patch.object(scrape, 'fill_rounds'), \
             mock.patch.object(scrape, 'from_espn') as fe, mock.patch.object(sys, 'argv', ['scrape.py']):
            scrape.main()
        fe.assert_not_called()


def csv_row(fighter, rnd, ss, ssa, ctrl='0:00', event='UFC Fight Night: Adesanya vs. Kopylov', bout='Israel Adesanya vs. Roman Kopylov'):
    """A row of the copy's ufc_fight_stats.csv: every strike a head strike from distance."""
    return {'EVENT': event, 'BOUT': bout, 'ROUND': f'Round {rnd}', 'FIGHTER': fighter, 'KD': '0', 'SIG.STR.': f'{ss} of {ssa}',
            'SIG.STR. %': '50%', 'TOTAL STR.': f'{ss} of {ssa}', 'TD': '0 of 0', 'TD %': '---', 'SUB.ATT': '0', 'REV.': '0',
            'CTRL': ctrl, 'HEAD': f'{ss} of {ssa}', 'BODY': '0 of 0', 'LEG': '0 of 0', 'DISTANCE': f'{ss} of {ssa}',
            'CLINCH': '0 of 0', 'GROUND': '0 of 0'}


def total(name, ss, ssa, ctrl=0):
    z = {k: 0 for k in rounds.STAT}
    return dict(z, id=name, name=name, rounds=None, ss=ss, ssa=ssa, ts=ss, tsa=ssa, head=ss, heada=ssa, dist=ss, dista=ssa, ctrl=ctrl)


class Rounds(unittest.TestCase):
    """Round-by-round lines for ESPN's fights: from the totals in round 1, else from the GitHub copy if they add up."""
    EVENTS_CSV = [{'EVENT': 'UFC Fight Night: Adesanya vs. Kopylov', 'DATE': 'December 05, 2026'}]

    def fights(self, rnd=2, a='Israel Adesanya', b='Roman Kopylov'):
        return {'espn:c1': dict(id='espn:c1', src='espn', stats=True, date='2026-12-05', round=rnd,
                                f=[total(a, 30, 60, ctrl=65), total(b, 12, 40)])}

    def rows(self, **kw):
        return [csv_row('Israel Adesanya', 1, 10, 20, '1:05', **kw), csv_row('Israel Adesanya', 2, 20, 40, **kw),
                csv_row('Roman Kopylov', 1, 4, 15, **kw), csv_row('Roman Kopylov', 2, 8, 25, **kw)]

    def fill(self, fights, rows, events=None):
        return rounds.fill(fights, read=lambda n: rows if n == 'ufc_fight_stats.csv' else (events or self.EVENTS_CSV))

    def refused(self, fights, rows, events=None):
        res = self.fill(fights, rows, events)
        self.assertEqual((res['mirror'], len(res['left'])), (0, 1))
        f = fights['espn:c1']
        self.assertTrue(all(x['rounds'] is None for x in f['f']))              # still not tracked: never zero, never half
        self.assertNotIn('rsrc', f)
        return res['left'][0][1]

    def test_rounds_that_add_up_are_taken_and_say_where_from(self):
        fights = self.fights()
        res = self.fill(fights, self.rows())
        f = fights['espn:c1']
        self.assertEqual((res['mirror'], res['left'], f['rsrc'], f['src']), (1, [], 'mirror', 'espn'))
        self.assertEqual([[r['ss'] for r in x['rounds']] for x in f['f']], [[10, 20], [4, 8]])
        self.assertEqual(f['f'][0]['rounds'][0]['ctrl'], 65)
        self.assertEqual(set(f['f'][0]['rounds'][0]), {'r', *rounds.STAT})     # the store's own fields, no others
        self.assertEqual(f['f'][0]['ss'], 30)                                  # the totals are still ESPN's

    def test_the_corners_the_other_way_round(self):
        fights = self.fights(a='Roman Kopylov', b='Israel Adesanya')
        fights['espn:c1']['f'] = [total('Roman Kopylov', 12, 40), total('Israel Adesanya', 30, 60, ctrl=65)]
        self.fill(fights, self.rows())
        self.assertEqual([r['ss'] for r in fights['espn:c1']['f'][0]['rounds']], [4, 8])

    def test_one_strike_off_refuses_the_whole_fight(self):
        rows = self.rows()
        rows[3] = csv_row('Roman Kopylov', 2, 9, 25)
        self.assertIn('does not add up', self.refused(self.fights(), rows))

    def test_a_round_missing_or_extra_is_refused(self):
        self.assertIn('ended in round 2', self.refused(self.fights(), [r for r in self.rows() if r['ROUND'] != 'Round 2']))
        self.assertIn('ended in round 3', self.refused(self.fights(rnd=3), self.rows()))

    def test_an_unreadable_cell_is_refused_not_zero(self):
        rows = self.rows()
        rows[2]['TD'] = '---'
        self.assertIn('td', self.refused(self.fights(), rows))

    def test_a_rematch_on_another_date_is_not_this_fight(self):
        old = [{'EVENT': 'UFC Fight Night: Adesanya vs. Kopylov', 'DATE': 'March 07, 2026'}]
        self.assertEqual(self.refused(self.fights(), self.rows(), old), 'not in the copy yet')

    def test_one_respelled_name_is_the_same_bout_two_are_not(self):
        for bout, ours, same in ((('Mathieu Letho Duclos', 'Mahammadali Osmanli'), ('Matthieu Duclos', 'Mahammadali Osmanli'), True),
                                 (('Mathieu Letho Duclos', 'Mehemmedeli Osmanli'), ('Matthieu Duclos', 'Mahammadali Osmanli'), False),
                                 (('Someone Else', 'Mahammadali Osmanli'), ('Matthieu Duclos', 'Mahammadali Osmanli'), False)):
            f = {'f': [{'name': n} for n in ours]}
            self.assertEqual(rounds.same_bout(f, {'names': list(bout)}), list(bout) if same else None)

    def test_a_first_round_finish_is_its_total_and_fetches_nothing(self):
        fights = self.fights(rnd=1)

        def never(name):
            raise AssertionError('the copy was read')
        res = rounds.fill(fights, read=never)
        f = fights['espn:c1']
        self.assertEqual((res['total'], f['rsrc']), (1, 'total'))
        self.assertEqual([(len(x['rounds']), x['rounds'][0]['ss']) for x in f['f']], [(1, 30), (1, 12)])

    def test_ufcstats_fights_and_filled_ones_are_left_alone(self):
        fights = self.fights()
        self.fill(fights, self.rows())
        fights['u1'] = {'id': 'u1', 'stats': True, 'date': '2026-11-21', 'round': 2, 'f': [{'rounds': []}, {'rounds': []}]}
        self.assertEqual(rounds.missing(fights), [])

    def test_a_copy_that_will_not_read_never_stops_the_refresh(self):
        for err, key in ((RuntimeError('HTTP 500'), 'error'), (espn.SourceBlocked('HTTP 403'), 'blocked')):
            fights = self.fights()

            def read(name, err=err):
                raise err
            res = rounds.fill(fights, read=read)
            self.assertTrue(res[key])
            self.assertIsNone(fights['espn:c1']['f'][0]['rounds'])

    def test_the_refresh_saves_them_and_the_amber_light_counts_them(self):
        fights, saved = self.fights(rnd=1), {}
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {'UFC_SOURCE_STATUS': os.path.join(d, 's.json')}), \
             mock.patch.object(scrape, 'load', return_value=fights), mock.patch.object(scrape, 'save', side_effect=lambda n, r: saved.update({n: r})):
            scrape.blocked('a bot check')
            scrape.note_status(note='Fights from ESPN: 1 new.')
            scrape.fill_rounds()
            st = json.load(open(os.path.join(d, 's.json')))
        self.assertEqual(saved['fights']['espn:c1']['rsrc'], 'total')
        self.assertEqual(st['rounds_left'], 0)
        self.assertTrue(st['note'].startswith('Fights from ESPN: 1 new. Rounds: 1 fight(s) filled in'))

    def test_the_copy_is_read_from_github_under_our_own_name(self):
        self.assertTrue(rounds.MIRROR.startswith('https://raw.githubusercontent.com/'))
        with mock.patch('requests.get', return_value=Response(200, 'EVENT,DATE\nUFC 1,"November 12, 1993"\n', 'text/plain')) as g:
            self.assertEqual(rounds.get_csv('ufc_event_details.csv'), [{'EVENT': 'UFC 1', 'DATE': 'November 12, 1993'}])
        self.assertEqual(g.call_args.kwargs['headers']['User-Agent'], espn.UA)
        with mock.patch('requests.get', return_value=Response(403, '')):
            with self.assertRaises(espn.SourceBlocked):
                rounds.get_csv('ufc_event_details.csv')


class NeverAnswerABotCheck(unittest.TestCase):
    def test_ufcstats_challenge_stops_without_a_post(self):
        with mock.patch('requests.Session.get', return_value=Response(200, CHALLENGE)), \
             mock.patch('requests.Session.post', side_effect=no_post), mock.patch('requests.post', side_effect=no_post):
            with self.assertRaises(scrape.SourceBlocked):
                scrape.Session().get('http://ufcstats.com/statistics/events/completed?page=all')

    def test_a_403_stops_too(self):
        with mock.patch('requests.Session.get', return_value=Response(403, 'Access Denied')):
            with self.assertRaises(scrape.SourceBlocked):
                scrape.Session().get('http://ufcstats.com/event-details/x')

    def test_espn_block_or_html_stops(self):
        for r in (Response(403, '<HTML>Access Denied</HTML>'), Response(200, CHALLENGE), Response(429, '')):
            with mock.patch('requests.get', return_value=r), mock.patch('requests.post', side_effect=no_post):
                with self.assertRaises(espn.SourceBlocked):
                    espn.get_json(f'{CORE}/events')

    def test_a_block_stops_the_whole_map(self):
        seen = []

        def fn(k):
            seen.append(k)
            raise scrape.SourceBlocked('bot check')
        with mock.patch.object(scrape, 'WORKERS', 1):
            with self.assertRaises(scrape.SourceBlocked):
                scrape.pmap(fn, [str(i) for i in range(50)], 'events')
        self.assertLess(len(seen), 50)

    def test_a_blocked_run_writes_the_status_and_still_reads_the_cards(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {'UFC_SOURCE_STATUS': os.path.join(d, 's.json')}), \
             mock.patch.object(scrape, 'event_list', side_effect=scrape.SourceBlocked('http://ufcstats.com/...: HTTP 200, a bot check')), \
             mock.patch.object(scrape, 'load', return_value={}), mock.patch.object(sys, 'argv', ['scrape.py']), \
             mock.patch('espn.main') as cards, mock.patch.object(espn_fights, 'missing_cards', return_value=([], [])) as fights:
            scrape.main()
            fights.assert_called_once()                                        # and the fights it missed, from ESPN
            st = json.load(open(os.path.join(d, 's.json')))
            self.assertTrue(st['blocked'])
            self.assertEqual(st['sources'][0]['source'], 'ufcstats.com')
            self.assertIn('bot check', st['sources'][0]['reason'])
            self.assertEqual((st['espn_fights'], st['note']), (0, 'Fights from ESPN: 0 new.'))   # for the amber light
            cards.assert_called_once_with(['cards'])

    def test_a_block_while_fights_are_read_saves_neither_half(self):
        saved = []
        with mock.patch.object(scrape, 'load', return_value={}), mock.patch.object(scrape, 'save', side_effect=lambda n, r: saved.append(n)), \
             mock.patch.object(scrape, 'event_list', return_value=[{'id': 'e1', 'name': 'UFC', 'date': '2026-12-05', 'location': ''}]), \
             mock.patch.object(scrape, 'event_page', return_value={'id': 'e1', 'name': 'UFC', 'date': '2026-12-05', 'location': '', 'fights': ['f1'], 'bouts': []}), \
             mock.patch.object(scrape, 'fight_page', side_effect=scrape.SourceBlocked('HTTP 429')):
            with self.assertRaises(scrape.SourceBlocked):
                scrape.store(mock.Mock(full=False, recent=3, refighters=False))
        self.assertEqual(saved, [])

    def test_a_card_whose_fights_never_came_in_is_asked_again(self):
        asked = []
        store = {'events': {'e0': {'id': 'e0', 'date': '2026-11-21', 'fights': ['f0', 'f9']}}, 'fights': {'f0': {'id': 'f0', 'stats': True, 'f': []}}, 'fighters': {}}
        with mock.patch.object(scrape, 'load', side_effect=lambda n: store[n]), mock.patch.object(scrape, 'save'), \
             mock.patch.object(scrape, 'event_list', return_value=[]), \
             mock.patch.object(scrape, 'pmap', side_effect=lambda fn, keys, label: asked.append((label, list(keys))) or {}):
            scrape.store(mock.Mock(full=False, recent=3, refighters=False))
        self.assertIn(('fights', ['f9']), asked)

    def test_every_refusal_is_recorded(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {'UFC_SOURCE_STATUS': os.path.join(d, 's.json')}):
            scrape.blocked('a bot check')
            scrape.blocked('HTTP 403', source='ESPN search (headshots)')
            st = json.load(open(os.path.join(d, 's.json')))
        self.assertEqual([x['source'] for x in st['sources']], ['ufcstats.com', 'ESPN search (headshots)'])

    def test_no_code_path_posts_or_solves(self):
        """No POST, no proof-of-work hashing, no challenge endpoint, in any UFC source file."""
        for f in sorted(glob.glob(os.path.join(HERE, '*.py'))):
            if os.path.basename(f).startswith('test_'):
                continue
            tree = ast.parse(open(f).read())
            for node in ast.walk(tree):
                if isinstance(node, ast.Attribute):
                    self.assertNotIn(node.attr, ('post', 'solve'), f'{os.path.basename(f)}:{node.lineno}')
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    mods = [a.name for a in node.names] + [getattr(node, 'module', None) or '']
                    self.assertNotIn('hashlib', mods, os.path.basename(f))
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    self.assertNotIn('/__c', node.value, f'{os.path.basename(f)}:{node.lineno}')
                    self.assertNotIn('Mozilla', node.value, f'{os.path.basename(f)}:{node.lineno}: a browser\'s name')

    def test_we_say_who_we_are(self):
        for ua in (scrape.UA, espn.UA, headshots.S.headers['User-Agent']):
            self.assertIn('WCE', ua)
            for browser in ('Mozilla', 'Chrome', 'Safari', 'AppleWebKit', 'Gecko'):
                self.assertNotIn(browser, ua)
        with mock.patch('requests.get', return_value=Response(200, '{}', 'application/json')) as g, \
             mock.patch.object(espn, 'PAUSE', 0):
            espn.get_json(f'{CORE}/events')
            self.assertEqual(g.call_args.kwargs['headers']['User-Agent'], espn.UA)


class Headshots(unittest.TestCase):
    def run_with(self, response, have):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 'headshots.json')
            json.dump(have, open(path, 'w'))
            fighters = {f'p{i}': {'name': f'Fighter {i}'} for i in range(6)}
            with mock.patch.object(headshots, 'PATH', path), mock.patch.object(sys, 'argv', ['headshots.py']), \
                 mock.patch.object(headshots, 'load', side_effect=lambda n: fighters if n == 'fighters' else {}), \
                 mock.patch.object(headshots.S, 'get', return_value=response), mock.patch('requests.post', side_effect=no_post):
                headshots.main()
            return json.load(open(path))

    def test_a_refusal_stops_records_nothing_and_turns_the_light_amber(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {'UFC_SOURCE_STATUS': os.path.join(d, 's.json')}):
            got = self.run_with(Response(403, '<HTML>Access Denied</HTML>'), {'old': '123'})
            st = json.load(open(os.path.join(d, 's.json')))
        self.assertEqual(got, {'old': '123'})          # not six fighters marked "no headshot"
        self.assertEqual(st['sources'][0]['source'], 'ESPN search (headshots)')

    def test_a_server_error_is_asked_again_next_run(self):
        self.assertEqual(self.run_with(Response(500, ''), {}), {})


def wiki_table(section, rows, released='December 12, 2026'):
    """A division's table the way Wikipedia's "UFC rankings" page writes it: rows are (rank cell, name cell)."""
    out = [f'=== {section} ===', f'Rankings released on {released}, after [[UFC 335]].', '{| class="wikitable"', '! rowspan=2| Rank',
           '! width=3% rowspan=2| {{small|ISO}}', '! rowspan=2| Fighter', '|-', '! Result', '! Event', '|-']
    for rank, name in rows:
        out += [f'! {rank}', '| {{flagicon|USA}}', f'| {name}', '| align=center| 21–5', '| align=center| {{fluc|-1}}', '| [[UFC 332]]', '|-']
    return '\n'.join(out + ['|}', ''])


CHAMP = 'style="background:gold"|{{Tooltip|C|Champion}}'


class Rankings(unittest.TestCase):
    """The rank cells as the page wrote them on Dec 22 2026."""

    def test_a_champion_written_as_a_plain_c_is_the_champion(self):         # B290: Natalia Silva read as nobody
        lists = rankings.parse(wiki_table("Women's Flyweight", [
            ('style="background:gold" | C', '[[Natália Silva (fighter)|Natália Silva]]'), ('1', '[[Valentina Shevchenko]]')]))[1]
        self.assertEqual(lists['WFLW']['champion'], 'Natália Silva')
        lists = rankings.parse(wiki_table('Bantamweight', [(CHAMP, '[[Petr Yan]]'), ('{{Tooltip|IC|Interim}}', '[[A B]]')]))[1]
        self.assertEqual((lists['BW']['champion'], lists['BW']['interim']), ('Petr Yan', 'A B'))

    def test_a_champion_on_the_list_keeps_a_running_reign(self):            # B290, what a reader saw: "vacated"
        fight = {'id': 'f1', 'date': '2026-10-03', 'wc': "UFC Women's Flyweight Title", 'title': True,
                 'f': [{'id': 's', 'res': 'W'}, {'id': 'w', 'res': 'L'}]}
        with mock.patch.dict(build.FNAME, {'s': 'Natalia Silva', 'w': 'Wang Cong'}, clear=True):
            lists = rankings.parse(wiki_table("Women's Flyweight", [('style="background:gold" | C', '[[Natália Silva]]')]))[1]
            r = build.title_reigns({'f1': fight}, {'lists': lists}, '2026-12-12')['s'][0]
        self.assertEqual((r['how'], r['end'], r['days']), ('current', None, 70))

    def test_tied_fighters_share_a_rank_and_nobody_below_moves_up(self):    # B291
        lists = rankings.parse(wiki_table('Bantamweight', [
            (CHAMP, '[[Petr Yan]]'), ('11', '[[Marlon Vera]]'), ('12 (T)', '[[Deiveson Figueiredo]]'), ('12 (T)', '[[Marcus McGhee]]'),
            ('14', '[[Raoni Barcelos]]'), ('15', '[[Bryce Mitchell]]')]))[1]
        self.assertEqual(lists['BW']['ranked'], [[11, 'Marlon Vera'], [12, 'Deiveson Figueiredo'], [12, 'Marcus McGhee'],
                                                 [14, 'Raoni Barcelos'], [15, 'Bryce Mitchell']])
        out = {n: {'name': n, 'active': True, 'last': '2026-12-12', 'w': {'career': {'div': 'BW'}}}
               for n in ('Petr Yan', 'Marlon Vera', 'Deiveson Figueiredo', 'Marcus McGhee', 'Raoni Barcelos', 'Bryce Mitchell')}
        build.attach_rankings(out, {'lists': lists})
        self.assertEqual({n: e['rks']['BW'] for n, e in out.items()}, {'Petr Yan': 0, 'Marlon Vera': 11, 'Deiveson Figueiredo': 12,
                                                                       'Marcus McGhee': 12, 'Raoni Barcelos': 14, 'Bryce Mitchell': 15})

    def test_a_file_from_before_the_numbers_still_reads(self):
        out = {n: {'name': n, 'active': True, 'last': '2026-12-12', 'w': {'career': {'div': 'BW'}}} for n in ('A A', 'B B')}
        build.attach_rankings(out, {'lists': {'BW': {'champion': None, 'ranked': ['A A', 'B B']}}})
        self.assertEqual([e['rks']['BW'] for e in out.values()], [1, 2])

    def test_a_rank_cell_nobody_can_read_holds_that_division(self):
        was = {'lists': {'BW': {'champion': 'Petr Yan', 'interim': None, 'ranked': [[1, 'Merab Dvalishvili']]},
                         'LW': {'champion': 'Justin Gaethje', 'interim': None, 'ranked': []}}}
        _, lists, unread = rankings.parse(wiki_table('Bantamweight', [('Champ?', '[[Petr Yan]]'), ('1', '[[Someone Else]]')])
                                          + wiki_table('Flyweight', [(CHAMP, '[[Joshua Van]]')]))
        self.assertEqual(list(unread), ['BW'])
        rankings.hold(lists, unread, was)
        self.assertEqual(lists['BW'], was['lists']['BW'])
        self.assertEqual(lists['LW'], was['lists']['LW'])                   # not on the page this time: kept too
        self.assertEqual(lists['FLW']['champion'], 'Joshua Van')

    def test_a_vacant_title_has_no_champion(self):
        _, lists, unread = rankings.parse(wiki_table('Bantamweight', [(CHAMP, "colspan=2| ''Vacant''"), ('1', '[[Petr Yan]]')]))
        self.assertIsNone(lists['BW']['champion'])
        self.assertEqual(unread, {})


class Belts(unittest.TestCase):
    """Made-up fighters and dates."""
    LISTS = {'lists': {'WBW': {'champion': 'Z Z', 'interim': None, 'ranked': []}, 'LW': {'champion': 'C C', 'interim': None, 'ranked': []}}}

    def reigns(self, bouts, rankings=None, latest='2024-01-01'):
        fights = {f'f{i}': {'id': f'f{i}', 'date': d, 'wc': wc, 'title': True, 'f': [{'id': w, 'res': 'W'}, {'id': l, 'res': 'L'}]}
                  for i, (d, wc, w, l) in enumerate(bouts)}
        with mock.patch.dict(build.FNAME, {'a': 'A A', 'b': 'B B', 'c': 'C C', 'z': 'Z Z'}, clear=True):
            return build.title_reigns(fights, self.LISTS if rankings is None else rankings, latest)

    def test_a_belt_in_a_division_the_ufc_does_not_rank_is_not_running(self):      # B292: Dan Severn, champion for 30 years
        r = self.reigns([('1996-05-17', 'UFC Superfight Championship', 'a', 'b')])['a']
        self.assertEqual([(x['how'], x['end'], x['days']) for x in r], [('undated', 'unknown', None)])
        self.assertIsNone(build.belt_days(r, '2024-01-01'))

    def test_a_ranked_division_still_settles_against_the_list(self):
        r = self.reigns([('2023-01-01', 'UFC Lightweight Title', 'c', 'b')])['c'][0]
        self.assertEqual((r['how'], r['end'], r['days']), ('current', None, 365))
        r = self.reigns([('2023-01-01', 'UFC Lightweight Title', 'a', 'b')])['a'][0]
        self.assertEqual((r['how'], r['end'], r['days']), ('vacated', '2024-01-01', 365))

    def test_two_belts_at_once_count_each_day_once(self):                          # B292: Amanda Nunes, Daniel Cormier
        r = self.reigns([('2020-01-01', "UFC Women's Bantamweight Title", 'a', 'b'), ('2020-01-11', 'UFC Lightweight Title', 'a', 'b'),
                         ('2020-01-21', "UFC Women's Bantamweight Title", 'z', 'a'), ('2020-01-31', 'UFC Lightweight Title', 'c', 'a'),
                         ('2020-03-01', 'UFC Lightweight Title', 'a', 'c'), ('2020-03-11', 'UFC Lightweight Title', 'c', 'a'),
                         ('2020-05-01', "UFC Women's Featherweight Title", 'a', 'b')])['a']
        self.assertEqual(sorted(x['days'] for x in r if x['days'] is not None), [10, 20, 20])
        self.assertEqual(build.belt_days(r, '2024-01-01'), 40)                     # Jan 1-31 and Mar 1-11; the undated one left out

    def test_an_interim_belt_outlasts_its_own_defense(self):                       # B558: Barao, Arlovski
        r = self.reigns([('2020-01-01', 'UFC Interim Lightweight Title', 'c', 'b'), ('2020-02-01', 'UFC Interim Lightweight Title', 'c', 'a'),
                         ('2020-03-01', 'UFC Lightweight Title', 'c', 'z')])['c']
        self.assertEqual([(x['interim'], x['how'], x['end'], x['days'], x['defenses']) for x in r],
                         [(False, 'current', None, 1401, 0), (True, 'unified', '2020-03-01', 60, 1)] if not r[0]['interim'] else
                         [(True, 'unified', '2020-03-01', 60, 1), (False, 'current', None, 1401, 0)])

    def test_two_interim_belts_years_apart_are_two_reigns(self):                   # B558: Gaethje
        r = self.reigns([('2020-01-01', 'UFC Interim Lightweight Title', 'c', 'b'), ('2020-02-01', 'UFC Lightweight Title', 'z', 'c'),
                         ('2023-01-01', 'UFC Interim Lightweight Title', 'c', 'a'), ('2023-02-01', 'UFC Lightweight Title', 'c', 'z')])['c']
        self.assertEqual([(x['start'], x['how'], x['end'], x['defenses']) for x in r if x['interim']],
                         [('2020-01-01', 'lost', '2020-02-01', 0), ('2023-01-01', 'unified', '2023-02-01', 0)])

    def test_the_real_interim_reigns_with_a_defense(self):                         # B558, from the fight file itself
        ev, fi = build.load('events'), build.load('fights')
        for f in fi.values():
            if not f.get('date') and f['event'] in ev:
                f['date'] = ev[f['event']]['date']
        fi = {k: v for k, v in fi.items() if v.get('date') and len(v['f']) == 2 and all(x['id'] for x in v['f'])}
        build.set_card_order(ev, fi)
        r = build.title_reigns(fi, {'lists': {}}, max(f['date'] for f in fi.values()))
        got = lambda pid: [(x['start'], x['end'], x['how'], x['days'], x['defenses']) for x in r[pid] if x['interim']]  # noqa: E731
        self.assertEqual(got('9e8f6c728eb01124'), [('2020-05-09', '2020-10-24', 'lost', 168, 0), ('2026-01-24', '2026-06-14', 'unified', 141, 0)])
        self.assertEqual(got('2c99576fefe53c7c'), [('2012-07-21', '2014-02-01', 'unified', 560, 2)])      # Renan Barao
        self.assertEqual(got('3738e68d2261e60f'), [('2005-02-05', '2005-10-07', 'unified', 244, 1)])      # Andrei Arlovski
        # Tom Aspinall kept it Jul 27 2024 and was promoted in 2025 without a fight: the day is not in the fight record
        self.assertEqual(got('399afbabc02376b5'), [('2023-11-11', 'unknown', 'undated', None, 1)])


def ff(date='1998-01-01', secs=600, stats=True, res='W', kind='DEC', rounds=(), **kw):
    """One fighter's side of a made-up fight, as fighter_fight() writes it."""
    keys = ('ss ssa oss ossa kd okd td tda otd otda sub rev ctrl octrl head heada body bodya leg lega dist dista clinch clincha ground '
            'grounda ohead obody oleg odist oclinch oground').split()
    return {**{k: (0 if stats else None) for k in keys}, 'date': date, 'secs': secs, 'stats': stats, 'res': res, 'kind': kind, 'rnd': 1,
            'wc': 'Heavyweight', 'rounds': list(rounds), 'oelo': 1500, **kw}


class Rates(unittest.TestCase):
    def test_minutes_with_no_stats_are_not_minutes_of_nothing(self):               # B293: Andre Roberts 0.65 a minute, really 3.36
        m, d, *_ = build.aggregate([ff(secs=600, ss=30, oss=20, td=2), ff(secs=1200, stats=False, res='L', kind='KO')], {}, '1999-01-01')
        self.assertEqual((m['slpm'], m['sapm'], m['diff'], m['pace'], m['td15']), (3.0, 2.0, 1.0, 5.0, 3.0))
        self.assertEqual((m['min'], d['min'], d['smin']), (30.0, 30.0, 10.0))      # cage time still counts both
        self.assertEqual((m['koloss100'], m['finloss']), (0.0, 50.0))              # that loss's strikes were never counted
        self.assertEqual(build.MBY['slpm']['den'], 'smin')

    def test_control_and_round_two_are_judged_on_their_own_minutes(self):          # B296: Severn, 13 fights, 1 with control tracked
        rs = [(1, 300, 9, 9), (2, 120, 3, 3)]
        _, d, *_ = build.aggregate([ff(date='1997-01-01', secs=1800), ff(date='2000-09-22', secs=420, ctrl=60, rounds=rs)], {}, '2001-01-01')
        self.assertEqual((d['min'], d['ctrlmin'], d['r2min']), (37.0, 7.0, 2.0))
        for k in ('ctrl15', 'ctrldiff', 'ctrlabs15', 'r2out'):
            m = build.MBY[k]
            self.assertLess(d[m['den']], m['thr'], k)                              # flagged as a small sample
        self.assertEqual({m['den'] for m in build.METRICS} - set(build.DENOMS), set())

    def test_no_stats_at_all_is_no_rate_not_zero(self):
        m, *_ = build.aggregate([ff(stats=False)], {}, '1999-01-01')
        self.assertEqual([m[k] for k in ('slpm', 'sapm', 'diff', 'pace', 'kd15', 'td15', 'sub15', 'rev15')], [None] * 8)


class Record(unittest.TestCase):
    def test_a_no_contest_on_an_espn_card_is_in_the_record(self):                  # B294: Padilla and Hooper, Dec 12 2026
        fights = {'old': {}, 'new': {'src': 'espn'}}
        rows = [{'id': 'old', 'res': 'NC'}, {'id': 'new', 'res': 'NC'}]
        rec = lambda **bio: build.pro_record(bio, rows, fights)   # noqa: E731
        self.assertEqual(rec(rec=[18, 6, 1, 1], rec_src='espn'), [18, 6, 1, 2])    # ufcstats' count already has the old one
        self.assertEqual(rec(rec=[18, 6, 1, 2]), [18, 6, 1, 2])                    # ufcstats' own record: complete
        self.assertEqual(rec(rec=[8, 1, 0, None], rec_src='espn'), [8, 1, 0, None])
        self.assertIsNone(rec(rec=None))


class CardOrder(unittest.TestCase):
    def test_a_tournament_final_comes_last(self):                                  # B295: UFC 10, Don Frye. Ids in the wrong order on purpose
        def f(i, w, l):
            return {'id': i, 'event': 'e', 'date': '1996-07-12', 'method': 'KO/TKO', 'f': [{'id': w, 'res': 'W'}, {'id': l, 'res': 'L'}]}
        fights = {i: f(i, w, l) for i, w, l in [('a-final', 'coleman', 'frye'), ('b-semi', 'frye', 'johnston'), ('c-quarter', 'frye', 'hall')]}
        build.set_card_order({'e': {'fights': ['a-final', 'b-semi', 'c-quarter']}}, fights)      # a card lists its main event first
        self.assertEqual([x['id'] for x in sorted(fights.values(), key=build.fight_order)], ['c-quarter', 'b-semi', 'a-final'])
        build.run_elo(fights)
        frye = [next(x['elo'] for x in fights[i]['f'] if x['id'] == 'frye') for i in ('c-quarter', 'b-semi', 'a-final')]
        self.assertEqual(frye[0], 1500)
        self.assertLess(frye[1], frye[2])                                          # he reaches the final rated on both wins

    def test_nobody_on_file_fights_again_the_night_he_lost(self):
        events, fights = scrape.load('events'), scrape.load('fights')
        build.set_card_order(events, fights)
        out, again, nights = {}, [], set()
        for f in sorted((f for f in fights.values() if (f.get('date') or '9') < '2000'), key=build.fight_order):
            for x in f['f']:
                k = (f['event'], x['id'])
                if k in out:
                    nights.add(f['event'])
                    if out[k] == 'L':
                        again.append((f['date'], x['name']))
                out[k] = x['res']
        self.assertEqual(again, [])
        self.assertGreater(len(nights), 15)


class Freshness(unittest.TestCase):
    up = {'confirmed': '2026-12-10T13:00Z', 'espn_last_event': {'name': 'UFC Fight Night: Adesanya vs Kopylov', 'date': '2026-12-05'}}

    def test_a_card_five_days_old_not_on_file_is_red(self):
        ok, msg = freshness.judge('2026-11-21', self.up, NOW)
        self.assertFalse(ok)
        self.assertIn('Adesanya vs Kopylov', msg)

    def test_on_file_is_green(self):
        self.assertTrue(freshness.judge('2026-12-05', self.up, NOW)[0])
        self.assertTrue(freshness.judge('2026-12-06', self.up, NOW)[0])     # ufcstats' local date can be a day on

    def test_inside_four_days_is_green(self):
        self.assertTrue(freshness.judge('2026-11-21', self.up, datetime(2026, 12, 8, 12, tzinfo=timezone.utc))[0])

    def test_espn_not_read_for_eight_days_is_red(self):
        ok, msg = freshness.judge('2026-12-05', dict(self.up, confirmed='2026-12-01T13:00Z'), NOW)
        self.assertFalse(ok)
        self.assertIn('ESPN last read', msg)

    def test_utc_dates_get_a_day_of_slack(self):
        late = dict(self.up, espn_last_event={'name': 'UFC 335', 'date': '2026-12-13'})
        self.assertTrue(freshness.judge('2026-12-12', late, datetime(2026, 12, 18, tzinfo=timezone.utc))[0])

    def test_no_finished_card_listed_is_red(self):
        self.assertFalse(freshness.judge('2026-12-05', dict(self.up, espn_last_event=None), NOW)[0])

    def test_a_card_without_its_fights_does_not_count(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'fights.jsonl.gz')
            with gzip.open(p, 'wt') as fh:
                fh.write(json.dumps({'id': 'a', 'date': '2026-11-21', 'stats': True}) + '\n')
                fh.write(json.dumps({'id': 'b', 'date': '2026-12-05', 'stats': False}) + '\n')
            self.assertEqual(freshness.newest_on_file(p), '2026-11-21')

    def test_never_read_is_red(self):
        self.assertFalse(freshness.judge('2026-12-05', {'cards': []}, NOW)[0])

    def test_the_committed_files_parse(self):
        on_file = freshness.newest_on_file(os.path.join(HERE, 'raw', 'fights.jsonl.gz'))
        self.assertRegex(on_file, r'^\d{4}-\d\d-\d\d$')


if __name__ == '__main__':
    unittest.main(verbosity=1)
