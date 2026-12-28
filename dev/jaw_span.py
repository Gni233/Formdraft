"""Measure the projected span from a throat notch to the bottom of a visible chin."""
import argparse
import json
import math
from numbers import Integral

import numpy as np


def span(alpha, box, eye_y, facing, threshold=128):
    """Use a clean side-view silhouette. Endpoints of the pixel box are inclusive."""
    a = np.asarray(alpha)
    if a.ndim != 2 or a.dtype != np.uint8:
        raise ValueError("expected an 8-bit alpha channel")
    if facing not in ("left", "right") or not math.isfinite(eye_y):
        raise ValueError("expected facing left/right and a finite eye row")
    if not isinstance(threshold, Integral) or not 1 <= threshold <= 255:
        raise ValueError("threshold must be 1..255")
    if len(box) != 4 or not all(isinstance(i, Integral) for i in box):
        raise ValueError("expected four integer box coordinates")
    x0, y0, x1, y1 = map(int, box)
    if not (0 <= x0 < x1 < a.shape[1] and 0 <= eye_y < y0 < y1 < a.shape[0]):
        raise ValueError("box must be within the image and below the eye row")
    patch = a[y0:y1+1, x0:x1+1] >= threshold
    if not patch[0].all() or patch[-1].any() or (patch[1:] & ~patch[:-1]).any():
        raise ValueError("empty column, clipped edge or multiple intervals")
    direction = 1 if facing == "right" else -1
    xs = np.arange(x0, x1+1)[::direction]
    ys = (y0 + patch.sum(axis=0) - 1)[::direction]

    def band(start, end, which):
        segment = ys[start:end]
        if not len(segment):
            raise ValueError("empty search interval")
        value = which(segment)
        indices = np.flatnonzero(segment == value) + start
        if indices[0] == start or indices[-1] == end-1 or (np.diff(indices) > 1).any():
            raise ValueError("clipped or ambiguous plateau")
        return indices, int(value)

    chin, cy = band(0, len(xs), np.max)
    throat, ty = band(0, int(chin[0]), np.min)
    if cy <= ty:
        raise ValueError("chin must project below throat notch")
    xmin = int(chin[0] - throat[-1])
    xmax = int(chin[-1] - throat[0])
    height = cy - float(eye_y)
    return dict(threshold=int(threshold), throat_x=sorted([int(xs[throat[0]]), int(xs[throat[-1]])]),
                throat_y=ty, chin_x=sorted([int(xs[chin[0]]), int(xs[chin[-1]])]),
                chin_y=cy, run_px=[xmin, xmax], drop_px=cy-ty,
                eye_to_chin_px=height, run_over_height=[xmin/height, xmax/height])


def main():
    from PIL import Image
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image")
    parser.add_argument("--box", type=int, nargs=4, required=True)
    parser.add_argument("--eye-y", type=float, required=True)
    parser.add_argument("--facing", choices=["left", "right"], required=True)
    args = parser.parse_args()
    with Image.open(args.image) as im:
        if 'A' not in im.getbands():
            raise ValueError('expected a transparent-background side render')
        alpha = np.asarray(im.getchannel('A'))
    print(json.dumps([span(alpha, args.box, args.eye_y, args.facing, t)
                      for t in (64, 128, 192)], indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
