"""Small, offline checks for coordinates, chirality and routing. No model trial."""


import unittest
import contextlib
import io
from types import SimpleNamespace
from unittest.mock import patch
from dev import guided

from dev import anatomy, atlas, comparison, observations
from dev.assignments import TASKS, cards
from dev.guided import correct_answer


class Readings(unittest.TestCase):
    def test_all_routes_have_original_plates_and_methods(self):
        self.assertEqual({p.stem for p in atlas.PLATES.glob('*.png')},set(atlas.NOTES))
        self.assertEqual({p for row in atlas.ROUTES.values() for p in row},set(atlas.NOTES))
        catalog=cards()
        for part,focus in TASKS.items():
            self.assertTrue(atlas.for_part(part))
            for code,_ in focus:
                self.assertTrue(catalog[code]['制作'])
                self.assertTrue(catalog[code]['验收'])

    def test_positive_similarity_only(self):
        t=comparison.transform([[10,40],[10,60]],[[0,0],[10,0]])
        self.assertEqual(comparison.register(t,[[10,40],[10,60],[8,50]]),[[0,0],[10,0],[5,1]])
        self.assertGreater(t[0]*t[3]-t[1]*t[2],0)

    def test_location_of_a_regression(self):
        p=dict(method=dict(focus='body.palm',landmarks=['A','B','C'],axis=[[2,5],[20,5]],uncertainty_px=1),
               focus={'body.palm':dict(path=[[5,3],[9,8],[15,3]])})
        r=dict(remeasure={name:dict(axis=p['method']['axis'],path=[[5,3],[9,y],[15,3]])
                          for name,y in [('before',9),('after',11)]})
        out=comparison.compare(p,r,dict(before=(24,24),after=(24,24)))
        self.assertEqual(out['regressions'],['B'])
        self.assertEqual(out['largest'],'B')

    def test_turning_point_and_gap(self):
        item=dict(path=[[0,5],[3,4],[5,1],[7,4],[10,5]])
        self.assertEqual(comparison.trace('head.cheek',item,(20,20))['omit_index'],3)
        with self.assertRaises(ValueError):
            comparison.trace('head.cheek',dict(path=item['path'][::2]),(20,20))
        item.update(kind='points',occlusion='耳侧被发束挡住')
        self.assertEqual(comparison.trace('head.cheek',item,(20,20)),{})
        with self.assertRaises(ValueError):
            comparison.check_axis([[8,0],[8,0]],(20,20))

    def test_separate_connected_widths(self):
        def record(a,b,c):
            return {k:[[y+j,5,5+w] for j in range(3)]
                    for k,w,y in zip(['shoulder','waist','lower'],[a,b,c],[4,10,16])}|{'height':20}
        r=record(12,6,8)
        m=anatomy.compare_widths(r,record(15,6,7))
        self.assertEqual(m['change_percent']['ratio'],25)
        self.assertTrue(m['opposite_drift'])
        r['lower']=r['shoulder']
        with self.assertRaises(ValueError):
            observations.profile(r,(24,24))

    def test_hand_chirality_and_nail(self):
        for side,sgn in [('L',1),('R',-1)]:
            a=dict(wrist=[0,0,0],index=[-sgn,1,0],little=[sgn,1,0],
                   thumb_root=[-sgn,0.4,0],thumb_tip=[-2*sgn,0.7,.1],
                   nail=[0,2,-.1],pad=[0,2,.1],rays={})
            for j,k in enumerate(['index','middle','ring','little']):
                a['rays'][k]=[[j,1,0],[j,2,0],[j,3,.2],[j,4,.7]]
            self.assertEqual(anatomy.palm_reading(side,a)['questions'],[])
            a['pad'],a['nail']=a['nail'],a['pad']
            self.assertTrue(anatomy.palm_reading(side,a)['conflicts'])
        self.assertEqual(observations.handed({'scale':[-1,1,1]}),-1)
        self.assertEqual(observations.handed({'matrix':[-1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1]}),-1)

    def test_first_review_is_pending_not_signed(self):
        args=SimpleNamespace(command='review-part',query='hands',json=True)
        with patch.object(guided,'review',return_value={'pending':True}), \
             patch.object(guided,'status',return_value={'can_finish':False}), \
             contextlib.redirect_stdout(io.StringIO()),self.assertRaises(SystemExit) as out:
            guided.run(None,args)
        self.assertEqual(out.exception.code,3)

    def test_different_evidence_cannot_close_palm(self):
        issue=dict(topic='hands',focus='body.palm')
        record=dict(before='old',answers={'body.palm':dict(proof='palm')},
                    palm_view='palm',curl_view='curl',back_view='back')
        self.assertFalse(correct_answer(issue,record,'sleeve'))
        self.assertTrue(correct_answer(issue,record,'palm'))


if __name__=='__main__':
    unittest.main()
