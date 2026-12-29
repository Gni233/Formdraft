from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image

import cw
from dev import atlas, crown_scan
from examples import measurements


class Lessons(unittest.TestCase):
    def test_diagrams_measure_an_explicit_difference_and_cannot_be_submitted(self):
        with TemporaryDirectory() as tmp:
            out=Path(tmp)/'practice'
            reads=measurements.build(out)
            expected=set(n for paths in atlas.PRACTICE.values() for n in paths)
            self.assertEqual({f.name for f in out.glob('*.png')},expected)
            for n in expected:
                with Image.open(out/n) as im:
                    self.assertEqual(im.info['formdraft_purpose'],'practice')
                    self.assertGreater(im.width,1000)
                with self.assertRaisesRegex(ValueError,'练习图'):
                    cw.valid_image(out/n)
            self.assertFalse((out/'brief.json').exists())
            self.assertFalse((out/'review.json').exists())
            self.assertFalse((out/'release').exists())
            self.assertEqual(cw.read(out/'readings.json'),reads)
            lash=reads['lash']['eye.lateral.left']
            self.assertEqual(lash['before']['widths_px'],[12,12,12])
            self.assertEqual(lash['after']['widths_px'],[18,12,6])
            self.assertGreater(reads['mouth']['face.corner']['before']['relative_middle_px'],0)
            self.assertLess(reads['mouth']['face.corner']['after']['relative_middle_px'],0)
            self.assertEqual(reads['mouth']['face.teeth']['after']['ratio'],.75)
            bands=reads['crown']['sampled']
            self.assertTrue(crown_scan.runs(bands['before']))
            self.assertFalse(crown_scan.runs(bands['after']))
            self.assertLess(reads['profile']['before']['near_px'],reads['profile']['after']['near_px'])
            self.assertEqual([v['rays'][0]['occupied'] for v in reads['layers']],[12,4,4])
            with self.assertRaises(FileExistsError):
                measurements.build(out)

    def test_lookups(self):
        for query,key in (('外眦','eyes'),('牙齿','face'),('发冠','hair'),('胸形','body'),('动捕','motion')):
            self.assertIn(key,atlas.lookup(query))
