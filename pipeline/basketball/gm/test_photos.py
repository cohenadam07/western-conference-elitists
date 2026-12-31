"""Hand-built cases for photos.py's matching and license rules (no network): python3 test_photos.py"""
import os
import tempfile
import unittest
from unittest import mock

import photos
from photos import author, br_player, credit, free_license, image_ext, norm, pick


def item(qid, label, aliases=(), sport=True, born=None, jobs=(), img=None, br=None):
    claims = {}
    if br:
        claims['P2685'] = [{'mainsnak': {'datavalue': {'value': f'{br[0]}/{br}'}}}]   # Wikidata's own form
    if img:
        claims['P18'] = [{'mainsnak': {'datavalue': {'value': img}}}]
    if sport:
        claims['P641'] = [{'mainsnak': {'datavalue': {'value': {'id': 'Q5372'}}}}]
    if jobs:
        claims['P106'] = [{'mainsnak': {'datavalue': {'value': {'id': j}}}} for j in jobs]
    if born:
        claims['P569'] = [{'mainsnak': {'datavalue': {'value': {'time': f'+{born}-01-01T00:00:00Z'}}}}]
    return {'id': qid, 'labels': {'en': {'value': label}}, 'aliases': {'en': [{'value': a} for a in aliases]}, 'claims': claims}


class Match(unittest.TestCase):
    def test_accents_and_case(self):
        self.assertEqual(norm('Artūras Karnišovas'), norm('arturas karnisovas'))
        self.assertEqual(norm('R. C. Buford'), norm('R.C. Buford'))
        self.assertEqual(norm('M.L. Carr'), 'ml carr')

    def test_one_basketball_namesake_wins(self):
        got, why = pick([item('Q1', 'Bob Bass', sport=False), item('Q2', 'Bob Bass', born=1929)], 'Bob Bass', 1974)
        self.assertEqual((got['id'], why), ('Q2', None))

    def test_two_basketball_namesakes_get_no_photo(self):
        got, why = pick([item('Q1', 'John Smith', born=1950), item('Q2', 'John Smith', born=1960)], 'John Smith', 1990)
        self.assertIsNone(got)
        self.assertTrue(why.startswith('ambiguous'))

    def test_age_rules_out_a_namesake(self):
        # a player born in 1995 cannot be the GM whose first spell began in 1979
        got, why = pick([item('Q1', 'Al Attles', born=1995), item('Q2', 'Al Attles', born=1936)], 'Al Attles', 1979)
        self.assertEqual(got['id'], 'Q2')

    def test_alias_counts_and_occupation_counts(self):
        got, _ = pick([item('Q9', 'Robert Ferry', aliases=['Bob Ferry'], sport=False, jobs=['Q3665646'])], 'Bob Ferry', 1982)
        self.assertEqual(got['id'], 'Q9')


class Duplicates(unittest.TestCase):
    def test_stub_beside_the_real_entry(self):
        # same man twice, same birth year, only the real entry has a photo: take it
        got, why = pick([item('Q100', 'Jerry West', born=1938), item('Q311', 'Jerry West', born=1938, img='West.jpg')],
                        'Jerry West', 1982)
        self.assertEqual((got['id'], why), ('Q311', None))

    def test_different_birth_years_stay_ambiguous(self):
        got, why = pick([item('Q1', 'Jerry Reynolds', born=1944, img='a.jpg'), item('Q2', 'Jerry Reynolds', born=1962)],
                        'Jerry Reynolds', 1990)
        self.assertIsNone(got)

    def test_no_item_says_why(self):
        got, why = pick([item('Q5', 'Larry Bird', sport=False)], 'Larry Bird', 2003)
        self.assertEqual(why, 'no item (Q5 not basketball)')


class MulLabels(unittest.TestCase):
    def test_name_only_under_mul(self):
        it = {'id': 'Q190152', 'labels': {'mul': {'value': 'Larry Bird'}}, 'aliases': {'en': [{'value': 'Kodak'}]},
              'claims': item('x', 'x')['claims']}
        got, why = pick([it], 'Larry Bird', 2003)
        self.assertEqual((got['id'], why), ('Q190152', None))


class BasketballReference(unittest.TestCase):
    def test_ids(self):
        self.assertEqual(br_player('birdla01x'), 'birdla01')
        self.assertEqual(br_player('espn:lennywilkens', 'wilkele01c'), 'wilkele01')
        self.assertEqual(br_player('pattest99x'), '')
        self.assertIsNone(br_player('espn:austinainge'))

    def test_own_player_page_wins_even_with_another_label(self):
        got, why = pick([item('Q1', 'Larry Bird', born=1990), item('Q2', 'Larry Joe Bird', born=1956, br='birdla01')],
                        'Larry Bird', 2003, 'birdla01x')
        self.assertEqual((got['id'], why), ('Q2', None))

    def test_99x_with_an_nba_player_is_flagged_not_refused(self):
        # Doc Rivers is riverdo99x yet played; Steve Patterson (pattest99x) has a player namesake: both go to the eye
        from photos import weak
        it = item('Q352093', 'Doc Rivers', born=1961, br='riverdo01')
        got, why = pick([it], 'Doc Rivers', 2014, 'riverdo99x')
        self.assertEqual((got['id'], why), ('Q352093', None))
        self.assertIn('never played', weak(it, 'riverdo99x'))


class License(unittest.TestCase):
    def test_free(self):
        for s in ('CC BY-SA 4.0', 'CC BY 2.0', 'CC0', 'Public domain', 'CC BY-SA 3.0 us'):
            self.assertTrue(free_license(s), s)

    def test_not_free(self):
        for s in ('CC BY-NC 2.0', 'CC BY-NC-SA 2.0', 'CC BY-ND 4.0', 'Fair use', '', None):
            self.assertFalse(free_license(s), s)

    def test_author_cleanup(self):
        self.assertEqual(author('Unknown authorUnknown author'), 'Unknown author')
        self.assertEqual(author('[Steve Lipofsky]'), 'Steve Lipofsky')
        long = 'Artem Korzhimanov. You can see more of my works in my gallery on the site'
        self.assertTrue(author(long).endswith('…') and len(author(long)) <= 61 and not author(long).endswith('g…'))

    def test_credit_needs_author(self):
        m = {'LicenseShortName': {'value': 'CC BY-SA 2.0'}, 'Artist': {'value': '<a href="x">Keith Allison</a>'}}
        self.assertEqual(credit(m), 'Keith Allison / Wikimedia Commons, CC BY-SA 2.0')
        self.assertIsNone(credit({'LicenseShortName': {'value': 'CC BY-SA 2.0'}}))

    def test_file_type_by_first_bytes(self):
        self.assertEqual(image_ext(b'\xff\xd8\xff\xe0abc'), 'jpg')
        self.assertEqual(image_ext(b'\x89PNG\r\n\x1a\nabc'), 'png')
        self.assertEqual(image_ext(b'RIFF1234WEBPabc'), 'webp')
        self.assertIsNone(image_ext(b'<html>an error page'))


class ReviewPage(unittest.TestCase):
    def test_a_hand_pick_has_no_wikidata_item(self):        # KeyError on the first real run, Dec 30 2026
        row = {'name': 'Rich Cho', 'thumb': 't.jpg', 'page': 'p', 'commons_file': 'c.jpg', 'credit': 'x', 'status': 'matched (picked by hand)'}
        with tempfile.TemporaryDirectory() as d, mock.patch.object(photos, 'OUT', d):
            photos.review([row, {**row, 'name': 'Doc Rivers', 'wikidata': 'Q1'}])
            page = open(os.path.join(d, 'gm_photos_review.html')).read()
        self.assertIn('Rich Cho', page)
        self.assertEqual(page.count('wikidata.org'), 1)


if __name__ == '__main__':
    unittest.main()
