"""Orthographic eye-to-hair clearance on evaluated, opaque triangle surfaces.

All positions and distances are world metres. Head axes are orthonormal world
rows pointing to anatomical left, posterior, superior. Positive yaw brings L
nearer. Input is a mapping {name: (vertices[N,3], triangle_indices[M,3])}.
There is no Blender import in the numeric kernel.
"""
import math
import numpy as np


def evaluated_meshes(objects, depsgraph, meters_per_unit):
    """Read explicitly selected Blender meshes. No changes to frame or switches."""
    scale = float(meters_per_unit)
    if not math.isfinite(scale) or scale <= 0:
        raise ValueError("meters_per_unit must be finite and positive")
    result = {}
    for obj in objects:
        if obj.name in result:
            raise ValueError(f"duplicate mesh: {obj.name}")
        ev = obj.evaluated_get(depsgraph)
        if ev.type != "MESH" or ev.hide_render:
            raise ValueError(f"expected a render-enabled mesh: {obj.name}")
        mesh = ev.data
        mesh.calc_loop_triangles()
        xyz = np.empty((len(mesh.vertices), 3), np.float32)
        faces = np.empty((len(mesh.loop_triangles), 3), np.int32)
        mesh.vertices.foreach_get("co", xyz.ravel())
        mesh.loop_triangles.foreach_get("vertices", faces.ravel())
        transform = np.asarray(ev.matrix_world, dtype=float)
        result[obj.name] = ((xyz @ transform[:3, :3].T + transform[:3, 3]) * scale, faces)
    return result


def _triangles(pair, name):
    vertices, triangles = pair
    v = np.asarray(vertices, dtype=float)
    f = np.asarray(triangles)
    if v.ndim != 2 or v.shape[1] != 3 or not np.isfinite(v).all():
        raise ValueError(f"expected finite Nx3 coordinates: {name}")
    if (f.ndim != 2 or f.shape[1] != 3 or f.dtype.kind not in "iu" or
            not len(f) or f.min() < 0 or f.max() >= len(v)):
        raise ValueError(f"empty or invalid triangle indices: {name}")
    return v, f


def _section(poly, axis):
    """Vertices of the zero-plane slice of a convex polygon, point or segment."""
    points = []
    prev = poly[-1]
    for cur in poly:
        a, b = prev[axis], cur[axis]
        if (a < 0 < b) or (b < 0 < a):
            points.append(prev + (cur - prev) * (a / (a - b)))
        if b == 0:
            points.append(cur)
        prev = cur
    return np.asarray(points).reshape(-1, 3)


def _front_section(row, near):
    """Clip the section, including the case of a triangle lying in the row."""
    shifted = row.copy()
    shifted[:, 2] -= near
    cuts = _section(shifted, 2)
    cuts[:, 2] = near
    # Only extrema are used after clipping. Ray depth uses the original row.
    if row[:, 2].min() >= near:
        return row
    if row[:, 2].max() < near:
        return row[:0]
    return np.concatenate((row[row[:, 2] >= near], cuts))


def _image_distance(tri, near):
    """Nearest projected edge after depth clipping; call only if ray missed."""
    # A missed point is outside each projected polygon. Its nearest point
    # lies on a clipped original edge or the new edge in the clipping plane.
    valid = tri[:, :, 2] >= near
    if not valid.any():
        return None
    a, b = tri, np.roll(tri, -1, axis=1)
    va, vb = valid, np.roll(valid, -1, axis=1)
    change = va != vb
    t = np.divide(near - a[:, :, 2], b[:, :, 2] - a[:, :, 2],
                  out=np.zeros_like(va, dtype=float), where=change)
    cut = a[:, :, :2] + t[:, :, None] * (b[:, :, :2] - a[:, :, :2])
    start = np.where(va[:, :, None], a[:, :, :2], cut)[va | vb]
    end = np.where(vb[:, :, None], b[:, :, :2], cut)[va | vb]
    if change.any():
        # Every partly clipped triangle contributes exactly two cuts.
        boundary = cut[change].reshape(-1, 2, 2)
        start = np.vstack((start, boundary[:, 0]))
        end = np.vstack((end, boundary[:, 1]))
    vec = end - start
    sq = (vec * vec).sum(1)
    param = np.divide(-(start * vec).sum(1), sq, out=np.zeros_like(sq), where=sq > 0)
    nearest = start + param.clip(0, 1)[:, None] * vec
    return float(np.sqrt((nearest * nearest).sum(1).min()))


def _inspect(vertices, faces, near, tol):
    tri = vertices[faces]
    a, b, c = tri.transpose(1, 0, 2)
    norm = np.cross(b - a, c - a)
    real = np.linalg.norm(norm, axis=1) > tol * tol
    if not real.any():
        raise ValueError("mesh has no non-degenerate faces")
    eligible = real & (tri[:, :, 1].min(1) <= tol) & (tri[:, :, 1].max(1) >= -tol)
    intervals, depths, behind, flat = [], [], [], []
    end_depth = -math.inf
    for i in np.flatnonzero(eligible):
        face = tri[i].copy()
        face[:, :2] = np.where(abs(face[:, :2]) <= tol, 0., face[:, :2])
        row = _section(face, 1)
        end_depth = max(end_depth, row[:, 2].max())
        row[abs(row[:, 0]) <= tol, 0] = 0.
        # Slice before clipping: the section can itself be a triangle.
        ray = _section(row, 0)
        if len(ray):
            lo, hi = float(ray[:, 2].min()), float(ray[:, 2].max())
            if hi >= near:
                depths.append((hi, max(lo, near), int(i)))
                if abs(norm[i, 2]) <= tol * tol:
                    flat.append(int(i))
            elif hi < 0:
                behind.append(int(i))
        front = _front_section(row, near)
        if len(front):
            lo, hi = float(front[:, 0].min()), float(front[:, 0].max())
            intervals.append((lo, hi, int(i)))
    outer = [(u, i) for u, v, i in intervals if u > 0]
    inner = [(-v, i) for u, v, i in intervals if v < 0]
    if depths:
        relation = "blocked"
        gap, index = 0., max(depths)[2]
    elif outer:
        relation = "both_clear" if inner else "outer"
        gap, index = min(outer)
    else:
        if inner:
            relation = "inner_only"
        elif eligible.any():
            relation = "behind" if end_depth < 0 else "depth_excluded"
        else:
            relation = "off_row"
        gap, index = None, None
    return dict(relation=relation, gap_m=gap, face=index,
                inner_gap_m=min(inner)[0] if inner else None,
                image_m=0. if depths else _image_distance(tri[real], near),
                ray_near_m=min(h[1] for h in depths) if depths else None,
                ray_far_m=max(h[0] for h in depths) if depths else None,
                ray_faces=sorted(i for _, _, i in depths),
                edge_on_faces=flat, behind_ray_faces=behind,
                ignored_degenerate=int((~real).sum()))


def measure_clearance(meshes, anchor_m, side, yaw_deg, *, axes_rows_world=None,
                      depth_min_m=1.e-8, tolerance_m=1.e-10):
    """Measure a single anchor against named meshes.

    gap_m is the nonnegative distance along the OUTWARD half of the eye row
    after clipping at the anchor's view depth. None means no eligible surface.
    image_m is the shortest 2D distance in ANY direction to an eligible face.
    blocked means the eye-to-camera half-ray touches or crosses a selected
    surface. Shared edges count conservatively. No skin or alpha test is implied.
    """
    anchor = np.asarray(anchor_m, dtype=float)
    axes = np.eye(3) if axes_rows_world is None else np.asarray(axes_rows_world, dtype=float)
    if anchor.shape != (3,) or not np.isfinite(anchor).all():
        raise ValueError("expected one finite world point in metres")
    if (axes.shape != (3, 3) or not np.allclose(axes @ axes.T, np.eye(3), atol=1e-6, rtol=0)
            or np.linalg.det(axes) <= 0):
        raise ValueError("head axes must be right-handed orthonormal rows")
    if side not in ("L", "R") or not math.isfinite(yaw_deg) or not -90 <= yaw_deg <= 90:
        raise ValueError("expected anatomical L/R and horizontal yaw from -90 to +90")
    if not 0 < tolerance_m < depth_min_m < math.inf:
        raise ValueError("expected 0 < tolerance_m < depth_min_m")
    if not meshes or not all(isinstance(k, str) and k for k in meshes):
        raise ValueError("supply named meshes")
    angle = math.radians(yaw_deg)
    s, c = math.sin(angle), math.cos(angle)
    sign = 1 if side == "L" else -1
    frame = np.array([[sign * c, sign * s, 0], [0, 0, 1], [s, -c, 0]]) @ axes
    rows = {}
    for name in sorted(meshes):
        v, f = _triangles(meshes[name], name)
        rows[name] = _inspect((v - anchor) @ frame.T, f, depth_min_m, tolerance_m)

    def closest(key):
        return min(((r[key], name) for name, r in rows.items() if r[key] is not None),
                   default=(None, None))

    blockers = sorted((k for k in rows if rows[k]["ray_faces"]),
                      key=lambda k: -rows[k]["ray_far_m"])
    gap, limiting = closest("gap_m")
    distance, nearest = closest("image_m")
    if blockers:
        limiting = nearest = blockers[0]
    return dict(side=side, yaw_deg=float(yaw_deg), anchor_m=anchor.tolist(),
                toward_camera=frame[2].tolist(), blocked=bool(blockers),
                blockers=blockers, limiting=limiting, gap_m=gap,
                nearest=nearest, image_m=distance, objects=rows)
