"""Measure the projected chin cap and local far-cheek turns. Input y increases down."""
import argparse
import json
import math
import sys
from pathlib import Path

if __package__:
    from .guide_axis import point
else:
    from guide_axis import point


def example():
    """Terminal width at three scales, a dent and a broken observation window."""
    return {
        "front": dict(chin=[50, 100], heights=[1, 4, 10], unit="mm",
                      scale=dict(mm_per_px=.5, span_px=40),
                      sides=[[[[30, 80], [38, 92], [44, 98], [50, 100]]],
                             [[[70, 80], [62, 92], [56, 98], [50, 100]]]]),
        "oblique": dict(side="left", scale=dict(mm_per_px=.25, span_px=80),
                        paths=[[[30, 40], [39, 52], [42, 64]]],
                        windows_px=[[40, 64], [52, 70]])}


def _number(x):
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
        raise ValueError("expected a finite number")
    return x


def _scale(mm_per_px=None, span_px=None, sample_px=1., source="image"):
    if source not in ("image", "mesh"):
        raise ValueError("source is image or mesh")
    for v in (mm_per_px, span_px):
        if v is not None and _number(v) <= 0:
            raise ValueError("invalid physical or landmark scale")
    if _number(sample_px) <= 0:
        raise ValueError("size of an original pixel must be positive")
    return dict(mm_per_px=mm_per_px, span_px=span_px, sample_px=sample_px, source=source)


def _length(x, scale):
    mm, span = scale["mm_per_px"], scale["span_px"]
    return dict(px=x, native_px=x/scale["sample_px"],
                mm=None if mm is None else x*mm,
                over_span=None if span is None else x/span)


def _paths(edge):
    """Same list of y-ordered visible paths as whole_face, no gap filling."""
    paths = []
    for path in edge:
        pts = [point(p) for p in path]
        if len(pts) < 2 or any(a[1] >= b[1] for a, b in zip(pts, pts[1:])):
            raise ValueError("trace continuous edges top to bottom with strictly increasing y")
        if paths and pts[0][1] <= paths[-1][-1][1]:
            raise ValueError("overlapping or out of order paths")
        paths.append(pts)
    return paths


def _sample(paths, y):
    for i, path in enumerate(paths):
        if path[0][1] <= y <= path[-1][1]:
            for (x0, y0), (x1, y1) in zip(path, path[1:]):
                if y <= y1:
                    return i, x0 + (x1-x0)*((y-y0)/(y1-y0))
    return None, None


def front(chin, sides, heights, unit="px", scale=None):
    """Secants run from each fixed-height cut down to the measured tip."""
    s = _scale(**({} if scale is None else scale))
    if unit == "mm" and s["mm_per_px"]:
        factor = 1./s["mm_per_px"]
    elif unit == "span" and s["span_px"]:
        factor = s["span_px"]
    elif unit == "px":
        factor = 1.
    else:
        raise ValueError("use px, or supply calibration for mm or span")
    levels = [_number(v)*factor for v in heights]
    if not levels or min(levels) <= 0 or any(a >= b for a, b in zip(levels, levels[1:])):
        raise ValueError("give increasing positive heights above the tip")
    left, right = map(_paths, sides)
    report = dict(scale=s, stations=[], blind=[])
    if chin is None:
        report["blind"].append("missing_tip")
        return report
    cx, cy = point(chin)
    edges = [left, right]
    for paths in edges:
        if paths and paths[-1][-1][1] > cy:
            raise ValueError("check tip and exclude neck below chin")
    # A width can be measured even if the edge breaks lower down.
    for h in levels:
        y = cy-h
        row = dict(height=_length(h, s), y_px=y, width=None, half=None,
                   inward_deg=[None, None], tip=None, blind=[])
        report["stations"].append(row)
        if h < 2*s["sample_px"]:
            row["blind"].append("height_under_two_native_pixels")
        halves = []
        for i, paths in enumerate(edges):
            name = ("left", "right")[i]
            index, x = _sample(paths, y)
            if x is None:
                row["blind"].append(name+"_missing")
                halves.append(None)
                continue
            half = (cx-x) if i == 0 else (x-cx)
            halves.append(half)
            if math.dist(paths[index][-1], (cx, cy)) > 1e-8:
                row["blind"].append(name+"_gap_to_tip")
            else:
                row["inward_deg"][i] = math.degrees(math.atan2(half, h))
        row["half"] = [None if v is None else _length(v, s) for v in halves]
        if None in halves:
            continue
        a, b = halves
        if a+b <= 0:
            raise ValueError("check reversed or crossed front edges")
        row["width"] = _length(a+b, s)
        if a+b < 2*s["sample_px"]:
            row["blind"].append("width_under_two_native_pixels")
        if min(a, b) <= 0:
            row["blind"].append("tip_axis_outside")
            continue
        if None in row["inward_deg"]:
            continue
        # Menger curvature: twice the altitude / product of the two tip chords.
        k = 2*h/(math.hypot(a, h)*math.hypot(b, h))
        mm, span = s["mm_per_px"], s["span_px"]
        row["tip"] = dict(included_deg=sum(row["inward_deg"]), k_per_px=k,
                          k_per_mm=None if mm is None else k/mm,
                          k_times_span=None if span is None else k*span,
                          radius=_length(1/k, s))
    return report

def oblique(paths, side, windows_px, scale=None):
    """Measure deviation orthogonal to each local chord of a visible far edge."""
    s = _scale(**({} if scale is None else scale))
    edge = _paths(paths)
    if side not in ("left", "right") or not windows_px:
        raise ValueError("provide a screen side and at least one local y interval")
    sign = 1 if side == "left" else -1
    report = dict(scale=s, side=side, windows=[])
    for pair in windows_px:
        y0, y1 = point(pair)
        if y1 <= y0:
            raise ValueError("chord must run down from cheek to chin")
        row = dict(window_px=pair, blind=[], inward=None, outward=None)
        report["windows"].append(row)
        i, x0 = _sample(edge, y0)
        j, x1 = _sample(edge, y1)
        if i is None or i != j:
            row["blind"].append("gap_or_missing_endpoint")
            continue
        dx, dy = x1-x0, y1-y0
        length = math.hypot(dx, dy)
        row.update(endpoints_px=[[x0, y0], [x1, y1]], chord=_length(length, s))
        if dy < 2*s["sample_px"]:
            row["blind"].append("height_under_two_native_pixels")
        # Piecewise linear extrema occur at vertices. Reject a folded-back
        # projection before treating distance to an infinite line as chord sag.
        samples = []
        for x, y in edge[i]:
            if y0 < y < y1:
                u, v = x-x0, y-y0
                t = (u*dx+v*dy)/length**2
                if not 0 <= t <= 1:
                    row["blind"].append("foot_outside_chord")
                    break
                d = sign*(dy*u-dx*v)/length
                if abs(d) <= 8*math.ulp(max(map(abs, (x0, y0, x1, y1, x, y)))):
                    d = 0.
                samples.append((d, x, y))
        if "foot_outside_chord" in row["blind"]:
            continue
        if not samples:
            row["blind"].append("no_interior_sample")
            continue
        row["interior_samples"] = len(samples)
        for field, polarity in (("inward", 1), ("outward", -1)):
            d, x, y = max(samples, key=lambda p: polarity*p[0])
            depth = max(0., d*polarity)
            peak = dict(normal=_length(depth, s), horizontal=_length(depth*length/dy, s),
                        point_px=None, headings_deg=None, turn_deg=None)
            row[field] = peak
            if depth > 0:
                a = math.degrees(math.atan2(sign*(x-x0), y-y0))
                b = math.degrees(math.atan2(sign*(x1-x), y1-y))
                peak.update(point_px=[x, y], headings_deg=[a, b], turn_deg=b-a)
                if min(y-y0, y1-y) < s["sample_px"]:
                    row["blind"].append(field+"_short_turn")
        if max(abs(p[0]) for p in samples) < s["sample_px"]:
            row["blind"].append("deviation_under_one_native_pixel")
        else:
            for field in ("inward", "outward"):
                if 0 < row[field]["normal"]["native_px"] < 1:
                    row["blind"].append(field+"_under_one_native_pixel")
    return report


def measure_document(doc):
    if not isinstance(doc, dict) or not doc or set(doc)-{"front", "oblique"}:
        raise ValueError("provide front and/or oblique marks")
    return {k: fn(**doc[k]) for k, fn in (("front", front), ("oblique", oblique)) if k in doc}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", help="JSON path or - for stdin")
    parser.add_argument("--example", action="store_true", help="print synthetic input")
    args = parser.parse_args()
    if args.example and args.input is None:
        print(json.dumps(example(), indent=2))
        return
    if args.example or not args.input:
        parser.error("provide input JSON, or use --example alone")
    try:
        raw = sys.stdin.buffer.read() if args.input == "-" else Path(args.input).read_bytes()
        result = measure_document(json.loads(raw.decode("utf-8-sig")))
        print(json.dumps(result, allow_nan=False, indent=2))
    except (OSError, ValueError, TypeError, OverflowError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
