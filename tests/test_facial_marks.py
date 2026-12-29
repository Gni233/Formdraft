"""Small geometric counterexamples for returns, upper contours and tooth bands."""
import copy
import math
import unittest
from dev import facial_marks as fm,findings,comparison


def measured(code,mode,pts,after=None,u=1):
    entry=dict(path=pts,detail=dict(mode=mode,evidence='visible ink edge'))
    return fm.compare(code,entry,dict(before=pts,after=pts if after is None else after),u)


BAND=[[12,30],[17,32],[23,39],[14,31],[20,31],[17,34],[21,34],[20,37],[22,37]]
RIM=[[12,30],[22,26],[32,27],[42,26],[52,30]]
STRIP=[[12,30],[52,30],[17,27],[47,27],[24,26],[24,30],[32,27],[32,30],[40,26],[40,30]]


class Marks(unittest.TestCase):
    def test_mirror_return_and_nearly_matching_edge_points(self):
        reflected=[[90-x,y] for x,y in BAND]
        for code,pts in zip(fm.EYES,(BAND,reflected)):
            info=measured(code,'band',pts)
            self.assertFalse(info['events'])
            self.assertEqual(info['after']['widths_px'],[6,4,2])
            self.assertEqual((info['after']['inward_px'],info['after']['drop_px']),(11,9))
        # Every point is within one pixel. The taper still disappears.
        wrong=copy.deepcopy(BAND)
        for i,d in [(3,1),(4,-1),(7,-1),(8,1)]:
            wrong[i][0]+=d
        code=fm.EYES[0]
        info=measured(code,'band',BAND,wrong)
        self.assertEqual(info['after']['widths_px'],[4,4,4])
        events=findings.deviations({code:dict(stations=[],uncertainty_px=1,facial=info)})
        self.assertIn('M01',events)
        self.assertTrue(any('根尾' in e['check'] for e in info['events']))

    def test_return_is_not_the_outermost_sclera(self):
        swapped=BAND[:3]+BAND[5:7]+BAND[3:5]+BAND[7:]
        with self.assertRaises(ValueError):
            measured(fm.EYES[0],'band',swapped)
        with self.assertRaises(ValueError):
            measured(fm.EYES[0],'band',BAND[:3])
        info=measured(fm.EYES[0],'gap',BAND[:3],BAND[:2]+[[19,35]])
        self.assertNotIn('widths_px',info['reference'])
        self.assertTrue(info['events'])

    def test_rim_after_roll_and_with_reversed_middle(self):
        theta=.31
        def tilt(pts):
            return [[x*math.cos(theta)-y*math.sin(theta)+5,
                     x*math.sin(theta)+y*math.cos(theta)+8] for x,y in pts]
        info=measured(fm.RIM,'',tilt(RIM),RIM)
        self.assertFalse(info['events'])
        self.assertEqual(info['reference']['middle_px'],3)
        self.assertEqual(info['reference']['relative_middle_px'],-1)
        changed=[[12,30],[22,27],[32,26],[42,27],[52,30]]
        info=measured(fm.RIM,'',RIM,changed)
        self.assertTrue(any('中央' in e['check'] for e in info['events']))
        with self.assertRaises(ValueError):
            measured(fm.RIM,'',RIM[::-1])
        self.assertEqual(fm.read(fm.RIM,dict(occlusion='covered corner'),RIM[:3],1),dict(mode='fragment'))

    def test_teeth_visibility_is_independent_of_mouth_width(self):
        altered=copy.deepcopy(STRIP)
        altered[2][0]+=5
        altered[3][0]-=5
        altered[7][1]+=2
        info=measured(fm.TEETH,'strip',STRIP,altered)
        self.assertEqual(info['reference']['ratio'],.75)
        self.assertEqual(info['after']['ratio'],.5)
        self.assertEqual(info['after']['heights_px'],[4,5,4])
        self.assertEqual(len(info['events']),3)
        with self.assertRaises(ValueError):
            measured(fm.TEETH,'strip',STRIP[:5])
        with self.assertRaises(ValueError):
            measured(fm.TEETH,'strip',STRIP[:4]+STRIP[6:8]*3)
        sliver=STRIP[:4]+[[32,27]]
        info=measured(fm.TEETH,'sliver',sliver)
        self.assertNotIn('heights_px',info['reference'])
        self.assertEqual(info['reference']['gaps_px'],[5,5])
        with self.assertRaises(ValueError):
            measured(fm.TEETH,'fragment',sliver)

    def test_shared_corners_within_sheet_only(self):
        rim=dict(path=RIM,source='pose')
        teeth=dict(path=copy.deepcopy(STRIP),detail=dict(mode='strip'),source='pose')
        views={fm.RIM:(rim,1),fm.TEETH:(teeth,1)}
        fm.mouth_pair(views)
        teeth['path'][0]=[19,30]
        with self.assertRaises(ValueError):
            fm.mouth_pair(views)
        teeth['source']='other'
        fm.mouth_pair(views)

    def test_checkpoint_marks_in_full_comparison(self):
        code=fm.EYES[0]
        method=dict(focus=code,uncertainty_px=1,landmarks=[str(i) for i in range(9)],
                    axis=[[3,4],[56,4]],witness=[3,60])
        mark=dict(path=BAND,detail=dict(mode='band',evidence='three cuts'))
        candidate=copy.deepcopy(BAND)
        candidate[7][0]-=1
        candidate[8][0]+=1
        r=dict(remeasure={key:dict(path=pts,axis=method['axis'],witness=method['witness'])
                          for key,pts in (('before',BAND),('after',candidate))})
        info=comparison.compare(dict(focus={code:mark},method=method),r,
                                {key:(80,80) for key in comparison.PHASES})
        self.assertFalse(info['outside'])
        self.assertTrue(info['facial']['events'])
        self.assertIn('M01',findings.deviations({code:info}))
