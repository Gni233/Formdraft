"""Fixed-axis sweeps of CLOSED CONVEX HULLS, one hull per triangle array.

Angles in degrees and world shifts are linear per segment. The vertices
define each hull, regardless of face order, holes or disconnected pieces.
See solid-path.zh-CN.md for the bounds and the limits of this proxy.
"""
from __future__ import annotations

import argparse
from collections.abc import Mapping
from dataclasses import asdict
from itertools import combinations
import json
import math

import numpy as np

if __package__:
    from .blocked_travel import _array, _rotation, _unit
    from .path_clearance import Key, _label, _number, _positive
    from .surface_path import _mesh
else:
    from blocked_travel import _array, _rotation, _unit
    from path_clearance import Key, _label, _number, _positive
    from surface_path import _mesh


_EPS = float(np.finfo(float).eps)
_DEN = 2**48
_AXES = np.vstack((np.eye(3), -np.eye(3)))


def _vertices(triangles):
    return np.unique(_mesh(triangles).reshape(-1, 3), axis=0, return_index=True)


def _reduce(points):
    """Propose the closest feature containing the newest support point.

    The old simplex has already been searched. Enumerate the remaining
    affine projections, rejecting negative weights. All results, including
    singular cases, are merely candidates for separate bounds.
    """
    last = len(points)-1
    p = points[last]
    best = float(p @ p)
    ids, weights = [last], np.ones(1)
    for size in range(1, min(3, last)+1):
        for subset in combinations(range(last), size):
            edges = (points[list(subset)]-p).T
            try:
                w = np.linalg.lstsq(edges, -p, rcond=None)[0]
            except np.linalg.LinAlgError:
                continue
            tail = 1.-w.sum()
            if not (tail >= 0. and (w >= 0.).all()):
                continue
            d = p + edges @ w
            sq = float(d @ d)
            if sq < best:
                best = sq
                ids, weights = [*subset, last], np.append(w, tail)
    return ids, weights


def _near(moving, fixed, target=0.):
    """GJK proposals in the Minkowski difference. No convergence assumption."""
    v = .5*(moving.min(0)+moving.max(0)-fixed.min(0)-fixed.max(0)) - target
    if not v.any():
        v = _AXES[0]
    pairs = []
    for _ in range(32):
        i, j = int((moving @ v).argmin()), int((fixed @ v).argmax())
        if pairs and ((i, j) in pairs or
                      v @ (moving[i]-fixed[j]-target) >= v @ v - 32*_EPS*math.hypot(*v)):
            break
        pairs.append((i, j))
        delta = np.array([moving[a]-fixed[b]-target for a, b in pairs])
        ids, w = _reduce(delta)
        pairs = [pairs[k] for k in ids]
        v = w @ delta[ids]
        if len(pairs) == 4 or math.hypot(*v) < 32*_EPS:
            break
    # Make a true convex combination with an exactly representable sum.
    units = np.floor(w*_DEN)
    units[w.argmax()] += _DEN-units.sum()
    w = units/_DEN
    a, b = np.asarray(pairs).T
    return a, b, w, w @ moving[a] - w @ fixed[b]


def _support(a, b, w, source, obstacle):
    # Flat vertex id k denotes triangle k//3, local corner k%3.
    return dict(moving_vertices=source[a].tolist(), obstacle_vertices=obstacle[b].tolist(),
                weights=w.tolist())


def _interior(moving, fixed, source, obstacle, tolerance, scale):
    """Certify robust overlap from a small octahedron in the difference body."""
    if (np.ptp(moving, axis=0)+np.ptp(fixed, axis=0)).min() <= 2*tolerance:
        return None
    radius = 4.*tolerance
    points = []
    worst = 0.
    for axis in _AXES:
        target = axis*radius
        a, b, w, diff = _near(moving, fixed, target)
        worst = max(worst, math.hypot(*(diff-target)))
        if radius/math.sqrt(3.)-worst <= tolerance:
            return None
        points.append(_support(a, b, w, source, obstacle))
    return dict(supports=points, target_radius=_number(radius*scale),
                inner_radius=_number((radius/math.sqrt(3.)-worst-tolerance)*scale))


def _swept_bound(start, end, fixed, axis, sag, direction):
    """Project the entire interval. sag bounds chord departure normal to axis."""
    axes = np.vstack((_AXES, axis, -axis))
    if direction.any():
        axes = np.vstack((axes, _unit(direction)))
    expansion = sag*np.linalg.norm(np.cross(axes, axis), axis=1)
    low = np.minimum((start @ axes.T).min(0), (end @ axes.T).min(0))
    gaps = low - expansion - (fixed @ axes.T).max(0)
    j = gaps.argmax()
    return float(gaps[j]), axes[j], float(expansion[j])


def _chord_time(start, end, fixed):
    # For a translation every combination of endpoint vertices is attainable.
    # For a rotation this only proposes a time, never a contact point.
    i, _, w, _ = _near(np.vstack((start, end)), fixed)
    return float(w[i >= len(start)].sum())


def sweep_solid(triangles, keys, obstacles, *, name="solid", pivot=(0., 0., 0.),
                axis=(0., 0., 1.), margin, error, max_depth=36, max_queries=100_000):
    """Check one convex hull against a nonempty mapping of named convex hulls.

    Each (N,3,3) array supplies the vertices of exactly one hull. A clear
    result proves a strict lower bound over the full motion. A hit proves
    a strict margin violation or interior overlap, including containment.
    Equality and inconclusive bounds give unknown. User error in length
    units must cover input, transforms and arithmetic. No Blender required.
    """
    _label(name)
    if not isinstance(obstacles, Mapping) or not obstacles:
        raise ValueError("supply a nonempty mapping of named convex hulls")
    source, ids = _vertices(triangles)
    fixed = {_label(k): _vertices(v) for k, v in obstacles.items()}
    keys = tuple(keys)
    if len(keys) < 2 or not all(isinstance(k, Key) for k in keys):
        raise ValueError("expected at least two pose keys")
    if any(k.smooth for k in keys):
        raise ValueError("solid sweep requires linear angles and shifts")
    if (type(max_depth) is not int or not 0 <= max_depth <= 60
            or type(max_queries) is not int or max_queries < 1):
        raise ValueError("invalid subdivision budget")
    axis = _unit(_array(axis, (3,)))
    pivot = _array(pivot, (3,))
    margin, error = _positive(margin), _positive(error)
    shifts = np.array([k.shift for k in keys])
    # Work near unit scale. Keep the caller's error AND a roundoff buffer.
    scale = float(max(1.e-300, margin, error, *(np.abs(v).max() for v in
                      [source, pivot, shifts, *(v for v, _ in fixed.values())])))
    centre = pivot/scale
    rest = source/scale-centre
    fixed = {k: (v/scale-centre, indices) for k, (v, indices) in fixed.items()}
    radius = float(np.linalg.norm(np.cross(rest, axis), axis=1).max())
    angle_scale = math.radians(max(abs(k.angle) for k in keys))
    guard = 512*_EPS*(1.+radius*angle_scale)
    tolerance = error/scale + guard
    threshold = margin/scale
    queries = proved = unresolved = splits = depth_used = 0
    lower = limiting = best = first_unknown = None

    def result(status, reason=None, witness=None):
        return dict(status=status, part=name, representation="convex_hulls", reason=reason,
                    margin=margin, error=error, queries=queries, proved_cells=proved,
                    unresolved_cells=unresolved, space_splits=0, time_splits=splits,
                    depth_used=depth_used, lower_bound=lower if status == "clear" else None,
                    limiting_cell=limiting if status == "clear" else None,
                    sample_min=best, witness=witness, first_unknown=first_unknown,
                    budget_exhausted=reason == "query_budget")

    def mark(reason):
        nonlocal first_unknown, unresolved
        unresolved += 1
        if first_unknown is None:
            first_unknown = dict(reason=reason, segment=segment, obstacle=label,
                                 interval=[left, right], depth=depth)

    def pose(u):
        angle = _number((1.-u)*float(start.angle)+u*float(end.angle))
        shift = (1.-u)*shifts[segment]+u*shifts[segment+1]
        return rest @ _rotation(axis, angle).T+shift/scale, angle, shift.tolist()

    def sample(u):
        nonlocal queries, best
        queries += 1
        moving, angle, shift = pose(u)
        i, j, w, diff = _near(moving, obstacle)
        d = math.hypot(*diff)
        distance = _number(d*scale)
        note = dict(obstacle=label, segment=segment, u=u, angle=angle, shift=shift,
                    distance=distance, source_point=[_number(v) for v in (w @ source[i]).tolist()],
                    point=[_number(float(v)*scale) for v in w @ moving[i]+centre],
                    obstacle_point=[_number(float(v)*scale) for v in w @ obstacle[j]+centre],
                    **_support(i, j, w, ids, indices))
        if best is None or distance < best["distance"]:
            best = note
        if d+tolerance < threshold:
            return diff, result("hit", "solid_points_inside_margin", note)
        if d <= guard and tolerance >= threshold:
            cert = _interior(moving, obstacle, ids, indices, tolerance, scale)
            if cert:
                return diff, result("hit", "solid_interior_overlap", dict(note, overlap=cert))
        return diff, None

    for segment, (start, end) in enumerate(zip(keys, keys[1:])):
        radians = abs(math.radians(end.angle)-math.radians(start.angle))
        still = start == end
        for label, (obstacle, indices) in fixed.items():
            stack = [(0., 1., 0)]
            while stack:
                left, right, depth = stack.pop()
                depth_used = max(depth, depth_used)
                u = .5*(left+right)
                if queries == max_queries:
                    mark("query_budget")
                    return result("unknown", "query_budget")
                p, q = pose(left)[0], pose(right)[0]
                probe = u
                if not radians and not still:
                    probe = left + (right-left)*_chord_time(p, q, obstacle)
                diff, hit = sample(probe)
                if hit:
                    return hit
                # Linear interpolation error on a unit interval is bounded
                # by max |second derivative| / 8. Also cap by the diameter.
                h = min(4., radians*(right-left))
                sag = radius*h*h/8.
                gap, normal, expansion = _swept_bound(p, q, obstacle, axis, sag, diff)
                bound = gap-tolerance
                if bound > threshold and bound*scale > margin:
                    value = _number(bound*scale)
                    if lower is None or value < lower:
                        lower = value
                        limiting = dict(obstacle=label, segment=segment, interval=[left, right],
                                        direction=normal.tolist(), rotation_buffer=expansion*scale,
                                        roundoff_buffer=guard*scale)
                    proved += 1
                    continue
                uncertain = math.hypot(*diff) <= threshold+tolerance
                if still or uncertain or depth == max_depth or not left < u < right:
                    if not still:
                        probes = [left, right]
                        if radians:
                            probes.append(left+(right-left)*_chord_time(p, q, obstacle))
                        for t in dict.fromkeys(probes):
                            if t == probe:
                                continue
                            if queries == max_queries:
                                mark("query_budget")
                                return result("unknown", "query_budget")
                            _, hit = sample(t)
                            if hit:
                                return hit
                    mark("distance_uncertainty" if still or uncertain else "depth_limit")
                    continue
                splits += 1
                stack.extend(((u, right, depth+1), (left, u, depth+1)))
    if first_unknown:
        return result("unknown", first_unknown["reason"])
    return result("clear")


def example():
    """A rotating tab fits entirely inside a block halfway through its turn."""
    def box(centre, half):
        corners = np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)])
        # Two opposed faces supply all eight vertices of each declared hull.
        return (centre + half*corners[[[0, 1, 2], [1, 2, 3], [4, 5, 6], [5, 6, 7]]]).tolist()

    tab = box([8., 0., 0.], .25)
    fixed = {"block": box([0., 8., 0.], 1.)}
    paths = {"turn": [Key(), Key(180.)],
             "lift": [Key(), Key(shift=(0., 0., 2.)), Key(180., (0., 0., 2.)), Key(180.)]}
    return dict(triangles=tab, obstacles=fixed, paths={
        k: dict(keys=list(map(asdict, keys)), result=sweep_solid(
            tab, keys, fixed, name="tab", margin=.1, error=1e-8)) for k, keys in paths.items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--example", action="store_true", required=True)
    parser.parse_args()
    print(json.dumps(example(), ensure_ascii=False, indent=2, allow_nan=False))
