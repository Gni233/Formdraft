"""Distinguish a wider chin from a lower chin, without closing hidden contours."""
import math
from .guide_axis import point

EPS = 1.e-8


def example():
    # Two identical curves, the second moved down and to the right.
    curve = [[12, 62], [25, 82], [38, 94], [47, 99], [50, 100],
             [54, 99], [63, 94], [74, 82], [88, 62]]
    def profile(dx, dy):
        p = [[x+dx, y+dy] for x, y in curve]
        return dict(axis=[[0, 0], [100, 0]], trace=[p], tip=p[4])
    return dict(A=profile(0, 0), B=profile(3, 4),
                rises=[.02, .06, .12, .18, .26], alignment="fixed")


def _profile(d):
    if not isinstance(d, dict) or set(d) != {"axis", "trace", "tip"}:
        raise ValueError("A profile needs axis, trace and tip (null if hidden)")
    if not isinstance(d["axis"], list) or len(d["axis"]) != 2:
        raise ValueError("Provide two fixed marks, left to right")
    a, b = map(point, d["axis"])
    dx, dy = b[0]-a[0], b[1]-a[1]
    scale = math.hypot(dx, dy)
    if dx <= 0 or not EPS < scale < math.inf:
        raise ValueError("Provide a stable axis from screen left to screen right")

    def local(raw):
        x, y = point(raw)
        x, y = (x-a[0])/scale, (y-a[1])/scale
        p = [(dx/scale)*x+(dy/scale)*y, (dx/scale)*y-(dy/scale)*x]
        if not all(math.isfinite(i) for i in p):
            raise ValueError("Invalid local point")
        return p

    if not isinstance(d["trace"], list):
        raise ValueError("List separate continuous visible spans in trace")
    spans = []
    for raw in d["trace"]:
        if not isinstance(raw, list) or len(raw) < 2:
            raise ValueError("Each visible segment needs two or more marks")
        span = [local(p) for p in raw]
        if any(x[0] >= y[0]-EPS for x, y in zip(span, span[1:])):
            raise ValueError("Mark the visible bottom contour from left to right")
        if spans and spans[-1][-1][0] >= span[0][0]-EPS:
            raise ValueError("Do not merge overlapping neck and jaw contours")
        spans.append(span)
    tip = None if d["tip"] is None else local(d["tip"])
    root = None
    if tip is not None:
        for index, span in enumerate(spans):
            if any(math.dist(p, tip) <= EPS for p in span[1:-1]):
                root = index
        if root is None or any(p[1] > tip[1]+EPS for q in spans for p in q):
            raise ValueError("Mark a visible lowest vertex with connected traces on both sides")
    return dict(scale_px=scale, trace=spans, tip=tip, component=root)


def _cut(profile, y):
    empty = dict(height=y, ends=None, width=None, width_px=None, center=None,
                 half_widths=None, center_from_tip=None)

    def missing(state):
        return dict(empty, state=state)

    if y is None:
        return missing("hidden_tip")
    if profile["tip"] is not None and y >= profile["tip"][1]-EPS:
        return missing("at_or_below_tip")
    hits = []
    tangent = False
    for k, span in enumerate(profile["trace"]):
        for prev, vertex, nxt in zip(span, span[1:], span[2:]):
            if abs(vertex[1]-y) <= EPS and (prev[1]-y)*(nxt[1]-y) > 0:
                tangent = True
        for (x0, y0), (x1, y1) in zip(span, span[1:]):
            if y < min(y0, y1)-EPS or y > max(y0, y1)+EPS:
                continue
            if abs(y1-y0) <= EPS:
                return missing("level_segment")
            t = max(0., min(1., (y-y0)/(y1-y0)))
            x = x0+t*(x1-x0)
            if not hits or abs(hits[-1][0]-x) > EPS:
                hits.append((x, k))
    if len(hits) != 2:
        return missing("missing_edge" if len(hits) < 2 else "multiple_crossings")
    if tangent:
        return missing("tangent")
    (left, i), (right, j) = hits
    if i != j or (profile["component"] is not None and i != profile["component"]):
        return missing("disconnected")
    if profile["tip"] is None:
        return missing("hidden_tip")
    x = profile["tip"][0]
    if not left < x < right:
        return missing("outside_tip")
    width = right-left
    return dict(height=y, state="visible", ends=[left, right], width=width,
                width_px=width*profile["scale_px"], center=(right+left)/2,
                half_widths=[x-left, right-x], center_from_tip=(right+left)/2-x)


def measure_document(doc):
    if not isinstance(doc, dict) or set(doc)-{"A", "B", "rises", "alignment"} or not {
            "A", "rises", "alignment"} <= set(doc):
        raise ValueError("Use A, optional B, rises and alignment")
    if doc["alignment"] not in ("fixed", "estimated", "unknown"):
        raise ValueError("Record fixed, estimated or unknown alignment")
    rises = doc["rises"]
    if (not isinstance(rises, list) or not 2 <= len(rises) <= 128 or any(
            type(x) not in (float, int) or not 0 < x < 1.e6 for x in rises)
            or any(b-a <= EPS for a, b in zip(rises, rises[1:]))):
        raise ValueError("Use at least two increasing positive offsets in axis lengths")
    profiles = {k: _profile(doc[k]) for k in ("A", "B") if k in doc}
    ref = profiles["A"]["tip"]
    rows = []
    for rise in rises:
        row = dict(rise=rise)
        fixed = None if ref is None else ref[1]-rise
        for k, q in profiles.items():
            moving = None if q["tip"] is None else q["tip"][1]-rise
            row[k] = dict(from_tip=_cut(q, moving), from_axis=_cut(q, fixed))
        if "B" in profiles:
            change = {}
            for section in ("from_tip", "from_axis"):
                first, last = row["A"][section], row["B"][section]
                ok = first["state"] == last["state"] == "visible"
                change[section] = (dict(width=last["width"]-first["width"],
                                        center=last["center"]-first["center"],
                                        center_from_tip=last["center_from_tip"]-first["center_from_tip"],
                                        half_widths=[last["half_widths"][i]-first["half_widths"][i]
                                                     for i in (0, 1)]) if ok else None)
            row["change"] = change
        rows.append(row)
    shift = None
    if ref is not None and "B" in profiles and profiles["B"]["tip"] is not None:
        shift = [v-u for u, v in zip(ref, profiles["B"]["tip"])]
    return dict(profiles=profiles, rows=rows, tip_shift=shift, alignment=doc["alignment"],
                units="axis lengths, right and down positive. Changes are B minus A.",
                scope="Projected contours only. Compare appearance when alignment is uncertain.")


def overlay(report):
    """Keep a common scale for the fixed frame and the translated frame."""
    data = report["profiles"]
    reference = data["A"]["tip"]
    frames = []
    for key in ("from_axis", "from_tip"):
        group = {}
        for name, p in data.items():
            offset = ((0., 0.) if key == "from_axis" or not reference or not p["tip"]
                      else tuple(x-y for x, y in zip(reference, p["tip"])))
            group[name] = [[(x+offset[0], y+offset[1]) for x, y in span] for span in p["trace"]]
        frames.append(group)
    pts = [xy for group in frames for parts in group.values() for span in parts for xy in span]
    xs, ys = zip(*(pts or [(0., 0.), (1., 1.)]))
    cx, cy = (max(xs)+min(xs))/2, (max(ys)+min(ys))/2
    s = min(474/max(EPS, max(xs)-min(xs)), 262/max(EPS, max(ys)-min(ys)))
    out = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1120 505" width="1120" height="505">',
           '<rect width="1120" height="505" fill="#faf9f6"/>',
           '<g font-family="Segoe UI, sans-serif" fill="#193446">',
           '<text x="24" y="38" font-size="23">Chin arc    /    two ways to compare the same contour</text>',
           '<text x="24" y="80" font-size="19">Fixed to the head</text>',
           '<text x="578" y="80" font-size="19">Aligned on each marked tip</text>']
    for index, group in enumerate(frames):
        def map_point(x, y):
            return f"{281+index*554+(x-cx)*s:.3f},{244+(y-cy)*s:.3f}"
        if index and any(p["tip"] is None for p in data.values()):
            out.append('<text x="590" y="240" font-size="16">Tip hidden. No translation inferred.</text>')
            continue
        for name, parts in group.items():
            color = "#006e65" if name == "A" else "#bd5129"
            dash = "" if name == "A" else ' stroke-dasharray="8 4"'
            for span in parts:
                points = " ".join(map_point(*xy) for xy in span)
                out.append(f'<polyline fill="none" stroke="{color}" points="{points}" stroke-width="3"{dash}/>')
            for r in report["rows"][::max(1, math.ceil(len(report["rows"])/8))]:
                row = r[name]["from_tip" if index else "from_axis"]
                if row["ends"] is None:
                    continue
                dx = 0 if not index else reference[0]-data[name]["tip"][0]
                y = reference[1]-r["rise"]
                corners = " ".join(map_point(v+dx, y) for v in row["ends"])
                out.append(f'<polyline points="{corners}" stroke="{color}" opacity=".55" stroke-width="1.4"{dash}/>')
    out += ['<text x="24" y="427" font-size="17" fill="#006e65">A   solid</text>']
    if "B" in data:
        out.append('<text x="160" y="427" font-size="17" fill="#bd5129">B   dashed</text>')
    out += [f'<text x="380" y="427" font-size="17">Alignment     {report["alignment"]}</text>',
            '<text x="24" y="475" font-size="16">All lengths use the anchor scale. Ambiguous and disconnected cuts are left blank. No depth inferred.</text>',
            '</g></svg>', '']
    return "\n".join(out)
