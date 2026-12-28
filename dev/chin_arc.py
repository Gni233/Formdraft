"""Design a smooth symmetric frontal lower-jaw arc from measured heights.

All lengths use one scale, lateral distance is nonnegative, height increases up.
The caller masks out neck, lips and other geometry before surface sampling.
"""
import math

import numpy as np


def arc_offsets(heights, *, step, center, radius, slope, bend, fade):
    """Return signed height offsets on uniform columns from midline to the side.

    Use one input for a symmetric design or process each side separately.
    Reject missing columns instead of guessing the contour behind other surfaces.
    """
    values = np.asarray(heights, dtype=float)
    if values.ndim != 1 or values.size < 5 or not np.isfinite(values).all():
        raise ValueError("need at least five finite column heights")
    if not all(math.isfinite(v) for v in (step, center, radius, slope, bend, fade)):
        raise ValueError("expected finite parameters")
    if min(step, radius, fade) <= 0 or min(slope, bend) < 0:
        raise ValueError("check scale, radius and curve direction")
    x = np.arange(values.size) * step
    if fade > x[-1]:
        raise ValueError("fade exceeds measured width")
    target = center + slope*(np.hypot(x, radius)-radius) + bend*x*x
    w = np.clip((x[-1]-x)/fade, 0., 1.)
    raw = (target-values)*w*w*(3.-2.*w)
    delta = np.convolve(np.pad(raw, 2, mode="reflect"),
                        [.09, .24, .34, .24, .09], mode="valid")
    # Beyond the last measured column there is no supported adjustment.
    delta[-1] = 0.
    return delta
