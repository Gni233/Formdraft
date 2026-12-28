"""Certify forbidden translations at one fixed rotation. NumPy, no Blender.

Only strict distance + error < margin is evidence. Gaps are inconclusive.
See blocked-travel.zh-CN.md for the proof, example and numerical assumptions.
"""
from __future__ import annotations

import argparse
from collections.abc import Mapping
import json
import math

import numpy as np

if __package__:
    from .surface_path import _mesh
    from .path_clearance import _label, _number, _positive
else:
    from surface_path import _mesh
    from path_clearance import _label, _number, _positive


def _array(value, shape):
    a = np.asarray(value)
    if a.shape != shape or a.dtype.kind not in "iuf":
        raise ValueError(f"expected real numbers of shape {shape}")
    a = a.astype(float)
    if not np.isfinite(a).all():
        raise ValueError("expected finite coordinates")
    return a


def _unit(a):
    size = np.max(np.abs(a))
    if not size:
        raise ValueError("axis and direction must be nonzero")
    v = a / size
    return v / math.hypot(*v)


def _rotation(axis, angle):
    x, y, z = axis
    theta = math.radians(math.remainder(angle, 360.))
    c, s = math.cos(theta), math.sin(theta)
    cross = np.array([[0., -z, y], [z, 0., -x], [-y, x, 0.]])
    return c*np.eye(3) + (1.-c)*np.outer(axis, axis) + s*cross


_EPS = np.finfo(float).eps
_DEN = 2**48


class _Problem:
    def __init__(self, moving, obstacles, axis, pivot, angle, direction, travel, margin, error):
        if not isinstance(obstacles, Mapping):
            raise ValueError("expected a mapping of obstacle names to meshes")
        self.moving = _mesh(moving)
        self.fixed = {_label(k): _mesh(v) for k, v in obstacles.items()}
        axis, direction = _array(axis, (3,)), _array(direction, (3,))
        angle, margin, error = (float(x) if isinstance(x, (np.integer, np.floating)) else x
                                for x in (angle, margin, error))
        self.pivot = _array(pivot, (3,))
        self.d = _unit(direction)
        self.R = _rotation(_unit(axis), _number(angle))
        self.travel = _array(travel, (2,)).tolist()
        if self.travel[0] > self.travel[1]:
            raise ValueError("expected tmin <= tmax")
        self.margin, self.error = _positive(margin), _positive(error)
        self.params = dict(axis=axis.tolist(), pivot=self.pivot.tolist(), angle=float(angle),
                           direction=direction.tolist(), travel=self.travel,
                           margin=self.margin, error=self.error)
        # Work near unit scale even for very small/large scenes. Reserve extra
        # room for float64 evaluation, in addition to the caller's error bound.
        self.scale = float(max(1.e-300, self.margin, self.error, *map(abs, self.travel),
                               *(np.max(np.abs(a)) for a in
                                 (self.pivot, self.moving, *self.fixed.values()))))
        self.radius = (self.margin-self.error)/self.scale - 512*_EPS

    def check(self, name, i, j, interval, w):
        # Rebuild from ORIGINAL faces. Neither the projected geometry nor any
        # root or stored distance from the proposal stage is trusted here.
        if not ((w >= 0.) & (w <= 1.)).all():
            return np.zeros(len(i), dtype=bool)
        units = w.reshape(len(i), 4, 3)*_DEN
        convex = ((units == np.rint(units)).all((1, 2))
                  & (units.sum(2) == _DEN).all(1))
        c = self.pivot/self.scale
        p = w[:, :, :3] @ (self.moving[i]/self.scale-c)
        q = w[:, :, 3:] @ (self.fixed[name][j]/self.scale-c)
        delta = p @ self.R.T + (interval/self.scale)[:, :, None]*self.d - q
        lengths = np.linalg.norm(delta, axis=2)
        ceiling = (self.margin-self.error)/self.scale - 128*_EPS
        return convex & (lengths < ceiling).all(axis=1)


def _pairs(m, f, travel, radius, batch=8192):
    """AABB proposals in a frame with translation along Z. Bound temporary storage."""
    ml = m.min(1) + [0, 0, travel[0]] - radius
    mh = m.max(1) + [0, 0, travel[1]] + radius
    fl, fh = f.min(1), f.max(1)
    js = np.flatnonzero(((fl <= mh.max(0)) & (fh >= ml.min(0))).all(1))
    if not len(js):
        return
    ids = np.flatnonzero(((ml <= fh[js].max(0)) & (mh >= fl[js].min(0))).all(1))
    if not len(ids):
        return
    a, b, c = ml[ids].T.copy()
    x, y, z = mh[ids].T.copy()
    left, right, count = [], [], 0
    for j in js:
        hits = ids[(a <= fh[j, 0]) & (b <= fh[j, 1]) & (c <= fh[j, 2])
                   & (x >= fl[j, 0]) & (y >= fl[j, 1]) & (z >= fl[j, 2])]
        while len(hits):
            part = hits[:batch-count]
            left.append(part)
            right.append(np.full(len(part), j))
            count += len(part)
            hits = hits[len(part):]
            if count == batch:
                yield np.concatenate(left), np.concatenate(right)
                left, right, count = [], [], 0
    if count:
        yield np.concatenate(left), np.concatenate(right)


# Vertex 3*i+j in the difference body is fixed[j] - rotated_moving[i].
# Each difference point has six weights, three for each of the original faces.
_BASIS = np.column_stack((np.repeat(np.eye(3), 3, axis=0), np.tile(np.eye(3), (3, 1))))
_LINES = [(3*i+j, 3*i+(j+1)%3) for i in range(3) for j in range(3)]
_LINES += [(3*i+j, 3*((i+1)%3)+j) for i in range(3) for j in range(3)]
_PLANES = [(3*i, 3*i+1, 3*i+2, True) for i in range(3)]
_PLANES += [(j, 3+j, 6+j, True) for j in range(3)]
_PLANES += [(3*i+j, 3*((i+1)%3)+j, 3*i+(j+1)%3, False)
            for i in range(3) for j in range(3)]


def _dot(a, b):
    return np.einsum("ij,ij->i", a, b)


def _cross2(a, b):
    return a[:, 0]*b[:, 1] - a[:, 1]*b[:, 0]


def _ratio(a, b):
    return np.divide(a, b, out=np.zeros_like(a), where=b != 0)


def _extremes(m, f, r):
    """Propose two axial extremes per face pair from balls, cylinders and planes.

    For a difference point (x,y,z), eligible translations are
    z +/- sqrt(r*r - x*x - y*y). Optimize each sign on each feature.
    """
    n = len(m)
    diff = (f[:, None] - m[:, :, None]).reshape(n, 9, 3)
    times = np.tile([np.inf, -np.inf], (n, 1))
    weights = np.zeros((n, 2, 6))

    def offer(sign, point, i, *steps):
        side = int(sign > 0)
        rem = r*r - _dot(point[:, :2], point[:, :2])
        t = point[:, 2] + sign*np.sqrt(np.maximum(0., rem))
        use = (rem >= 0) & (sign*t > sign*times[:, side])
        if use.any():
            w = _BASIS[i]
            for j, u in steps:
                w = w + u[use, None]*(_BASIS[j]-_BASIS[i])
            times[use, side] = t[use]
            weights[use, side] = w

    for sign in (-1, 1):
        for i in range(9):
            offer(sign, diff[:, i], i)

    for i, j in _LINES:
        p = diff[:, i]
        e = diff[:, j] - p
        xy, v = p[:, :2], e[:, :2]
        vv = _dot(v, v)
        # Closest transverse point on the infinite line, then correct for
        # its axial slope. If v vanishes, endpoint balls suffice.
        u0 = _ratio(-_dot(xy, v), vv)
        near = xy + u0[:, None]*v
        h2 = np.maximum(0., r*r-_dot(near, near))
        du = e[:, 2]*np.sqrt(_ratio(h2, vv*_dot(e, e)))
        for sign in (-1, 1):
            u = np.clip(u0+sign*du, 0., 1.)
            offer(sign, p+u[:, None]*e, i, (j, u))

    for i, j, k, triangular in _PLANES:
        p = diff[:, i]
        a, b = diff[:, j]-p, diff[:, k]-p
        normal = np.cross(a, b)
        det = normal[:, 2]
        # The sphere touches a planar patch along its normal. Projected
        # degeneracies are covered by its boundary features when possible.
        factor = _ratio(r*np.sign(det), np.linalg.norm(normal, axis=1))
        shift = normal[:, :2]*factor[:, None]
        for sign in (-1, 1):
            xy = -sign*shift - p[:, :2]
            u = _ratio(_cross2(xy, b), det).clip(0., 1.)
            v = _ratio(_cross2(a, xy), det).clip(0., 1.-u if triangular else 1.)
            offer(sign, p+u[:, None]*a+v[:, None]*b, i, (j, u), (k, v))
    return times, weights


def _dyadic(w):
    """Exact convex weights in binary64, including after JSON round-trip."""
    a = np.rint(w.reshape(-1, 3).clip(0., 1.)*_DEN).astype(np.int64)
    a[np.arange(len(a)), a.argmax(1)] += _DEN-a.sum(1)
    return (a/_DEN).reshape(w.shape)


def _clips(problem, name, m, f, i, j):
    # Only proposals use division by small feature lengths. Nonfinite
    # proposals are discarded. Endpoints must still pass the original-face test.
    with np.errstate(over="ignore", invalid="ignore", under="ignore"):
        t, weights = _extremes(m[i], f[j], problem.radius)
    lo, hi = np.array(problem.travel)/problem.scale
    valid = np.isfinite(t).all(1) & np.isfinite(weights).all((1, 2))
    valid &= (t[:, 0] <= hi) & (t[:, 1] >= lo) & (t[:, 0] <= t[:, 1])
    if not valid.any():
        return
    t, weights, i, j = t[valid], weights[valid], i[valid], j[valid]
    clipped = t.clip(lo, hi)
    # Clipping a time also clips BOTH barycentric paths on this same face pair.
    u = _ratio(clipped-t[:, :1], t[:, 1:]-t[:, :1])[:, :, None]
    w = _dyadic((1-u)*weights[:, :1] + u*weights[:, 1:])
    interval = (clipped*problem.scale).clip(*problem.travel)
    # Preserve requested endpoints exactly even if dividing then multiplying
    # by scale rounds to the preceding or following binary64 number.
    interval[t <= lo] = problem.travel[0]
    interval[t >= hi] = problem.travel[1]
    for k in np.flatnonzero(problem.check(name, i, j, interval, w)):
        yield (float(interval[k, 0]), float(interval[k, 1]), name,
               int(i[k]), int(j[k]), w[k].copy())


def _compact(rows):
    """Keep a chain covering each component, never round across a gap."""
    chain = []
    for row in sorted(rows, key=lambda a: (a[0], -a[1])):
        if chain and row[1] <= chain[-1][1]:
            continue
        if len(chain) >= 2 and row[0] <= chain[-2][1]:
            chain.pop()
        chain.append(row)
    return chain


def _summary(witnesses, travel):
    union = []
    for lo, hi in sorted(w["interval"] for w in witnesses):
        if union and lo <= union[-1][1]:
            union[-1][1] = max(union[-1][1], hi)
        else:
            union.append([lo, hi])
    covered = union[0][1] if union and union[0][0] == travel[0] else None
    status = "blocked" if covered == travel[1] else ("partial" if union else "unknown")
    return dict(status=status, covered=covered, intervals=union)


def _same(value, expected):
    """For JSON comparison, distinguish booleans from numeric zero and one."""
    if isinstance(expected, list):
        return (isinstance(value, list) and len(value) == len(expected)
                and all(_same(a, b) for a, b in zip(value, expected)))
    if isinstance(expected, float):
        return type(value) in (float, int) and value == expected
    return type(value) is type(expected) and value == expected


def forbidden(moving, obstacles, *, axis, pivot, angle, direction, travel, margin, error):
    """Find inner forbidden intervals along a finite, closed translation range.

    Inputs are two-sided (N,3,3) faces and a name -> faces mapping. Rotate
    about pivot by signed degrees, then translate t along the unit direction.
    'covered' ends the certified prefix beginning at tmin, or None if absent.
    No result establishes clearance. A zero margin cannot give strict evidence.
    """
    p = _Problem(moving, obstacles, axis, pivot, angle, direction, travel, margin, error)
    rows = []
    if p.radius > 0:
        x = _unit(np.cross(p.d, np.eye(3)[np.argmin(abs(p.d))]))
        frame = np.column_stack((x, np.cross(p.d, x), p.d))
        c = p.pivot/p.scale
        m = (p.moving/p.scale-c) @ p.R.T @ frame
        for name, mesh in p.fixed.items():
            f = (mesh/p.scale-c) @ frame
            for i, j in _pairs(m, f, np.array(p.travel)/p.scale, p.radius):
                rows.extend(_compact(_clips(p, name, m, f, i, j)))
    witnesses = [dict(interval=[lo, hi], obstacle=name, moving_triangle=i,
                      obstacle_triangle=j, moving_barycentric=w[:, :3].tolist(),
                      obstacle_barycentric=w[:, 3:].tolist())
                 for lo, hi, name, i, j, w in _compact(rows)]
    return dict(**_summary(witnesses, p.travel), witnesses=witnesses, **p.params)


def verify(result, moving, obstacles, *, axis, pivot, angle, direction, travel, margin, error):
    """Replay a certificate with the expected inputs. True checks consistency,
    including for partial and unknown. Check status separately for blockage.
    Invalid problem inputs raise ValueError. A malformed certificate returns False.
    """
    p = _Problem(moving, obstacles, axis, pivot, angle, direction, travel, margin, error)
    try:
        if any(not _same(result[k], v) for k, v in p.params.items()):
            return False
        witnesses = result["witnesses"]
        if not isinstance(witnesses, list):
            return False
        for w in witnesses:
            name = w["obstacle"]
            i, j = w["moving_triangle"], w["obstacle_triangle"]
            if (type(i) is not int or not 0 <= i < len(p.moving) or
                    type(j) is not int or not 0 <= j < len(p.fixed[name])):
                return False
            t = _array(w["interval"], (2,))
            if (not _same(w["interval"], t.tolist()) or
                    not p.travel[0] <= t[0] <= t[1] <= p.travel[1]):
                return False
            raw = [w["moving_barycentric"], w["obstacle_barycentric"]]
            weights = _array(raw, (2, 2, 3))
            if not _same(raw, weights.tolist()):
                return False
            pair = np.column_stack(weights)
            if not p.check(name, [i], [j], t[None], pair[None])[0]:
                return False
        return all(_same(result[k], v) for k, v in _summary(witnesses, p.travel).items())
    except (ValueError, KeyError, TypeError, IndexError, OverflowError):
        return False


def example():
    """After a quarter turn, two tabs obstruct a sliding plate in succession."""
    moving = [[[1, -1, 0], [1, 1, 0], [3, 0, 0]]]
    obstacles = {name: [[[-2, 0, z], [2, 0, z], [0, 4, z]]]
                 for name, z in (("front", .2), ("rear", .6))}
    pose = dict(axis=[0, 0, 1], pivot=[0, 0, 0], angle=90, direction=[0, 0, 2],
                travel=[0., .8], margin=.25, error=.001)
    result = forbidden(moving, obstacles, **pose)
    return dict(moving=moving, obstacles=obstacles, result=result,
                verified=verify(result, moving, obstacles, **pose))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--example", action="store_true", required=True)
    parser.parse_args()
    print(json.dumps(example(), indent=2, ensure_ascii=False, allow_nan=False))
