"""Source provenance, resolvable neighbours and non-destructive pixel readings."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image

from dev import transects, origins, coverage, scale_plates
from test_coverage_routes import packet


class Sources(unittest.TestCase):
    def test_design_and_generated_are_not_originals(self):
        with TemporaryDirectory() as tmp:
            base=Path(tmp)
            (base/'brief.json').write_text('{"references":{"r":"digest"}}',encoding='utf8')
            (base/'sources.json').write_text(json.dumps([
                dict(role='generated',file='g'),dict(role='design',file='d')
            ]),encoding='utf8')
            self.assertEqual(origins.tag(base,'g')[0],'生成假设')
            self.assertEqual(origins.tag(base,'d')[0],'自绘设计')
            self.assertEqual(origins.tag(base,'r')[0],'原图')
            self.assertEqual(origins.tag(base,'x')[0],'来源待核')

    def test_unfilled_template_and_no_coordinates_are_not_measurements(self):
        p=packet()
        p['focus']['body.palm']['path']=[]
        prog=coverage.progress('hands',p,{'a':'input'})
        self.assertEqual(prog['tracks'],0)
        self.assertEqual(prog['routes']['pending'],2)
        self.assertEqual(set(prog['unfinished_scales']),set(coverage.SCALES))
        self.assertEqual(prog['empty'],['body.palm'])
        real=coverage.progress('hands',packet(),{'a':'design'})
        self.assertEqual(real['routes'],dict(direct=1,related=1,hidden=4))
        self.assertEqual(real['source_roles'],dict(design=1))
        self.assertFalse(real['unfinished_scales'])


class Context(unittest.TestCase):
    def test_failed_neighbours(self):
        p=packet()
        p['focus']['seam']=dict(path=[[8,4]],source='other')
        for invalid in (None,{},dict(name='edge',xy=[2,1]),dict(focus='seam',station=1),
                        dict(name='edge',xy=[8,0]),dict(name='edge',xy=[0,float('nan')]),
                        dict(focus='body.palm',station=True),dict(focus='body.palm',station=1)):
            with self.subTest(invalid=invalid),self.assertRaises(ValueError):
                p['coverage']['region']['near']=invalid
                coverage.survey('hands',p,{'a':(8,12),'other':(16,16)})

    def test_frames_do_not_include_a_distant_hand(self):
        p=packet()
        frames=[]
        for delta in [0,8,1]:
            pts=[[50,24+delta],[93,12+delta],[800,120]]
            frames.append(('phase','a',None,pts,{},dict(uncertainty_px=1)))
        view=scale_plates.viewports(p,'region',frames)
        l,t,r,b=view['context']
        self.assertLess(r,200)
        self.assertEqual(view['peers'],[[93,12],[93,20],[93,13]])
        for x,y in view['peers']+view['points']:
            self.assertTrue(l<x<r and t<y<b)
        p['coverage']['region']['near']=dict(name='fold',xy=[32,90])
        view=scale_plates.viewports(p,'region',frames)
        self.assertEqual(view['peers'],[[32,90]])
        self.assertLess(view['detail'][3],90)
        self.assertGreater(view['context'][3],90)


class Strips(unittest.TestCase):
    def test_outer_sample_alpha_and_no_snap(self):
        im=Image.new('RGBA',(7,7),(100,101,102,255))
        im.putpixel((3,2),(0,10,20,30))
        item=dict(path=[[0,0],[3,2],[3,6]],kind='points')
        kept=deepcopy(item)
        rows=transects.scan(im,'test.sites',item,6)
        self.assertEqual(rows[1]['center'],[3,2,'#000a141e'])
        self.assertEqual(rows[0]['cut'][0],[-3,0,None])
        self.assertEqual(rows[0]['axis'],'horizontal')
        self.assertIn('#000a141e',transects.bands(rows))
        self.assertEqual(item,kept)

    def test_normal_cannot_cross_a_hidden_interval(self):
        data=dict(path=[[1,0],[1,3],[9,9],[10,9],[12,9]],
                  lid=dict(spans=[dict(kind='gap',stations=[2,3])]))
        self.assertEqual(transects.normals(data,True),[(-1.,0.)]*2+[(0.,1.)]*3)
        self.assertIsNone(transects.normals(dict(path=[[0,0],[1,1],[0,0]]),True)[1])
