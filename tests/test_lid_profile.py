"""Synthetic eyelids. No assumed eye shape, camera or asset dependency."""
from copy import deepcopy
import json
import math
import unittest

from dev import lid_profile as lid


CODE = 'eye.fissure.right'
P = [[0,5],[3,2],[6,1],[9,1],[12,1]]
SPEC = dict(layer='睑裂内缘',spans=[dict(stations=[1,3],kind='curve'),
                                 dict(stations=[3,5],kind='line',join='turn')])


def read(points=P, spec=SPEC, u=.15, observed=False):
    return lid.read(CODE,points,spec,u,observed=observed)


def compare(reference, before, after):
    return lid.compare(CODE,reference,before,after,reference['uncertainty_px'])


def tangent(c, end):
    a,b = c['controls'][-2:] if end else c['controls'][:2]
    v = complex(*b)-complex(*a)
    return v/abs(v)


class LidProfile(unittest.TestCase):
    def test_reusable_template_and_serializable(self):
        data = lid.template()
        data['spans'].append({})
        self.assertEqual(lid.template(),dict(layer='',spans=[]))
        points,spec = deepcopy(P),deepcopy(SPEC)
        ref = read(points,spec)
        self.assertEqual((P,SPEC),(points,spec))
        result = compare(ref,ref,ref)
        self.assertEqual(result['events'],[])
        self.assertEqual(json.loads(json.dumps([ref,result],allow_nan=False)),[ref,result])

    def test_exact_line_and_interpolation(self):
        ref = read()
        a,b,c = ref['curves']
        for piece in (a,b,c):
            i,j = piece['stations']
            self.assertEqual(lid.evaluate(piece['controls'],0),P[i-1])
            self.assertEqual(lid.evaluate(piece['controls'],1),P[j-1])
        self.assertEqual(c['controls'],[[6,1],[8,1],[10,1],[12,1]])
        self.assertEqual(ref['spans'][1]['arc_px'],6)
        self.assertAlmostEqual(abs(tangent(a,True)-tangent(b,False)),0)
        self.assertGreater(abs(tangent(b,True)-tangent(c,False)),.01)
        self.assertAlmostEqual(ref['turns'][1]['turn_deg'],math.degrees(math.atan(1/3)))

    def test_smooth_to_line_and_curve(self):
        for kind in ('line','curve'):
            s = deepcopy(SPEC)
            s['spans'][1].update(kind=kind,join='smooth')
            shapes = read(spec=s)['curves']
            for a,b in zip(shapes,shapes[1:]):
                self.assertAlmostEqual(abs(tangent(a,True)-tangent(b,False)),0)
        two_lines = dict(layer='边',spans=[dict(stations=p,kind='line') for p in ([1,3],[3,5])])
        with self.assertRaisesRegex(ValueError,'smooth'):
            read([[0,4],[2,2],[4,0],[6,0],[8,0]],two_lines)

    def test_line_remeasured_as_curve(self):
        bow = P[:3]+[[9,0],P[4]]
        with self.assertRaisesRegex(ValueError,'离弦'):
            read(bow)
        r,b,a = read(),read(observed=True),read(bow,observed=True)
        self.assertEqual(a['spans'][1]['fit_kind'],'curve')
        self.assertEqual(a['curves'][-1]['controls'][0],bow[3])
        result = compare(r,b,a)
        self.assertEqual(result['spans'][1]['bow_px'],[0,0,-1])
        self.assertEqual({e['kind'] for e in result['events']},{'bow','turn'})
        self.assertEqual(compare(r,a,b)['events'],[])
        self.assertGreater(a['spans'][1]['arc_px'],a['spans'][1]['sampled_px'])

    def test_low_sag_preserves_raw_evidence(self):
        p = P[:3]+[[9,1.1],P[4]]
        r,a = read(p),read(p,observed=True)
        self.assertAlmostEqual(r['spans'][1]['fit_error_px'],.1)
        self.assertEqual(a['spans'][1]['fit_error_px'],0)
        self.assertEqual(compare(r,a,a)['events'],[])

    def test_extension_without_bending(self):
        spec = dict(layer='下缘',spans=[dict(stations=[1,3],kind='line')])
        r = read([[0,0],[5,0],[10,0]],spec)
        a = read([[0,0],[5,0],[15,0]],spec,observed=True)
        self.assertEqual([e['kind'] for e in compare(r,r,a)['events']],['chord'])
        # A very large translation leaves the local length calculation unchanged.
        shift = read([[x+10**12,y-10**12] for x,y in P])
        self.assertEqual(shift['spans'][0]['arc_px'],read()['spans'][0]['arc_px'])

    def test_two_straight_segments_with_an_authored_corner(self):
        spec = dict(layer='下缘',spans=[dict(stations=[1,3],kind='line'),
                                      dict(stations=[3,5],kind='line',join='turn')])
        r = read([[0,2],[1,1],[2,0],[3,0],[4,0]],spec)
        self.assertEqual(len(r['curves']),2)
        self.assertAlmostEqual(r['turns'][1]['turn_deg'],45)
        reversed_points = [[0,2],[1,1],[2,0],[5,0],[4,0]]
        with self.assertRaisesRegex(ValueError,'折返'):
            read(reversed_points,spec)
        a = read(reversed_points,spec,observed=True)
        self.assertIn('reversal',[e['kind'] for e in compare(r,r,a)['events']])

    def test_continuous_arc_and_shifted_peak(self):
        spec = dict(layer='下缘',spans=[dict(stations=[1,5],kind='curve')])
        p = [[0,2],[5,5],[10,4],[15,3],[20,2]]
        moved = [[0,2],[5,3],[10,4],[15,5],[20,2]]
        r,a = read(p,spec),read(moved,spec,observed=True)
        self.assertTrue(all(c['kind']=='curve' for c in r['curves']))
        diff = compare(r,r,a)
        self.assertEqual(diff['spans'][0]['bow_px'],[3,3,3])
        self.assertEqual([e['stations'][1] for e in diff['events'] if e['kind']=='bow'],[2,4])
        self.assertEqual(diff['spans'][0]['offset_delta_px'],[[0,-2],[0,0],[0,2]])

    def test_unknowns_never_interpolated(self):
        for k in ('gap','uncertain'):
            spec = dict(layer='边',spans=[dict(stations=[1,3],kind='curve'),
                                        dict(stations=[3,4],kind=k,reason='看不清'),
                                        dict(stations=[4,6],kind='curve')])
            r = read(P+[[15,2]],spec)
            self.assertEqual([t['station'] for t in r['turns']],[2,5])
            self.assertEqual([c['stations'] for c in r['curves']],[[1,2],[2,3],[4,5],[5,6]])
            self.assertNotIn('arc_px',r['spans'][1])
            self.assertEqual([e['kind'] for e in compare(r,r,r)['events']],[k])
        unknown = dict(layer='边',spans=[dict(stations=[1,5],kind='uncertain',reason='像素不足')])
        self.assertFalse(read(spec=unknown)['curves'])

    def test_similarity_and_reflection(self):
        source = read()
        for sign in (-1,1):
            def transform(p):
                v = complex(p[0],p[1]*sign)*complex(3,4)+complex(17,21)
                return [v.real,v.imag]
            target = read([transform(p) for p in P],u=.75)
            for a,b in zip(source['curves'],target['curves']):
                self.assertAlmostEqual(b['arc_px'],a['arc_px']*5)
                for x,y in zip(a['controls'],b['controls']):
                    self.assertAlmostEqual(math.dist(transform(x),y),0)
            for a,b in zip(source['turns'],target['turns']):
                self.assertAlmostEqual(b['turn_deg'],sign*a['turn_deg'])
                self.assertAlmostEqual(b['error_deg'],a['error_deg'])
            self.assertAlmostEqual(target['spans'][0]['bow_px'],5*sign*source['spans'][0]['bow_px'])

    def test_wrapping_and_unresolved_angles(self):
        spec = dict(layer='下缘',spans=[dict(stations=[1,3],kind='curve')])
        left = read([[20,0],[10,0],[0,.01]],spec)
        right = read([[20,0],[10,0],[0,-.01]],spec,observed=True)
        self.assertEqual(compare(left,left,right)['events'],[])
        short = read([[0,1],[.15,1],[10,0]],spec)
        self.assertIsNone(short['turns'][0]['error_deg'])
        self.assertIsNone(compare(short,short,short)['turns'][0]['turn_limit_deg'])

    def test_curve_length_and_3d_projection(self):
        c = read()['curves'][0]
        flat = c['controls']
        lifted = [[x*2,y_depth,14-y*2] for (x,y),y_depth in zip(flat,[1,1.5,2,2.1])]
        line = [lid.evaluate(flat,i/1000) for i in range(1001)]
        length = sum(math.dist(a,b) for a,b in zip(line,line[1:]))
        self.assertAlmostEqual(length,c['arc_px'],places=5)
        for i in range(11):
            x,_,z = lid.evaluate(lifted,i/10)
            self.assertAlmostEqual(math.dist([x/2,(14-z)/2],line[100*i]),0)

    def test_invalid_input(self):
        for u in (0,-1,False,None,math.nan,math.inf):
            with self.assertRaises(ValueError):
                read(u=u)
        for p in ([],[P[0],P[0],*P[2:]],[[1,math.inf],*P[1:]],[[True,1],*P[1:]]):
            with self.assertRaises(ValueError):
                read(p)
        for change in (dict(stations=[4,5]),dict(stations=[3,4]),dict(stations=[3,6]),
                       dict(kind='gap',reason='断'),dict(kind='uncertain'),dict(join='soft'),
                       dict(kind='circle'),dict(stations=[True,5])):
            spec = deepcopy(SPEC)
            spec['spans'][1].update(change)
            with self.assertRaises(ValueError):
                read(spec=spec)
        for other in (read(spec=dict(SPEC,layer='睫线')),read(u=.3)):
            with self.assertRaises(ValueError):
                compare(read(),read(),other)


if __name__ == '__main__':
    unittest.main()
