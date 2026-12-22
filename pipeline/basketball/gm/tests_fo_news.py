"""tests_fo_news.py: GM hires and firings read from headlines (B459).

    python3 tests_fo_news.py"""
import datetime as dt
import unittest

import fo_news as F

HEADS = {'MIL': ['Jon Horst'], 'MIA': ['Pat Riley'], 'CHI': ['Bryson Graham'], 'DAL': ['Masai Ujiri'], 'TOR': ['Bobby Webster'], 'SAC': ['Scott Perry'],
         'DEN': ['Ben Tenzer', 'Jonathan Wallace'], 'UTA': ['Austin Ainge'], 'PHO': ['Brian Gregory'], 'NOP': ['Joe Dumars']}


def at(day, clock='22:49'):
    return dt.datetime.fromisoformat(f'{day}T{clock}:00+00:00')


class Leaves(unittest.TestCase):
    def test_the_day_horst_was_fired(self):
        for t in ('Bucks Fire General Manager Jon Horst', 'Bucks Firing General Manager Jon Horst', 'Milwaukee Bucks fire General Manager Jon Horst: report',
                  'Bucks reportedly firing longtime GM Jon Horst after suspension, Gary Trent Jr. salary cap circumvention scandal',
                  'Jon Horst fired as Bucks general manager', 'Bucks part ways with GM Jon Horst', 'Bucks GM Jon Horst steps down', 'Bucks GM Horst has been fired'):
            self.assertEqual(F.read(t, HEADS), {'team': 'MIL', 'person': 'Jon Horst', 'kind': 'leaves'}, t)

    def test_talk_of_it_is_not_it(self):
        for t in ("Will the Bucks fire Jon Horst? GM's job status in doubt after team found guilty of cap circumvention", 'Bucks Notes: Trent, Turner, Jenkins, Horst',
                  'Bucks considering firing GM Jon Horst', 'Bucks could fire Jon Horst', 'Heat president Pat Riley fired back at critics', 'Bucks fire coach, Jon Horst explains why',
                  'Bucks GM Jon Horst suspended through August 2027', 'Bucks fire assistant GM', 'Raptors fire Jon Horst'):
            self.assertIsNone(F.read(t, HEADS), t)

    def test_only_the_man_in_charge_can_leave(self):
        self.assertIsNone(F.read('Bucks Fire General Manager Jon Horst', {'MIL': ['Someone Else']}))


class Starts(unittest.TestCase):
    def test_hires(self):
        for t, team, who in (('Bucks Hire Milt Newton As General Manager', 'MIL', 'Milt Newton'), ('Bucks Name Milt Newton Interim GM', 'MIL', 'Milt Newton'),
                             ('Bucks hiring Tim Van Horn as president of basketball operations', 'MIL', 'Tim Van Horn'),
                             ('Bucks To Hire Milt Newton As Head Of Basketball Operations', 'MIL', 'Milt Newton'), ("Kings promote B.J. Armstrong to general manager", 'SAC', 'B.J. Armstrong')):
            self.assertEqual(F.read(t, HEADS), {'team': team, 'person': who, 'kind': 'starts'}, t)

    def test_not_a_new_head(self):
        for t in ('Bucks Hire Milt Newton As Assistant General Manager', 'Bucks hire Doc Rivers as head coach', 'Bucks Interview Milt Newton For GM Job', 'Bucks name three candidates for GM',
                  'Bulls Name Bryson Graham General Manager', 'Bucks Hire Bulls Executive Milt Newton As GM', 'Bucks sign Milt Newton to two-way deal'):
            self.assertIsNone(F.read(t, HEADS), t)


class TwoOutlets(unittest.TestCase):
    def items(self, *rows):
        return [{'outlet': o, 'title': t, 'url': f'https://x/{o}', 'at': a} for o, t, a in rows]

    def test_one_waits_two_count_and_nothing_counts_twice(self):
        found = []
        one = self.items(('Hoops Rumors', 'Bucks Fire General Manager Jon Horst', at('2026-12-22')))
        self.assertEqual(F.add(found, one, HEADS), 1)
        self.assertEqual(F.counted(found), [])
        self.assertEqual(F.add(found, one, HEADS), 0)                     # the same feed two hours later
        self.assertEqual(F.add(found, self.items(('ESPN', 'Bucks firing GM Jon Horst', at('2026-12-23', '02:00'))), HEADS), 1)
        self.assertEqual([(f['person'], f['date']) for f in F.counted(found)], [('Jon Horst', '2026-12-22')])      # 9 PM ET is still the 22nd
        self.assertEqual(F.counted(found, '2026-12-21'), [])

    def test_a_feed(self):
        xml = '<rss><channel><title>x</title><item><title><![CDATA[Bucks Fire General Manager Jon Horst]]></title><link>https://a/b</link><pubDate>Tue, 22 Dec 2026 22:49:00 +0000</pubDate></item></channel></rss>'
        got = F.parse('ESPN', xml)
        self.assertEqual((got[0]['title'], got[0]['url'], got[0]['at']), ('Bucks Fire General Manager Jon Horst', 'https://a/b', at('2026-12-22')))

    def test_the_file(self):
        for f in F.load():
            self.assertIn(f['kind'], ('leaves', 'starts'))
            self.assertIn(f['team'], F.TEAMS)
            self.assertTrue(all(q['url'].startswith('https://') and q['title'] for q in f['reports']))
        horst = [f for f in F.counted(F.load()) if f['person'] == 'Jon Horst']
        self.assertEqual([(f['team'], f['kind'], f['date']) for f in horst], [('MIL', 'leaves', '2026-12-22')])


if __name__ == '__main__':
    unittest.main()
