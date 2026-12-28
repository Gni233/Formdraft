"""Inspect facing skin patches against two faces of one fixed, finite rectangular tab.

All vertices are millimetres in the tab frame. The index face is centred at
(0,0,0), the thumb face at (0,0,thickness). Input winding is outward from
skin. A near patch is evidence of geometry only. No pose or mesh is edited.
"""
import argparse
import json
from pathlib import Path

import numpy as np


EPS_MM = 1e-7


def _clip(poly, axis, cutoff, sign):
    """Clip a convex polygon to sign * (x[axis] - cutoff) >= 0."""
    if not len(poly):
        return poly
    out = []
    p = poly[-1]
    a = sign * (p[axis] - cutoff)
    for q in poly:
        b = sign * (q[axis] - cutoff)
        if (a < 0) != (b < 0):
            out.append(p + (q - p) * (a / (a - b)))
        if b >= 0:
            out.append(q)
        p, a = q, b
    return np.asarray(out).reshape(-1, 3)


def _box(poly, lo, hi):
    for axis in range(len(lo)):
        poly = _clip(poly, axis, lo[axis], 1)
        poly = _clip(poly, axis, hi[axis], -1)
        if not len(poly):
            break
    return poly


def _broad(tris, lo, hi):
    return np.flatnonzero(((tris.max(1) >= lo) & (tris.min(1) <= hi)).all(1))


def _area(poly):
    if len(poly) < 3:
        return 0.
    return float(np.linalg.norm(np.cross(poly[1:-1] - poly[0], poly[2:] - poly[0]).sum(0)) / 2.)


def _dot(a, b):
    return np.sum(a * b, axis=-1)


def _closest(tris, normal, half, z):
    """Triangle to rectangle distance and a witness on each.

    Check true face intersections, both vertex/face directions, and the
    respective edges. Parallel segments attain a minimum at an endpoint
    projection as well. Edges are included even when no vertex is close.
    """
    lower = np.array([-half[0], -half[1], z])
    upper = np.array([half[0], half[1], z])
    for i in _broad(tris, lower, upper):
        cut = _box(tris[i], lower[:2], upper[:2])
        if len(cut):
            p, q = cut[cut[:, 2].argmin()], cut[cut[:, 2].argmax()]
            if p[2] <= z <= q[2]:
                x = p if p[2] == q[2] else p + (q - p) * ((z - p[2]) / (q[2] - p[2]))
                return 0., i, x, x

    best = (float("inf"), None, None, None)

    def offer(x, y, ok=True):
        nonlocal best
        ds = np.where(ok, _dot(x - y, x - y), np.inf)
        at = np.unravel_index(ds.argmin(), ds.shape)
        if ds[at] < best[0]:
            best = (float(ds[at]), at[0], np.broadcast_to(x, ds.shape + (3,))[at],
                    np.broadcast_to(y, ds.shape + (3,))[at])

    offer(tris, np.clip(tris, lower, upper))
    corners = np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]]) * half
    corners = np.column_stack((corners, np.full(4, z)))
    a = tris[:, 0, :]
    d = _dot(corners[None, :, :] - a[:, None, :], normal[:, None, :])
    projected = corners[None, :, :] - normal[:, None, :] * d[..., None]
    edges = np.roll(tris, -1, axis=1) - tris
    side = _dot(np.cross(edges[:, :, None, :], projected[:, None, :, :] - tris[:, :, None, :]),
                normal[:, None, None, :])
    offer(projected, corners[None, :, :], (side >= 0.).all(1))
    # Tab corners projected onto skin edges also cover corner-to-corner cases.
    p, u = tris[:, :, None, :], edges[:, :, None, :]
    q = corners[None, None, :, :]
    v = (np.roll(corners, -1, axis=0) - corners)[None, None, :, :]
    aa, bb, cc = _dot(u, u), _dot(u, v), _dot(v, v)
    dd, ee = _dot(u, p - q), _dot(v, p - q)
    offer(p + u * np.clip(-dd / aa, 0., 1.)[..., None], q)
    # Interior stationary parameters for a pair of non-parallel line segments.
    denom = _dot(np.cross(u, v), np.cross(u, v))
    nonparallel = denom > 0.
    denom = np.where(nonparallel, denom, 1.)
    s = (bb * ee - cc * dd) / denom
    t = (aa * ee - bb * dd) / denom
    interior = nonparallel & (s >= 0.) & (s <= 1.) & (t >= 0.) & (t <= 1.)
    offer(p + u * s[..., None], q + v * t[..., None], interior)
    return (float(np.sqrt(best[0])), *best[1:])


def _connected(vertices, faces, areas, lo, hi):
    """Join only across a shared mesh edge with a nonzero clipped interval."""
    parents = {i: i for i in areas}

    def root(i):
        while parents[i] != i:
            i = parents[i]
        return i

    seen = {}
    for i in areas:
        for a, b in zip(faces[i], np.roll(faces[i], -1)):
            key = tuple(sorted((a, b)))
            if key not in seen:
                seen[key] = i
                continue
            # A two-point segment may yield duplicated points in polygon clipping.
            pts = _box(vertices[[a, b]], lo, hi)
            if len(pts) and np.max(np.ptp(pts, axis=0)) > EPS_MM:
                parents[root(i)] = root(seen[key])
    sums = {}
    for i, area in areas.items():
        r = root(i)
        sums[r] = sums.get(r, 0.) + area
    return sorted(sums.values(), reverse=True)


def _side(v, f, tri, normal, selected, half, z, sign, tol, min_area):
    # +1 is the outward normal of the upper tab face, -1 the lower.
    gap, j, skin, target = _closest(tri[selected], normal[selected], half, z)
    nearest = int(selected[j])
    lo = np.r_[-half, min(z, z + sign*tol) - EPS_MM]
    hi = np.r_[half, max(z, z + sign*tol) + EPS_MM]
    near = {}
    for i in selected[_broad(tri[selected], lo, hi)]:
        if normal[i, 2] * sign < 0.:
            area = _area(_box(tri[i], lo, hi))
            if area > EPS_MM**2:
                near[int(i)] = area
    connected = _connected(v, f, near, lo, hi)
    return dict(gap_mm=gap, skin_mm=skin.tolist(), target_mm=target.tolist(),
                nearest_triangle=nearest, nearest_normal_dot=float(normal[nearest, 2] * sign),
                near_triangles=sorted(near), connected_areas_mm2=connected,
                resolved=bool(connected and connected[0] >= min_area))


def measure_pinch(vertices_mm, triangles, index_rows, thumb_rows, *, size_mm=(8., 6., 2.),
                  tolerance_mm=.25, min_connected_area_mm2=.01):
    """Measure one pose, explicitly identifying the two volar skin patches.

    Rows are indices of current evaluated triangles. Remap stable source
    polygons after triangulation. Provide the rest of the local hand as well
    for penetration checks. The test does not detect self-intersection,
    full containment inside skin, grip forces, friction or temporal events.
    """
    v, f = np.asarray(vertices_mm, dtype=float), np.asarray(triangles)
    size = np.asarray(size_mm, dtype=float)
    tol, area = float(tolerance_mm), float(min_connected_area_mm2)
    if v.ndim != 2 or v.shape[1] != 3 or not np.isfinite(v).all():
        raise ValueError("vertices_mm must be finite Nx3")
    if (f.ndim != 2 or f.shape[1] != 3 or f.dtype.kind not in "iu"
            or not len(f) or f.min() < 0 or f.max() >= len(v)):
        raise ValueError("Invalid triangle indices")
    if (size.shape != (3,) or not np.isfinite(size).all() or size.min() <= 2*EPS_MM
            or not np.isfinite([tol, area]).all() or tol < 0. or area <= EPS_MM**2):
        raise ValueError("Expected positive dimensions, nonnegative tolerance and resolvable area")
    index, thumb = np.asarray(index_rows), np.asarray(thumb_rows)
    for selection in (index, thumb):
        if (selection.ndim != 1 or selection.dtype.kind not in "iu" or not len(selection)
                or selection.min() < 0 or selection.max() >= len(f)
                or len(np.unique(selection)) != len(selection)):
            raise ValueError("Name each patch with distinct valid triangle rows")
    if np.intersect1d(index, thumb).size:
        raise ValueError("The contact zones must be distinct")
    tri = v[f]
    half, thick = size[:2]/2., size[2]
    normal = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    lengths = np.linalg.norm(normal, axis=1)
    invalid = lengths <= 1e-12
    if np.any(invalid[index]) or np.any(invalid[thumb]):
        raise ValueError("Degenerate triangle in selected pad")
    normal /= np.where(invalid, 1., lengths)[:, None]
    lo, hi = np.r_[-half, 0.] + EPS_MM, np.r_[half, thick] - EPS_MM
    hits = [int(i) for i in _broad(tri, lo, hi) if len(_box(tri[i], lo, hi))]
    a = _side(v, f, tri, normal, index, half, 0., -1, tol, area)
    b = _side(v, f, tri, normal, thumb, half, thick, 1, tol, area)
    if hits:
        status = "skin_inside_tab"
    elif a["resolved"] and b["resolved"]:
        status = "two_facing_patches"
    elif max(a["gap_mm"], b["gap_mm"]) > tol + EPS_MM:
        status = "separated"
    else:
        status = "insufficient_facing_area"
    return dict(status=status, index=a, thumb=b, inside_triangles=hits,
                degenerate_rows=np.flatnonzero(invalid).tolist(), numerical_mm=EPS_MM)


def example():
    """Independent synthetic patches, one motion and an off-edge counterexample."""
    quad = [[-1., -1., 0.], [1., -1., 0.], [1., 1., 0.], [-1., 1., 0.]]
    faces = [[0, 1, 2], [0, 2, 3], [4, 6, 5], [4, 7, 6]]
    for name, x, z in [("approach", 0., 4.), ("touch", 0., 2.), ("withdraw", 0., 3.),
                       ("miss_edge", 6., 2.), ("cross", 0., 1.9)]:
        v = np.vstack((quad, np.asarray(quad) + [x, 0., z]))
        result = measure_pinch(v, faces, [0, 1], [2, 3])
        yield dict(frame=name, status=result["status"], thumb_gap_mm=result["thumb"]["gap_mm"],
                   thumb_areas_mm2=result["thumb"]["connected_areas_mm2"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--example", action="store_true", help="Five synthetic cases, no asset required")
    choice.add_argument("--input", type=Path, help="UTF-8 JSON object with measure_pinch keyword arguments")
    args = parser.parse_args()
    if args.example:
        result = list(example())
    else:
        data = json.loads(args.input.read_text(encoding="utf-8"))
        result = measure_pinch(**data)
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
