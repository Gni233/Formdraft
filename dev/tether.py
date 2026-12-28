"""Screen one inextensible chain for impossible lengths. See tether.zh-CN.md.

Supply a UTF-8 JSON file, '-' for stdin, or --demo watch|hair|sag.
Points are world [x, y, z] in millimetres, +Z up. Pin positions are measured
along the assembled chain. No files are changed. Contact and fit stay unknown.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import sys


def _number(x, field):
    if type(x) not in (float, int) or not math.isfinite(x):
        raise ValueError(f"{field} must be a finite number")
    return float(x)


def _point(p, field):
    if not isinstance(p, (list, tuple)) or len(p) != 3:
        raise ValueError(f"{field} needs three components")
    return tuple(_number(x, field) for x in p)


def _unit(p, field):
    p = _point(p, field)
    norm = _number(math.hypot(*p), field)
    if not norm:
        raise ValueError(f"{field} has no direction")
    return tuple(x / norm for x in p)


def facing(*, front, toward):
    """Front normal and vector from the object to one observer in one frame."""
    n, sight = _unit(front, "front"), _unit(toward, "toward")
    dot = min(1., max(-1., math.fsum(x*y for x, y in zip(n, sight))))
    side = "edge" if abs(dot) < 1e-12 else ("front" if dot > 0 else "back")
    return dict(side=side, normal_angle_deg=math.degrees(math.acos(dot)), signed_cosine=dot)


def _catenary(a, b, length):
    """Low point on one suspended span. Uniform weight per arc length, +Z up."""
    h, v = math.dist(a[:2], b[:2]), b[2] - a[2]
    if h <= 1e-10 * length:
        return dict(status="vertical_or_coincident")
    # sinh(u)/u is increasing for u > 0. Solve with a dimensionless variable.
    k = (length / h) * math.sqrt((1-v/length) * (1+v/length))
    lo, hi = 0., 1.
    while math.sinh(hi)/hi < k:
        hi *= 2
    for _ in range(64):
        u = (lo + hi) / 2
        if math.sinh(u) / u < k:
            lo = u
        else:
            hi = u
    scale = h / (2*u)
    vertex = h/2 - scale * math.atanh(v / length)
    x = max(0., min(h, vertex))
    if x == 0 or x == h:
        low = a if x == 0 else b
    else:
        xy = [a[i] + (b[i]-a[i])*(x/h) for i in range(2)]
        low = [*xy, a[2] - 2*scale*math.sinh(x/(2*scale))**2]
    return dict(status="ideal_static_span", low_xyz_mm=list(low),
                below_lower_end_mm=min(a[2], b[2])-low[2], scale_mm=scale)


def _stations(nodes, length):
    if not isinstance(nodes, list) or len(nodes) < 2:
        raise ValueError("nodes needs two endpoints and optional intermediate contacts")
    names, points, pins = [], [], {0: 0.}
    previous = 0.
    for i, node in enumerate(nodes):
        if not isinstance(node, dict):
            raise ValueError("each node needs id and xyz_mm")
        name = node.get("id")
        if not isinstance(name, str) or not name.strip() or name in names:
            raise ValueError("use unique nonempty node ids")
        keys = {"id", "xyz_mm"}
        if 0 < i < len(nodes)-1:
            keys.add("mode")
            if node.get("mode") == "pin":
                keys.add("s_mm")
                s = _number(node.get("s_mm"), "s_mm")
                if not previous < s < length:
                    raise ValueError("pinned s_mm must increase strictly inside (0, length_mm)")
                pins[i] = s
                previous = s
            elif node.get("mode") != "slide":
                raise ValueError(f"{name} must explicitly pin material or allow slide")
        if set(node) != keys:
            raise ValueError(f"{name} needs exactly {sorted(keys)}")
        names.append(name)
        points.append(_point(node["xyz_mm"], name))
    pins[len(nodes)-1] = length
    return names, points, pins


def _measure(points, names, pins, extra):
    legs = [_number(math.dist(a, b) + add, "leg length")
            for a, b, add in zip(points, points[1:], extra)]
    rows = []
    for i, j in zip(pins, list(pins)[1:]):
        budget = pins[j] - pins[i]
        need = math.fsum(legs[i:j])
        gap = budget - need
        atol = 1e-12 * budget
        status = "blocked" if gap < -atol else ("limit" if gap <= atol else "within")
        windows = {}
        if status != "blocked":
            # Earliest and latest possible material labels at each sliding guide.
            # Multiple labels are coupled: a window is not a simultaneous solution.
            prefix = 0.
            for k in range(i+1, j):
                prefix += legs[k-1]
                left = pins[i] + prefix
                windows[names[k]] = [left, left + max(0., gap)]
        rows.append(dict(start=names[i], end=names[j], budget_mm=budget,
                         required_mm=need, gap_mm=gap, status=status, slide_s_mm=windows))
    state = next(s for s in ("blocked", "limit", "within") if any(r["status"] == s for r in rows))
    return dict(status=state, direct_mm=math.dist(points[0], points[-1]),
                required_mm=math.fsum(legs), blocks=rows)


def check(*, length_mm, nodes, target_mm=None, extra_mm=None, free_hang=False, view=None):
    """Inspect one unbranched route with unchanged contacts and fixed material pins.

    Endpoints are implicit pins at 0 and length_mm. Internal guides explicitly
    use mode 'slide', or 'pin' with s_mm. target_mm maps moving ids to new
    positions. extra_mm is the known, constant excess over each leg's chord.
    """
    length = _number(length_mm, "length_mm")
    if length <= 0:
        raise ValueError("length_mm must be positive")
    names, points, pins = _stations(nodes, length)
    if extra_mm is None:
        extra_mm = [0.] * (len(nodes)-1)
    if not isinstance(extra_mm, list) or len(extra_mm) != len(nodes)-1:
        raise ValueError("one extra_mm value per leg required")
    extra = [_number(x, "extra_mm") for x in extra_mm]
    if min(extra) < 0:
        raise ValueError("extra_mm cannot shorten a chord")
    if type(free_hang) is not bool or (free_hang and (len(nodes) != 2 or any(extra))):
        raise ValueError("free_hang is a boolean for one unobstructed span only")

    def measure(positions):
        frame = _measure(positions, names, pins, extra)
        if free_hang:
            frame["hang"] = (_catenary(*positions, length) if frame["status"] == "within"
                             else dict(status="no_slack_profile"))
        return frame

    start = measure(points)
    out = dict(start=start, contact_and_fit="unknown")
    if view is not None:
        if not isinstance(view, dict) or set(view) != {"front", "toward"}:
            raise ValueError("view needs a front normal and a vector toward one observer")
        start["view"] = facing(**view)
    if target_mm is None:
        return out
    if not isinstance(target_mm, dict) or not target_mm or set(target_mm) - set(names):
        raise ValueError("target_mm must give new coordinates for known node ids")
    target = [_point(target_mm.get(key, p), key) for key, p in zip(names, points)]
    end = out["target"] = measure(target)
    if start["status"] == "blocked":
        out["linear_until"] = None
        return out
    out["linear_until"] = 1.
    out["limiting_blocks"] = []
    if end["status"] != "blocked":
        return out
    # Sums of norms of affine displacements are convex. With a feasible start,
    # every block's feasible times form one interval containing t=0.
    lo, hi, blocked = 0., 1., end
    for _ in range(60):
        t = (lo+hi) / 2
        p = [tuple((1-t)*x + t*y for x, y in zip(a, b)) for a, b in zip(points, target)]
        sample = _measure(p, names, pins, extra)
        if sample["status"] == "blocked":
            hi, blocked = t, sample
        else:
            lo = t
    out["linear_until"] = lo
    out["limiting_blocks"] = [[row["start"], row["end"]] for row in blocked["blocks"]
                              if row["status"] == "blocked"]
    return out


def examples(name):
    """Synthetic cases, including intentional length failures."""
    a = dict(id="base", xyz_mm=[0, 0, 0])
    if name == "watch":
        finger = dict(id="finger", xyz_mm=[0, 0, 100])
        bow = dict(id="bow", xyz_mm=[60, 0, 100])
        move = dict(bow=[60, -30, 140])
        both = dict(**move, finger=[0, -30, 140])
        return dict(
            pinned=dict(length_mm=185, nodes=[a, dict(**finger, mode="pin", s_mm=110), bow],
                        target_mm=both, view=dict(front=[0, -1, 0], toward=[0, -4, 3])),
            sliding=dict(length_mm=185, nodes=[a, dict(**finger, mode="slide"), bow], target_mm=both),
            released=dict(length_mm=185, nodes=[a, bow], target_mm=move))
    if name == "hair":
        clasp = dict(id="clip", xyz_mm=[60, 0, -45])
        pin = dict(id="hairpin", xyz_mm=[120, 0, 0])
        return dict(
            caught=dict(length_mm=160, nodes=[a, dict(**clasp, mode="pin", s_mm=65), pin]),
            sliding=dict(length_mm=160, nodes=[a, dict(**clasp, mode="slide"), pin]),
            bare=dict(length_mm=160, nodes=[a, pin], free_hang=True))
    if name == "sag":
        return dict(unequal=dict(length_mm=150, nodes=[a, dict(id="loop", xyz_mm=[120, 0, 25])],
                                 free_hang=True))
    raise ValueError(f"unknown demo {name}")


def _unique(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("duplicate JSON key")
    return data


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("path", nargs="?", help="JSON file or '-'")
    group.add_argument("--demo", choices=("watch", "hair", "sag"))
    group.add_argument("--example", choices=("watch", "hair", "sag"),
                       help="print the first input of a demo for editing")
    args = parser.parse_args(argv)
    try:
        code = 0
        if args.demo:
            result = {k: check(**v) for k, v in examples(args.demo).items()}
        elif args.example:
            result = next(iter(examples(args.example).values()))
        else:
            data = sys.stdin.buffer.read() if args.path == "-" else Path(args.path).read_bytes()
            case = json.loads(data.decode("utf-8-sig"), object_pairs_hook=_unique)
            if not isinstance(case, dict):
                raise ValueError("expected one chain as a JSON object")
            result = check(**case)
            code = int(any(result[k]["status"] == "blocked" for k in ("start", "target") if k in result))
        print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))
        return code
    except (OSError, TypeError, ValueError, OverflowError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
