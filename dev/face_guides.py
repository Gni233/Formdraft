"""Construction lines for near-frontal and one-sided views with reviewer marks."""
import json
import math
from pathlib import Path
import sys

if __package__:
    from .guide_axis import guide, point
else:
    from guide_axis import guide, point


def midpoint(a, b):
    return tuple((u + v) / 2 for u, v in zip(a, b))


def measure(eyes, mouth, marks, radius_px):
    """Image x increases rightwards and y downwards. Radius is a disk per mark."""
    a, b = map(point, eyes)
    c, d = map(point, mouth)
    center = midpoint(a, b)
    lips = midpoint(c, d)
    span = math.dist(a, b)
    width = math.dist(c, d)
    r = float(radius_px)
    if not math.isfinite(r) or r < 0 or min(span, width) <= 2*r:
        raise ValueError("check radius or unresolved eye/mouth landmarks")
    if b[0] - a[0] <= 2*r or d[0] - c[0] <= 2*r:
        raise ValueError("require two visible centers and corners in screen order")
    ux, uy = ((b[i]-a[i])/span for i in (0, 1))

    def frame(p):
        x, y = p[0] - center[0], p[1] - center[1]
        return (x*ux + y*uy, -x*uy + y*ux)

    def offset(p, across=0., down=0.):
        return (p[0]+ux*across-uy*down, p[1]+uy*across+ux*down)

    def slope(left, right):
        angle = math.atan2(right[1]-left[1], right[0]-left[0])
        pad = math.asin(2*r/math.dist(left, right))
        return dict(deg=math.degrees(angle), bounds=list(map(math.degrees, [angle-pad, angle+pad])))

    # The axis can rotate by at most asin(2r/span). Both the center and
    # the observed mark can shift by up to r. Bounds are conservative.
    delta = 2*math.sin(math.asin(2*r/span)/2)

    def err(p):
        return 2*r + delta*math.dist(center, p)

    height = frame(lips)[1]
    if height <= err(lips):
        raise ValueError("mouth line must lie clearly below the eyes")

    def ratios(val, e, scale, ds):
        limits = [(val+t*e)/(scale+s*ds) for s in (-1, 1) for t in (-1, 1)]
        return dict(value=val/scale, bounds=[min(limits), max(limits)])

    if "mouth_mid" in marks:
        raise ValueError("mouth_mid is derived from corner positions")
    locations = {key: point(p) for key, p in marks.items()}
    locations["mouth_mid"] = lips
    projected = {}
    lines = dict(eyes=[offset(a, -.22*span), offset(b, .22*span)],
                 bisector=[offset(center, down=-.31*span), offset(center, down=1.9*height)],
                 corners=[c, d])
    for name, p in locations.items():
        x, y = frame(p)
        projected[name] = dict(px=[x, y],
                               x_span=ratios(x, err(p), span, 2*r),
                               y_span=ratios(y, err(p), span, 2*r),
                               y_height=ratios(y, err(p), height, err(lips)))
        if name != "mouth_mid":
            lines["mark_" + name] = [offset(center, sign*.59*span, y) for sign in [-1, 1]]
    return dict(eye_axis=slope(a, b), corner_axis=slope(c, d),
                span_px=span, height_px=height,
                mouth_projection=guide(a, b, c, d, scale=height, offsets=(0, height)),
                points=projected, lines=lines)


def report(row):
    if not row.get("id") or not row.get("caution"):
        raise ValueError("include an id and note the conditions of the shot")
    if "axis" in row:
        if "eyes" in row or "mouth" in row:
            raise ValueError("choose a frontal view or a directed axis")
        if not row.get("axis_label") or not row.get("interval_label"):
            raise ValueError("identify both the axis and the visible interval")
        if "scale" in row["axis"] and not row.get("scale_label"):
            raise ValueError("identify the independent scale")
        if not math.isfinite(row["radius_px"]) or row["radius_px"] < 0:
            raise ValueError("check the marking radius")
        result = guide(**row["axis"])
        # For a fixed direction, endpoint errors change the span by at most 2r.
        err = row["radius_px"] * 2
        span = result["pixels"]["span"]
        result["fixed_span_px"] = [max(0., span-err), span+err]
        return dict(view=row, measured=result)
    return dict(view=row, measured=measure(**{k: row[k] for k in
                ("eyes", "mouth", "marks", "radius_px")}))


if __name__ == "__main__":
    views = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig"))
    if not views:
        raise ValueError("no views")
    print(json.dumps([report(v) for v in views], indent=2, allow_nan=False))
