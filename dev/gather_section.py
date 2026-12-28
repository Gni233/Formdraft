"""Measure lengths on one panel of a triangulated textile in mm.

The flat chart is oriented with the stitch line at y=0 and the panel at y>0.
Measure a material row, not the intersection with a plane in the dressed pose.
"""
from __future__ import annotations

import numpy as np


def row(flat, xyz, faces, depth):
    """Trace one connected, unfolded chart interval at the given material depth.

    Return ordered rows [flat_x, x, y, z]. Cuts exactly on an edge use the
    positive-depth side. A hole or overlapping material intervals is an error.
    """
    uv, p = np.asarray(flat, dtype=float), np.asarray(xyz, dtype=float)
    tri = np.asarray(faces)
    if uv.ndim != 2 or uv.shape[1] != 2 or p.shape != (len(uv), 3):
        raise ValueError("need aligned flat (N,2) and spatial (N,3) coordinates")
    if np.ndim(depth) != 0 or not (np.isfinite(uv).all() and np.isfinite(p).all() and np.isfinite(depth)):
        raise ValueError("nonfinite coordinate")
    if tri.ndim != 2 or tri.shape[1] != 3 or tri.dtype.kind not in "iu" or not len(tri):
        raise ValueError("need indexed triangles")
    if tri.min() < 0 or tri.max() >= len(p):
        raise ValueError("triangle outside vertex array")
    ab = uv[tri[:, 1]] - uv[tri[:, 0]]
    ac = uv[tri[:, 2]] - uv[tri[:, 0]]
    if np.any(np.abs(ab[:, 0]*ac[:, 1] - ab[:, 1]*ac[:, 0]) <= 1.e-12):
        raise ValueError("degenerate triangle on flat pattern")
    d = uv[tri, 1]
    ids = tri[(d.min(axis=1) <= depth) & (d.max(axis=1) > depth)]
    if not len(ids):
        raise ValueError("no triangles across material row")
    nxt = np.roll(ids, -1, axis=1)
    mask = (uv[ids, 1] <= depth) != (uv[nxt, 1] <= depth)
    a, b = ids[mask], nxt[mask]
    tau = (depth - uv[a, 1]) / (uv[b, 1] - uv[a, 1])
    coords = np.column_stack((uv[:, 0], p))
    seg = (coords[a] + tau[:, None] * (coords[b] - coords[a])).reshape(-1, 2, 4)
    seg = seg[np.abs(seg[:, 1, 0] - seg[:, 0, 0]) > 1e-9]
    if len(seg) == 0:
        raise ValueError("no positive-length interval")
    flip = seg[:, 1, 0] < seg[:, 0, 0]
    seg[flip] = seg[flip, ::-1]
    seg = seg[np.argsort(seg[:, 0, 0])]
    if not np.allclose(seg[:-1, 1], seg[1:, 0], atol=1e-7, rtol=0):
        raise ValueError("split, overlapping, or discontinuous row")
    return np.vstack((seg[:, 0], seg[-1, 1]))


def balance(line, support):
    """Decompose flat minus reference span. For a straight fixed support only.

    The arc excess includes any curved path, not just folds. Net shortening
    can conceal both extension and compression, so return those separately.
    """
    a = np.asarray(line, dtype=float)
    if (a.ndim != 2 or a.shape[1] != 4 or len(a) < 2 or not np.isfinite(a).all()
            or np.ndim(support) != 0 or not np.isfinite(support) or support <= 0):
        raise ValueError("expected finite material trace and positive support width")
    ds = np.diff(a[:, 0])
    if np.any(ds <= 0):
        raise ValueError("expected strictly increasing material coordinates")
    dl = np.linalg.norm(np.diff(a[:, 1:], axis=0), axis=1)
    flat = float(ds.sum())
    arc = float(dl.sum())
    span = float(np.linalg.norm(a[-1, 1:] - a[0, 1:]))
    return dict(flat_mm=flat, arc_mm=arc, span_mm=span, net_shortening_mm=flat - arc,
                excess_path_mm=arc - span, span_gain_mm=span - float(support),
                shortened_mm=float(np.maximum(ds - dl, 0).sum()),
                extended_mm=float(np.maximum(dl - ds, 0).sum()))
