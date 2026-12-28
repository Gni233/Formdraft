"""Bound a moving triangle surface against a stationary 1-Lipschitz distance.
See surface-path.zh-CN.md for the assumptions and callback contract.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict
import json
import math
from typing import Callable

import numpy as np

if __package__:
    from .path_clearance import (Ball, Key, _Arc, _angle, _label, _lerp, _number,
                                 _positive, _vector, ball_obstacles)
else:
    from path_clearance import (Ball, Key, _Arc, _angle, _label, _lerp, _number,
                                _positive, _vector, ball_obstacles)


def _mesh(triangles):
    # Keep non-numeric input from being silently coerced to coordinates.
    data = np.asarray(triangles)
    if (data.ndim != 3 or data.shape[1:] != (3, 3) or not len(data)
            or data.dtype.kind not in 'iuf'):
        raise ValueError("supply a nonempty numeric triangle array (N, 3, 3)")
    data = data.astype(float, copy=True)
    if not np.isfinite(data).all():
        raise ValueError("triangle coordinates must be finite")
    return data


def _xyz(value):
    if isinstance(value, np.ndarray):
        value = value.tolist()
    return _vector(value)


class _Cluster:
    """The centre of the bounding ball is always a point on a real face.

    Pick a centroid near the box centre. For a lone right or obtuse triangle
    the midpoint of the longest edge gives its smallest enclosing ball.
    The centre's barycentric coordinates refer to the unsplit input triangle.
    """
    __slots__ = ("ids", "weights", "point", "index", "radius", "children", "bary")

    def __init__(self, mesh, ids, weights=None):
        self.ids = ids
        self.children = None
        self.weights = weights
        self.bary = np.full(3, 1.0/3.0)
        if len(ids) > 1:
            tri = mesh[ids]
            box = .5 * (tri.min(axis=(0, 1)) + tri.max(axis=(0, 1)))
            d = tri.mean(axis=1) - box
            self.index = int(ids[np.argmin(np.einsum("ij,ij->i", d, d))])
        else:
            self.index = int(ids[0])
            tri = mesh[self.index]
            if weights is not None:
                tri = weights @ tri
            edges = tri[[1, 2, 0]]-tri[[2, 0, 1]]
            lengths = np.einsum("ij,ij->i", edges, edges)
            opposite = int(lengths.argmax())
            if 2*lengths[opposite] >= lengths.sum():
                self.bary.fill(.5)
                self.bary[opposite] = 0.
            if weights is not None:
                self.bary = self.bary @ weights
        centre = self.bary @ mesh[self.index]
        self.point = _vector(centre.tolist())
        delta = (tri - centre).reshape(-1, 3)
        self.radius = _number(float(np.sqrt(np.einsum("ij,ij->i", delta, delta).max())))

    def split(self, mesh):
        if self.children is not None:
            return self.children
        if len(self.ids) > 1:
            centres = mesh[self.ids].mean(axis=1)
            axis = int(np.ptp(centres, axis=0).argmax())
            m = len(self.ids)//2
            order = np.argpartition(centres[:, axis], m)
            left, right = self.ids[order[:m]], self.ids[order[m:]]
            self.children = (_Cluster(mesh, left), _Cluster(mesh, right))
        else:
            w = np.eye(3) if self.weights is None else self.weights
            v = w @ mesh[self.index]
            edges = v[[1, 2, 0]] - v
            j = int(np.einsum("ij,ij->i", edges, edges).argmax())
            a, b, c = w[[j, (j+1) % 3, (j+2) % 3]]
            m = .5*(a+b)
            self.children = (_Cluster(mesh, self.ids, np.array([a, m, c])),
                             _Cluster(mesh, self.ids, np.array([m, b, c])))
        return self.children


class _OutOfQueries(Exception):
    pass


def sweep_triangles(triangles, keys, distance: Callable, *, name="surface",
                    pivot=(0, 0, 0), axis=(0, 0, 1), margin=0.0, error=1e-8,
                    max_depth=36, max_queries=100_000):
    """Check the full piecewise rigid path for distance strictly above margin.

    triangles: an (N,3,3) array of rest points in the same frame as pivot.
    keys: at least two path_clearance.Key objects; angles are in degrees.
    distance(point) -> (distance, obstacle_name), or None for missing evidence.
    Distances must be to a fixed 1-Lipschitz field. Bound query error,
    transforms and conversion to floating point with error in length units.
    An unsigned surface distance cannot by itself test containment.

    Returns clear, hit or unknown. Only hit has a witness, referring to an
    original triangle and actual sampled pose. A hit proves violation of the
    requested margin. An exhausted query budget has its own reason and flag.
    """
    mesh = _mesh(triangles)
    _label(name)
    keys = tuple(keys)
    if len(keys) < 2 or not all(isinstance(k, Key) for k in keys):
        raise ValueError("expected at least two pose keys")
    if not callable(distance):
        raise ValueError("expected a distance callback")
    pivot, axis = _xyz(pivot), _xyz(axis)
    norm = math.hypot(*axis)
    if not norm or not math.isfinite(norm):
        raise ValueError("invalid rotation axis")
    axis = tuple(v/norm for v in axis)
    margin, error = _positive(margin), _positive(error)
    if (type(max_depth) is not int or not 0 <= max_depth <= 60 or
            type(max_queries) is not int or max_queries < 1):
        raise ValueError("invalid subdivision budget")

    root = _Cluster(mesh, np.arange(len(mesh)))
    queries = proved = unresolved = space_splits = time_splits = depth_used = 0
    lower = best = first_unknown = None

    def result(status, reason=None):
        return dict(status=status, part=name, reason=reason, margin=margin, error=error,
                    queries=queries, proved_cells=proved, unresolved_cells=unresolved,
                    space_splits=space_splits, time_splits=time_splits,
                    depth_used=depth_used, lower_bound=lower if status == "clear" else None,
                    sample_min=best, witness=best if status == "hit" else None,
                    first_unknown=first_unknown, budget_exhausted=reason == "query_budget")

    def sample(index, bary, arc, u):
        nonlocal best, queries
        if queries >= max_queries:
            raise _OutOfQueries
        angle = _number(_angle(a, b, u))
        shift = _vector(_lerp(a.shift, b.shift, u))
        q = _vector(arc.at(angle, shift))
        queries += 1
        measurement = distance(q)
        if measurement is None:
            return None
        d, obstacle = measurement
        if isinstance(d, np.floating):
            d = float(d)
        d = _number(d)
        _label(obstacle)
        if best is None or d < best["distance"]:
            best = dict(triangle=index, barycentric=bary.tolist(),
                        source_point=(bary @ mesh[index]).tolist(), point=q,
                        segment=segment, u=u, angle=angle, shift=shift,
                        distance=d, obstacle=obstacle)
        return d

    def mark(reason):
        nonlocal unresolved, first_unknown
        unresolved += 1
        if first_unknown is None:
            first_unknown = dict(reason=reason, segment=segment, interval=[left, right],
                                 triangle=node.index, count=len(node.ids), depth=depth)

    def leaf_hit():
        # Test true vertices, including key endpoints, before leaving a cell unresolved.
        # Endpoint probes also catch static contacts exactly at a corner.
        weights = np.eye(3) if node.weights is None else node.weights
        probes = (u, left, right) if move > 0 else (u,)
        if move > 0:
            for t in (left, right):
                d = sample(node.index, bary, arc, t)
                if d is not None and d+error <= margin:
                    return True
        for w in weights:
            corner = _Arc((w @ mesh[node.index]).tolist(), pivot, axis)
            for t in probes:
                d = sample(node.index, w, corner, t)
                if d is not None and d+error <= margin:
                    return True
        return False

    try:
        for segment, (a, b) in enumerate(zip(keys, keys[1:])):
            velocity = tuple(y-x for x, y in zip(a.shift, b.shift))
            axial = _number(sum(v*h for v, h in zip(velocity, axis)))
            lateral = _number(math.hypot(*(v-axial*h for v, h in zip(velocity, axis))))
            stack = [(root, 0., 1., 0)]
            while stack:
                node, left, right, depth = stack.pop()
                depth_used = max(depth_used, depth)
                u = .5*(left+right)
                arc = _Arc(node.point, pivot, axis)
                bary = node.bary
                d = sample(node.index, bary, arc, u)
                if d is None:
                    mark("missing_distance")
                    continue
                if d+error <= margin:
                    return result("hit", "surface_point_at_or_inside_margin")
                # Monotone angle over each segment, including smooth incoming keys.
                angle = _angle(a, b, u)
                delta = max(abs(angle-_angle(a, b, t)) for t in (left, right))
                # Rotation is orthogonal to the axial part of the translation.
                half = (right-left)*.5
                chord = 2*arc.radius*math.sin(math.radians(min(180., delta))*.5)
                move = _number(math.hypot(axial*half, lateral*half+chord))
                bound = _number(d-error-node.radius-move)
                if bound > margin:
                    proved += 1
                    lower = bound if lower is None else min(lower, bound)
                    continue
                # A real point in the error band cannot be certified clear.
                # Probe corners, then keep checking other cells for a definite hit.
                ambiguous = len(node.ids) == 1 and d-error <= margin
                if depth == max_depth or ambiguous or (not node.radius and not move):
                    if leaf_hit():
                        return result("hit", "surface_point_at_or_inside_margin")
                    mark("distance_uncertainty" if ambiguous else "depth_limit")
                elif move > node.radius:
                    time_splits += 1
                    stack.extend(((node, u, right, depth+1), (node, left, u, depth+1)))
                else:
                    space_splits += 1
                    child_a, child_b = node.split(mesh)
                    stack.extend(((child_b, left, right, depth+1),
                                  (child_a, left, right, depth+1)))
    except _OutOfQueries:
        mark("query_budget")
        return result("unknown", "query_budget")
    if first_unknown:
        return result("unknown", first_unknown["reason"])
    return result("clear")


def example():
    """A rigid plate crosses a bead between keys. Lift before turning to clear it."""
    plate = [[[6., -2., 0.], [10., -2., 0.], [8., 4., 0.]]]
    pin = Ball("bead", (0., 8., 0.), .5)
    field = ball_obstacles([pin])
    poses = {
        "flat": [Key(), Key(180.)],
        "lift": [Key(), Key(shift=(0., 0., 2.)), Key(180., (0., 0., 2.)), Key(180.)],
    }
    return dict(triangles=plate, obstacle=asdict(pin), paths={
        k: dict(keys=list(map(asdict, keys)), result=sweep_triangles(
            plate, keys, field, name="plate", margin=.1)) for k, keys in poses.items()
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--example", required=True, action="store_true")
    parser.parse_args()
    print(json.dumps(example(), ensure_ascii=False, indent=2, allow_nan=False))
