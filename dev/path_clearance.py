"""Conservative fixed-axis sweep of a ball cover past a stationary distance field.

Coordinates and margin use one common length unit. Positive angles obey the
right-hand rule. A moving centre p is R(angle) @ (p - pivot) + pivot + shift.
No Blender dependency. See path-clearance.zh-CN.md for the proof and limits.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json
import math
from typing import Callable


def _number(value):
    if (isinstance(value, bool) or not isinstance(value, (int, float))
            or not math.isfinite(value)):
        raise ValueError("expected a finite real number")
    return float(value)


def _positive(value):
    if _number(value) < 0:
        raise ValueError("negative lengths, margins or uncertainty are invalid")
    return float(value)


def _vector(value):
    v = tuple(map(_number, value))
    if len(v) != 3:
        raise ValueError("expected a 3D point")
    return v


def _label(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("name the moving part and obstacle separately")
    return value


def _dot(a, b):
    return sum(i*j for i, j in zip(a, b))


def _sub(a, b):
    return tuple(i-j for i, j in zip(a, b))


def _cross(a, b):
    x, y, z = a
    u, v, w = b
    return (y*w-z*v, z*u-x*w, x*v-y*u)


def _lerp(a, b, u):
    return tuple(i+(j-i)*u for i, j in zip(a, b))


@dataclass(frozen=True)
class Ball:
    """True inner ball. cover adds length only to the outer envelope."""
    name: str
    point: tuple
    radius: float
    cover: float = 0.0

    def __post_init__(self):
        _label(self.name)
        object.__setattr__(self, "point", _vector(self.point))
        _positive(self.radius)
        _positive(self.cover)


@dataclass(frozen=True)
class Key:
    """smooth applies cubic easing to the incoming angle only, shift is linear."""
    angle: float = 0.0
    shift: tuple = (0., 0., 0.)
    smooth: bool = False

    def __post_init__(self):
        _number(self.angle)
        object.__setattr__(self, "shift", _vector(self.shift))
        if not isinstance(self.smooth, bool):
            raise ValueError("smooth must be a boolean")


def capsule(name, start, end, radius, step):
    """Sample a solid, straight, round-ended segment with constant radius."""
    a, b = _vector(start), _vector(end)
    length = math.dist(a, b)
    if _number(step) <= 0:
        raise ValueError("step must be positive")
    if not length:
        return [Ball(name, a, radius)]
    n = max(1, math.ceil(length / step))
    extra = math.hypot(_positive(radius), length/(2*n)) - radius
    return [Ball(name, _lerp(a, b, i/n), radius, extra) for i in range(n+1)]


def ball_obstacles(balls):
    """Signed point-to-solid distances for an explicit union of fixed balls."""
    fixed = tuple(balls)
    if not fixed or any(not isinstance(b, Ball) or b.cover for b in fixed):
        raise ValueError("provide exact stationary balls without cover padding")

    def distance(q):
        return min((math.dist(q, b.point)-b.radius, b.name) for b in fixed)
    return distance


class _Arc:
    def __init__(self, p, pivot, axis):
        d = _sub(p, pivot)
        h = _dot(d, axis)
        self.radial = tuple(x-h*a for x, a in zip(d, axis))
        self.tangent = _cross(axis, self.radial)
        self.centre = tuple(x+h*a for x, a in zip(pivot, axis))
        self.radius = math.hypot(*self.radial)

    def at(self, angle, shift):
        theta = math.radians(angle)
        c, s = math.cos(theta), math.sin(theta)
        return tuple(o+x*c+y*s+t for o, x, y, t in
                     zip(self.centre, self.radial, self.tangent, shift))


def _angle(a, b, u):
    t = u*u*(3-2*u) if b.smooth else u
    return a.angle+(b.angle-a.angle)*t


def sweep(samples, keys, distance: Callable, *, pivot=(0, 0, 0), axis=(0, 0, 1),
          margin=0.0, error=1e-8, max_depth=18, max_queries=100_000):
    """Check a declared cover for clearance STRICTLY greater than margin.

    distance(point) -> (length, obstacle name) must return a 1-Lipschitz
    field in matching coordinates. Include query and transform uncertainty
    in error. An unsigned surface query does not test containment.
    """
    samples, keys = tuple(samples), tuple(keys)
    if not samples or not all(isinstance(b, Ball) for b in samples):
        raise ValueError("expected at least one Ball")
    if len(keys) < 2 or not all(isinstance(k, Key) for k in keys):
        raise ValueError("expected at least two pose keys")
    pivot, axis = _vector(pivot), _vector(axis)
    norm = math.hypot(*axis)
    if not norm or not math.isfinite(norm):
        raise ValueError("invalid axis")
    axis = tuple(v/norm for v in axis)
    margin, error = _positive(margin), _positive(error)
    if (type(max_depth) is not int or not 0 <= max_depth <= 50
            or type(max_queries) is not int or max_queries < 1):
        raise ValueError("invalid subdivision budget")

    queries = proved = unresolved = 0
    lower = best = gap = None

    def result(status, issue=None):
        return dict(status=status, queries=queries, proved_intervals=proved,
                    unresolved_intervals=unresolved, margin=margin, error=error,
                    lower_bound=lower if status == "clear" else None,
                    sample_min=best, witness=issue)

    for index, part in enumerate(samples):
        arc = _Arc(part.point, pivot, axis)
        for seg, (a, b) in enumerate(zip(keys, keys[1:])):
            travel = math.dist(a.shift, b.shift)
            stack = [(0., 1., 0), (1., 1., 0)]
            if not seg:
                stack.append((0., 0., 0))
            while stack:
                left, right, depth = stack.pop()
                u = (left+right)/2
                note = dict(part=part.name, index=index, segment=seg, u=u,
                            interval=[left, right])
                if queries == max_queries:
                    unresolved += 1
                    return result("unknown", dict(note, reason="query_budget"))
                angle = _angle(a, b, u)
                shift = _lerp(a.shift, b.shift, u)
                q = _vector(arc.at(angle, shift))
                d, obstacle = distance(q)
                queries += 1
                clearance = _number(_number(d) - part.radius)
                note.update(point=q, obstacle=_label(obstacle), angle=angle,
                            shift=shift, clearance=clearance)
                if best is None or clearance < best["clearance"]:
                    best = note
                if clearance + error <= margin:
                    return result("hit", dict(note, reason="inner_ball_at_or_inside_margin"))
                if left == right:
                    continue
                # For monotone easing the largest angular difference from u
                # occurs at one of the two interval endpoints.
                delta = max(abs(angle-_angle(a, b, i)) for i in (left, right))
                move = (travel*(right-left)/2
                        + 2*arc.radius*math.sin(math.radians(min(180., delta))/2))
                bound = _number(clearance - error - part.cover - move)
                if bound > margin:
                    proved += 1
                    lower = bound if lower is None else min(lower, bound)
                elif depth == max_depth or move == 0:
                    unresolved += 1
                    if gap is None or bound < gap["lower"]:
                        gap = dict(note, reason="depth_limit" if move else "cover_or_error",
                                   lower=bound, cover=part.cover, travel_bound=move)
                else:
                    stack.append((u, right, depth+1))
                    stack.append((left, u, depth+1))
    return result("unknown" if gap else "clear", gap)


def example():
    """Both keyframes clear a fringe bead, but the flip goes through it."""
    screw = [Ball("moving screw", (30, 0, 0), 1.2)]
    phi = math.radians(37)
    pin = Ball("pin", (30*math.cos(phi), 30*math.sin(phi), 0), 1.4)
    query = ball_obstacles([pin])
    before, after = Key(), Key(110)
    options = {
        "turn_in_place": [before, after],
        "advance_then_turn": [before, Key(0, (0, 0, 4)),
                              Key(110, (0, 0, 4)), after],
    }
    return {"fixed": asdict(pin), "moving": asdict(screw[0]),
            "paths": {name: dict(keys=list(map(asdict, ks)),
                                 result=sweep(screw, ks, query, margin=.25))
                      for name, ks in options.items()}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--example", required=True, action="store_true")
    parser.parse_args()
    print(json.dumps(example(), ensure_ascii=False, indent=2, allow_nan=False))
