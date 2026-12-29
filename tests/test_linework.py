"""Known display pixels, not captures of a production character."""
from copy import deepcopy
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image, ImageDraw

from dev import linework as lw


# x center of the marked region, left background, right background, stroke
BANDS = dict(face=(28, 225, 175, 15), skin=(72, 180, 150, 240),
             hair_outer=(116, 255, 84, 16), hair_inner=(160, 75, 42, 210),
             outfit=(204, 188, 188, 48))


def gray(value):
    return (value,) * 3


def board(changes=None):
    im = Image.new('RGB', (236, 140), 'white')
    draw = ImageDraw.Draw(im)
    for k, (x, left, right, ink) in BANDS.items():
        draw.rectangle((x - 20, 20, x, 120), fill=gray(left))
        draw.rectangle((x + 1, 20, x + 20, 120), fill=gray(right))
        width, value = (changes or {}).get(k, (6, ink))
        if width:
            start = x + 1 - width // 2
            draw.rectangle((start, 20, start + width - 1, 120), fill=gray(value))
    return im


def plan():
    spec = lw.template()
    spec.update(style='ink', source='inputs/lines.png', native_method='原生曲面带',
                export_method='带状网格和嵌入贴图', scale='上方 AB 和左下 C',
                axis=[[10, 8], [210, 8]], witness=[10, 130])
    for k, (x, left, _, ink) in BANDS.items():
        spec['regions'][k].update(kind='dark' if ink < left else 'light',
                                  where=k + ' 中段两站',
                                  cuts=[[[x - 14.5, y], [x + 15.5, y]] for y in (42, 70)])
    return spec


def review(spec):
    result = lw.remeasure(spec)
    result.update(after='native.png', export='glb.png',
                  native_note='同尺原生渲染', export_note='测试查看器重开交换件')
    for phase in ('after', 'export'):
        result[phase + '_axis'] = deepcopy(spec['axis'])
        result[phase + '_witness'] = deepcopy(spec['witness'])
        for k, region in result['regions'].items():
            region[phase] = deepcopy(spec['regions'][k]['cuts'])
    return result


def transform(r, phase, fn):
    r[phase + '_axis'] = [fn(*p) for p in r[phase + '_axis']]
    r[phase + '_witness'] = fn(*r[phase + '_witness'])
    for item in r['regions'].values():
        item[phase] = [[fn(*p) for p in line] for line in item[phase]]


class VisibleStrokes(unittest.TestCase):
    def setUp(self):
        self.s = plan()
        self.r = review(self.s)
        self.images = {'inputs/lines.png': board(), 'native.png': board(), 'glb.png': board()}

    def check(self):
        return lw.compare(self.s, self.r, self.images.__getitem__)

    def test_independent_half_heights_and_both_polarities(self):
        report = self.check()
        self.assertEqual(report['blockers'], [])
        json.dumps(report, allow_nan=False)
        for k, (x, left, right, ink) in BANDS.items():
            for phase in ('source', 'after', 'export'):
                for i, row in enumerate(report['regions'][k][phase]):
                    self.assertEqual(row['status'], 'dark' if left > ink else 'light')
                    self.assertEqual(row['width_px'], 6)
                    self.assertEqual(row['contrast'], min(abs(left - ink), abs(right - ink)))
                    self.assertEqual(row['half_xy'], [[x - 2.5, 42 + i * 28], [x + 3.5, 42 + i * 28]])
                    self.assertGreaterEqual(row['error_px'], .5)

    def test_scale_and_rotation_do_not_change_visible_width(self):
        self.images['native.png'] = board().resize((472, 280), Image.Resampling.NEAREST)
        transform(self.r, 'after', lambda x, y: [2 * x + .5, 2 * y + .5])
        self.images['glb.png'] = board().transpose(Image.Transpose.ROTATE_90)
        transform(self.r, 'export', lambda x, y: [y, 235 - x])
        report = self.check()
        self.assertEqual(report['blockers'], [])
        hair = report['regions']['hair_outer']
        self.assertEqual(hair['after'][0]['width_px'], 12)
        self.assertEqual(hair['after'][0]['width_ref_px'], 6)
        self.assertEqual(hair['export'][0]['vs_after']['width_ratio'], 1)

    def test_loss_only_on_second_station_in_reopened_file(self):
        missing = board({'hair_outer': (0, 0)})
        self.images['glb.png'].paste(missing.crop((96, 60, 137, 80)), (96, 60))
        report = self.check()
        self.assertEqual(len(report['blockers']), 1)
        self.assertIn('hair_outer export #2', report['blockers'][0])
        row = report['regions']['hair_outer']['export'][1]
        self.assertEqual(row['status'], 'none')
        self.assertIsNone(row['width_px'])

    def test_antialiased_diagonal_against_unequal_backgrounds(self):
        # Analytic 4 px strip tilted 37 degrees. Sample both directions.
        angle = math.radians(37)
        u, v = math.cos(angle), math.sin(angle)
        im = Image.new('RGB', (60, 60))
        for x in range(60):
            for y in range(60):
                dist = (x - 30.25) * u + (y - 30.5) * v
                cover = max(0., min(1., 2.5 - abs(dist)))
                bg = 230 if dist < 0 else 120
                im.putpixel((x, y), gray(round(bg + (20 - bg) * cover)))
        cut = [[30.25 + d * u, 30.5 + d * v] for d in (-14, 14)]
        for directed in (cut, cut[::-1]):
            row = lw._scan(lw._luma(im), im.size, directed, 1)
            self.assertEqual(row['status'], 'dark')
            self.assertAlmostEqual(row['width_px'], 4, delta=.2)
            self.assertAlmostEqual(row['contrast'], 100, delta=1)

    def test_loss_in_native_and_polarity_change_in_export(self):
        self.images['native.png'] = board({'face': (0, 0)})
        self.images['glb.png'] = board({'skin': (6, 10)})
        msg = ' '.join(self.check()['blockers'])
        self.assertIn('face after #1', msg)
        self.assertIn('skin export #1', msg)
        self.assertIn('dark', msg)

    def test_reference_and_native_are_separate_guards(self):
        self.images['native.png'] = board({'face': (8, 15), 'skin': (2, 240)})
        self.images['glb.png'] = board({'face': (4, 15), 'outfit': (6, 138)})
        report = self.check()
        msg = ' '.join(report['blockers'])
        self.assertIn('skin after #1/source 可见线宽', msg)
        self.assertIn('face export #1/after 可见线宽', msg)
        self.assertNotIn('face export #1/source', msg)
        self.assertIn('outfit export #1/source 较弱一侧', msg)

    def test_no_ink_has_to_be_explicit(self):
        decl = dict(style='none', reason='合成流程题，没有角色描线')
        def forbidden(name):
            self.fail(name)
        self.assertEqual(lw.compare(decl, lw.remeasure(decl), forbidden)['blockers'], [])
        for bad in (lw.template(), dict(style='none'), dict(self.s, **decl)):
            with self.assertRaises(ValueError):
                lw.survey(bad, forbidden)
        with self.assertRaises(ValueError):
            lw.compare(decl, self.r, forbidden)

    def test_visible_but_unlined_and_missing_region_are_distinct(self):
        self.s['regions']['hair_inner'] = dict(kind='absent', where='短发平面无分束')
        self.s['regions']['outfit']['kind'] = 'none'
        self.r = review(self.s)
        self.images['inputs/lines.png'] = self.images['native.png'] = board({'outfit': (0, 0)})
        report = self.check()
        self.assertNotIn('export', report['regions']['hair_inner'])
        self.assertIn('outfit export #1', report['blockers'][0])
        self.images['inputs/lines.png'] = board()
        with self.assertRaisesRegex(ValueError, 'outfit source'):
            self.check()

    def test_single_pixel_weak_and_broad_shading_are_unresolved(self):
        self.images['glb.png'] = board({'skin': (1, 240), 'face': (6, 166)})
        for x in range(189, 221):
            y = round(188 - 110 * max(0, 1 - abs(x - 204.5) / 10))
            self.images['glb.png'].putpixel((x, 42), gray(y))
        report = self.check()
        for k in ('skin', 'face', 'outfit'):
            self.assertEqual(report['regions'][k]['export'][0]['status'], 'unresolved')
        self.assertIn('渐暗', report['regions']['outfit']['export'][0]['reason'])
        self.images['inputs/lines.png'] = self.images['glb.png']
        with self.assertRaisesRegex(ValueError, '对比'):
            self.check()

    def test_tangent_inside_added_stroke_cannot_certify_no_ink(self):
        self.s['regions']['outfit']['kind'] = 'none'
        self.images['inputs/lines.png'] = self.images['native.png'] = board({'outfit': (0, 0)})
        self.r['regions']['outfit']['export'][0] = [[204.5, 27], [204.5, 57]]
        report = self.check()
        row = report['regions']['outfit']['export'][0]
        self.assertEqual(row['status'], 'unresolved')
        self.assertEqual(row['direction_change_deg'], 90)
        self.assertIn('outfit export #1', report['blockers'][0])

    def test_reversed_normal_is_valid_but_scale_and_unstable_bounds_are_not(self):
        self.r['regions']['face']['after'][0].reverse()
        self.assertEqual(self.check()['blockers'], [])
        self.r['regions']['face']['after'][0] = [[22.5, 42], [34.5, 42]]
        with self.assertRaisesRegex(ValueError, '取样窗长度'):
            self.check()
        self.r = review(self.s)
        self.images['glb.png'].putpixel((15, 42), gray(80))
        self.assertIn('底色', self.check()['blockers'][0])

    def test_cut_along_edge_or_through_two_lines_is_not_width(self):
        self.r['regions']['face']['after'][0] = [[18.5, 32], [38.5, 52]]
        ImageDraw.Draw(self.images['glb.png']).rectangle((165, 32, 168, 55), fill=gray(210))
        report = self.check()
        self.assertIn('法向', report['regions']['face']['after'][0]['reason'])
        self.assertIn('双线', report['regions']['hair_inner']['export'][0]['reason'])

    def test_malformed_or_unregistered_stations_do_not_pass(self):
        for name, cut in [('偏离', [[13.5, 70], [43.5, 70]]),
                          ('偏离', [[13.5, 52], [43.5, 52]]),
                          ('超出', [[-10, 32], [21, 32]]),
                          ('超出', [[math.nan, 42], [44, 42]])]:
            self.r['regions']['face']['export'][0] = cut
            with self.assertRaisesRegex(ValueError, name):
                self.check()
        self.r = review(self.s)
        self.r['export_witness'][1] -= 5
        with self.assertRaisesRegex(ValueError, '第三点'):
            self.check()
        self.r = review(self.s)
        self.r['regions']['face']['export'].pop()
        with self.assertRaisesRegex(ValueError, '法向'):
            self.check()

    def test_source_plan_and_paths_required(self):
        for key in ('source', 'scale', 'native_method', 'export_method', 'regions', 'witness', 'axis'):
            bad = deepcopy(self.s)
            del bad[key]
            with self.assertRaises(ValueError, msg=key):
                lw.survey(bad, self.images.__getitem__)
        for name in ('native.png', 'inputs/lines.png', '../glb.png', '/abs.png', 'C:/x.png'):
            self.r['export'] = name
            with self.assertRaises(ValueError, msg=name):
                self.check()
        self.r = review(self.s)
        self.s['regions']['face']['cuts'][1] = deepcopy(self.s['regions']['face']['cuts'][0])
        with self.assertRaisesRegex(ValueError, '重复'):
            self.check()

    def test_workflow_requires_current_file_independent_capture_and_final_native(self):
        import cw
        from dev import guided
        with TemporaryDirectory() as tmp:
            w = Path(tmp).resolve()
            (w / 'inputs').mkdir()
            (w / 'staging').mkdir()
            source = self.s['source']
            board().save(w / source)
            cw.dump(w / 'brief.json', dict(references={source: cw.digest(w / source)}))
            glb = w / 'staging/character.glb'
            glb.write_bytes(b'Synthetic digest input only, no scene')
            self.r['glb_sha256'] = cw.digest(glb)
            packet = dict(linework=self.s)
            record = dict(linework=self.r, before='old.png', after='native.png', other_view='side.png')
            board({'face': (2, 15)}).save(w / 'old.png')
            board({'face': (8, 15)}).save(w / 'side.png')
            board({'face': (4, 15)}).save(w / 'native.png')
            board({'face': (4, 15), 'skin': (6, 232)}).save(w / 'glb.png')
            self.assertFalse(guided.stroke_report(w, packet, record)['blockers'])
            self.r['after'] = 'old.png'
            with self.assertRaisesRegex(ValueError, 'whole.after'):
                guided.stroke_report(w, packet, record)
            self.r['after'] = 'native.png'
            self.r['export'] = 'side.png'
            with self.assertRaisesRegex(ValueError, '独立'):
                guided.stroke_report(w, packet, record)
            self.r['export'] = 'glb.png'
            glb.write_bytes(b'Another revision')
            with self.assertRaisesRegex(ValueError, 'glb_sha256'):
                guided.stroke_report(w, packet, record)


if __name__ == '__main__':
    unittest.main()
