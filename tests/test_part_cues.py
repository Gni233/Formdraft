import unittest

from dev.assignments import propose


class AttachmentContext(unittest.TestCase):
    def test_english_substrings_and_chinese_landmarks(self):
        self.assertEqual(propose('Detailed drawings, ponytail, twin tails, thorns. 眉尾弯，马尾根，发尾弯。'),{})
        self.assertEqual(set(propose('Two horns; left wing and a scaled tail.')),{'horn','wing','tail'})

    def test_garment_and_animal_stay_distinct(self):
        self.assertEqual(set(propose('丝带与垂穗接出长尾')),{'streamer'})
        self.assertEqual(set(propose('waist ribbon tails; fox tail behind')),{'streamer','tail'})
        self.assertEqual(set(propose('腰带下方是毛茸茸的长尾')),{'tail'})
        self.assertEqual(set(propose('长尾')),{'tail'})
