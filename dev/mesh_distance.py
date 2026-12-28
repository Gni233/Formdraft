"""Unsigned point distance to named, stationary, two-sided triangle meshes.

Use MeshDistance as the callback to surface_path.sweep_triangles. See
mesh-distance.zh-CN.md for coordinates, precision and containment limits.
"""
from __future__ import annotations

import argparse
from collections.abc import Mapping
import heapq
import json
import math

import numpy as np


def _array(value, shape):
    data = np.asarray(value)
    if data.dtype.kind not in "iuf" or data.shape != shape or not data.size:
        raise ValueError(f"expected a nonempty numeric array of shape {shape}")
    data = data.astype(np.float64, copy=False)
    if not np.isfinite(data).all():
        raise ValueError("coordinates must be finite in float64")
    return data


def _grid(numbers, minimum=1):
    """Binary64 denominators are powers of two. The largest is a common one."""
    pairs = [x.as_integer_ratio() for x in numbers]
    scale = max(minimum, max(d for _, d in pairs))
    return [n * (scale // d) for n, d in pairs], scale


def _length(n, d):
    """Round sqrt(n/d) to binary64, including subnormals, without squaring floats."""
    if not n:
        return 0.
    exponent = (n.bit_length() - d.bit_length()) // 2
    if n << max(0, -2*exponent) < d << max(0, 2*exponent):
        exponent -= 1
    # Work in units of the spacing between representable lengths here.
    step = max(-1074, exponent - 52)
    n <<= max(0, -2*step)
    d <<= max(0, 2*step)
    whole = math.isqrt(n // d)
    midpoint = 4*n - (2*whole + 1)**2 * d
    if midpoint > 0 or (midpoint == 0 and whole % 2):
        whole += 1
    try:
        return math.ldexp(whole, step)
    except OverflowError as exc:
        raise ValueError("distance exceeds float64 range, rescale the scene") from exc


def _dot(a, b):
    return a[0]*b[0] + a[1]*b[1] + a[2]*b[2]


def _face(values):
    a, b, c = values[:3], values[3:6], values[6:]
    u = [x-y for x, y in zip(b, a)]
    v = [x-y for x, y in zip(c, a)]
    s, h, t = _dot(u, u), _dot(u, v), _dot(v, v)
    return a, u, v, s, h, t, s*t - h*h


def _weights(face, q, scale):
    """Integer barycentric numerators. Divide by their sum for weights.

    q uses a grid 'scale' times finer than a, u and v. The two derivatives
    along AB and AC determine the projection on the plane and the signs of
    the one-dimensional derivatives at each end of every closed edge.
    """
    a, u, v, s, h, t, det = face
    r = (q[0]-scale*a[0], q[1]-scale*a[1], q[2]-scale*a[2])
    j, k = _dot(r, u), _dot(r, v)
    if not det:
        # The convex hull is the longest segment, or a single point.
        bc = s + t - 2*h
        if not max(s, t):
            return 1, 0, 0
        if s >= max(t, bc):
            b = min(max(j, 0), scale*s)
            return scale*s-b, b, 0
        if t >= bc:
            c = min(max(k, 0), scale*t)
            return scale*t-c, 0, c
        c = min(max(k-j + scale*(s-h), 0), scale*bc)
        return 0, scale*bc-c, c

    if j <= 0 and k <= 0:
        return 1, 0, 0
    on_bc = k-j + scale*(s-h)
    on_cb = j-k + scale*(t-h)
    if j >= scale*s and on_bc <= 0:
        return 0, 1, 0
    if k >= scale*t and on_cb <= 0:
        return 0, 0, 1
    # A plane projection outside a supporting line projects onto that
    # edge if its parameter lies between the endpoints.
    b, c = j*t-k*h, k*s-j*h
    a = scale*det-b-c
    if c <= 0 and 0 <= j <= scale*s:
        return scale*s-j, j, 0
    if b <= 0 and 0 <= k <= scale*t:
        return scale*t-k, 0, k
    if a <= 0 and on_bc >= 0 and on_cb >= 0:
        return 0, on_cb, on_bc
    return a, b, c


def _candidate(face, q, scale):
    weights = _weights(face, q, scale)
    den = sum(weights)
    a, u, v = face[:3]
    point = [den*x + weights[1]*y + weights[2]*z for x, y, z in zip(a, u, v)]
    delta = [den*x - scale*y for x, y in zip(q, point)]
    return _dot(delta, delta), den*den, weights, point


def _box_distance2(box, q, scale):
    """Exact squared lower bound in query grid units."""
    x, y, z = q
    a, b, c, d, e, f = box
    dx = max(a*scale-x, x-d*scale, 0)
    dy = max(b*scale-y, y-e*scale, 0)
    dz = max(c*scale-z, z-f*scale, 0)
    return dx*dx + dy*dy + dz*dz


class MeshDistance:
    """Snapshot of {group_name: (N,3,3) triangles}, all in one frame and unit.

    Exact ties use the first group in mapping order and then the first row.
    The geometry is converted to float64 once. Rebuild after any mesh edit.
    """
    def __init__(self, mapping):
        if not isinstance(mapping, Mapping) or not mapping:
            raise ValueError("supply a nonempty mapping of named triangle arrays")
        meshes = []
        self._owners = []
        for name, triangles in mapping.items():
            if not isinstance(name, str) or not name.strip():
                raise ValueError("each obstacle needs a nonempty name")
            data = np.asarray(triangles)
            count = data.shape[0] if data.ndim else 0
            meshes.append(_array(data, (count, 3, 3)))
            self._owners.extend((name, i) for i in range(count))
        coords, self._scale = _grid(np.concatenate(meshes).ravel().tolist())
        self._faces = []
        self._boxes = []
        self._nodes = []
        for start in range(0, len(coords), 9):
            values = coords[start:start+9]
            self._faces.append(_face(values))
            axes = [values[i::3] for i in range(3)]
            self._boxes.append(tuple(map(min, axes)) + tuple(map(max, axes)))
        self._root = self._build(list(range(len(self._faces))))

    def _build(self, ids):
        axes = list(zip(*(self._boxes[i] for i in ids)))
        box = tuple(map(min, axes[:3])) + tuple(map(max, axes[3:]))
        children = ()
        if len(ids) > 6:
            axis = max(range(3), key=lambda k: box[k+3] - box[k])
            ids.sort(key=lambda i: self._boxes[i][axis] + self._boxes[i][axis+3])
            mid = len(ids) // 2
            children = self._build(ids[:mid]), self._build(ids[mid:])
            ids = ()
        self._nodes.append((box, children, ids))
        return len(self._nodes)-1

    def _query(self, point):
        q, grid = _grid(_array(point, (3,)).tolist(), self._scale)
        scale = grid // self._scale
        pending = [(0, self._root)]
        limit = None
        while pending:
            bound, index = heapq.heappop(pending)
            if limit is not None and bound > limit:
                break
            _, children, ids = self._nodes[index]
            for child in children:
                lower = _box_distance2(self._nodes[child][0], q, scale)
                if limit is None or lower <= limit:
                    heapq.heappush(pending, (lower, child))
            for i in ids:
                if limit is not None and _box_distance2(self._boxes[i], q, scale) > limit:
                    continue
                n, d, weights, pos = _candidate(self._faces[i], q, scale)
                if limit is not None:
                    diff = n*best_d - best_n*d
                    if diff > 0 or (diff == 0 and i > best_id):
                        continue
                best_n, best_d, best_id, bary, nearest = n, d, i, weights, pos
                # All box bounds are integers. Keep ties for stable face IDs.
                limit = n // d
        return _length(best_n, best_d*grid*grid), self._owners[best_id], bary, nearest

    def __call__(self, point):
        """Return (unsigned Euclidean distance, 'group/zero_based_row')."""
        distance, (group, row), _, _ = self._query(point)
        return distance, f"{group}/{row}"

    def nearest(self, point):
        """Return a JSON-ready witness on the original indexed stationary face."""
        distance, (group, row), weights, pos = self._query(point)
        den = sum(weights)
        return dict(group=group, triangle=row, distance=distance,
                    point=[x/(den*self._scale) for x in pos],
                    barycentric=[w/den for w in weights])


def example():
    """A moving tab crosses the interior of a wide stationary panel."""
    if __package__:
        from .surface_path import Key, sweep_triangles
    else:
        from surface_path import Key, sweep_triangles
    panel = [[[-6, -6, 0], [6, -6, 0], [0, 6, 0]]]
    tab = [[[-.25, -.25, 1], [.25, -.25, 1], [0, .5, 1]]]
    distance = MeshDistance({"panel": panel})
    result = sweep_triangles(tab, [Key(), Key(shift=(0, 0, -2))], distance,
                             name="tab", margin=.1, error=1e-8)
    return dict(panel=panel, tab=tab, result=result,
                stationary=distance.nearest(result["witness"]["point"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--example", action="store_true", required=True)
    parser.parse_args()
    print(json.dumps(example(), ensure_ascii=False, allow_nan=False, indent=2))
