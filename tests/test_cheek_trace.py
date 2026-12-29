"""Synthetic strokes only. A measured turn is not an aesthetic decision."""
import json
import unittest
from copy import deepcopy

from dev import cheek_trace as ct


LEFT = 'head.cheek.left'
RIGHT = 'head.cheek.right'
PATH = [[24,25], [25,27], [28,30], [30,34], [34,39], [38,43], [43,46]]
SIZE = (800,800)


def edge(path, side=1, kind='ink_inner'):
    probes = [[i, [x+2*side,y], [x,y], [x-2*side,y]]
              for i,(x,y) in enumerate(path, 1) if i in (1,len(path))]
    return dict(kind=kind, entry='hair', exit='free', probes=probes)


def sample(path=PATH, code=LEFT, kind='ink_inner'):
    return ct.read(code, path, edge(path, 1 if code==LEFT else -1, kind), SIZE, 1)


class CheekTrace(unittest.TestCase):
    def test_inner_edge_is_not_ink_midpoint_even_with_large_uncertainty(self):
        ref = sample()
        first = ref['probes'][0]
        self.assertEqual((first['middle_dx_px'], first['outer_dx_px']), (-1,-2))
        for shift in (-1, -2):
            wrong = deepcopy(PATH)
            wrong[0][0] += shift
            with self.assertRaisesRegex(ValueError, '肤墨内缘'):
                ct.read(LEFT, wrong, edge(PATH), SIZE, 3)
        with self.assertRaisesRegex(ValueError, '左右'):
            ct.read(RIGHT, PATH, edge(PATH), SIZE, 1)
        self.assertNotIn('ink_span_px', sample(kind='plain')['probes'][0])

    def test_distinct_directed_samples_and_fresh_coordinates(self):
        data = edge(PATH)
        self.assertEqual(ct.remeasure(data)['probes'], [[1,[],[],[]],[7,[],[],[]]])
        original = deepcopy(PATH)
        snapshot = ct.read(LEFT, original, data, SIZE, 1)
        original[1][0] += 1
        data['probes'][0][1][0] += 1
        self.assertEqual(snapshot, sample())
        for probes in ([], data['probes'][:1], data['probes'][:1]*2,
                       [[True, [26,25], [24,25], [22,25]], data['probes'][1]]):
            with self.assertRaises(ValueError):
                ct.read(LEFT, PATH, dict(data, probes=probes), SIZE, 1)
        with self.assertRaises(ValueError):
            ct.read(LEFT, PATH, ct.template(), SIZE, 1)

    def test_first_short_turn_changes_below_point_uncertainty(self):
        ref = sample()
        almost = sample([PATH[0], [25.55,27], *PATH[2:]])
        out = ct.compare(LEFT, ref, ref, almost, 1)
        json.dumps(out, allow_nan=False)
        self.assertEqual(len(out['stations']), len(PATH))
        event, = out['events']
        self.assertEqual((event['kind'], event['zone'], event['station']), ('short_turn','entry',2))
        self.assertAlmostEqual(event['turns_deg'][0], 18.43495, places=4)
        self.assertAlmostEqual(event['turns_deg'][2], 1.46168, places=4)
        self.assertTrue(event['weak'])
        self.assertEqual(ct.compare(LEFT, ref, almost, ref, 1)['events'], [])

    def test_profile_keeps_entry_even_when_main_turn_is_in_the_middle(self):
        from dev import comparison
        method = dict(focus=LEFT, landmarks=list('abcdefg'), uncertainty_px=1, axis=[[10,8],[60,8]])
        arc = dict(turn=[4,5], layer='skin', basis='observed', volume='planar test')
        p = dict(method=method, focus={LEFT:dict(path=PATH, arc=arc, edge=edge(PATH))})
        comparison.calibrate(p, SIZE)
        samples = comparison.remeasure(p)
        for name, path in [('before', PATH), ('after', [PATH[0],[25.55,27],*PATH[2:]])]:
            samples[name].update(path=path, edge=edge(path), axis=method['axis'], layer='skin')
        out = comparison.compare(p, dict(remeasure=samples), dict(before=SIZE,after=SIZE))
        self.assertEqual(out['turns']['reference'], out['turns']['after'])
        self.assertEqual(out['outside'], [])
        self.assertEqual(out['edge']['events'][0]['station'], 2)

    def test_mirror_sign_and_last_turn(self):
        right = sample([[100-x,y] for x,y in PATH], RIGHT)
        a, b = sample()['stations'][1], right['stations'][1]
        self.assertAlmostEqual(a['turn_deg'], -b['turn_deg'])
        self.assertAlmostEqual(a['sag_px'], b['sag_px'])
        self.assertEqual(right['probes'][0]['outer_dx_px'], 2)
        ref = sample()
        flat_end = sample([*PATH[:-2], [38.5,42.5], PATH[-1]])
        self.assertEqual(ct.compare(LEFT, ref, ref, flat_end, 1)['events'][-1]['zone'], 'exit')

    def test_rolled_double_size_image_returns_to_source_pixels(self):
        def project(p):
            return [2*p[1]+5, 700-2*p[0]]
        data = edge(PATH)
        data['probes'] = [[i, *map(project,points)] for i,*points in data['probes']]
        raw = ct.read(LEFT, list(map(project,PATH)), data, SIZE, 2)
        self.assertEqual(raw['probes'][0]['ink_span_px'], 4)
        matrices = {k:[0,.5,-.5,0,350,-2.5] for k in ('before','after')}
        out = ct.compare(LEFT, sample(), raw, raw, 1, matrices=matrices)
        self.assertEqual(out['after']['path'], PATH)
        self.assertEqual(out['after']['probes'][0]['ink_span_px'], 2)
        self.assertEqual(out['events'], [])
        for matrix in ([-1,0,0,1,0,0], [2,0,0,1,0,0], [0]*6):
            with self.assertRaises(ValueError):
                ct.compare(LEFT, sample(), raw, raw, 1, matrices=dict(matrices, after=matrix))

    def test_unknown_mask_change_or_gray_never_proves_visible_width(self):
        ref = sample()
        gap = ct.read(LEFT, [], dict(kind='unknown', probes=[], reason='发梢与颈影重合'), SIZE, 1)
        self.assertFalse(gap['stations'])
        for candidate in (gap, sample(kind='gray'), dict(ref, entry='shadow'), dict(ref, exit='neck')):
            out = ct.compare(LEFT, ref, ref, candidate, 1)
            self.assertFalse(out['comparable'])
            self.assertTrue(out['events'])
            self.assertFalse(out['stations'])
        fragment = sample(PATH[:2])
        short = ct.compare(LEFT, fragment, fragment, fragment, 1)
        self.assertEqual(short['events'][0]['kind'], 'short_fragment')
        self.assertTrue(all(row['turn_deg'] is None for row in fragment['stations']))

    def test_plain_fixture_does_not_grow_a_false_end_turn(self):
        def line(d):
            return sample([[20+x,20+15*i] for i,x in enumerate((0,1,2,3,5+d,4,3,2,1))], kind='plain')
        self.assertEqual(ct.compare(LEFT, line(0), line(4), line(1), 1)['events'], [])
        self.assertTrue(ct.compare(LEFT, line(0), line(1), line(5), 1)['events'])
