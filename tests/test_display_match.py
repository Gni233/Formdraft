"""Synthetic RGB samples. Material hints alone must never fail an export."""
import unittest
from PIL import Image
from dev import display_match as dm


class Reopened(unittest.TestCase):
    def setUp(self):
        self.a=Image.new('RGB',(240,180),(24,87,155))
        self.sites={'hair':dict(at=[37,41],feature='interior')}

    def test_material_warning_is_reserved_for_lit_vertex_colour(self):
        vertex={'COLOR_0':0}
        pbr=dict(emissiveFactor=[.5,.5,.5])
        mats=[pbr,dict(pbr,emissiveTexture={'index':1}),{},
              dict(pbr,extensions={'KHR_materials_unlit':{}}),pbr]
        primitives=[dict(material=i,attributes=vertex if i<4 else {}) for i in range(len(mats))]
        flags=dm.risks(dict(materials=mats,meshes=[dict(primitives=primitives)]))
        self.assertEqual([f['material'] for f in flags],[0])
        self.assertFalse(dm.compare(self.a,self.a,self.sites)['blockers'])

    def test_colour_cast_outside_named_station_and_single_edge_difference(self):
        b=self.a.copy()
        b.putpixel((80,40),(234,254,255))
        self.assertFalse(dm.compare(self.a,b,self.sites)['blockers'])
        b.paste((120,142,175),(150,90,205,135))
        review=dm.compare(self.a,b,self.sites)
        self.assertEqual(review['sites']['hair']['shift'],[0,0,0])
        self.assertTrue(review['blockers'])
        self.assertGreater(review['field']['center'][0],140)
        self.assertEqual(review['field']['shift'],[96,55,20])

    def test_tiny_patch_can_fail_by_itself(self):
        b=self.a.copy()
        b.paste((100,140,255),(35,39,40,44))
        review=dm.compare(self.a,b,self.sites)
        self.assertIn('hair',review['blockers'][0])
        self.assertEqual(review['sites']['hair']['shift'],[76,53,100])

    def test_required_sites_and_unmatched_images(self):
        with self.assertRaisesRegex(ValueError,'还缺'):
            dm.compare(self.a,self.a,self.sites,required=['skin'])
        with self.assertRaisesRegex(ValueError,'独立位置'):
            dm.compare(self.a,self.a,dict(self.sites,eyes=self.sites['hair']))
        with self.assertRaisesRegex(ValueError,'分辨率'):
            dm.compare(self.a,Image.new('RGB',(235,180)),self.sites)
        with self.assertRaisesRegex(ValueError,'完全在画面中'):
            dm.compare(self.a,self.a,{'hair':dict(at=[0,42],feature='bad')})

    def test_required_regions_and_optional_cameras(self):
        data=dm.template(['face','body','whole','hair','skin','outfit','hands','tail','eyes','motion'])
        self.assertEqual(list(data['sites']),['skin','hair','outfit','tail','eyes'])
        data['export']='reopen'
        data['other_views'].append(dict(native='back',export='reopen-back',sites={}))
        self.assertEqual([row[:2] for row in dm.pairs(dict(after='final',display=data))],
                         [('final','reopen'),('back','reopen-back')])
