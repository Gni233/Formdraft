"""Synthetic checks for the Blender probe's selection, framing and section math."""
from io import BytesIO
import math
import unittest

import numpy as np
from PIL import Image, PngImagePlugin

from dev import native_forms as forms


def box():
    base = np.array([[-2., -1., 0.], [2., -1., 0.], [2., 1., 0.], [-2., 1., 0.]])
    vertices = np.vstack((base, base + [0., 0., 4.]))
    faces = [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7)]
    for i in range(4):
        j = (i+1) % 4
        faces.extend([(i, j, j+4), (i, j+4, i+4)])
    return vertices, np.array(faces)


def profile(xs, ys):
    return [forms.section(np.array([[[-x, y], [x, y]]]), z, {"front": 0})
            for z, (x, y) in enumerate(zip(xs, ys))]


class Selection(unittest.TestCase):
    def test_png_retains_samples_without_source_stamps(self):
        buffer = BytesIO()
        info = PngImagePlugin.PngInfo()
        info.add_text("File", "A")
        info.add_itxt("Date", "B")
        info.add_text("Frame", "C", zip=True)
        image = Image.new("RGB", (2, 2), (90, 90, 90))
        image.save(buffer, format="PNG", pnginfo=info)
        clean = forms.png_without_stamps(buffer.getvalue())
        with Image.open(BytesIO(clean)) as result:
            self.assertEqual(result.tobytes(), image.tobytes())
            self.assertFalse(result.text)
        self.assertEqual(forms.png_without_stamps(clean), clean)
        with self.assertRaises(ValueError):
            forms.png_without_stamps(clean[:-1])

    def test_explicit_filters_and_repeated_slots(self):
        forms.validate({"face": {"object": "A", "eye_z": 0, "material": "B"},
                        "body": {"object": "C", "frame": "D", "opposite": True,
                                 "vertex_group": ["E", "F"], "min_weight": 0.3}})
        forms.validate({"body": {"object": "A", "vertex_group": "B", "material": 0}})
        self.assertEqual(forms._slot(["A", "A", "B"], "B"), 2)
        self.assertEqual(forms._slot(["A", "A"], 0), 0)
        for value in ("A", "C", 2, 3):
            with self.assertRaises(ValueError):
                forms._slot(["A", "A", ""], value)

    def test_bad_selection_cannot_fall_back_to_whole_surface(self):
        for spec in ({"vertex_groups": ["A"]}, {"vertex_group": ["A", "A"]},
                     {"vertex_group": []}, {"material": True}, {"material": -1},
                     {"vertex_group": "A", "min_weight": 0}, {"min_weight": 0.5},
                     {"opposite": "false"}, {"frame": ""}):
            with self.subTest(spec=spec), self.assertRaises(ValueError):
                forms.validate({"body": dict(object="M", **spec)})
        for value in (None, True, math.nan, math.inf):
            with self.assertRaises(ValueError):
                forms.validate({"face": dict(object="M", eye_z=value)})
        with self.assertRaises(ValueError):
            forms.validate({})


class Orientation(unittest.TestCase):
    def test_rotation_and_translation_removed_but_scale_retained(self):
        frame = np.array([[0., -3., 0., 7.], [0., 0., -4., -5.],
                          [2., 0., 0., 3.], [0., 0., 0., 1.]])
        shift = np.eye(4)
        shift[:3, 3] = [1., 3., -2.]
        points = np.array([[0., 0., 0.], [1., 2., 5.]])
        out, scale, flipped = forms.aligned(points, frame @ shift, frame)
        np.testing.assert_allclose(out, [[2., 9., -8.], [4., 15., 12.]])
        self.assertFalse(flipped)
        self.assertEqual(scale, 4.)

    def test_parent_shear_eye_plane_and_world_distance(self):
        frame = np.array([[1., 0., 0., 0.], [0., 2., 0., 0.],
                          [1., 1., 3., 0.], [0., 0., 0., 1.]])
        points = np.array([[0., 0., 2.], [2., 1., 2.]])
        out, scale, _ = forms.aligned(points, frame, frame)
        np.testing.assert_allclose(out[:, 2], 2. * scale)
        self.assertAlmostEqual(math.dist(*out), math.sqrt(17.))
        mirror = np.diag([-1., 1., 1., 1.])
        self.assertTrue(forms.aligned(points, mirror, np.eye(4))[2])
        frame[2, 2] = 0
        with self.assertRaises(ValueError):
            forms.aligned(points, frame, frame)

    def test_turn_fits_even_when_diagonal_exceeds_front_and_side(self):
        points, _ = box()
        angles = dict(forms.ANGLES, reverse=45)
        centre, span = forms.framing(points, angles)
        self.assertGreater(span, 4.4)
        self.assertTrue((np.abs(points[:, 2] - centre[2]) < span/2).all())
        for yaw in angles.values():
            u = (points - centre)[:, :2] @ forms.direction(yaw)
            self.assertLess(np.abs(u).max(), span/2)

    def test_optional_reverse_angles_have_identical_crops(self):
        points = np.array([[-2., -2., 0.], [2., 2., 1.], [1., 0., 1.]])
        _, four = forms.framing(points, forms.ANGLES)
        _, extra = forms.framing(points, dict(forms.ANGLES, reverse=45))
        self.assertAlmostEqual(four, extra)
        self.assertGreater(four, 4 * math.sqrt(2))


class Sections(unittest.TestCase):
    def test_interpolate_triangle_edges_and_omit_coplanar_faces(self):
        triangles = np.array([[[0., 0., 0.], [4., 0., 2.], [0., 2., 2.]],
                              [[0., 0., 1.], [1., 0., 1.], [0., 1., 1.]]])
        np.testing.assert_allclose(forms.cut(triangles, 1.), [[[2., 0.], [0., 1.]]])
        self.assertEqual(forms.cut(triangles, 0.).shape, (0, 2, 2))
        self.assertEqual(forms.cut(triangles, 2.).shape, (1, 2, 2))

    def test_true_extrema_ties_and_no_invented_alerts(self):
        xyz, faces = box()
        report = forms.measure(xyz, faces, 1.5, forms.ANGLES)
        self.assertEqual(report["boundary_edges"], 0)
        self.assertEqual(report["alerts"], [])
        row = report["sections"][63]
        self.assertEqual(row["z"], 1.5)
        self.assertEqual(row["segments"], 8)
        supports = row["supports"]
        self.assertEqual(supports["front"]["left"]["y_range"], [-1., 1.])
        self.assertAlmostEqual(supports["turn"]["right"]["u"], 3 / math.sqrt(2))
        self.assertEqual(supports["turn"]["right"]["xy"], [2., -1.])
        self.assertAlmostEqual(supports["side"]["left"]["u"], -1.)
        self.assertEqual(len(forms.measure(xyz, faces, None, forms.ANGLES)["sections"]), 95)
        with self.assertRaises(ValueError):
            forms.measure(xyz, faces, 5., forms.ANGLES)

    def test_open_cut_does_not_diagnose_rim_as_surface(self):
        xyz, faces = box()
        result = forms.measure(xyz, faces[:-2], None, {"front": 0})
        self.assertEqual(result["boundary_edges"], 4)
        edges = result["sections"][5]["supports"]["front"]
        self.assertTrue(edges["left"]["boundary"])
        self.assertFalse(edges["right"]["boundary"])

    def test_two_distinct_diagnostics_and_a_gap(self):
        rows = profile([2., 2., 2., 3., 4.], [0., 1., 2., -3., -2.])
        alerts = forms.diagnostics(rows, {"front": 0})
        right = {a["kind"]: a for a in alerts if a["edge"] == "right"}
        self.assertEqual(right["slope_change"]["section"], 2)
        self.assertEqual(right["slope_change"]["turn_deg"], 45.)
        self.assertEqual(right["support_shift"]["section"], 2)
        self.assertEqual(right["support_shift"]["delta_y"], -5.)
        rows[2]["supports"].clear()
        self.assertEqual(forms.diagnostics(rows, {"front": 0}), [])
        self.assertEqual(forms._gap([-3., 2.], [1., 4.]), 0.)

    def test_constant_depth_drift_is_not_a_switch(self):
        rows = profile([2.] * 5, [0., 1., 2., 3., 4.])
        self.assertEqual(forms.diagnostics(rows, {"front": 0}), [])


if __name__ == "__main__":
    unittest.main()
