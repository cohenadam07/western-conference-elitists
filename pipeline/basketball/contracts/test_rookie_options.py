"""B410: a rookie-scale option the team turned down is not salary.
    python3 test_rookie_options.py
The declined men, their ids and option figures are Hoops Rumors' tracker's (read Dec 22, 2026) and the notes are
Basketball-Reference's, as listed Dec 21, 2026. Rows marked "made up" are."""
import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import deals  # noqa: E402
import gm_path  # noqa: E402
import rookie_options as R  # noqa: E402

try:
    gm_path.out()
    HAVE_GM = True
except SystemExit:
    HAVE_GM = False

URL = R.TRACKERS['2027-28']
DECLINED = [('salauti01', 'Tidjane Salaun', 'Tidjane Salaün', 'CHA', 10445632), ('holmeda01', 'DaRon Holmes', 'DaRon Holmes', 'DEN', 5547137),
            ('willico04', 'Cody Williams', 'Cody Williams', 'MIN', 7669890), ('johnsaj01', 'AJ Johnson', 'AJ Johnson', 'NOP', 5493393),
            ('dadiepa01', 'Pacome Dadiet', 'Pacôme Dadiet', 'NYK', 5373608), ('colliis01', 'Isaiah Collier', 'Isaiah Collier', 'UTA', 4988948)]
OLD = ['Option exercised October 30, 2025.', '2026-27 and 2027-28 are team options.']


def li(br, name, fig, said, year='fourth', img=''):
    link = f'<a href="https://www.basketball-reference.com/players/{br[0]}/{br}.html?utm_medium=linker" rel="nofollow">{name}</a>'
    end = f': <a target="_blank" href="https://www.hoopsrumors.com/x.html">{said}</a>' if said else ''
    return f'<li><strong>{img}{link}</strong> ({year} year, ${fig:,}){end}</li>'


def page(*rows):
    return '<p>rookie scale team option decisions for 2027/28 salaries:</p><ul><li>Not an option line</li>' + '\n'.join(rows) + '</ul>'


TRACKER = page(*[li(b, n, f, 'Declined') for b, n, _, _, f in DECLINED], li('topicni01', 'Nikola Topic', 7482209, 'Declined'),
               li('edgecvj01', 'VJ Edgecombe', 12219840, 'Exercised', 'third', '<img src="x.jpg" alt="" />'),
               li('dilliro01', 'Rob Dillingham', 8763215, 'Waived'))


def raw(**notes):
    """Team pages: every man above, with his notes."""
    n = {b: {'name': nm, 'notes': list(OLD)} for b, _, nm, _, _ in DECLINED}
    n['topicni01'] = {'name': 'Nikola Topić', 'notes': ['Option declined November 2, 2026.'] + OLD}
    n['edgecvj01'] = {'name': 'VJ Edgecombe', 'notes': ['Option exercised October 21, 2026.']}       # the day is made up
    n['dilliro01'] = {'name': 'Rob Dillingham', 'notes': ['Waived September 1, 2026.']}              # the day is made up
    for k, v in notes.items():
        n[k]['notes'] = v
    return {'XXX': {'url': 'https://www.basketball-reference.com/contracts/XXX.html', 'players': [], 'notes': n}}


def deal(br, name, team, seasons=('2026-27', '2027-28'), signed='2024-07-05', kind='rookie_scale'):
    return {'player': name, 'br_id': br, 'team': team, 'type': kind, 'date_signed': signed,
            'seasons': [{'season': s, 'option': 'team', 'cap_hit': 1} for s in seasons]}               # made-up salaries


def deals_on_file():
    return [deal(b, nm, t) for b, _, nm, t, _ in DECLINED] + [deal('topicni01', 'Nikola Topić', 'OKC', ('2026-27',)),
            deal('edgecvj01', 'VJ Edgecombe', 'PHI', ('2026-27', '2027-28', '2028-29'), '2025-07-01'),
            deal('dilliro01', 'Rob Dillingham', 'CHA', ('2026-27',), kind='dead money')]


def run(contracts, br=None, tracker=TRACKER):
    return R.apply(contracts, br or raw(), R.parse(tracker, '2027-28'), '2027-28', URL)


class RookieOptions(unittest.TestCase):
    def test_the_six_lose_the_season_and_the_rest_keep_theirs(self):
        cs = deals_on_file()
        rep = run(cs)
        last = {c['br_id']: c['seasons'][-1]['season'] for c in cs}
        for b, *_ in DECLINED:
            self.assertEqual(last[b], '2026-27', b)
        self.assertEqual(last['edgecvj01'], '2028-29')
        self.assertEqual(sorted(x['player'] for x in rep['declined'] if not x['was_listed']), ['Nikola Topić'])
        self.assertEqual((len(rep['declined']), rep['held'], rep['open'], rep['not_on_tracker']), (7, [], [], []))
        self.assertEqual(cs[0]['option_declined']['sources'], [URL, 'https://www.basketball-reference.com/contracts/XXX.html'])

    def test_then_he_is_a_free_agent_whose_option_was_declined(self):
        cs = deals_on_file()
        self.assertEqual(deals.rookie_end(cs[0], '2026-12-22'), 'fourth')                 # as listed: a fourth season
        run(cs)
        self.assertEqual({deals.rookie_end(c, '2026-12-22') for c in cs[:7]}, {'declined'})

    def test_a_noted_pick_up_is_a_disagreement_and_nothing_changes(self):
        cs = deals_on_file()
        rep = run(cs, raw(colliis01=['Option exercised October 30, 2026.']))              # made up
        self.assertEqual([len(c['seasons']) for c in cs if c['br_id'] == 'colliis01'], [2])
        self.assertEqual(len(rep['held']), 1)

    def test_silence_counts_only_while_the_notes_record_every_pick_up(self):
        with self.assertRaisesRegex(ValueError, 'no note for VJ Edgecombe'):
            run(deals_on_file(), raw(edgecvj01=['Signed rookie scale contract on July 1, 2025.']))

    def test_a_man_who_is_not_that_player_stops_it(self):
        for row in (li('nobody01', 'No Body', 1, 'Exercised'), li('colliis01', 'Somebody Else', 1, 'Declined')):     # made up
            with self.assertRaisesRegex(ValueError, 'not that player'):
                run(deals_on_file(), tracker=TRACKER.replace('</ul>', row + '</ul>'))

    def test_a_page_it_cannot_read_stops_it(self):
        for bad in (page(li('colliis01', 'Isaiah Collier', 4988948, 'Something new')), page('<li>Isaiah Collier (fourth year, $4,988,948): Declined</li>'),
                    page(), TRACKER.replace('2027/28', '2026/27')):
            with self.assertRaises(ValueError):
                R.parse(bad, '2027-28')

    def test_an_open_decision_changes_nothing_and_is_read_again(self):
        t = page(li('colliis01', 'Isaiah Collier', 4988948, None))
        cs = [deal('colliis01', 'Isaiah Collier', 'UTA')]
        self.assertEqual(run(cs, tracker=t)['open'], ['Isaiah Collier'])
        self.assertEqual(len(cs[0]['seasons']), 2)
        self.assertEqual((R.settled(t, '2027-28'), R.settled(TRACKER, '2027-28')), (False, True))

    def test_a_rookie_option_the_tracker_leaves_out_is_named(self):
        cs = deals_on_file() + [deal('madeup01', 'Made Up', 'BOS')]
        self.assertEqual(run(cs)['not_on_tracker'], ['Made Up'])

    def test_last_years_pick_up_is_not_this_years(self):
        self.assertIsNone(R.noted(OLD, '2027-28'))
        self.assertEqual(R.noted(OLD, '2026-27'), ('exercised', '2025-10-30'))

    @unittest.skipUnless(HAVE_GM, "GM Savant's working files are not on this machine")
    def test_the_nightly_step_applies_it_and_stops_without_the_tracker(self):
        import build_contracts as B
        cs, r = deals_on_file(), {'br': raw(), 'hr': {}}
        with mock.patch.object(B, 'get', lambda url, **k: (200, TRACKER.encode())):
            self.assertEqual(len(B.declined_options(cs, r)['declined']), 7)
        self.assertEqual({len(c['seasons']) for c in cs[:7]}, {1})
        for answer in ((-2, b''), (200, b'<p>an empty page</p>')):
            with mock.patch.object(B, 'get', lambda url, **k: answer), self.assertRaisesRegex(SystemExit, 'STOPPED'):
                B.declined_options(deals_on_file(), r)


if __name__ == '__main__':
    unittest.main()
