"""
tests_exec_links.py — the front-office jobs read from sources (exec_links.json) and how credit.py adds them to the tree.

    python3 tests_exec_links.py      # after credit.py; a few seconds
"""
import collections, copy, json, os, unittest

import credit as C
import facts

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'out')
LINKS = json.load(open(os.path.join(HERE, 'exec_links.json')))['links']
TEN = json.load(open(os.path.join(OUT, 'gm_tenures.json')))
TREE = json.load(open(os.path.join(OUT, 'gm_tree.json')))
FEED = collections.defaultdict(list)
for x in json.load(open(os.path.join(OUT, 'espn_tx.json'))):
    FEED[x['date']].append(x['text'])


def months(a, b):
    """Every month surely inside a span: a year-only start counts from that December, a year-only end stops at that January."""
    y0, m0 = int(a[:4]), int(a[5:7] or 12)
    y1, m1 = int(b[:4]), int(b[5:7] or 1)
    return {(y, m) for y in range(y0, y1 + 1) for m in range(1, 13) if (y0, m0) <= (y, m) <= (y1, m1)}


def faults(x):
    """What is wrong with one link: worked out here from the tenures by months, not by the day arithmetic that clipped it."""
    out = []
    boss = [t for t in TEN if t['person'] == x['senior'] and t['team'] == x['team'] and t['credited']]
    held = set().union(*[months(t['start'], t['end'] or C.TODAY) for t in boss]) if boss else set()
    span = months(x['from'], x['to'])
    if not span or not span <= held:
        out.append('the boss was not in charge for all of it')
    if x['junior'] == x['senior']:
        out.append('a link to himself')
    if not x['source'].startswith('https://') or not x['says'] or not x['title']:
        out.append('no source, words or title')
    who = x['junior'].replace(' Jr.', '')
    for t in TEN:
        if t['person'] == who and t['team'] == x['team'] and t['credited'] and (not x.get('junior_id') or t['person_id'] == x['junior_id']):
            if len(months(t['start'], t['end'] or C.TODAY) & span) > 1:      # the month of a handover is in both
                out.append('he was in charge there himself')
    return out


class Links(unittest.TestCase):
    def test_each_link(self):
        self.assertGreater(len(LINKS), 90)
        for x in LINKS:
            self.assertEqual(faults(x), [], x)
        keys = [(x['junior'], x['senior'], x['team'], x['from']) for x in LINKS]
        self.assertEqual(len(keys), len(set(keys)))

    def test_a_bad_link_is_caught(self):
        good = next(x for x in LINKS if x['junior'] == 'Trajan Langdon' and x['senior'] == 'Sean Marks')
        for change in ({'from': '2014-01-01'}, {'to': '2027'}, {'senior': 'Trajan Langdon'}, {'source': ''}, {'team': 'BOS'}):
            self.assertTrue(faults({**copy.deepcopy(good), **change}), change)

    def test_no_cycles_by_date(self):
        """On any day a link begins, nobody is his own boss's boss."""
        for day in {x['from'] for x in LINKS}:
            up = collections.defaultdict(set)
            for x in LINKS:
                if x['from'][:4] <= day[:4] <= x['to'][:4]:
                    up[x['junior']].add(x['senior'])
            for n in list(up):
                seen, todo = set(), set(up[n])
                while todo:
                    b = todo.pop()
                    self.assertNotEqual(b, n, day)
                    if b not in seen:
                        seen.add(b)
                        todo |= up.get(b, set())

    def test_dated_starts_are_in_the_feed(self):
        """A link resting on ESPN's transactions alone starts on a day whose line names him, or on the day his boss took over."""
        n = 0
        for x in LINKS:
            if 'espn.com' in x['source'] and not any(t['person'] == x['senior'] and t['team'] == x['team'] and t['start'] == x['from'] for t in TEN):
                self.assertTrue(any(x['junior'].split()[-1] in s for s in FEED[x['from']]), x)
                n += 1
        self.assertGreaterEqual(n, 15)

    def test_by_hand(self):
        """Five read on the page and set against who ran the team then."""
        have = {(x['junior'], x['senior'], x['team'], x['from'], x['to']) for x in LINKS}
        for x in [('Sam Presti', 'R.C. Buford', 'SAS', '2002', '2007-06-06'),             # Wikipedia: 2002 to his Seattle hire
                  ('Trajan Langdon', 'Sean Marks', 'BRK', '2016-03-08', '2019-05-18'),    # "named the assistant general manager" to May 2019
                  ('Jon Horst', 'John Hammond', 'MIL', '2008-04', '2017-04-12'),          # April 2008 to June 2017; Hammond left first
                  ('Mitch Kupchak', 'Jerry West', 'LAL', '1986', '2000-08-06'),           # "under GM ... Jerry West"
                  ('Flip Saunders', 'Kevin McHale', 'MIN', '1995-05-11', '1995-12-17')]:  # "working under ... Kevin McHale", then coach
            self.assertIn(x, have)

    def test_in_the_tree_once(self):
        """The real loader: every link and every facts.UNDER row is in the tree; adding them again adds nothing."""
        pairs = {(e['junior'], e['senior'], e['team']) for e in TREE}
        for x in LINKS:
            self.assertIn((x['junior'], x['senior'], x['team']), pairs)
        for u in facts.UNDER:
            self.assertIn((u['person'], u['under'], u['team']), pairs)
        self.assertEqual(C.read_links(TREE), [])
        old = [e for e in TREE if 'to' not in e]
        self.assertEqual(len(old) + len(C.read_links(old)), len(TREE))


if __name__ == '__main__':
    unittest.main()
