"""Read display-space line directions in a fixed crop. Coordinates are x, y, right, bottom."""
from math import isfinite
from numbers import Integral, Real
from typing import NamedTuple

import numpy as np


class Edges(NamedTuple):
    mean_value: float
    total: float
    horizontal: float
    vertical: float
    diagonal: float

    @property
    def horizontal_share(self):
        return self.horizontal / self.total if self.total else None


def measure(values, box, *, tolerance=20.0):
    """Return mean gradient strength by tangent direction. Requires one pixel of context."""
    v = np.asarray(values)
    if v.ndim != 2 or v.dtype.kind not in 'uif':
        raise ValueError('expected a two-dimensional intensity plane')
    if (isinstance(tolerance, bool) or not isinstance(tolerance, Real)
            or not isfinite(tolerance) or not 0 < tolerance < 45):
        raise ValueError('choose an angle in (0, 45) degrees')
    x, y, right, bottom = box
    if any(not isinstance(i, Integral) or isinstance(i, bool) for i in (x, y, right, bottom)):
        raise ValueError('box coordinates must be integers')
    height, width = v.shape
    if not (0 < x < right < width and 0 < y < bottom < height):
        raise ValueError('the nonempty box must have a one-pixel margin')
    v = v[y-1:bottom+1, x-1:right+1].astype(np.float64)
    if not np.isfinite(v).all():
        raise ValueError('invalid intensity in box or margin')
    # The tangent is perpendicular to the gradient. Contrast reversal has no effect.
    dy = (v[2:, 1:-1] - v[:-2, 1:-1]) * 0.5
    dx = (v[1:-1, 2:] - v[1:-1, :-2]) * 0.5
    strength = np.hypot(dx, dy)
    angle = np.degrees(np.arctan2(np.abs(dx), np.abs(dy)))
    horizontal = angle <= tolerance
    vertical = angle >= 90 - tolerance

    def score(mask):
        return float(strength[mask].sum() / strength.size)

    return Edges(float(v[1:-1, 1:-1].mean()), float(strength.mean()),
                 score(horizontal), score(vertical), score(~(horizontal | vertical)))
