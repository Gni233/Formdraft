"""Test a longitudinal seam constrained outside a straight cylinder (mm).

Only an infeasible length budget can reject an arrangement. A shorter lower
bound never certifies fit. Paths run in material order, not sorted by height.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path


def number(value, name):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError(f"{name} must be finite")
    return float(value)


def xyz(point):
    if not isinstance(point, (list, tuple)) or len(point) != 3:
        raise ValueError("supply three coordinates in millimetres")
    return tuple(number(v, "coordinate") for v in point)


def turn(p, q):
    """Signed principal angle in the common local XY plane."""
    a, b = math.atan2(p[1], p[0]), math.atan2(q[1], q[0])
    return math.remainder(b - a, math.tau)


def closest_radius(p, q):
    """Minimum on the projected segment, also for unequal end radii."""
    dx, dy = q[0] - p[0], q[1] - p[1]
    length = math.hypot(dx, dy)
    if not length:
        return math.hypot(*p[:2])
    ux, uy = dx / length, dy / length
    along = min(length, max(0.0, -(p[0] * ux + p[1] * uy)))
    return math.hypot(p[0] + along * ux, p[1] + along * uy)


class Uncertain(Exception):
    """Insufficient geometric evidence, distinct from malformed input."""


def read_trace(*, radius, points_mm, direction=None, marks=None, origin_mm=(0, 0, 0),
               kind="samples", max_step_deg=None):
    if not isinstance(points_mm, (list, tuple)):
        raise ValueError("points_mm must be an ordered array")
    origin = xyz(origin_mm)
    pts = [xyz([a - b for a, b in zip(xyz(p), origin)]) for p in points_mm]
    if len(pts) < 2:
        raise Uncertain("insufficient_points")
    if marks is not None:
        if (not isinstance(marks, (list, tuple)) or len(marks) != 2 or
                any(not isinstance(s, str) or not s.strip() for s in marks)):
            raise ValueError("marks must name the two observed ends in acquisition order")
        marks = list(marks)
    if direction is None:
        raise Uncertain("direction_missing")
    if direction not in ("to_cuff", "from_cuff"):
        raise ValueError("specify to_cuff or from_cuff")
    if direction == "from_cuff":
        pts.reverse()
        if marks is not None:
            marks.reverse()
    if kind not in ("samples", "polyline"):
        raise ValueError("kind must be samples or polyline")
    radii = [math.hypot(*p[:2]) for p in pts]
    if min(radii) < radius:
        raise Uncertain("axis_or_core_violation")
    if all(p == pts[0] for p in pts[1:]):
        raise Uncertain("collapsed_path")
    steps = [turn(p, q) for p, q in zip(pts, pts[1:])]
    largest = max(map(abs, steps))
    if largest >= math.pi - 1e-9:
        raise Uncertain("ambiguous_half_turn")
    minimum = None
    if kind == "polyline":
        if max_step_deg is not None:
            raise ValueError("max_step_deg is for sampled curves only")
        minimum = min(closest_radius(p, q) for p, q in zip(pts, pts[1:]))
        if minimum < radius:
            raise Uncertain("segment_enters_core")
    else:
        # A small observed principal angle does not rule out a missed full turn.
        # This bound must come from the continuous source, not from these points.
        if max_step_deg is None:
            raise Uncertain("uncertified_sampling")
        cap = math.radians(number(max_step_deg, "max_step_deg"))
        if cap < 0:
            raise ValueError("negative angular travel bound")
        if cap >= math.pi - 1e-9 or largest > cap + 1e-12:
            raise Uncertain("ambiguous_or_inconsistent_sampling")
    total = math.fsum(steps)
    offsets, running = [0.0], 0.0
    for delta in steps:
        running += delta
        offsets.append(running)
    summary = dict(marks=marks, signed_turns=total / math.tau,
                   angular_span_deg=math.degrees(max(offsets) - min(offsets)),
                   net_end_deg=math.degrees(turn(pts[0], pts[-1])),
                   largest_step_deg=math.degrees(largest),
                   chord_sum_mm=math.fsum(math.dist(p, q) for p, q in zip(pts, pts[1:])),
                   min_segment_radius_mm=minimum)
    return pts, steps, summary


def check(*, seam, radius_mm, fixed_ends=False, available_mm=None, length_mm=None,
          extra_mm=None, reference=None, fixed_indices=(), tolerance_mm=0.0):
    """Axis parallel to local Z. Extra is usable length, never cutting allowance."""
    radius = number(radius_mm, "radius_mm")
    tol = number(tolerance_mm, "tolerance_mm")
    if radius <= 0 or tol < 0 or type(fixed_ends) is not bool:
        raise ValueError("positive radius, nonnegative tolerance and boolean fixed_ends required")
    if available_mm is not None:
        if length_mm is not None or extra_mm is not None:
            raise ValueError("choose available_mm or length_mm plus extra_mm")
        cap = number(available_mm, "available_mm")
    elif length_mm is not None:
        base = number(length_mm, "length_mm")
        extra = number(0 if extra_mm is None else extra_mm, "extra_mm")
        if base <= 0 or extra < 0:
            raise ValueError("length must be positive and usable extra nonnegative")
        cap = number(base + extra, "total available length")
    elif extra_mm is not None:
        raise ValueError("extra_mm requires length_mm")
    else:
        cap = None
    if cap is not None and cap <= 0:
        raise ValueError("available length must be positive")
    result = dict(status="unknown", fit="unknown", available_mm=cap)
    paths = {}
    for role, trace in (("seam", seam), ("reference", reference)):
        if role == "reference" and trace is None:
            continue
        if not isinstance(trace, dict):
            raise ValueError(f"{role} must be a trace object")
        try:
            pts, steps, result[role] = read_trace(radius=radius, **trace)
        except Uncertain as exc:
            return dict(result, reason=f"{role}.{exc}")
        paths[role] = pts, steps
    pts, steps = paths["seam"]
    if reference is not None:
        ref, _ = paths["reference"]
        a, b = result["seam"], result["reference"]
        matched = a["marks"] == b["marks"] if a["marks"] and b["marks"] else None
        # End offsets and whole-path turns do not need synchronous sampling.
        # Relative rotation is diagnostic only. It is NOT the absolute winding
        # of the material seam around the cylinder used in the bound.
        result["registration"] = dict(
            marks_match=matched, relative_turns=a["signed_turns"] - b["signed_turns"],
            offset_deg=[math.degrees(turn(ref[i], pts[i])) for i in (0, -1)],
            offset_z_mm=[pts[i][2] - ref[i][2] for i in (0, -1)])
        if matched is False:
            return dict(result, reason="different_end_marks")
    if not fixed_ends:
        return dict(result, reason="ends_not_confirmed_fixed")
    if not isinstance(fixed_indices, (list, tuple)) or any(
            type(i) is not int or not 0 < i < len(pts) - 1 for i in fixed_indices):
        raise ValueError("fixed_indices must be interior vertex indices in input order")
    if len(set(fixed_indices)) != len(fixed_indices):
        raise ValueError("duplicate fixed station")
    pins = list(fixed_indices)
    if seam["direction"] == "from_cuff":
        pins = [len(pts) - 1 - i for i in pins]
    stations = [0, *sorted(pins), len(pts) - 1]
    bounds = []
    for i, j in zip(stations, stations[1:]):
        p, q = pts[i], pts[j]
        dz = q[2] - p[2]
        dr = math.hypot(*q[:2]) - math.hypot(*p[:2])
        angle = math.fsum(steps[i:j])
        bounds.append(max(math.dist(p, q), math.hypot(dz, dr, radius * angle)))
    lower = number(math.fsum(bounds), "lower bound")
    result.update(interval_bounds_mm=bounds, lower_bound_mm=lower)
    if cap is None:
        return dict(result, reason="length_unknown")
    margin = cap - lower
    reject = margin < -(tol + max(1e-9, 1e-12 * max(cap, lower)))
    return dict(result, status="reject" if reject else "not_excluded",
                reason="insufficient_length" if reject else "length_bound_only",
                margin_mm=margin)


def example(case):
    """Same marked ends. C returns after a partial turn. D lacks the middle."""
    points = []
    for i in range(33):
        t = i / 32
        angle = {"A": 0, "B": math.tau * t, "C": math.radians(135) * (1 - abs(2*t - 1)),
                 "D": 0}[case]
        points.append([38 * math.cos(angle), 38 * math.sin(angle), 230 * t])
    seam = dict(direction="to_cuff", marks=["elbow", "cuff"], points_mm=points,
                kind="polyline")
    if case == "D":
        seam.update(points_mm=points[::32], kind="samples")
    reference = dict(direction="from_cuff", marks=["cuff", "elbow"], kind="polyline",
                     points_mm=[[42, 0, 230], [42, 0, 70], [42, 0, 0]])
    return dict(seam=seam, reference=reference, radius_mm=35, fixed_ends=True,
                length_mm=230, extra_mm=4.6)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("path", nargs="?", type=Path)
    group.add_argument("--example", action="store_true", help="compare four teaching cases")
    group.add_argument("--example-input", choices=list("ABCD"), help="print one editable request")
    args = parser.parse_args()
    if args.example:
        print("case   net_turns   span_deg   lower_mm   margin_mm   result   (fit unknown)")
        for key in "ABCD":
            r = check(**example(key))
            if "lower_bound_mm" not in r:
                print(f"{key}   unknown   {r['reason']}")
                continue
            path = r["seam"]
            print(f"{key} {path['signed_turns']:14.3f} {path['angular_span_deg']:10.1f} "
                  f"{r['lower_bound_mm']:10.3f} {r['margin_mm']:+11.3f}   {r['status']}")
        return 0
    if args.example_input:
        print(json.dumps(example(args.example_input), indent=2))
        return 0
    try:
        result = check(**json.loads(args.path.read_text(encoding="utf-8-sig")))
        print(json.dumps(result, indent=2, allow_nan=False))
    except (OSError, TypeError, ValueError, OverflowError) as exc:
        parser.error(str(exc))
    return {"not_excluded": 0, "reject": 1, "unknown": 3}[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
