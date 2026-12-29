"""A pupil-based ruler hides the pupil displacement. Cross-check with stable points."""
from copy import deepcopy
import math
import unittest

from dev import comparison as cmp, findings


class ReferenceFrame(unittest.TestCase):
    def setUp(self):
        self.ref=[[40,60],[60,63],[80,60]]
        self.moved=[[37,58],[60,63],[83,62]]
        self.method=dict(focus='eye.sample',axis=[[22,40],[98,40]],witness=[60,96],
                         uncertainty_px=1,landmarks=['left','middle','right'])
        self.entry=dict(path=self.ref)
        self.p=dict(method=self.method,focus={'eye.sample':self.entry})
        self.r={'remeasure':{k:dict(path=pts,axis=self.method['axis'],witness=self.method['witness'])
                             for k,pts in zip(cmp.PHASES,[self.ref,self.moved])}}
        self.size={n:(125,125) for n in cmp.PHASES}

    def test_witness_can_pass_when_the_ruler_is_the_target(self):
        source=self.ref[::2]
        sample=self.moved[::2]
        false_alignment=cmp.transform(sample,source)
        for q,pt in zip(cmp.register(false_alignment,sample),source):
            self.assertAlmostEqual(math.dist(q,pt),0)
        witness=[60,70]
        drift=math.dist(cmp.register(false_alignment,[witness])[0],witness)
        self.assertLess(drift,2)
        self.assertGreater(drift,1)
        self.method.update(axis=source,witness=witness)
        with self.assertRaisesRegex(ValueError,'标记 A'):
            cmp.calibrate(self.p,(125,125))

    def test_off_feature_frame_reads_both_ends(self):
        cmp.calibrate(self.p,(125,125))
        result=cmp.compare(self.p,self.r,self.size)
        self.assertEqual(result['outside'],['left','right'])
        self.assertEqual([row['after']['dy'] for row in result['stations']],[-2,0,2])
        self.assertEqual(result['stations'][2]['after']['distance'],3.606)
        self.assertEqual(list(findings.deviations({'eye.sample':result})),['D01','D02'])

    def test_point_group_has_no_implied_connecting_segments(self):
        m=deepcopy(self.method)
        m['witness']=[50,61.5]
        cmp.check_frame('eye.sample',m,self.entry)
        with self.assertRaisesRegex(ValueError,'标记 C'):
            cmp.check_frame('eye.sample',m,dict(self.entry,kind='curve'))
        m['witness']=[64,40.5]
        with self.assertRaisesRegex(ValueError,'AB'):
            cmp.check_frame('eye.sample',m,self.entry)

    def test_recheck_scaled_back_to_reference_pixels(self):
        r=self.r['remeasure']['after']
        r.update(axis=[[11,20],[49,20]],witness=[30,48],path=[[11.4,20],[30,30],[33,32]])
        with self.assertRaisesRegex(ValueError,'after 标记 A'):
            cmp.compare(self.p,self.r,self.size)

    def test_improved_but_still_far(self):
        self.r['remeasure']['before']['path']=[[31,60],[60,63],[88,60]]
        result=cmp.compare(self.p,self.r,self.size)
        events=findings.deviations({'eye.sample':result})
        self.assertEqual(list(events),['G01'])
        self.assertEqual([p['station'] for p in events['G01']['remaining']],['left','right'])
