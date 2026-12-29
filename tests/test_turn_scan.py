"""Scan the inside of a blank area. Do not turn ordinary contour edges into ink."""
from PIL import Image,ImageDraw
import unittest
from dev import turn_scan


class TurnInk(unittest.TestCase):
    def setUp(self):
        self.image=Image.new('RGBA',(128,96),(186,141,139,255))
        self.box=[18,12,80,64]

    def scan(self):
        return turn_scan.inspect(self.image,self.box)

    def test_colour_step_dots_and_soft_gradient_are_not_strokes(self):
        draw=ImageDraw.Draw(self.image)
        draw.line([(23,32),(24,32)],fill='black')
        draw.rectangle([50,0,127,95],fill=(65,37,33))
        self.assertFalse(self.scan()['candidates'])
        for x in range(128):
            draw.line([(x,0),(x,95)],fill=(x+50,x+40,x+55))
        self.assertFalse(self.scan()['candidates'])

    def test_horizontal_slant_and_light_line(self):
        for p,q,color,expected in [((31,14),(31,23),'black','dark'),
                                   ((23,31),(63,49),'black','dark'),
                                   ((28,27),(59,27),'white','light')]:
            im=self.image.copy()
            ImageDraw.Draw(im).line([p,q],fill=color,width=2)
            hit=turn_scan.inspect(im,self.box)['candidates'][0]
            self.assertEqual(hit['tone'],expected)
            x,y=hit['peak']
            self.assertLessEqual(min(p[0],q[0])-1,x)
            self.assertLessEqual(x,max(p[0],q[0])+1)
            self.assertLessEqual(min(p[1],q[1])-1,y)
            self.assertLessEqual(y,max(p[1],q[1])+1)

    def test_transparency_row_cannot_supply_a_flank(self):
        draw=ImageDraw.Draw(self.image)
        draw.line([(38,12),(38,63)],fill=(0,0,0,0))
        draw.line([(39,12),(39,63)],fill='black')
        self.assertEqual(self.scan()['count'],0)
        for bad in ([15,2,250,30],[25,8,28,19],[True,2,100,12],None):
            with self.assertRaises(ValueError):
                turn_scan.inspect(self.image,bad)
