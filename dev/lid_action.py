"""Compare marked palpebral margins at homologous stations in two static views.

Image y grows down. Each local frame is defined by two independent anchors,
not by the moving lids, pupils or specular highlights. Standard library only.
"""
from bisect import bisect_left
from html import escape
import math

LINES = ("upper", "lower", "crest", "fold", "window_top", "window_bottom")
COLORS = ("#963e22", "#007266", "#4e8799", "#996da2", "#6c8190", "#6c8190")
EPS = 1e-9


def example():
    common = dict(axis=[[0, 50], [100, 50]], mark_px=.25,
                  upper=[[[5, 51], [25, 45], [50, 40], [75, 43], [95, 49]]],
                  lower=[[[5, 52], [25, 57], [50, 60], [75, 55], [95, 50]]],
                  crest=[[[30, 65], [50, 69], [70, 63]]],
                  window_top=[[[25, 47], [50, 36], [75, 47]]],
                  window_bottom=[[[25, 54], [50, 64], [75, 54]]])
    shifted = dict(common,
                   upper=[[[5, 51], [25, 44], [50, 37], [75, 42], [95, 49]]],
                   lower=[[[5, 52], [25, 56], [50, 57], [75, 54], [95, 50]]],
                   crest=[[[30, 62], [50, 64]], [[65, 62], [75, 61]]])
    return dict(A=dict(common, name="Rest"), B=dict(shifted, name="Small squeeze"),
                stations=[.1, .25, .4, .5, .6, .75, .9], camera="fixed", gaze="fixed",
                anchor="Synthetic frozen head frame", side="screen left")


def _number(x):
    if type(x) not in (int, float) or not -1e10 <= x <= 1e10:
        raise ValueError("Expected a finite image coordinate or fraction")
    return float(x)


def _point(p):
    if not isinstance(p, list) or len(p) != 2:
        raise ValueError("Use [x, y] points in pixels")
    return tuple(map(_number, p))


def _label(s):
    if not isinstance(s, str) or not s.strip() or len(s) > 160 or any(
            ord(c) < 32 or 0xd800 <= ord(c) <= 0xdfff or ord(c) in (0xfffe, 0xffff) for c in s):
        raise ValueError("Expected a short, single-line label")
    return s.strip()


def _segments(raw, project):
    if not isinstance(raw, list):
        raise ValueError("A line is a list of visible spans")
    out = []
    last = -math.inf
    for span in raw:
        if not isinstance(span, list) or len(span) < 2:
            raise ValueError("Mark two or more points in each span")
        pts = []
        for point in span:
            x, y = project(*_point(point))
            if x <= last + EPS:
                raise ValueError("Each boundary must advance along its axis, with separate visible spans")
            last = x
            pts.append([x, y])
        out.append(pts)
    return out


def _at(spans, x):
    for points in spans:
        if points[0][0] - EPS <= x <= points[-1][0] + EPS:
            j = max(1, min(len(points)-1, bisect_left(points, [x])))
            left, y0 = points[j-1]
            right, y1 = points[j]
            t = max(0., min(1., (x-left)/(right-left)))
            return y0 + t * (y1-y0)
    return None


def _frame(doc):
    if not isinstance(doc, dict) or set(doc) - {"name", "axis", "mark_px", *LINES}:
        raise ValueError("Unknown frame field")
    if not {"name", "axis", "mark_px", "upper", "lower"} <= doc.keys():
        raise ValueError("Each frame needs name, axis, mark_px, upper and lower")
    if ("window_top" in doc) != ("window_bottom" in doc):
        raise ValueError("The optical window needs both arcs")
    axis = doc["axis"]
    if not isinstance(axis, list) or len(axis) != 2:
        raise ValueError("Provide two fixed head anchors, left to right")
    x0, y0 = _point(axis[0])
    x1, y1 = _point(axis[1])
    dx, dy = x1-x0, y1-y0
    size = math.hypot(dx, dy)
    if dx <= 0 or size <= EPS:
        raise ValueError("Order independent axis marks from screen left to right")
    error = _number(doc["mark_px"])
    if error < 0:
        raise ValueError("mark_px is the nonnegative uncertainty of each marked edge")

    def project(x, y):
        return ((dx*(x-x0) + dy*(y-y0)) / size**2,
                (dx*(y-y0) - dy*(x-x0)) / size**2)

    lines = {key: _segments(doc.get(key, []), project) for key in LINES}
    # A piecewise linear crossing can only start at or between joint knots.
    for top, bottom in [("upper", "lower"), ("window_top", "window_bottom")]:
        for k in (top, bottom):
            for span in lines[k]:
                for x, _ in span:
                    a, b = _at(lines[top], x), _at(lines[bottom], x)
                    if a is not None and b is not None and b < a - EPS:
                        raise ValueError(f"Crossed boundaries at {x:.4f}: {top}, {bottom}")
    return dict(name=_label(doc["name"]), axis_px=size, mark_px=error, lines=lines)


def _row(frame, x):
    ys = {k: _at(v, x) for k, v in frame["lines"].items()}
    upper, lower = ys["upper"], ys["lower"]
    top, bottom = ys["window_top"], ys["window_bottom"]
    gap = middle = lower_cover = upper_cover = None
    if upper is not None and lower is not None:
        gap, middle = max(0., lower-upper), (upper+lower)/2
    if top is not None and bottom is not None and bottom-top > EPS:
        if lower is not None:
            lower_cover = max(0., min(1., (bottom-lower)/(bottom-top)))
        if upper is not None:
            upper_cover = max(0., min(1., (upper-top)/(bottom-top)))
    return dict(**ys, opening=gap, midpoint=middle,
                opening_px=None if gap is None else gap*frame["axis_px"],
                window_lower_fraction=lower_cover, window_upper_fraction=upper_cover)


def _change(a, b, uncertainty):
    # Upward is positive only for shifts. Distances and fractions use B minus A.
    result = {}
    for key in ("upper", "lower", "midpoint", "crest", "fold", "opening",
                "window_lower_fraction", "window_upper_fraction"):
        rise = key not in ("opening", "window_lower_fraction", "window_upper_fraction")
        field = key + ("_rise" if rise else "_change")
        diff = None
        if a[key] is not None and b[key] is not None:
            diff = a[key]-b[key] if rise else b[key]-a[key]
        result[field] = diff
        if key in ("upper", "lower", "opening", "midpoint", "crest", "fold"):
            radius = uncertainty * (2 if key == "opening" else 1)
            result[field+"_range"] = None if diff is None else [diff-radius, diff+radius]
    return result


def _coverage(frame):
    """Exact piecewise-linear integral over a single documented window.

    Disconnected outlines or unmatched extents do not define a complete domain.
    Each margin must independently cover the entire interval. This rejects an
    unmarked gap even when there is no station inside it.
    """
    marks = frame["lines"]
    top, base = marks["window_top"], marks["window_bottom"]
    if len(top) != 1 or len(base) != 1:
        return None
    lo, hi = top[0][0][0], top[0][-1][0]
    if abs(lo-base[0][0][0]) > EPS or abs(hi-base[0][-1][0]) > EPS:
        return None
    knots = sorted({x for arc in (top, base) for x, _ in arc[0] if lo <= x <= hi})

    def height(x):
        return max(0., _at(base, x)-_at(top, x))

    area = math.fsum(.5*(b-a)*(height(a)+height(b)) for a, b in zip(knots, knots[1:]))
    if area <= EPS**2:
        return None

    def covered(key):
        # Integrate the clipped length by splitting wherever the margin
        # crosses either boundary. The integrand is linear on each subinterval.
        edge = marks[key]
        span = next((s for s in edge if s[0][0] <= lo+EPS and s[-1][0] >= hi-EPS), None)
        if span is None:
            return None
        xs = sorted(set(knots).union(x for x, _ in span if lo < x < hi))
        edge = [span]

        def length(x):
            diff = (_at(edge, x)-_at(top, x) if key == "upper"
                    else _at(base, x)-_at(edge, x))
            return max(0., min(height(x), diff))

        pieces = []
        for a, b in zip(xs, xs[1:]):
            cuts = [a, b]
            for arc in (top, base):
                p, q = _at(edge, a)-_at(arc, a), _at(edge, b)-_at(arc, b)
                if p*q < 0:
                    cuts.append(a+(b-a)*p/(p-q))
            cuts.sort()
            pieces.extend(.5*(y-x)*(length(x)+length(y)) for x, y in zip(cuts, cuts[1:]))
        return min(1., math.fsum(pieces)/area)

    return dict(station_range=[lo, hi], area_px2=area*frame["axis_px"]**2,
                lower_fraction=covered("lower"), upper_fraction=covered("upper"),
                scope="Marked projected window only. Interpolates continuous spans linearly.")


def measure_document(doc):
    keys = {"A", "B", "stations", "camera", "gaze", "anchor", "side"}
    if not isinstance(doc, dict) or set(doc) != keys:
        raise ValueError("Use A, B, stations, camera, gaze, anchor and side")
    for key in ("camera", "gaze"):
        if doc[key] not in ("fixed", "changed", "unknown"):
            raise ValueError(f"{key} must be fixed, changed or unknown")
    stations = doc["stations"]
    if not isinstance(stations, list) or not 1 <= len(stations) <= 2049:
        raise ValueError("Use 1 to 2049 distinct stations along the axis")
    xs = list(map(_number, stations))
    if xs[0] < 0 or xs[-1] > 1 or any(q-p <= EPS for p, q in zip(xs, xs[1:])):
        raise ValueError("Use increasing stations between 0 and 1")
    frames = {k: _frame(doc[k]) for k in ("A", "B")}
    uncertainty = sum(f["mark_px"]/f["axis_px"] for f in frames.values())
    rows = []
    for x in xs:
        a, b = (_row(f, x) for f in frames.values())
        rows.append(dict(station=x, A=a, B=b, change=_change(a, b, uncertainty)))
    return dict(side=_label(doc["side"]), anchor=_label(doc["anchor"]),
                camera=doc["camera"], gaze=doc["gaze"],
                comparison="fixed_projection" if doc["camera"] == doc["gaze"] == "fixed"
                else "appearance_only",
                units="axis spans (positive down), rises positive up, window fractions per column",
                uncertainty="Edge marking only. Excludes axis, camera, glare and correspondence error.",
                coverage={k: _coverage(f) for k, f in frames.items()}, frames=frames, rows=rows)


def overlay(report):
    """Display the two projected profiles on a single scale, preserving all gaps."""
    frames, rows = report["frames"], report["rows"]
    xy = [(0, 0), (1, 0)] + [p for f in frames.values() for spans in f["lines"].values()
                            for span in spans for p in span]
    xmin, xmax = min(x for x, _ in xy), max(x for x, _ in xy)
    ymin, ymax = min(y for _, y in xy), max(y for _, y in xy)
    scale = min(912/(xmax-xmin), 180/max(.001, ymax-ymin))
    px = lambda x: 510 + scale*(x-(xmin+xmax)/2)
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1020" height="718" viewBox="0 0 1020 718">',
           '<rect width="1020" height="718" fill="#f9f8f5"/>',
           '<g font-family="Segoe UI, sans-serif" fill="#183545">']
    def text(x, y, s, size=17, color="#183545"):
        svg.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}">{escape(s)}</text>')
    text(36, 38, f"Lid motion   /   {report['side'][:34]}   /   {report['comparison']}", 22)
    for i, (name, frame) in enumerate(frames.items()):
        start = 69+272*i
        text(36, start+12, f"{name}    {frame['name'][:31]}   ·   {frame['axis_px']:.2f} px", 17)
        def py(y):
            return start+131 + scale*(y-(ymin+ymax)/2)
        svg.append(f'<path d="M{px(0):.2f} {py(0):.2f}H{px(1):.2f}" stroke="#93a9af" stroke-dasharray="5 4"/>')
        # Dense arrays remain in the JSON. Thin the display marks only.
        for r in rows[::max(1, math.ceil(len(rows)/18))]:
            x = px(r["station"])
            u, l = r[name]["upper"], r[name]["lower"]
            if u is not None and l is not None:
                svg.append(f'<path d="M{x:.2f} {py(u):.2f}V{py(l):.2f}" stroke="#8ba9b1" stroke-width="1.5"/>')
            for y, color in ((u, COLORS[0]), (l, COLORS[1])):
                if y is not None:
                    svg.append(f'<circle cx="{x:.2f}" cy="{py(y):.2f}" r="3" fill="{color}"/>')
        for attr, color in zip(LINES, COLORS):
            for span in frame["lines"][attr]:
                d = " ".join(f"{px(x):.2f},{py(y):.2f}" for x, y in span)
                dash = ' stroke-dasharray="4 5"' if attr.startswith("window") else ""
                svg.append(f'<polyline points="{d}" stroke="{color}" stroke-width="2.3" fill="none"{dash}/>')
    for i, s in enumerate(("Upper margin", "Lower margin", "Crest", "Fold", "Optical window")):
        text(36+196*i, 631, s, 16, COLORS[i])
    text(36, 667, "Same scale. Vertical lines show measured openings. Gaps are not interpolated.")
    text(36, 694, "Compare both margins relative to the anchors. Static marks alone do not identify motion or cause.", 16)
    return "\n".join(svg + ["</g></svg>", ""])
