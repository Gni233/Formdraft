"""Trace eye-to-camera and eye-to-work rays through finite circular rims in mm.

No scene I/O, refraction, hair or skin. A rim is a closed, constant-radius
annular cylinder. Directions point FROM the eye; finite paths stop at target.
"""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import sys


EPS_MM = 1e-8  # Conservative contact tolerance, not a fitting allowance.


def _number(x):
    if type(x) not in (float, int) or not math.isfinite(x):
        raise ValueError("expected a finite number")
    return float(x)


def _xyz(p):
    if not isinstance(p, (list, tuple)) or len(p) != 3:
        raise ValueError("expected a finite XYZ triple")
    return tuple(map(_number, p))


def _unit(v):
    length = math.hypot(*v)
    if not 0 < length < math.inf:
        raise ValueError("zero or non-finite direction")
    return tuple(x / length for x in v)


def _dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def _step(p, v, t):
    return tuple(x + t*y for x, y in zip(p, v))


def _fields(obj, required, optional=()):
    if (not isinstance(obj, dict) or set(required) - obj.keys()
            or obj.keys() - set(required) - set(optional)):
        raise ValueError(f"expected {required}, optional {optional}")


def _named(items):
    if not isinstance(items, dict) or not items or any(
            not isinstance(k, str) or not k.strip() for k in items):
        raise ValueError("expected nonempty named objects")
    return items.items()


def toward_camera(yaw_deg, elevation_deg=0):
    """Head XYZ = anatomical left, posterior, superior. Positive yaw brings L near."""
    yaw, el = map(_number, (yaw_deg, elevation_deg))
    if not -180 <= yaw <= 180 or not -90 <= el <= 90:
        raise ValueError("expected yaw in [-180,180], elevation in [-90,90]")
    a, b = math.radians(yaw), math.radians(el)
    return (math.sin(a)*math.cos(b), -math.cos(a)*math.cos(b), math.sin(b))


def _ring(obj):
    _fields(obj, ("center_mm", "normal", "inner_mm", "outer_mm", "thickness_mm"))
    inner, outer, thickness = map(_number, (obj["inner_mm"], obj["outer_mm"],
                                          obj["thickness_mm"]))
    if not 0 < inner < outer or thickness <= 0:
        raise ValueError("require 0 < inner radius < outer radius and positive thickness")
    return _xyz(obj["center_mm"]), _unit(_xyz(obj["normal"])), inner, outer, thickness/2


def _path(origin, view):
    if not isinstance(view, dict) or set(view) not in ({"toward_camera"}, {"position_mm"}):
        raise ValueError("choose exactly one of toward_camera and position_mm")
    if "toward_camera" in view:
        return _unit(_xyz(view["toward_camera"])), math.inf
    delta = _step(_xyz(view["position_mm"]), origin, -1)
    return _unit(delta), math.hypot(*delta)


def _intersect(origin, direction, limit, ring):
    center, axis, inner, outer, half = ring
    p = _step(origin, center, -1)
    a, b = _dot(p, axis), _dot(direction, axis)
    # Clip axial slab to the forward half-ray or finite eye-to-target segment.
    faces = []
    if abs(b) <= 1e-14:
        if abs(a) > half + EPS_MM:
            return dict(state="BYPASS", reason="parallel_off_slab", faces=faces)
        lo, hi, full, middle = 0., limit, False, None
    else:
        start, end = sorted(((-half-a)/b, (half-a)/b))
        if end < -EPS_MM or start > limit + EPS_MM:
            return dict(state="BYPASS", reason="behind_eye" if end < 0 else "beyond_target",
                        faces=faces)
        lo = min(limit, max(0., start))
        hi = max(0., min(limit, end))
        full = start >= -EPS_MM and end <= limit + EPS_MM
        middle = -a/b if 0 <= -a/b <= limit else None

    # Squared radial distance is convex. Both faces bound its maximum, but
    # its minimum may be BETWEEN the faces, even when both miss the outer disk.
    q = _step(p, axis, -a)
    v = _step(direction, axis, -b)
    if abs(b) > 1e-14:
        far_sign = 1 if b > 0 else -1
        for t, sign in ((start, -far_sign), (end, far_sign)):
            if -EPS_MM <= t <= limit + EPS_MM:
                t = max(0., min(limit, t))
                radius = math.hypot(*_step(q, v, t))
                zone = ("BORE" if radius < inner-EPS_MM else
                        "OUTSIDE" if radius > outer+EPS_MM else "ANNULUS")
                faces.append(dict(sign=sign, point_mm=_step(origin, direction, t),
                                  radius_mm=radius, zone=zone, from_eye_mm=t,
                                  to_target_mm=limit-t if math.isfinite(limit) else None))
    vv = _dot(v, v)
    closest = lo if vv == 0 else min(hi, max(lo, -_dot(q, v)/vv))
    near = math.hypot(*_step(q, v, lo))
    far = math.hypot(*_step(q, v, hi)) if math.isfinite(hi) else math.inf
    rmin = min(near, far, math.hypot(*_step(q, v, closest)))
    rmax = max(near, far)
    if rmin > outer + EPS_MM:
        state, reason = "BYPASS", "outside_outer"
    elif rmax < inner - EPS_MM:
        state, reason = ("THROUGH", "both_faces") if full else ("PARTIAL", "ends_in_bore")
    else:
        state = "RIM"
        if near < inner - EPS_MM:
            reason = "inner_wall"
        elif near > outer + EPS_MM:
            reason = "outer_wall"
        else:
            reason = "entry_contact"
    return dict(state=state, reason=reason, full_slab=full, faces=faces,
                interval_mm=[lo, hi if math.isfinite(hi) else None],
                radii_mm=[near, far if math.isfinite(far) else None],
                min_radius_mm=rmin,
                bore_margin_mm=inner-rmax if math.isfinite(rmax) else None,
                mid_offset_mm=_step(q, v, middle) if middle is not None else None)


def trace(eye_mm, ring, view):
    """One eye sample, one rim. Use position_mm for either finite target type."""
    origin = _xyz(eye_mm)
    return _intersect(origin, *_path(origin, view), _ring(ring))


def _inspect(eye, contour, rings, view):
    direction, limit = _path(eye, view)
    center = {k: _intersect(eye, direction, limit, ring) for k, ring in rings.items()}
    out = dict(direction=direction, distance_mm=limit if math.isfinite(limit) else None,
               center=center, blocked_by=[k for k, r in center.items() if r["state"] == "RIM"])
    if contour:
        # Store index-aligned classifications. Uneven sampling is NOT an area estimate.
        states = {name: [] for name in rings}
        blocked = []
        for i, sample in enumerate(contour):
            d, stop = _path(sample, view)
            for name, ring in rings.items():
                states[name].append(_intersect(sample, d, stop, ring)["state"])
            if any(row[-1] == "RIM" for row in states.values()):
                blocked.append(i)
        out["contour"] = dict(n=len(contour), blocked_indices=blocked, states=states,
                              counts={k: dict(Counter(row)) for k, row in states.items()})
    return out


def measure(doc):
    """Inspect one anatomical eye and all supplied rings, including contralateral rims."""
    _fields(doc, ("unit", "side", "eye_mm", "rings", "cameras"), ("contour_mm", "work_mm"))
    if doc["unit"] != "mm" or doc["side"] not in ("R", "L"):
        raise ValueError("use unit mm and anatomical side R or L")
    eye = _xyz(doc["eye_mm"])
    contour = doc.get("contour_mm", [])
    if not isinstance(contour, list):
        raise ValueError("contour_mm must be a list of XYZ samples")
    contour = [_xyz(p) for p in contour]
    if "contour_mm" in doc and len(set(contour)) < 3:
        raise ValueError("omit unknown contour or supply at least three distinct samples")
    rings = {k: _ring(r) for k, r in _named(doc["rings"])}
    cameras = {name: _inspect(eye, contour, rings, v) for name, v in _named(doc["cameras"])}
    out = dict(unit="mm", side=doc["side"], eye_mm=eye, cameras=cameras, work=None,
               scope="straight rays, circular rims only; no refraction, lids, hair or skin")
    if "work_mm" in doc:
        work = _inspect(eye, contour, rings, dict(position_mm=doc["work_mm"]))
        out["work"] = work
        for camera in cameras.values():
            cosine = _dot(camera["direction"], work["direction"])
            camera["angle_to_work_deg"] = math.degrees(math.acos(max(-1., min(1., cosine))))
    return out


def example():
    """Synthetic right eye. Oblique ray enters the hole and then hits its wall."""
    return dict(unit="mm", side="R", eye_mm=[-30, 0, 0],
                contour_mm=[[-32, 0, 0], [-30, 0, 2], [-28, 0, 0], [-30, 0, -2]],
                rings={"clip": dict(center_mm=[-30, -10, 0], normal=[0, -1, 0],
                                    inner_mm=5, outer_mm=6, thickness_mm=4)},
                cameras={"front": {"toward_camera": [0, -1, 0]},
                         "oblique": {"toward_camera": [1, -2, 0]},
                         "finite": {"position_mm": [-130, -100, 0]}},
                work_mm=[-32, -70, -5])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--example", action="store_true", help="print a synthetic JSON request")
    group.add_argument("--input", help="local JSON request or - for stdin")
    args = parser.parse_args()
    if args.example:
        data = example()
    else:
        raw = sys.stdin.buffer.read() if args.input == "-" else Path(args.input).read_bytes()
        data = measure(json.loads(raw))
    print(json.dumps(data, indent=2, allow_nan=False))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, TypeError, OSError, OverflowError) as exc:
        sys.exit(f"aperture_view: {exc}")
