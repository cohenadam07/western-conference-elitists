"""Hand-built cases for photos.py's matching and license rules (no network): python3 test_photos.py"""
import unittest

from photos import credit, free_license, norm, pick


def item(qid, label, aliases=(), sport=True, born=None, jobs=()):
    claims = {}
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


class License(unittest.TestCase):
    def test_free(self):
        for s in ('CC BY-SA 4.0', 'CC BY 2.0', 'CC0', 'Public domain', 'CC BY-SA 3.0 us'):
            self.assertTrue(free_license(s), s)

    def test_not_free(self):
        for s in ('CC BY-NC 2.0', 'CC BY-NC-SA 2.0', 'CC BY-ND 4.0', 'Fair use', '', None):
            self.assertFalse(free_license(s), s)

    def test_credit_needs_author(self):
        m = {'LicenseShortName': {'value': 'CC BY-SA 2.0'}, 'Artist': {'value': '<a href="x">Keith Allison</a>'}}
        self.assertEqual(credit(m), 'Keith Allison / Wikimedia Commons, CC BY-SA 2.0')
        self.assertIsNone(credit({'LicenseShortName': {'value': 'CC BY-SA 2.0'}}))


if __name__ == '__main__':
    unittest.main()
