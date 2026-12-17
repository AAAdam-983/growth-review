import json
import unittest
from growth_review.campaign import cohort, split, compute
from growth_review.experiment import ROOT, rate_difference


class Campaign(unittest.TestCase):
    def test_split_ignores_outcomes(self):
        dev = split(64000)
        self.assertEqual(len(dev),32000)
        self.assertEqual(dev, split(64000))
        self.assertEqual(cohort({'mens':'1','womens':'1','newbie':'0'}),'B0')

    def test_unexpected_archive_is_blocked(self):
        with self.assertRaises(ValueError):
            compute(b'wrong data')

    def test_full_population(self):
        data = json.loads((ROOT/'docs/campaign.json').read_text())
        self.assertEqual(data['effects']['M']['buy']['low'],rate_difference(122,21306,267,21307).low)
        self.assertEqual(sum(a['visit'] for a in data['totals'].values()),9394)
        with self.assertRaises(ValueError):
            rate_difference(10,5,3,5)
