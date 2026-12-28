"""Compare two near-frontal face outlines in eye coordinates without stretching."""
import argparse
import json
import math
import sys
from pathlib import Path

if __package__:
    from .face_guides import midpoint
    from .guide_axis import point
    from .visible_sections import sections
else:
    from face_guides import midpoint
    from guide_axis import point
    from visible_sections import sections


def example():
    """Invented polylines. B is wider but tapers faster in the first interval."""
    def front(x, y, height, widths):
        sides = [[[[x + sign*w, y + i*height/4] for i, w in enumerate(widths)]]
                 for sign in (-1, 1)]
        return dict(eyes=[[x-40, y], [x+40, y]], chin=[x, y+height], sides=sides)

    return dict(A=front(100, 40, 100, [74, 70, 60, 39, 0]),
                B=front(150, 60, 120, [90, 82, 64, 45, 0]),
                levels=[.25, .5, .75], unit="chin")


def measure(eyes, chin, sides, levels, unit="chin"):
    """Sample visible polylines in screen order. Positive angles mean inward."""
    a, b = map(point, eyes)
    origin = midpoint(a, b)
    span = math.dist(a, b)
    if not a[0] < b[0] or not 1e-8 < span < math.inf:
        raise ValueError("mark both eyes in screen order")
    ux, uy = (b[0]-a[0])/span, (b[1]-a[1])/span

    def local(p):
        x, y = point(p)
        dx, dy = x-origin[0], y-origin[1]
        return [dx*ux+dy*uy, dy*ux-dx*uy]

    height = local(chin)[1]
    if not 1e-8 < height < math.inf or unit not in ("chin", "span"):
        raise ValueError("check chin below eyes and unit (chin or span)")
    fractions = [v if unit == "chin" else v*span/height for v in levels]
    if (len(fractions) < 2 or any(isinstance(v, bool) for v in levels)
            or any(not 0 < v < 1 for v in fractions)
            or any(t >= u for t, u in zip(fractions, fractions[1:]))):
        raise ValueError("choose increasing levels strictly between eyes and chin")

    # Never infer an angle across an occlusion, even if both endpoints are visible.
    curves = [[[local(p) for p in path] for path in edge] for edge in sides]
    for edge in curves:
        bottom = -math.inf
        for path in edge:
            if len(path) < 2 or any(p[1] >= q[1] for p, q in zip(path, path[1:])):
                raise ValueError("trace each continuous edge from top to bottom")
            if path[0][1] <= bottom:
                raise ValueError("split or correct overlapping traces on one side")
            bottom = path[-1][1]

    end = [origin[0]-uy*height, origin[1]+ux*height]
    rows = sections([origin, end], sides, fractions)
    prev = None
    for r in rows:
        y = r["fraction"]*height
        r.update(drop_over_span=y/span, width_over_span=None, half_px=None,
                 inward_deg=None)
        if r["state"] == "visible":
            r["width_over_span"] = r["width_px"]/span
            # sections orders points along the clockwise normal, here right to left.
            r["half_px"] = [math.dist(r["center"], p) for p in reversed(r["line"])]
            if prev is not None and prev["state"] == "visible":
                y0 = prev["fraction"]*height
                intact = all(any(path[0][1] <= y0+1e-8 and path[-1][1] >= y-1e-8
                                 for path in edge) for edge in curves)
                if intact:
                    r["inward_deg"] = [math.degrees(math.atan2(p-q, y-y0))
                                       for p, q in zip(prev["half_px"], r["half_px"])]
        prev = r
    return dict(span_px=span, height_px=height, axis=[origin, end],
                curves_px=curves, stations=rows)


def measure_document(doc):
    """Read the reference alone, or both independently marked faces when supplied."""
    if not isinstance(doc, dict) or "A" not in doc:
        raise ValueError("Provide a marked reference A")
    keys = ("A", "B") if "B" in doc else ("A",)
    if not all(isinstance(doc[k], dict) for k in keys):
        raise ValueError("Expected marked face objects. Omit B for a single reference")
    return {k: measure(**doc[k], levels=doc["levels"], unit=doc["unit"]) for k in keys}


def overlay(reports):
    """Draw a single original-aspect overlay, using only the supplied traces."""
    groups, legend = [], []
    radius, lower, upper = .65, .1, -.1
    for name, color in (("A", "#00796b"), ("B", "#bd4d27")):
        if name == "B" and name not in reports:
            continue
        m = reports[name]
        legend.append(f'<tspan fill="{color}">{name}</tspan>')
        span = m["span_px"]
        groups.append(f'<g stroke="{color}" fill="none">')
        for edge in m["curves_px"]:
            for path in edge:
                pts = [(x/span, y/span) for x, y in path]
                radius = max(radius, *(abs(x) for x, y in pts))
                upper = min(upper, *(y for x, y in pts))
                lower = max(lower, *(y for x, y in pts))
                coords = " ".join(f"{x},{y}" for x, y in pts)
                groups.append(f'<polyline points="{coords}"/>')
        for row in m["stations"]:
            if row["half_px"] is None:
                continue
            l, r = row["half_px"]
            y = row["drop_over_span"]
            groups.append(f'<path d="M{-l/span} {y} H{r/span}" stroke-dasharray=".03 .02" opacity=".6"/>')
        groups.append('</g>')
    radius += .08
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="900" height="720" '
            f'viewBox="{-radius} {upper-.2} {2*radius} {lower-upper+.29}" stroke-width=".009">'
            f'<text x="-.5" y="{upper-.04}" font-family="sans-serif" font-size=".08">'
            f'{" / ".join(legend)}   eye span = 1</text>'
            f'<path d="M0 {upper} V{lower} M{-radius} 0 H{radius} M-.5 -.04 v.08 M.5 -.04 v.08" '
            'stroke="#778895" fill="none" stroke-width=".005"/>'
            + "".join(groups) + "</svg>")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", help="JSON file, or - for stdin")
    parser.add_argument("--example", action="store_true", help="print synthetic input")
    parser.add_argument("--svg", type=Path, help="save a fresh guide overlay")
    args = parser.parse_args()
    if args.example and args.input is None and not args.svg:
        print(json.dumps(example(), indent=2))
        return
    if args.example or not args.input:
        parser.error("provide input JSON, or use --example alone")
    try:
        raw = sys.stdin.buffer.read() if args.input == "-" else Path(args.input).read_bytes()
        doc = json.loads(raw.decode("utf-8-sig"))
        results = measure_document(doc)
        payload = json.dumps(results, allow_nan=False, indent=2)
        if args.svg:
            with args.svg.open("x", encoding="utf-8") as out:
                out.write(overlay(results))
        print(payload)
    except (KeyError, OSError, ValueError, TypeError, OverflowError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
