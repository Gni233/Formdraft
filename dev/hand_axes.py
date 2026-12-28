"""Editable finger construction lines in an artist's local palm frame, no assets.

+X from index to little, +Y toward the palm pads, +Z toward the fingertips.
For each ray supply a joint root, three lengths, *relative* bends, spread,
initial facing of its flexion plane and rotation of the nail on the last segment.
The thumb starts at its base. Its first length represents the first metacarpal.
This is a design study, not a skeletal limit model or a skin generator.
"""
import argparse
import json
import math
from pathlib import Path


def add(a, b, scale=1.):
    return tuple(x+scale*y for x, y in zip(a, b))


def cross(a, b):
    x, y, z = a
    i, j, k = b
    return y*k-z*j, z*i-x*k, x*j-y*i


def rotate(a, axis, deg):
    """Rodrigues rotation about a unit vector."""
    t = math.radians(deg)
    s, c = math.sin(t), math.cos(t)
    h = (1-c)*sum(x*y for x, y in zip(a, axis))
    return add(add([c*x for x in a], cross(axis, a), s), axis, h)


def ray(root, lengths, bend, spread=0., facing=0., nail_roll=0.):
    """Return labelled segment frames. No fixed world angle for a fingernail."""
    if any(len(a) != 3 for a in (root, lengths, bend)):
        raise ValueError("Need root XYZ, three segment lengths and three relative bends")
    if not all(math.isfinite(x) for x in (*root, *lengths, *bend, spread, facing, nail_roll)):
        raise ValueError("Non-finite parameter")
    if min(lengths) <= 0:
        raise ValueError("Lengths must be positive")
    t = rotate((0, 0, 1), (0, 1, 0), spread)
    u = rotate(rotate((1, 0, 0), (0, 1, 0), spread), t, facing)
    p = tuple(root)
    joints = [p]
    frames = []
    for distance, angle in zip(lengths, bend):
        t = rotate(t, u, -angle)
        pad = cross(t, u)
        frames.append(dict(axis=t, width=u, pad=pad))
        p = add(p, t, distance)
        joints.append(p)
    nail = rotate(tuple(-x for x in pad), t, nail_roll)
    return dict(joints=joints, frames=frames, nail_normal=nail)


def construct(inputs):
    if not isinstance(inputs, dict) or not inputs:
        raise ValueError("Expected digit names and their local controls")
    return {name: ray(**args) for name, args in inputs.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    a = parser.parse_args()
    print(json.dumps(construct(json.loads(a.input.read_text(encoding='utf-8-sig'))),
                     ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
