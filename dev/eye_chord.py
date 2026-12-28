"""Measure a single iris or sclera support layer on a horizontal head section."""

import math

import numpy as np


def eye_chord(lines, side, yaw=42.0):
    """Return a signed XY chord, with +X toward anatomical left and +Y back.

    Supply XY segments of ONE layer in head coordinates at ONE height.
    Units pass through. The two eyes must be split at the midline. Projection
    is for a symmetric pair of these chords without clipping or occlusion.
    """
    if side not in ("L", "R"):
        raise ValueError("Choose anatomical side L or R")
    if not 0 <= yaw <= 90:
        raise ValueError("Expected absolute yaw in degrees from 0 to 90")
    xy = np.asarray(lines, dtype=float)
    if xy.ndim != 3 or xy.shape[1:] != (2, 2) or not np.isfinite(xy).all():
        raise ValueError("Expected finite XY segments with shape (N, 2, 2)")
    signed = xy[:, :, 0] * (1 if side == "L" else -1)
    if (signed.min(axis=1) * signed.max(axis=1) <= 0).any():
        raise ValueError("Layer touches the head midline. Separate it first")
    pts = xy[signed.min(axis=1) > 0].reshape(-1, 2)
    if not len(pts):
        raise ValueError("No section on the requested side")
    radius = np.abs(pts[:, 0])
    width = float(np.ptp(radius))
    if width <= 0:
        raise ValueError("Zero horizontal span")
    ends = []
    for limit in (radius.min(), radius.max()):
        group = pts[radius == limit]
        if np.ptp(group[:, 1]) > width * 1e-6:
            raise ValueError("Ambiguous edge depth. Select a single surface")
        ends.append(group.mean(axis=0))
    a, b = ends
    depth = float(b[1] - a[1])
    t = math.radians(yaw)
    x, y = width * math.cos(t), depth * math.sin(t)
    return dict(inner=a.tolist(), outer=b.tolist(), width=width, retreat=depth,
                angle_deg=math.degrees(math.atan2(depth, width)), yaw_deg=yaw,
                near_signed=x + y, far_signed=x - y)
