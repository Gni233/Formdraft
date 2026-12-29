"""Synthetic eye anchors in the evaluated mesh and anatomical frame."""
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

import numpy as np

from dev import native_forms as forms


def face():
    def anchor(obj, *indices):
        return dict(object=obj, vertices=list(indices))

    return dict(object="A", frame="F", eye_z=0, eye_pairs={
        "pupil": [anchor("B", 0, 2), anchor("C", 0)],
        "inner": [anchor("A", 0), anchor("A", 1)],
        "outer": [anchor("A", 2), anchor("A", 3)],
    })


def source(points, matrix):
    mesh = SimpleNamespace(vertices=[SimpleNamespace(co=p) for p in points])
    evaluated = SimpleNamespace(matrix_world=matrix, is_evaluated=True,
                                to_mesh=Mock(return_value=mesh), to_mesh_clear=Mock())
    return SimpleNamespace(type="MESH", evaluated_get=Mock(return_value=evaluated))


def scene():
    # Local X points along world Y. Local +Z points along world -X.
    frame = np.array([[0., 0., -4., 7.], [2., 0., 0., 3.],
                      [0., -3., 0., 5.], [0., 0., 0., 1.]])
    shift = np.eye(4)
    shift[:3, 3] = [-3., 1., 2.]
    return {"F": source([], frame),
            "A": source([[-1, 0, 0], [1, 0, 0], [-5, 1, 1], [5, -1, 2]], frame),
            "B": source([[0, 0, 0], [0, 99, 0], [2, 2, 4]], frame @ shift),
            "C": source([[3, 6, 4]], np.eye(4))}


class EyePairConfig(unittest.TestCase):
    def test_optional_and_face_only(self):
        for spec in (dict(object="A", eye_z=0), dict(object="A", eye_z=0, eye_pairs={})):
            forms.validate({"face": spec})
            self.assertEqual(forms.read_eye_pairs({}, None, spec), {})
        forms.validate({"face": face(), "body": dict(object="D")})
        with self.assertRaises(ValueError):
            forms.validate({"body": dict(object="D", eye_pairs=face()["eye_pairs"])})

    def test_all_pairs_and_exactly_two_anchors_required(self):
        pairs = face()["eye_pairs"]
        for value in (False, [], {"pupil": pairs["pupil"]}, dict(pairs, extra=[]),
                      dict(pairs, pupil=None), dict(pairs, inner=pairs["inner"][:1]),
                      dict(pairs, outer=pairs["outer"] * 2)):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "eye_pairs"):
                forms.validate({"face": dict(face(), eye_pairs=value)})

    def test_explicit_nonempty_unique_nonnegative_integer_indices(self):
        for value in (None, 0, [], ["1"], [True], [1.0], [-1], [0, 0], [[1]]):
            spec = face()
            spec["eye_pairs"]["inner"][1]["vertices"] = value
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "inner"):
                forms.validate({"face": spec})

    def test_anchor_must_name_mesh_and_cannot_supply_coordinates(self):
        for value in (None, {}, [0], dict(object=" ", vertices=[0]),
                      dict(object="B", vertices=[0], xyz=[0, 0, 0])):
            spec = face()
            spec["eye_pairs"]["outer"][0] = value
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "outer"):
                forms.validate({"face": spec})


class EvaluatedEyePairs(unittest.TestCase):
    def test_shared_frame_distinct_world_transforms_and_average(self):
        objects, graph = scene(), object()
        result = forms.read_eye_pairs(objects, graph, face())
        # The nonconsecutive indices on B exclude a distant, unused vertex.
        np.testing.assert_allclose(result["pupil"], [[-4, 6, 16], [3, 1, 4]])
        np.testing.assert_allclose(result["inner"], [[-2, 0, 0], [2, 0, 0]])
        np.testing.assert_allclose(result["outer"], [[-10, 3, 4], [10, -3, 8]])
        for name in ("A", "B", "C"):
            evaluated = objects[name].evaluated_get.return_value
            evaluated.to_mesh.assert_called_once_with(preserve_all_data_layers=True, depsgraph=graph)
            evaluated.to_mesh_clear.assert_called_once_with()

    def test_default_frame_keeps_caller_order_without_eye_policy(self):
        spec = face()
        del spec["frame"]
        spec["eye_pairs"]["pupil"].reverse()
        result = forms.read_eye_pairs(scene(), None, spec)
        np.testing.assert_allclose(result["pupil"], [[3, 1, 4], [-4, 6, 16]])

    def test_bad_mesh_or_evaluation_does_not_fall_back_to_source(self):
        for error in ("missing", "wrong_type", "unevaluated", "frame"):
            objects = scene()
            if error == "missing":
                del objects["C"]
            elif error == "wrong_type":
                objects["C"].type = "EMPTY"
            else:
                key = "F" if error == "frame" else "C"
                objects[key].evaluated_get.return_value.is_evaluated = False
            with self.subTest(error=error), self.assertRaises(ValueError):
                forms.read_eye_pairs(objects, None, face())

    def test_out_of_range_and_nonfinite_coordinates_release_the_mesh(self):
        for error in ("index", "position"):
            objects, spec = scene(), face()
            evaluated = objects["A"].evaluated_get.return_value
            if error == "index":
                spec["eye_pairs"]["outer"][1]["vertices"] = [3, 4]
            else:
                evaluated.to_mesh.return_value.vertices[3].co = [1, 0, float("nan")]
            with self.subTest(error=error), self.assertRaises(ValueError):
                forms.read_eye_pairs(objects, None, spec)
            evaluated.to_mesh_clear.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
