"""Project a marked interval on a directed image axis. Pixel coordinates, y down."""
import json
import math
import sys
from itertools import product
from numbers import Integral, Real


def _finite(value):
    # Python treats bool as an int. A missing mark must never become 0 or 1.
    return isinstance(value, Real) and not isinstance(value, bool) and math.isfinite(value)


def point(xy):
    try:
        x, y = xy
    except (TypeError, ValueError) as exc:
        raise ValueError("expected one guide point [x, y]") from exc
    if not (_finite(x) and _finite(y)):
        raise ValueError("expected finite numeric guide coordinates")
    return float(x), float(y)


def guide(origin, end, first, last, scale=None, offsets=(-20, 20)):
    """Both visible endpoints are projected, never clipped or silently reordered.

    Optional scale is the image length of an independent landmark interval.
    Offsets locate the endpoints of perpendicular construction lines in pixels.
    """
    a, b, p, q = map(point, (origin, end, first, last))
    length = math.dist(a, b)
    if length <= 1.e-8:
        raise ValueError("axis has zero length")
    if scale is not None and (not _finite(scale) or scale <= 0):
        raise ValueError("expected a positive scale")
    ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
    lo, hi = point(offsets)
    if lo >= hi:
        raise ValueError("unordered line offsets")

    def project(pt):
        return (pt[0] - a[0]) * ux + (pt[1] - a[1]) * uy

    def xy(d, h=0):
        return (a[0] + d * ux - h * uy, a[1] + d * uy + h * ux)

    i, j = project(p), project(q)
    if j < i:
        raise ValueError("marked interval runs against the axis")
    distances = dict(first=i, last=j, center=(i + j) / 2, span=j - i, length=length)
    result = {"pixels": distances, "ratio": {k: v / length for k, v in distances.items()}}
    if scale is not None:
        result["scaled"] = {k: v / scale for k, v in distances.items()}
    result["lines"] = {name: [xy(d, lo), xy(d, hi)] for name, d in
                       [("origin", 0), ("end", length), ("first", i), ("last", j),
                        ("center", (i + j) / 2), ("half", length / 2)]}
    result["lines"].update(axis=[a, b], interval=[xy(i), xy(j)])
    return result


def bounds(origin, end, first, last, errors):
    """Exact extrema for independent bounded errors along a fixed projected axis."""
    axis = guide(origin, end, first, last)["pixels"]
    errors = tuple(errors)
    if len(errors) != 4 or any(not _finite(e) or e < 0 for e in errors):
        raise ValueError("four nonnegative pixel errors required")
    base = (0, axis["length"], axis["first"], axis["last"])
    values = []
    for signs in product((-1, 1), repeat=4):
        coords = [(v + s * e, 0) for v, s, e in zip(base, signs, errors)]
        if coords[0][0] >= coords[1][0]:
            raise ValueError("axis may degenerate or reverse")
        values.append(guide(*coords)["ratio"])
    return {k: [min(row[k] for row in values), max(row[k] for row in values)]
            for k in values[0]}


def silhouette_span(rows, root_range, tip_range, facing=-1):
    """Pick root and tip from an ordered x contour, using median y on a plateau.

    Windows are [start, stop) in image rows. Reject missing samples in a window.
    The caller must exclude foreground hair, shadow edges and other objects.
    """
    if not _finite(facing) or facing not in (-1, 1):
        raise ValueError("facing must be -1 (left) or 1 (right)")

    def extreme(window, choose):
        i, j = window
        if (any(not isinstance(v, Integral) or isinstance(v, bool) for v in (i, j))
                or not 0 <= i < j <= len(rows)):
            raise ValueError("selection outside the image")
        if not all(_finite(x) for x in rows[i:j]):
            raise ValueError("incomplete contour")
        vals = [float(x) * facing for x in rows[i:j]]
        x = choose(vals)
        plate = [k + i for k, v in enumerate(vals) if v == x]
        middle = (len(plate) - 1) // 2
        return x * facing, (plate[middle] + plate[len(plate)//2]) / 2

    if root_range[1] > tip_range[0]:
        raise ValueError("expected separate windows, root above tip")
    root, tip = extreme(root_range, min), extreme(tip_range, max)
    if (tip[0] - root[0]) * facing <= 0:
        raise ValueError("tip must project ahead of the root")
    return {"root": root, "tip": tip, "height": tip[1] - root[1]}


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8-sig") as source:
        rows = json.load(source)
    print(json.dumps([guide(**row) for row in rows], indent=2))
