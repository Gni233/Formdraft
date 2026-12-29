import unittest

from dev.assignments import propose, tasks, TASKS


class AttachmentContext(unittest.TestCase):
    def test_motion_study_is_request_scoped(self):
        def additions(s):
            return dict(tasks(s)['motion']).keys()-dict(TASKS['motion']).keys()
        both={'rig.stride','rig.retarget'}
        self.assertEqual(additions('动捕重定向给角色，做行走'),both)
        self.assertEqual(additions('retarget a walk cycle'),both)
        self.assertEqual(additions('不用动捕，想看她走几步'),{'rig.stride'})
        self.assertEqual(additions('只做绑定，行走不需要。不要动作捕捉'),set())
        self.assertEqual(additions('no mocap, idle only, skip walking'),set())
        self.assertEqual(additions('run the script for a static pose'),set())
        self.assertNotIn('rig.retarget',dict(tasks('原画。笔记提到动捕',brief='只做静置')['motion']))

    def test_bow_fold_is_cloth_and_nearby_limb_is_independent(self):
        for s in ('双翼蝴蝶结', '领结的左右双翼', '翅膀形的蝶结', 'two-wing bow tie', "ribbon bow's wings"):
            with self.subTest(cue=s):
                self.assertNotIn('wing',tasks(s))
                self.assertIn('garment.bow',dict(tasks(s)['outfit']))
        self.assertNotIn('garment.bow',dict(TASKS['outfit']))
        for s in ('领结双翼上有缎纹，背生双翼', '翅膀上系蝴蝶结', 'wings with a bow tie'):
            self.assertIn('wing',tasks(s))
            self.assertIn('garment.bow',dict(tasks(s)['outfit']))
        self.assertNotIn('garment.bow',dict(tasks('draw a bow and arrow')['outfit']))

    def test_english_substrings_and_chinese_landmarks(self):
        self.assertEqual(propose('Detailed drawings, ponytail, twin tails, thorns. 眉尾弯，马尾根，发尾弯。'),{})
        self.assertEqual(set(propose('Two horns; left wing and a scaled tail.')),{'horn','wing','tail'})

    def test_garment_and_animal_stay_distinct(self):
        self.assertEqual(set(propose('丝带与垂穗接出长尾')),{'streamer'})
        self.assertEqual(set(propose('waist ribbon tails; fox tail behind')),{'streamer','tail'})
        self.assertEqual(set(propose('腰带下方是毛茸茸的长尾')),{'tail'})
        self.assertEqual(set(propose('长尾')),{'tail'})
