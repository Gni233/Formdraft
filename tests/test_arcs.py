"""Small synthetic counterexamples. No character, camera fit, or aesthetic score."""
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from dev import comparison as cmp, plates
from dev.assignments import TASKS, routes, is_arc


SIZE=(80,80)
AXIS=[[26,6],[54,6]]
LEFT='head.cheek.left'
RIGHT='head.cheek.right'


def fixture():
    p=dict(view='正视',scale='同尺',method=dict(plate='copper-contour',focus='face.corner',
           application='保护口角',axis=AXIS,uncertainty_px=1,landmarks=list('abcde')),focus={})
    for code,points in [('face.corner',[[32,24],[36,25],[40,26],[44,25],[48,24]]),
                        (LEFT,[[16,12],[17,20],[19,28],[25,36],[40,42]]),
                        (RIGHT,[[64,12],[64,20],[61,28],[54,36],[40,42]])]:
        item=p['focus'][code]=dict(source='ref',feature='观察',control='构造',path=points)
        if is_arc(code):
            item['arc']=dict(layer='skin',basis='observed',volume='另查斜向支撑',turn=[2,3],
                             axis=AXIS,landmarks=list('ABCDE'),uncertainty_px=1)
    r=dict(before='old',after='new',remeasure=cmp.remeasure(p))
    for code,one,rec in cmp.profiles(p,r):
        cmp.calibrate(one,SIZE)
        for n in cmp.PHASES:
            rec['remeasure'][n].update(path=deepcopy(p['focus'][code]['path']),axis=AXIS,layer='skin')
    return p,r


def measure(p,r):
    return {k:cmp.compare(one,rec,dict(before=SIZE,after=SIZE)) for k,one,rec in cmp.profiles(p,r)}


class Arcs(unittest.TestCase):
    def test_scope(self):
        self.assertEqual({k for k,_ in routes(TASKS['face']) if is_arc(k)},{LEFT,RIGHT})
        self.assertEqual({k for k,_ in routes(TASKS['body']) if is_arc(k)},
                         {'body.bust.left','body.bust.right','body.bust.front','body.waist.left',
                          'body.waist.right','body.waist.front','body.waist.back'})

    def test_unchanged_width_and_mouth_hide_a_shifted_turn(self):
        p,r=fixture()
        for key in (LEFT,RIGHT):
            r['remeasure']['arcs'][key]['after']['path'][2][0]+=3
        profiles=measure(p,r)
        self.assertFalse(profiles['face.corner']['regressions'])
        for key in (LEFT,RIGHT):
            self.assertEqual(profiles[key]['regressions'],['C'])
            turns=profiles[key]['turns']
            self.assertNotEqual(turns['reference']['out_deg'],turns['after']['out_deg'])
            self.assertEqual(turns['reference']['end_deg'],turns['after']['end_deg'])
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            for i,name in enumerate(('ref','old','new')):
                Image.new('RGB',SIZE,(128+i,140,150)).save(root/name,'PNG')
            html=plates.document(root,'face',p,r,profiles).decode()
        self.assertEqual(html.count('class="detail"'),3)
        self.assertEqual(html.count('金色标记'),2)
        self.assertEqual(html.count('class="cuts"'),3)
        self.assertIn('#808c96ff',html)
        self.assertEqual(html.count('data:image/png;base64,'),3)

    def test_missing_side_or_substituted_layer(self):
        p,r=fixture()
        r['remeasure']['arcs'][RIGHT]['after']['layer']='cloth'
        with self.assertRaisesRegex(ValueError,RIGHT):
            measure(p,r)
        del r['remeasure']['arcs'][RIGHT]
        with self.assertRaisesRegex(ValueError,RIGHT):
            measure(p,r)

    def test_hair_gap_never_generates_a_turn(self):
        item=dict(path=[[16,12],[17,20]],arc=dict(turn=[]),occlusion='下段发遮')
        self.assertEqual(cmp.trace(LEFT,item,SIZE),dict(unknown_turn='下段发遮'))
        del item['occlusion']
        with self.assertRaises(ValueError):
            cmp.trace(LEFT,item,SIZE)
